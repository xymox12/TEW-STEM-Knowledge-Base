# Rebuild test: materials and textures from the KB alone (2026-11-17)

## What

- Chapter: `a_planted_seed_will_grow` (ch8). Rebuilt from the KB: 418 materials (`rebuild_test/tex/materials.json`) and 1,241 PNG (`rebuild_test/tex/png/`), mip 1 (`--textures half`).
- Reference: the current exporter's glb and textures (`Command_console/dump/chapters/a_planted_seed_will_grow/`).
- Comparison: `rebuild_test/tex_compare/REPORT.md` (categories, worst textures, verdict). Raw data in the same folder.
- Also scanned all 14 chapter packages for `.bimage` codec mismatches (size rule against `f21`).

## KB-only result

- Counts match the KB: 418 materials (406 VT rect, 8 bimage transmap, 4 placeholder), 15 emissive, 1 KHR emissive strength.
- Materials: name set identical (418 of 418). Slots, alpha modes, cutoffs, doubleSided, metallic, roughness, emissive factor and strength all match the reference.
- Textures: 1,219 of 1,241 PNG are pixel-identical. Includes all 406 `_d`, 406 `_n`, 406 `_s` from the VT path.

## Differences and where they come from

| difference | cause | status |
|---|---|---|
| 406 normal maps nested under `pbrMetallicRoughness` | rebuild code wrote the slot in the wrong place | rebuild defect; KB rule was already correct (`decl_material.md` s.8d). Not fixed (outside allowed write paths) |
| 2 placeholder base colours (grey 0.6) | rebuild guessed the values | KB gap; filled: RGB per keyword rule now in `decl_material.md` s.8c (code gives the reference values) |
| 4 `sd_glass`/`spiderweb`/blood transmaps, alpha 0 vs 255 on about 2 to 20 per cent of pixels | rebuild BC3 alpha table swapped index 6 and 7 | rebuild defect; KB gap; filled: exact table now in `bimage.md` s.11 |
| `or_light_02_ng_e.png` (PSNR 10 dB) | exporter decodes the R8 `_i` map as BC3 | exporter defect; open item MAPF-OI-46 (high) |
| BC3 colour sub-block | exporter uses the BC1 3-colour rule | open item MAPF-OI-47 (med, not tested in ch8) |
| 17 PNG differ by at most 2 levels | 565 colour expansion (exporter rounds, rebuild replicates bits) | noted in `bimage.md` s.11; no open item |

## Codec scan, 14 chapter packages

- 17,493 `.bimage` entries (duplicates across packages counted), 3,657 R8 textures decoded as BC3 with no error, 103 RGBA8 raising. 521 distinct names. List: `registries/_parts/tex__bimage_f21_mismatch.csv`.
- `or_light_02_i_ng` is among them, in 12 of 14 packages.

## Verdict

- Textures: pass for the VT path; one exporter defect found (R8 misdecode). The bimage transmap path passes after the BC3 alpha rule is applied.
- Materials: pass on factors and slots; the rebuilt glTF is not usable as written until the normal-map nesting is fixed.
- Overall: KB rules are enough to reproduce the materials and textures of ch8, except the one exporter defect that the KB now records.

## Gaps filled in the KB

- `formats/bimage.md`: section 11 corrected (R8 is not rejected; it is decoded as BC3 when its size fits); new rules for the BC3 alpha table, BC3 colour sub-block, 565 expansion, size ambiguity (section 3); new section 12 with the 14-package scan and MAPF-OI-46/47.
- `formats/decl_material.md`: `_i` maps confirmed as emission in code (s.2); placeholder RGB values per keyword (s.8c); glass test is name-only (s.8d); emission factor default and strength rule (s.8d); normal slot is top-level (s.8d).
- `formats/virtual_textures.md`: new section 10, pixel check of the VT path for ch8.
- `pipelines/map_export.md`: new section "Materials and textures (rebuild test, 2026-11-17)".
- `registries/open_items.csv`: MAPF-OI-46 (high) and MAPF-OI-47 (med) added; MAPF-OI-43 claim corrected in place. MAPF-OI-45 does not exist in the registry, so the sequence skips it.

## Not done / open

- The rebuild code (`rebuild_test/tex/`) is not fixed: the normal placement and the BC3 alpha table need changes there.
- Foliage cut-out: reference and rebuild both use an opaque transmap with MASK, so `_s_ng` G-channel cut-out is missing in both. Not a rebuild gap relative to the exporter.
- Reference textures folder has 9 PNG not used by the glb; not compared.
- Mip 0 and other chapters not tested.
