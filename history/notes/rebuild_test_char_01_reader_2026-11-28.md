# Rebuild test: char_01_reader (2026-11-28) — comparer note

Comparer of the KB-only builder run at `<WORK_DIR>/rebuild_test\char_01_reader_2026-11-28\`
against a **fresh** reference export from the stock install
`<OLD_GAME_ROOT>`. Tool code was not modified.

## Reference made for this pass

- Repo `tew_character_export`, branch **`release-fixes` @ `29c0672`**
  (`29c0672b9a031901e524c270dc46f7edeb9df798`; unmerged to `main`). Recorded
  as requested; all code and reference data cited below come from this commit.
- Environment: Python 3.13.17, numpy 2.5.5, Pillow 13.0.0, unicorn 2.1.4,
  pefile; `TEW_GAME_ROOT=<OLD_GAME_ROOT>`,
  `TEW_WORK=<WORK_DIR>/rebuild_test\char_01_reader_2026-11-28\reference\work`.
- `python scripts/export_character.py --list --json reference\list.json` →
  209 ids, 1,157 meshes, 781 materials; table
  `reference\work\_inventory\characters.json` with counts
  `{ids 209, meshes 1157, spawned 97, materials 781, assemblies 285, attachments 10}`.
- Then `--character <id> --textures off --rigged --no-render --out reference\out`
  for `pl0000`, `pl9000`, `em1000`, `np00xx`. All four manifests are `ok`.
  `pl0000` first failed at the rigged step ("hierarchy JSON is missing") because
  the step subprocess gets `TEW_WORK=<out>` (`export_character.py` `run` l.510-511),
  so the three rig inputs were copied to `reference\out\rig\` and
  `reference\out\hierarchy_search\` as well as to `reference\work\`; the rerun
  produced `pl0000_rigged.glb` (2,541,856 B; 222 nodes; skins 149/67;
  21 primitives / 48,093 vertices / 55,094 triangles; 32 helper nodes,
  20 `skin_joint: true`). The other three rigged glbs: pl9000 1,357,904 B /
  116 nodes / skin 114 / 16 prims / 24,129 verts / 39,797 tris; em1000
  486,076 B / 201 nodes / skin 199 / 7 prims / 7,768 verts / 12,003 tris;
  np00xx 162,028 B / 127 nodes / skin 125 / 4 prims / 2,118 verts / 3,566 tris.
- Comparison helpers written in the run folder: `comparer/compare.py`,
  `comparer/full_compare.py` (glTF JSON + accessor bytes; content compared,
  not glb bytes). Reference glb bytes are 2,541,856 / 1,357,904 / 486,076 /
  162,028; builder 2,538,852 / 1,365,512 / 482,368 / 160,132 — content-level
  comparison used throughout, as the prompt directs.

## What the builder built (from BUILD_LOG.md and its outputs)

All code under `<run>\src\` was newly written. It produced `characters.json`,
`helper_rules.json`, `counts.json`, four `<id>_rigged.glb` and per-id
`joints.json`/`bind.json`/`skins.json`. Its counts.json: ids 209, meshes 1,157,
spawned **110**, assembly_rows **289**, helpers 12/12/13/12, roles 13/7/12/187,
pl0000 1,804,406 B / n=161 / permutation 167 / nodes 161/79/219 / 21 shared /
48,093 verts / 21 prims / 55,094 tris / 12 materials / 222 glb nodes /
skins 149/67, bind deviation 3.3e-16. Its GUESSes 1-6, no BLOCKER, no CONFLICT
are recorded in `BUILD_LOG.md`; the four GUESSes named in the task are resolved
below.

## Pass criteria

| Area | Result | First difference / evidence |
|---|---|---|
| Table | **FAIL** | ids 209, ids_by_prefix (64/69/68/5/2/1), meshes 1,157 match. `spawned` 110 vs 97; `assembly_rows` 289 vs 285. Builder-only spawned ids: em8802-em8807, em8901-em8909 (15); reference-only: em8430, pl4200 (2). Assembly extras: builder em0600 1, np00xx 59, np03xx 5, np10xx 14, np11xx 1 vs reference 1/63/5/7/0. |
| Mesh fields | **FAIL (pl9000 only)** | pl0000, em1000, np00xx: primitive POSITION max diff 0.0, index diffs 0, counts/material names/mesh names equal. `pl9000`: 17 prims / 24,268 verts / 40,015 tris vs reference 16 / 24,129 / 39,797; the extra primitive is material `pl9000_damage_c` (139 verts / 218 tris), a damage submesh the builder kept. |
| Skeleton | **PASS** | Joint names, parents and node order equal on all four ids (222 nodes on pl0000, `sebastian_rig` last); node-matrix max diff 0.0 (tolerance 1e-6). |
| Bind and skins | **PASS** | Skin joint lists and order equal on all four ids (pl0000 149/67); IBM max diff 0.0 (em1000 4.85e-27, float noise); builder's own bind deviation 3.3e-16 ≤ 1e-4. |
| Weights | **FAIL (pl0000 only)** | pl9000/em1000/np00xx: 0 joint/weight-set diffs, 0 slot-order diffs. pl0000: **33,910 of 48,093** vertices differ by joint/weight set and 42,706 by raw slot order. Cause: builder writes global glTF node indices into `JOINTS_0`; the reference (glTF spec) writes indices into that mesh's `skin.joints`. Example body primitive 1, vertex 0: reference `[19,53,84,0]` / weights `[32767,20480,12288,0]` = `spine_02, r_shoulder, r_sup_upperarm_00`; builder `[19,111,142,0]` with the same weights = `spine_02, attach_01, belt_sub_06` when read as skin-local. |
| Glb structure | **FAIL (pl9000 counts only)** | Node counts/names, scene `TEW character (rigged)`, mesh names `<mesh>.md6mesh`, armature root last, JOINTS_0 u8 / WEIGHTS_0 u16 normalised, 4 influences max / sum 65,535 all match. pl9000 primitive/vertex/triangle counts differ as above (17/24,268/40,015 vs 16/24,129/39,797). |
| Helper metadata | **FAIL (generic ids)** | `tew_role` names equal everywhere. pl0000 extras equal exactly (32 nodes; 13 attach + 7 unused true, 12 normalmap false). pl9000 12/12, em1000 20/20, np00xx 32/32 reference helper nodes have `skin_joint: true`; the builder wrote false on **all** of them. |
| Helper rules | **PASS** | Builder `helper_rules.json`: parsed 12 body / 12 coat / 13 union, 12 applied; arm-raised `sup_upperarm_00` 44.997815 deg; static wrist 36/63 deg; coefficient order and coat-only `sup_spine_00` match. Regenerated upper-arm axes (l +Z 43.018918293068 deg, r -Z 43.018917592372 deg) are identical to the reference `rig\hinges_stored.json`. |
| Positions | **PASS** | Rigged world positions equal unrigged-reference world positions; max diff 0.0 on all four ids. |

## The three requested resolutions

### (a) Spawned ids — exact counting rule

Reference code (`character_table.py`, `release-fixes` @ `29c0672`):
`_records` l.368-383 keeps a main-package entity record when it names a model
or its class starts with one of the eight `ACTOR` prefixes; `_resolve_record`
l.356-365 + `md6_mesh` l.97-108 + `mesh_tuple` l.111-119 resolve each model;
`_build_characters` l.160-175 adds `spawn[folder][chap] += 1` per distinct
resolved `(prefix, folder, mesh)`; l.248-249 copies that dict into the entry;
l.344 is the count: **`spawned = sum(1 for e in chars.values() if e["spawns"])`**.
So it is the number of the 209 folder ids with a non-empty `spawns`, not every
resolved id and not the number of spawn references; part folders count as their
own ids.

The builder's 110 came from its own looser resolver: it normalised `\` to `/`
in md6def `mesh` values, adding em8802-em8807 and em8901-em8909 (15 ids), and
restricted md6def prefixes so it missed em8430 (`ev/ev0410.md6`) and pl4200
(`sv/sv0000.md6`) (2 ids) which the reference does count. 97 - 2 + 15 = 110.

**Tool bug.** `md6_mesh` returns the raw md6def `mesh` string and `mesh_tuple`'s
regex requires forward slashes, so those 15 ids — which have shipped meshes and
entity records — never get a `spawns` entry. Verified by calling the canonical
functions on the fresh scan cache: `md6_mesh(scan,'em/em8802.md6')` returns
`'characters\\em\\em8802\\model\\em8802.md6mesh'`, `mesh_tuple(...)` returns
`None`; the same models with forward slashes resolve. Fixed table count would
be 112; the KB's 97 stays until the tool is fixed. Added **CHR-O43**.

### (b) Assembly rows — grouping rule that differs

Per prefix: em0600 1 vs 1, np03xx 5 vs 5, **np00xx 59 vs 63, np10xx 14 vs 7,
np11xx 1 vs 0**. The differing rule is the **base/part membership group**:
`character_table.py` `_assemblies` l.386-498 takes `bases` as the resolved
folders of the record that are **not** part folders, makes an assembly only for
each such base, and includes only parts with `part_of(folder)[0] == base`.
The builder instead took the base from the last *part* folder and merged every
part folder in the record. Evidence: record `idNpc_ph0108` resolves base
`np11xx` plus part folders `np10xx_00xx/01xx/02xx`; the builder emitted
`np10xx__0007_0100_0200`, the reference emits no such row. Two further
sub-rules the builder missed, both already in the KB: damage parts are dropped
(it emitted `np00xx__0008_0108_0204` from `_d` meshes) and `3xxx/40xx/60xx`
part folders are extras and still included (reference-only
`np00xx__3018`, `np00xx__3102_3200`, `np00xx__1001_3102`). Rows are deduped by
`(base, name)`; every id also gets a `default` row → 209 + 76 = 285.

### (c) GUESSes against the code

| GUESS | Verdict | Evidence |
|---|---|---|
| 3 — assembly rule (289) | **Does not match** | Base from part folder; foreign parts merged; damage parts kept; non-0/5 folders dropped. Code §4 rule above. |
| 4 — `skin_joint = attach ∪ unused` (20) | **Does not match as a rule** (matches pl0000 by coincidence) | Code `export_character_rigged.py` l.428-443, l.584-587: true iff node is in a skin's joint list. pl0000 13+7 true / 12 normalmap false; generic ids all helpers true. Builder wrote false on all 64 generic helper nodes. |
| 5 — material with no config entry | **Matches** | `build_character_glb.py` `make_material` l.320+: baseColorFactor `[0.62,0.60,0.57,1]`, metallic 0, roughness 0.75, doubleSided true, extras `{source_material, textured: false}`. |
| 6 — regenerated upper-arm hinge axis | **Matches** | Builder l:+Z/43.01891829306799 deg, r:-Z/43.01891759237169 deg equal to reference `rig/hinges_stored.json` l:+Z/43.01891829306798, r:-Z/43.0189175923717; 44.998 deg check passes. |

Also: GUESS 1 (opening `entitysource.md` via the guide link) is legitimate;
GUESS 2's three attempted filters do not include the real rule, which is (a).

## KB gaps filled (in place, one home per fact, evidence-tagged)

- `pipelines/character_export.md` §17.11 — full exact `spawned` counting rule,
  code lines, tool-bug note and the 110/97/112 arithmetic (home). §4 summary,
  §4 Meshes row, §4 assembly rule (full exact grouping rule), §17.3 assembly
  rule, §17.5 damage-filter-applies-to-every-id and §16 catalogue restatements
  corrected with pointers.
- `formats/character_rig.md` s.13.6 — short explicit `skin_joint` predicate
  (skin-list membership; generic path all true). s.14 — new `JOINTS_0`
  skin-local-index-space fact with the pl0000 worked vertex. s.13.11 count
  restatement now points to both homes.
- `pipelines/character_export_rebuild.md` — step 2 entity-route/acceptance/
  scan-check restatements, step 6 helper-extras pointer, step 9 JOINTS_0
  pointer, and the prerequisite note that rig inputs must be copied to `<out>`
  when `--out` differs from `TEW_WORK`.
- `prompts/char_01_reader.md` — catalogue acceptance rule pointers, three new
  trap lines (JOINTS_0 index space, damage filter, skin_joint predicate), four
  reference worked values added to the acceptance table, and the corrected
  rig-input copy recipe.
- `STATUS.md` — character summary rule pointer, new rebuild-readiness bullet,
  registry recount 226 rows; `README.md` — registry recount and history index.

## Open items added

- **CHR-O43** (low, open): 15 entity-spawned ids dropped by backslash md6def
  mesh paths; `character_table.py` `mesh_tuple` requires forward slashes.
  `registries/open_items.csv` is now 226 rows (36 high, 136 med, 54 low;
  55 with a status beginning "closed"), including the previously unindexed
  TEX-OI-53.

## Verdict

Table FAIL, mesh FAIL (pl9000), skeleton PASS, bind/skins PASS, weights FAIL
(pl0000), glb structure FAIL (pl9000 counts), helper metadata FAIL (generic
ids), helper rules PASS, positions PASS. Sources of every FAIL were identified:
two builder-side grouping/counting errors against tightened KB rules, two
builder-side glb-writing errors (`JOINTS_0` index space, damage filter,
`skin_joint` predicate), and one tool bug (CHR-O43). **Another cold build is
needed** to test the newly stated rules and confirm a full pass.

## Fix round (2026-11-29)

The builder corrected the four FAILs reported above. This pass re-compared
those four criteria in full, confirmed that every other criterion is unchanged,
and checked every row of the prompt's acceptance table, including the
"Reference worked values" row. The first comparison's text above is retained.

### Reference reused

`tew_character_export` is still on **`release-fixes` @
`29c0672b9a031901e524c270dc46f7edeb9df798`** with `git status --porcelain`
empty, so the export already in this run's `reference\` folder was **reused**,
not regenerated. All comparisons below are against that same reference
(`reference\out\_inventory\characters.json` and the four
`reference\out\<id>\out\<id>_rigged.glb`), compared as glTF JSON + accessor
data, not glb bytes. Comparer scripts: `comparer\full_compare.py` (rerun) and
`comparer\fix_round_compare.py` (new, table sets / worked values / bboxes /
sha / accessor types).

### Pass criteria, fix round

| Area | Result | Evidence / first difference |
|---|---|---|
| Table | **FAIL (2 of 285 row names)** | ids 209, prefixes 64/69/68/5/2/1, meshes 1,157, spawned 97 and assembly count 285 are all equal as sets/values. Two extra assembly row names differ: builder `np00xx__3018_0161_0261` vs reference `np00xx__0161_0261_3018`; builder `np00xx__1001_0175_3077_3268` vs reference `np00xx__0175_1001_3077_3268`. Same parts and slots; the builder sorted slot representatives before extras (`src/discovery.py` l.233) instead of sorting all part ids together (`character_table.py` `_assemblies` l.443-450). The reference rows are chapter 2 / 11, records 1 / 2. |
| Mesh fields | **TOLERATED (content equal)** | Checked on every emitted mesh via the four rigged glbs (21/16/7/4 primitives): vertex counts 48,093/24,129/7,768/2,118, index counts, submesh material names and POSITION bboxes (accessor min/max) equal; decoded POSITION max diff 0.0 and index diffs 0; index sha256 equal on every primitive. Raw POSITION sha256 differs on 10 primitives (pl0000 3, pl9000 3, em1000 1, np00xx 3; 210 float components) solely as float32 `0.0` vs `-0.0` (e.g. pl0000 primitive 6, component 2 at vertices 100, 128, 138, 259). Per the comparer brief this is representation-only. `pl9000` is fixed: 16 primitives / 24,129 vertices / 39,797 triangles, no `pl9000_damage_c`. |
| Skeleton | **PASS (unchanged)** | Joint names, parents and node order equal on all four ids (222/116/201/127 nodes, `<id>_rig` / `sebastian_rig` last); node-matrix max diff 0.0 (1e-6 tolerance). |
| Bind and skins | **PASS (unchanged)** | Skin joint lists and order equal (pl0000 149/67, pl9000 114, em1000 199, np00xx 125); IBM max diff 0.0 (em1000 4.85e-27 float noise); builder bind deviation ≤ 8.9e-16 ≤ 1e-4. |
| Weights | **PASS (fixed)** | JOINTS_0 now holds skin-local indices on all four ids. Joint/weight-set diffs 0 and raw slot-order diffs 0 on 48,093 + 24,129 + 7,768 + 2,118 vertices (pl0000 was 33,910 / 42,706 in the first pass). Pl0000 body prim 1 vertex 0 is `[19,53,84,0]` / `[32767,20480,12288,0]`. |
| Glb structure | **PASS (fixed)** | Node counts/names, `TEW character (rigged)`, `<mesh>.md6mesh`, root last, JOINTS_0 u8 / WEIGHTS_0 u16 normalised, ≤4 influences and sum 65,535 all equal. pl9000 primitive/vertex/triangle counts now equal (16/24,129/39,797). |
| Helper metadata | **PASS (fixed)** | Extras equal by name on every id. Generic `skin_joint` true: pl9000 12/12, em1000 20/20, np00xx 32/32 (all false in pass 1); pl0000 unchanged at 20 true / 12 false with 32 `tew_role` nodes; `tew_role` names equal everywhere. |
| Helper rules | **PASS (unchanged)** | `helper_rules.json`: 12 body / 12 coat / 13 union parsed, 12 applied; arm raise 44.997815 deg, wrist 36/63; regenerated hinge axes l +Z / r -Z, 43.018918 / 43.018917 deg, equal to the reference hinge table. |
| Positions | **PASS (unchanged)** | Rigged world positions equal unrigged-reference world positions, max diff 0.0 on all four ids. |

### Acceptance table, every row

- **Catalogue** — 209 ids (64/69/68/5/2/1), 1,157 meshes, 97 spawned, 285
  assembly rows PASS. The fresh reference meta also gives 781 distinct
  material names and 10 attachment **entries on 7 ids** (pl1000, pl1030,
  pl1040, pl2000, pl2020, pl2030, pl9000); the builder's `counts.json` omits
  both keys because the prompt's key list did — gap closed in the prompt and
  guide step 2. No comparison of full per-row table JSON is required by the
  prompt; id/mesh/spawned/assembly **name** sets were compared here.
- **`pl0000_ng.md6mesh`** — 1,804,406 B, n=161, permutation 167 bytes and the
  id→name mappings (72 head, 82/83 eyes, 81 jaw, 44/45/49/50 feet/toes) PASS
  (builder `worked_check.txt`, from stock data only).
- **Tree** — body 161 / head 79 / union 219, 21 shared, `spine_02` the only
  conflict, 160/160 body direct edges PASS.
- **Bind** — `joint global × IBM = identity` 3.33e-16 ≤ 1e-4 on every skin;
  rigged vs unrigged max deviation 0.0 over 48,093 vertices PASS.
- **Helpers** — 13 parsed (12/12/13), 12 applied; 36 / 63 / 44.998 deg PASS.
- **`pl0000` glb** — 222 nodes, skins 149/67, 21 primitives, 48,093 vertices,
  55,094 triangles, 12 materials, four weights per vertex summing 65,535 PASS.
- **Other ids** — every numeric field (counts, names, parents, bind, weight
  histograms/sums) equal to the reference PASS.
- **Reference worked values** — body skin 149 `origin`…`event_pos` and head
  skin 67 `origin`…`temple_r` PASS; body prim 1 `pl00_clothes_c_ng` vertex 0
  `[19,53,84,0]` / `[32767,20480,12288,0]` = `spine_02` 0.5, `r_shoulder`
  0.3125, `r_sup_upperarm_00` 0.1875 PASS; `spine_02` global bind PASS after
  transposing the glTF column-major IBM to row-major (both sides give
  `[0.0078125,0,0,-0.008314507; 0,0,0.0078125,0.523133159;
  0,-0.0078125,0,0; 0,0,0,1]`); table row `np00xx__0053_0150_0250` PASS
  (3 parts, slots 0/1/2, chapter 6, 2 records, entity
  `ai/enemy/ph03/em0000_village/0000_normal`). The two assembly-name
  counterexamples added to the prompt this round FAIL on the builder output.

### KB gaps closed this round

- `pipelines/character_export.md` s.4 — assembly row name: slot representatives
  **and** extras sorted together as strings (code l.443-450), with both
  counterexamples marked as a correction in place; attachment "ids" corrected
  to 10 entries on 7 ids (`summary` l.351).
- `pipelines/character_export.md` s.17.3 — same name-sort rule restated with
  the counterexamples; s.17.11 count line — attachment-entry wording.
- `pipelines/character_export_rebuild.md` step 2 — count line and acceptance
  updated (attachment entries, name sort, `materials`/`attachments` in
  `counts.json`).
- `prompts/char_01_reader.md` — `counts.json` keys and acceptance wording,
  new name-sort trap, two new worked assembly names, fix-round History row.
- `STATUS.md` and `README.md` index — fix-round summary.

Builder-side errors, not KB errors: the `JOINTS_0` index space, damage filter,
`skin_joint` predicate and the two assembly row names. No new tool bug was
found: **CHR-O43 stays open and `registries/open_items.csv` is unchanged at
226 rows** (36 high, 136 med, 54 low; 55 with a status beginning "closed"), so
no row counts in `README.md` / `STATUS.md` needed changing.

### Verdict

Table FAIL (2 of 285 assembly row names); mesh fields TOLERATED (float32
signed zero only); skeleton, bind/skins, weights, glb structure, helper
metadata, helper rules and positions PASS. Three of the four corrected
criteria pass; the table correction is complete in counts but not in two row
names. **Another cold build is needed** to test the tightened name-sort rule,
the attachment-entry wording and the two added worked values.

## Fix round 2 (2026-11-29)

The builder changed only the table step after fix round 1: `src/discovery.py`
`build_table` now sorts slot representatives **and** extras together as
strings for the assembly row name (BUILD_LOG.md "Assembly row-name order fix").
This pass re-compared the table **in full**, confirmed every other criterion
is unchanged from fix round 1, and checked all rows of the prompt's
acceptance table, including "Reference worked values". The earlier sections
of this note are retained verbatim.

### Reference reused

`tew_character_export` is still on **`release-fixes` @
`29c0672b9a031901e524c270dc46f7edeb9df798`** with `git status --porcelain`
empty, so the export already in this run's `reference\` folder was **reused**,
not regenerated. All comparisons are against that same reference table
(`reference\out\_inventory\characters.json`) and the four
`reference\out\<id>\out\<id>_rigged.glb`, compared as glTF JSON + accessor
data, not glb bytes. Comparer scripts: `comparer\full_compare.py` and
`comparer\fix_round_compare.py` (rerun) plus `comparer\fix_round2_compare.py`
(new, full table re-compare and worked values).

### Pass criteria, fix round 2

| Area | Result | Evidence / first difference |
|---|---|---|
| Table | **PASS (full re-compare)** | ids 209 set equal; ids_by_prefix 64/69/68/5/2/1 equal; meshes 1,157 set equal (0 builder-only, 0 ref-only); spawned 97 set equal (0 builder-only, 0 ref-only); assembly rows 285 = 209 `default` + 76 named, full multiset and named-row set equal (0 builder-only, 0 ref-only). Named split em0600 1, np00xx 63, np10xx 7, np03xx 5. Both fix-round-1 counterexamples now match: `np00xx__0161_0261_3018`, `np00xx__0175_1001_3077_3268`; the old wrong names are absent. |
| Mesh fields | **TOLERATED (content equal, unchanged)** | All 18 meshes of the four ids (21/16/7/4 primitives): vertex and index counts, submesh material names, POSITION bboxes (accessor min/max), index sha256 and decoded POSITION equal (max diff 0.0, 0 index diffs). Raw POSITION sha256 still differs on 10 primitives solely by float32 `0.0` vs `-0.0` (representation-only, as in fix round 1). |
| Skeleton | **PASS (unchanged)** | Joint names, parents and node order equal on all four ids (222/116/201/127 nodes, `<id>_rig` / `sebastian_rig` last); node-matrix max diff 0.0 (1e-6 tolerance). |
| Bind and skins | **PASS (unchanged)** | Skin joint lists and order equal (pl0000 149/67, pl9000 114, em1000 199, np00xx 125); IBM max diff 0.0 (em1000 4.85e-27 float noise); builder bind deviation ≤ 8.9e-16 ≤ 1e-4. |
| Weights | **PASS (unchanged)** | JOINTS_0 skin-local on all four ids; joint/weight-set diffs 0 and raw slot-order diffs 0 over 48,093 + 24,129 + 7,768 + 2,118 vertices. |
| Glb structure | **PASS (unchanged)** | Node counts/names, `TEW character (rigged)`, `<mesh>.md6mesh`, root last, JOINTS_0 u8 / WEIGHTS_0 u16 normalised, ≤4 influences and sum 65,535 all equal; pl9000 16/24,129/39,797. |
| Helper metadata | **PASS (unchanged)** | Extras equal by name on every id (32/12/20/32 nodes); generic `skin_joint` all true; pl0000 20 true / 12 false; `tew_role` names equal. |
| Helper rules | **PASS (unchanged)** | 12 body / 12 coat / 13 union parsed, 12 applied; arm raise 44.997815 deg, wrist 36/63; hinge axes equal to the reference table. |
| Positions | **PASS (unchanged)** | Rigged world positions equal unrigged-reference world positions, max diff 0.0 on all four ids. |

### Acceptance table, every row

- **Catalogue** — 209 ids (64/69/68/5/2/1), 1,157 meshes, 97 spawned, 285
  assembly rows PASS in full (all 285 names, above). The reference meta gives
  781 distinct material names and 10 attachment **entries on 7 ids**
  (pl1000, pl1030, pl1040, pl2000, pl2020, pl2030, pl9000) — unchanged.
- **`pl0000_ng.md6mesh`** — 1,804,406 B, n=161, permutation 167 bytes and the
  id→name mappings (72 head, 82/83 eyes, 81 jaw, 44/45/49/50 feet/toes) PASS
  (builder `worked_check.txt`, stock data only).
- **Tree** — body 161 / head 79 / union 219, 21 shared, `spine_02` the only
  conflict, 160/160 body direct edges PASS.
- **Bind** — `joint global × IBM = identity` 3.33e-16 ≤ 1e-4 on every skin;
  rigged vs unrigged max deviation 0.0 over 48,093 vertices PASS.
- **Helpers** — 13 parsed (12/12/13), 12 applied; 36 / 63 / 44.998 deg PASS.
- **`pl0000` glb** — 222 nodes, skins 149/67, 21 primitives, 48,093 vertices,
  55,094 triangles, 12 materials, four weights per vertex summing 65,535 PASS.
- **Other ids** — every numeric field (counts, names, parents, bind, weight
  histograms/sums) equal to the reference PASS.
- **Reference worked values** — body skin 149 `origin`…`event_pos` and head
  skin 67 `origin`…`temple_r` PASS; body prim 1 `pl00_clothes_c_ng` vertex 0
  `[19,53,84,0]` / `[32767,20480,12288,0]` = `spine_02` 0.5, `r_shoulder`
  0.3125, `r_sup_upperarm_00` 0.1875 PASS on both sides; `spine_02` global
  bind PASS (the glTF accessor is column-major; transposed to row-major both
  sides give `[0.0078125,0,0,-0.008314507; 0,0,0.0078125,0.523133159;
  0,-0.0078125,0,0; 0,0,0,1]`, equal to the prompt value and to the builder's
  `counts.json` block); table row `np00xx__0053_0150_0250` PASS (3 parts,
  slots 0/1/2, chapter 6, 2 records, entity
  `ai/enemy/ph03/em0000_village/0000_normal`); the two assembly-name
  counterexamples added to the prompt now PASS on the builder output.

### KB gaps and open items

- No KB gap was found this round. The builder used the row-name sort rule
  already tightened in fix round 1. Before closing this pass, the guide step 2
  (`character_export_rebuild.md` "Entity route and counts" / "Acceptance") and
  the topic files it names (`character_export.md` s.4, s.17.3) were searched
  for other statements of the same rule: all already say part ids are sorted
  **together** as strings, extras included, with both counterexamples. No
  stale "slots first" wording remains, so no KB file needed editing.
- No new tool bug. **CHR-O43 stays open** and `registries/open_items.csv` is
  unchanged at **226 rows** (36 high, 136 med, 54 low; 55 with a status
  beginning "closed"), so no row counts in `README.md` / `STATUS.md` needed
  changing. Only the index/verdict summaries of those two files were brought
  up to date for this round.

### Verdict

Table PASS (all 285 row names exact); mesh fields TOLERATED (float32 signed
zero only); skeleton, bind/skins, weights, glb structure, helper metadata,
helper rules and positions PASS (unchanged). All acceptance-table rows,
including "Reference worked values", PASS. The fix-round-1 table failure is
resolved and **char_01 now passes**; the tightened name-sort rule has been
exercised by the builder's second fix, so **no further cold build is needed**.
