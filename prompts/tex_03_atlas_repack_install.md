# Rebuild prompt: atlas repack, verify, install and uninstall (B7)

Depends on: tex_02_vt_tiles (tiles; its output files may be read as data, its code is not reused, builder brief)   Run name: tex_03_atlas_<date>

Scope: put B7 tiles into a copy of `common_vmtr.pages` (one repack for several rects), verify the copy, and install, report and remove it safely on a **throwaway game root** built in the run folder. The real game folders are never written (live installs are user-only, DECISIONS.md 2026-11-19).

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md). `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` may be used to decode pages for the verify step.

Read, in order:
1. [pipelines/texture_import.md](../pipelines/texture_import.md) s.0 (steps 4-7, Backup, Install guards, QP 100), s.0b (one repack for both rects, per-rect report, the install and expected shas), s.0e "Installer hardening".
2. [formats/virtual_textures.md](../formats/virtual_textures.md) s.2.1-2.5 (file header and length field, page record, child links, repack rules), s.2.6 (multi-rect repacks), s.3 (page geometry).
3. [DECISIONS.md](../DECISIONS.md) entry of 2026-11-19 on live installs.

Inputs (read only):
- Stock `<stock install>\virtualtextures\common_vmtr.pages` (3,547,940,032 B, sha256 `b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00`).
- Tiles: tex_02's `t1\` and `t2\` if tex_02 passed; otherwise the recorded tool tiles `<Command_console>\dump\texture_import\vt_real\tiles` (clothes, rect `26880,26880,3840,3840`) and `...\damage\b7\tiles_C` (damage, rect `23040,19200,3840,3840`). Say in BUILD_LOG which you used: with the tool tiles the atlas sha below is an exact target.
- `bimage\bake\diffuse_baked.png` in the same work folder, for the verify PSNR.

Disk: about 15 GB free (stock copy, repacked copy, backup, temp). Check first and stop with a BLOCKER if short.

Build:
1. **Repack.** Apply both rects in one repack from the stock atlas: replace segment 0 of each page that has a tile, write QP 100 into header bytes 0/1 of those pages, keep everything else byte-identical, rewrite the file with every record in its original order, 0x40-aligned, and fix every child offset and size and the file length field (s.2.5). Write `sandbox\common_vmtr.pages`.
2. **Report** per rect and per segment: records replaced, records whose segments 1-6 are identical, flag counts.
3. **Verify** the copy: record set and keys equal to stock, every child link points at a live record and matches its child size, header length equals the file size; decode every replaced page and check slots 0, 2, 3, 4, 5 byte-identical to stock and slot 1 PSNR against the target; decode 20 unrelated pages and check them identical; seam steps across page borders.
4. **Installer**, against a throwaway game root `fake_root\` in your run folder (`fake_root\EvilWithin.exe` may be a copy or a hard link of the stock exe; `fake_root\virtualtextures\common_vmtr.pages` a copy of the stock atlas):
   - `install`: check the exe sha256 and that the atlas is the stock sha; refuse if a backup already exists; copy the atlas to a backup next to it and check its sha; write the new atlas to a temp file, verify it, swap it in; write a manifest (original sha, patched sha, sizes, rects, tile folders, backup path). On any failure before the swap, remove your own backup and temp.
   - `status`: report stock / patched / unknown, and any leftover temp or backup.
   - `uninstall`: refuse unless the atlas is the patched file the manifest names; restore the backup with a sha check; remove the backup.
   - Run: install, status, a second install (must refuse), uninstall, status; then a forced failure (for example a truncated tile folder, or a target held open where your OS lets you) and show nothing is left behind.

Outputs (in `<rebuild_test>\tex_03_atlas_<date>\`): `sandbox\common_vmtr.pages` (delete it after the comparer has its sha if disk is short; keep `sandbox\sha256.txt`), `repack_report.json`, `verify.json`, `installer_log.md` (every command and its output), `fake_root\` manifest after the run, `counts.json`, `BUILD_LOG.md`.

`counts.json` keys: `atlas_out` (`size`, `sha256`, `records_total`, `records_replaced`), `per_rect` (per rect: `replaced`, `segments_1_6_identical`, `flags_0x0c`, `segment4_missing`, `other`), `verify` (`links_ok`, `keys_equal`, `slots_identical` per slot, `clothes_slot1_mean_db`, `damage_slot1_mean_db`, `unrelated_identical`, `seam_max` per rect), `installer` (`install`, `second_install_refused`, `status_after_install`, `uninstall_restored_sha`, `forced_failure_leftovers`).

Known traps:
- Do not append a changed record at the end and repoint it: the file has no page directory, the engine rescans records at load, and the order must stay the original order (s.2.4, s.2.5).
- The 16 clothes pages without a diffuse segment stay unchanged (s.2.4).
- Peak disk is about 7.1 GB for one install (backup plus new file, s.0); the backup is a full copy for `common`.

Acceptance:

| Area | Number |
|---|---|
| Records | 242,414 records in the file; 2,700 replaced (1,350 per rect) |
| Segments | segments 1-6 identical in 2,700 / 2,700 replaced records; damage rect 144 flags `0x0C`, 42 segment-4-missing, 1,164 other; clothes rect 1 / 0 / 1,349 (s.0b) |
| Atlas | 3,562,549,760 B, sha256 `867feb6d03facd4323c68dc403c132ade804257a8bd45b13e6e7a931f7859c52` (exact with the tool tiles) |
| Verify | slots 0, 2-5 byte-identical on all 2,700 pages; clothes slot-1 mean 52.96 dB, damage 56.40 dB; 20 unrelated identical; seam max 90/83 (clothes) and 179/153 (damage) |
| Installer | uninstall restores `b24681fc…` byte-exactly; second install refused; no leftovers after the forced failure |

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: `tew_texture_import` on `master` in its `.venv`, `TEW_WORK=<rebuild_test>\tex_03_atlas_<date>\reference\work`, on a **copy** of the stock atlas (never the game folders; the tool's `self-test` copies from the live install, so do not use it here):
- `python scripts\patch_vt_pages.py --atlas <ref>\sandbox\common_vmtr.pages --manifest <ref>\manifest.json install --qp 100 --sandbox --pair "26880,26880,3840,3840=<clothes tiles>" --pair "23040,19200,3840,3840=<damage tiles>"`, with the same tiles the builder used; then `status` and `uninstall` with the same `--atlas` and `--manifest`.
- `python scripts\verify_b7_atlas.py --original <stock atlas> --patched <ref patched copy> --pair ... --pair ...` for the verify numbers.

Pass criteria:

| Area | Criterion |
|---|---|
| Atlas bytes | sha256 equal to the reference (and to `867feb6d…` with the tool tiles) |
| Per-rect report | all counts equal |
| Verify | every verify number equal to the reference within 0.01 dB |
| Installer behaviour | install, status, refusal, uninstall and failure clean-up behave as the reference does on the same copy; list any difference in messages or manifest keys as information |
| Game folders | untouched (sha of `<live install>\virtualtextures\common_vmtr.pages` before and after the run equal; read-only check) |

## History

- Not run yet (prompt written 2026-12-04).
