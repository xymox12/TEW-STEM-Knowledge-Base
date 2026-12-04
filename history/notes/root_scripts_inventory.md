# Root-level scripts and files in Command_console

Scope: every file directly under `Command_console/` (not directories). Folders `dump/`, `hook/`, `pages_emu/`, `re_evidence/`, `tew_*` and `__pycache__/` are excluded (hook is covered in `pipelines/live_tools.md`).

Summary:
- 102 root files: 74 `.py` (37 of them `tmp_*.py` probes, 37 other scripts), 5 `.bak` backups, 23 `.md` (of which `console_cmds.md` and `cvars.md` are the only tracked files).
- Git gives little help: one commit ("First commit"), everything else untracked. `console_cmds.md` is the only modified tracked file. Activity is guessed from mtime and from how many repo docs or scripts mention the name.
- "Still used?" guess: **active** = modified 2026-11-11 or later and referenced 3+ times in the repo docs and scripts; **referenced** = referenced but older or in a backup role; **unlikely** = no references found, or one-off.
- Several root scripts have diverged from the same-named copy in `tew_map_export/scripts/` (the repo copies are newer, Nov 15-16). Those root copies are the older versions and should be retired, not maintained.
- Reference counts: `grep -F` over `tew_map_export/{docs,scripts}`, `tew_character_export`, `tew_texture_import/{docs,scripts}`, root `*.md`, and `hook/`. Not a full call graph. Counts can miss references written as paths.

## Table

| File | One-line purpose | Last modified | Refs (repo docs/scripts) | Repo copy | Still used? (guess) | Cleanup candidate? |
|---|---|---|---|---|---|---|
| `add_lights_to_glb.py` | Adds KHR_lights_punctual lights from `lights.json` to an existing `.glb` (JSON chunk only). | 2026-11-11 | 4 | identical in `tew_map_export/scripts` | active | no (keep one copy, repo) |
| `bimage.py` | Decoder for `.bimage` / env cubemap files (big-endian layout). | 2026-11-12 | 23 | identical | active | no |
| `bsp_raster.py` | Rasterises a BSP slice (debug helper). | 2026-11-10 | 2 | none | referenced (debug) | yes, after `bsp_slice.py` is reviewed (the BSP route is a dead end) |
| `bsp_slice.py` | Turns `.mapfileinfo` BSP into 2D floorplans; showed area-only BSP (dead end). | 2026-11-10 | 2 | none | referenced (dead end) | keep as record; move to `history/` with its dead-end note |
| `build_envareas.py` | Save snapshot to `envarea.json` (idEnvArea / idEnvironment). | 2026-11-12 | 3 | identical | active | no |
| `build_lights.py` | Save snapshot to `lights.json` (decoded idLight records). | 2026-11-11 | 4 | identical | active | no |
| `build_materials.py` | Builds `materials.json` from material decls and vmtr atlas listings (hard-coded `/home/claude/stage1` inputs). | 2026-11-11 | 11 | diverged (repo newer) | referenced (older) | yes, root copy (keep repo copy); fix Linux path in repo |
| `build_placements.py` | Save snapshot to `placements.json` and `materials_raw.json` (inputs for `tew_gltf_export.py`). | 2026-11-11 | 10 | diverged (repo newer) | referenced (older) | yes, root copy |
| `cabin_ambush_notes.md` | Investigation notes: chapter 6 cabin drop-in (`phase00`). | 2026-11-10 | 0 | no | active (investigation log) | move to `history/` after `experiments/early_investigations.md` covers it (done) |
| `chapter6_opening_map_notes.md` | Short method and limits note for the opening-area map. | 2026-11-11 | 3 | no | referenced (superseded summary) | yes, into `history/` once report is archived |
| `chapter6_opening_map_report.md` | Full opening-area investigation (collision, spawn, LMB format, dead ends, effort table). | 2026-11-11 | 5 | no | referenced (partly superseded: sec. 14) | archive to `history/`; keep sec. 2 commands in repo doc |
| `chapter6_opening_map_review.md` | Review that corrected the report's effort estimate and locations. | 2026-11-11 | 3 | no | referenced (review record) | archive to `history/` |
| `console_cmds.md` | Console command reference (tracked; modified). | 2026-11-06 | 2 | no | active (reference) | no; move to KB `registries/console_commands.csv` when populated |
| `cvars.md` | Cvar reference, 182 KB (tracked, unmodified). | 2026-10-31 | 4 | no | active (reference) | no; move to KB `registries/cvars.csv` (currently header only) |
| `envarea_format.md` | idEnvArea / idEnvironment record format. | 2026-11-12 | 1 | identical in `tew_map_export/docs` and `dump/envmaps` | active | yes, delete the two duplicates after the KB format file exists |
| `envarea_records.py` | Decodes idEnvArea (45) and idEnvironment (18) records. | 2026-11-12 | 7 | identical | active | no |
| `ew_layer_log.py` | Enables the dormant runtime logger; layer, entity, `--where`, save and cvar dumps. | 2026-11-06 | 49 | copy in `tew_map_export/scripts/extras` (not compared) | active (most used live tool) | no; keep one copy |
| `export_cubemaps.py` | Decodes env cubemaps to PNG cross and six faces. | 2026-11-12 | 1 | diverged | referenced (older) | yes, root copy |
| `export_map_obj.py` | Offline collision OBJ export for a chapter (`--opening`, `--drop-shell`, etc.). | 2026-11-11 | 37 | diverged (repo newer, 2026-11-15) | active | yes, root copy (keep repo copy) |
| `export_save_area_obj.py` | Visual OBJ from a save snapshot (entity placements + LMB). | 2026-11-11 | 17 | no repo copy | active | no |
| `export_save_area_obj.py.bak_20261111` | Backup of `export_save_area_obj.py` before 2026-11-11 edits. | 2026-11-11 | 0 | n/a | unlikely | yes, delete after confirm |
| `extract_foliage_tex.py` | Decodes a foliage "transmap" texture to RGBA PNG. | 2026-11-12 | 6 | diverged | referenced (older) | yes, root copy |
| `inspect_ambush.py` | Dumps the cabin enemy-warp decision data (chapter 6 ambush). | 2026-11-10 | 4 | no | referenced (cabin work) | keep until cabin question closes |
| `inspect_map_manifest.py` | Reads the `.tangoresource` directory manifest (led to the wrong "not shipped" conclusion before the 2026-11-14 string-pool fix). | 2026-11-11 | 14 | diverged (repo newer) | referenced | yes, root copy |
| `layer_logging.md` | How the layer logger works and what it dumps. | 2026-11-06 | 3 | no | active (how-to) | no; move the how-to into `tew_map_export/docs` |
| `light_format.md` | idLight save-record format. | 2026-11-11 | 5 | identical in `tew_map_export/docs` | active | yes, root duplicate |
| `light_probes.py` | Decodes `LPP\x04` light-probe `.bmodel` for chapter 6. | 2026-11-11 | 9 | diverged | referenced (older) | yes, root copy |
| `light_records.py` | Decodes idLight per-instance parameters from save records. | 2026-11-11 | 10 | diverged | referenced (older) | yes, root copy |
| `lmb_parse.py` | Decodes Tango LMB level-mesh resources. | 2026-11-11 | 18 | identical | active | no |
| `lmb_parse.py.bak_20261111` | Backup of `lmb_parse.py` before 2026-11-11 edits. | 2026-11-11 | 0 | n/a | unlikely | yes, delete after confirm |
| `lmb_preview.py` | Top-down PNG preview of LMB meshes. | 2026-11-11 | 6 | identical | referenced | no |
| `lmb_preview.py.bak_20261111` | Backup of `lmb_preview.py`. | 2026-11-11 | 0 | n/a | unlikely | yes, delete after confirm |
| `make_start_map_html.py` | Builds the chapter 6 opening-area HTML map (and `--export-obj`). | 2026-11-11 | 12 | no | referenced (optional viewer) | keep until the opening map is closed; then archive |
| `make_three_cube.py` | Env cubemap to six PNG faces for THREE.CubeTexture. | 2026-11-12 | 1 | identical | referenced | no |
| `map_manifest_findings.md` | Root copy: the pre-correction "not shipped" finding. | 2026-11-11 | 9 | repo copy corrected 2026-11-14 | **wrong** | yes, delete root copy (keep repo copy) |
| `map_obj_export.md` | Root copy: `export_map_obj.py` how-to and units; its "not shipped" paragraph is wrong. | 2026-11-11 | 6 | repo copy corrected 2026-11-14 | partly wrong | yes, delete root copy |
| `material_notes.md` | Material, texture and light notes (chapter 6). | 2026-11-12 | 0 (text only) | identical | active (knowledge) | yes, root duplicate |
| `md6mesh_format.md` | `.md6mesh` format notes. | 2026-11-12 | 8 | identical | active (knowledge) | yes, root duplicate |
| `md6mesh_parse.py` | Decodes `.md6mesh` files. | 2026-11-11 | 8 | identical | active | no |
| `nextmap.md` | Guide to `nextmap` (jump to chapter sections; spawn appendix). | 2026-11-06 | 5 | no | active (knowledge) | no; move to KB `engine/` |
| `obj_topdown.py` | Top-down raster of an OBJ (QA helper). | 2026-11-10 | 1 | none | unlikely | keep only if used for QA; else delete |
| `obj_zbuffer_render.py` | Z-buffer render of an OBJ at elevation and azimuth (numpy). | 2026-11-11 | 1 | none | unlikely | keep or delete; overlaps with `obj_topdown.py` |
| `overlay_notes.md` | Collision overlay investigation (memory-scan route); header marks it superseded. | 2026-11-07 | 1 | no | superseded | move to `history/` |
| `pages_decoder_api.md` | Page decode API inside `EvilWithin.exe`. | 2026-11-11 | 7 | identical | active (knowledge) | yes, root duplicate |
| `pages_decoder_ghidra_plan.md` | Ghidra plan for the `.pages` decoder. | 2026-11-11 | 2 | identical | referenced (plan) | yes, root duplicate; archive plan |
| `pages_format.md` | `.pages` format. | 2026-11-11 | 6 | identical | active (knowledge) | yes, root duplicate |
| `pages_index.py` | Offline reader for TEW1 virtual-texture `.pages`. | 2026-11-11 | 13 | identical | active | no |
| `pages_re_names.md` | RE name map for `.pages` (sha256 of exe noted). | 2026-11-11 | 5 | identical | active (knowledge) | yes, root duplicate |
| `parse_save_entities.py` | Extracts entity placements from `instance*.zwei` saves. | 2026-11-11 | 17 | identical | active | no |
| `parse_save_entities.py.bak_20261111b` | Backup of `parse_save_entities.py`. | 2026-11-11 | 0 | n/a | unlikely | yes, delete after confirm |
| `probe_format.md` | `LPP\x04` light-probe file format. | 2026-11-11 | 2 | identical | active (knowledge) | yes, root duplicate |
| `resource_format.md` | Root copy: resource format notes, before the 2026-11-14 name-pool fix. | 2026-11-07 | 8 | repo copy corrected 2026-11-14 | superseded | yes, delete root copy |
| `save_entity_pipeline.md` | Save snapshot to entity table to visual OBJ pipeline; known gaps. | 2026-11-11 | 14 | no | active (fallback route) | move how-to to `tew_map_export/docs`; format to KB |
| `set_cvar_live.py` | Writes a live idCVar value, bypassing the retail `production` gate. | 2026-11-11 | 0 | no (not in repo docs) | unverified; no doc or result | yes, decide: document in `pipelines/live_tools.md` or delete |
| `sroom_bbox.py` | Bounding boxes of save-room LMB prefabs. | 2026-11-11 | 2 | no | unlikely (one-off) | yes, after save-room check |
| `tango_collision_live.py` | Decoder for world collision and live Havok shapes (library for the live tools). | 2026-11-07 | 12 | copy in `tew_map_export/scripts/extras` | active | no |
| `tango_collision_svg.py` | Top-down SVG of a collision dump. | 2026-11-07 | 6 | copy in extras | referenced | no |
| `tango_extract.py` | Unpacks `.tangoresource` packages (string-pool bug fixed 2026-11-14). | 2026-11-12 | 23 | diverged (repo newer, 2026-11-15) | active | yes, root copy has the old name-pool bug |
| `tango_havok.py` | Inspects Havok tagfiles in a `world` resource. | 2026-11-07 | 5 | copy in extras | referenced | no |
| `tango_world_offline.py` | Decodes `world` collision fully offline. | 2026-11-07 | 11 | identical | active | no |
| `tew_gltf_export.py` | Exports placements and LMB meshes to one `.glb`. | 2026-11-12 | 26 | diverged (repo newer, 2026-11-16) | active | yes, root copy |
| `tew_gltf_export.py.bak_notextures` | Backup from the no-textures version. | 2026-11-11 | 0 | n/a | unlikely | yes, delete after confirm |
| `tew_lights.py` | Converts idLight records to KHR_lights_punctual. | 2026-11-11 | 9 | diverged | referenced | yes, root copy |
| `validate_glb.py` | Validates a `.glb` (uses `/home/claude/stage1` path, a Linux sandbox path). | 2026-11-11 | 20 | diverged (repo newer, 2026-11-15) | active | yes, root copy; fix path in repo copy |
| `TEW_MAP_PIPELINE_INDEX.md` | Reading index for the map pipeline (Nov 11); its first line now points to `tew_map_export/README.md`. | 2026-11-11 | 16 | no | superseded as entry point | yes, archive to `history/` after repo README is the index |
| `tmp_allpkgs.py` | Lists or scans every `base/*.tangoresource` package. | 2026-11-11 | not searched | n/a | unlikely (one-off probe) | yes |
| `tmp_allterr.py` | Writes terrain resources from the chapter 6 package to files. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_ap2.py` | Probe of `.areaprobe` header layout (run 2). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_ap3.py` | Probe of `.areaprobe` layout (run 3). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_apmat.py` | Probe of `.areaprobe` for transform matrices. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_b2.py` | Reads five byte offsets in `lmb_fort_terrainmeshb.lwo`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_bad.py` | Probes malformed offsets in `lmb_fort_terrainmeshb.lwo`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_bboxes.py` | Bounding boxes of LMB meshes around the chapter 6 start point. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_cell.py` | Lists all LMB magics in `cell_00_ng.lwo`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_cell2.py` | Reads four offsets in `cell_00_ng.lwo` (save-room cell). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_cover.py` | Which LMB meshes cover a render-unit box around the start. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_exestr.py` | Searches `EvilWithin.exe` for LMB, LPP and mesh strings. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_geo.py` | Lists geometry resources in the chapter 6 package. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_getlmb.py` | Extracts LMB resources to `dump/losing_grip/lmb_*.lwo`. | 2026-11-11 | not searched | n/a | unlikely (superseded by `tango_extract`) | yes |
| `tmp_idx.py` | Inspects index data of submesh 1 in `fort_terrainmeshb`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_lg.py` | Lists resources in the chapter 6 package. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_lmbhdr.py` | Prints the LMB header of `market_terrainmeshb`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_lmbscan.py` | Scans LMB files for submesh headers. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_lmbstr.py` | Extracts name strings from LMB files. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_mesh.py` | Mesh stats for three LMB files. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_meta.py` | Prints LMB header metadata (first four entries). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_metas.py` | Prints LMB header metadata (first six entries). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_ov2.py` | PIL 2D preview of LMB terrain in an x/y window. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_ov3.py` | PIL preview of market terrain meshes. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_ov4.py` | PIL preview of market terrain meshes (variant). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_overlay.py` | PIL visual overlay of LMB meshes. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_rooms.py` | Lists room resources in the chapter 6 package. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_sroom.py` | Extracts save-room LMB cells from the package. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_st12.py` | Lists `st12` stage resources. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_stats.py` | Stats across all LMB files (counts, errors). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_stream2.py` | Reads entries of the `losing_grip` `.streamed` file. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_sub.py` | Submesh parse for three LMB files. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_tail2.py` | Hex dump of bytes near the end of `fort_terrainmeshb.lwo`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_terr.py` | Extracts terrain resources to `dump/losing_grip`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_terrlist.py` | Lists terrain resource names. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_vtx.py` | Decodes vertices from `fort_terrainmeshb.lwo`. | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |
| `tmp_worldchunks.py` | PIL top-down of LMB meshes in an x/y window (test of the "baked world-space chunks" claim that the review rejected). | 2026-11-11 | not searched | n/a | unlikely (probe) | yes |

Note on the tmp rows: their purposes are read from the first code lines and file names, not from full docstrings (they have none). Confirm before deleting. Deleting in the connected folder needs the user's delete permission.

## Totals

- Root files: 102 = 74 `.py` (37 `tmp_*`, 37 other) + 5 `.bak` + 23 `.md`. Confirmed against the directory listing; every file has a row.
- Cleanup candidates: 37 `tmp_*.py`, 5 `.bak`, 13 root copies whose repo versions are newer, 6 root duplicates of identical repo docs, and 3 wrong or superseded root docs (`map_manifest_findings.md`, `resource_format.md`, `TEW_MAP_PIPELINE_INDEX.md` as entry point).
- Retirement decisions are for the user. Nothing here has been deleted or moved.

## Sources

- `Command_console/` directory listing and mtimes (2026-11-17 check)
- `git -C Command_console status` and `git log` (one commit, "First commit")
- `cmp` of same-named files against `tew_map_export/scripts`, `tew_character_export/scripts`, `tew_texture_import/scripts`
- cross-reference grep over repo docs and scripts (`grep -F`, excluding `dump/`)
- Script headers and docstrings (`hook/` and root)
