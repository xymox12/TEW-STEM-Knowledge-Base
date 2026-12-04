# Rebuild prompt: character reader (mesh reader, stored skeleton, bind pose, helper joints, bare skinned glb)

Depends on: map_01_package_reader (the package reader; if that prompt's output is absent, build the reader from [formats/tangoresource.md](../formats/tangoresource.md) s.8 as the 2026-11-17 reader test did)   Run name: char_01_reader_<date>

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md).

Read, in order (each step's "Read with:" line in [pipelines/character_export_rebuild.md](../pipelines/character_export_rebuild.md) names the topic sections; read those and nothing else):
1. Guide step 1, only if you build the package reader here: [formats/tangoresource.md](../formats/tangoresource.md) s.1-3, s.8; [formats/character_rig.md](../formats/character_rig.md) s.5.
2. Guide step 2: [pipelines/character_export.md](../pipelines/character_export.md) s.4, s.17.3, s.17.11 "Entity route and counts"; [formats/character_rig.md](../formats/character_rig.md) s.1, s.10, s.13.11.
3. Guide step 3: [formats/character_rig.md](../formats/character_rig.md) s.13.1, s.13.2, s.13.3 (decode part), s.13.10; [formats/models.md](../formats/models.md) "Character-side additions (2026-11-17)".
4. Guide step 4: [formats/character_rig.md](../formats/character_rig.md) s.4.1, s.13.4, s.13.6 (coat paragraph), s.13.12.
5. Guide step 5: [formats/character_rig.md](../formats/character_rig.md) s.13.5, s.13.4 (shared-bind check), s.13.12 rule 4, s.14.
6. Guide step 6: [formats/character_rig.md](../formats/character_rig.md) s.6, s.13.6 (helper roles), s.13.9; [pipelines/character_export.md](../pipelines/character_export.md) s.3 "Helper source names (CHR-O23)", s.17.10.
7. Guide step 9 (no textures): [formats/character_rig.md](../formats/character_rig.md) s.13.3 (slot order), s.13.6, s.13.12, s.14; [pipelines/character_export.md](../pipelines/character_export.md) s.17.5 (`HEADLESS`, rigged path), s.17.13.

Inputs: stock install `<stock install>\base\*.tangoresource` (the 14 main packages are read for payloads; the extra packages are presence only). Your own package reader, written in this run (the rules are those that `map_01_package_reader` tests; its outputs may be read as data only, builder brief). The three rig files (`rig/hierarchy_stored.json`, `rig/hinges_stored.json`, `hierarchy_search/package_inventory.json`) are NOT inputs of this build: they are not in the KB and cannot be regenerated from it; derive parents, order, matrices and roles from the meshes (guide step 9 box, prerequisites). No `reference_code` file is needed (no textures).

Build:
- Discovery over the 14 main packages: `_inventory`-style table of ids, meshes, spawns, assemblies (step 2).
- `.bmd6model` reader: header, name table, parent array, permutation, IBM, submeshes, vertices, weights (step 3).
- Stored skeleton per mesh and merged tree, tree order (step 4); bind pose, IBM', node matrices (step 5).
- Helper joints: parse the two `expressions` decls, apply the twist-swing rule to a posed driver, assign helper roles (step 6).
- Bare skinned glb (no textures, default materials) for `pl0000` (Sebastian), `pl9000` (Joseph), `em1000` (Laura), `np00xx` (Haunted default) (step 9).

Outputs (in `<rebuild_test>\char_01_reader_<date>\`): `characters.json` (table), `<id>\<id>_rigged.glb` for the four ids, per-id JSON of joints, parents, bind and skins, `helper_rules.json`, `counts.json`, `BUILD_LOG.md`. `counts.json` keys: `ids`, `ids_by_prefix`, `meshes`, `spawned`, `assembly_rows`, `pl0000_ng_bytes`, `pl0000_ng_joints`, `perm_len`, `nodes_body`, `nodes_head`, `nodes_union`, `shared_names`, `pl0000_vertices`, `pl0000_primitives`, `pl0000_triangles`, `pl0000_materials`, `pl0000_glb_nodes`, `skin_body`, `skin_head`, `helper_rules_body`, `helper_rules_coat`, `helper_rules_union`, `helper_rules_applied`, `helper_roles` (attach, unused, normalmap, deform), `bind_max_deviation`, `materials` (781 distinct material names in the table), `attachments` (10 attachment entries on 7 ids; both defined in [pipelines/character_export.md](../pipelines/character_export.md) s.4).

Known traps (each from a test pass; step = guide step):
- Vertex byte fields use the 32-byte stride (2026-11-29b, char_02 build 2): normal bytes at `off + 32*i + 20`, weight byte at `+23`, tangent at `+24`, joint ids at `+28` for vertex `i` (formats/character_rig.md s.3, "Stride"). Reading them as one contiguous block corrupts 48,071 of 48,093 normals and every joint set and weight while all counts stay correct; the map_06 2026-11-27b build made the same slip [step 3].
- Discovery scope and regex: the id group is `[^/]+` (an id regex of `[a-z0-9]+` drops the 33 underscore ids and gives 176); count over the 14 main packages (1,157 names), not 29 packages (332) and not plain ids only (237). A hard-coded Sebastian mesh list is not discovery (step 2; first build: 176 / 332).
- The first build also took 45,199 (all body submeshes) and 75,901 (body + head) as Sebastian's vertex count; 48,093 is the runtime composition: 13 `HEADLESS` body submeshes + 8 head submeshes minus `m_eye_screen` (step 3, 13.10; step 8 for the list).
- Name pool: `Package.name_of` is shifted; read entries by exact pool name (step 1). Helper sources are `generated/decls/md6def/pl/pl0000.md6.decl` and `pl0020.md6.decl`, not `pl/pl0000.md6` or the 4.8 MB `.bmn`; an existing `helper_drivers/` folder is used unchanged (step 6).
- Permutation: 167 bytes, ids 1..160 real, 7 padding (not 6); parent array at `0x5D + 40 x 8t`, an absolute locator before the name table; IBM at `bbox - 384t` (steps 3, 4).
- Weights: d == 2 is unfiltered and unaccumulated; d >= 3 nested decode with duplicates summed; id 0 or non-slot goes to `origin`. Glb slot order (CHR-O24): 2-joint vertices keep the stored order, 3- and 4-joint vertices sorted by weight descending, remainder on slot 0; the first KB build sorted 2-joint vertices too (step 9).
- Skeleton: the coat `pl0020` is not merged (219 = 161 + 79 - 21); body parent wins; sibling order is body-slot based, head-only names last (first difference at index 29); for an assembly the base default mesh is the master (CHR-O28, steps 4, 5, 9).
- Bind: 1/128 sits in the origin node matrix only, child locals are unit rotations, nodes carry `matrix` not TRS; `D` scales rows 0-2. The body bind is used for the 14 shared names that differ above 1e-4; a rebuild's own bind check is tautological and cannot see this (step 5, CHR-B02).
- Helper formula: arm raised 90 gives 44.998 (a linear shortcut gives 45.000); coefficient order `tw^s0 . sw^s1` (wrong order gives 0 where ~30 is expected); union 13 rules of which 12 apply to the rig (`sup_spine_00` is not in the body mesh) (step 6).
- Helper roles: for `pl0000` the vertex-count rule (13 attach with `origin` and without `attach_06`, 7 unused, 12 normalmap, 187 deform; 32 nodes with `tew_role`; `skin_joint` true on 20); for every other id the name rule `helper_role` only (`origin` has no role). Using the vertex-count rule on another id wrote `tew_role` on 21 nodes of em1100 where the reference writes 8 `helper:other` nodes and no role on `origin` (set pass 1; steps 6, 9).
- Glb layout: joint nodes in tree order, then mesh nodes (`body_mesh`, `head_mesh`), armature root LAST (`sebastian_rig` for `pl0000`, `<id>_rig` else); scene `TEW character (rigged)`; mesh names `<mesh>.md6mesh`; JOINTS_0 UNSIGNED_BYTE, WEIGHTS_0 UNSIGNED_SHORT normalised; skin joints in node-index order, membership by any nonzero index (step 9).
- `pl9000` is built from `pl9000_ng` (the DLC-only `pl9000.bmd6model` is not in the main packages) (step 2, 13.11).
- Positions: rigged `(YUP . v)/128` with identity mesh node; winding `(a, c, b)` (steps 3, 9).
- JOINTS_0 values are **skin-local indices into that mesh's `skin.joints`**, not global glTF node indices (2026-11-28 comparer; formats/character_rig.md s.14): on `pl0000` the first body-primitive vertex has `[19,53,84]` with weights `[32767,20480,12288]` (skin-local → `spine_02, r_shoulder, r_sup_upperarm_00`). Writing global node indices (`[19,111,142]`) leaves weights correct but binds 33,910 of 48,093 vertices to the wrong joints; for generic ids the two index spaces coincide (step 9).
- Damage submeshes are dropped for **every** id, not only Sebastian (pipelines/character_export.md s.17.5): a build that kept `pl9000_damage_c` wrote 17 primitives / 24,268 vertices / 40,015 triangles instead of the reference 16 / 24,129 / 39,797 (step 9).
- `skin_joint` is true iff the helper node is in a skin's joint list (formats/character_rig.md s.13.6), not a function of the role: on `pl0000` the role shortcut happens to give 20 true (attach 13 + unused 7), but on the generic path **all** helper nodes are true (pl9000 12/12, em1000 20/20, np00xx 32/32) (steps 6, 9).
- Assembly row names (2026-11-29 fix-round comparer): the part ids are sorted **together** as strings, slot representatives and extras alike (pipelines/character_export.md s.4). A build that reached 285 rows but wrote `np00xx__3018_0161_0261` / `np00xx__1001_0175_3077_3268` has 2 wrong row names against the reference `np00xx__0161_0261_3018` / `np00xx__0175_1001_3077_3268` (step 2).

Acceptance (guide numbers win; counts.json must carry each):

| Area | Number |
|---|---|
| Catalogue | 209 ids (pl 64, em 69, np 68, am 5, zz 2, zb 1); 1,157 meshes. If the entity route is built: 97 spawned (= ids with a non-empty `spawns`, exact rule in pipelines/character_export.md s.17.11), 285 assembly rows (209 + 76: np00xx 63, np10xx 7, np03xx 5, em0600 1; exact grouping **and row-name sort** in pipelines/character_export.md s.4), 781 distinct material names, 10 attachment entries on 7 ids (step 2) |
| `pl0000_ng.md6mesh` | 1,804,406 B; n = 161; permutation 167 bytes (ids 1..160 real); id 72 to `head`, 82 and 83 to `r_eye` and `l_eye`, 81 to `jaw`, 44, 45, 49, 50 to `r_foot`, `l_foot`, `r_toe`, `l_toe` (step 3) |
| Tree | body 161, head 79, union 219; 21 shared names; `spine_02` the only conflict; 160 of 160 body direct edges (step 4) |
| Bind | joint global x IBM = identity within 1e-4 on every skin; rigged vs unrigged max deviation 0.00e+00 over 48,093 vertices (step 5) |
| Helpers | 13 parsed (body 12, coat 12, union 13), 12 applied; static wrist 90 deg: `sup_forearm_00` 36 deg, `_01` 63 deg; arms raised 90: `sup_upperarm_00` 44.998 deg (step 6) |
| `pl0000` glb | 222 nodes (219 joints, 2 mesh nodes, root); 2 skins (149, 67); 21 primitives, 48,093 vertices, 55,094 triangles, 12 materials; 4 weights per vertex at most, sum 65,535 (step 9) |
| Other ids | pl9000, em1000, np00xx: every numeric field equal to the reference (counts, names, parents, bind, weights histograms and sums) |
| Reference worked values (2026-11-28 comparer, added so the next builder can self-check the gaps found in that pass) | `pl0000` body skin 149 joints (first `origin`, last `event_pos`), head skin 67 (first `origin`, last `temple_r`); body-primitive 1, material `pl00_clothes_c_ng`, vertex 0: skin-local JOINTS_0 `[19,53,84,0]` / WEIGHTS_0 `[32767,20480,12288,0]` = `spine_02` 0.5, `r_shoulder` 0.3125, `r_sup_upperarm_00` 0.1875. `spine_02` global bind (inverse of reference IBM, row-major): `[0.0078125,0,0,-0.008314507; 0,0,0.0078125,0.523133159; 0,-0.0078125,0,0; 0,0,0,1]`. Table row `np00xx__0053_0150_0250`: parts `np00xx_0053_ng, np00xx_0150_ng, np00xx_0250_ng`, slots 0/1/2, chapter 6, records 2, entity `ai/enemy/ph03/em0000_village/0000_normal`. Two further worked assembly names (2026-11-29 fix round): `np00xx__0161_0261_3018` and `np00xx__0175_1001_3077_3268` — all part ids sorted as strings, not slots first |

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: the existing exporter on the stock install, with `TEW_GAME_ROOT=<stock install>` and `TEW_WORK=<rebuild_test>\char_01_reader_<date>\reference\work` set in the environment, from `tew_character_export`: `python scripts/export_character.py --list` (209 rows; writes the table under the work folder, first run about 5 minutes for the package scan), then for each of `pl0000`, `pl9000`, `em1000`, `np00xx`: `python scripts/export_character.py --character <id> --textures off --rigged --no-render --out <run>\reference\out` (the 2026-11-17 reader test ran the exporter's own modules and, for `pl0000`, `export_character_rigged.py --character pl0000 --no-textures`; the CLI form above is derived from the KB flag list, not recorded as run for this purpose). For `pl0000` copy into the fresh work folder first, as inputs and not as reference outputs: `rig\hierarchy_stored.json` and `rig\hinges_stored.json` to `<TEW_WORK>\rig\`, `hierarchy_search\package_inventory.json` to `<TEW_WORK>\hierarchy_search\`, from the exporter's original work folder. With `--out` different from `TEW_WORK`, each step subprocess gets `TEW_WORK=<out>` (`export_character.py` `run` l.510-511), so the rigged step looks for `rig/hierarchy_stored.json` under `<out>`: also copy the two rig files to `<out>\rig\` (2026-11-28 comparer: `pl0000` stopped with "hierarchy JSON is missing" until this was done). (default `<Command_console>\dump\characters`; exact file locations: not in KB). Without `hierarchy_stored.json` the `pl0000` rigged step stops. The other three ids need none. On `main` an absolute `--out` can double the path (CHR-B24): if the glb is not under `--out`, look under `TEW_WORK`. glb bytes depend on the PNG encoder (guide step 8, `pipelines/character_export.md` s.9a); this build has no images, so compare content anyway: glTF JSON minus buffers and accessor data.

Pass criteria:

| Area | Criterion |
|---|---|
| Table | ids, ids by prefix, meshes, spawned, assembly rows equal to the reference `_inventory/characters.json` |
| Mesh fields | per mesh: vertex and index counts, submesh and material names, bboxes, position and index sha256 equal (all 18 meshes of the four ids) |
| Skeleton | joint names, parents, node order equal; 219 nodes for `pl0000`; max matrix diff 0.0 (tolerance 1e-6) |
| Bind and skins | IBM max diff 0.0; skin joint lists and order equal (149 / 67 on `pl0000`); bind error <= 1e-4 |
| Weights | per-vertex joint sets and weights equal on 48,093 vertices; slot order equal (TOLERATED only if the joint sets and weights are equal, and then record the count; on `pl0000` this is unconfirmed since the CHR-O24 rule, guide step 9) |
| Glb structure | node count and names (`body_mesh`, `head_mesh`, `<id>_rig` last), scene name, mesh names `<mesh>.md6mesh`, accessor types (JOINTS_0 u8, WEIGHTS_0 u16 normalised), counts (21 / 48,093 / 55,094 / 12 on `pl0000`) |
| Helper metadata | `tew_role` and `skin_joint` on helper nodes equal by name (32 nodes, 20 `skin_joint` on `pl0000`; generic ids: name rule only, `origin` without a role) |
| Helper rules | 12 / 12 / 13 parsed rows; arm-raised 44.998 deg |
| Positions | rigged world positions equal unrigged-reference world positions (max diff 1e-6) |

## History

- 2026-11-17: KB-only reader rebuild (pl0000, pl9000, em1000, np00xx) vs the exporter's own code. Every compared numeric field equal; differences representation only. The build itself got 176 ids / 332 meshes and 45,199 vertices before the gaps were filled (`history/notes/rebuild_test_character_reader_2026-11-17.md`).
- Second build: [STATUS.md](../STATUS.md) records that all acceptance numbers matched (209 ids, 1,157 meshes, 219 nodes, 48,093 vertices, helpers 12/12/13). Not in KB: a note or run folder for that second build (the history note above covers the first only).
- Steps 2-6 and 9 were exercised again, inside the full builds of pl0000 (passes 1-4) and the five-id set (passes 1-2), 2026-11-18: geometry, node tree, skins and weight values PASS in all of them (`history/notes/rebuild_test_e2e_char_pl0000_2026-11-18.md` and the following passes; `rebuild_test_e2e_char_set_2026-11-18.md`, `rebuild_test_e2e_char_set_pass2_2026-11-18.md`).
- Open: helper drivers applied to a pose were not rebuilt in the first test (G3); the Blender 207-bone check is a user GUI run (B4).
- 2026-11-29 (fix round): [note](../history/notes/rebuild_test_char_01_reader_2026-11-28.md#fix-round-2026-11-29) — the builder's four corrected criteria re-compared against the reused `release-fixes` @ `29c0672` reference: `pl9000` mesh fields, JOINTS_0 skin-local on all four ids and generic `skin_joint` now PASS; table counts PASS (97 spawned, 285 rows) but 2 of 285 assembly **row names** still FAIL. Skeleton, bind/skins, weights, glb structure, helper rules and positions unchanged (PASS); no new tool bug (CHR-O43 still open, 226 rows). KB tightened on assembly-name sorting, attachment-entry wording and `counts.json` keys; another cold build is needed.
- 2026-11-29 (fix round 2): [note](../history/notes/rebuild_test_char_01_reader_2026-11-28.md#fix-round-2) — the builder fixed only the table step (part ids sorted together as strings). Full table re-compare against the reused `release-fixes` @ `29c0672` reference: ids 209, prefixes 64/69/68/5/2/1, meshes 1,157, spawned 97 and all **285 assembly row names** (209 defaults + 76 extras) now equal, including the two counterexamples `np00xx__0161_0261_3018` / `np00xx__0175_1001_3077_3268`. Every other criterion unchanged (PASS); mesh fields TOLERATED for float32 signed zero only; every acceptance row, including "Reference worked values", PASS. No KB gap, no new tool bug (CHR-O43 still open, 226 rows). **char_01 now passes; no further cold build needed.**
