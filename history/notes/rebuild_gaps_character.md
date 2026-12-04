# Character rebuild: gap audit (2026-11-17)

Scope: can an engineer rebuild tew_character_export (character id -> textured glb, skinned glb with stored-hierarchy armature, helper joints and drivers, attachments, pose viewer, GUI) from the KB alone? Phase 1 read: STATUS, formats/character_rig.md, formats/models.md, formats/decl_material.md, formats/virtual_textures.md, formats/bimage.md, pipelines/character_export.md, DECISIONS.md (character rows), README. The code under Command_console was not read at this point.

Status key: FILLED (answer is in the KB, cited), PARTIAL (some of it), UNKNOWN (needs code or a RE pass). The Phase 2 column is set after the code read.

| # | Gap | Where the KB stops | Phase 1 status |
|---|---|---|---|
| G01 | Locate a character's mesh list: id -> md6def -> mesh names | Table in character_rig.md s.1 gives paths; no rule for enumerating the `<name>` set per id, nor how `_ng` / `_l*` / `_m` / outfit variants are chosen beyond "default is `_ng` or unsuffixed" | PARTIAL |
| G02 | md6def `inherit` chain and the `init.mesh` field grammar | "entityDef -> md6def init.mesh/inherit -> mesh" (s.1) with no recursion rule and no field grammar | PARTIAL |
| G03 | bmd6model header offsets for the name table | Name table start for characters not stated (map doc gives `0x2D + nameTblRel`, a map-only field) | UNKNOWN |
| G04 | Offset chain between name table, permutation, IBM, parent array | Parent offset is `0x5D + 40*8t`, but the map doc says IBM is 48*8t bytes. The two cannot both sit in one contiguous block. No character-side layout for permutation or IBM offsets. Contradiction, see note A | UNKNOWN (conflict) |
| G05 | Endianness of character vertex floats, IBM floats, joint ids and index buffer | Parent array is BE (stated). Vertex fields, IBM and index endianness are not stated for characters; map doc says BE for MD6 | PARTIAL (assume BE, unverified) |
| G06 | Index buffer format and submesh layout for characters | Map doc s.2b gives a u16 BE triangle list with no restarts, but character docs never confirm it or give submesh counts / material per submesh | PARTIAL |
| G07 | Name pool extraction from the package for character resources | Map side fixed a shifted name pool (bug #20); character side says only "name pool fix 2026-11-14" and cites scripts | UNKNOWN (depends on tangoresource reader, map side) |
| G08 | Vertex conversion (Z-up render units -> glTF Y-up) | Given for joints: `C(x,y,z)=(x,z,-y)`, `D=1/128`, `B'=C D B`. Not stated explicitly for vertices or normals (presumably same C) | PARTIAL |
| G09 | Inverse-bind conversion into glTF (IBM' from B') | "`B . IBM = I`" and D on translation are given; the exact IBM' expression is not written | PARTIAL |
| G10 | Read of the stored hierarchy (which parent entry maps to which slot, root handling) | Slot and parent are 1-based / 0-based mixed in the text; the single formula for slot -> parent slot -> node is not written out | PARTIAL |
| G11 | Body / head merge into one armature | Rule given (body parent wins; 21 shared names; 58 head-only; spine_02 conflict). Node naming and order in the armature not given | PARTIAL |
| G12 | Helper joint list and driver records: parse of the `expressions` block | Record fields given (`scale (a b)`, `joint`, `joint_ref`) but the text grammar in `pl/pl0000.md6` is not | PARTIAL |
| G13 | Driver formula | Pseudo-code given (s.6.3), but the twist/swing decomposition (axis, angle extraction, sign) and the meaning of `(a b)` are inferred, not stated | PARTIAL, operation inferred |
| G14 | Driver coefficient order and clamping | "s0 = twist" stated; no clamp, no sign convention, no handling of `HOLD` | PARTIAL |
| G15 | Sleeves and face helpers | Sleeves: no rule (s.6.1). Face: no record. Rule for the 12 normalmap nodes: zero vertices, not deformers | FILLED for "what to do" (keep at bind); sleeve rule UNKNOWN |
| G16 | Finger curl / hinge preset axis selection | Axis table and "six signed axes, 30-degree test" given, but the scoring rule that picked each axis is not | PARTIAL |
| G17 | Hinge composition in viewer (order of rotation, pivot) | Not stated (quaternion order, pivot = joint bind origin?) | UNKNOWN |
| G18 | Attachment socket names and parents | attach_00 under r_hand, attach_01 under l_hand (s.6). Full socket list per id partly given | PARTIAL |
| G19 | Grip = "item's own chain root": how to find the root in an item mesh | Rule named, algorithm not stated | UNKNOWN |
| G20 | Attachment placement transform (item relative to socket) | Not stated | UNKNOWN |
| G21 | Attachment item lookup (`cp`, `wp`, `it`, `tr` folders; which md6def/entity supplies them) | Table gives examples only | PARTIAL |
| G22 | Character material resolver: decl key priority (diffuse vs VT, transmap card, alias, missing) | Storage classes and order given (s.5), without the exact precedence | PARTIAL |
| G23 | VT atlas for a character material (chapter atlas vs `common_vmtr`) | Face and clothes rects given (common). No rule for choosing the atlas for other characters | UNKNOWN |
| G24 | Character tuning constants (`CUTOUTS`, `HAIR_SPEC`, `WRIST_LIMITS`, hair envMapIntensity 0.25, roughness 0.55, anisotropy pi/2) | Some values in DECISIONS and character_export s.5, s.10. `CUTOUTS` table and `HAIR_SPEC` not given | PARTIAL |
| G25 | Coverage / cut-out gate: `usematerialmap` and channel for slot 0 alpha | Given (s.5, Fix B). Threshold 0.5 given | FILLED |
| G26 | Normal-map handling for character VT maps (OpenGL flip, DXT5nm X=A Y=G) | Given in virtual_textures s.4 and decl_material s.4; character-specific handling (`check_normal_maps.py`) not described | PARTIAL |
| G27 | Texture codec choice for characters (BC1 vs BC3, `f21`), mips, hair two-pass | Writer rules in bimage s.3/s.5/s.7 for the writer; export path for character maps not described | PARTIAL |
| G28 | glb skin assembly: joint order in `skin.joints`, inverseBindMatrices, node layout | Skin sizes (body 149, head 67), skin roots (`origin`, `spine_02`), armature root `sebastian_rig`, helper nodes outside skins. Joint order not stated | PARTIAL |
| G29 | Weight packing into JOINTS_0 / WEIGHTS_0 (4 influences, duplicates, sum 65535) | Max 4 influences and sum 65,535 stated. Handling of duplicate ids (a,b,c,a) not stated | PARTIAL |
| G30 | Weight decode | 2-bone proven; nested 3/4-bone best supported, not byte-proven (stated). Index-to-weight mapping for j0..j3 given in pseudo-code | FILLED (with assumption tag) |
| G31 | Viewer pose maths (pose composition, preset application, reset) | Presets and axes in s.4.6, finger preset in s.8, Blender pose-reset bug recorded (bug fix for scale). Composition order UNKNOWN | PARTIAL |
| G32 | Viewer URL parameters and lighting | Listed in pipelines/character_export s.10; the shader/light constants not given | PARTIAL |
| G33 | Validation checks for glb (`validate_character_glb.py`) | Only that it "passes", per-skin validation, `--unrigged` bind compare. Check list not given | UNKNOWN |
| G34 | Expected numbers for acceptance | Sebastian unrigged 13,871,336 B and rigged 14,523,644 B, sha prefixes; 207 bones in Blender; 222 named nodes; 0 deviation over 48,093 verts; table in s.8 for 7 ids | FILLED (for Sebastian); other ids in s.8 only |
| G35 | Byte-identity regression procedure | "byte-identical" stated; what to compare (glb bytes or extracted sha) partly stated | PARTIAL |
| G36 | Cache keys and signatures | Script signature = name + sha256 (DECISIONS). Step keys not listed | PARTIAL, low priority |
| G37 | `helper_rules.json` and `hierarchy_stored.json` file schemas | Not given | UNKNOWN |
| G38 | Assembly rule (default, slot 0/1/2, `_btm`/`_d` exclusion, base replacement) | FILLED (s.4, DECISIONS) | FILLED |
| G39 | Prefix -> family table and character id counts | FILLED (s.10) | FILLED |
| G40 | Name-to-id conflict (Kidman pl1000 vs pl5xxx; Keeper em8400 vs pl8xxx) | Recorded as open (CHR-O06) | FILLED as open |
| G41 | Keeper hammer socket (attach_00 vs attach_01) | Open, CHR-O07 | FILLED as open |
| G42 | Dance / BVH retarget | Described only in outline (s.7, s.6.3 wrist limits). Out of the listed rebuild scope; not a gap for the core | OUT OF SCOPE |
| G43 | Hair two-pass / mask / hash viewer modes | Only URL names given | UNKNOWN |
| G44 | Whether a character's md6 text (`pl0000.md6`) is needed beyond `expressions` | Not stated | UNKNOWN |

Notes on conflicts found in Phase 1:

- Note A (G04): character_rig.md s.2 gives the parent array at `0x5D + 40 * (8 * ceil(n/8))`. formats/models.md s.2a gives the IBM table as `48 * 8t` bytes after a `8t-1` byte list. A 40-byte stride does not match 48-byte IBM entries. Either the IBM table is not directly before the parent array, or the stride in one doc is wrong. Needs code.
- Note B: models.md s.2a says the vertex weight byte (23) is "multiples of 16 on skin-blended verts"; character_rig s.3 says byte 23 is the weight byte, and gives the nibble decode. Consistent in intent, but the character doc calls byte 27 "handedness (0 or 255)" where models.md calls it bitangent sign. Same meaning, different wording. Not a conflict.
- Note C: character_rig s.4.1 says the head parent array "contracts" spine_01, spine_00, pelvis. Stated, not a conflict.
- Note D: pipelines/character_export.md s.1 says `config.INDEX` may be wrong (CHR-O14). Affects the rebuild only if the index path is used. Open.

## Phase 2 result (2026-11-17)

Code read: md6skin.py, char_rig.py, md6mesh_parse.py (map), extract_character_meshes.py, build_character_glb.py, export_character_rigged.py, helper_rules.py, retarget_bvh.py (helper loop), rig_hinges.py, material_resolver.py, prepare_export_textures.py, build_texture_jobs.py, decode_character_textures.py, decode_vt_coverage.py, analyze_coverage_usage.py, decode_bimage.py (normal mode), pkgscan.py, character_table.py, export_character.py (steps and cache), validate_character_glb.py, build_viewer.py, build_stored_hierarchy.py (header), viewer/index.html (setupHelpers, applyPose, PRESETS, URL options). Byte check: read-only on the extracted `pl0000_ng.md6mesh` in the work folder.

| Gap | Status | Where |
|---|---|---|
| G01 mesh list per id | FILLED | pipelines/character_export.md 17.3 |
| G02 md6def inherit, entity models | FILLED | character_export.md 17.3 |
| G03 header and name table offsets | FILLED (checked on pl0000_ng) | character_rig.md 13.1 |
| G04 IBM / permutation / parent offsets | FILLED. Conflict closed: the parent array is an absolute locator in the header block, before the name table; IBM at `bbox - 384t`. The 40-byte per-slot block is UNKNOWN and not needed | character_rig.md 13.1 |
| G05 endianness | FILLED | character_rig.md 13.2 |
| G06 index format, submeshes | FILLED | character_rig.md 13.2 |
| G07 name pool from package | FILLED by reference (map side reader) | character_export.md 17.1; formats/tangoresource.md |
| G08 vertex conversion | FILLED | character_rig.md 13.5 |
| G09 IBM' conversion | FILLED | character_rig.md 13.5 |
| G10 stored parent read | FILLED | character_rig.md 13.4 |
| G11 body/head merge, armature | FILLED | character_rig.md 13.4, 13.6 |
| G12 expressions parse | FILLED | character_rig.md 13.9 |
| G13 driver formula | FILLED (code). The semantics of `scale` remain CHR-O05 | character_rig.md 13.9 |
| G14 coefficient order, clamp | FILLED (tw_sw; no clamp in code) | character_rig.md 13.9 |
| G15 sleeves, face, normalmap | FILLED: no code rule for sleeves or face; normalmap helpers excluded from skins | character_rig.md 13.6 |
| G16 hinge axis choice | FILLED | character_rig.md 13.8 |
| G17 viewer composition | FILLED | character_rig.md 13.8 |
| G18 sockets | FILLED | character_rig.md 13.7 |
| G19 grip root | FILLED | character_rig.md 13.7 |
| G20 attachment transform | FILLED | character_rig.md 13.7 |
| G21 item lookup | FILLED | character_export.md 17.3 |
| G22 material resolver precedence | FILLED | character_export.md 17.4; decl_material.md (character additions) |
| G23 VT atlas choice | FILLED (Losing_Grip first, then common) | character_export.md 17.4 |
| G24 tuning constants | FILLED | character_export.md 17.4 |
| G25 coverage gate | FILLED | character_export.md 17.4 |
| G26 normal convention on export | FILLED | character_export.md 17.4 |
| G27 codec, mips, maps for characters | FILLED (decode path and export sizes; codec rules stay in bimage.md) | character_export.md 17.2, 17.4 |
| G28 skin joint order and layout | FILLED | character_rig.md 13.6 |
| G29 weight packing | FILLED | character_rig.md 13.3 |
| G30 weight decode | FILLED (nested still assumption) | character_rig.md 13.3 |
| G31 viewer pose maths | FILLED | character_rig.md 13.8, 13.9 |
| G32 viewer URL and lighting | PARTIAL: URL options FILLED; light and shader constants UNKNOWN (in index.html, not extracted) | character_export.md 17.7 |
| G33 validation checks | FILLED | character_export.md 17.6 |
| G34 expected numbers | FILLED (Sebastian; others from docs) | character_export.md 17.8 |
| G35 byte-identity regression | FILLED (the existing section 9 procedure; no change) | character_export.md 9 |
| G36 cache keys | FILLED | character_export.md 17.2 |
| G37 helper_rules.json, hinges_stored.json schemas | FILLED; characters.json entry keys are in character_table.py `_build_characters` and not reproduced in full: PARTIAL | character_rig.md 13.8, 13.9 |
| G38 assemblies | FILLED | character_export.md 17.3 |
| G39 prefix table | FILLED (earlier) | character_rig.md 10 |
| G40 name-to-id conflict | OPEN, unchanged (CHR-O06) | open_items.csv |
| G41 Keeper socket | OPEN in renders; code now uses attach_00 under r_hand (CHR-O07) | character_export.md 6 |
| G42 dance / BVH | OUT OF SCOPE for this rebuild | - |
| G43 hair view modes | FILLED | character_export.md 17.7 |
| G44 pl0000.md6 use | FILLED: only the `expressions` block (helper_rules.py) | character_rig.md 13.9 |

New gaps found in Phase 2:

| Id | Gap | Status |
|---|---|---|
| N1 | Conflict: docs say D scales translation only; code scales rows 0-2 | FILLED (code). Corrected in character_rig.md 4.5 and 13.5 |
| N2 | Sebastian's legacy hierarchy JSON is built by `build_stored_hierarchy.py` from an old payload manifest | UNKNOWN as a regeneration path. The generic path reproduces the tree (CP5), so a rebuild uses it |
| N3 | `rig_hinges.py` requires `rig/hierarchy.json` (loaded, unused) | FILLED (dependency noted) |
| N4 | Map-side imports (md6mesh_parse, tango_extract, vt_extract, export_chapter, validate_glb, build_materials) | FILLED |
| N5 | CHR-O14 (index path) | FILLED: the map cache `dump/textures/_index` |
| N6 | Sleeve cuffs use HOLD in the retarget only; not in the viewer | FILLED |
| N7 | Viewer light and shader constants | UNKNOWN |
