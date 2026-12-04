# Classification of every .md under Command_console

Scope: every `.md` under `Command_console/` (root, `hook/`, `pages_emu/`, `tew_map_export/`, `tew_character_export/`, `tew_texture_import/`, the `dump/` tree, and `tew_texture_import/.venv/`). Total: **338 files**.

Classes:
- **(a)** format or engine knowledge: moves to KB (`formats/`, `engine/`, `experiments/`).
- **(b)** how-to-run or regeneration: stays in the repo.
- **(c)** mixed: split (how-to stays, knowledge moves).
- **(d)** duplicate of another file (named; checked with `cmp` or `diff`).
- **(e)** obsolete, superseded, generated, or third-party. Goes to `history/` or is deleted.

Summary:
- The repo keeps only the how-to docs. Most format knowledge in the repo is also in the root of `Command_console`; those copies are byte-identical (`cmp`) in 11 cases.
- Where the root copy and the repo copy differ, the repo copy is the corrected one (2026-11-14 string-pool fix). The root copies of `map_manifest_findings.md`, `resource_format.md` and `map_obj_export.md` contradict the 2026-11-14 correction (`map_manifest_findings.md` and `map_obj_export.md` say the entity source is not shipped, which is wrong; `resource_format.md` predates the name-pool fix).
- Stage-numbered and checkpoint records (`checkpoint*.md`, `stage9_*`, `hierarchy_search_*`, `stage8b`) are history.
- `dump/` holds 242 generated reports. They are regenerable and gitignored; they are (e), not KB material. Two of them are duplicates of root or repo files (named below).
- `tew_texture_import/.venv/` holds 14 third-party license and readme files (numpy, pip, archspec). Not project docs; (e).

## 1. Root of Command_console (23 .md)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `TEW_MAP_PIPELINE_INDEX.md` | (e) | Its first line says "Start here now: `tew_map_export/README.md`". The reading list (Nov 11) duplicates that README. Keep only as history. | — |
| `cabin_ambush_notes.md` | (a) | Engine behaviour and investigation log (cabin `phase00` / `ip058a`). Summary in `experiments/early_investigations.md`; full log to `experiments/`. | — |
| `chapter6_opening_map_notes.md` | (c) | Commands for `export_map_obj.py` stay (also in `tew_map_export/docs/map_obj_export.md`); findings are superseded by the review. | near-duplicate summary of `chapter6_opening_map_report.md` |
| `chapter6_opening_map_report.md` | (c) | §2 reproduction commands stay; §7 dead ends and §13 LMB format move to KB (`formats/`, `experiments/`); §14 placement estimate is superseded (see review). | — |
| `chapter6_opening_map_review.md` | (e) | Review record; its corrections are applied in the report. Archive to `history/`. | — |
| `console_cmds.md` | (a) | Console command reference (70 KB, tracked, modified). Move to `registries/console_commands.csv`. Not diffed against that registry (registry currently header only). | — |
| `cvars.md` | (a) | Cvar reference (182 KB, tracked). Move to `registries/cvars.csv` (currently header only). Not diffed. | — |
| `envarea_format.md` | (d) | Format knowledge (a) and identical copy. Keep one. | `tew_map_export/docs/envarea_format.md`, `dump/envmaps/envarea_format.md` (both identical) |
| `layer_logging.md` | (c) | How to run the logger (`ew_layer_log.py` flags) is how-to (b); the engine logger facts (dormant writer, `logFile` cvars) are (a) for `engine/`. | — |
| `light_format.md` | (d) | Format (a); identical to repo copy. | `tew_map_export/docs/light_format.md` (identical) |
| `map_manifest_findings.md` | (e) | Root copy has the **wrong** conclusion ("not shipped"). Superseded by the 2026-11-14 correction in the repo copy. Delete root copy. | `tew_map_export/docs/map_manifest_findings.md` (corrected, differs by 145 lines) |
| `map_obj_export.md` | (e) | Root copy has the wrong "entity source not shipped" paragraph (lines 120-126). Repo copy is corrected. Delete root copy. | `tew_map_export/docs/map_obj_export.md` (differs by 15 lines) |
| `material_notes.md` | (d) | Format and material knowledge (a); identical. | `tew_map_export/docs/material_notes.md` (identical) |
| `md6mesh_format.md` | (d) | Format (a); identical. | `tew_map_export/docs/md6mesh_format.md` (identical) |
| `nextmap.md` | (a) | Game command and engine behaviour (handler facts, chapter 6 streamed sections, spawn appendix). Recipes are for the player. Move to KB `engine/`. No repo copy. | — |
| `overlay_notes.md` | (e) | Header says superseded. Memory-scan route is dead background. Move to `history/`. | — |
| `pages_decoder_api.md` | (d) | Format and API knowledge (a); identical. | `tew_map_export/docs/pages_decoder_api.md` (identical) |
| `pages_decoder_ghidra_plan.md` | (e) | A plan (Ghidra steps). Plan is done or abandoned; archive. | `tew_map_export/docs/pages_decoder_ghidra_plan.md` (identical) |
| `pages_format.md` | (d) | Format (a); identical. | `tew_map_export/docs/pages_format.md` (identical) |
| `pages_re_names.md` | (d) | RE name map (a); identical. | `tew_map_export/docs/pages_re_names.md` (identical) |
| `probe_format.md` | (d) | Format (a); identical. | `tew_map_export/docs/probe_format.md` (identical) |
| `resource_format.md` | (e) | Root copy is before the 2026-11-14 name-pool fix (says 17 of 28 packages verify; the repo copy says 29 of 29). Delete root copy. | `tew_map_export/docs/resource_format.md` (corrected, differs by 27 lines) |
| `save_entity_pipeline.md` | (c) | Commands and cleanup rules are how-to (b) (repo pipeline docs); entity record layout is (a) for `formats/`. No repo copy; move the how-to into `tew_map_export/docs/`. | — |

## 2. hook/ (2 .md)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `hook/README.md` | (c) | Install and revert steps and the overlay usage are how-to (b) (keep in repo `tew_map_export/scripts/extras/hook/`). Status and shared-memory layout are (a) for `pipelines/live_tools.md`. | `tew_map_export/scripts/extras/hook/README.md` (identical) |
| `hook/STATUS.md` | (c) | "What works" and "open questions" go to `pipelines/live_tools.md`; the "How to resume" steps are how-to (b). No repo copy. | — |

## 3. pages_emu/ (1 .md)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `pages_emu/README_vt_extract.md` | (d) | How-to for the emulated texture extractor (b). | `tew_map_export/docs/README_vt_extract.md` (identical) |

## 4. tew_map_export/ (26 .md)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `README.md` (62 KB) | (c) | Pipeline how-to (b) stays and is the entry point. Format notes inside it are (a) for `formats/` (check when splitting). | — |
| `README.prev3.md` | (e) | Superseded snapshot (2,054 diff lines vs `README.md`). | `README.md` (earlier version) |
| `README.prev6.md` | (e) | Superseded snapshot (2,083 diff lines). | `README.md` (earlier version) |
| `docs/README_vt_extract.md` | (b) | How-to for `vt_extract.py` (Unicorn emulation of the page decoder). | `pages_emu/README_vt_extract.md` (identical) |
| `docs/envarea_format.md` | (d) | Format (a); identical to the root copy. | root `envarea_format.md` (identical) |
| `docs/export_chapter.md` (33 KB) | (b) | One-command chapter export how-to. | — |
| `docs/export_chapter.prev3.md` | (e) | Superseded snapshot (43 diff lines). | `docs/export_chapter.md` (earlier version) |
| `docs/export_gui.md` | (b) | GUI how-to. | — |
| `docs/light_format.md` | (d) | Format (a); identical to root copy. | root `light_format.md` (identical) |
| `docs/map_manifest_findings.md` | (a) | Corrected 2026-11-14: name-pool bug in `tango_extract.py`; entity source is inline. Keep as the authoritative finding; move the conclusion to `formats/` and `experiments/`. | root `map_manifest_findings.md` (wrong; differs by 145 lines) |
| `docs/map_obj_export.md` | (c) | Quick start and options (b) stay; units and axes (a) go to `formats/`. Corrected 2026-11-14. | root `map_obj_export.md` (wrong copy; 15 lines differ) |
| `docs/material_notes.md` | (d) | Material, texture and light knowledge (a); identical to root. | root `material_notes.md` (identical) |
| `docs/md6mesh_format.md` | (d) | Format (a); identical to root. | root `md6mesh_format.md` (identical) |
| `docs/pages_decoder_api.md` | (d) | Format and API (a); identical to root. | root `pages_decoder_api.md` (identical) |
| `docs/pages_decoder_ghidra_plan.md` | (e) | Completed plan; archive. | root `pages_decoder_ghidra_plan.md` (identical) |
| `docs/pages_format.md` | (d) | Format (a); identical to root. | root `pages_format.md` (identical) |
| `docs/pages_re_names.md` | (d) | RE name map (a); identical to root. | root `pages_re_names.md` (identical) |
| `docs/pkg_entities_format.md` | (a) | Format of the package entity table (the current placement source). No root copy. Keep as the authoritative placement reference. | — |
| `docs/probe_format.md` | (d) | Format (a); identical to root. | root `probe_format.md` (identical) |
| `docs/resource_format.md` | (a) | Corrected 2026-11-14 (count-prefixed string pool; 29 of 29 packages verify). Authoritative. | root `resource_format.md` (stale; differs by 27 lines) |
| `flythrough/README.md` | (b) | How-to for the fileroom flythrough viewer. | `dump/flythrough/README.md` is older (6,190 B vs 17,854 B) |
| `flythrough/README.prev3.md` | (e) | Superseded (90 diff lines). | — |
| `flythrough/README.prev4.md` | (e) | Superseded (49 diff lines). | — |
| `flythrough/README.prev6.md` | (e) | Superseded (12 diff lines). | — |
| `scripts/extras/README.md` | (b) | Lists the standalone scripts that the docs refer to; how-to. | — |
| `scripts/extras/hook/README.md` | (d) | Identical to `hook/README.md`. Keep this copy (it is in the repo). | root `hook/README.md` (identical) |

## 5. tew_character_export/ (19 .md)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `README.md` (49 KB) | (c) | Character pipeline how-to (b) stays; format notes inside are (a). | — |
| `docs/character_export.md` | (c) | Stage 9 Part 2 narrative (e) plus run commands (b). | — |
| `docs/character_gui.md` | (b) | Characters tab how-to. | — |
| `docs/character_notes.md` (26 KB) | (a) | Sebastian asset and format notes (verified against the retail install). Move to `formats/`. | — |
| `docs/character_table.md` | (b) | `character_table.py` how-to. | — |
| `docs/checkpoint5.md` | (e) | Checkpoint record; decision (adopt `hierarchy_stored.json`) goes to DECISIONS.md. | — |
| `docs/cp5_cpu_render_fallback.md` | (e) | Checkpoint record for the CPU renderer. Command for `cpu_render_cp5.py` is (b) if needed. | — |
| `docs/helper_drivers.md` (25 KB) | (a) | Engine behaviour: how the game drives weighted helper joints. Move to `engine/`. | — |
| `docs/hierarchy_search_decls.md` | (a) | Hierarchy search findings (declaration pass). Move to `experiments/`. | — |
| `docs/hierarchy_search_encodings.md` | (a) | Format finding: parent array in `.md6mesh` misc table (signed 16-bit BE, root -1). Move to `formats/`. | — |
| `docs/hierarchy_search_plan.md` | (e) | Plan (checkpoint 1); done. | — |
| `docs/hierarchy_shared_joints.md` | (a) | Format finding: shared-joint comparison of body and head parent arrays. Move to `formats/`. | — |
| `docs/hierarchy_stored.md` | (c) | How `build_stored_hierarchy.py` runs (b); candidate hierarchy is a result (a). | — |
| `docs/hierarchy_stored_export_verification.md` | (e) | Verification record (222 nodes, 0 differences). Result to `history/`. | — |
| `docs/name_pool_fix.md` | (d) | Describes the same `tango_extract.py` name-pool fix already in `tew_map_export/docs/resource_format.md`. Keep that one; archive this. | `tew_map_export/docs/resource_format.md` (same fix, 2026-11-14) |
| `docs/rigging_report.md` (60 KB) | (c) | §1-6 are the stage-6 baseline (e); later rigging path is (a) for `formats/` and `engine/`; build commands are (b). | — |
| `docs/stage9_regression.md` | (e) | Regression record for Stage 9 Part 2. | — |
| `docs/stored_pose_comparison.md` | (c) | Reproduction command is (b); the pose results are (e). | — |
| `docs/viewer_finger_curl.md` | (a) | Small fact: mirrored hands need a reflected cross-product in `rig_hinges.py`. Move to `engine/` or rig notes. | — |

## 6. tew_texture_import/ (11 .md, plus 14 in .venv)

| File | Class | Reason | Duplicate of |
|---|---|---|---|
| `README.md` (12 KB) | (b) | How-to and stage status. Keep in repo. | — |
| `docs/bimage_assets.md` | (a) | Clothes `.bimage` assets and writer validation numbers. Move to `formats/`. | — |
| `docs/bimage_format.md` (19 KB) | (a) | Authoritative `.bimage` field map and writer conventions. Move to `formats/bimage.md`. Its generated tables live in `dump/texture_import/survey/`. | — |
| `docs/ce_session_1.md` | (a) | Cheat Engine session (sandbox): loose-file branch forcing. Negative or inconclusive result. Move to `experiments/`. | — |
| `docs/console_session_1.md` | (a) | Console trace session (load trace, image names, hair swap test). Move to `experiments/`. | — |
| `docs/console_session_2.md` | (a) | Console addendum: clothes `.bimage` names and decoder ground truth. Move to `experiments/`. | — |
| `docs/console_tools_check.md` (18 KB) | (a) | Engine facts: which console handlers are live in the retail build (REA check). Move to `engine/console.md`. | — |
| `docs/package_patch.md` (16 KB) | (c) | Which package the engine uses (a) and how to write packages safely (b). | — |
| `docs/package_test_sheet.md` | (e) | "Not installed yet" test sheet for checkpoint 1. Run once, then archive. | — |
| `docs/sandbox.md` | (c) | Build check (b) and a proposal (e). | — |
| `docs/target_survey.md` (21 KB) | (a) | Survey of target assets (Sebastian's head sheet, `.vmtr` / `.pages`). Move to `formats/` or `experiments/`; regeneration commands are (b). | — |
| `.venv/**` (14 files: `archspec/json/README.md`, `archspec/vendor/cpuid/README.md`, 9 numpy `LICENSE.md` files, `numpy/random/LICENSE.md`, two pip `idna` `LICENSE.md` files) | (e) | Third-party license and readme files inside a local virtualenv. Not project docs. `.gitignore` already excludes `.venv/`. | — |

## 7. dump/ (242 .md; generated, gitignored)

| Group | Count | Class | Reason |
|---|---|---|---|
| `dump/characters/**/report.md` and `materials_report.md` (per-character export runs) | ~205 | (e) | Generated per run by export scripts; regenerable. Gitignored (`dump/`). |
| `dump/chapters/**/report.md` and `dump/chapters_test/**/report.md` | 18 | (e) | Generated per chapter export run. |
| `dump/characters/_all_summary.md`, `_inventory/acceptance*.md`, `coverage_scan.md`, `fixA_table.md`, `helpers_report.md`, `inventory_chars.md` | ~8 | (e) | Generated summaries; regenerable. |
| `dump/characters/_inventory/checkpoint1.md`, `checkpoint2.md`, `stage9_part2_agent_prompt.md`, `stage9_part3_agent_prompt.md` | 4 | (e) | Copies of checkpoint and prompt records. Not compared against the project docs of the same names (no Projects tool here); compare before archiving. |
| `dump/envmaps/envarea_format.md` | 1 | (d) | Identical to root `envarea_format.md` (`cmp`). |
| `dump/flythrough/README.md` | 1 | (e) | Older copy of `tew_map_export/flythrough/README.md` (6,190 B vs 17,854 B). |
| `dump/review_fileroom/*.md` (incl. `fix_notes.md`, `fix_notes.prev4.md`, `fix_notes.prev6.md`, `layers_report.md`, `scale_report.md`, `verify_report.md`, `fans_report.md`, `inventory_README.md`) | 10 | (e) | Review-run outputs; `.prev` files superseded by `fix_notes.md`. |
| `dump/stage8b/part1_survey.md`, `part2_report.md`, `part3_report.md` | 3 | (e) | Stage record. Archive to `history/` if the stage matters. |
| `dump/texture_import/survey/bimage_field_map.md`, `format_histogram.md`, `survey.md` | 3 | (e) | Generated survey tables; the field map is referenced by `bimage_format.md`. Regenerate, do not copy. |

## 8. Duplicates and copies (summary)

- Identical (cmp): root `envarea_format.md` = `tew_map_export/docs/envarea_format.md` = `dump/envmaps/envarea_format.md`; root `light_format.md` = `tew_map_export/docs/light_format.md`; root `material_notes.md`, `md6mesh_format.md`, `pages_decoder_api.md`, `pages_decoder_ghidra_plan.md`, `pages_format.md`, `pages_re_names.md`, `probe_format.md` = their `tew_map_export/docs/` copies; `pages_emu/README_vt_extract.md` = `tew_map_export/docs/README_vt_extract.md`; root `hook/README.md` = `tew_map_export/scripts/extras/hook/README.md`.
- Differ and wrong (root): `map_manifest_findings.md`, `map_obj_export.md`, `resource_format.md` (root copies predate the 2026-11-14 correction).
- Differ and stale (repo): `tew_map_export/README.prev3.md`, `README.prev6.md`, `docs/export_chapter.prev3.md`, `flythrough/README.prev3/4/6.md`.
- Same fix, two places: `tew_character_export/docs/name_pool_fix.md` and `tew_map_export/docs/resource_format.md`.
- Not compared: `tew_character_export` and `tew_texture_import` docs against any copy in `dump/`; `cvars.md` and `console_cmds.md` against the (empty) registries.

## 9. Counts (one class per file; checked against the row tallies)

| Area | Files | (a) | (b) | (c) | (d) | (e) |
|---|---|---|---|---|---|---|
| Root (.md) | 23 | 4 | 0 | 4 | 8 | 7 |
| hook/ | 2 | 0 | 0 | 2 | 0 | 0 |
| pages_emu/ | 1 | 0 | 0 | 0 | 1 | 0 |
| tew_map_export/ | 26 | 3 | 5 | 2 | 9 | 7 |
| tew_character_export/ | 19 | 6 | 2 | 5 | 1 | 5 |
| tew_texture_import/ (incl. 14 .venv files) | 25 | 7 | 1 | 2 | 0 | 15 |
| dump/ | 242 | 0 | 0 | 0 | 1 | 241 |
| **Total** | **338** | **20** | **8** | **15** | **20** | **275** |

Counts are per file. The (c) files also contain an (a) or (b) part; the class shown is the one that governs where the file goes.


## Sources

- `find Command_console -name '*.md'` (root, `hook/`, `pages_emu/`, `tew_*`, `dump/` list)
- `cmp` and `diff` of root vs `tew_map_export/docs/`, `tew_map_export/README*`, `tew_map_export/flythrough/`, `hook/README.md`, `pages_emu/README_vt_extract.md`, `dump/envmaps/envarea_format.md`, `dump/flythrough/README.md`
- `Command_console/chapter6_opening_map_review.md`, `TEW_MAP_PIPELINE_INDEX.md` (first lines)
- Headers of each file (first heading and second paragraph), `tew_map_export/scripts/extras/README.md`
- `tew_texture_import/.gitignore`, `tew_map_export/.gitignore`, `tew_character_export/.gitignore`
