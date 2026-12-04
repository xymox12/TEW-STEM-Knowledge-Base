# E2E test B: KB-only cold build of pl0000 (Sebastian), 2026-11-18

## What

- Cold build from the KB alone (`pipelines/character_export_rebuild.md` with the linked format files). Code in `rebuild_test/e2e/char_pl0000/src/`, outputs `pl0000.glb` (unrigged) and `pl0000_rigged.glb`, log `BUILD_LOG.md` (10 GUESS, 5 BLOCKER at the start of the session).
- Reference made the same day by the existing exporter, not by the old outputs: `tew_character_export/scripts/export_character.py --character pl0000 --no-render` with `TEW_WORK` and `--out` redirected to `rebuild_test/e2e/char_pl0000/compare/ref/`. Two legacy inputs copied read-only from the work folder: `rig/hierarchy_stored.json` (the stored tree; needed by the rigged step) and `hierarchy_search/package_inventory.json` (for the helper check). Nothing was written into `Command_console`, except five `.pyc` files from test imports (listed in the final message; delete refused).
- Comparison scripts in `rebuild_test/e2e/char_pl0000/compare/scripts/`; report `compare/REPORT.md`; numbers in `compare/*.json`.

## KB-only result (before fixes)

| Category | Result | Numbers |
|---|---|---|
| Catalogue (209 ids, 1,157 meshes, 97 spawned, 285 assemblies, 781 materials, 10 attachments) | matches | fresh `_inventory/characters.json` |
| Geometry (POSITION, NORMAL, TEXCOORD_0, indices, 21 prims) | PASS | max diff 0.0; normals 5.96e-8 |
| Node tree and matrices (219 joints) | PASS on names, order, matrices | matrix max diff 0.0 |
| Mesh node names and helper role metadata | FAIL | 33 helper nodes vs 32; `sup_`/`bn_` tagged as helpers in the rebuild |
| Skins (joint order and set, IBM, per-vertex weights) | PASS | 149 and 67 joints; IBM max 0.0; 0 vertices differ |
| JOINTS_0 type | FAIL (type only) | u16 vs u8; 192,372 B |
| Materials (12) | FAIL | 6 of 12 differ: cornea factor, eye occlusion colour and alpha, cut-offs (hair and beard 0.9 vs 0.5), eyelash roughness, missing KHR_materials_specular and anisotropy on hair, eyelash and beard, extra beard normal |
| Images (24 vs 27) | FAIL | base colour 10 of 10 pixel-identical; normal 6 of 9 >= 53 dB; eye occlusion 8.5 dB; hair and eyelash normal 37.7 dB; clothes normal 47.8 dB; hair metal-rough 46.1 dB; 3 missing; 1 extra |
| Helper check, arm raised | 45.000 vs 44.998 | the code gives 44.99781542747145 (KB right); the rebuild used a linear shortcut |
| Size | unrigged +386,368 B; rigged +192,352 B | explained: beard normal (rebuild only, 1.36 MB), hair and eyelash spec maps (reference only, 0.31 MB), JPEG progressive, JOINTS_0 u16 |
| Storage baseline | 11 VT vs 9 | the two extra were `_damage` paths, dropped by the exporter |

Verdict: FAIL. Geometry, skins, joints, node matrices and inverse binds match the fresh reference. Materials and images do not. Every failing item has a rule in the code, now written into the KB and checked by test (below).

## Gaps filled (KB edits, 2026-11-18)

- `formats/character_rig.md`: helper roles are the legacy table on the pl0000 path (s.13.6 corrected); mesh names; arm 44.998 confirmed; new s.14 with the two position spaces (unrigged `v/128` with node `YUP`, rigged `(YUP . v)/128` with identity mesh node), joint types, skin membership rule.
- `pipelines/character_export.md`: 17.4 corrected in place (cut-offs, cornea, eye occlusion, normal renormalisation, roughness and hair order, JPEG and PNG encoder, legacy hair and eyelash sources, beard has no normal); 17.8 stale numbers marked; 17.9 hierarchy file detail; new 17.11 (reference recipe, 18-entry baseline with names, damage filter, `CUTOUTS` values, `HAIR_SPEC` constants, glb extensions, image rules, entity and assembly route with counts 209/1,157/97/285/76/781/10).
- `pipelines/character_export_rebuild.md`: stale acceptance numbers marked; position rule corrected; section 17 lists the corrected rules.

Blocker status:

- B1 (spawn and assembly counts): route found in code (`character_table.py` `_build_characters` l.153-175, `_assemblies` l.386) and counts confirmed on the fresh output. The rebuild did not implement it, so it is verified by the exporter only.
- B2 (CUTOUTS values): found in code (`prepare_export_textures.py` l.57-61). Not needed for pl0000 coverage (no covermap cut-out).
- B3 (legacy `hierarchy_stored.json`): not regenerable here (`build_stored_hierarchy.py` needs `hierarchy_search/binary_candidates.json`, not in the copy). The generic merge gives the same 219-node tree and matrices.
- B4 (Blender 207-bone check): user GUI run, not repeatable here. Open.
- B5 (viewer, GUI): not built in the rebuild and not part of the outputs. Open.

Guesses:

- G1 positions: resolved (two spaces, both verified against the reference).
- G2 VT mip: resolved (mip 1 is the default, `--textures half`).
- G3 resize filter: resolved (LANCZOS).
- G4 JPEG and PNG: resolved (q91, progressive, optimize; pixels identical).
- G5 hair roughness channel: resolved (grey RGB source, so no channel choice; the order of percentile and fit is the real rule).
- G6 eye occlusion: resolved (RGB 16,18,16; alpha = L of the `_d` map; max diff 0).
- G7 arm raised: resolved (44.998).
- G8 skin membership: resolved as the code's rule (any nonzero index, weights ignored; same result here).
- G9 hair and beard specular and anisotropy: resolved; the constants are in 17.11.
- G10 texture files: not needed for the glb content; the reference wrote 43 `char` and 43 `export` files, which the rebuild did not write.

## Second cold build

Needed, for the failing parts only:

1. Materials and images (s.7, plus the image encoders): renormalise normals after the fit; roughness and hair maps in fit-then-map order; occlusion card; cornea factor for legacy ids; `CUTOUTS` cut-offs; beard with no normal; eyelash and hair normal and spec sources; KHR_materials_specular and anisotropy; JPEG progressive. Then re-run `compare_glb.py` and `compare_detail.py` against the reference.
2. Helper metadata and mesh names (s.6 and s.9): legacy role table on the pl0000 path; node and mesh names as the reference (`body_mesh`, `head_mesh`, `pl0000_ng.md6mesh`).
3. Optional: the entity route for the 97 and 285 counts (B1), if the rebuild should prove the catalogue itself.

Not needed again: geometry, skins, joint binds, node matrices, the storage split (18 entries after the damage filter), the helper arm value.
