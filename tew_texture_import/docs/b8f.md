# B8f: remove the materialmap and usematerialmap lines

`b8f` is `b8c` with the two materialmap lines deleted from the decl:

```text
usematerialmap	1.000000
materialmap	characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

The six ordinary image keys stay, redirected as in b8c, and
`usevirtualmapping 0.000000` / `virtualpagefilename ""` are unchanged.

## Why

The B8b-B8e runs showed that the six ordinary maps were requested first and
loaded successfully, including `hand_p_ng` (batch index 186) and
`pl0000_head_p_ng` / `pl0000_head_s_ng`, which are later in the batch than the
clothes decl (183).  A later batch index alone therefore does not cause a
failure.  The only new failure is the `materialmap` request, the one that goes
through `FUN_1401d0580` and creates an image with role bit `0x20`; it fails with
both the original R8 image and a valid BC1 substitute.  `usematerialmap` is
not present in the executable's analyzed string inventory, so editing it did
nothing.

Removing the `materialmap` key is the only decl edit that removes the request.
The prediction is that the request disappears, the batch passes index 183, and
the chapter loads.

## Edits

```text
usevirtualmapping   1.000000 -> 0.000000
virtualpagefilename ""                 (unchanged)
usematerialmap      line deleted
materialmap         line deleted
diffusemap          characters/pl/pl0000/model/texture/hand_p_ng
bumpmap             characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap         characters/pl/pl0000/model/texture/pl00_clothes_m
powermap            characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2         characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2            characters/pl/pl0000/model/texture/pl0000_head_s_ng
```

The deletions remove the complete LF-terminated lines.  The patched decl is 55
lines instead of 57; brace counts stay 11/11, no line starts with
`materialmap` or `usematerialmap`, the separate `usepowerfrommaterialmap`
line remains, and no other line changes.  This is a structural parse check;
the engine parser is not available offline.

## Dry run and self-test

```powershell
python scripts/patch_packages.py install --variant b8f --dry-run `
    --game-root "<GAME_ROOT>"
python scripts/patch_packages.py self-test --variant b8f `
    --game-root "<GAME_ROOT>"
```

Dry run (2026-11-19): 21 packages, new compressed decl 699-703 B (old
796-800 B), uncompressed 2,314 B, all fit the old payload slot.  Nothing
written.

Self-test (2026-11-19): one copy per distinct payload (six packages), each
changed 691-700 bytes, all changes inside the patched ranges, every other
entry identical.  The patched decl has the six redirects,
`usevirtualmapping 0.000000`, `virtualpagefilename ""`, and no
`materialmap`/`usematerialmap` key lines.  Nothing installed.

## If it loads / if it still hangs

If B8f loads, the materialmap request was the trigger and the non-virtual
clothes path is viable without the materialmap.  If it still hangs at the same
material, the materialmap request is not the trigger; the remaining problem is
the material completion path itself (B7 or a job/thread-level fix).
