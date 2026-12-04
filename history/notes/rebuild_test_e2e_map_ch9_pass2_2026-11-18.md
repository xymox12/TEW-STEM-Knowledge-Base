# E2E test A pass 2, chapter 9 (the_cruelest_intentions), KB-only cold build vs reference (2026-11-18)

Rebuilt glb: `map_ch9_pass2/the_cruelest_intentions.glb` (KB-only build, six corrected parts from the current KB text; BUILD_LOG in the same folder). Reference: `Command_console/dump/chapters/the_cruelest_intentions/gltf/the_cruelest_intentions.glb`.
Comparison scripts and raw results in `map_ch9_pass2/compare/`: `glbr.py` (reader), `struct_cmp.py` (counts, node pairing, matrices, instancing, mesh data; `results_struct.json`), `mat_light_cmp.py` (materials and lights; `results_mat_light.json`), `pix_cmp.py` (decoded pixels for all 2,232 reference images; `pix_part_*.json`, `results_pix.json`).
The first comparison's scripts were not in `map_ch9/compare/` (only REPORT.md and cache JSON), so the comparison was rewritten for this pass.

## Verdict: FAIL

| category | result | numbers | criterion | cause |
|---|---|---|---|---|
| counts: nodes, meshes, primitives, materials, accessors, lights | PASS | 5,443 / 729 / 1,591 / 764 / 6,367 / 482 | equal | |
| counts: images and textures | FAIL | 2,217 vs 2,232 (15) | equal | E-OI-11 (normal slot rule) |
| node tree: names and parents (paired by identity) | PASS, with tolerated naming | 5,442 of 5,443 names equal; parent names equal on all paired nodes | equal | foliage node name (tolerated, E-OI-16) |
| node world matrices (1e-5) | FAIL | 5,440 of 5,443 within 1e-5; 3 off by 9.0 | 1e-5 | E-OI-15 (sky-dome scale 10 missing) |
| mesh data: POSITION, NORMAL, TEXCOORD_0, indices | PASS | 1,591 of 1,591 primitives; max abs 5.96e-8 (NORMAL) | 1e-5 | |
| instancing: count, translation, rotation, scale | PASS | 10,980 instances; T 0, R 6e-8, S 1.2e-7; scale 1.8 on all | 1e-5 | |
| materials: base slots, factors, alpha, doubleSided, emissive factor and texture | PASS | 757 base, 30 emissive, 30 MASK, 8 BLEND; factors within 1e-5 | equal | |
| materials: normal slot | FAIL | 723 reference, 708 rebuild | equal | E-OI-11 |
| materials: extensions | PASS | none used; extensionsUsed equal | equal | |
| materials: extras | FAIL | `wrap` absent 764; `transparent` 8 vs 1; `emission` shape (9 vs 2 keys) and absent on 1; `specularTexture.file` prefix 723; specularTexture index 720 | key set and values equal | E-OI-13 |
| images: decoded pixels (2,232 reference images) | FAIL | 2,185 identical; 46 at most 1 LSB (min PSNR 66.39 dB); 1 truncated | identical or PSNR >= 50 dB | 46 pass; truncated file E-OI-12 |
| images by suffix (reference files) | FAIL on 1 file | `_s` 723 identical; `_n` 722 identical and 1 truncated; `_d` 729 identical and 28 at most 1 LSB; `_e` 11 identical and 18 at most 1 LSB | as above | E-OI-12 |
| lights: type, colour, intensity, range, spot cones, parent, lightAxis | PASS | 482; 0 flags at 1e-5 (cones 66, range 479) | 1e-5 | |
| lights: light object extras | FAIL | absent on 482 (reference 30 keys; `parent_prop` on 7) | equal | E-OI-14 |
| lights: node extras | FAIL | rebuild 7 keys, reference 30; `startOff` differs on 10; `decay` and `falloffExp` differ on 7 moveable | equal | E-OI-14 |

## Tolerated differences (listed, not counted as failures)
- Node index order: the light and group nodes sit at other indices (same 5,443 pairs; pairing by identity).
- Foliage node name `foliage:bg0516.md6mesh` (reference) against `foliage_instances_bg0516.bmd6model` (rebuild).
- Mesh names: hash suffix and `.bmodel` or `.bmd6model`; equal after removing the hash and mapping the extension.
- Image URI prefix `../textures/` (reference, relative to `gltf/`) against `textures/` (rebuild, relative to the glb).
- Extras key order (JSON objects are unordered).
- One-LSB texture differences on 46 images (PSNR at least 66.4 dB).

## Open points from pass 2, answered from code

1. **Images 2,217 vs 2,232.** The 15 extra reference images are `_n` files for 15 materials that have no `bumpmap` in their decl. The reference writes `normalTexture` whenever `<safe>_n.png` exists (`find_tex`, `tew_gltf_export.py` l.320-327, 378-383). Agreement on 764 of 764 materials. The rebuild keyed the slot on `bumpmap` and so wrote 708. All 15 images are pixel-identical in the rebuild's `textures/`. KB: formats/decl_material.md s.8d and new s.8e.
2. **Light extras keys.** Now in formats/lights.md s.8 "Extras": the 30 keys from `tew_lights._raw_extras`, plus `parent_prop` on moveable lights. The light object and the node carry the same dict.
3. **`wrap` value.** `as_float` of the decl's `wrap` parameter (`build_materials.py` l.241, 256): float when present (195 materials have 1.0), null otherwise (569). The key is always written. KB: decl_material s.8e.
4. **Moveable light lightCenter.** `[0,0,0]` with `light_center_applied` true (`pkg_lights.py` moveable block l.177-211: `center_offset_render` zero). Position is origin only, which the rebuild matches. KB: lights s.8.
5. **Other mismatches.** `transparent` (exact strings, decl_material s.8e), `emission` (nine keys, same), `startOff` and `off_reason` on parked lights (lights s.8), moveable `falloffExp` from lightInfo `falloff` (1.3; lights s.8, the rule already existed and the rebuild does not apply it).

## Remaining gaps
- **Documentation (now fixed in the KB):** normal-slot rule, `wrap`, `transparent` strings, emission shape, specular file basename, light extras keys, parked `startOff`, moveable falloff and lightCenter.
- **Code (KB cannot describe it):** the truncated PNG `models__envobjects__mansion__ye_m_exterior_02_ng_n.png` (E-OI-12): the writer must verify output. The glb is otherwise unaffected in structure.
- **Open, needs a code check:** sky-dome scale on three nodes (E-OI-15). The reference resolves the entityDef through the chapter package only (`build_placements.py` l.176-191); the KB does not say which decl the three use.

## Files changed in the KB
- formats/decl_material.md (s.8d normal row; new s.8e)
- formats/lights.md (s.8 extras, parked, moveable; s.9 corrected)
- pipelines/map_export.md (s.4.1 and 4.2 pointers)
- pipelines/map_export_rebuild.md (pass 2 block, E-OI-10 marked)
- history/notes/rebuild_test_e2e_map_ch9_pass2_2026-11-18.md (this note)
