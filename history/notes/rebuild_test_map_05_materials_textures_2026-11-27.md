# Rebuild test: map_05_materials_textures_2026-11-27 (Comparer)

Builder run: `<WORK_DIR>/rebuild_test\map_05_materials_textures_2026-11-27` (KB-only ch8 materials and textures, 418 used materials, 1,241 PNG, `counts.json` all acceptance numbers met).
Reference: a **fresh** export from the stock install, `python ...\tew_map_export\scripts\export_chapter.py --game <OLD_GAME_ROOT> --chapter 8 --textures half --out ...\map_05_materials_textures_2026-11-27\reference` (133.3 s, 11/11 steps OK, `--textures half` = mip 1). The reference `textures\` has 1,250 PNG (1,235 from the VT + transmap steps and 15 `emission` `_e.png`); the glb uses 1,241 and the other 9 are ignored as the prompt says. The earlier `--textures off` references in other runs were not reused. Comparer scripts and raw reports: `comparer/compare_materials.py`, `compare_images.py`, `scan_codecs.py` and the matching `*_report.json` in the run folder. Same Python 3.13.17 venv for the reference and the comparisons.

## Pass criteria

| area | criterion | result | first difference / evidence |
|---|---|---|---|
| material set (names) | 418 of 418 equal | **PASS** | ref glb 418 (`duplicates_ref 0`), builder 418, `only_ref`/`only_builder` empty |
| slots, alphaMode, cutoff, doubleSided, metallic, roughness, emissive factor and strength, extensions | exact | **PASS** | 0 field diffs over 418; 0 slot diffs; `extensionsUsed` on the ref glb = `KHR_lights_punctual` + `KHR_materials_emissive_strength` (the builder writes no glb, so only its single material extension is present) |
| base colour factor (placeholders) | exact | **PASS** | all 4 placeholders; `kk_glass_1_ng` `[0.78,0.86,0.9,0.22]`, concrete/metal rules exact |
| normal slot location | top level | **PASS** | 406 top-level normal slots on both, 0 nested on either side |
| material extras | same keys and values | **PASS** | 0 extras diffs over 418, including all `specularTexture` `index`/`file` values (0 index diffs) and the nine-key `emission` objects |
| PNG set and sizes | equal; 9 unused ignored | **PASS** | builder 1,241 files, glb 1,241 images, 0 missing, 0 builder-only, 0 size mismatches; the 9 ignored files are the leaking/paint/clip/common-clock/bloodshader PNGs |
| pixels, VT `_d` `_n` `_s` | identical | **PASS** | 406/406 each, max abs 0 |
| pixels, transmap and emission | identical (2-level tolerance) | **PASS** | 8/8 transmap `_d` and 15/15 `_e` identical, 0 pixels above 2 levels |
| codec scan | all 17,493 entries decode; R8 and RGBA8 equal payload | **PASS** | exporter `bimage.block_codec`/`decode_record` over `tango_extract.Package` payloads: 17,493 entries, 94,045 records, 0 decode errors; 3,657 R8 and 913 RGBA8 records byte-equal to the payload; `or_light_02_i_ng` = 59; 477 distinct R8-only paths, 521 distinct R8+RGBA8 paths |
| PNG decode check | 0 failures | **PASS** | the comparer opened and fully decoded all 1,241 reference and builder PNGs; builder `png_check.json` also 0 |

## Differences examined that are not criterion failures

- The reference `materials.json` has 438 records; the builder has the 418 **used** materials only (the prompt's Build step is "for each used material"). On the 418 common names the source fields (`diffusemap`, `specularmap`, `bumpmap`, `wrap`, `vmtr`, `has_decl`, placeholder colours) match. The raw-schema differences are expected: the reference stores `surfacetype`/`color` that the builder keeps only as glTF shaping inputs, and it keeps a decl `transmap` even when a `vmtr` rect exists while the builder nulls it per the glb-extras rule. TOLERATED — the glb extras, which the criterion checks, are identical.
- `emission.json`: same 15 names and all reference-defined fields equal except `texture_name` on all 15 rows — the reference stores the package entry name (`generated/textures/...bimage`), the builder the short decl key. Metadata only (not copied into glb extras); fixed in the KB, see below.
- The builder has no glb (optional) and its `extensionsUsed` therefore lists only the material extension; the reference glb lists lights as well.

## Gaps found and where filled

Every GUESS/CONFLICT in the builder's BUILD_LOG was checked against the reference or the exporter code; even the output-passing ones were closed in the KB.

| gap (builder trigger) | home and fix |
|---|---|
| CONFLICT 1: glass placeholder RGB s.8c vs glass tint s.8d | `formats/decl_material.md` s.8c — the two are different layers: `materials.json` `placeholder_rgb` stays `[0.6,0.75,0.8]`; glTF `baseColorFactor` uses `[0.78,0.86,0.9,0.22]` (measured in both reference files) |
| CONFLICT 2 / acceptance wording: "521 distinct R8 names" | `formats/bimage.md` s.12, guide acceptance table and the map_05 prompt — 521 is the combined R8+RGBA8 count, only 477 are R8-only; marked as a correction in place |
| GUESS 5: which name EMISSIVE_NAME tests | `pipelines/map_export.md` s.4.2, `formats/decl_material.md` s.2, map_05 prompt — the lowercase **material name** (`emissive_tex.py` l.72/l.82), not the `materialmap` path |
| GUESS 3: `emission.json` schema, `texture_name` | `formats/decl_material.md` s.8e and guide step 11 — `texture_name` is the stored package entry name; transmap/emission PNG names use `replace("/", "__")`; the builder's short-key value was the only emission.json difference |
| GUESS 2: rebuild `materials.json` layout | reported in this note as tolerated; the glb-material comparison is the criterion, so no schema rule was invented |
| GUESS 4 (transmap/emission mip) | already answered by `map_export.md` s.4.2 ("same mip rule as section 4.1") and guide step 8 ("half-res = mip 1"); no change needed |
| GUESS 6 (texture index order), GUESS 7 (PNG naming) | already in `decl_material.md` s.8e and `map_export.md` s.6; s.8e now also points at the transmap/emission writer names |
| GUESS 1 (tangoresource sections not in the prompt's read list) | guide step 8 now points at the step 1-3 package reader (`tangoresource.md` s.1-s.4/s.8) |
| `--out` "single-chapter use not confirmed" | stale in map_02/05/06 prompts; a single chapter writes exactly to `--out` (guide step 1, `map_export.md` s.2, `export_chapter.py` l.482-483); marked in place in all three |
| Comparer aid: bimage module entry points | map_05 prompt now names `bimage.parse`/`block_codec`/`decode_record` and `tango_extract.Package.payload` |
| Future self-check | four ch8 worked values (one emissive material with all four slots and factors, two glass materials, and two decoded PNG sizes/sha256) added to the map_05 prompt acceptance table |

## Tool bugs / open items

No new tool bug. The R8 `f21` defect (MAPF-OI-46) was already fixed in the exporter, and the 2026-11-27 run decodes R8 correctly. `registries/open_items.csv` is unchanged at 223 rows (36 high, 135 med, 52 low; 55 closed), so `README.md` and `STATUS.md` row counts are unchanged.

## Cold build

**Another cold build is needed**: the glass/tint layering, EMISSIVE_NAME name target, `emission.json` `texture_name`, the package-reader pointer and the corrected scan wording were filled from this comparison, and the new worked values are untested by a builder. The builder's own output already passes every criterion, so the next pass is to confirm the clarified rules, not to repair a failure.
