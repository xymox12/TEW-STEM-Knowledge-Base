# Character rig format (player, NPC, enemy, animal meshes)

Summary. Character meshes are `.bmd6model` resources (`\x1a6MM`, same payload as the older `.md6mesh` name). Each mesh stores its own joint names, an id-to-slot permutation, inverse bind matrices, a stored parent array, and 32-byte vertices with four joint ids and one weight byte. The 2-bone weight is proven; the 3/4-bone decode (`nested`) is the best-supported choice, not byte-proven [assumption; CHR-O01 is `open (best supported)` in open_items.csv]. The parent tree is stored in the mesh (found 2026-11-13); earlier notes saying no tree is stored are superseded. Sebastian's body and head meshes give a 219-node composition with 21 shared names. Helper joints (`sup_*`, sleeves, `*_normalmap`) are driven by an `expressions` table in the morpheme/md6 text, parsed by `helper_rules.py`. That table is applied to Sebastian only. Generic md6mesh layout is in `formats/models.md`; this file covers only the character-specific parts.

Evidence tags: [data] = checked across shipped files; [assumption] = inferred, not proven; [static] = not used here (no exe analysis was done for characters).

## 1. Where character files live

| Item | Shipped resource (game root relative) | Work-folder path |
|---|---|---|
| Mesh | `generated/nextgen/characters/<prefix>/<id>/model/<name>.bmd6model` | `<work>/extract/<package>/characters/<prefix>/<id>/model/<name>.md6mesh` (legacy spelling kept); per id `<work>/<id>/extract/` |
| Material decl | `generated/decls/material/<material>.decl` (prefixed path, e.g. `.../characters/pl/pl0000/model/texture/hand_c_ng.decl`) | `<id>/materials/<id>.json` |
| Stand-alone texture | `generated/textures/<material>.bimage` | `<work>/_textures/bimage/` (shared) |
| Morpheme / helper rules | ~~`pl/pl0000.md6`~~ → `generated/decls/md6def/pl/pl0000.md6.decl` (1,246,436 B, text morpheme network with the `expressions` block); coat ~~`morpheme/.../pl0000.bmn`~~ → `generated/decls/md6def/pl/pl0020.md6.decl` (2,055 B). The 4,812,868 B `morpheme/binary/le64ng/pl/pl0000/pl0000.bmn` is a different, binary entry and is not the coat table (2026-11-17, rebuild test; probe of the 14 main packages, same payload in each) | `rig/helper_rules.json` |
| Md6def | `generated/decls/md6def/<prefix>/<id>.md6.decl` | `_inventory/characters.json` |
| Entity spawn | entityDef `renderModelInfo.model` → md6def `init.mesh`/`inherit` → mesh | `_inventory/characters.json` (`spawns`, `entity_class`) [data, pipeline_docs: character_table.md] |

Mesh-name mapping [data, docs/name_pool_fix.md]: the work-folder name `characters/<family>/<id>/model/<name>.md6mesh` is stable; downstream scripts never see the shipped `.bmd6model` name.

Sebastian's assets [data, docs/character_notes.md §1]:

| Role | Mesh | Joints |
|---|---|---|
| Body, default outfit | `pl0000_ng` | 161 (93 render units tall) |
| Body, long coat | `pl0020_ng` | 156 |
| Head prop (runtime, full detail) | `pl0010_ng` | 79 (world space, z 74 to 93) |
| Clean-shaven head | `pl0001_ng` | 33 |
| Crushed head | `pl0016_ng` | n/a in this file |
| Reduced body (headless kit) | `pl0006` | 118 |
| Expanded (unindexed) dismemberment parts | `pl0003`, `pl0004`, `pl0005` (`unique indices = 3 x triangles`) | n/a |

The Sebastian family ships `_ng` only; other characters have `_l`, `_m` LOD meshes [data, character_notes §1].

Map pipeline classifier: `tew_map_export/scripts/build_placements.py:78` treats basenames matching `^(pl|em|np|cp|am|ch)\d` as characters. See the prefix table in section 10.

## 2. Mesh header and skin tables (character specifics)

Generic header, vertex and submesh layout: `formats/models.md` and `tew_map_export/docs/md6mesh_format.md`. Character-only fields:

| Field | Value / rule | Evidence |
|---|---|---|
| Joint count `n` | u8 at byte `0x30`; body 161, head prop 79, 2 to 169 across 143 unique payloads | [data, docs/hierarchy_search_encodings.md] |
| Name table | `n` names, each u32 LE length + ASCII; name index 0 is `origin` | [data, docs/rigging_report.md §1, §7.1] |
| Permutation (`8t-1` list) | `t = ceil(n/8)`; list length `8t-1` (body 167, head 79). It is a slot-order permutation, not a padded identity. Real ids are `1..n-1` for the body (160 ids) and `1..78` for the head (78 ids); the rest are padding ids. | ~~"padded identity", 6 identity padding slots (rigging_report §1, stage 6)~~ → 160 real + 7 padding for body, 78 + 1 for head (rig stage 1, commit a4efd0c) [data] |
| Joint id to slot | `slot = index_of(id in permutation) + 1`; `joint_names[slot]` and `inverse_bind[slot]` describe that joint. Vertex bytes 28..31 hold 1-based ids, so they go through this map. | [data, docs/character_notes.md §3; src scripts/md6skin.py] |
| Inverse bind matrices | `8t` entries (code reads 8t slots, `char_rig.py` l.65; ~~`n` entries~~ → 8t, K11, 2026-11-17), row-major 3x4, det 1.0; slots `>= n` are padding. Body slots 0..4 are real joint names (`origin`, `trajectory`, `attach_em00..02`), not padding; their IBMs are identity in the data [data] |
| Parent array | signed int16 **big-endian**, `n` entries, root `-1`, other entries 0-based parent slots. Offset = `0x5D + 40 * (8 * ceil(n/8))`. Body offset 6813 (`0x1A9D`), head offset 3293 (`0x0CDD`). Verified on 143/143 unique payloads, zero failures. | [data, docs/hierarchy_search_encodings.md; docs/hierarchy_stored.md] |
| Parent array (BMA mirror) | `pl0000_410_089.bma` (4,812,868 B, 14 package copies): i32 LE `-1` at `0x31D0`, then 161 i32 LE cells at `0x31D4`, root 0, others 1-based. Decodes to the same parent map. Animation semantics around it are not decoded. | [data, docs/hierarchy_search_encodings.md] |

Byte offset check (this session, arithmetic only): `0x5D + 40*168 = 6813` and `0x5D + 40*80 = 3293`.

## 3. Vertices and weights

Vertex, 32 bytes: position xyz + uv (20 bytes), packed normal (3, byte 20), weight byte (1, byte 23), packed tangent (3, byte 24), handedness byte (1, byte 27: 0 or 255, not a weight), four 1-based joint ids (bytes 28..31) [data, docs/rigging_report.md §3]. **Stride (2026-11-29b comparer; [code `md6mesh_parse.py` l.115-122]: every byte field is at `base + 32*i + offset` with `i` the vertex index; a contiguous read of `count=N*vc` bytes from `base + offset` is wrong and makes the normals, skin bytes and joint ids of all vertices after the first come from neighbouring vertices. The 2026-11-29b builder made exactly that error: its `counts.json` geometry was built from contiguous byte reads, so its NORMAL accessor differs from the reference by up to 1.997, its JOINTS/WEIGHTS differ on 47,280/48,093 vertices and its derived joint counts (e.g. `attach_06` 166 instead of 230) put every joint in a skin. Read with stride 32.)**

Weight classes (body pl0000 / head pl0010) [data, rigging_report §10]:

| Distinct ids | Body verts | Head verts | Id layout |
|---|---:|---:|---|
| 1 (rigid) | 18,154 | 10,470 | `(a,a,a,a)` |
| 2 | 15,559 | 5,458 | `(a,b,a,a)` |
| 3 | 5,106 | 7,470 | `(a,b,c,a)` |
| 4 | 6,380 | 7,304 | `(a,b,c,d)` |

**2-bone (proven).** `w(second) = (byte >> 4) / 16`; first id gets `1 - w`; low nibble always 0. Verified by the beard: correlation -0.83 with the projection along head to jaw [data].

**3/4-bone (best supported, not byte-proven).** `nested` decode, `h = (b>>4)/16`, `l = (b&15)/16`:

```
w(j0) = (1-l)(1-h)    w(j1) = (1-l)h    w(j2) = l(1-h)    w(j3) = l*h
```

It reproduces the 2-bone case, keeps every stored id reachable, and wins the smoothness and beard-calibration tests [data, rigging_report §9.2 to §10.1].

Falsified alternatives [data, rigging_report §9.2, §9.6]:

| Candidate | Why rejected |
|---|---|
| `nibble` (`j0=1-h-l`, `j1=h`, `j2=l`) | 4th id dead on 6,380 body / 7,304 head vertices; `h+l > 16` on 2,484 vertices |
| `pair` / `equal` | fail the 2-bone proof (`h/2 != h`, `0.5`) |
| `h_only`, `b_only`, `nibble_swap` | dead ids, or fail the 2-bone proof |
| `rigid2` | control only |

Open: why the encoder coarsens `l` to `{0,4,8,12}` on 3-bone vertices is not explained. Exporter switch: `--weights nested|nibble` [data, README §4 rig stage 4].

## 4. Skeleton and joint hierarchy

### 4.1 Stored hierarchy (adopted for Sebastian and for generic character merge)

| Fact | Value | Evidence |
|---|---|---|
| Body nodes / head nodes / union | 161 / 79 / 219 | [data, docs/hierarchy_stored.md] |
| Shared names | 21 (`origin` + 8 deformers `head`, `jaw`, `neck_00`, `neck_01`, `spine_02`, `cloth_04..06` ("deformers" here = present in both skeletons; `cloth_04` and `cloth_06` have no vertices and get role `helper:unused`, s.9 and 13.6), + 12 `*_normalmap`). Head-only names: 58. | [data, rigging_report §7.4] |
| Merge rule | body parent wins for body nodes and every shared name; head parent for the 58 head-only names | [data, hierarchy_stored.md] |
| Root | `origin` in both files (armature root node `sebastian_rig` in the export) | [data] |
| Direct-edge agreement | body 160/160 direct; head 78/78 after contracting body-only `spine_01`, `spine_00`, `pelvis`; 77/78 direct in the unified tree | [data, hierarchy_stored.md] |
| Only shared-name conflict | `spine_02`: body parent `spine_01` (path `spine_01 > spine_00 > pelvis > origin`), head parent `origin`. Both reach `origin` as nearest shared ancestor. Not a runtime fact. | [data, docs/hierarchy_shared_joints.md] |
| Difference from inferred tree | 67 named parent rows change: 40 body (attach_*, bn_*, `l/r_sup_*`, `*_normalmap`, cheek/eyebrow/mouth/neck from head) and 27 head-only (cheek, eyebrow, eyelid, mouth, neck, nose middle/out) | [data, hierarchy_stored.md "Full parent diff"] |

Stored-tree pattern used by the generic export [data, character_export.md "Skeleton and skins"]: several meshes are merged by name; shared names become one node; the base/body parent wins a conflict and the conflict is printed. For `pl0000` the exporter ~~still reads~~ → reads `rig/hierarchy_stored.json` when it is in the work folder and otherwise uses this merge plus the vertex-count roles (2026-12-04, `3908bbd`, CHR-O45), and names the armature `sebastian_rig`; the generic merge reproduces that file joint for joint, and both routes give a byte-identical rigged glb.

Stored-tree attachment note [data, hierarchy_stored.md]: the declaration `player_floating.decl` (byte-identical to `pl/pl0000.md6`) puts prop `pl/pl0010.md6` at `head`, identity transform, `parent "origin"`. That is an attachment parent, not a joint-array parent.

### 4.2 Inferred hierarchy (superseded, kept for comparison)

`rig/hierarchy.json` (rig stage 2): 219 links, each tagged with evidence: `naming` 92, `order` 66, `weights` 29, `anchor` 26, `geometry` 5, `root` 1 [data, rigging_report §8.3]. It is the comparison export only (`--hierarchy rig/hierarchy.json`); the stored tree is the adopted default (CP5, commit ffadd32) [data].

Corrections made to the stage-6 guess map [data, rigging_report §8.4]: `tie`, `l/r_collar_01` moved from `neck_00` to `spine_02` (tie: 93 blended verts with `spine_02`, 0 with `neck_00`); `r/l_cheek_down` and `neck_center`, `neck_r/l_side` moved to `jaw`.

Tie-break results (pose test, rig stage 5) [data, rigging_report §12.3]: `r_sup_forearm_01` and `l_sup_forearm_01` move to `r_hand`/`l_hand` (p99 6.06/6.53 to 1.00); ripcorner/riptop stay on `head`; backstrap, `bn_vestbackbelt`, `bn_backholsterring` show no measurable difference; neck helpers stay on `jaw`.

### 4.3 Verification of the stored export (CP5)

| Check | Result | Source |
|---|---|---|
| Named nodes resolved in both GLBs | 222 | docs/hierarchy_stored_export_verification.md |
| World transform difference | 0 nodes beyond 1e-6 | same |
| Skin sizes | body 149, head 67 (both unchanged) | same |
| Changed-joint influence counts | identical for all 67 changed joints; only nonzero attachment in the called-out patterns is `attach_06` (230 verts, unchanged parent) | same |
| Bind pose vs unrigged GLB | max deviation 0.00e+00 over 48,093 vertices (inferred and stored) | rigging_report §11.1 |
| Wrist-stress moved body verts | 2,714 to 1,753 (stored) | docs/cp5 (checkpoint5.md, stored_pose_comparison.md) |

### 4.4 Skins and joint families (exported)

* Export composition: 219 nodes = 161 body + 58 head-only; skins `body` 149 joints (161 minus 12 normal-map helpers), `head` 67 joints (79 minus 12). Helper nodes are outside every skin [data, rigging_report §11].
* Head skin joint roots: `origin` and `spine_02` [data, hierarchy_stored_export_verification.md].
* Body joint families [data, rigging_report §1]: root `origin`, `trajectory`, `pelvis`; `spine_00..02`, `neck_00..01`, `head`, `jaw`; arm `shoulder`, `upperarm`, `forearm`, `hand`, fingers `_00.._03` (thumb, index, middle, ring, pinky); leg `thigh`, `shin`, `foot`, `toe`; face (eyes, lids, brows, cheeks, nose, mouth corners, `tan_00/01`, `cloth_04..06`); cloth and gear (belt, bag, collar, straps, holster, sleeve, backstraps); attachments (`attach_00/01/02/05/06/07/em00/01/02/cam/l_hand`, `event_pos`).
* Head prop (`pl0010`): 58 facial joints the body does not have (`eye_l/r`, `eye_pupil_l/r`, `eyelid_u/d_l/r` with `_in/_middle/_out`, `eyebrow_*`, `nose_*`, `mouth_u/d_*`, `mouth_l/r_side`, `cheek_*`, `temple_l/r`, `glabella`, `jaw_tip`, `tongue_00/01`, `neck_center`, `neck_l/r_side`). Body has a coarser face set (`l_eye`, `l_eyelid`, `l_cheek_up/down`, `l_nose`, `l_rip*`, `tan_00/01`, ...) at almost the same positions (e.g. head `eye_l` 0.029 from body `l_eye`) [data, rigging_report §7.4].
* Facial rig consequence: the head prop's facial joints are only used by the head skin; in the runtime assembly the body face joints are unused [data, §7.4].

### 4.5 Joint frames, units and axes

* Vertices and joints: Z-up render units, 128 render units = 1 glTF unit. Vertices are divided by 128; joints use `B' = C D B` with `D = 1/128` on translation. ~~D scales translation only~~ → `D = diag(1/128, 1/128, 1/128, 1)` multiplies rows 0-2, so the rotation block is scaled too (2026-11-17, code: export_character_rigged.py `main`; see section 13.5). Forgetting `D` scattered the arm by 7 units while the bind check still passed (because `B . IBM = I` either way) [data, rigging_report §11.1, §11.3].
* Conversion `C: (x,y,z) -> (x, z, -y)`.

### 4.6 Hinge presets (viewer and retarget)

Derived from each joint's bind frame (rotation part of `inverse(IBM)`), six signed axes tried, 30-degree test rotation [data, rigging_report §12.1]:

| Joint | Axis (local) | Notes |
|---|---|---|
| `jaw` | Y +1 | jaw down |
| `l/r_forearm` | Y +1 | |
| `l/r_shin` | Y +1 | |
| `l/r_upperarm` | Z +1 / Z -1 | arm down 43 degrees |
| finger `_01`, `_02` | Z +1 (left); Z - (right, corrected) | see section 8 |
| `head` | Z -1 | yaw |

## 5. Name pool fix (character side, 2026-11-14)

The map `.tangoresource` reader split the name pool from byte 0, so every character resource was reported under a shifted name (phantom empty names from the count bytes). The map pipeline was fixed (map bug #20). The character side [data, docs/name_pool_fix.md]:

| Script | Change |
|---|---|
| `extract_character_meshes.py` | accepts `generated/nextgen/characters/**/*.bmd6model` and the old `.md6mesh` spelling |
| `collect_materials.py` | resolves `<material>` to `generated/decls/material/<material>.decl` and `generated/textures/<material>.bimage` |
| `build_texture_jobs.py` | same resolver; records the real resource name in `bimage_jobs.json`, `material_table.json` |
| `decode_character_textures.py` | hair/eyelash normal and spec resources use `generated/textures/...bimage` names |

Regression (pre-fix vs post-fix work folder, same install): mesh resources under `--family pl` 254 to 610; `pl0000_ng` / `pl0010_ng` / `pl0020_ng` bytes identical (1,804,406 / 1,188,278 / 1,569,478); 43 decoded `textures/char` files byte-identical; the 356 extra meshes are LODs and outfit variants the shifted names had hidden [data].

## 6. Helper joints

### 6.1 Classes

| Class | Names | Role | Evidence |
|---|---|---|---|
| Limb helper (twist/bend) | `l/r_sup_upperarm_00`, `_01`, `l/r_sup_elbow`, `l/r_sup_knee`, `l/r_sup_forearm_00`, `_01` | driven by an `expressions` record | [data, helper_drivers.md §4] |
| Sleeve | `l/r_sleeve` | own animation track; no rule record; stored parent is the forearm | [data] |
| Normal-map projector | 12 `*_normalmap` | 0 vertices, not deformers, nodes only | [data, rigging_report §8.6] |
| Attachment / event | `attach_*`, `origin`, `trajectory`, `event_pos` | 0 vertices (except `attach_06` on body, 230 verts) | [data] |
| Cloth / belt / bag / strap | `bn_*`, `bag_01`, `belt_01`, `cloth_04..06`, `tongue_00` | some deformers, some unused (7 unused) | [data, rigging_report §8.6] |

Role count in the inferred hierarchy: deform 187; normalmap 12; attach-type 13; unused 7 [data, §8.6].

### 6.2 `expressions` table format

The table is a block of records in the md6 text (~~`pl/pl0000.md6`~~ → `generated/decls/md6def/pl/pl0000.md6.decl`, 12 records; the bare name is a CP1 inventory label, s.13.9 (2026-11-24, review)). Field order: `scale (a b)`, `joint` (helper), `joint_ref` (input bone) [data, helper_drivers.md §2.1]:

| Helper (`joint`) | `joint_ref` | scale | Stored parent |
|---|---|---|---|
| `r_sup_upperarm_00` | `r_upperarm` | (0.3, 0.5) | `r_shoulder` |
| `r_sup_upperarm_01` | `r_upperarm` | (-0.3, 0) | `r_upperarm` |
| `r_sup_elbow` | `r_forearm` | (0.5, 0.5) | `r_upperarm` |
| `r_sup_forearm_00` | `r_hand` | (0.4, 0) | `r_forearm` |
| `r_sup_forearm_01` | `r_hand` | (0.7, 0) | `r_forearm` |
| `l_*` (same five) | `l_*` | same as right | left parents |
| `r_sup_knee` | `r_shin` | (0, 0.5) | `r_thigh` |
| `l_sup_knee` | `l_shin` | (0, 0.5) | `l_thigh` |

No record exists for sleeves or any face joint. The coat table (~~`pl0000.bmn`~~ → `pl0020.md6.decl`, 2026-11-17 expr_check) has the same ten arm records and `r_sup_knee`, and replaces the left knee record with `sup_spine_00 <- spine_00 (0.5, 0.5)` (coat mesh `pl0020_ng`, 156 joints).

The `scale` pair is **inferred** as (twist share, bend share) of the reference joint's change [assumption, helper_drivers.md §3]. The table is read as limb-helper retarget data, not facial data, even though the section is named `expressions` [data].

### 6.3 Rule used by the retarget and viewer

```
helper_local = bind_local(h) . Q
Q            = C . delta . C^T                 C = R_h_bind^T . R_parent(f)_bind
delta        = L_f(t) . L_f_bind^T
Q            = twist^s0 . swing^s1             (order tw_sw; s0 = twist)
```

`twist` is about the bone ending at `joint_ref`. Status: explicit records found (class (b) in helper_drivers.md §4); operation inferred, not proven. The alternative coefficient order (s0 = swing) fails two behavioural checks (knee 60 deg gives 0 degrees instead of ~30; wrist 90 gives 0 instead of 36 and 63) [data, helper_drivers.md §5.1].

Wrist 90 degrees gives `sup_forearm_00` 36 degrees and `_01` 63 degrees; arms-raised 90 gives `sup_upperarm_00` 44.998 degrees [data, §5.3]. Confirmed 2026-11-18: `check_helper_rules.py` on the reference rig gives `l_sup_upperarm_00` applied 44.99781542747145 degrees (twist_swing, tw_sw; `renders/helper_rules/metrics.json`, E2E B). A linear 0.5 x 90 shortcut gives 45.000; do not use it for this check.

### 6.4 Coverage across characters

| Measure | Value | Source |
|---|---|---|
| ids with helper-like joints | 110 | character_table.md |
| md6defs mentioning `expressions` | 81 (76 parse to rules, CP2) | stage9_checkpoint2 |
| ids with an `expressions` table | 47 | character_table.md, README §5 (id count; the 81 vs 47 difference is md6def vs id counting) |
| ids that fail the static pose test (elbow 60, knee 60, upper arm 43) | 50 (32 pl, 13 em, 5 np) | stage9_checkpoint2 |
| Laura `em1000` | 20 helpers, 8-rule table, under threshold | stage9_checkpoint2 |
| ids with no poseable limb (props, part folders) | 18 | stage9_checkpoint2 |

Other characters keep helpers at bind (parented) pose; no other table is applied [data, character_export.md "Helpers"].

### 6.5 Dance-clip results (Sebastian, 40 sampled frames)

| Metric | Data rule | Old FOLLOW/TWIST |
|---|---:|---:|
| Overall stretch p99 | 1.509 | 1.555 |
| Edges > 1.25 (summed) | 74,922 | 81,693 |
| Helper-region p99 | 1.87 | 2.05 |
| Sleeve peak | 1.68 | 1.60 |

Peak 11.738 is a near-degenerate bind edge (0.00091 long) on `l_sup_upperarm_00`, not a real spike [data, helper_drivers.md §5.3, §5.4].

### 6.6 Status of the helper rules in the pipeline

Sebastian keeps the parsed rules; `HOLD` is kept for the sleeve cuffs. The bake prints `13 parsed rules, 12 applied` (the coat-only `sup_spine_00` is not in the body mesh) [data].

## 7. Helper-driver animation check (what the `.bma` says)

| Fact | Result | Source |
|---|---|---|
| Clips checked | 1,077 unique full 161-slot `pl0000` `.bma` payloads | helper_drivers.md §1 |
| Helper channels present (list A) | all 14 helpers present in all 1,077 clips | same |
| Sleeves (`l/r_sleeve`) | also in the second list (B) in every clip | same |
| Cinematic `.md6anim` / `.bmd6anim` | camera or facial clips, no joint-name table | same |

Presence of a channel does not show the value varies, and no `.bma` bitstream was decoded [assumption].

## 8. Finger curl

| Item | Value | Source |
|---|---|---|
| Preset joints | 16: index, middle, ring, pinky segments `_01` and `_02`, both hands | docs/viewer_finger_curl.md |
| Angle | 40 degrees each | same |
| Bug | mirrored right hand curled outward, because `rig_hinges.py` used the same cross-product orientation for both hands (a reflection reverses the normal) | same |
| Fix | correct right palm normal; right entries become local Z- | same |
| Result | right fingertips move down 0.00551 to 0.00877 (was up 0.01977 to 0.02716); 752 right-hand verts changed, 816 left-hand unchanged | same |
| Thumb | `01` right corrected but preset excludes thumbs | same |

## 9. Shared joints (summary)

* Shared names between body and head: 21 (see 4.1). Deformer-capable shared joints in skins: `origin`, `head`, `jaw`, `neck_00`, `neck_01`, `spine_02`, `cloth_04`, `cloth_05`, `cloth_06` (9). Note (2026-11-25, cold-read resolution b; [code `rig_hierarchy.py` `build` l.447-458; data: 13.6 legacy table]): this list says these names sit in both skeletons and may deform; the ROLE of a joint is set by vertex use alone, and `cloth_04` and `cloth_06` have 0 vertices in the body and head meshes, so their role is `helper:unused` (13.6), while `origin` has 0 vertices too and is `helper:attach`. The two statements do not conflict: "capable" is not a role. `cloth_05` is the only `cloth_04..06` joint with vertices ~~[assumption: from the 13.6 role list, which names `cloth_04` and `cloth_06` as unused and not `cloth_05`]~~ → **measured 2026-11-29b comparer, [data: reference `pl0000_ng.md6mesh` / `pl0010_ng.md6mesh`, `rig_hierarchy.py` `skin_stats`]**: `cloth_04` 0 in both, `cloth_06` 0 in both, `cloth_05` 0 in body and 1 in head; CHR-O40 closed.
* The head skin and body skin both reference these nodes, so the jaw pose moves only the head skin's vertices (16,703 of 30,476) [data, rigging_report §11.3].
* `spine_02` is the one shared name with different immediate parents (4.1).

## 10. Character id prefixes

| Prefix | Family (`FAMILIES`) | Ids in table | Example (name from entityDef, where recorded) | Notes |
|---|---|---:|---|---|
| `pl` | player | 64 | `pl0000` Sebastian; `pl1000` Kidman; `pl9000` Joseph; `pl3100` Leslie; `pl8300` Ruvik; `pl2020` Tatiana | Sebastian is the only documented multi-model export |
| `em` | enemy | 69 | `em8400` Keeper (boxman); `em1100` Sadist (chainsaw); `em1000` Laura (reborn); `em0600` zombie; `em1200` trauma; `em8500` crocodile; `em8900` alpha3 | Keeper is `em8400` [data, stage9 CP1/CP2] |
| `np` | npc | 68 | `np00xx` Haunted (ch6 assembly `np00xx__0053_0150_0250`) | `np00xx` folders are part-built |
| `am` | animal | 5 | `am0100` (test in Part 3) | |
| `zz` | zombie | 2 | not named here | |
| `zb` | zombie_boss | 1 | not named here | |
| `cp` | (not a character) | 0 | `cp0376` holstered pistol; `cp0467` item | Attachment item folders (`wp/cp/it/tr`) |
| `wp`, `it`, `tr` | (not characters) | 0 | `wp8401` Keeper sack/hammer | Attachment item folders |
| `ch` | (not in table) | 0 | none | Only appears in the map classifier regex |

Total 209 ids, 1,157 meshes, 97 spawned (= ids with a non-empty `spawns`; exact rule `pipelines/character_export.md` s.17.11). 285 assembly rows = 209 defaults + 76 extras (np00xx 63, np10xx 7, np03xx 5, em0600 1; exact grouping `pipelines/character_export.md` s.4) [data, character_table.md, characters.json meta].

Name-to-id conflict: docs/character_notes.md §1 says DLC player families are "Kidman (`pl5xxx`) and the Keeper (`pl8xxx`)". Stage 9 uses `pl1000` for Kidman and `em8400` for the Keeper. The stage 9 mapping is newer and entityDef-based; treat the character_notes statement as unresolved (open item CHR-O06 in the pipeline doc).

## 11. Corrections in this file (in-place record)

* ~~No parent array is stored in the visible tables; the hierarchy must be inferred or taken from the morpheme asset~~ → parent arrays are stored in both `.md6mesh` payloads (2026-11-13, CP2; docs/hierarchy_search_encodings.md). Affects character_notes.md §3 and §9 (rig stage 2 text) and rigging_report §8.1, §13.3 (superseded by §12.7).
* ~~6 identity padding slots (167 = 161 + 6)~~ → 160 real ids + 7 padding in the body (rig stage 1, a4efd0c).
* ~~"Padded identity" permutation~~ → slot-order permutation (a4efd0c).
* ~~3/4-bone decode: `nibble` is the leading candidate~~ → `nested` adopted; `nibble` falsified (rigging_report §9.6, commit 4380b81).
* ~~Finger preset: fingers Z +1 on all 18 joints (rigging_report §12.1)~~ → left Z +1, right Z - after the mirror fix (viewer_finger_curl.md, commit ae6b919).
* ~~Map `md6mesh_format.md`: "characters: weights not stored in an obvious place"~~ → weight byte 23, id map through the permutation (this file, section 3). Map doc is still correct for props.

## 12. Helper-driver record counts (helper_drivers.md s.2)

Counts from `tew_character_export/docs/helper_drivers.md` s.2 [data]:

- `pl/pl0000.md6` has 135 records that name a target: 12 `expression`, 116 `event`, 4 `prop`, 3 `tag`.
- The coat-outfit ~~`pl0000.bmn`~~ → `pl0020.md6.decl` has 11 target-bearing `expression` records (12 in total).
- Of 2,263 unique `.decl` payloads scanned, 247 contain a target name.
- The `expressions` block holds 12 records (s.2.1), event records 116 (s.2.2), prop records 7 (s.2.3). The 4 `prop` records above and the 7 in s.2.3 differ in scope: the table counts records naming a target, s.2.3 counts all prop records [assumption from the wording; not re-counted here].

## Sources

- tew_character_export/docs: rigging_report.md, character_notes.md, helper_drivers.md, hierarchy_stored.md, hierarchy_search_encodings.md, hierarchy_search_decls.md, hierarchy_search_plan.md, hierarchy_shared_joints.md, hierarchy_stored_export_verification.md, stored_pose_comparison.md, name_pool_fix.md, character_table.md, character_export.md, viewer_finger_curl.md, checkpoint5.md, cp5_cpu_render_fallback.md, stage9_regression.md
- tew_character_export/README.md; scripts/md6skin.py, scripts/character_table.py, scripts/pkgscan.py, scripts/export_character.py (FAMILIES, CHARACTER_PREFIXES, COMPOSITIONS)
- tew_map_export/docs/md6mesh_format.md; tew_map_export/scripts/build_placements.py (CHAR_MD6 regex, line 78)
- history/claude_project/: stage9_character_agent_prompt.md, stage9_checkpoint1.md, stage9_part2_agent_prompt.md, stage9_checkpoint2.md, stage9_part3_agent_prompt.md
- git log: tew_character_export (53 commits)
- Related: formats/models.md (generic md6 layout; the KB file is the one to edit, L10 closed 2026-11-17); pipelines/character_export.md (pipeline, regressions, open items)


## 13. Layout and code rules for a rebuild (2026-11-17)

(Sections 13 and 14 follow the Sources block; numbering is continuous. 13.13 and 13.13a come before 14. (2026-11-24, review))

Source: the reader and builder code (`tew_character_export/scripts/`, `tew_map_export/scripts/md6mesh_parse.py`), plus one read-only check of the extracted `pl0000_ng.md6mesh` in the work folder (1,804,406 B, n = 161, t = 21). Evidence tags as in the top of this file; [code, file:function] names the function that does the job.

### 13.1 File order (pl0000_ng, n = 161, t = ceil(n/8) = 21) [data, code md6skin.py, char_rig.py]

| Offset | Size | Content |
|---:|---:|---|
| `0x00` | 4 | magic `1A 36 4D 4D` |
| `0x04` | 4 | stamp, u32 BE |
| `0x08` | 24 | default bbox, 6 x f32 BE (-16 .. 16); not the mesh bbox |
| `0x29` | 4 | u32 BE `nameTblRel`; name table starts at `0x2D + nameTblRel` (= `0x1DED`) |
| `0x30` | 1 | `n` (161 = `0xA1`) |
| `0x5D` | 40 x 8t (6,720) | per-slot block of 40-byte records. Contents not decoded (3,384 of 6,720 bytes non-zero). Not needed for export. [UNKNOWN] |
| `0x1A9D` | 2 x n | parent array, int16 BE; slot 0 = -1 (root), other entries are 0-based slot indices. Locator `0x5D + 40 x 8t`, an absolute offset. |
| `0x1DED` | variable | `n` x { u32 LE length, ASCII }; slot 0 = `origin`; name table ends at `0x2708` |
| `0x2708` | 32t - 4n + 1 (29) | zero padding (checked: all zero; `0x2725 - 0x2708 = 29`) |
| `0x2725` | 8t - 1 (167) | joint-id permutation list (slot order; ids 1..160 real, 161..167 padding) |
| `0x27CC` | 48 x 8t (8,064) | IBM table: 8t x 12 f32 BE, row-major 3x4, model to joint. Slots >= n are identity. |
| `0x474C` | 24 | mesh bbox, 6 x f32 BE |
| `0x4764` | 4 | u32 BE `nSub`, then the submesh records (13.2) and the material table |

Offset chain [code md6skin.py `_perm_offset`, md6mesh_parse.py `parse`]:
`bbox = names_end + 424t - 4n`; `IBM = bbox - 48 x 8t`; `perm = IBM - (8t - 1)`. The parent array is not part of this chain. Its locator is absolute, and in pl0000 it sits before the name table. The earlier question of a 40-byte locator stride against a 48-byte IBM stride is closed: they describe different blocks.

### 13.2 Submesh record and vertex (map parser; character meshes use the same) [code md6mesh_parse.py `parse`]

- `u32 LE` name length + name; `u32 LE` material length + material path; `u8` flags (always 1); `u32 BE` vertex count; `u32 BE` triangle count; 24-byte bbox (6 x f32 BE); vertices (32 bytes each); `u16 BE` indices, 3 x triangles, triangle list, no restarts; 11-byte trailer.
- Vertex: f32 BE x, y, z, u, v (bytes 0..19); packed normal bytes 20..22, `(b-128)/127`, renormalise; byte 23 = weight byte (`skin_raw`); packed tangent bytes 24..26; byte 27 = handedness; bytes 28..31 = four 1-based joint ids (id to slot through the permutation, 13.3).
- Material table after the submeshes: `u32 BE` count (draw entries, usually > `nSub`); per entry `u32 LE` length + path, `u32 BE` submesh index, `u32 BE` first vertex + `u32 BE` last vertex (inclusive). ~~8 bytes (7 zero + 1 unknown)~~ → two vertex bounds (2026-12-01); the entry is a draw call, not one per submesh (`formats/models.md` s.2c-bis). The record and draw paths are identical in all 47 sampled models.
- Winding: stored clockwise; the exporter writes `(a, c, b)` [code build_character_glb.py `main`, `T[:, [0, 2, 1]]`].
- Vertex and normal are in Z-up bind space, render units (128 = 1 map unit).

### 13.3 Joint id to slot, and weight decode [code md6skin.py `Skin`, export_character_rigged.py `decode`, `quantize`]

- `slot = index_of(id in permutation) + 1`; name = `names[slot]`; bind = `IBM[slot]`. A vertex id that is 0 or not a real slot falls back to the root joint `origin` in the export.
  - The `+1` is part of the shipped format, not an off-by-one to fix (2026-11-29b comparer; [data: seven builder rigged glbs vs the reused reference, code `md6skin.py` `slot`]). `names[0] = origin` is the root joint, prepended explicitly to each skin list by `export_character_rigged.py` `skin_joint_names`; it is **not** the slot of permutation id 1. A builder resolved the 2026-11-29b CONFLICT the other way (`slot = index_of(id)`, 0-based) and shifted every joint name by one: rigged node order first differs at index 1 (builder nodes 1/2 `prop_00`/`prop_01`, reference 110/111), all JOINTS_0 joint sets and slot orders differ on every vertex (9,739 / 35,410 / 37,140 / 2,118 / 3,616 / 20,452 / 482 vertices of the seven variants), IBM max diff 256 and node matrices 12.75-64.43, while every count still matched. Keep the 1-based slot for names, binds, vertex ids, real-id hints (13.4) and attachment roots (13.7).
- Weight byte `b` = vertex byte 23; `h = (b >> 4)/16`, `l = (b & 15)/16`.
```
d = number of distinct values in the 4-tuple js
d == 1 : [(js0, 1)]
d == 2 : [(js0, 1-h), (js1, h)]                      (proven, 2-bone)
d >= 3 : [(js0, (1-l)(1-h)), (js1, (1-l)h), (js2, l(1-h)), (js3, l*h)]   (nested; best supported)
accumulate duplicate ids (a,b,c,a), drop w <= 1e-9, normalise,
sort by weight descending, keep 4,   [code: the d >= 3 path only; see note]
q_i = round(w_i * 65535), pad to 4, q_0 += 65535 - sum(q)
```
Note (2026-11-17, code `export_character_rigged.py` `decode`): the d == 2 branch returns `[(js0, 1-h), (js1, h)]` unchanged. It does not accumulate duplicates and does not drop zero weights. Two results follow. (a) `js0 == js1` with a nonzero weight byte would lose the second id; no vertex of pl0000, pl9000, em1000 or np00xx has this (count 0, `<rebuild_test>/chr_compare`). (b) A zero second weight is still listed, so an influence count that filters zeros gives 1 where the code list has 2. Otherwise the first-appearance reading (rebuild) and the positional reading (code) are identical.

The `nibble` scheme (`[(js0, 1-h-l), (js1, h), (js2, l)]`) exists only for the `--weights nibble` A/B. Duplicates are summed, so JOINTS_0 never repeats an id. [assumption: nested, see 3]

Slot order in the glb (CHR-O24, 2026-11-18; [code] `export_character_rigged.py` `decode`, `quantize`; [data] np00xx assembly reference, 3,616 rigged vertices):
- d == 1: one slot.
- d == 2: not sorted. Slot 0 = js0 with weight 1-h, slot 1 = js1 with weight h, in the stored order. Slot 1 is the heavier one when h > 1/2.
- d >= 3: accumulate duplicate ids, drop w <= 1e-9, normalise, then sort by weight descending. Equal weights keep first-appearance order in js (stable sort).
- `quantize`: q_i = round(w_i x 65535) in slot order, padded to 4; q_0 += 65535 - sum(q). Only slot 0 takes the remainder, so with tied weights slot 0 can end one unit below slot 1.
- Evidence: 2-joint vertices (1,404 in the reference) have slot 1 heavier by more than one unit in 409 cases, all with h > 1/2 (raw order). A further 36 have equal weights (h = 1/2) and read one unit inverted from the remainder. 3-joint vertices (306): no inversion. 4-joint vertices (559): 98 inversions, all exactly one unit (ties plus the remainder). So the 3- and 4-joint rule is weight descending.
- The KB build sorted the 2-joint branch too (`src/build_char.py` skin writer, `sorted(pairs, key=-w)`). That is the whole CHR-O24 difference: 409 of 3,616 vertices (11.3 %). Phase B (2026-11-18, [data]): the slot order equals the reference on every rigged vertex of the seven variants (em1100 9,739; em8400 35,410; em8400 attach 37,140; np00xx 2,118; np00xx assembly 3,616; pl1000 20,452; am0100 482).

### 13.4 Skeleton from the stored parents [code char_rig.py `stored_parents`, `merge_parents`, `validate_tree`, `tree_order`]

- `stored_parents(path)`: `n = raw[0x30]`; `offset = 0x5D + 40 x 8 x ceil(n/8)`; read `int16 BE[n]`; checks: `par[0] == -1`, `par[i] < i` for i >= 1, exactly one root.
- `merge_parents(trees)`: the first tree (body) is the master. Shared names keep the master parent; differing parents are recorded as conflicts (printed, not fatal). `validate_tree`: exactly one root, every node reachable.
- `tree_order(parents, slot_hint)`: parents-first depth-first walk; children sorted by the slot hint (position of the name in the master mesh's real-id order), ties by name. The node index of a joint is its position in this order. Definition of "real-id order" (2026-11-25, cold-read resolution; [code `md6skin.py` `Skin.real_ids` l.77-78, `export_character_rigged.py` l.263-265]): `real_ids()` = the joint ids that appear in the permutation list (s.13.1) and are not padding (their slot < n), sorted ASCENDING by id; the hint list is `[name(id) for id in real_ids()]` and `hint[name]` = its index in that list. It is neither the slot (permutation position) order nor the name-table order. Names absent from the master get hint 10^6; ties break by plain string comparison of the name.
(2026-11-18, CHR-O28) The master is always the first path. For an assembly that is the base default mesh (`np00xx_ng`), although none of its submeshes is emitted. The slot hint is the position of the name in the base's `real_ids()` list. Details: s.13.12. The `slot < n` filter uses the 1-based slots of s.13.3; re-indexing them 0-based moved `prop_00`/`prop_01` to the front of the tree on all seven variants (2026-11-29b comparer; [data]).
- Sibling order (2026-11-17, rebuild test): the rebuild sorted siblings by index in the merged file order (body names first, then head-only names). The code sorts by body slot with head-only names last (`1e6`). The parent map is the same; in pl0000 the order first differs at index 29 (code `jaw_tip`, rebuild `mouth_d_r_middle`). Other characters have one mesh, so the orders match.
- Shared-bind check (2026-11-17, `char_rig.bind_globals` on both files): 20 names are shared besides `origin`; 14 differ by more than 1e-4 render units between body and head. Largest: normal-map helpers (0.93 max, dropped from the skin), `jaw` ~~0.026~~ → 0.026 is the largest entry of the 4x4 difference and lies in the rotation block; the jaw translation difference is 0.0133 (2026-11-17, expr_check); `head` and `cloth_04..06` about 0.013 (translation only), `neck_00` 0.00005, `spine_02` 0.00005. `merge_parents` keeps the body; the code takes the body bind for every shared name (`export_character_rigged.py` `bind_of`). The rebuild's bind check is tautological and did not see this.

### 13.5 Bind frames, units and inverse binds [code export_character_rigged.py `main` section 1; build_character_glb.py `YUP`; char_rig.py `bind_globals`]
```
B_n     = inverse(4x4 from IBM[slot(n)])                 render units, Z-up
C       = YUP 3x3 = (x, y, z) -> (x, z, -y)
D       = diag(1/128, 1/128, 1/128, 1)                   (rows 0-2 scaled)
BP_n    = C4 . D . B_n
IBM'_n  = inverse(BP_n)   written transposed, float32 MAT4 (column-major)
local_n = inverse(BP_parent) . BP_n    (root: local = BP_root); written transposed
```
Vertices use the same C and 1/128: `pos = (C . v) / 128`; normals `C . n`, renormalised.

Numbers (2026-11-17, pl0000, rounding from the 6-decimal stored values): origin rotation column norms 0.0078125 = 1/128 (det 4.77e-7); child local rotation columns 1.0 within 1.3e-4; child local translations up to 92.5 render units. Same pattern for pl9000, em1000 and np00xx.

Note on D (2026-11-17): the code scales the whole top three rows, so every BP has rotation `R/128`. The consequences are: the root carries the scale, child locals are `inverse(B_p) . B_n` (render units, unit rotation), and the bind check still holds because `IBM' = inverse(BP)`. The Blender pose-reset symptom in CHR-B21 ("1/128 joint scale") is the same effect. A translation-only D gives the same bind pose and skin, with different node matrices; ~~Sebastian's byte-identical outputs require the code's form.~~ → the code's form is what the exporter writes; whether Sebastian's outputs are byte-identical is unresolved (`pipelines/character_export.md` s.9a) (2026-11-24, review). [assumption: the posed result is the same; not tested (D-scaling untested)]

### 13.6 Armature and glTF layout, rigged path [code export_character_rigged.py `main` sections 4-6; validate_character_glb.py `skin_checks`]

- Node order: joint nodes `0..n_j-1` (tree order); then one mesh node per source mesh that has primitives (identity matrix, `skin` = its skin index); then the armature root `<id>_rig` (identity; `sebastian_rig` for pl0000 legacy), with children = [root joint node, mesh nodes]. Scene nodes = [armature root]. (2026-11-18, E2E C: the root is the last node, after the mesh nodes, and the scene is named `TEW character (rigged)`; the reference em1100 rigged glb has `body_mesh` at node 113 and `em1100_rig` at 114. A rebuild that put the root first failed the node check.) Mesh node names (`export_character_rigged.py` `mesh_name` l.104-115, [code]): `body_mesh` for the body role, `head_mesh` for head, `<mesh>_attachment` for attachments, otherwise `<mesh>_mesh`. ~~The em1100 and em8400 references confirm `body_mesh`; the other forms are [code] only.~~ → The em1100, em8400 and np00xx references confirm `body_mesh`. The np00xx assembly reference confirms `head_mesh` for the slot 0 part and `<file>.md6mesh_mesh` for the slot 1 and slot 2 parts (`np00xx_0150_ng.md6mesh_mesh`, `np00xx_0250_ng.md6mesh_mesh`) (2026-11-18, CHR-O27). `<mesh>_attachment` is not reached by the five E2E C ids: the em8400 `--attachments` reference has one mesh node (weapon submeshes are merged into the body). It stays [code] only.
- Skins: one per source mesh. `joints` = [root joint] + that mesh's real joints, minus the root, minus `*_normalmap` helpers. ~~... unless a vertex references them~~ → **two paths (2026-11-29b comparer; [code `export_character_rigged.py` `skin_joint_names` l.428-441; data: reference skins 149/67]): on the LEGACY path (`role` table present, `pl0000`) every `_normalmap` helper is dropped UNCONDITIONALLY — a vertex reference does not keep it in the skin; on the GENERIC path (`role` empty) a `_normalmap` helper is dropped only when no vertex references it (`n not in refs`). The wording "unless a vertex references them" is true only on the generic path; applying it to `pl0000` would give skins 161/79 instead of 149/67. All 12 reference normalmaps actually have 0 vertices in both meshes (13.6 counts), so the two paths agree on this data, but the rule itself differs.** (Generic path: `role` is empty, so the rule is `helper_role`. Defined 2026-11-17 [code, `export_character_rigged.py` `helper_role` l.119-127]: `helper:normalmap` if the name ends `_normalmap`; `helper:other` if it starts `sup_` or `bn_`, or contains `_sup_`, `_bn_` or `twist`; otherwise no role. A helper with no role that no vertex references is left out of the skin (l.435); the role used is `role` from the table or else `helper_role` (l.581).). Sorted by node index. `skeleton` = armature root. `inverseBindMatrices` = MAT4 float32, one per joint. (2026-11-18, CHR-O28, [data] np00xx assembly reference) The joints are in node-index order, not in the mesh's own slot order: skin 0 (109 joints) is ascending node index.
- External attachments: skin joints = {`origin`, target}; every vertex 65535 to the target.
- Helper node extras: `tew_role` = `helper:normalmap` (name ends `_normalmap`) or `helper:other` (prefix `sup_`/`bn_`, or contains `_sup_`, `_bn_`, `twist`), and `skin_joint` (bool). ~~Applies to every rigged export.~~ → Applies only on the generic path (no legacy table). For `pl0000` the legacy table `rig/hierarchy_stored.json` gives each joint's `role` and the exporter writes that value verbatim; without the table (added 2026-12-04, `3908bbd`) `stored_roles()` computes the same 219 roles with the vertex-count rule below, so `pl0000` keeps its legacy roles either way (`export_character_rigged.py` l.215-233 and l.581-584). The table has `deform` 187, `helper:attach` 13 (`attach_00`, `attach_01`, `attach_02`, `attach_05`, `attach_07`, `attach_cam`, `attach_em00`, `attach_em01`, `attach_em02`, `attach_l_hand`, `event_pos`, `origin`, `trajectory`; `attach_06` is `deform` with 230 vertices, `attach_03` and `attach_04` are not among the 219 joints), `helper:unused` 7 (`bag_00`, `belt_01`, `bn_r_shoulder`, `bn_vestbackflap`, `cloth_04`, `cloth_06`, `tongue_00`), `helper:normalmap` 12. So `sup_*` and the other `bn_*` joints are `deform` and get no extras. The reference glb has extras on exactly 32 nodes (2026-11-18, E2E B; [data]). Generic path (no legacy table) uses `helper_role` only; the vertex-count rule below is legacy-only. (2026-11-18, E2E C: a rebuild that used the vertex-count rule on five ids wrote `tew_role` on 21 nodes of em1100 where the reference writes 8 `helper:other` nodes and no role on `origin`.) Role rule from the vertex counts (2026-11-18, pass 2, [data], legacy ids only): `helper:normalmap` if the name ends `_normalmap`; else `helper:attach` if vertices = 0 and (name starts `attach`, or is `origin`, `trajectory`, `event_pos`); else `helper:unused` if vertices = 0; else `deform`. It reproduces all 219 legacy roles with 0 mismatches, so the legacy file is not needed for roles. **Measured 2026-11-29b comparer ([data: reference meshes; `rig_hierarchy.py` `skin_stats` l.409-422]): `attach_06` 230 vertices in body / 0 in head (`deform`); `origin`, `trajectory`, `event_pos` and the 10 other attach names 0 in both (`helper:attach` 13); `cloth_04` and `cloth_06` 0 in both and `cloth_05` 0 in body / 1 in head → 7 `helper:unused` (`bag_00`, `belt_01`, `bn_r_shoulder`, `bn_vestbackflap`, `cloth_04`, `cloth_06`, `tongue_00`); all 12 `_normalmap` 0 in both; 187 deform. CHR-O40 closed. The byte fields must be read at 32-byte stride (s.3) — a contiguous read gives a different split and was the 2026-11-29b builder's error.** Which vertices are counted (all submeshes of the body `pl0000_ng` and the head `pl0010_ng`, one count per vertex per distinct nonzero joint id, weights ignored, shared names summed, id 0 skipped): [character_export_rebuild.md](../pipelines/character_export_rebuild.md) step 6 (2026-11-25, cold-read resolution b; [code `rig_hierarchy.py` `skin_stats` l.408-422]). `skin_joint` (bool) is true on the 20 helpers that appear in a skin's joint list (2026-11-18, [code `export_character_rigged.py` l.583-584; data]).
- **`skin_joint` predicate (2026-11-28, comparer; [code `export_character_rigged.py` l.428-443, l.584-587; data: four references]).** On every node with a helper role the exporter writes `extras.skin_joint = any(n in names for names in skin_names)`, i.e. true iff the joint is in at least one mesh's skin joint list. The skin list is `[root_joint] + real ids`, minus `*_normalmap` helpers (unconditionally on the legacy path, only unreferenced ones on the generic path — see the skins bullet above, 2026-11-29b). On `pl0000` that gives attach 13 true, unused 7 true, normalmap 12 false (20 true, 32 extras). On the **generic path** every helper with `helper:other`/no role is kept in the skin, so **all** helper nodes are true (pl9000 12/12, em1000 20/20, np00xx 32/32). A role-based shortcut (`attach`/`unused` only) matches `pl0000` by coincidence but writes false on every generic helper and fails the metadata check; it is not the rule (2026-11-28 rebuild, GUESS 4).
- Node transforms are written as glTF `matrix` (column-major of `local_n`, `export_character_rigged.py` l.578), not as TRS. Nothing decomposes the scale: the 1/128 is in the origin node's matrix, and child matrices are unit-rotation (2026-11-17, observed in the exporter's pl0000 glb: 219 joint nodes 0-218, mesh nodes 219-220, armature root `sebastian_rig` node 221, 222 nodes in total).
- Sebastian's skeleton is body `pl0000_ng` + head `pl0010_ng` only (`BODY_MESH`, `HEAD_MESH`, l.60-61 and l.206-207; `characters.json` `default_sources`). The coat `pl0020_ng` is a material source only and is not merged: 161 + 79 - 21 = 219 joints. Its 156 joints are not in the rig (2026-11-17; answers the coat question in the rebuild gap list).
- Exporter run (2026-11-17, `--character pl0000 --no-textures`): 2 skins (149 and 67 skin joints), 21 primitives, 48,093 vertices, 55,094 triangles, 12 materials.
- Unrigged glb (static, `build_character_glb.py`): one node per source mesh file (name = file stem, matrix = ~~C~~ → `YUP` column-major `[1,0,0,0, 0,0,-1,0, 0,1,0,0, 0,0,0,1]`, 2026-11-17 expr_check: `build_character_glb.py`, `dump/characters/pl0000/out/pl0000.glb`), no skins, positions already `/128`. Mesh names in the reference glb are `pl0000_ng.md6mesh` and `pl0010_ng.md6mesh` (unrigged and rigged); the rigged mesh nodes are `body_mesh` and `head_mesh` on the legacy path (2026-11-18, E2E B).

### 13.7 Attachments [code char_rig.py `attachment_root`, `plan_weapons`, `plan_external`, `pick_attach_joint`, `rigid_transform`]

- `attachment_root(parents, weights)`: the topmost weighted joint (its parent is not weighted); if several, the heaviest. This is the grip (Fix A, CHR-B12).
  - The weights are those of the ITEM's own weapon submeshes, with vertex ids mapped through the 1-based slot rule (s.13.3) before the parent test; the grip must start with the item's stem (`wp8401_00`). This is the same rule as the "item chain root" of [character_export.md](../pipelines/character_export.md) s.6, not an alternative to it (2026-11-29b comparer; [code `char_rig.py` `plan_weapons` l.237-263]). A builder that applied the topmost-weighted-root test with 0-based ids to the body mesh got `cloth_17` (a body joint), used `T = B[attach_00] · inverse(B[cloth_17])` and failed the em8400 `--attachments` geometry (POSITION max 0.94844, NORMAL 1.80670 on both glbs) while all counts matched. With the grip corrected to `wp8401_00` and target `attach_00`, the 2026-11-29b fix round still failed POSITION 1.29522 / NORMAL 1.58720 because T was built from the glTF bind BP instead of the game-space B (transform bullet below; 2026-11-29b fix-round comparer; [data]).
- Submesh rule (`plan_weapons`): a submesh whose material is `characters/{wp,cp,it,tr}/<folder>` with a folder other than the base id. If its root name starts with the item's stem (e.g. `wp8401_00`), it is moved. If its root is a body joint (holster/hip), it stays in its authored place.
- Socket: `pick_attach_joint(base_bind)` tries `attach_00`, `r_hand`, `attach_01`, `l_hand`, `origin` in that order.
- External item (`plan_external`, AttachingItemList): root = `attachment_root` over the whole item. If the root name exists in the base skeleton (cp0376: `pelvis`), target = that name; otherwise target = socket.
- Transform: ~~`T = B_target . inverse(B_source_root)`, applied to vertices (`P . M3^T + t`) and normals before `C` and `/128`.~~ → `T = B_target · inverse(B_source_root)` applied to vertices (`P · M3ᵀ + t`) and normals before `C` and `/128`, where **B is the game-space bind of s.13.5, `B_n = inverse(IBM)`** — the raw 12-float IBM read as the top three rows of a 4x4 with last row `(0,0,0,1)`, with **no `C4` and no `D`**. It is **not** the exported glTF bind `BP_n = C4 · D · B_n`, which is YUP-rotated and 1/128-scaled; conjugating T with BP and then applying it before `C`/`/128` leaves the counts, JOINTS_0, WEIGHTS_0, IBM and node matrices equal but moves the weapon (em8400 `--attachments` POSITION max 1.29522, NORMAL 1.58720 on both glbs, 2026-11-29b fix round; [code `char_rig.py` `bind_globals` l.136-147, `build_character_glb.py` l.413-417; data: from the shipped `em8400_ng` mesh the correct B gives T with translation `[-0.277, -42.481, 66.386]`, reproducing the reference weapon vertices to 3e-8, while the YUP/D-conjugated T reproduces the builder glb to 1.5e-8]). The earlier `cloth_17` failure (0.94844 / 1.80670) was the wrong grip; this one is the wrong bind space with the right grip (`wp8401_00` → `attach_00`).

### 13.8 Hinge presets [code rig_hinges.py `pick`, `main`; viewer index.html `PRESETS`, `applyPose`]

`rig_hinges.py` reads a rigged glb (default ~~`out/sebastian_rigged_stored.glb`~~ → `out/sebastian_rigged.glb` in the code `l.61`; the usage text at l.27 names the stored file; a relative path is resolved against the work folder; (2026-11-25, cold-read resolution b) and writes `rig/hinges_stored.json` (viewer name). It also loads `rig/hierarchy.json`, which must exist, though its value is not used [code, `rig_hinges.py` l.179]. `TRIAL` = 30.0 degrees (l.46). Calls that pass no angle use `TRIAL`: jaw, forearm, shin and head [code, l.118, 122, 126, 181]. The upper arm passes `deg` (clamp of 0.85 x need, 30 to 50; l.176-177). CG15 closed on this basis.

- For a joint, the candidates are the six signed local axes `+/- e_k` of the joint's bind rotation. World axis = `R_bind . (sign e_k)`. Rotate the joint's subtree by `TRIAL` about it (about the joint origin); measure the displacement `d` of a target point. Score = `along - 0.35 x side`, `along = d . desired`, `side = |d - along x desired|`. Keep the best.
- Targets: jaw `jaw_tip`, desired (0,-1,0), 30 deg. Forearm `hand`, desired = unit(shoulder - hand). Shin `foot`, desired = unit(-1, 0.35, 0). Upper arm `hand`, desired (0,-1,0), deg = clamp(0.85 x need, 30, 50), need = acos(-arm_y) in degrees, arm = unit(hand - upperarm). Head `nose_center`, desired (0,0,1).
- Fingers: segments `_01` and `_02` of thumb, index, middle, ring, pinky; target = next segment; 28 deg for the choice. Palm normal `cross(k, f)` with `k = unit(index_00 - pinky_00)`, `f = unit(middle_01 - middle_00)`; for the right hand the normal is negated. Score = `|world . k| + 2 x curl`, `curl = -(d . palm_n)`.
- Output: `{source, trial_deg, joints: {name: {axis, sign, local, deg, moved}}}`. Field meaning (2026-11-25, cold-read resolution; [code `rig_hinges.py` `pick` l.98-113, `main` l.115-198]): `source` = base name of the glb read; `trial_deg` = 30.0; per joint `axis` = `X`, `Y` or `Z` (the winning local axis letter), `sign` = +1 or -1, `local` = the unit vector `[sign on axis k, 0 elsewhere]` in the joint's own frame (the viewer's `rotateOnAxis` axis), `deg` = the angle used for the trial (30, 28 for finger joints, the clamped value for upper arms), `moved` = Euclidean length (glTF units, i.e. render units / 128) of the target point's displacement under that trial; finger joints also carry `toward_palm`, the curl component along the negated palm normal. The glb is read in glTF Y-up space (so "jaw down" is `(0,-1,0)`); `rotate_about` rotates the joint's whole subtree about the joint's bind position; `kids` = the node and all its descendants. Side prefix (2026-11-25, cold-read resolution b; [code `rig_hinges.py` `main` l.115-198]): every name in the targets and finger rules above is written without the side for brevity; the code builds them as `<s>_<name>` with `s` in `l`, `r`: forearm joint `<s>_forearm`, target `<s>_hand`, desired = unit(`<s>_shoulder` - `<s>_hand`); shin `<s>_shin` to `<s>_foot`; upper arm `<s>_upperarm` to `<s>_hand`; fingers `<s>_<finger>_0<seg>` with target `<s>_<finger>_0<seg+1>`; palm normal from `<s>_index_00`, `<s>_pinky_00`, `<s>_middle_00`, `<s>_middle_01`; `jaw`, `head` (target `nose_center`) and `jaw_tip` have no side. The palm-normal negation is for `s == "r"` (the right-hand skeleton is a mirror, so the cross product flips). The joint set is exactly: `jaw`, `l/r_forearm`, `l/r_shin`, finger joints `_01` and `_02` of five fingers per hand (when the next segment exists), `l/r_upperarm`, `head`.

Viewer presets (`index.html` `PRESETS`; magnitudes in degrees): `arms` 43 on `l/r_upperarm`; `arms_raised` -90; `head` 40; `jaw` 18; `elbow` 60 on `*_forearm`; `knee` 60 on `*_shin`; `wrist` 90 on `*_hand` with `dynamicAxis: forearm` (axis = the bone direction, in the hand's local frame); `fingers` 40 on every joint matching `_(index|middle|ring|pinky)_0[12]$`.

`applyPose` order: reset every joint to bind (local quaternion and position); apply each preset joint with `rotateOnAxis(local hinge, mag x DEG)`; apply the slider state with `rotateOnWorldAxis`; then `applyHelpers`. Each rotation pivots on the joint origin.

### 13.9 Helper drivers [code helper_rules.py `parse_expressions_text`, `scale_rule`, `twist_swing`; retarget_bvh.py `main` (helper loop); viewer index.html `setupHelpers`, `applyHelpers`]

Parse. The `expressions` block of ~~`pl/pl0000.md6`~~ → `generated/decls/md6def/pl/pl0000.md6.decl` (body table, mesh name contains `pl0000`) and ~~`morpheme/binary/le64ng/pl/pl0000/pl0000.bmn`~~ → `generated/decls/md6def/pl/pl0020.md6.decl` (coat table, mesh contains `pl0020`) (2026-11-17, rebuild test; the `.bmn` entry is a 4.8 MB binary and is not the coat text). Each record is `expression { scale ( s0 s1 ) joint "helper" joint_ref "driver" }`. The code extracts both files into `<work>/helper_drivers/` on first use (`_ensure_sources`, via `trace_helper_refs`). Correction (2026-11-17, expr_check): it asks the CP1 inventory for the labels `pl/pl0000.md6` and `morpheme/binary/le64ng/pl/pl0000/pl0000.bmn`; those labels resolve to the right bytes (sha256 prefixes 40596282 and 07062707). A file already in `helper_drivers/` is used without extraction. The regex is `scale\s*\(\s*(num)\s+(num)\s*\)`; `joint "..."`; `joint_ref "..."`. Spec file `rig/helper_rules.json`: `{schema: 1, mapping: "twist_swing", compose: "tw_sw", tables: {body|coat: {source, mesh, rules: [{helper, joint_ref, s0, s1}]}}}`.

Apply, for each rule (helper h, driver f), with `pf = parent(f)`, `ph = parent(h)`, bind frames `R_*` and local rotations `L_f` (relative to the parent):
```
C     = R_h^T . R_pf                                       (bind; viewer: helperWorld^-1 . parentWorld)
delta = L_f_now . L_f_bind^T                                (viewer: ref.q . refBind^-1)
axis  = unit(P_f - P_pf) in the helper frame                (bone direction; R_h^T . world axis)
                                                            (2026-11-25, cold-read resolution; [code `check_helper_rules.py` `apply_new` l.151-171, `Rig.__init__` l.86-108]: `R_x` = rotation part (columns normalised to unit length, `rot` l.68-70, so the 1/128 scale drops out) and `P_x` = translation of the BIND global matrix of node x, taken from the rigged glb's node matrices (glTF Y-up, 1/128 scale); `pf = parent(f)`, `ph = parent(h)`; `L_f_bind`, `L_f_now` = rotation part of the node's local matrix, `delta = L_f_now . L_f_bind^T`; the new `helper_local` rotation is `rot(L_bind[h]) . Q_out`, the translation is kept)
Q     = C . delta . C^T                                     (as quaternions)
tw    = normalise(projection of Q.xyz on axis, Q.w), sign flipped so tw.w >= 0; sw = Q . conj(tw); Q itself is sign-flipped to Q.w >= 0 first [code, `helper_rules.py` `twist_swing` l.243-254] (CG4 closed)
q_out = tw^s0 . sw^s1                                       (mapping twist_swing, compose tw_sw)
helper_local = bind_local(h) . q_out                        (translation unchanged)
```
`quat_pow(q, p)` is axis-angle with the angle multiplied by `p`. Quaternions follow the glTF `(x, y, z, w)` order. The viewer applies the same formula after the presets. The retarget bake applies the rules to the dance clip. `mapping = swing_twist` is the A/B for the other reading (CHR-O05).

The count "13 parsed rules, 12 applied" is the deduplicated union of the body and coat tables against the Sebastian rig (`sup_spine_00` is not in the body mesh). Parse check (2026-11-17, `helper_rules.parse_expressions_text` on the two decls): body 12 rows, coat 12 rows, union 13; the only coat-only row is `sup_spine_00` / `spine_00` (0.5, 0.5). Body and coat share 11 helper names.

~~Reproducibility (2026-11-17): `helper_rules._ensure_sources` extracts `morpheme/binary/le64ng/pl/pl0000/pl0000.bmn` into `helper_drivers/pl0000.bmn`. That gives the 4.8 MB binary, not the 2,055-byte coat decl ... A fresh run therefore does not reproduce the dumped coat table.~~ → Reproducibility (2026-11-17, expr_check, `expr_check/REPORT.md`): a clean run of the unmodified `helper_rules.py` reproduces the dumped tables. The label `morpheme/.../pl0000.bmn` gives the 2,055 B coat decl (sha256 prefix 07062707acf8d4bd), not the 4.8 MB binary. The label `pl/pl0000.md6` gives the 1,246,436 B body decl (40596282961644dd). Trap: if `helper_drivers/` already holds files (for example the 662 B and 1,329 B copies left by the rejected md6def attempt), `_ensure_sources` returns them unchanged and the run parses 0 records. Empty the folder before a clean run.

### 13.10 Expected values from the reader (2026-11-17)
- `pl0000_ng.md6mesh`: 1,804,406 B; n = 161; names end `0x2708`; parent locator `0x1A9D`; IBM `0x27CC`; bbox `0x474C` (all re-derived, not copied).
- Permutation length 167; real ids 1..160; padding 161..167 (matches CHR-B06).
- Vertex totals (2026-11-17): body `pl0000_ng` all 31 submeshes 45,199 vertices (55,305 triangles); head `pl0010_ng` all 9 submeshes 30,702; sum 75,901. The 48,093 figure is the runtime composition (the export default): 13 body submeshes named in the exporter's HEADLESS list (17,617 vertices, 23,046 triangles) + 8 head submeshes minus `m_eye_screen` (30,476 vertices, 32,048 triangles) = 21 primitives, 48,093 vertices, 55,094 triangles. Version A (body minus damage submeshes) = 21 primitives, 43,003 vertices, 52,420 triangles.

### 13.11 Discovery chain and counts (2026-11-17) [code pkgscan.py `MESH_RX`, `scan`, `character_meshes`; character_table.py `_build_characters`; measured on the 14 main packages]

- Payload scan: only the 14 main packages are read for payloads. The 13 extras (common, dlc, modelviewer, title) are presence-only (`pkgscan.EXTRA_PACKAGES`).
- Match: `generated/nextgen/characters/(\w+)/([^/]+)/model/([^/]+)\.(bmd6model|md6mesh)$` with prefix in pl, em, np, am, zz, zb. The id group is `[^/]+`, so underscore folders count (`np00xx_00xx`, `em0600_40xx`).
- Result: 10,180 matching entries (same mesh in several chapters), 1,157 unique names, one payload per name (first package wins in `meshes[mesh_name]`), 209 unique (prefix, id) pairs: pl 64, em 69, np 68, am 5, zz 2, zb 1.
- Pitfall (rebuild 2026-11-17): an id regex of `[a-z0-9]+` drops the 33 underscore ids (np 29, em 4) and gives 176 ids. Plain-id names over all 29 packages with a bmd6model suffix give 332; the same count over the 14 main packages gives 237. The rebuild mixed the two scopes.
- Meshes of other ids in a folder: `pl0001_ng`, `pl0003`, `pl0004`, `pl0005`, `pl0006`, `pl0016_ng`, `pl0010_ng`, `pl0020_ng` are separate ids in the table (`pl0001`, `pl0003`, ..., `pl0020`). `pl0000`'s own mesh is `pl0000_ng` only. Rig and default rules use `default_sources` (body, head) and `material_sources` (adds the coat).
- `pl9000.bmd6model` is not in the main packages. It exists only in the DLC presence packages (`dlc1_chapter1`, `dlc1_chapter2`, `dlc2_chapter3`, `dlc2_chapter4`, 706,553 B each, same payload), so the exporter's table has `pl9000_ng`, `_m`, `_l` only. (2026-11-25, cold-read resolution: read as two statements: the plain-named `pl9000.bmd6model` is DLC-presence-only and unread; `pl9000_ng`, `pl9000_m`, `pl9000_l` are the table's meshes and are payload-read from the main packages, which is why `pl9000` is among the 64 `pl` ids and why the Joseph validation and the reader tests ran on `pl9000_ng` [code `pkgscan.py` `_scan_package` l.260-292, `character_meshes` l.412-421]; by the code logic only: no table mesh can come from a presence-only package, and the package listing was not re-measured [assumption]. The sentence does not say the 706,553 B DLC payload is read.)

### Corrections in this section (2026-11-17)
- ~~"Parent array: offset `0x5D + 40 x 8t`, IBM `48 x 8t`: check against the IBM block" (open conflict in the gap audit)~~ → resolved: separate blocks; parent array before the name table, IBM at `bbox - 384t` (13.1).
- ~~D scales translation only~~ → rows 0-2 (13.5).
- Helper sources given as ~~bare resource names~~ → CP1 inventory labels (`pl/pl0000.md6`, `pl0000.bmn`; no package entry has these names, 2026-11-17 expr_check): the packages store them as `generated/decls/md6def/pl/pl0000.md6.decl` and `.../pl/pl0020.md6.decl` (13.9, s.1; 2026-11-17, rebuild test).
- ~~"accumulate duplicate ids" applies to every d~~ → d >= 3 only (13.3, 2026-11-17).
- Open question "what does the glb do with the 1/128 on rotation rows" (rebuild G2) → answered: the origin node matrix carries it; child locals are unit-rotation (13.5, 13.6; 2026-11-17).

### 13.12 Assembly rig: bind, tree and skin order (CHR-O28, 2026-11-18, E2E C)

Evidence: [code] `export_character_rigged.py` `main` (`paths`, `merge_parents`, `tree_order`, `bind_of`, `skin_joint_names`, `mesh_name`); [data] `np00xx__0053_0150_0250_rigged.glb` from the exporter (128 joints, skins 109 / 120 / 125, 3 mesh nodes). The KB build was compared node by node with the same tree.

1. **Piece list.** `[base, part slot 0, part slot 1, part slot 2]`, in the order `character_table.assembly_meshes` returns them: the default source first, then the assembly's `parts`. The base for np00xx is `np00xx_ng.md6mesh` (125 joints). Its submeshes are all covered by the parts and are not emitted, but the mesh stays in the list as the master for skeleton, bind and joint order. [code, data]
2. **Skeleton.** `merge_parents` over the four stored parent arrays; the base wins on shared names. np00xx: 128 names, 0 parent conflicts. [code, data]
3. **Node order.** `tree_order(parents, slot_hint)`: parents-first walk, children by slot hint (position in the base's `real_ids()`, ascending joint id, s.13.4), names not in the base sort after, by name. Node index = position. The rule reproduces all 128 names of the reference in order. [code, data]
4. **Bind.** `bind_of(name)` = the bind of the first piece in list order that has the name (base first). Origin = identity. Each part differs from the base on some shared names: slot 0 on 8, slot 1 on 22, slot 2 on 1. The base value wins on all of them. Using the slot 0 bind instead moves 22 node matrices (max 0.995, `bn_spikeleg`). The base bind matches all 128 reference nodes with error 0. Node matrices carry the IBM, so IBMs follow. [code, data]
5. **Skins.** One per part that emits a primitive (slot 0, 1, 2). Joints = origin + the part's real joints minus origin, minus `*_normalmap` helpers that no vertex references (generic path only; `helper_role` rule, s.13.6 — the legacy path drops them unconditionally). Sorted by node index, not by the part's own slot order. Counts 109 / 120 / 125. [code, data]
6. **Node names.** Slot 0 part: `head_mesh`. Slot 1 and slot 2 parts: `<file>.md6mesh_mesh`. The base emits no node. The armature root `np00xx_rig` is last. [code, data]
7. **Weights.** As s.13.3 (2-joint vertices keep the stored order). [data] Tolerated (phase B, 2026-11-18, [data]): the reference rigged assembly glb holds one unused MAT4 accessor (125 entries, 8,000 B, the base skin's inverse binds); the rebuild writes none. No node, skin or primitive refers to it.

Build cause (CHR-O28, [data] `char_set/src/build_char.py`): `gather` builds the assembly list from the parts only, so the base is absent. That makes slot 0 the bind source and tree master (rule 1 and 4 broken). Children are sorted by (piece, slot), not by base slot (rule 3). Skin joints keep each piece's own slot order (rule 5). The build's own run reported 10 helper nodes off by up to 0.99; the bind choice explains the size, but the exact count depends on the build's tree and was not re-run.

### 13.13 Damage shells: mesh kits and material mapping (2026-11-20)

Source of the kit list: `generated/decls/md6def/pl/pl0000.md6.decl` (1,246,436 B,
identical in the 14 main packages), block `meshKits { Heads 8 { ... } }`. [data]

| kit | contents |
|---|---|
| `normal` | the clean set (all clean clothes + head parts) |
| `headless` | 13 body submeshes, no head (the exporter's default composition) |
| `bodyless` | empty |
| `bodydamage` | clean set minus `m_vest__nv`, `m_vest_metal__nvm`, `m_botton__nv`, plus `m_vest_damage__dv`, `m_vest_damage2__bd`, `m_vest_metal_damage__dvm`, `m_vest_damage_belt__dv`, `m_bpdy_damage__bd` |
| `headdamage` | the `headless` body set + `m_head_damage__hd` (no face/eyes/hair; the head prop is swapped to `pl0016`) |
| `Crash` | all 8 damage-material submeshes + `m_vest_damage_belt__dv`, `m_holster__lt`, `m_metal5`, `m_metal__mt`, `m_shirt__nn` (fall/crash state) |
| `armless_lr` | clean set minus `m_hand_l`, `m_r_sholder`, `m_r_shrit_arm__na`, `m_ring__rm`, plus `m_l_arm_damage__dh`, `m_r_shrit_damage1__dm` |
| `dismembered` | damage-only set (head, left arm, right leg, pants, vest) |

Damage material -> submesh (the two damage materials are `pl00_clothes_damage_c_ng`
and `pl0000_damage_c_ng`):

| submesh | material | verts / tris |
|---|---|---:|
| `m_vest_damage__dv` | clothes damage | 858 / 1,267 |
| `m_vest_damage2__bd` | clothes damage | 55 / 60 |
| `m_r_shrit_damage1__dm` | clothes damage | 386 / 515 |
| `m__pants_damage__dp` | clothes damage | 55 / 53 |
| `m_head_damage__hd` | skin damage | 162 / 247 |
| `m_bpdy_damage__bd` | skin damage | 119 / 129 |
| `m_l_arm_damage__dh` | skin damage | 105 / 130 |
| `m_r_leg_damage__dl` | skin damage | 97 / 114 |

`m_vest_damage_belt__dv` (315 v) and `m_vest_metal_damage__dvm` (44 v) are
damage-named but use the **clean** clothes / tools-metal materials. [data]

Setters and triggers (exe, retail sha256 `6310988039db...`, decompiled 2026-11-20):

| function | kit | trigger |
|---|---|---|
| `FUN_14083f400` (0x14083f400) | `armless_lr` | vtable/thunk, called from an event handler |
| `FUN_14083f870` | `headdamage` | 15 callers (hit/cutscene paths); also swaps the head prop to `pl/pl0016.md6` |
| `FUN_14083fdd0` | `bodydamage` | ~~**`DAMAGETYPE_CUTTING`**: the player damage handler `FUN_140872db0` takes the branch `(damageFlags >> 0xd) & 1` (bit 13)~~ → the cut-in-half **death** kit: single caller `0x1408732e3` inside the death-motion chooser `FUN_140872db0`, which runs only from `Killed` `FUN_140917290`; branch `bt r14d,0xd` (CUTTING, bit 13) at `0x1408732cf`. `FUN_140872db0` is not the damage handler (that is `FUN_14086c350`). Also looks up joints `spine_00`/`spine_01` and calls joint op `FUN_1408d5840` (inferred split). Conditions in s.13.13a. (2026-11-22, [history/meshkit_trigger_2026-11-22.md](../history/meshkit_trigger_2026-11-22.md) s.1; [static], in-game 2026-11-22 TEX-T45) |
| `FUN_14083f460`, `FUN_140a39620` | `dismembered` | virtual methods (vtable slots at 0x1416b2548 / 0x14178dd38), i.e. a death/gib state |

The setter is `FUN_1401a5770(md6, "kitname", 0)`. `DAMAGETYPE_*` order in the exe
decoding block: 0 HEALTH, 1 ELECTRIC, 2 FIRE, 3 INVULNERABILITY, 4 EXPLOSION,
5 PLAYER_KILL, 6 NO_DAMAGE_MOTION, 7 HANDGUN, 8 SHOTGUN, 9 MAGNUM, 10 MACHINEGUN,
11 ROCKETLAUNCHER, 12 DEAD_RAGDOLL, **13 CUTTING**, 14 HARPOONGUN, 15 RIFLE, 16 ACID,
17 TRAPITEM, 18 FREEZE, 19 FLASH, 20 CRITICAL_TOHEAD, 21 NEVER_DEAD, 22 SMELL,
23 BEAR_TRAP, 24 PYLON_TRAP, 25 NEEDLE_TRAP, 26 KILLERBOT_TRAP, 27 ACID_TRAP,
28 INJURED, 29 BRAINSONIC. [static, data]

13 shipped damage decls carry `DAMAGETYPE_CUTTING`: `damage/zwei/enemy/
em1100_chainsaw/normal_cutter` (25 dmg per tick, the Sadist), `damage/zwei/trap/saw`
(500, the saw trap), `damage/zwei/enemy/em8801_alpha1_cave/fatal` (instakill), and
ten `dlc_box_2` sword/chainsaw decls. In-game that means the Sadist's chainsaw
(chapter 3 `claws_of_the_horde`, `gd03_em`; also chapter 6 `losing_grip_on_ourselves`)
or the saw traps (16 `idTrapSaw` in chapter 10 `the_craftsmans_tools`, `st07_bsmtmz`).
[data 2026-11-20]

~~In-game that means ... `bodydamage` is set while alive on cutting damage.~~ → **Correction (2026-11-22, [history/meshkit_trigger_2026-11-22.md](../history/meshkit_trigger_2026-11-22.md), static; in-game TEX-T45):** the kit is applied only on the lethal hit. With the chainsaw decl `normal_cutter` hits 1-2 are survivable and the clothes do not change; hit 3 kills and the player is cut in half, then the game reloads. The haunted knife (4 hits) changes nothing.

### 13.13a When the player mesh kits are set (2026-11-22)
- **`bodydamage`** [static, PROVEN by disasm unless marked]: chain `idPlayer::Damage` `FUN_14086c350` (vtable `0x1416b1c98` slot +0x280) -> `0x14086d755` `Killed` `FUN_140917290` (sets `[ent+0x56] |= 0x80`, starts the 3000 ms game-over timer `0x14099d550`) -> `0x14086d5e9` reached only on a forced kill or health <= 0 -> death-motion chooser `FUN_140872db0` -> `0x1408732e3` -> `FUN_14083fdd0`. Applied iff: the hit kills, `damageTypes` has CUTTING, no FIRE, not EXPLOSION-without-FIRE, `playerDeadMotionIndex` = -1, gore not inhibited (`g_inhibitDismembering`, `g_inhibitJapaneseMode`, game gore flags `0x8ea1a`/`0x8ea1c`; `g_showForceGore` overrides). Not attacker-specific. The chooser sets the game-over delay to 0xdac (3.5 s).
- **God** zeroes the damage at `0x14086c6a1` unless the decl has `ignoreGodMode` (`+0xc4`), so no death and no kit. [static; in-game 2026-11-22: `God` blocks the effect]
- **`headdamage`, `dismembered`, `armless_lr`** are death-only too: anim events `ae_cutNeckAndDrop` (462) -> headdamage, `ae_crushBodyForLauraHand` (463) -> dismembered, `ae_crushArms` (489) -> armless_lr (event numbers from static idEventDef ctor order, consistent with the 3 handlers), plus grab/QTE-fail death code (17 headdamage callers; that all are death paths is INFERRED). `dismembered` is idPlayer vtable slot +0x8b0 (also called from the chooser and Damage on EXPLOSION).
- **No live route to a kit on a living player:** no console command or cvar reaches it (`Spawn`, `Give`, `setGameFlag` removed in retail; `script` and `restartmaphere` are an empty stub at `0x140A2B800`); shipped `idTarget_ChangeMeshKit` (Activate `0x1411ae6e0`) only targets props via its own spawnarg list; none of the 72 shipped cutscene `MeshKit` events and 0 of 16,474 pl0000 anim payloads set a player damage kit. [static, data]
- **Persistence:** the kit stays on the md6 instance until reload; `FUN_14086f620` (idPlayer vtable +0x7d0) sets `"normal"` at `0x140871d63` (INFERRED to be the respawn/reload path). [static]
- **Untested ways to a living damaged Sebastian:** (A) edit `pl0000.md6.decl` `meshKits`: replace the `"normal"` list by the `bodydamage` list, optionally without `m_bpdy_damage__bd` (waist stump cap); the kit shows (same mechanism), the look is medium confidence since the spine split is not applied (TEX-OI-39); (B) add an `ae_setMeshKit` event (handler `FUN_140906250`, args `anim;head;gear`) to a frequent player anim; event-arg syntax not verified. [assumption]
- INFERRED only: `FUN_1408d5840` on spine_00/spine_01 is the split; meaning of player fields `+0x480`, `+0x1117`, `+0x1908`, list `+0x1470`; game `vt+0x570 >= 3` = Akumu difficulty (every hit forced lethal).

### 13.13b How meshKits are applied, and why a submesh name can crash the cloth path (2026-12-07)

Source: headless Ghidra 12.1.4 on `EvilWithin.exe` sha256 `63109880...` (project and script in `<Command_console>\re_evidence\ghidra_project`), plus minidump registers from the Tatiana-swap tests. [static; data]

- **`FUN_1401a43c0` is the kit applicator; its debug string is `CS_DEBUG: HideKitsExcept: "%s" - %s: %s`.** `FUN_1401a5770(md6, headsKit, gearKit)` calls it once per kit class (slot 0 and 1, matching `meshKits { Heads N {…} Gear M {…} }`). For the chosen class it first clears the visibility byte of every submesh index listed by every kit in that class, then sets the byte for the kit whose name matches (case-insensitive custom compare). The array is one byte per submesh at `md6+0xa00`. An unknown name falls back to kit index 0. [static]
- Therefore **`meshKits.Heads."normal"` is the drawn-submesh list**: a name removed from it is not drawn. Kit records hold resolved submesh indices (index array `+0x28`, count `+0x30`); the decl names are resolved to indices at load against the mesh's submeshes. This is broader than s.13.13's damage-shell framing; the same mechanism is the normal visible set. [static]
- **Equal-named surfaces are merged.** `FUN_1400b1940` walks the surface list, skips surfaces whose visibility byte is 0, and for each later surface with an equal name calls `FUN_1400af830(renderer, idxA, n, idxB)`. This is how the body head skin (`m_face`) pairs with the `pl0010` head prop's `m_face`. Any other name removes the pairing. [static; in-game: naming the transplanted skin `m_th_uppper` crashed, `m_face` did not]
- **The `+0xb007d` crash is the cloth/deform vertex output.** `FUN_1400b0020(md6, surfaceIdx, streamSlot, dst)` copies a surface's cloth stream (`count` at `stream+0x18`, 32-byte records, writes at `v<<5`) into `dst`, with no capacity check. `dst` comes from the lock `FUN_1401c8a20` (D3D buffer map, `BufferObject.cpp(797)`) in `FUN_1400f8a60`; the buffer was created by `FUN_1400f8ba0` as `clothDescriptor[0xe] * 32` bytes, named `ModelClothVertex` (index buffer `[0xd]*2`, `ModelClothIndex`). A stream with more vertices than the descriptor's count writes past the buffer. [static]
- In-game dumps (2026-12-06/07, registers from the minidumps): faulting index `RCX>>5` equalled the capacity exactly - 2304 vertices (0x12000 B) in the face-name and kit-probe builds, 1152 (0x9000 B) in the offset probe. [data]
- Consequence: the surface list is index- and name-sensitive. Any change to the visible set (kit) or to a submesh name can re-bind cloth streams to the wrong buffer and re-trigger `+0xb007d`; the transplant must change kit, names and cloth binding together. [static, in-game]
- **The player-hair cloth is declared in both md6 decls.** `generated/decls/md6def/pl/pl0000.md6.decl` (line ~62438 of the stock payload, two copies per package) and `generated/decls/md6def/pl/pl0010.md6.decl` (two copies, 667 B) both carry `cloth { inst { file "characters/pl/pl0000/model/cloth/pl0000_hair_ng.hkt" mesh "m_hair" } }`; the prop copy also has `slaveJoints { head }`. The body copy is the one the player model uses, so removing only the prop copy is not enough (an earlier note said the body decl had none - a truncated grep). Variants that remove the block: `<Command_console>/dump/tatiana_swap/pl0000.md6.decl.face.nocloth` and `pl0010.md6.decl.nocloth` (script `strip_cloth_decl.py`); hair becomes bone-driven and the cloth update stops. [data]
- 2026-12-07 correction: a build that ran on 2026-12-06 crashed on a longer session at index 1152 with no asset change (`bh_th_face` + `pl0000.md6.decl.face`, stock prop). The cloth failure is latent and only fires once the simulation runs; short crash-free sessions are not evidence of stability. [in-game, data]
- Removing the block from both decls fixed it in game (2026-12-07 09:53: no crash, static hair). The IBM layout trap belongs with this work too: the 48-byte record is a strided row-major 3x4 (rotation rows 0-2/4-6/8-10, translation 3/7/11); the old `m[:9]`/`m[9:12]` read produced the +/-1000 joint positions. With the correct layout the shared-joint deltas are median 3.8 units (max 5.1) and the translation retarget moves 6,883 vertices by at most 5.06 units. [data]
- Negative result (2026-12-07): a player model cannot bring its own skeleton. Installing the source character's 113-joint mesh (`pl2000_ng`, head skin renamed `m_face`, cloth removed) crashes **during load** at `EvilWithin.exe+0x8dc188`, `movsx eax, byte ptr [r8]` with `r8 = 0`, inside `MorphemeCharacter.cpp` (its asserts at lines 2125/2134, string `head`). The player's morpheme animation network binds against Sebastian's 161-joint set, so a foreign rig leaves a joint-name lookup null. A swap must keep the 161-joint skeleton and retarget the mesh, or ship a complete animation set. [static, in-game]
- **Joseph (`pl9000_ng`) feasibility (2026-12-07, scan only).** 114 joints, 84 shared; the Tatiana `EXTRA` map needs only three more entries (`glasses`->`head`, `l_strap`/`r_strap`->`spine_02`), and 0 of 45,032 weighted slots are unmapped. Bind offsets are a uniform 96.4 % scale plus a vertical shift: bone-only median 2.57 / p90 2.72 / max 2.77 (Tatiana 3.86/4.82/5.06), mean delta `(0.02, 0, 1.95)`; fingers are 96.4 % too, so the hand problem has no geometric basis here. No `__clt` submeshes and 0 `cloth` blocks; head skin is `m_head`; glasses are 100 % one `glasses` bone; `m_holster_back` is the gloves+boots+holster shell. [data: `<Command_console>/dump/joseph_swap/{README,analysis}.json`]
- **The face-albedo binding exception.** `pl9000_head_c_ng` has a `.vmtr` record only in `dlc2_chapter3`; the main chapters carry `pl9010_head_c_ng` in `common_vmtr`, and the two decoded sheets are pixel-identical (mean abs diff 0.00). The body `m_head` material string can be repointed to `pl9010_head_c_ng` (equal length) instead of importing the rect. Eye and arm-skin rects are present only in the 7 packages that ship the NPC; the same 7 are the fully covered chapters. [data]
- **Joseph's own head prop matches the player prop.** `pl9010.md6.decl` is a prop decl with `slaveJoints { head }`; its 77 joints share 76 names with `pl0010`'s 79 (only `cloth_04..06` missing, `glasses` added), and its `m_th_lower` is the same 4,152-vertex head. That makes the "head-prop architecture" a concrete option for this character, unlike Tatiana. [data; assumption for the clip binding]

## 14. E2E B resolutions (2026-11-18, pl0000)
Source: `<rebuild_test>/e2e/char_pl0000/compare/REPORT.md` (fresh reference from the exporter, `compare/scripts/`). Evidence tags: [data] = compared numbers, [code] = line in the exporter.

- Positions, two spaces, one world. Unrigged: `POSITION = v/128` in Z-up game space, node matrix `YUP`, one node per file. Rigged: `POSITION = (YUP . v)/128` (Z-up to Y-up baked in), mesh nodes identity. Checked on the reference: rigged position = (x, z, -y) of the unrigged raw position; world positions equal. This answers the contradiction in s.13.6 and s.17.5 (both right for their own file). [data]
- Joint types. Legacy writer: `JOINTS_0` UNSIGNED_BYTE, `WEIGHTS_0` UNSIGNED_SHORT normalised [code export_character_rigged.py docstring l.17]. Both types validate (`validate_character_glb.py`, s.17.6). The values are identical per vertex. [data]
- **`JOINTS_0` index space (2026-11-28, comparer; [data: reference `pl0000_rigged.glb`, code `export_character_rigged.py` `skin_pos`/`JOINTS_0` writes]).** The four bytes are **indices into that mesh's `skin.joints` array** (glTF skin-local), not global glTF node indices. Proof on `pl0000`: body skin 149 joints, JOINTS_0 max 146, first body-primitive vertex has skin-local `[19,53,84]` → `spine_02, r_shoulder, r_sup_upperarm_00` (weights `[32767,20480,12288]`); the exporter's mesh prim 1 of `pl0000_ng` with material `pl00_clothes_c_ng`. For the generic ids the joint nodes are nodes `0..n-1` and occupy the same first positions of `skin.joints`, so skin-local and node-index values coincide; that is why the distinction only shows on `pl0000`. A rebuild that writes global node indices (`[19,111,142]` for the same vertex) has correct weights but binds to the wrong joints: 33,910 of 48,093 vertices differ by joint/weight set (2026-11-28, char_01_reader rebuild). See guide step 9 and prompt `char_01_reader` trap line.
- Skin membership. The code counts a joint as referenced when any vertex of the submesh has a nonzero joint index in `JOINTS_0`; weights are not checked [code export_character_rigged.py `referenced_joints` l.417-424]. For pl0000 this gives the same 149 and 67 joints as a nonzero-weight test. [data]
- Helper roles on the legacy path: see `formats/character_rig.md` s.13.6 (corrected) and `pipelines/character_export.md` 17.11 (that file, not this one).
- Arm raised: 44.998 deg is the code's value (see `formats/character_rig.md` s.6.3). [data]
