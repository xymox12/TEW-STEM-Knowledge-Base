# B8d: b8c with the materialmap redirected

`b8d` is `b8c` with one more redirect: the R8 `materialmap`
(`pl0000_clothes_i_ng`) is replaced by the BC1 `hand_sss_mask_ng`.  It keeps
B8c's `virtualpagefilename ""` and adds no other change:

```text
usevirtualmapping   1.000000 -> 0.000000
virtualpagefilename ""                 (unchanged)
diffusemap          characters/pl/pl0000/model/texture/hand_p_ng
bumpmap             characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap         characters/pl/pl0000/model/texture/pl00_clothes_m
powermap            characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2         characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2            characters/pl/pl0000/model/texture/pl0000_head_s_ng
materialmap         characters/pl/pl0000/model/texture/hand_sss_mask_ng   (new)
```

## Why this is the next test

The B8c diagnostic left exactly one new failed resource versus the virtual
baseline: `pl0000_clothes_i_ng`, the materialmap.  The baseline has no
clothes_i failure; the non-virtual path creates the request and it fails, even
with the diffuse already moved off it in B8b.  (The live-image totals differ by
one failed image, but loaded images can retire, so the totals alone do not
prove the baseline never created the resource.)  `hand_sss_mask_ng` is BC1
2048^2 with 10 mips in all 21 patched packages and is not otherwise referenced
by this decl.

If B8d loads, the R8 materialmap was the last image blocker and the non-virtual
clothes path can work once every slot points at a loadable BC1/BC3 2D image.
If B8d still hangs at the same material, the image identity is not the cause;
the request timing/completion path is.  (Result: B8d hung; see below.)

## Substitute check

The b8d check uses the same header-word test as b8b, but expects `materialmap`
to be BC1/BC3 because it is now a substitute too:

| slot | substitute | format | size | mips | packages |
|---|---|---|---:|---:|---:|
| diffusemap | `hand_p_ng` | BC1 | 2048^2 | 10 | 21 |
| bumpmap | `pl0000_clothes_sss_mask_ng` | BC1 | 2048^2 | 10 | 21 |
| specularmap | `pl00_clothes_m` | BC1 | 256^2 | 7 | 21 |
| powermap | `pl00_clothes_detail_dt_ng` | BC1 | 2048^2 | 10 | 21 |
| diffusemap2 | `pl0000_head_p_ng` | BC1 | 2048^2 | 10 | 21 |
| bumpmap2 | `pl0000_head_s_ng` | BC3 | 2048^2 | 10 | 20 |
| materialmap | `hand_sss_mask_ng` | BC1 | 2048^2 | 10 | 21 |

`pl00_clothes_m` remains low-res (256^2) and is reported as a warning, not a
failure.  `head_s` is missing only in `dlc_box_stage_0_main` and resolves from
another loaded package, as in B8/B8b.

## Dry run and self-test

```powershell
python scripts/patch_packages.py install --variant b8d --dry-run `
    --game-root "<GAME_ROOT>"
python scripts/patch_packages.py self-test --variant b8d `
    --game-root "<GAME_ROOT>"
```

Dry run (2026-11-19): 21 packages, new compressed decl 708-712 B (old
796-800 B), uncompressed 2402 B, all fit the old payload slot.  Nothing
written.

Self-test (2026-11-19): one copy per distinct payload (six packages), each
changed 704-709 bytes, all changes inside the patched ranges, every other
entry identical.  The patched decl keeps `virtualpagefilename ""`,
`usevirtualmapping 0.000000`, and `materialmap .../hand_sss_mask_ng`.  Nothing
installed.

## Result: froze, and the materialmap slot fails with any image

B8d was installed, run, and hung at the same 2931-file `Inner_Recesses` batch
(`qconsole_20261119-175203_b8d.log`).  `diag_b8d.json` has the same signature
as B8/B8c: `next_index == decompressed == 184`, `pending == 0`, `abort == 1`,
loader thread idle, current resource `pl00_clothes_c_ng` (material, state 6).

The failed-resource diff against the virtual baseline is now **+2 images**:

```text
image  characters/pl/pl0000/model/texture/hand_sss_mask_ng
image  characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

* `hand_sss_mask_ng` is the redirected `materialmap` of the patched
  `pl00_clothes_c_ng.decl`.  It is a valid BC1 2048^2 10-mip image, yet it
  fails in the materialmap role.
* `pl0000_clothes_i_ng` is still requested as `materialmap` by an unpatched
  decl.  The only unpatched Inner_Recesses decl that names it is
  `pl0020_clothes_c_ng.decl`; that decl is virtual (`usevirtualmapping 1`) and
  its entry (7404) is outside the next-eight batch sample.  The diag does not
  list loaded material names, so whether pl0020 is loaded is not proven.  Treat
  the source of this second request as unknown; the materialmap role failure is
  the established fact.

So both an R8 image and a BC1 image fail as `materialmap`, and the original
canonical materialmap fails too (B8c).  The image name/format is not the
problem.  The six ordinary image keys were requested first and succeeded,
including `hand_p_ng` (batch index 186) and the head maps later than the
clothes decl (183), so a later batch index alone does not cause failure.  The
failure is specific to the materialmap request path (`FUN_1401d0580`, role bit
`0x20`).  B8/B8b/B8c/B8d all stop at the same material completion.

Image totals: baseline 1,305 (1,294 loaded / 11 failed); B8d 1,299 (1,286
loaded / 13 failed).  Loaded resources can retire, so the total difference is
not proof that the baseline never created the image.

B8e kept the original materialmap and set `usematerialmap 0`; it also hung,
with the same clothes_i failure.  The string `usematerialmap` is not present in
the executable's analyzed string inventory, so the edit did not toggle a
recognized materialmap switch.  B8f removes both the `materialmap` and
`usematerialmap` lines; see `docs/b8f.md`.  The abort flag is downstream; see
`docs/diag_abort.md`.

