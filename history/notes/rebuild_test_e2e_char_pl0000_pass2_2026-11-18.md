# E2E pass 2, pl0000 (Sebastian): second KB-only build vs fresh reference

Date: 2026-11-18. Build: `rebuild_test/e2e/char_pl0000_pass2/` (`pl0000.glb`, `pl0000_rigged.glb`, `BUILD_LOG.md`, `src/`). Reference: `rebuild_test/e2e/char_pl0000/compare/ref/pl0000/out/` (fresh exporter run, pass 1). Results, scripts and JSON: `rebuild_test_e2e_char_pl0000_pass2/compare/` (`scripts/`, `unrigged.json`, `rigged.json`, `detail_rigged.json`, `img_ref.json`, `img_pass2.json`, `skin_vertex.json`, `hair_test/hair_test.json`). Pass 1 report: `rebuild_test/e2e/char_pl0000/compare/REPORT.md`.

## Verdict: FAIL (materials, images, helper metadata). Geometry, skins, node tree and storage PASS.

| Category | Numbers | Verdict |
|---|---|---|
| Geometry (21 prims, 48,093 verts, 55,094 tris) | POSITION 0.0, NORMAL 6e-8, TEXCOORD_0 0.0, indices identical | PASS |
| Skins and joints | 149 body / 67 head, same order and set; IBM max diff 0.0; per-vertex joint sets and weights identical for 48,093 vertices (0 differ); max weight diff 0.0 | PASS |
| Skin slot order (cosmetic) | same influences in a different slot order on 18% of vertices (82% identical) | tolerated |
| JOINTS_0 / WEIGHTS_0 types | UNSIGNED_BYTE / UNSIGNED_SHORT normalised, both files | PASS (pass 1 failed on JOINTS_0) |
| Node tree | 222 nodes (219 joints + 2 mesh nodes), names, order, parents, matrices diff 0.0; mesh nodes `body_mesh`, `head_mesh`; unrigged node names `pl0000_ng`, `pl0010_ng`, mesh names `pl0000_ng.md6mesh`, `pl0010_ng.md6mesh` | PASS |
| Helper metadata | 32 `tew_role` in both; roles differ on 2 nodes (`origin` ref helper:attach / rebuild none; `attach_06` ref deform / rebuild helper:attach); `skin_joint` missing on 20 nodes | FAIL (build bug, rule known) |
| Materials | 12 names and order equal; factors, alphaMode, cutoffs equal for all 12 except beard colour; `specularColorFactor` missing on beard; hair and eyelash `specularTexture` point to the metal-rough image (ref: separate); normal and MR indices differ only by numbering; extras: `normal_convention` text differs (`opengl` vs the reference sentence) | FAIL (3 items) |
| Images, base colour (11 slots) | 10 identical; eye occlusion 90.3 dB (mse 1e-4) | PASS (>= 50 dB) |
| Images, normal (9 slots) | 51.55 to 53.07 dB | PASS |
| Images, metal-rough (8 slots) | 6 identical (VT rough and `pl0000_tools_metal`); eyelash 20.4 dB; hair 9.4 dB | FAIL (2) |
| Images, specular (2 slots) | hair 15.4 dB; eyelash 12.6 dB | FAIL (2) |
| Image count | 27 reference, 25 rebuild (hair and eyelash: one RGBA file each instead of rough + spec) | FAIL |
| Storage | 18 entries: VT 9, bimage 4, card 3, alias 2, missing 0 (= reference) | PASS |
| Size | see "Size" below: content only, encoders byte-exact | explained |
| Extensions | `KHR_materials_specular`, `KHR_materials_anisotropy` in both; anisotropy 0.5 / 0.75 and rotation pi/2 equal; specular factors equal | PASS |

Each FAIL has a rule in code that was tested (below). A third build is needed to show PASS: the rules are documented, not yet confirmed by a cold build.

## Size

Unrigged: 13,759,328 (rebuild) vs 13,896,036 (reference), diff 136,708 B = images 135,193 B + JSON 1,507 chars + padding.
Rigged: 14,408,884 vs 14,548,344, diff 139,460 B = JSON chunk 4,259 chars (88,669 vs 84,410) + BIN 135,200 B (images 135,193 B + 7 B bufferView padding) + 1 B padding.

Encoders are not the cause:
- Base-colour JPEG: 6 of 6 have the same SHA-256 in both (progressive, q91, optimize). Pass 1 used baseline JPEG; that was the byte gap of pass 1.
- PNG: every PNG of both files re-encodes to identical bytes with PIL 12.3.0 `optimize=True` (test machine versions PIL 12.3.0, numpy 2.2.6).
- Images by SHA-256: 14 byte-identical (6 JPEG, 8 PNG, 3,314,446 B); 13 reference-only (8,684,665 B); 11 rebuild-only (8,549,472 B). The difference is content: renormalised normal maps, hair and eyelash maps, the occlusion card, and the image set.

Acceptance therefore goes content-based (KB sections below); bytes are information only.

## Open points resolved from code

- Single-value source maps (G1): spec mode is the R channel, not luma [`decode_bimage.py` l.155-156]. Beard R vs reference eyelash `_s`: max diff 0; luma: max diff 33. Hair and eyelash `_s` are grey (R = G = B), so the choice does not matter there. Eye occlusion alpha stays L of the `_d` map.
- Hair and eyelash specular (G3): NOT one image. The reference writes `<base>_rough.png` (RGB, R = B = 255, G = roughness) and `<base>_spec.png` (RGBA, A = spec) [`prepare_export_textures.py` l.172-200, 391-411]. Test (`scripts/hair_test.py`): `write_hair_maps` on the reference `_s` inputs gives rough G and spec A identical to the reference (max diff 0), hair and eyelash. Eyelash source (`scripts/eyelash_from_beard_R.py`): R channel of `pl0010_beard_c_ng` bimage in spec mode, max diff 0. Pass 2 used a shared RGBA image and luma, which gives the 9.4 to 20.4 dB and 12.6 to 15.4 dB failures.
- HAIR_COLOR (B1): `specularColorFactor` on every specular material of the legacy set: hair and eyelash (`_s` branch l.404, fallback l.418) and beard (fallback branch). Not on eye or cornea. Pass 2 omitted it on the beard.
- `origin` (B2): `helper:attach` (vertices 0), `attach_06` `deform` (230 vertices). Pass 2 hard-coded `ROLE_ATTACH` with `attach_06` and no `origin` (build error). The KB (`formats/character_rig.md` 13.6) was right. Rule from the vertex counts: normalmap by suffix; attach if vertices 0 and (name `attach*`, `origin`, `trajectory`, `event_pos`); unused if vertices 0; else deform. It gives the 219 legacy roles with 0 mismatches.
- Mesh and node names (G5): both are as the reference in pass 2 (see table). The KB sections 13.6 and 17.5 each describe their own file; both are right.
- Legacy hierarchy file (CG10): not needed. Pass 2 reads no hierarchy file; parents, order and matrices from the mesh stored parent arrays equal the reference (matrix diff 0.0). Roles from the vertex rule above. The generic name rule (`helper:other` for `sup_`/`bn_`) is not equal for pl0000 (`bn_*` are `helper:unused` in the table).
- Image encoder settings (G7): JPEG q91 progressive optimize (PIL default subsampling; byte-exact); PNG `optimize=True`; resize LANCZOS (fit, then renormalise for normals; hair and rough fit to 512 before the percentile or the clip). Recorded in `character_export.md` 17.4.
- `skin_joint` (new): the reference writes `extras.skin_joint` on each helper node (true on 20). Pass 2 omitted it (build fix).

## KB changes (in place, marked)

- `pipelines/character_export.md`: 17.4 (Decode: spec mode is R channel; encoder byte-exact; HAIR_COLOR users; two output files per hair or eyelash material). 17.12 added (this pass).
- `pipelines/character_export_rebuild.md`: sections 7, 8, 9 acceptance changed to content-based (bytes kept as information); section 6 adds the role rule result; section 14 CG10 closed; section 15 checklist lines 8 and 9 changed.
- `formats/character_rig.md`: 13.6 corrected: `helper:attach` list written out (attach_06 deform; attach_03 and attach_04 absent); vertex-count role rule; `skin_joint` on 20 nodes.

## Remaining gaps

1. A third cold build is needed to confirm the material, image and helper fixes (hair and eyelash rough and spec as two images, beard HAIR_COLOR, `origin` attach, `skin_joint`, eyelash spec from R channel). Expected result: images 27, storage unchanged, all content PSNR >= 50 dB or identical.
2. Eye occlusion base colour: 90.3 dB, mse 1e-4, not traced to a cause (within the criterion).
3. Not checked in pass 2: `textures/char` 43-file set (images are embedded only), 97 spawned and 285 assembly rows (entity table), Blender import (B4 of pass 1, user GUI), viewer (B5).
4. The reference was regenerated in pass 1; the hierarchy file and `hierarchy_search/package_inventory.json` were copied from the old work folder for the exporter run (pass 1 B3), so the reference is not a clean regeneration.
5. Glb material `extras.normal_convention` text differs from the reference sentence; the value has no rendering effect.
