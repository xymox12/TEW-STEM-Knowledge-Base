# Rebuild prompt: character exporter, Sebastian (`pl0000`) end to end

Depends on: map_01_package_reader (the package reader); char_01_reader should pass first (its numbers gate steps 2-6 and 9; its code is not reused, builder brief). VT page decode uses `reference_code\` (below)   Run name: char_02_sebastian_<date>

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md).

Read, in order (each step's "Read with:" line in [pipelines/character_export_rebuild.md](../pipelines/character_export_rebuild.md) names the topic sections; read those and nothing else):
1. Guide "Prerequisites and quick start" (use it for the Python and library versions only; take the game root from Inputs, and no repo code (builder brief)), then steps 1 to 10 and 13, each with its "Read with:" sections: step 1 (readers), 2 (discovery), 3 (mesh), 4 (skeleton), 5 (bind), 6 (helpers), 7 (materials and textures), 8 (static glb), 9 (skinned glb), 10 (attachments: read only to know that `pl0000` has none), 13 (validation).
2. Texture sources named by steps 7 and 8: [pipelines/character_export.md](../pipelines/character_export.md) s.17.4, s.17.5, s.17.11, s.17.12; [formats/bimage.md](../formats/bimage.md) s.3, s.7, s.11; [formats/virtual_textures.md](../formats/virtual_textures.md) s.4, s.5, s.9; [formats/decl_material.md](../formats/decl_material.md) "Character-side additions (2026-11-17)", s.4.
3. Steps 11 and 12 (viewer, GUI and CLI) are not part of this build: no rebuild pass built or tested them (B4, B5), so no acceptance exists. Skip unless the owner asks.

Inputs: stock install `<stock install>\` (`base\*.tangoresource`, `virtualtextures\`, `EvilWithin.exe`; stock check in the builder brief). Your own package reader, written in this run (the rules that `map_01_package_reader` tests; never its code, builder brief). `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` (VT decode, needs `unicorn` and `pefile` and the retail exe). Do not use `rig\hierarchy_stored.json`, `rig\hinges_stored.json` or `hierarchy_search\package_inventory.json`: they are not in the KB and cannot be regenerated from it (guide prerequisites); passes 2 to 4 built `pl0000` without them (parents and matrices from the mesh arrays, roles from the vertex-count rule, guide steps 6 and 9).

Build:
- Discovery and mesh selection for `pl0000`: default = body `pl0000_ng`, head prop `pl0010_ng`, coat `pl0020_ng` is a material source only (steps 2, 4).
- Reader, merged stored tree (219 joints), bind pose, helper roles (steps 3-6).
- Materials: storage table (18 entries), VT decode at mip 1, bimage decode at mip 0, coverage gate, `material_config.json`, hair and lash maps, normals, roughness, `textures/char` and `textures/export` (step 7).
- Unrigged glb `pl0000.glb` (step 8) and skinned glb `pl0000_rigged.glb` (step 9), both textured; 13 `HEADLESS` submeshes + head minus `m_eye_screen`.
- Validate both (step 13): per-skin bind check, `--unrigged` comparison.

Outputs (in `<rebuild_test>\char_02_sebastian_<date>\`): `pl0000.glb`, `pl0000_rigged.glb`, `textures\char\`, `textures\export\`, `material_table.json`, `material_config.json`, `validate.json`, `counts.json`, `BUILD_LOG.md`. `counts.json` keys: `storage` (total, vt, bimage, card, alias, missing), `textures_char_files`, `textures_export_files`, `unrigged` (nodes, mesh_nodes, primitives, vertices, triangles, materials, images, textures, unique_sources, tex_refs, bytes), `rigged` (nodes, joint_nodes, skins, skin_body, skin_head, bytes), `helper_extras`, `skin_joint_true`, `helper_roles` (attach, unused, normalmap, deform), `weights_slot_order_differs`, `normal_slots_identical`, `image_slots_identical_rgb`, `validate_errors`, `validate_warnings`.

Known traps (found by passes 1 to 4 on this id, 2026-11-18; step = guide step):
- Vertex byte fields use the 32-byte stride (2026-11-29b, char_02 build 2): normal bytes at `off + 32*i + 20`, weight byte at `+23`, tangent at `+24`, joint ids at `+28` for vertex `i` (formats/character_rig.md s.3, "Stride"). Reading them as one contiguous block corrupts 48,071 of 48,093 normals and every joint set and weight while all counts stay correct; the map_06 2026-11-27b build made the same slip [step 3].
- Normal maps (step 7): fit to 1024 with LANCZOS first, then renormalise in float32 and TRUNCATE to uint8 (not round). Pass 1 skipped the renormalisation (37.7 to 47.8 dB); pass 4 rounded (nine normal slots at RGB 50.30 to 51.82 dB instead of identical). ~~The truncation rule is documented but not yet confirmed by a cold `pl0000` build.~~ → confirmed 2026-11-29c (char_02 comparer): all 9 normal slots and all 30 slots pixel-identical in RGB against the reused `release-fixes` @ `29c0672` reference, minimum PSNR infinite (2026-11-29c, comparer).
- BC1 and BC3 palettes (step 7, [formats/bimage.md](../formats/bimage.md) s.3): float palette, rounded once, half to even; integer midpoints differ by 1 (89 hair `_s` texels). Hair and lash maps in float32 (float64 gives an eyelash spec max diff of 1).
- Hair and lash (step 7): two images per material (`_rough` RGB with R = B = 255, G = roughness; `_spec` RGBA with A = spec), not one RGBA (pass 2: 9.4 to 20.4 dB); spec source is the R channel of the colour decode, not luma; the eyelash `_s` comes from the beard bimage `pl0010_beard_c_ng` in spec mode; percentile (99.5th) taken after the fit to 512; `HAIR_COLOR` `[0.48, 0.43, 0.31]` on hair, eyelash AND beard; hair normal from `pl0010_hair_n_ng`, eyelash normal from `pl00_hair_n_ng`, beard has no normal.
- Cut-offs (step 7): hair 0.5, beard 0.5, eyelash 0.9 from `CUTOUTS`; the decl `clipthreshold` (0.9) is wrong for the first two. Cornea: factor only `[0.80, 0.88, 1.0, 0.16]`; eye occlusion RGB (16, 18, 16), alpha = luma of the `_d` map, factor alpha 0.42.
- Material table (step 7): 18 entries, not 20: names containing `damage` are dropped (pass 1 counted 11 VT instead of 9).
- Bimage materials decode at mip 0, only VT pages follow `--textures half` (step 7; found later on other ids, `[assumption]` it applies to the four `pl0000` bimage materials).
- JPEG progressive, quality 91, optimize; PNG optimize; LANCZOS (step 7). Baseline JPEG was the pass-1 byte gap.
- Texture table (step 8): one texture per image file, deduplicated by sha256 of the bytes (27 for 27 images; pass 3 wrote 30), `texCoord: 0` on every reference; `normal_convention` is the full sentence `OpenGL (green up); keep GLTFLoader normalScale.y = -1` (pass 2 wrote `opengl`); `notes` only on cut-out, cornea and eye-occlusion materials (5 of 12); extras `source_material`, `role`, `render_order`, `textured`.
- Unrigged scene name `TEW character` was a code-only rule until phase B (step 8); rigged scene `TEW character (rigged)`, armature root `sebastian_rig` last, mesh nodes `body_mesh` / `head_mesh`, mesh names `pl0000_ng.md6mesh` / `pl0010_ng.md6mesh` (steps 3, 8, 9).
- Helper metadata (steps 6, 9): vertex-count role rule for `pl0000`: `origin` is `helper:attach`, `attach_06` is `deform` (230 vertices) (pass 2 hard-coded the reverse); `sup_*` and the other `bn_*` get no extras; 32 extras nodes; `skin_joint` on 20 nodes (pass 2 omitted it); the generic name rule is wrong for this id.
- JOINTS_0 is UNSIGNED_BYTE (pass 1 wrote UNSIGNED_SHORT, +192,372 B); WEIGHTS_0 UNSIGNED_SHORT normalised (step 9).
- Weight slot order (CHR-O24, step 9): 2-joint vertices stored order; 3- and 4-joint sorted by weight descending; remainder on slot 0. Passes 3 and 4 had 5,991 of 48,093 vertices in another order and no rule; the rule was found afterwards from the code and verified on the seven set variants, ~~not yet on `pl0000`~~ → confirmed on `pl0000` 2026-11-29 (char_02 comparer: 0 of 48,093 vertices differ against a fresh `release-fixes` @ `29c0672` reference; CHR-O31 closed).
- Positions: unrigged `v/128` with node matrix `YUP`; rigged `(YUP . v)/128`, identity mesh nodes. Skin membership by any nonzero index; the coat is not merged (steps 4, 5, 9).
- Arm raised gives 44.998 (a linear shortcut 45.000) (step 6).
- Acceptance for images is per material slot in RGB, not RGBA and not by file order (the alpha channel adds about 1.2 dB on normals) (step 7).
- glTF details a 2026-11-29 cold build got wrong (comparer; guide steps 8-9, character_export.md s.17.5): the unrigged node `matrix` is the full 16-float 4x4 `YUP` (not a 9-float 3x3 — both validators reject 9); after sha256 dedupe to 27 textures every material texture index must be remapped below 27 (the face material had 27/28/29); glTF anisotropy is `anisotropyStrength` while the config key is `anisotropy`, and the factor-only beard still carries `KHR_materials_specular` (0.25 + HAIR_COLOR).

Acceptance (guide numbers win):

| Area | Number |
|---|---|
| Geometry | 21 primitives, 48,093 vertices, 55,094 triangles; POSITION, NORMAL, TEXCOORD_0, indices equal to the reference (max diff 1e-6; reference 0.0, normals 6e-8) |
| Nodes | unrigged 2 mesh nodes; rigged 222 nodes (219 joints, 2 mesh nodes, root); names, order, parents, matrices max diff 0.0 |
| Skins | body 149, head 67 joints in reference order; IBM max diff 0.0; per-vertex joint sets and weights equal on 48,093 vertices; <= 4 influences; sums 65,535 |
| Helpers | 32 extras with `tew_role`; `skin_joint` true on 20; roles 13 attach / 7 unused / 12 normalmap / 187 deform |
| Materials | 12; factors, alphaMode, cut-offs, extension values (`KHR_materials_specular`, `KHR_materials_anisotropy`), extras, notes, `texCoord` equal |
| Texture table | 27 textures = 27 unique sources = 27 images |
| Storage | 18 entries: VT 9, bimage 4, card 3, alias 2, missing 0; `textures/char` 43 files |
| Images | per material slot RGB PSNR >= 50 dB; ~~pass 4: 21 of 30 slots pixel-identical, the nine normal slots identical once truncated (unconfirmed)~~ → 2026-11-29c: 30 of 30 slots pixel-identical, including all 9 normal slots (truncation confirmed on `pl0000`) |
| Validate | 0 errors, 0 warnings; bind comparison 0 deviation |
| Bytes | information only |

Reference worked values for `pl0000` (from the reference export, not the builder; measured by the 2026-11-29b comparer against the reused `release-fixes` @ `29c0672` reference):

| Item | Reference value |
|---|---|
| Each unrigged mesh node `matrix` | full 16-float 4x4 `YUP`: `[1,0,0,0, 0,0,-1,0, 0,1,0,0, 0,0,0,1]` (not a 9-float 3x3) |
| Face material `pl0010_face_c_ng` texture slots | `baseColorTexture` 12, `metallicRoughnessTexture` 13, `normalTexture` 14 (all `texCoord: 0`) |
| Hair material extensions | `KHR_materials_anisotropy` `{anisotropyStrength: 0.75, anisotropyRotation: 1.5707963267948966}`; `KHR_materials_specular` `{specularFactor: 1.0, specularTexture: {index: 26, texCoord: 0}, specularColorFactor: [0.48,0.43,0.31]}` |
| Beard material extensions | `KHR_materials_anisotropy` `{anisotropyStrength: 0.5, anisotropyRotation: 1.5707963267948966}`; `KHR_materials_specular` `{specularFactor: 0.25, specularColorFactor: [0.48,0.43,0.31]}` (factor-only, no `specularTexture`) |
| Export PNG `..._eyelash_c_ng_normal.png` | 1,424,031 B, sha256 `83f03773fe6957853c508e75f6accadbe6c58bfa301e7eca9f5d814e377feeda` |
| Export PNG `..._hair_c_ng_rough.png` | 144,856 B, sha256 `525a5f5d6805bbc5fb7a8b7f888f2e24566840445a8f612c5e6efcbd3eb4369a` |
| `pl00_eye_c_ng` glb material | `roughnessFactor` 0.18 (`CONST_ROUGH`, `character_export.md` s.17.4), NOT 1.0; `alphaMode` omitted (OPAQUE default) (2026-11-29c comparer) |
| Posed helper angles on a correct rigged glb | `check_helper_rules.py --glb <rigged> --no-render` on the exporter's own rig gives `sup_forearm_00` 35.99999999999227 / `sup_forearm_01` 62.99999999998648 (wrist 90) and `sup_upperarm_00` 44.99781542747145 (arms raised 90) degrees; the 2026-11-29c builder's glb reproduces all three exactly (2026-11-29c comparer) |
| Opaque glb material fields | `alphaMode` absent on all 7 OPAQUE materials, present as `MASK`/`BLEND` only on the other 5; `alphaCutoff` only on MASK (2026-11-29c comparer; `character_export.md` s.17.5) |

After the sha256 dedupe to 27 textures, **every material texture index must be below the texture count (27)**; a 2026-11-29 build wrote face indices 27/28/29 with only 27 textures and glTF validators reject the glb. PNG bytes depend on the Pillow version (s.9a), so for those two images compare size/sha256 only when using the reference's Python/Pillow, otherwise compare decoded pixels.

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: the existing exporter on the stock install, with `TEW_GAME_ROOT=<stock install>` and `TEW_WORK=<rebuild_test>\char_02_sebastian_<date>\reference\work` set in the environment (a fresh folder; use a new `TEW_WORK` for each texture mode, CHR-O29), from `tew_character_export`: `python scripts/export_character.py --character pl0000 --out <rebuild_test>\char_02_sebastian_<date>\reference\out --no-render` (the recipe of `pipelines/character_export.md` s.17.11; the first run needs about 5 minutes for the package scan; the glbs are under `<out>\pl0000\out\`). Before running, copy the three rig inputs into the fresh work folder as inputs, not as reference outputs: `rig\hierarchy_stored.json` and `rig\hinges_stored.json` to `<TEW_WORK>\rig\`, `hierarchy_search\package_inventory.json` to `<TEW_WORK>\hierarchy_search\`, from the exporter's original work folder (default `<Command_console>\dump\characters`; exact file locations: not in KB). They are not in the KB and not regenerable from it; ~~without `hierarchy_stored.json` the rigged step stops~~ → since `3908bbd` (2026-12-04, CHR-O45) the rigged step runs without `hierarchy_stored.json` and gives the same rigged glb, so that copy is optional; the other two are still needed for `check_helper_rules.py` and the viewer. On `main` an absolute `--out` can double the path (CHR-B24): if the glbs are not under `--out`, look under `TEW_WORK`.

GLB BYTES DEPEND ON THE PNG ENCODER (`pipelines/character_export.md` s.9a): the same export is 13,896,036 B (rigged 14,548,344 B) with Pillow 12.3.0 and 13,871,336 B with Pillow 13.0 on Python 3.13, content identical. Compare content (glTF JSON minus bufferViews and buffers, accessor data, decoded image pixels), or make the reference in the same Python environment as the build. Match images by material slot (texture reference of each material), not by image name or file order: both glbs have unnamed images and a name-matching script compares one pair only (pass 3).

Pass criteria:

| Area | Criterion |
|---|---|
| Geometry | POSITION, NORMAL, TEXCOORD_0, indices equal (max diff <= 1e-6); 21 / 48,093 / 55,094 |
| Node tree | 222 nodes, names, order, parents equal; matrix max diff <= 1e-6; unrigged node matrix `YUP`; scene names `TEW character` and `TEW character (rigged)` |
| Skins and weights | joint lists and order equal; IBM max diff 0; per-vertex joint sets and weights equal on all 48,093 vertices (FAIL on any); slot order: PASS if equal, else TOLERATED with the count and a note that the CHR-O24 rule would be unconfirmed on `pl0000` (it is confirmed as of 2026-11-29) |
| Accessor types | JOINTS_0 UNSIGNED_BYTE, WEIGHTS_0 UNSIGNED_SHORT normalised |
| Helper metadata | `tew_role` and `skin_joint` equal by node name (32 / 20) |
| Materials | all 12 equal: factors, alphaMode, alphaCutoff, extension values, extras including `normal_convention`, notes (5 of 12); `doubleSided` is true on every material in the code and in the five-id references, the `pl0000` pass reports do not name it (record what you find) |
| Texture table | 27 textures, 27 unique sources, `texCoord` 0 on all 30 references |
| Storage | 18 entries equal by path and kind (9 / 4 / 3 / 2 / 0) |
| Images | per slot RGB PSNR >= 50 dB (FAIL below); record which slots are pixel-identical (expect 30 of 30; ~~pass 4 had 21 of 30, the nine normal slots after the truncation fix are the open check~~ → 30 of 30 and 9 of 9 normals measured 2026-11-29c); 43 `textures/char` files |
| Validate | the exporter's `validate_character_glb.py` and the map `validate_glb.py`: 0 errors; bind deviation 0; 0 warnings (the factor-only legacy cornea is exempt from "transparent but no texture" by material name — `validate_character_glb.py` l.340-341, `character_export.md` s.17.6); the map validator rejects the rigged glb by design |
| Bytes | information only (TOLERATED); tolerated JSON-level differences: generator string; the reference writes `children: []` on leaf nodes and names the body skin `body` (set pass 2); the reference writes an identity 16-float `matrix` on rigged mesh nodes and `sebastian_rig`, which a rebuild may omit (glTF default identity, 2026-11-29c) |

## History

- 2026-11-18, pass 1 (E2E B): FAIL. Geometry, skins, node tree PASS; 6 of 12 materials, images (24 written against 27), helper metadata, JOINTS_0 type FAIL (`history/notes/rebuild_test_e2e_char_pl0000_2026-11-18.md`).
- 2026-11-18, pass 2: FAIL on materials (3 items), images (hair and eyelash rough and spec), helper metadata; geometry, skins, tree, storage PASS (`rebuild_test_e2e_char_pl0000_pass2_2026-11-18.md`).
- 2026-11-18, pass 3: images PASS at >= 51.55 dB (17 of 30 identical); FAIL on extras strings, `notes`, `texCoord`, texture table 30 vs 27 (`rebuild_test_e2e_char_pl0000_pass3_2026-11-18.md`).
- 2026-11-18, pass 4: all PASS except the nine normal slots (truncation vs rounding; 21 of 30 slots identical in RGB); weight slot order tolerated on 5,991 vertices; texture table 27 = 27 PASS (`rebuild_test_e2e_char_pl0000_pass4_2026-11-18.md`).
- ~~Not run: pass 5 (the normal truncation rule and the CHR-O24 slot-order rule on `pl0000`). Not in KB: a pass-5 report.~~ → pass 5 done as `char_02_sebastian_2026-11-29` (`history/notes/rebuild_test_char_02_sebastian_2026-11-29.md`): CHR-O24 confirmed on `pl0000` (0 of 48,093 slot-order differences); the normal truncation rule is implemented but two image slots still FAIL (eyelash normal, hair roughness), so the truncation-on-`pl0000` check is not fully closed.
- 2026-11-24 (not a rebuild): fresh exporter export of `pl0000` content-identical to the baseline, PNG encoding only differs (`history/release_build_test_2026-11-24.md`).
- 2026-11-29c: FAIL. Third KB-only `pl0000` end-to-end rebuild against the reused `release-fixes` @ `29c0672` reference (git clean): node tree, skins/weights (slot order 0/48,093), accessor types, helpers, texture table, storage, images (30/30 RGB-identical incl. 9/9 normals — truncation on `pl0000` now closed) and both validators PASS; posed helper angles 36 / 63 / 44.998 PASS. FAIL on geometry (NORMAL max diff 0.01076 on all 48,093 vertices — builder used `b/127-1` instead of `(b-128)/127`) and materials (explicit `alphaMode: OPAQUE` on 7 opaque materials; `pl00_eye_c_ng` roughnessFactor 1.0 vs 0.18). Closed the glb `alphaMode`/`alphaCutoff` emission rule and the validator's cornea warning exemption; no tool bug, no open item (226 rows, 57 closed) (`history/notes/rebuild_test_char_02_sebastian_2026-11-29c.md`).
- 2026-11-29c fix round: **PASS** — the builder changed only the three rules behind the two FAILs (NORMAL `b/127-1` → `(b-128)/127`; omit `alphaMode: OPAQUE` in glb materials; `pl00_eye_c_ng` `roughnessFactor` 0.18). Re-compared against the reused `release-fixes` @ `29c0672` reference: geometry NORMAL 0.0 unrigged / 5.96e-8 rigged, all 12 materials field-identical (`fields_diff: []`, eye 0.18, `alphaMode` on 5 only); node tree, skins/weights (slot order 0/48,093), accessor types, helpers, texture table, storage, images (30/30, 9/9 normals), both validators and posed angles 36 / 63 / 44.998 unchanged PASS; bytes TOLERATED. No new KB gap, no tool bug, open items unchanged (226 rows, 57 closed); char_02 now passes, no further cold build needed (`history/notes/rebuild_test_char_02_sebastian_2026-11-29c.md`).
