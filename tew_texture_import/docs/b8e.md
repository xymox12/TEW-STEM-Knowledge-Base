# B8e: b8c with `usematerialmap 0`

`b8e` is `b8c` with one extra line edit: `usematerialmap` is turned off.  The
materialmap entry itself is left at the original R8
`pl0000_clothes_i_ng`; the engine should stop requesting it:

```text
usevirtualmapping   1.000000 -> 0.000000
usematerialmap      1.000000 -> 0.000000
virtualpagefilename ""                 (unchanged)
diffusemap          characters/pl/pl0000/model/texture/hand_p_ng
bumpmap             characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap         characters/pl/pl0000/model/texture/pl00_clothes_m
powermap            characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2         characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2            characters/pl/pl0000/model/texture/pl0000_head_s_ng
materialmap         characters/pl/pl0000/model/texture/pl0000_clothes_i_ng   (unused)
```

## Why

B8d redirected `materialmap` from the original R8 image to the valid BC1
`hand_sss_mask_ng`, and both images failed in that slot.  That rules out the
image name and format: the non-virtual material keeps requesting the
materialmap and the request itself is not satisfiable.  `usematerialmap 0`
tests the request instead of the image.  If the material completes, the
materialmap request was the stall and the non-virtual path is viable without
it (the materialmap's tint/damage use is lost).

The redirected maps and the format check are the same as b8c; see
`docs/b8c.md`.  The original materialmap stays in the decl and the check still
verifies it is R8, but it should not be created at runtime.

Note: `pl0020_clothes_c_ng.decl` also points its `materialmap` at the same R8
image.  B8e only patches `pl00_clothes_c_ng.decl`; the pl0020 decl is virtual
and the snapshot does not show whether it is loaded.  Do not assume the
`usematerialmap` edit would work there: B8e shows it did not gate the request
on pl00.

## Dry run and self-test

```powershell
python scripts/patch_packages.py install --variant b8e --dry-run `
    --game-root "<GAME_ROOT>"
python scripts/patch_packages.py self-test --variant b8e `
    --game-root "<GAME_ROOT>"
```

Dry run (2026-11-19): 21 packages, new compressed decl 707-711 B (old
796-800 B), uncompressed 2405 B, all fit the old payload slot.  Nothing
written.

Self-test (2026-11-19): one copy per distinct payload (six packages), each
changed 701-707 bytes, all changes inside the patched ranges, every other
entry identical.  The patched decl keeps `virtualpagefilename ""`,
`usevirtualmapping 0.000000`, sets `usematerialmap 0.000000`, and leaves
`materialmap .../pl0000_clothes_i_ng` in place.  Nothing installed.

## Result: hung; the edit did not gate the materialmap

B8e was installed, run, and hung at the same 2931-file batch
(`qconsole_20261119-182349_b8e.log`).  `diag_b8e.json` has the same signature
as B8/B8c/B8d: `next_index == decompressed == 184`, `pending == 0`,
`abort == 1`, loader thread idle, current material `pl00_clothes_c_ng` state 6.
The only new failed resource is still:

```text
image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

The materialmap request was not suppressed.  The string `usematerialmap` is
not present in the executable's analyzed string inventory; the material keys
are `materialmap` and `usePowerFromMaterialMap`.  The edit therefore did not toggle a recognized
materialmap switch, and the request is driven by the `materialmap` entry
itself.  The abort flag is downstream; see `docs/diag_abort.md`.  No further
decl switch remains to test.
