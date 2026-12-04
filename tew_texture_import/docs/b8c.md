# B8c: b8b without `virtualpagefilename "none"`

`b8c` is `b8b` with one change: `virtualpagefilename` keeps its original
`""`.  It applies only b1's `usevirtualmapping` edit plus b8b's six map
redirects:

```text
usevirtualmapping   1.000000 -> 0.000000
virtualpagefilename ""                 (unchanged)
diffusemap          characters/pl/pl0000/model/texture/hand_p_ng
bumpmap             characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap         characters/pl/pl0000/model/texture/pl00_clothes_m
powermap            characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2         characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2            characters/pl/pl0000/model/texture/pl0000_head_s_ng
materialmap         characters/pl/pl0000/model/texture/pl0000_clothes_i_ng   (unchanged)
```

## Why

Every load test with valid substitute textures (B8, B8b) also had
`virtualpagefilename "none"`.  B1, the only variant that left the line at
`""`, still used the six unshipped map names.  `"none"` was therefore never
varied on its own with a valid texture set.  B8c does that: if it loads, the
`"none"` value is implicated; if it still hangs, the non-virtual material path
is.

The substitutes and their format/type check are identical to b8b; see
`docs/b8b.md`.

## Dry run and self-test

```powershell
python scripts/patch_packages.py install --variant b8c --dry-run `
    --game-root "<GAME_ROOT>"
python scripts/patch_packages.py self-test --variant b8c `
    --game-root "<GAME_ROOT>"
```

Dry run (2026-11-19): 21 packages, new compressed decl 709-712 B (old
796-800 B), uncompressed 2405 B, all fit the old payload slot.  Nothing
written.

Self-test (2026-11-19): one copy per distinct payload (six packages), each
changed 703-710 bytes, all changes inside the patched ranges, every other
entry identical.  The patched decl keeps `virtualpagefilename ""` and
`usevirtualmapping 0.000000`.  Nothing installed.

## Result: froze at the same place

B8c was installed, run, and it hung at the same 2931-file `Inner_Recesses`
batch (`qconsole_20261119-172041_b8c.log`).  `diag_b8c.json` has the same
signature as B8: `next_index == decompressed == 184`, `pending == 0`,
`abort == 1`, loader thread idle, current resource `pl00_clothes_c_ng`
(material, state 6).  So `virtualpagefilename "none"` is not the trigger.

The failed-resource diff against `diag_baseline.json` is still exactly one new
`(type, name)`:

```text
image  characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

The live-image totals differ by one failed image: baseline 1,305 (1,294 loaded,
11 failed), B8c 1,306 (1,294 loaded, 12 failed).  Loaded image resources can
retire, so the totals do **not** prove the baseline never created
`pl0000_clothes_i_ng`; the baseline simply has no clothes_i *failure*.  The
important fact is that B8c leaves the materialmap unchanged and it is the only
new failure.  That is the **materialmap** request, not the diffuse or any of
the six redirected maps.

Consequence: the earlier reading that the diffuse request was the failure was
wrong.  B8b moved the diffuse off the materialmap, but the materialmap itself
is still requested and still fails.  B8d redirected `materialmap` to a valid
BC1 2D image; it also hung, with both the BC1 substitute and the original R8
image failing in that role.  B8e set `usematerialmap 0`; the request remained.
B8f removes the `materialmap` and `usematerialmap` lines.  See `docs/b8d.md`,
`docs/b8e.md`, `docs/b8f.md`, `docs/diag_abort.md` and
`docs/test_register.md`.

## B8c rebuilt with Z_SYNC_FLUSH (2026-11-20)

The B8c edits are unchanged, but `patch_packages.py` now compresses with
`Z_SYNC_FLUSH` to match the shipped package streams.  Self-test on one package
per distinct decl payload passed 6/6: 707-715 bytes changed, all inside the
patch, every other entry identical; new `compSize` 714-717, `uncompSize` 2405.
Dry run: 21 packages, `compSize` 796-800 -> 714-717, backup 8.10 GB, nothing
written.  The image check still reports `pl0000_head_s_ng` in 20 of 21 packages
(unchanged from the first build).

Install (user-run):

```text
python scripts\patch_packages.py install --game-root <GAME_ROOT> --variant b8c
```

This is the re-test that decides whether the non-virtual route works or whether
the materialmap completion is a real, separate issue.

## In-game result (2026-11-20)

B8c was installed and ch4, ch5 and a ch6 autosave all loaded normally: no
`BeginBackgroundLoads ... 2931` stall, no `183 -> 184` stop.  This closes the
load question: the old hangs were the `Z_FINISH` package streams, not the decl.

The logged run (2026-11-20 13:35, `Saved Games\TangoGameworks\The Evil Within
(Epic)\base\qconsole.log`, 1,430 lines) shows Reunion (ch6) and Inner_Recesses
(ch5) with every `BeginBackgroundLoads` paired with
`EndBackgroundLoads ... [n/n]`, and no new image failure.  B8c was fully
installed at 13:32-13:33, before the log; the uninstall came after, so the run
is valid.  Caveat: the old 2,931-file player batch does not appear in this
session (ch5 followed ch6, so the player assets were likely already resident);
a fresh main-menu -> ch5 load is still the cleanest single reproduction, and
the earlier ch4/ch5 run covered it.

The clothes looked unchanged.  That is expected for the substitutes only if
the material is still atlas-backed; the six names are the wrong kind of map,
so a live non-virtual diffuse (`hand_p_ng`, a light-grey hand power map) would
have been visible.  `docs/magenta_probe.md` made that binary: solid-magenta
`hand_p_ng` stacked on B8c.  **Result: no change** -- the clothes stayed
normal, and the load screen flashed briefly on the first loads.  The decl's
maps are not sampled: the material is still atlas-backed, so this route is a
load fix, not a texture route.  Use the atlas route (B7) for pixels.

The one remaining decl-side candidate is the material-name association in
`virtualtextures\common_vmtr.vmtr`, not the decl: `docs/vmtr_probe.md` renames
that record (with the magenta payload) to test whether the name lookup is what
forces the VT bind.

