# Repo docs migration log, 2026-11-17

Scope: `docs/*.md` of `tew_map_export` and `tew_character_export`, excluding `*.prev*.md` (left untouched). Classes from `repo_docs_classification.md`.
Snapshot check: all 34 files matched `history/repo_docs_2026-11-17` byte-for-byte (cmp), so no `.2` safety copies were needed.
KB target method: `grep -l` of the doc filename across `formats/`, `engine/`, `pipelines/`, `experiments/`. Every doc was cited by at least one topic file.

| Repo | File | Action | KB target(s) | Lines before | Lines after |
|---|---|---|---|---:|---:|
| tew_map_export | README_vt_extract.md | unchanged (b) | formats/virtual_textures.md | 93 | 93 |
| tew_map_export | envarea_format.md | stub (d) | formats/lights.md; formats/probes_envareas.md | 50 | 6 |
| tew_map_export | export_chapter.md | unchanged (b) | formats/lights.md; pipelines/map_export.md; pipelines/viewers.md | 622 | 622 |
| tew_map_export | export_gui.md | unchanged (b) | pipelines/map_export.md; pipelines/viewers.md | 94 | 94 |
| tew_map_export | light_format.md | stub (d) | formats/lights.md; formats/probes_envareas.md; engine/layers_state.md | 121 | 6 |
| tew_map_export | map_manifest_findings.md | stub (a) | formats/decl_material.md; formats/entitysource.md; formats/probes_envareas.md; formats/save_zwei.md; formats/tangoresource.md; pipelines/live_tools.md; experiments/early_investigations.md | 95 | 5 |
| tew_map_export | map_obj_export.md | split (c) | pipelines/map_export.md; experiments/early_investigations.md | 157 | 94 |
| tew_map_export | material_notes.md | stub (d) | formats/decl_material.md; formats/tangoresource.md | 76 | 6 |
| tew_map_export | md6mesh_format.md | stub (d) | formats/character_rig.md; formats/models.md; formats/tangoresource.md | 76 | 6 |
| tew_map_export | pages_decoder_api.md | stub (d) | formats/decl_material.md; formats/virtual_textures.md | 227 | 6 |
| tew_map_export | pages_decoder_ghidra_plan.md | stub (e) | formats/virtual_textures.md | 204 | 6 |
| tew_map_export | pages_format.md | stub (d) | formats/tangoresource.md; formats/virtual_textures.md | 194 | 6 |
| tew_map_export | pages_re_names.md | stub (d) | formats/virtual_textures.md | 101 | 6 |
| tew_map_export | pkg_entities_format.md | stub (a) | formats/entitysource.md; formats/lights.md; formats/save_zwei.md; formats/tangoresource.md; engine/layers_state.md; experiments/early_investigations.md | 362 | 5 |
| tew_map_export | probe_format.md | stub (d) | formats/probes_envareas.md; formats/tangoresource.md | 86 | 6 |
| tew_map_export | resource_format.md | stub (a) | formats/probes_envareas.md; formats/tangoresource.md; experiments/early_investigations.md | 678 | 5 |
| tew_character_export | character_export.md | split (c) | pipelines/character_export.md; formats/character_rig.md | 212 | 73 |
| tew_character_export | character_gui.md | unchanged (b) | pipelines/character_export.md | 72 | 72 |
| tew_character_export | character_notes.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 452 | 5 |
| tew_character_export | character_table.md | unchanged (b) | formats/character_rig.md; pipelines/character_export.md | 106 | 106 |
| tew_character_export | checkpoint5.md | stub (e) | formats/character_rig.md; pipelines/character_export.md | 25 | 6 |
| tew_character_export | cp5_cpu_render_fallback.md | stub (e) | formats/character_rig.md; pipelines/character_export.md | 32 | 6 |
| tew_character_export | helper_drivers.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 457 | 5 |
| tew_character_export | hierarchy_search_decls.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 137 | 5 |
| tew_character_export | hierarchy_search_encodings.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 68 | 5 |
| tew_character_export | hierarchy_search_plan.md | stub (e) | formats/character_rig.md; pipelines/character_export.md | 91 | 6 |
| tew_character_export | hierarchy_shared_joints.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 40 | 5 |
| tew_character_export | hierarchy_stored.md | split (c) | formats/character_rig.md; pipelines/character_export.md | 114 | 22 |
| tew_character_export | hierarchy_stored_export_verification.md | stub (e) | formats/character_rig.md; pipelines/character_export.md | 168 | 6 |
| tew_character_export | name_pool_fix.md | stub (d) | formats/character_rig.md; pipelines/character_export.md; experiments/early_investigations.md | 103 | 6 |
| tew_character_export | rigging_report.md | split (c) | formats/character_rig.md; pipelines/character_export.md | 1052 | 89 |
| tew_character_export | stage9_regression.md | stub (e) | formats/character_rig.md; pipelines/character_export.md | 67 | 6 |
| tew_character_export | stored_pose_comparison.md | split (c) | formats/character_rig.md; pipelines/character_export.md | 103 | 17 |
| tew_character_export | viewer_finger_curl.md | stub (a) | formats/character_rig.md; pipelines/character_export.md | 48 | 5 |

README.md (both repos): one line inserted after the H1; nothing else changed.

Notes:
- `cp5_cpu_render_fallback.md` (e) had a PowerShell run command (line 24); it is stubbed with the file. Original in the snapshot.
- `checkpoint5.md` (e): the 'decision goes to DECISIONS.md' step was not done; no `hierarchy_stored` entry was found in `DECISIONS.md`. The stub cites only the topic files.
- Split files keep how-to content verbatim (commands, flags, output paths). Cut knowledge sections were replaced by a note with the two paths.
- `rigging_report.md`: under each section, only the PowerShell command blocks and the paragraph above each were kept; all other text was cut.
- `stored_pose_comparison.md`: kept the reproduce command and the output description; the pose table and all results were cut.
- `hierarchy_stored.md`: kept the first sentence of the intro and the Export command section.
- `character_export.md`: kept Per-character layout and Validation and renders; cut Listing, Selection, Materials, Skeleton and skins, Attachments, Coverage cut-outs and Helpers.
- `map_obj_export.md`: kept Quick start, Options and Adding another chapter; cut Units and axes, What the OBJ contains, What is deliberately not exported and Implementation notes.
