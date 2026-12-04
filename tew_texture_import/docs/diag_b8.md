# B8 live diagnostic: what the loader was doing

Input: `dump/texture_import/logs/diag_b8.json` (UTF-16 JSON, 2026-11-19
13:51:28, taken while the B8 run was hung).

## Snapshot

| field | value |
|---|---|
| batch active | yes |
| package | `Inner_Recesses` |
| batch count | 2931 |
| next index | **184** |
| decompressed | **184** |
| resource start | 183 |
| foreground sleep | **0 ms** |
| loader thread busy | **0** |
| abort flag | **1** |
| pending resources (state != 6/7) | **0** |

Next batch file:

```text
#184  package index 7401  generated/textures/characters/pl/pl0000/model/texture/pl0000_tools_i_ng.bimage
```

## Current resource

```text
name : characters/pl/pl0000/model/texture/pl00_clothes_c_ng
type : material
state: 6 (loaded)
file : package index 7397, count 1 (the decl itself)
```

The material's one file was already consumed (`resource_start=183`,
`next_index=184`), but the loader still holds the material as its current
resource and has not advanced to the next batch file. The material type has
**1,119 state 6** and **2 state 7** resources; the image type has **1,288 state
6** and **12 state 7**.

## What this rules out

* **Not `idBackgroundLoader::GetFile`**: foreground sleep is 0, and
  `next_index == decompressed` (184), so the decompressor is caught up.
* **Not a pending image/resource**: the pending list is empty; no resource is
  in state 2 or any other in-flight state.
* **Not the six unshipped names**: B8 replaced them with shipped textures and
  the batch still stopped at the same material. The six are not the trigger.

## What it points at

The batch is stuck on the **material's completion path**. The resource object
is state 6, its decl file is consumed, the loader thread is idle and the abort
flag is set; the job/callback that should retire the material and advance the
batch never completed. This is the `usevirtualmapping 0` material finish, not
the image streaming.

The diff against the baseline names the only new one; the other 11 failed
images and 2 failed materials are common to the normal load. The updated
diagnostic prints every state-7 name, so the next run keeps the full list.

## The failed-resource diff against the baseline

A second baseline diagnostic (`diag_baseline.json`, normal chapter-5 load) has
47 failed resources. B8 has 48. The **only new failure** is:

```text
image  characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

That is the materialmap image (1024x1024, BC3, 1 mip), which B8 also used as
`diffusemap`. It loads as the materialmap in the baseline; the diffuse request
fails. No new renderParm or renderProg fails. The 47 common failures are the
same missing fire/blink tables, SSS masks, test images, sound sample and AAS
file in both runs.

Workaround: point `diffusemap` at a shipped BC1 2048^2 texture instead of the
materialmap, e.g. `hand_p_ng` (batch index 186) or
`pl0000_clothes_sss_mask_ng`, while leaving `materialmap` as
`pl0000_clothes_i_ng`. See `diag_compare.md`.

## Can it be fixed?

Yes, but not with another decl/map-name edit. B8 already rules that out.

* **Reliable fix: B7** - keep the material virtual and replace the
  `common_vmtr.pages` content. This bypasses the non-virtual material finish
  entirely. Plan and size: `docs/b7_plan.md`.
* **Non-B7 attempt: pre-load/complete this material outside the 2931 batch**
  (for example at the menu or on the main thread) so its finish does not run
  inside the player background load. This is a targeted experiment, not a
  proven fix.
* **Diagnostic follow-up**: rerun `scripts/diag_batch.py` (the updated version
  prints state-7 names) and, if possible, capture the job thread stack. That
  names the failed dependency and decides whether the material finish can be
  repaired without B7.

## Update after B8c (2026-11-19)

B8b moved the diffuse to `hand_p_ng` and still hung.  B8c kept the diffuse
change, restored `virtualpagefilename ""`, and also hung at the same material
with the same single new failure: `pl0000_clothes_i_ng`.  The live-image totals
differ by one failed image (baseline 1,305, B8c 1,306); loaded images can
retire, so this does not prove the baseline never created the resource.  The
established fact is that the materialmap request fails in the patched runs.
`"none"` is ruled out.  B8d redirects the materialmap to BC1
`hand_sss_mask_ng`; see `docs/b8d.md`.

B8d also hung.  Both `hand_sss_mask_ng` (the redirected materialmap) and
`pl0000_clothes_i_ng` are in the failed list, so an R8 and a BC1 image both
fail in the materialmap role.  The six ordinary image keys were requested
first and succeeded, including `hand_p_ng` (batch index 186) and the head maps
later than the clothes decl (183), so the image name/format and a later batch
index are not the blocker.  The failure is specific to the materialmap request
path (`FUN_1401d0580`, role bit `0x20`).  B8e set `usematerialmap 0`; it also
hung, and `usematerialmap` is not present in the analyzed string inventory.
B8f removes both the `materialmap` and `usematerialmap` lines.  The abort flag
is downstream; see `docs/diag_abort.md` and `docs/test_register.md`.
