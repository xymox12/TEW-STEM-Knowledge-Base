# Entity table (`.entitysource`) inside a chapter package

Summary. Each story-chapter package carries one entity table, `generated/maps/root/chapter/<map>.entitysource`
(payload `00 00 00 05`, starts with `idWorldspawn`). It is a chain of records: a prefix block (layers, sync,
sizes), a body (class, origin, axis, name, `entityDef`, spawn args, optional second transform, model list), and
an end mark. Decoded by `pkg_entities.py` with 0 undecoded records in all 14 packages. It replaces the save
route (`save_zwei.md`) as the source of placements. Model resolution and the glTF transform rules are below.

Evidence tags used: [data] checked on shipped files, [static] exe, [in-game], [assumption].

## 1. Finding and header

- Find by content (see `tangoresource.md` 3). Chapter 6: package directory entry 31, 9,899,845 B decompressed.
- Header [data, pkg_entities_format 2]:

```
0x00  u32 BE  version = 5
0x04  u32 BE  header_count      (chapter 6: 0x3E6E = 15,982; NOT the record count)
0x08  record 0 prefix block (first byte 0x01 in packages; nLayers = 0 for record 0)
```

- `header_count` is a map-level constant that also appears in the save snapshot. It is not the record count (12,479
  records in chapter 6) and does not match `idInstanceEntity`, `idReferenceMap` or prefab counts. Purpose unknown
  [open].

## 2. Record framing

```
prefix (belongs to the record whose class string follows)
  u8  flag      0x01 / 0x02 in packages; 0x03 / 0x04 in save snapshots (meaning unknown)
  u8  unk1 ; u8 unk2 ; u8 0,0,0
  u8  nLayers
  nLayers x { u32 LE len ; char layer[len] }       layer names belong to THIS record
  u32 BE 0xC0C47BBD            prefix sync
  u32 BE size1                  = size2 + 16
  u32 BE size2                  = distance from class string start to end mark

body
  u32 LE classLen ; char class[classLen]           no NUL
  f32 BE origin[3]              render units (128 render units = 1 map unit)
  f32 BE axis[9]                row-major, see 4
  u32 LE nameLen ; char name[nameLen] ; 0x00
  u32 LE 9 ; "entityDef" ; u32 LE n ; value        always the first key/value pair
  ... class schema block (not decoded; models found by scanning strings)
  [key/value pairs: u32 LE len + key, u32 LE len + value]  spawn args
  optional second transform (see 5)
  u32 BE 0xD7BDC47D            end mark
```

- Chain: the decoder reads the class, takes `size2` from the prefix before it, jumps to the end mark, then parses the
  next prefix. Chapter 6: 12,479 records, last end mark = EOF-4 [data].
- After an `idLightProbeArea` / `idEnvArea` end mark, an extra big-endian u16 array (up to ~4.2 kB) can precede the
  next prefix; `_find_prefix()` searches forward [data].
- `entityDef` is present in all 12,479 chapter-6 records and in every record of the other 13 packages [data].
- Keys seen in chapter 6: `entityDef` 13,213; `sound` 3,549; `particleTNG` 1,450; `damage` 198; `material` 194; `fx` 182;
  `md6Def` 162; `talkScript` 145; `inventoryItem` 120; `volumeLight` 102; plus `weapon`, `ammo`, `lightpos`,
  `aas_monster48`, `health`, `tutorial`, and others [data].

## 3. Entry-level counts

| chapter | records | classes | layers | no-model records | non-unit axis | shear | 2nd transform differs |
|---|---:|---:|---:|---:|---:|---:|---:|
| an_emergency_call | 12,243 | 129 | 33 | 1,993 | 2 | 1 | 36 |
| remnants | 8,138 | 142 | 63 | 2,427 | 0 | 0 | 28 |
| claws_of_the_horde | 5,431 | 148 | 66 | 2,436 | 0 | 0 | 36 |
| inner_recesses | 13,908 | 214 | 109 | 5,718 | 0 | 1 | 67 |
| losing_grip_on_ourselves | 12,479 | 190 | 94 | 5,201 | 10 | 33 | 38 |
| the_keeper | 8,127 | 158 | 61 | 3,636 | 0 | 0 | 110 |
| a_planted_seed_will_grow | 5,186 | 132 | 58 | 2,211 | 0 | 0 | 76 |
| the_cruelest_intentions | 21,142 | 202 | 72 | 4,735 | 3 | 2 | 108 |
| casualties | 10,434 | 154 | 78 | 2,725 | 0 | 0 | 48 |
| reunion | 11,024 | 163 | 70 | 4,491 | 1 | 1 | 23 |
| the_ride | 6,584 | 102 | 20 | 1,041 | 0 | 0 | 19 |
| the_craftsmans_tools | 8,578 | 186 | 65 | 3,599 | 0 | 0 | 58 |
| ulterior_motives | 8,878 | 165 | 59 | 3,177 | 0 | 0 | 47 |
| an_evil_within | 13,248 | 183 | 98 | 4,185 | 1 | 0 | 108 |

[data, pkg_entities_format 10]. No record format differs between chapters. "No model" is only logic, light, sound and
target classes; no visual class lacks a model in any package.

## 4. Axis, scale and transforms

- The axis is row-major and the engine applies `world = Mᵀ · v + origin`. In code: rows, `world = M.T @ v + origin`.
  ~~Axis applied as column vectors (`--axis-mode cols`, default in 2026-11-11 notes)~~ → rows (2026-11-11, commit
  message in `save_entity_pipeline.md`; fileroom renders). The `cols` mode is wrong for 90-degree rotations (180-degree
  flip) even though bounding boxes match.
- glTF node matrix: `YUP @ [Mᵀ | origin/128]`; a non-unit or sheared axis is kept exactly (36 scaled/sheared nodes in
  chapter 6, max position error 0) [data, pkg_entities_format 7].
- Chapter 6: 10 records have non-unit rows; 33 are non-orthogonal (`|cos| > 1e-4`; 23 with `|cos| > 1e-3`). Largest real
  shear: `fort_prop_static_mo_rock_08_83` (max |cos| 0.504). glTF TRS cannot express shear, so viewers that decompose
  the matrix approximate those nodes. `tew_gltf_export.py` prints the count at export time [data].
- `√2` scale (1.4132) on three `st21_gd_obj_snipe_lamp_1*` records [data].

### 4a. Second transform (spawn/initial state)

When the u32 after the `entityDef` value is `2`, a second `origin[3] + axis[9]` follows. Chapter 6: tag 2 on ~~12,416~~ → 12,417 of
12,479 records [data] (2026-11-17, ent2 build log K1; agrees with the 62 other-tag records in the table note below).

| group | count | difference | save matches |
|---|---:|---|---|
| `idNpc*`, `idEnemy*` | 34 | origin z by 0.25 | first |
| `idVillage_CenterGate` | 2 | origin z by 200 / 300 | first |
| `idDoor_Parametric` | 2 | one axis element by 1.0 | save has no row |
| `idDamageable_DoorBolt` | 1 | one axis element by 0.999 | save has no row |

Difference test as coded (2026-11-17, `pkg_entities.py` `decode_payload`): the record differs when the largest absolute element difference between the second and the header transform is above 1e-4 (origin and axis tested separately). Chapter 6 by that test: 38 records (`dump/pkg_entities/ch6_pkg_stats.json`, `second_transform_differs`). A bit-exact test would store 205 more (float noise). The table above sums to 39 and is not reproduced at the same threshold (K9, open). Reconfirmed 2026-11-25 by the map_02 rebuild comparison: a fresh reference `entities.json` has exactly 38 rows with `spawn_origin_render`/`spawn_axis` in ch6, the builder's own decoder also has 38, and all 38 values agree (0 mismatches at 1e-4); K9 stays a documentation-only discrepancy.

Rule: **placements use the first (class header) transform**. The second is reported as `spawn_origin_render` /
`spawn_axis` when it differs [data]. Its exact meaning (spawn pose vs open/closed state) is open.

### 4b. entityDef render scale (`renderModelInfo.scale`)

- A render scale in `renderModelInfo` is baked into the axis: row `i` x `scale[i]` [data, save_free_entities_finding, 2026-11-16].
- **Where the block sits (2026-11-18, E2E test A):** in the entityDef decl the block is nested: `edit = { renderModelInfo = { model = ...; scale = { x = 1.8; y = 1.8; z = 1.8; } } }` (`environment/plant_grass/sd_sunflower.decl`). A top-level read misses it. The rebuild read only the top level and wrote scale 1.0 for all 11,011 scaled placements (10,980 vegetation at 1.8, 31 mesh placements at 0.5 to 10). Read the path `edit.renderModelInfo.scale` (as coded the exporter does not walk a path: it takes the first `renderModelInfo` in the decl text and its first `{` block, and the two agree when the word occurs once; a second occurrence is unchecked, proposed MAPF-OI-57) (2026-11-25, cold-read resolver, second pass) [data; the other top-level `renderModelInfo` location is not checked against all 881 entity defs].
- **Marker form `renderModelInfo = !` (2026-11-18, E-OI-15).** The block may follow a `!` token: `renderModelInfo = ! { model = ...; scale = { x = 10; y = 10; z = 10; } }`. The `!` is a marker, not the value. Both sky-dome decls use it: `environment/sky/overcast_hdr_1` and `environment/sky/sunset_hdr_1` (scale 10 on all three axes; `inherit = "func/static"`, `expandInheritance = false`). The lookup is by the placement's own `entity_def` at `generated/decls/entitydef/<entity_def>.decl` in the chapter package, first match; the `inherit` parent is not walked (`build_placements.py` `entitydef_scale`, `render_scale_from_decl`). How the exporter copes (2026-11-25, cold-read resolver): it has no tokenizer for entityDef decls. `render_scale_from_decl` (`build_placements.py` l.85-110) finds the first `renderModelInfo` in the text, takes the first `{` after it (so the `!` is simply skipped), brace-matches that block, and applies the regex `(?<![A-Za-z0-9_])scale\s*=\s*\{\s*x\s*=\s*N\s*;\s*y\s*=\s*N\s*;\s*z\s*=\s*N` to it (`_SCALE_RE` l.81-82, search l.109); no match gives `None`, which `entitydef_scale` turns into `[1,1,1]`. A parser built on the generic grammar (decl_material.md s.8a) must reach the same result: treat `!` as a bare-word token and, when a key's value is `!` and the next token is `{`, take that block as the value. A `!` followed by something other than `{` is not observed in the records the KB lists [assumption]. A parser that takes `!` as the value and then skips the `{` puts `scale` in the parent `edit` dict and returns 1.0. That is the rebuild's `decl.py` `_block` and `render_scale`. Evidence: the reference glb has matrix column length 10.0 on the three sky-dome nodes (`st07_prop_season1_environment_sky_overcast_hdr_1_1`, `sroomflower_environment_sky_sunset_hdr_1_1`, `sd_boogeyman_light_environment_sky_sunset_hdr_1_1`); the rebuild has 1.0 [data, ch9 pass 2, `compare/results_struct.json`]. Reach: 19 entity defs in 17 of the 29 base packages carry the marker with a non-unit scale that the rebuild misreads (KB-only parse of every `entitydef` decl, 2026-11-18). The other 16 sky domes use the unmarked form and match.
- Genuine uses: vegetation `tngVegetationEntity` 1.8x (10,980 sunflowers, `bg/bg0516.md6`); sky domes 10x (19).
  From the fileroom review (2026-11-16): notes 2x (137), upgrade items 0.7-1.5x (160), trap parts 1.25x (58),
  bus cars 2x (14, ~8.4 m, to eyeball), break cars 1.2x (26), test key items 0.5x (6).
- **Correction (2026-11-16, commit f62a7ce):** the "gimmicks 2x" (66 IV stands, `bg0130`) and "haystacks 5x"
  (50, `bg0530`) were a regex bug. `build_placements.py` matched `scale = {...}` anywhere in the decl, including
  `inertiaScale` in the physics block. ~~IV stands 2x, haystacks 5x~~ → scale 1 (`render_scale_from_decl` now reads
  only the `renderModelInfo` scale). User confirmed the IV stand is right.
  The `N` in the scale regex above is `[-+0-9.eE]+`: an optional sign, decimal point and/or exponent are accepted ([code, `build_placements.py` `_SCALE_RE` l.81-82], 2026-11-25, rebuild test). It is not a plain integer; no shipped decl uses a negative or exponent form, so the acceptance counts do not distinguish them.
- **Partial scale tables.** `scale` may be written as named axes, `{ x = ; y = ; z = }`, and may be partial (`{ z = 0.5; }`). ~~A missing axis defaults to 1.~~ → the code does not do that (see "Code limit" below; MAPF-OI-52). Of 310 decls with the named form, 10 are partial; no chapter record uses a partial one [data, ent2 build log G10 and K2, 2026-11-17]. Code limit (2026-11-25, cold-read resolver): the exporter's regex needs `x`, `y` and `z` all present in that order, so a partial table gives scale `[1,1,1]` for all axes, not just the missing ones (`build_placements.py` l.81-82, 109); harmless for the 14 chapters, differs from the per-axis rule above only for a decl no record uses (MAPF-OI-52, open; follow the code) (2026-11-25, cold-read resolver, second pass).

- **Node matrix carries the scale (writer rule, 2026-11-17).** The scale stays in the node matrix: it is not normalised, and the writer does not adjust mesh normals for it (`map_export.md` s.11). ch8 has 13 placements with an entitydef scale (`report.md`, `entitydef_scaled_placements=13`). A rebuilt glb's node matrices equal the exporter's to within 4.95e-7 on all 2,619 nodes, and its mesh normals agree to 1.2e-7 [code `tew_gltf_export.py` `transform()` in `main()`; data, rebuild test 2026-11-17].
### 4c. Visibility and state

- **No visibility spawn arg is serialised.** `startOff`, `hidden`, `spawnflags` and `startOn` occur 0 times in all 14
  payloads (the exe has `startOff`, 7 occurrences, not serialised here) [data].
- State comes from three other places [data]:
  1. **Layers**: a record exists only while one of its layers is active. In chapter 6, 1,462 of the 1,579 package-only
     placements are in layers not active at save time.
  2. **Variant entities** with distinct names: `..._break`, `..._open`, `..._closed` (chapter 6: 63 `_break`, 84 `_open`,
     1 `_closed`). Example: `fort_prop_pre_gondola_1_gondra_break`.
  3. **Second transform** (4a) and `idTarget_HideController` (76 records in chapter 6). See `engine/layers_state.md`.

## 5. Layers

- A layer list belongs to the record that follows its prefix (not the previous one) [data].
- Layer names are `mapcontrol/<area>/<sub>` and similar, e.g. `mapcontrol/fort/field_b`, `mapcontrol/saveroom_control/saveroom_base`.
- The package's layer set is authored, the save's is runtime-derived and can differ for the same entity (e.g.
  package `mapcontrol/fort/field_b_01` vs save `mapcontrol/fort/field_b`). Use the package for placements.
- `fileroom_body_ng` carries `saveroom_base`; it is not layerless (correction, fileroom review 2026-11-16).
- Exporter behaviour: placement and light export do not filter by layer unless `--layer` / `--split-by-layer` is passed
  [data, fileroom review].

## 6. Model resolver rules

Model paths in spawn args are `models/A/B.lwo` (or `.md6`, or decl paths). Stored names are *paths*, not files.

Static (`.lwo` path):
1. `models/A/B.lwo` -> `generated/models/A/B.bmodel`. Candidate order: the base name, then `_ng`, `_l1`, `_l2`, `_l3`; a stem that already ends in `_ng`, `_l1`, `_l2`, `_l3` or `_shadow` is not varied. Within the candidates, an exact path match beats a `generated/models/` match, which beats any entry with the LMB magic (~~trying `_ng`, then `_l1`...~~ → this order, 2026-11-17). [code, export_save_area_obj.py `resolve_entry` l.125-151, `_pick_entry` l.96-119, `_SUFFIX` l.122]
1a. **Resolver as coded (2026-11-17, `resolve_entry` and `_pick_entry`).** Wanted paths: `generated/models/<stem><v>.bmodel` (only for `models/` paths) and `<stem><v>.bmodel` for each variant `v` in the order none, `_ng`, `_l1`, `_l2`, `_l3`, then `<stem>.lwo`. The variant list is not added when the stem already ends in one of `_ng`, `_l1`, `_l2`, `_l3` or `_shadow`. Candidates are every package entry whose basename equals a wanted basename, in any folder (a basename index). Each candidate gets a key: its position in the wanted list if its full path matches exactly (else "not found"), then "not under `generated/models/`", then "no `\x18LMB` payload". The lowest key wins; ties go to the lowest package entry index. Plain tiers: (a) exact full path, base variant first; (b) same basename in another folder, `generated/models/` first, then lowest index. Variant basenames (`_ng`, `_l1`, ...) from other folders compete in tier (b) as equals. [code `resolve_entry`, `_pick_entry`]. Corrects the earlier summary "exact path, generated path, LMB magic" (kept as the key order; the basename tier (b) was missing). **Worked example (2026-11-27 builder GUESS; [code, `export_save_area_obj.py` `resolve_entry` l.133-143, `model_rank` l.271-281]):** for `models/envobjects/kanouchi/mansion/kn_iz_window_01.lwo` the stem is `models/envobjects/kanouchi/mansion/kn_iz_window_01` and the first wanted path is `generated/models/envobjects/kanouchi/mansion/kn_iz_window_01.bmodel` — `generated/` + the **whole** stem, i.e. one `models/`, not `generated/models/models/...`. A rebuild that double-prefixed lost the exact-path tier for every `models/` LWO and chose the lower-index `kn_iz_window_01_l1.bmodel`; the fresh ch9 reference uses the base mesh, and 5 ch9 models were wrong (`kn_iz_window_01`, `throw_bottle_1`, `throw_bottle_2`, `ye_door_lock_01`, `ns_tree_fallen00`; 6 primitives, POSITION delta up to 0.66). [data, `<rebuild_test>\map_06_full_exporter_2026-11-27\comparer\report.json`]
2. LOD selection prefers `_ng` / base over `_l1`, `_l2`, `_l3`, `_shadow` [data, save_entity_pipeline]. Coded as `model_rank` in s.6a.
3. `resolve_entry`: exact path first, then an LMB payload. ~~If only a decl is found, follow its `model` or `lodmodel[n]`
   (e.g. `mo_gravewall_01` ships only `_l1`).~~ → the decl-follow branch is unreachable (code correction below; `_pick_entry` returns only LMB-magic entries) (2026-11-24, review). Twelve basenames exist twice in the package (an entityDef decl under
   `environment/st/...` and the LMB under `models/...`) [data, save_entity_pipeline 2026-11-11].
   **Code correction (2026-11-17):** the decl-follow branch in `extract_lmb` (`export_save_area_obj.py` l.222-229) is unreachable in the current pipeline (verified 2026-11-17 by reading `_pick_entry`, which returns only LMB-magic entries). `resolve_entry` is called with the package, so `_pick_entry` keeps only entries whose payload starts with the LMB magic, and a decl never reaches `extract_lmb`'s decl branch. The 12 duplicate basenames therefore resolve to the LMB entry by the magic filter, not by the decl rule. [code, export_save_area_obj.py l.96-119, 222-229]

Animated (`.md6`), coded 2026-11-17 (`extract_md6`; the earlier three-step list was ~~exact `.bmd6model`, then `<stem>_ng`, then md6def mesh line~~ and is refined below):
- Stem = model path up to `.md6`, `.md6mesh` or `.lwo` (lowercase compare). Wanted paths: `generated/models/<stem>.bmd6model`, `<stem>.bmd6model`, `<stem>.md6mesh`.
- Candidates = basename index (any folder) of `<base>.bmd6model`, `<base>.md6mesh`, and of `<base>_ng.bmd6model`, `<base>_ng.md6mesh`. The `_ng` names are always candidates, in the same pool as the base names, not a fallback.
- Selection = the same key as static (full-path rank, `generated/models/` first, lowest entry index), with magic `\x1a6MM`. **No folder is derived from the model string**; a folder only ranks an exact path (corrects the rebuild guide's G4 idea).
- Cache file = entry basename without extension + `.md6mesh`.
- Only when the candidate list is empty: the md6def decl at the exact path `generated/decls/md6def/<stem lowercase>.md6.decl` (exact folder, not basename; corrects G5). Its `mesh "..."` line gives a basename (without `.md6mesh`), looked up as `<base>.bmd6model` or `<base>.md6mesh` in the basename index.
- `build_placements.resolve_md6` is the function the placement loop calls for md6 models (mesh and vegetation alike); it calls `extract_md6` first. Its legacy branch (decl found by basename `<base>.md6` in any folder) runs only when `extract_md6` returns nothing (2026-11-25, cold-read resolver). It was not instrumented; the rebuild test did not need it for the 14 packages. [code `extract_md6`, `build_placements.resolve_md6`; data: 14 packages, 0 unresolved] **Builder GUESS (2026-11-27):** the map_06 rebuild omitted the basename fallback entirely (`tew_placements.Resolver.resolve_md6` l.96-140); this matches the outcome for ch9, where the fresh reference also has `skipped_unresolved_model = 0` and 10,980 vegetation models resolve through `extract_md6`. The coded branch still exists (`build_placements.py` l.197-218); omitting it is a permitted shortcut, not evidence that the code lacks it. [code + data, builder BUILD_LOG and reference `placement_stats.json`]

Exclusions:
- Character md6s are excluded from the map export by basename: `^(pl|em|np|cp|am|ch)\d` (code `CHAR_MD6`; this includes `cp` and `ch`; ~~which DECISIONS does not treat as characters~~ → DECISIONS 2026-11-14 records this same regex, so the code follows DECISIONS; the open point is only CHR-O19, that the character table has no `ch` ids and `cp` is an attachment folder (2026-11-25, cold-read resolver)), and `_l1/_l2/_l3.md6` (applied to md6 candidates only, after the LWO path fails) [data, code]. In the 14 packages the only character exclusions are `em1001` and `em1002` (chapter 10) (2026-11-17). Characters: ~~`character_rig.md` (stale wording; the target is the character guide, L10 closed 2026-11-17)~~ → `formats/character_rig.md` and `pipelines/character_export.md` (2026-11-24, review).
- Stale save-route paths: `models/envobjects/asylum/faveroom/...` -> `models/envobjects/asylum/saveroom/...` (save route
  only; package paths are already current) [data, save_entity_pipeline].
- Unresolved (0 after stage 8 fixes, per save_free_entities_finding): test rope (12), collision-only `exp_liquid_00` (4),
  enemies `em1001`/`em1002` (2) are deliberately excluded.

Placement statistics:
- Chapter 6 package route: ~~6,287 placements~~ 6,290 stage A mesh placements, 6,228 used in glTF (2026-11-17, map_export.md s.5.1), 975 unique meshes; 4,612 of 4,712 save placements match on mesh, position
  and rotation (97.88%) [data, pkg_entities_format 8].
- Remnants (answer key `SLOT1_instance5056.bin`): 4,414 of 4,456 entities matched at entity level (99.06%) [data].
- Full export (2026-11-16, final): 0 unresolved model paths; 160 placeholder materials; 326 emissive; ~~5,758~~ → 5,798 lights (5,758 was the count before MAPF-OI-48, `00e0e39`, 2026-11-18; pipelines/map_export.md s.4.3) (2026-11-24, review)
  (save_free_entities_finding, commit 287e024 and later).

### 6a. Model choice on static records (as coded, 2026-11-17)

- A record can list several models. The exporter takes the `.lwo` models that pass `is_visual_model` (name must not contain `clip`, `collisionmodel`, `col_`, `occluder`, `playerclip`, `cameraclip`, `monsterclip`, `vehicleclip` or `shadow`), sorts them by `model_rank` ascending, so rank 0 (base and `_ng`) comes first (`_shadow` 9, `_l3` 3, `_l2` 2, `_l1` 1, other 0; tested as a lowercase substring in that order; Python's stable `sorted`, so equal ranks keep list order) [code, `export_save_area_obj.py` `model_rank` l.271-281; `build_placements.py` l.323-326; 2026-11-25, cold-read resolver], and uses the first that resolves to an LMB entry (rule 1a). Only if none resolves are md6 models tried, in list order (s.6 md6 rules). Filter order: map_export.md s.5.1.
- Measured on the 14 packages (`ent_compare/REPORT.md` s.5): a first-usable-in-list-order choice differs from this on 1,389 matched records. In 1,381 the list-order model is an LOD (`_l1`) and the coded choice is `_ng` or base. Placement is unchanged; the mesh differs. 8 records go the other way and are not explained.
- Up to 7 model strings per record (`models` list). [data]

## 7. Known save-route failures (for comparison only)

These are properties of the save parser, not the package table (details in `save_zwei.md`): damaged names, layer-list
merging with the next record, neighbouring model strings, the `id*/AI_/Target/func` class whitelist (977 chapter-6
records hidden), and the `0.5 < row_norm < 1.5` axis filter (204 records). Save-derived `SLOT1_entities.json` is
stale (4,456 rows vs 5,017 from a fresh parse) [data].

## Open items

- `header_count` meaning (section 1).
- Second transform meaning (4a).
- The schema block between the second transform and the spawn-arg pairs (model list header, lighting strings `no_light,
  no_light, world_light, no_light`, flag bytes). Models are found by string scanning.
- Meaning of the prefix bytes `01/02` vs `03/04` and of the u16 array after probe-area end marks.
- The 62 records with tag 0/1/3/4 for the second transform are not in this layout.
- K9: second-transform count 38 (code, 1e-4) vs 39 (s.4a table). Not reproduced.

## Sources

- `tew_map_export/docs/pkg_entities_format.md` (2026-11-14; only copy)
- `tew_map_export/docs/map_manifest_findings.md` (2026-11-14, corrected)
- `save_entity_pipeline.md (not in this repo)` (LMB/axis/resolver sections, 2026-11-11)
- `history/claude_project/save_free_entities_finding.md` (2026-11-14 / 2026-11-16 corrections)
- `history/claude_project/stage5_agent_prompt.md`, `history/claude_project/stage7_agent_prompt.md`, `history/claude_project/stage8_agent_prompt.md`
- `history/claude_project/fileroom_review_2026-11-16.md`

## 8. Parser rules as coded (2026-11-17)

(Section 8 follows the Sources block; numbering is otherwise continuous. (2026-11-24, review))

Source: `tew_map_export/scripts/pkg_entities.py`. Constants: `VERSION 5`, `HASH_PREFIX C0 C4 7B BD`, `HASH_END D7 BD C4 7D`,
`MODEL_EXTS (.lwo, .md6mesh, .md6, .bmd6model)`, `SECOND_TRANSFORM_TAG 2` (l.55-63). [code, pkg_entities.py]

- **"Printable"** everywhere in this section means ASCII 0x20-0x7e inclusive: `_printable(raw)` is `all(32 <= c < 127 for c in raw)` ([code, `pkg_entities.py` l.78-79]; 2026-11-25, rebuild test). It is applied to the class string, entity name, layer strings and length-prefixed body strings; high-bit bytes fail it.

- **Prefix block** at offset `q` (`_parse_prefix` l.141-180): byte `d[q]` in 1..15 (the KB's 01/02 are the values seen);
  `d[q+3:q+6] == 00 00 00`; `count = d[q+6]` must be <= 8; then `count` layer strings, each LE u32 length 1..512 and
  printable; then `C0 C4 7B BD`; `size1` BE and `size2` BE with `size1 == size2 + 16` and `size2 != 0`. The class
  string starts at `p+12` (`p` = offset of the sync bytes). [code]
- **Class header** at `class_off` (`_parse_header` l.103-138): LE u32 `clen` 1..128, printable, first char alphabetic;
  `base = class_off + 4 + clen` (the first byte after the class string; defined 2026-11-25, cold-read resolver, `pkg_entities.py` l.114). `origin` = 3 BE f32 at `base`; `axis` = 9 BE f32 at `base+12` (row-major); LE u32 `nlen` at `base+48` (0..1024);
  name at `base+52`, length `nlen`, **not** including the NUL; the byte at `base+52+nlen` must be `00`.
  `header_end = base+53+nlen`. [code]
- **End mark**: `class_off + size2` must hold `D7 BD C4 7D`. The record body is `[class_off, class_off+size2)`. [code l.312-317]
- **entityDef**: at `header_end`, LE u32 `9`, the 9 bytes `entityDef`, LE u32 `vlen`, then the value. [code l.322-333]
- **Second transform**: BE u32 right after the entityDef value. If it equals `2`, the next 3 BE f32 are the spawn origin
  and 9 BE f32 the spawn axis. Other tags are ignored (62 chapter-6 records). Re-counted 2026-11-17: 38 records differ at the 1e-4 test (`ch6_pkg_stats.json`); the s.4a table's 39 is not reproduced (K9 open). A row gets `spawn_origin_render` and
  `spawn_axis` only when they differ from the header transform. [code l.344-358, 379-381]
- **Spawn-arg key/value pairs are not parsed.** The exporter takes only the length-prefixed strings in the body
  (`[header_end, end mark)`, LE u32 length 1..300, printable, scanned byte by byte when a string does not match). Any
  string that contains a `MODEL_EXTS` entry is cut after that entry, lowercase match, first extension in list order, and
  deduplicated. These strings are the `models` list, in file order; their case is kept as stored (matching and dedupe are lowercase; 2026-11-17). [code `_strings` l.200-213, `_clean_model` l.216-222, l.337-342]
- **Next record**: `_find_prefix(d, end_mark+4, 600)` scans forward byte by byte for a `01` byte whose prefix validates (the search tests only 0x01; `_parse_prefix` accepts 1..15 at a validated position; 2026-11-17). Implement it exactly so: the `d[q] != 1` skip is at `_find_prefix` l.192 and again in the resync loop (l.300), so a flag byte of 2..15 is accepted only for the first prefix at 0x08 and is never found as a later record's prefix. Whether any shipped record carries a flag other than 1 is not recorded in the KB (see the proposed open item in `history/notes/cold_read_resolution_map_2026-11-25.md`); the acceptance counts (21,142 records in ch9; 145,400 in all) were produced by this loop, so reproduce it rather than widen it (2026-11-25, cold-read resolver).
  If none, retry with a 0x20000-byte window. A u16 array after probe-area and envarea end marks is therefore skipped
  without being decoded. [code l.183-197, 393-400]
- **Resync** (`_resync` l.242-253): after a failed header, search up to 0x10000 bytes ahead for a header whose
  `size2` puts an end mark where it should be. Ch6 expects zero `undecoded` entries. [code] Implement it (the guide's step 5 lists it (2026-11-25, cold-read resolver)): on a failed `_parse_header` at `class_off` the loop records `{offset, class: None, resync}` in `undecoded`, calls `_resync` from `class_off`, then searches the 0x10000 bytes before the found header for a `01` prefix whose `class_off` equals it (`decode_payload` l.291-310); if either search fails it stops with `trailing_bytes` set. It never fired in the chapters the KB records (zero `undecoded` in ch6); it is a safety path, not a counted one. [code]
- **Axis checks** (stats only, not used to drop rows): `non_unit_axis` if a row norm is outside 0.99..1.01; `shear_axis`
  if max |cos| between rows is above 1e-4. [code l.362-366]
- **Rows**: `origin_render` (render units), `origin_local` = origin/128 rounded to 5 places, `axis` (row-major, rounded to
  6 places), `models`, `layers`, `entity_def`, `name`, `class`, `offset` (the record's class offset in the payload).
  Scale is not applied here; it is applied later (`pipelines/map_export.md` 4.5). [code l.368-382]
- **Character side.** `tew_character_export` `character_table._records` (l.368-384) keeps only `name`, `class`, `entity_def`, `models` and `layers` of each row above, and only rows that list a model or whose class is an actor class; the transforms are not used (2026-11-25b, cold-read resolution). [code, character_table.py:_records]
