# Rebuild prompt: map full exporter, end to end (chapter 9)
Depends on: map_01 to map_05 passed (this prompt rebuilds every step again; the per-function prompts are the narrower checks of the same steps; code is not imported)   Run name: map_06_full_exporter_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order: the "Prerequisites and quick start" block of pipelines/map_export_rebuild.md (use it for the Python and library versions only; take the game root from Inputs, and no repo code (builder brief)), then guide steps 1 to 14 in order, each with its "Read with:" line:
1. Step 1 (formats/tangoresource.md s.1, s.3, s.5, s.8; map_export.md s.12 MG1, B4). Step 2 (tangoresource s.2, s.8; map_export.md s.12 MG2, shift 0). Step 3 (tangoresource s.8, s.3).
2. Step 4 (decl_material.md s.8a; entitysource.md s.4b). Step 5 (entitysource.md s.8, s.4a, s.4b, s.6 "Exclusions", s.6a; map_export.md s.5, s.5.1, s.2.3, s.12; tangoresource.md s.8 entity table lookup).
3. Step 6 (models.md s.4a, s.4b, s.1c, s.5). Step 7 (entitysource.md s.6 item 1a, animated block, s.6a; map_export.md s.6, s.12 MG6, MG7, K14; models.md s.2e).
4. Step 8 (decl_material.md s.8a-8e, s.10, s.3; map_export.md s.4.1; virtual_textures.md s.1, s.9, s.10; bimage.md s.1-s.3, s.11, s.12; reference_code/README.md). Step 9 (lights.md s.1, s.1b, s.5, s.8, s.9; map_export.md s.4.3, s.12). Step 10 (map_export.md s.4.5, s.5.1 step 1, s.12 MG14). Step 11 (map_export.md s.4.2; decl_material.md s.2, s.8d, s.8e; bimage.md s.11, s.12).
5. Step 12 (map_export.md s.11, s.4.1, s.4.5; models.md s.4a; entitysource.md s.4, s.4b; lights.md s.8 "Groups"; decl_material.md s.8d, s.8e). Step 13 (map_export.md s.1.2, s.1.3, s.3, s.12 MG16; tangoresource.md s.8). Step 14 (map_export.md s.1.2 step 9, s.12 MG17).
6. Guide "Chapter 9 acceptance" in full, including the tolerated differences.

Inputs: `<stock install>\` (`base\the_cruelest_intentions.tangoresource` plus all other packages for the global `.bimage` index, `virtualtextures\`, `EvilWithin.exe`); `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` may be used as code for the VT page decode only. Check the environment first (`python -c "import numpy, PIL, unicorn, pefile"`). Never use `<live install>` (the live, modded install; MAPF-OI-50).
Build: all fourteen steps for chapter 9 at mip 1 (`--textures half`): reader, placements, meshes, materials and textures, emission, lights, vegetation, glb writer, a chapter driver with a step cache (inputs and outputs recorded, rerun skips every step, bumping one step version rebuilds only that step), and a validator (structural checks and a seeded cross-check over 20 nodes). The glb references PNG files by relative URI.
Outputs (run folder): `the_cruelest_intentions.glb`, `textures\`, intermediate JSON per step, `cache\`, `summary.json`, `validate.json`, `png_check.json`; `counts.json` with keys `records`, `stage_a_mesh`, `stage_a_foliage`, `stage_b_used`, `stage_b_skipped`, `nodes`, `meshes`, `primitives`, `triangles`, `materials`, `images`, `textures`, `accessors`, `normal_slots`, `specular_slots`, `emissive`, `placeholders`, `heuristic`, `vt_rects`, `vegetation_instances`, `vegetation_scale`, `scaled_nodes`, `lights`, `lights_point`, `lights_spot`, `lights_directional`, `lights_on`, `lights_off`, `lights_off_zero_colour`, `lights_off_large_fill`, `lights_moveable`, `light_extras_keys` (a key-count histogram per exported light: ch9 30 keys on 475, 31 on the 7 moveable with `parent_prop`), `validate_errors`, `png_decode_failures`; BUILD_LOG.md.
Known traps: every trap of prompts map_01 to map_05 applies. The ones the chapter 9 passes got wrong, with the guide step:
- MD6 decl key is the submesh `material` path (E-OI-1) [step 8]; writer skips MD6 submeshes by `skip_material` (E-OI-2) [steps 5, 12].
- Scale from `edit.renderModelInfo.scale` (E-OI-3) and the `!` marker form for the three sky domes, scale 10.0 (E-OI-15) [steps 4, 5, 10].
- Spot cones with Euclidean norms (E-OI-4); zero-colour parked range keeps `max(radius)/128` (E-OI-5); moveable lights parented to the prop node (E-OI-6) [step 9].
- Specular images embedded, `extras.specularTexture` with the basename (E-OI-7); normal slot when `_n.png` exists (E-OI-11) [step 8]; `extensionsUsed` only for extensions in use (E-OI-9) [step 12].
- Every written PNG must decode (E-OI-12) [step 8].
- PNG alpha is part of the pixels: BC1 writes uint8 0/255 (255 on indices 0-2, 0 on index 3 in 3-colour mode; 255 everywhere in 4-colour), never a boolean; BC3 uses the sevenths table when `a0 > a1` and the fifths table when `a0 <= a1` (a 2026-11-28 build inverted both and failed 33 ch9 PNG on alpha with RGB identical) [step 8; formats/bimage.md s.11].
- Light group extras: `lights` has `group: "lights"`; `lights_on`/`lights_off` each have **both** `group: "lights"` and `state: "on"`/`"off"` (2026-11-28 comparer) [step 12].
- Material extras (E-OI-13): `wrap` always present; `transparent` strings; nine-key `emission`; screen `texture_package` = chapter package name [steps 8, 11]. `emission.decl_color_rgb` is null (not `[1,1,1]`) when the decl has no `color`; the default `[1,1,1]` is the factor, not the recorded decl colour (24 of the 30 ch9 emissions are null, 6 numeric; 19 was the number the 2026-11-27 build got wrong, 2026-11-28 comparer) [step 11]. A glass **placeholder** still uses the glass tint `[0.78,0.86,0.9,0.22]` in the glb while `materials.json` keeps `placeholder_rgb [0.6,0.75,0.8]` (`kk_glass_1_ng`, 2026-11-27 comparer) [step 8].
- Emission classifier reads both `stageprogram` and `blendprogram` (`emissive_tex.py` l.69-70): the `lppbinkpassblend*` screen marker is in `blendprogram` (l.79), not `stageprogram`; the ch9 screen material `materials/video/binkvideo_blend` uses `blendprogram lppbinkpassblend` [step 11].
- Model resolver: `models/A/B.lwo` → `generated/models/A/B.bmodel` (one `models/`; a `generated/models/models/...` double prefix loses the exact-path tier and picks a lower-index `_l1` mesh on 5 ch9 models, 2026-11-27 comparer) [step 5].
- Changer extras: `targeted_by_changer`/`changer` use the changer slice up to the next entity row, capped at 8,000 bytes, and only on zero-colour lights (all 8 ch9 zero-colour lights are false/null in the reference) [step 9]. Moveable `node`/`material` lightInfo strings are stored without their surrounding quotes [step 9].
- Light extras (E-OI-14): 30 keys on definition and node; the 12 keys passes 2 and 3 got wrong (`lightRadius`/`lightRadius_local` and `lightCenter`/`lightCenter_local` nulls, `lightRadius_raw` null on moveable, moveable `noShadows`, `inferred_from`, `targeted_by_changer`/`changer`, `game_type`, `confidence`) [step 9]. These rules are documented but no build has confirmed them yet.
- Vegetation instance node `"foliage:" + <lmb>` and parent `foliage` with the extras of step 10 [step 10].
- The `_dmg` test is for save decoding only (MAPF-OI-48); strip parity `(a,c,b)` at even i (595 of 783 ch8 primitives otherwise reversed); mesh key `cache_name` (MAPF-OI-41); codec from `f21` (MAPF-OI-46) [steps 6, 7, 9, 8].
- Normal bytes 20-22 belong to **each** 32-byte vertex: a contiguous `3*n`-byte read from `off+20` mixes tangent/colour bytes and later vertices (all 1,591 ch9 NORMAL accessors differed in the 2026-11-27b build) [step 6; formats/models.md s.4a].
- `extras.vmtr.atlas` is the bare stem (`the_cruelest_intentions`, `common`), not the `.vmtr` file name or a `_vmtr` suffix [step 8; decl_material.md s.8b]. A textured glass pane keeps `[1,1,1,0.45]`; `[1,1,1,1]` is only for glass with `extras.transmap` and a base texture (the 3 ch9 glassdirt materials are VT-textured) [step 8; map_export.md s.4.1]. `emissiveFactor` is absent on the 734 non-emissive materials (glTF default `[0,0,0]`) [step 11]. PNG index order is base, normal, specular, emissive; swapping spec/emissive is representation-only but field-visible on 28 materials [step 12].
- Vegetation instance `ROTATION` is `[x,y,z,w]`, not `[w,x,y,z]` (a cyclic shift failed all 10,980 instances in the 2026-11-27b build) [step 10; map_export.md s.4.5]. A glTF `spot` object is written only for `type == "spot"`; the 3 ch9 directionals get a rotation but no cone [step 9; lights.md s.4]. idLight `lightMaterial` extras is the decoded ResourcePtr name (273 of 482 ch9 lights are non-null); `lightColor` extras keeps the raw zero RGBA on parked lights; `confidence` note order and the zero/invalid-colour note are in lights.md s.8 pass 3 [step 9].
- Step 13: STEP_VERSIONS today are placements 4, gltf 5, textures 4, lights 2, validate 2 (flythrough 2; materials and emission not restated in the KB); the cache signature includes the step versions and the script inputs; the placements step also checks that its cache files exist [step 13].
- Not in KB: the structural check list of `validate_glb.py` (MG17; take a clean reference run as the guide says); the verbatim command line of the exporter; the requirements.txt pins.
Acceptance (counts.json against; the guide's "Chapter 9 acceptance" is the home):
| number / criterion | expected |
|---|---|
| records / stage A mesh / foliage | 21,142 / 5,030 / 10,980 |
| stage B used / skipped | 4,956 / 74 |
| nodes / meshes / primitives / accessors | 5,443 / 729 / 1,591 / 6,367 |
| materials / images / textures | 764 / 2,232 / 2,232 |
| normal slots / specular slots | 723 / 723 |
| placeholders / heuristic / emissive | 7 / 41 / 30 |
| VT rects (mip 1) | ~~696 (pass 1)~~ → **723** (2026-11-27 comparer, fresh reference: one per VT material, 723 distinct `(atlas,x,y,w,h)` in the reference glb; 696 was the pass-1 build missing 27 MD6 materials) |
| vegetation | 10,980 instances, scale 1.8, T/R/S within 1e-5 |
| scaled nodes | 31 (3 sky domes at 10.0) |
| lights total / point / spot / directional | 482 / 413 / 66 / 3 |
| lights on / off (zero colour / large fill) / moveable | 472 / 10 (8 / 2) / 7 |
| light extras | 30 keys per light on definition and node; `parent_prop` on 7 |
| validator | 0 errors; all 2,232 PNG decode |
| rerun | every step skipped; one bumped step version rebuilds only that step |
| worked: mesh choice | the record model `models/envobjects/kanouchi/mansion/kn_iz_window_01.lwo` resolves to the package entry `generated/models/envobjects/kanouchi/mansion/kn_iz_window_01.bmodel` (one `generated/` prefix, not `generated/models/models/`), glb mesh `kn_iz_window_01__0b3ade99ee4f.bmodel` (2 primitives; primitive 0 has 16 vertices, material `materials/glass/sd_glass_00_ng`), not an `_l1` mesh |
| worked: vertex normals | glb mesh `kn_iz_window_01_lit__1a9c1366dec8.bmodel`, primitive 0 (846 vertices): NORMAL of vertex 0 `[0.2727889, -0.4208744, -0.8651306]`, vertex 1 `[-0.140428, -0.8503696, -0.5071011]`; POSITION of vertex 0 `[0.354884, 0.0516468, 0.3796232]` |
| worked: vegetation instance | node `foliage:bg0516.md6mesh`, `EXT_mesh_gpu_instancing` count 10,980; instance 0: TRANSLATION `[-741.708984, -0.265625, -819.027344]`, ROTATION (x,y,z,w) `[-0.5086721, -0.4874492, -0.4849745, 0.5181175]`, SCALE 1.8 on each axis (within 1e-6) |
| worked: spot light | node `saveroom_base_light_point_fileroomdoor`: rotation (x,y,z,w) `[-0.1032053, -0.6634624, 0, 0.7410576]`, translation `[-2.706117, 1.214345, -0.955133]`; light `spot`, intensity 120.0, range 3.05782, innerConeAngle 0.299429, outerConeAngle 0.648495; `confidence` `["lightType 1 contradicts entityDef light/point (instance override)"]` |
| worked: directional light | node `sun2`: rotation `[0, -0.7071068, 0, 0.7071068]`; light `directional`, intensity 3.92156, **no** `range` and **no** `spot` object; `lightMaterial` null |
| worked: parked point light | `p01c_saveroom_light_point_1`: intensity **0.0**, color `[1,1,1]`, range 1.04425, `lightColor` `[0,0,0,1]`, `lightMaterial` `lights/bulb/kn_bulb_2`; `confidence` ends with `"startOff light has zero/invalid colour; colour 1,1,1 and intensity 0"` |
| worked: moveable light | `st07_boogeyman_a_environment_moveable_light_kt_lamp_02m_1`: local translation `[0, 0, 0]`, no rotation, intensity 20.0, range 11.71875; `lightMaterial` `lights/spot01_roundfalloff`, `light_node` `joint3` |
| worked: glassdirt materials | `models/envobjects/ktmodel/kt_glassdirt_00_ng` and `models/envobjects/architecture/light/sd_glassdirt_00_ng`: `baseColorFactor [1, 1, 1, 0.45]`, metallic 0, roughness 0.05, `BLEND`, doubleSided, with a base texture |
| worked: sky-dome world matrix | node `st07_prop_season1_environment_sky_overcast_hdr_1_1` stores glb `matrix` `[10,0,0,0, 0,0,-10,0, 0,10,0,0, -453.4375,0.0625,-650.0625,1]` (column-major); its world matrix (row-major) is `[[10,0,0,-453.4375],[0,0,10,0.0625],[0,-10,0,-650.0625],[0,0,0,1]]` — the YUP map with scale 10 (2026-11-28 re-compare) |
| worked: screen material | `materials/video/binkvideo_blend`: base `materials__video__binkvideo_blend_d.png`, normal `..._n.png`, specular `..._s.png` (extras `specularTexture.file`), emissive reuses the base PNG; `baseColorFactor [1,1,1,1]`, metallic 0, roughness 0.9, `emissiveFactor [0.35,0.35,0.35]`; extras `diffusemap models/envobjects/hgmodel/asylum/hg_video_00`, `wrap 1.0`, `vmtr {atlas the_cruelest_intentions, x 23760, y 8880, w 240, h 240}`, nine-key `emission` with `source "screen"`, `texture: null`, `texture_package "the_cruelest_intentions"` (2026-11-28 re-compare) |
| worked: PNG bytes | `textures/models__envobjects__ktmodel__kt_glassdirt_00_ng_d.png` is 60x60 RGB, sha256 `a712ae1369a3de1e01067022d55f9c929eaadae593b5e0731204abd860da3208` in the reference; the 2026-11-28 fix round writes the same bytes. PNG bytes can differ with the Pillow version; compare decoded pixels (2026-11-28 re-compare) |
| worked: parked light extras (row 18) | on the reference the 10 parked ch9 lights `labo_saveroom_light_after_00`, `light_point_548`, `light_point_554`, `p01c_saveroom_light_point_1` and `sroomtrstn_light_point_7/12/14/15/16/17` have `startOff: true` **and** `off: true` on both the definition and the node; key counts 30 on 475 lights, 31 on the 7 moveable (`parent_prop`) (2026-11-28 re-compare) |

The worked rows are [data, the 2026-11-27 `--textures half` reference glb of chapter 9 at `tew_map_export` head `67dbea9`, read 2026-11-27; the four 2026-11-28 re-compare rows are the same reference, re-read after the fix round]. Check every one before finishing: a wrong normal stride, quaternion order, dropped node rotation, wrong parked intensity, cone on a directional light or wrong glass factor leaves every count above correct (2026-11-27b build).

## Comparer
Follow prompts/_comparer_brief.md.
Reference: `python <Command_console>\tew_map_export\scripts\export_chapter.py --game <stock install> --chapter 9 --textures half --out <rebuild_test>\<run>\reference` (pipelines/map_export.md s.2/s.3; ~~`--out` is documented as the batch root, single-chapter use not confirmed~~ → a single chapter writes exactly to `--out`; the batch writes `<out>\<package>` (2026-11-25 confirmation, guide step 1; `export_chapter.py` l.482-483)). The 2026-11-18 passes compared against the 2026-11-18 re-export `dump\chapters\the_cruelest_intentions\gltf\the_cruelest_intentions.glb`; a fresh run is the reference unless it cannot be made, and then say which dump was used. Comparison scripts of pass 2 and 3 are not in the KB: write a glb reader, a node pairing by identity, and a pixel comparer. For the cache behaviour run the exporter twice and compare with the builder's second run.
Pass criteria (the guide's "Chapter 9 acceptance" table, rows 1 to 19):
| area | criterion |
|---|---|
| counts (rows 1, 2, 8, 10, 11) | exact |
| node pairing, names, parents (rows 3, 5) | 5,443 of 5,443 paired; names equal; 0 parent and scale mismatches |
| world matrices (row 4) | 0 above 1e-5 |
| vegetation (row 6) | 10,980; within 1e-5 |
| meshes and primitives (row 7) | 729 pairs, 1,591 primitives; POSITION and TEXCOORD_0 exact; NORMAL within 1e-5; 0 index mismatches |
| materials (row 9) | 764 names equal; 0 differences in slots, factors, alphaMode, doubleSided, emissive, extensionsUsed |
| images (row 12) | 2,232; identical, RGB-identical with alpha 255 added, or within 1 LSB (PSNR >= 50 dB); 0 truncated |
| normal and specular slots (row 13) | 723 / 723 |
| material extras (row 14) | same keys and values on 764 |
| lights (rows 15 to 17) | counts exact; geometry, colour, intensity, range, cones, parents within 1e-5 |
| light extras (row 18) | all 30 keys equal on 482 definitions and nodes |
| validator and PNG check (row 19) | 0 errors; 0 undecodable |
| tolerated (E-OI-16) | node index order, glb mesh index order, mesh names, image URI prefix, extras key order, 1-LSB images, RGB reference as RGBA |
| cache | second run skips every step |
The two categories still failing after pass 3 are material extras (1 entry) and light extras (12 keys): report each differing key. The 2026-11-27b build failed more broadly — NORMAL (1,591 primitives), 69 light-node rotations/matrices, vegetation quaternions (10,980), 3 glass factors, and light extras (290 lights on 10 keys: `lightMaterial`, `confidence`, `lightColor`, `lightRadius`, `lightRadius_local`); see history/notes/rebuild_test_map_06_full_exporter_2026-11-27b.md. EmissiveFactor `[0,0,0]` on 734 materials and swapped spec/emissive texture indices on 28 are TOLERATED (representation-only).

## History
| date | verdict | note |
|---|---|---|
| 2026-11-18 | pass 1: FAIL on six groups (MD6 decl keys, render scale, light cones/ranges/moveable parents, glb texture references, extras schema, one splatter submesh); counts of stage A and B, lights, vegetation translation and rotation match | history/notes/rebuild_test_e2e_map_ch9_2026-11-18.md |
| 2026-11-18 | pass 2: FAIL (7 of 15 rows pass): normal slots 708 against 723, material extras, sky-dome scale, truncated PNG, light extras | history/notes/rebuild_test_e2e_map_ch9_pass2_2026-11-18.md |
| 2026-11-18 | pass 3: FAIL on two categories only (material extras: 1 entry; light extras: 12 keys) plus the vegetation node name; everything else passes; no pass 4 recorded | history/notes/rebuild_test_e2e_map_ch9_pass3_2026-11-18.md |
| 2026-11-27 | FAIL on 5 meshes (double-prefix resolver), 20 material records (`decl_color_rgb`, glass placeholder) and 17 lights' extras; reference reused for the 2026-11-27b run | history/notes/rebuild_test_map_06_full_exporter_2026-11-27.md |
| 2026-11-27b | FAIL on NORMAL (1,591 prims, stride), world matrices/rotations (69 light nodes), vegetation quaternions, 3 glass factors and light extras (290 lights); counts, images, validator and cache PASS; reference reused at `67dbea9` | history/notes/rebuild_test_map_06_full_exporter_2026-11-27b.md |
| 2026-11-28 | FAIL on images (33 PNG: 30 BC1 alpha 0/1 inverted, 3 BC3 alpha branch inverted) and light extras (`startOff`/`off` false on 10 parked lights); counts, nodes, matrices, meshes, materials, slots, validator and cache PASS; reference reused at `67dbea9` | history/notes/rebuild_test_map_06_full_exporter_2026-11-28.md |
| 2026-11-28 (fix round) | PASS: re-compare of the same run folder after the builder applied the KB fixes; rows 12 (2,232/2,232 PNG pixel-identical) and 18 (0 light-extras differences) now pass, all other rows unchanged; reference reused at `67dbea9`; four worked values added | history/notes/rebuild_test_map_06_full_exporter_2026-11-28.md |
