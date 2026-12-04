# Rebuild prompt: map materials and textures (.bimage decode, VT rects, PBR mapping, emission)
Depends on: map_01_package_reader; map_02_placements (passed: its decl-grammar rules, step 4, and the used placements; the parser is re-written here); map_03_meshes_and_glb (submesh material names of the used placements; the glb of ch8 is not required)   Run name: map_05_materials_textures_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order (guide = pipelines/map_export_rebuild.md):
1. Guide step 8. Read with: formats/decl_material.md s.8a-8e, s.10, s.3; pipelines/map_export.md s.4.1; formats/virtual_textures.md s.1, s.9, s.10; formats/bimage.md s.1-s.3, s.11, s.12; reference_code/README.md.
2. Guide step 11. Read with: pipelines/map_export.md s.4.2; formats/decl_material.md s.2, s.8d, s.8e; formats/bimage.md s.11, s.12.
3. Guide "Acceptance numbers" rows "Chapter 8 materials and textures" and ".bimage codec scan".

Inputs: chapter 8 package (`a_planted_seed_will_grow`) and all other packages for the global `.bimage` index; `<stock install>\virtualtextures\` (the chapter and common `.vmtr` and `.pages`; file names per virtual_textures.md s.1 and s.9; the common atlas is `common_vmtr.pages`, 3,547,940,032 bytes in the stock install); `EvilWithin.exe` (retail, sha256 prefix `6310988039db`); `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` MAY be used as code for the page decode only (the JPEG-XR page routine is the game's own, run under Unicorn); everything else is new code. The used materials of ch8 come from the submesh material names of the used placements (map_02 and map_03 rules). Python needs numpy, Pillow, unicorn, pefile.
Build:
- Decl lookup for each used material (key: LMB submesh name; MD6 `material` path), VMTR rect lookup, material record (diffusemap, specularmap, bumpmap, wrap, vmtr, has_decl, transmap, surfacetype).
- VT decode at mip 1 (`half`): `_d`, `_n`, `_s` PNG per rect.
- `.bimage` decoder (BC1, BC3, R8, RGBA8 by `f21`) with the mip choice rule; transmap and glass base colour and alpha.
- Placeholder colour and glass/MASK/BLEND classification; PBR slots and the full material extras per rule.
- Emission: classify, global bimage index, `<mat>_e.png`, factor and strength, the nine-key `emission` object.
- A `materials.json` (glTF-material-shaped records with slots, factors, alphaMode, extras) plus the PNG folder. Writing a glb is optional.
- A PNG check: every written PNG is opened and fully decoded.
Outputs (run folder): `textures\*.png`; `materials.json`; `emission.json`; `png_check.json`; `bimage_scan.json` (codec scan of the 14 chapter packages); `counts.json` with keys `ch8_materials`, `ch8_vt_rect`, `ch8_bimage_transmap`, `ch8_placeholder`, `ch8_textured`, `ch8_emissive`, `ch8_emissive_strength`, `ch8_glass_roughness_005`, `ch8_non_opaque`, `ch8_mask`, `ch8_blend`, `ch8_png`, `png_decode_failures`, `scan_entries`, `scan_records`, `scan_r8`, `scan_rgba8`, `scan_decode_errors`; BUILD_LOG.md.
Known traps (guide step in brackets):
- Codec is the word at 0x21 (`f21`: 3 RGBA8, 8 R8, 10 BC1, 11 BC3), NOT 0x1C (that is numLevels; TEX-BUG-01) and NOT the record size: an R8 record of 4-aligned size fits BC3 and decodes as noise (`or_light_02_i_ng`, 59 everywhere; PSNR 10 dB when misread; MAPF-OI-46). Check the record size against the codec and raise on a mismatch. R8 is written as grey RGBA (alpha 255); RGBA8 as `w*h*4` bytes [step 8].
- Mip choice: sort records by width descending; target = top width >> mip (half = mip 1); take the record whose width is closest [step 8].
- BC3 alpha when a0 <= a1: indices 2..5 interpolate by fifths, index 6 = 0 and index 7 = 255 (swapping them gave 0/255 alpha errors on 4 ch8 transmaps) [step 8]. 16 three-bit indices come from bytes 2-7 as a little-endian 48-bit word, pixel 0 first.
- PNG alpha is part of the pixels: BC1 writes **uint8 0/255, never a boolean** — 4-colour mode (`c0 > c1`) 255 on all four entries, 3-colour mode (`c0 <= c1`) 255 on indices 0-2 and **0 on index 3**. A ch9 build passed `idx == 3` straight through (0/1, inverted polarity) and failed 30 PNG on alpha with RGB identical. BC3 applies the **sevenths table when `a0 > a1`** and the **fifths table when `a0 <= a1`**; inverting that branch failed 3 ch9 PNG (max alpha delta 58) [step 8; formats/bimage.md s.11; 2026-11-28 comparer].
- `alphaCutoff` 0.5 is written **only on MASK materials**; OPAQUE and BLEND omit the key (ch9: 30 carry it, 734 do not) [step 8; formats/decl_material.md s.8d; 2026-11-28 comparer].
- BC1 565 expansion `(r*255+15)//31`, `(g*255+31)//63`, `(b*255+15)//31`, interpolated colours rounded to nearest (`np.round`, half to even) — this is the only 565 rule; **do not use bit replication** (the 2026-11-17 rebuild used it and 17 ch8 PNG differed by up to 2 levels; it is struck and superseded in `formats/bimage.md` s.11) [step 8]. The BC3 colour sub-block uses the BC1 rule (no shipped block is affected, MAPF-OI-47 closed).
- VMTR key = material name lowercased with `\` to `/`, NOT the `diffusemap` value; chapter atlas first, then common; first duplicate line wins; data line = 7 integers `x y w h flags timeStamp mtrCheck` plus a quoted name [step 8]. `extras.vmtr.atlas` is the bare stem (`a_planted_seed_will_grow`, `common`), not the `.vmtr` file name or a `_vmtr` suffix [step 8; decl_material.md s.8b].
- VT: page records are found by the LE bytes of `0xCABFED04` (offset >= 0x80, offset % 0x40 == 0, u32 at +4 == 4, x, y, mip at +0x20, +0x22, +0x24); page length at mip m is `120 << m`; crop 4 px borders; mosaic then crop to `ceil(rw/2^m)` x `ceil(rh/2^m)`; diffuse slot 1 YCoCg (`Co = R-128`, `Cg = G-128`, `Y = A`); normal slot 2 `R = A`, `G = 255 - G` (glTF convention), `B` from Z; specular = slot 0 R, grey; missing pages: diffuse 128, normal (128,128,255), spec 128. Run `init_statics` before decoding [steps 8, virtual_textures s.9].
- Normal slot is present when `<safe>_n.png` EXISTS, not when the decl has `bumpmap` (E-OI-11), and it sits at the material's top level, not inside `pbrMetallicRoughness` (a ch8 rebuild nested 406 of 406 wrongly) [step 8].
- MD6 materials: the decl key is the submesh `material` path, not the LWO surface name (E-OI-1: 27 ch9 materials became placeholders) [step 8].
- Transmap is base colour only when the material has no VMTR rect and no diffusemap. Glass test is the lowercase material NAME only: `"glass" in k and "frame" not in k` (never `surfacetype`); glass BLEND with factor `[0.78,0.86,0.9,0.22]` untextured or `[1,1,1,0.45]` textured, roughness 0.05; glass with a transmap and base texture BLEND `[1,1,1,1]`; other transmap materials MASK, cutoff 0.5. Other materials: metallic 0, roughness 0.9, doubleSided true [step 8].
- Placeholder RGB: first rule of PLACEHOLDER_RULES on the tokens of `name + " " + surfacetype` (tokens of <= 3 letters must equal a token; longer ones prefix a token), default (0.6, 0.6, 0.6); the colours are in map_export.md s.4.1; a glass placeholder takes the glass tint [step 8]. A textured material has factor `[1,1,1,1]`.
- Skipped materials have no readable texture: heathaze, leaking, splatter, bloodshader, `textures/common/`, clip, occluder (skip_material is case-insensitive, map_export.md s.5.1) [step 8].
- Emission: classify order (`"probearea"` in the lowercase material name, or a `textures/common/` prefix, skip - the substring is `probearea`, not any `probe`; `lppsky` or `/sky/` skip; `basicadd` source add from `transmap`/`transmissionmap`; `lppbinkpassblend*` screen **read from `blendprogram`** (`stageprogram` is read only for `lppsky`/`environmentadd`; `emissive_tex.py` l.69-70, l.79; 2026-11-27 comparer); `materialmap` ending `_i`/`_i_ng` on the lowercase **material name** (not the `materialmap` path) matching EMISSIVE_NAME and not under `characters/` source i-map; `basicfilter` and `environmentadd` are not emission). Texture via the GLOBAL bimage index (chapter package first, then first in name order; candidates are the exact name, then the `_ng` pair in **both** directions - strip `_ng` if present, otherwise append it - then any basename match; map_export.md s.4.2); RGB only; reject an all-zero texture; factor = decl colour RGB or [1,1,1]; strength = max channel when > 1 and the factor is divided by it; `emissiveFactor` clamped to [0,1]; screens: no texture file, factor `[0.35]*3`, `reuse_base_texture` [step 11].
- Material extras: always present `diffusemap`, `specularmap`, `bumpmap`, `wrap` (float or null), `vmtr` (`{atlas,x,y,w,h}` or null), `has_decl`; `transmap` only without `vmtr`; `transparent` only the two exact strings; `alpha` `"transmap cut-out (MASK)"`; `specularTexture` `{index, texCoord: 0, file}` with `file` the BASENAME; `emission` exactly nine keys, `texture_package` for `screen` = the chapter package name (E-OI-13, step 8, step 11); `decl_color_rgb` is the decl `color` RGB or **null** when absent — never the default `[1,1,1]` (2026-11-27 comparer).
- Written PNGs must decode: a ch9 build wrote a truncated `_n.png` that the glb referenced (E-OI-12) [step 8].
- Texture file names: the glTF side uses `name.replace("/", "__")`; `vt_extract.safe_name` escapes differently (MAPF-OI-44, no effect in ch6 or ch8) [step 8].
- No colour-space conversion anywhere (the sRGB reading is an assumption, MG9) [step 8]. Foliage cut-out from the `_s_ng` G channel is NOT read by the exporter; do not add it [step 8].
- Not in KB: the G27 colour-space reference; the decl lookup order (chapter, then global) for chapters other than ch9 [step 8].
Acceptance (counts.json against):
| number / criterion | expected |
|---|---|
| ch8 materials | 418 = 406 VT rect + 8 bimage transmap + 4 placeholder; 414 textured |
| ch8 emissive / strength above 1 | 15 / 1 |
| ch8 glass roughness 0.05 / non-OPAQUE | 4 / 11 (7 MASK, 4 BLEND) |
| ch8 PNG | 1,241 (1,218 VT: 406 each `_d`, `_n`, `_s`; the rest transmap and emission); all decode |
| ch8 pixels vs exporter | 1,241 of 1,241 identical expected (2026-11-17 run: 1,219; the 22 were the BC3 alpha table 4, R8 `_i` decode 1 (exporter since fixed), 565 expansion 17) |
| VT pages | 0 missing pages in the ch8 rects |
| codec scan, 14 packages | 17,493 entries (94,045 records) decode without error; 3,657 R8 and 103 RGBA8 textures (913 records) equal their payload; ~~521 distinct R8 names~~ → 477 distinct R8-only paths (521 distinct R8+RGBA8 paths; 2026-11-27 comparer, measured); `or_light_02_i_ng` decodes to 59 |
| ch9 (optional, full check in map_06) | 764 materials; 2,232 images; ~~696~~ → **723 VT rects** (2026-11-27 comparer; one per VT material, 696 was pass 1 before E-OI-1 was fixed); 723 normal and 723 specular slots; 7 placeholders; 41 heuristic; 30 emissive |
| worked: `models/envobjects/asylum/ev_button_ng` (2026-11-27 reference glb; [data]) | slots base `models__envobjects__asylum__ev_button_ng_d.png`, normal `_n.png`, spec `_s.png`, emissive `_e.png`; `baseColorFactor [1,1,1,1]`, metallic 0, roughness 0.9, `alphaMode OPAQUE`, `emissiveFactor [1,0.05,0.05]`, `KHR_materials_emissive_strength` 2.0; extras `diffusemap models/envobjects/asylum/ev_button_NG`, `wrap null`, `vmtr {atlas a_planted_seed_will_grow, x 12240, y 7200, w 240, h 480}`, `specularTexture.index 940` |
| worked: `models/envobjects/kakiuchi/kk_glass_1_ng` (same reference) | no base texture; `baseColorFactor [0.78,0.86,0.9,0.22]`, metallic 0, roughness 0.05, `BLEND`; `extras.transparent "glass heuristic (--opaque-glass to disable)"`; `materials.json` keeps `placeholder_rgb [0.6,0.75,0.8]` |
| worked: `materials/glass/sd_glass_00_ng` (same reference) | transmap base `materials__glass__sd_glass_00_ng_d.png`; `baseColorFactor [1,1,1,1]`, roughness 0.05, `BLEND`; `extras.transparent "transmap alpha (BLEND)"`; no normal, spec or emissive slot |
| worked: decoded PNG bytes (same reference, `textures\`) | `models__envobjects__asylum__ev_button_ng_d.png` 120x240 RGB, sha256 `87de945a1cd099ca45beb86a8eb2e75f39410e7f2805838d4d5f7e7537f86986`; `models__envobjects__oda__or_light_02_ng_e.png` 512x512 RGB, sha256 `87b624d0567544628d592861f90797a5c165a0d87458be7cf32883ad129617fc` (R8 value 59 everywhere). PNG bytes can differ with the Pillow version; compare decoded pixels. |

## Comparer
Follow prompts/_comparer_brief.md.
Reference: `python <Command_console>\tew_map_export\scripts\export_chapter.py --game <stock install> --chapter 8 --textures half --out <rebuild_test>\<run>\reference` (pipelines/map_export.md s.2/s.3; `half` = mip 1; ~~`--out` is documented as the batch root, single-chapter use not confirmed~~ → a single chapter writes exactly to `--out` (2026-11-25 confirmation, guide step 1; `export_chapter.py` l.482-483)). Compare `materials.json`, `textures\*.png`, `textures\emission.json` and the glb materials from `gltf\<package>.glb`. For the codec scan run the exporter's `bimage.py` decoder over the 14 packages: `bimage.parse` (or the same record walk on an in-memory payload), `bimage.block_codec` and `bimage.decode_record`, with `tango_extract.Package.payload` for package entries (module entry points read 2026-11-27). The reference folder holds 9 PNG the glb does not use: ignore them.
Pass criteria:
| area | criterion |
|---|---|
| material set (names) | 418 of 418 equal |
| slots, alphaMode, cutoff, doubleSided, metallic, roughness, emissive factor and strength, extensions | exact |
| base colour factor (placeholders) | exact (0.6 grey default; rule colours) |
| normal slot location | top level (a nested slot is a FAIL) |
| material extras | same keys and values |
| PNG set and sizes | equal; the 9 unused reference PNG ignored |
| pixels, VT `_d` `_n` `_s` | identical |
| pixels, transmap and emission | identical; a difference of at most 2 levels is a FAIL unless the 565 expansion rule was not followed (then it is a KB gap to log) |
| codec scan | all 17,493 entries decode; R8 and RGBA8 equal the payload |
| PNG decode check | 0 failures |
For each difference decide: rebuild wrong against the KB, KB silent, or tool bug (open_items.csv).

## History
| date | verdict | note |
|---|---|---|
| 2026-11-17 | VT path pass (1,218 of 1,218 PNG identical); 1,219 of 1,241 PNG identical; materials pass on factors and slots except the nested normal slot (rebuild defect); gaps filled (placeholder RGB, BC3 alpha table, glass name test, emission factor, normal slot); MAPF-OI-46 and MAPF-OI-47 found | history/notes/rebuild_test_textures_2026-11-17.md |
| 2026-11-18 | E2E chapter 9: 696 VT rects, 1,383 textures identical, 45 within 1 LSB (pass 1); all 2,232 images pass in pass 3 (2,186 identical, 46 within 1 LSB); MD6 decl key (E-OI-1), normal slot (E-OI-11), truncated PNG (E-OI-12), material extras (E-OI-13) fixed across passes 2 and 3; one value (`texture_package` of the screen material) open after pass 3 | history/notes/rebuild_test_e2e_map_ch9_2026-11-18.md, ..._pass2_..., ..._pass3_... |
| 2026-11-27 | all criteria PASS against a fresh `--textures half` reference (418/418 names and fields, 1,241/1,241 PNG pixel-identical, 0 scan errors); gaps closed (glass placeholder layering, EMISSIVE_NAME on the material name, `emission.json` `texture_name`, `--out` single chapter, 477/521 distinct names); four worked values added; no tool bug | history/notes/rebuild_test_map_05_materials_textures_2026-11-27.md |
