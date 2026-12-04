# Rebuild test: glb writer from the KB alone (2026-11-17)

## What was done
- Built `a_planted_seed_will_grow.glb` (chapter 8) from the KB only: `rebuild_test/glb/` (`build.py`, `models.py`, `place.py`, `ent.py`, `pkg.py`, `validate_glb.py`, `BUILD_LOG.md`). No textures, no lights, base-colour factors only.
- Compared it with the current exporter output (`dump/chapters/a_planted_seed_will_grow/gltf/`, written 2026-11-16 09:55, manifest status ok). Scripts and report: `rebuild_test/glb_compare/` (`compare_glb.py`, `REPORT.md`, `compare.json`, `winding_analysis.txt`). Textures, images, samplers, KHR lights and the light group are excluded.

## KB-only result
- 2,619 nodes, 394 meshes, 783 primitives, 418 materials, 773,978 vertices, 556,628 triangles. `validate_glb.py`: 0 errors.
- 2,619 placements used, equal to the exporter's `placements_used`.

## Comparison verdict: not a match
Structure matches. Winding and the material rules do not.

| check | result |
|---|---|
| Scene graph (non-light nodes) | 2,619 vs 2,619; names, parent paths, child order equal |
| Placement matrices (local 4x4) | 2,619 within 1e-5 (max abs 4.95e-7) |
| Meshes, primitives, attribute sets and types, vertex and index counts | equal for all 783 primitives |
| POSITION, TEXCOORD_0 | identical bytes |
| NORMAL | identical within 1.19e-7 (float rounding) |
| Triangles, order-insensitive | 783 of 783 |
| Index order (winding) | 188 identical; 595 differ only by strip parity |
| Material names, primitive-to-material assignment | 418 and 783, all equal |
| baseColorFactor | 1 of 418 equal (see gaps) |
| metallic, doubleSided | 418 of 418 equal |
| roughness | 4 differ (glass 0.05 in the exporter) |
| alphaMode | 11 differ (7 MASK, 4 BLEND) |
| emissiveFactor | 15 differ (emissive materials, not built) |
| extensionsUsed | missing KHR_materials_emissive_strength (not built) |
| Material extras keys | 418 differ (not built) |
| EXT_mesh_gpu_instancing | 0 in both (ch8 has no vegetation) |

Winding evidence (per triangle, sign of cross(b-a, c-a) against the stored normal sum):
- 188 identical primitives: both files agree on 109,399 triangles, disagree on 74.
- 595 swapped strip primitives: the exporter agrees on 446,562 triangles and disagrees on 121; the rebuild is the reverse.
- The rebuild's strip parity is wrong. The exporter's `lmb_parse.triangles` is the correct rule.

## Gaps filled (KB edits, 2026-11-17)
| Item | Before | Now | Where |
|---|---|---|---|
| G1 placeholder RGB | guessed table in `build.py` | exact `PLACEHOLDER_RULES` table, token rule, default `(0.6,0.6,0.6)` | `pipelines/map_export.md` s.4.1 |
| G2 keyword text | guessed | `name + " " + surfacetype`, prefix rule for words over 3 letters | `pipelines/map_export.md` s.4.1 |
| Base colour, glass, MASK, emissive, extras | not in KB | exact writer rules, ch8 totals | `pipelines/map_export.md` s.4.1 |
| Strip parity (D-new) | `(a,b,c)` at even `i` | `(a,c,b)` at even `i`, `i` from run start, dropped triangles counted | `formats/models.md` s.4a (marked), `pipelines/map_export_rebuild.md` s.6 |
| D1 list index count | "index count == vertex count" | index count = 3 x triangles, unrelated to vertex count | `formats/models.md` s.1c (marked) |
| G4 md6 /128 | assumption | code path confirmed, rebuild positions identical; calibration still open (MAPF-OI-16) | `formats/models.md` s.2; `pipelines/map_export.md` s.12 |
| G5 scaled normals | silent | matrix keeps the scale unnormalised; normals not corrected | `formats/entitysource.md` s.4b; `pipelines/map_export.md` s.11 |
| G6 mirrored axes | silent | writer does not flip winding; ch8 has 0 such placements | `pipelines/map_export.md` s.11 (open) |
| Light group | not in KB | root `lights`, children `lights_on` / `lights_off` | `pipelines/map_export.md` s.11 |
| Acceptance | none for glb structure | new row | `pipelines/map_export_rebuild.md` acceptance table |

Not touched: `formats/decl_material.md`, `bimage.md`, `virtual_textures.md`, `lights.md` (other agents), `README.md`, `STATUS.md`. G3 (md6 model stem) is only on a fallback that did not run for ch8, so it did not change.

## Remaining unknowns and open work
- The rebuilt glb is not regenerated (writes limited to `glb_compare/` and the KB). Its `strip_to_tris` in `models.py` has the wrong parity. The fix: `(a, c, b) if i % 2 == 0 else (a, b, c)`. After that the 595 primitives should match; not verified.
- Not built in the rebuild, by scope: textures, emission, glass and MASK factors, material extras, `KHR_materials_emissive_strength`.
- Mirrored placements (`det < 0`) in other chapters: not handled by the exporter; no check was run beyond ch8.
- MD6 units remain uncalibrated (MAPF-OI-16).
- Exporter output predates ab6c20a; chapter 8 is not affected, per the user.
