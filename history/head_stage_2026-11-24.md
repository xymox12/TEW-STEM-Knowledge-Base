# Grey heads and hair/beard, 2026-11-24

Raw checkpoint for the C4 head stage. Details in `pipelines/texture_import.md`
s.0f, `STATUS.md`, TEX-T51, and repo `docs/raincoat_import.md` s.11,
`docs/full_real_test_sheet.md`, `CHECKPOINT_C4.md`.

## Decision and mask

- User decision (2026-11-24): clean face on the coat outfit (pl0020), grimy face
  elsewhere (pl0000), grey hair/beard on both. The 2026-11-20 sheet is a full
  repaint; only its hair/beard change is used.
- `build_head_edit.py` uses one **652,313 px** hair/scalp/beard/moustache mask
  for both heads and applies the 2026-11-20 delta to each head's own stock.
  Mouth/lips, teeth, tongue, ears, eyelids and skin are excluded.
- Applied change on both: hair/scalp 507,432 px, beard/moustache 144,881 px;
  **0** in mouth/teeth/tongue/ears/eyelids/skin and outside the mask. The
  2026-11-20 source's 3-row teeth repaint is not taken (stock is 4-row).
- pl0020 stock has no dirt/scars; it stays clean. pl0000 keeps its grime.

## Hair/beard payloads

- Grey hair `hair_pristine_colour\pl0010_hair_c_ng_new.bimage`, `b86166a1...`.
- Grey beard `beard_new\pl0010_beard_c_ng_new.bimage`, `7358d9ff...`.
- Fine hair `hair_fine` `6af5458c...` / `hair_fine_025` `fd7092ef...`.
- Packages are original; first install needs no `--stack`. Uninstall with
  `patch_packages.py uninstall` plus `install_mod.py uninstall`.

## Build and self-test

- Because the live install was still `raincoat_real`, a stock reference was
  restored from the C3 manifest backups (`stock_ref`) and the build/self-test
  used `--stock-dir stock_ref`, leaving the live install untouched.
- `full_real`: common `ff5b7d48...` 3,571,695,488 B (+23,755,456); ch1
  `09cbc67a...`, modelviewer `4d555712...`, ch5 `7b39771e...` byte-identical to
  C3. Both heads inside 42.25 dB / max 20; neighbour own-art common 29.
- Self-test foreground PASS (`selftest_full2.log`); restored `b24681fc...`,
  `0a5a3117...`, `5aed28a0...`, `54289fd4...`; removed 13.85 GB of temp copies.
- Install order: uninstall raincoat_real, preflight, install full_real, then the
  grey hair and beard payloads. Not installed by the agent.

## pl0011

`pl0011_face_c_ng` (common 26880,17280) is not the sampled diffuse; the
material decl's `diffusemap` is `pl0020_Head_C_NG`. pl0011 is a cutscene model
(ch1 cs1000/1001, ch15 cs1025; 0 spawns, no entitydef) and uses the shared
`pl0010_hair_c_ng` / `pl0010_beard_c_ng`; no separate edit.
