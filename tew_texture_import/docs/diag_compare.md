# Baseline vs B8: failed-resource diff

Inputs:

* `dump/texture_import/logs/diag_baseline.json` - unpatched, normal chapter-5
  load, `active=false`, 47 failed resources.
* `dump/texture_import/logs/diag_b8.json` - B8, hung, `active=true`, 48 failed
  resources.

Both files are UTF-16 JSON. The comparison is by `(type, name)` over the
`failed` list.

## The only new failure

```text
image  characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

That is the **materialmap** image (the decl's `materialmap`,
1024x1024, BC3, 1 mip). In the baseline it loads successfully as the
materialmap. In B8 it is also used as `diffusemap`, and that request fails
(state 7). It is the only `(type, name)` that appears in B8 and not in the
baseline.

The failure count by type is otherwise identical:

| type | baseline | B8 | difference |
|---|---|---|---|
| file | 16 | 16 | 0 |
| renderParm | 14 | 14 | 0 |
| image | 11 | **12** | **+1** |
| table | 2 | 2 | 0 |
| material | 2 | 2 | 0 |
| sample | 1 | 1 | 0 |
| aas | 1 | 1 | 0 |
| **total** | **47** | **48** | **+1** |

**No renderParm or renderProg fails only in B8.** The 14 renderParm failures
are the same fire/blink/costable tables in both runs, and the renderProg
resources are all state 6 in both. The non-virtual clothes material does not
need a new shader variant or render parm that is missing from B8.

## What the failure is

`pl0000_clothes_i_ng` is a **material/ID map**, not a diffuse:

* 1024x1024, BC3, 1 mip;
* in the decl it is `materialmap`;
* B8 additionally points `diffusemap` at it.

The image manager creates the image resource once and the diffuse request does
not accept that image/format combination, so the resource ends at state 7. The
loader is then stuck on the material completion (the material object itself is
state 6, its decl file is consumed, the thread is idle, `abort=1`).

## Can it be supplied or worked around?

**Yes, with a different diffuse image.** The clean workaround is a shipped
**BC1 2048x2048** texture that is already in the player batch, not the BC3
material map. `hand_p_ng` is a good candidate: it is in `Inner_Recesses`, is
BC1 2048^2, and appears at batch index 186 in the B8 diagnostic. Another
candidate is `pl0000_clothes_sss_mask_ng` (BC1 2048^2), already used by this
decl.

Suggested **B8b**:

```text
diffusemap      characters/pl/pl0000/model/texture/hand_p_ng
bumpmap         characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap     characters/pl/pl0000/model/texture/pl00_clothes_m
powermap        characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2     characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2        characters/pl/pl0000/model/texture/pl0000_head_s_ng
```

This keeps every map shipped and removes `pl0000_clothes_i_ng` from the
diffuse slot while leaving it as `materialmap`. Expected log: the 2931 batch
reaches `EndBackgroundLoads`, `SpecificationComplete` appears, and the failed
image list has no new image entry.

Implemented as `patch_packages.py --variant b8b`; see `docs/b8b.md` for the
substitute format checks, the dry run and the self-test.  Nothing is installed.

If B8b still hangs, the failed image is a symptom rather than the trigger, and
the material completion path itself is the remaining problem (B7 or a
job/thread-level fix).

The 47 baseline failures are normal for this load: missing fire/blink render
parms and tables, a few missing SSS masks/test images, a missing sound sample
and the AAS file. None is new in B8.

## Update after B8c (2026-11-19)

B8c redirected the diffuse to `hand_p_ng` but kept `virtualpagefilename ""`,
and it still hung with the same `pl0000_clothes_i_ng` failure
(`diag_b8c.json`).  The live-image totals differ by one failed image: baseline
1,305 (1,294 loaded, 11 failed), B8c 1,306 (1,294 loaded, 12 failed).  Loaded
image resources can retire, so the totals do not prove the baseline never
created `pl0000_clothes_i_ng`; the baseline simply has no clothes_i failure.
The established fact is that the materialmap request fails in the patched
runs.  See `docs/b8c.md`; B8d redirects the materialmap, B8e toggles
`usematerialmap`, and both still fail.  See `docs/diag_abort.md` and
`docs/test_register.md`.
