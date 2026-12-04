# Rebuild prompt: map placements (decl parser, entitysource parser, model resolver, placement filter)
Depends on: map_01_package_reader (its rules, steps 1-3, must pass first; the reader is re-written inside this run, code is not imported)   Run name: map_02_placements_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order (guide = pipelines/map_export_rebuild.md):
1. Guide step 4. Read with: formats/decl_material.md s.8a; formats/entitysource.md s.4b.
2. Guide step 5. Read with: formats/entitysource.md s.8, s.4a, s.4b, s.6 "Exclusions", s.6a; pipelines/map_export.md s.5, s.5.1, s.2.3, s.12 (MG3, MG4, K17, stage note); formats/tangoresource.md s.8 "Entity table lookup".
3. Guide step 7. Read with: formats/entitysource.md s.6 item 1a and "Animated" block, s.6 "Exclusions", s.6a; pipelines/map_export.md s.6 (MAPF-OI-41 fix note), s.12 (MG6, MG7, K14); formats/models.md s.2e.
4. For stage B only (the skip_material count): guide step 6, models.md s.4a and s.4b, but only the header, submesh name, material path and vertex count fields (full vertex decode is map_03).
5. Guide "Acceptance numbers": rows "Placements, stage A", "Records and stage A skip accounting", "glTF stage B".

Inputs: the 14 chapter packages in `<stock install>\base\` (inner_recesses once, for chapters 4 and 5); your own reader from map_01, written in this run (rules only). No reference_code.
Build:
- Decl parser (grammar of s.8a, including the `!` marker form) and the entityDef render-scale reader.
- Entity table locator and record parser (prefix, class header, end mark, entityDef, second transform, model-string scan, next-prefix search, resync).
- Model resolver: static (LWO to LMB, variants, tiers, LMB magic) and animated (md6 basename pool, md6def).
- Stage A filter in the s.5.1 order, with the skip reason for every record, the duplicate key, the baked axis and the `lmb_resource` / cache key per placement.
- Stage B: `skip_material` per submesh name over the placed meshes (LMB and MD6), giving used, skipped (skip_material or no_vertices).
Outputs (run folder): `placements\<package>.json` (rows: name, class, layers, model, resolved resource path, `cache_name`, origin_render, baked axis, scale, second transform where it differs, stage B flag); `stats\<package>.json` (the reason counts of s.5.1); `counts.json` with keys per package and total: `records`, `undecoded`, `stage_a_mesh`, `stage_a_foliage`, `non_render_class`, `other_drop_name`, `other_non_visual`, `excluded`, `no_model`, `duplicate`, `unresolved_model`, `ceiling_fans`, `stage_b_used`, `stage_b_skipped`, `stage_b_skip_material`, `stage_b_no_vertices`, and for ch6 `second_transform_differs` and `tag2_records`; BUILD_LOG.md.
Known traps (guide step in brackets):
- Stage A and stage B are different counts. 91,050 and 80,070 are stage A; 78,729 is stage B. The identity 91,050 = 78,729 + 10,980 + 1,341 is a stage B split and leaves out the 4,244 stage A skips [step 5].
- Without `is_visual_model` on LWO candidates (name contains clip, collisionmodel, col_, occluder, playerclip, cameraclip, monsterclip, vehicleclip or shadow) a build places 1,465 too many: 1,458 non-visual-only records plus 7 shadow proxies [step 5].
- LWO candidates are stable-sorted by `model_rank` (`_shadow` 9, `_l3` 3, `_l2` 2, `_l1` 1, other 0) and the first that resolves wins; first-in-list-order picked a different mesh on 1,389 matched records (1,381 LOD against base) [step 5]. md6 candidates only if no LWO resolves [step 5].
- Scale: read `scale` only from `edit.renderModelInfo` (a top-level read misses it: 11,011 scaled placements wrong), never `inertiaScale` (MAPF-BF-09), and take the `{...}` block after a `!` marker as the value (E-OI-15: the three ch9 sky domes need 10.0). Decl path is the exact lowercase `generated/decls/entitydef/<entity_def>.decl` in the chapter package; no `inherit` walk; missing decl = scale 1; a partial `{ z = 0.5; }` leaves other axes 1 [steps 4, 5].
- Axis is row-major, world = Mᵀ v + origin. Scale is baked per row (`axis[i] *= scale[i // 3]`); the duplicate key uses the PRE-scale axis rounded to 0.001, origin rounded to 0.1, and the resolved mesh basename lowercase [step 5].
- Prefix flag byte is 1..15, count <= 8; end mark at `class_off + size2`; name length excludes the NUL; the next-prefix search tests only 0x01 with windows 600 then 0x20000 [step 5].
- Second transform: tag BE u32 == 2 after the entityDef value; stored only when it differs from the header transform by more than 1e-4; placements use the FIRST transform [step 5].
- Class filter: keep list and drop list are prefix lists in s.5.1 step 2; `tngFuncKeyframed` passes only with `ceilingfan` in name or a model (36 placed); `tngVegetationEntity` is its own branch with no class, name, layer or exclusion checks, model = first `models` entry with an md6 base [steps 5, 10].
- Faveroom: name or layer only, not models (0 layer hits). Drop-name prefixes: common_game_prop, sroomitm, game_prop, item_, archive_ [step 5].
- Character md6 regex `^(pl|em|np|cp|am|ch)\d` includes cp and ch against DECISIONS (K17, CHR-O19 open); `_l1/_l2/_l3.md6` excluded for md6 candidates only [steps 5, 7].
- Resolver: wanted paths `generated/models/<stem><v>.bmodel` and `<stem><v>.bmodel` for v in none, `_ng`, `_l1`, `_l2`, `_l3`, then `<stem>.lwo`; no variants when the stem already ends in one of them or `_shadow`; candidates are all entries with a wanted basename in any folder; key = exact-path rank, then not-under-generated/models, then no LMB magic; lowest key wins, ties lowest entry index [step 7].
- Do NOT implement a decl-follow branch (dead code, MG6, MAPF-OI-42) [step 7]. md6def: only when the candidate list is empty; exact path `generated/decls/md6def/<stem lowercase>.md6.decl`, `mesh "..."` regex, basename lookup [step 7]. md6 `_ng` names are ordinary candidates and no folder is derived from the model string [step 7].
- Mesh cache key = LMB basename + first 12 hex of sha1 of the full resource path (`cache_name`); four basenames have two LMB entries (`ye_iron_plate_01_ng`, `kk_bed_00_ng`, `kn_mirror_00_ng`, `ye_tile_column_00`); record the resource per placement (MAPF-OI-41) [step 7].
- Stage B `skip_material`: name starts `textures/common/`, contains `clip`, `occluder` or `heathaze`, starts `materials/leaking/` or `materials/splatter/`, or contains `bloodshader`; the test runs on the lowercased name (case-insensitive, map_export.md s.5.1); applies to MD6 submeshes too (E-OI-2) [steps 5, 12].
- Not in KB: whether the 106 `no_vertices` skips include submeshes dropped only for non-finite vertices (the 1,341 split is derived from a build log, not from code); the `placements.json` row schema (only the rows of entitysource.md s.8 and the `placement_stats.json` keys are recorded).
Acceptance (counts.json against):
| number / criterion | expected |
|---|---|
| records / undecoded | 145,400 / 0 |
| stage A | 91,050 = 80,070 mesh + 10,980 foliage (foliage only ch9, 0 unresolved, 0 duplicates) |
| stage A skips | non_render_class 50,106; other (drop name) 1,822; other (non-visual only) 1,462; excluded 18 (16 model + 2 characters `em1001`, `em1002` in ch10); no_model 143; duplicate 799; unresolved 0; total before placement 4,244; sum with placed 145,400 |
| ceiling fans | 36 (3 per chapter in 12 chapters; none ch1, ch12) |
| stage B | 78,729 used; 1,341 skipped = 1,235 skip_material + 106 no_vertices; 14 of 14 chapters equal the manifests |
| per chapter | the table in pipelines/map_export.md s.2.3 (ch9: records 21,142; mesh 5,030; foliage 10,980; used 4,956; skipped 74) |
| ch6 | tag-2 second transform on 12,417 of 12,479 records; 38 differ at 1e-4 (the s.4a table says 39, K9 open) |
| ch9 scaled placements | 11,011 = 10,980 vegetation at 1.8 + 31 mesh at 0.5 to 10 (3 sky domes at 10.0) |

## Comparer
Follow prompts/_comparer_brief.md.
Reference: run the exporter's entity and placement steps per chapter into `reference\`: `python <Command_console>\tew_map_export\scripts\export_chapter.py --game <stock install> --all --textures off --no-lights --out <rebuild_test>\<run>\reference` (flags from pipelines/map_export.md s.2/s.3; `--out` is the batch root folder, and ~~single-chapter use not confirmed~~ → a single chapter writes exactly to `--out` (2026-11-25 confirmation, guide step 1; `export_chapter.py` l.482-483)). Compare `entities.json`, `placements.json`, `placement_stats.json` and the manifests' `placements`, `placements_used`, `placements_skipped` (the driver runs all nine steps, so a glb is written too; the stage B counts come from the manifests). Do not use `dump\` unless a fresh run is impossible, and say so.
Pass criteria:
| area | criterion |
|---|---|
| record count per package and 0 undecoded | exact, 145,400 in total |
| every reference placement present: name, class | exact (0 reference-only records, 0 rebuild-only records) |
| origin | within 0.01 render units |
| baked axis | within 2e-3 |
| chosen mesh (resolved resource, `cache_name`) | exact on all matched records; the 8 + 1 records the 2026-11-17 test left unexplained may reappear: TOLERATED only if they are the same records, listed |
| stage A reason counts | exact (table above) |
| stage B used / skipped / split | exact per chapter and in total |
| second transform (ch6) | 38 records, tolerance 1e-4 max element |
| scale | exact on the 11,011 scaled placements; sky domes 10.0 |
| duplicate key set | equal |

## History
| date | verdict | note |
|---|---|---|
| 2026-11-17 | not a pass: 92,515 placed against 91,050 (+1,465), 1,389 different LWO picks, no stage B; every reference placement reproduced. Gaps G1-G13 and B1-B5 filled; STATUS.md "Rebuild readiness" records a second build with all numbers matching; no separate history note for it | history/notes/rebuild_test_entitysource_2026-11-17.md |
| 2026-11-18 | E2E chapter 9 passes 1-3: stage A and B counts match from pass 1; scale (E-OI-3, E-OI-15) found and fixed in passes 2 and 3 | history/notes/rebuild_test_e2e_map_ch9_2026-11-18.md, ..._pass2_..., ..._pass3_... |
| 2026-11-25 | pass: third KB-only build, 14 chapters; all criteria match a fresh reference at record level (145,400 records; 0 origin/axis/mesh mismatches; 38 ch6 second transforms; 11,011 ch9 scales); gaps in `cache_name` string form, MD6 stage-B field, `N` regex and "printable" range closed | history/notes/rebuild_test_map_02_placements_2026-11-25.md |
