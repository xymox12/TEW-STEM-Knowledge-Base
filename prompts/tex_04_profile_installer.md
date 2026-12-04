# Rebuild prompt: profile installer for several atlases (accessories real-art build)

Depends on: tex_02_vt_tiles, tex_03_atlas_repack_install (their output files may be read as data; their code is not reused, builder brief)   Run name: tex_04_profile_<date>

Scope: the one-command atlas installer (`install_mod.py` in the tool, texture_import.md s.0d-s.0f): read a profile, build masked edits of several materials into the shared atlas and a per-chapter atlas in one run, verify them, and install and remove them on a throwaway game root with a full backup for `common` and a reverse delta for the chapter atlas. The test profile is `accessories_real` (leather tools plus the clothes and damage tiles on `common`, metal fittings on the chapter 5 atlas `Inner_Recesses`; the metal sheet lives in the per-chapter atlases, not in `common`), the build that went in game as part of C6 (TEX-T55).

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md). `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` may be used to decode pages.

Read, in order:
1. [pipelines/texture_import.md](../pipelines/texture_import.md) s.0c (the accessory sheets, rects and sharing), s.0d (masks, atlas-aligned mask mips, composite and `overlap_pages`, per-chapter metal, the shas, backups, the `install_mod.py` workflow), s.0e (tint and magenta recipes for context; "Installer hardening"), s.0f "Install procedure notes".
2. [formats/virtual_textures.md](../formats/virtual_textures.md) s.1, s.2.4-2.6, s.3, s.4a (as in tex_02 and tex_03).
3. Your own tex_02 encoder and tex_03 repack rules come from the same KB sections; write them again (builder brief), do not import them.

Inputs (read only):
- Stock atlases in `<stock install>\virtualtextures\`: `common_vmtr.pages` (3,547,940,032 B, `b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00`) and `Inner_Recesses_vmtr.pages` (2,628,899,840 B, sha prefix `54289fd4`), with their `.vmtr` rect files (`common_vmtr.vmtr`, `Inner_Recesses_vmtr.vmtr`); `EvilWithin.exe`.
- The profile `<Command_console>\tew_texture_import\profiles\accessories_real.example.json`, read as data (it is a JSON file, not code). `${WORK}` in it means `<Command_console>\dump\texture_import`.
- The sources it names under that folder: `accessories\export\pl0000_tools_c_ng.png`, `accessories\export\pl0000_tools_metal_c_ng_chapters\` (23 per-chapter PNGs; only `Inner_Recesses.png` is used, for chapter 5), the clothes tiles `vt_real\tiles` and the damage tiles `damage\b7\tiles_C`.
- Masks: build the leather and metal masks from the KB rules (s.0c, s.0d: Sebastian's ids including `pl0003`; `em1300` and `np00xx_01xx` excluded; per-category selection). If the KB does not give you enough to rasterise them, log a BLOCKER with what is missing and continue with the tool's masks as data: `accessories\export\masks\pl0000_tools_c_ng_all.png` and `pl0000_tools_metal_c_ng_all.png`. Say which you used; the shas below are exact only with masks equal to the tool's.

Disk: about 20 GB free (stock copies, built atlases, backup, delta). Check first.

Build:
1. **Profile reader**: atlases (`common`, `Inner_Recesses`), edits, tile pairs, QP, backup kinds (`common` full, others delta), `overlap_pages` (empty here), `composite` default.
2. **Masked edit per page**: for each material rect, composite the source over the stock decoded diffuse inside the mask, with mask mips filtered on **atlas-aligned** blocks, padded outside the rect with 0, editing only blocks fully inside (fraction ≥ 0.999) (s.0d); encode at QP 100.
3. **One repack per atlas** with every edit and tile set for that atlas (`common`: tools edit plus the clothes and damage tiles; `Inner_Recesses`: metal edit).
4. **Verify** each built atlas: structure as tex_03; inside-mask and outside-mask PSNR / max error for tools and metal; neighbour own-art deltas on shared pages (the worst should be `pl1000_leather_c_ng` 29 on common and `pl2000_head_c_ng` 13 on ch5).
5. **Installer** on a throwaway game root in your run folder: preflight (record the stock shas), install both atlases in one run (all temps written first; roll back this run on any failure), a manifest with one entry per atlas, `status`, `uninstall` (skip files already original; keep backups until every target is verified original), the reverse delta for `Inner_Recesses` (store only what the patch changed, enough to restore the original byte-exactly).

Outputs (in `<rebuild_test>\tex_04_profile_<date>\`): `build\common_vmtr.pages`, `build\Inner_Recesses_vmtr.pages` (keep their sha files; delete the big files after the comparer has run if disk is short), `masks\` if you built them, `verify.json`, `installer_log.md`, the final manifest, `counts.json`, `BUILD_LOG.md`.

`counts.json` keys: `masks` (`tools_selected`, `tools_per_category`, `metal_selected`, `metal_excluded`, `source`: built or tool), `common` and `inner_recesses` (`size`, `sha256`, `records_replaced`, `growth`), `verify` (`tools_inside_db`, `tools_inside_max`, `metal_inside_db`, `metal_inside_max`, `worst_neighbour` per atlas), `backup` (`common_kind`, `common_bytes`, `ch5_kind`, `ch5_bytes`), `installer` (`install`, `status`, `uninstall_restored` per atlas, `peak_bytes`).

Known traps:
- The metal mask-grid bug (s.0d): filtering mask mips from the rect origin instead of the atlas mip origin tints a neighbour's texel at coarse mips (the old 94/97 deltas).
- The metal rects differ by chapter at mips 3-6 (s.0d, "Metal identity"): use the chapter's own source for `Inner_Recesses`.
- The badge is inside the excluded pixels and stays stock (s.0e).
- Install refuses a target the game holds open (s.0e); on a throwaway root this only matters for your forced-failure test.

Acceptance (s.0d "Real-art build" and "Backups"):

| Area | Number |
|---|---|
| Masks | tools 2,093,987 px selected, none excluded; metal 208,075 of 250,065 px selected, 41,990 excluded |
| common | 3,547,940,032 → 3,563,880,448 B (+15,940,416), sha256 `1eecd11b108cbaebd3b629f34c0440a47bce36b14b6be77686733b94c7bb9c53` |
| Inner_Recesses | 2,628,899,840 → 2,629,156,096 B (+256,256), sha256 `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` |
| Verify | tools inside 54.43 dB / max 10; metal ch5 inside 51.39 dB / max 15; worst neighbour common 29, ch5 13 |
| Backups | common full copy 3,547,940,032 B; ch5 reverse delta about 2,651,311 B |
| Installer | uninstall restores `b24681fc…` and `54289fd4…` byte-exactly |

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: `tew_texture_import` on `master` in its `.venv`, with `TEW_WORK=<rebuild_test>\tex_04_profile_<date>\reference\work`. Copy the profile into that folder and replace `${WORK}` with the real work folder path (with `TEW_WORK` changed, the tool would otherwise look for the sources in the new folder). Then:
- `python scripts\install_mod.py preflight --profile <copy> --game-root <stock install>`
- `python scripts\install_mod.py build --profile <copy> --out <ref>\build --stock-dir <stock install>\virtualtextures`
Never run `install` or `self-test` against `<live install>` for this test. For the installer behaviour, compare the builder's log with the tool's documented behaviour (texture_import.md s.0d, s.0e) and with the tool's own code paths (read only).

Pass criteria:

| Area | Criterion |
|---|---|
| Masks | pixel counts equal; if the builder built its own masks, masks pixel-identical to the tool's (FAIL otherwise, and record which rule differed) |
| Built atlases | sha256 equal to the reference build for both atlases (and to the recorded shas above) |
| Verify | numbers equal to the reference within 0.01 dB / exact max |
| Backups | kinds equal; the ch5 delta restores byte-exactly (its size is information) |
| Installer behaviour | as tex_03; plus multi-atlas rollback and partial-state rerun described in s.0e present |
| Game folders | untouched (read-only sha check before and after) |

## History

- Not run yet (prompt written 2026-12-04).
