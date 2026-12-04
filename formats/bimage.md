# .bimage texture format

Summary:
- A `.bimage` is a 46-byte (`0x2e`) header, then one 20-byte record per mip (per face for a cubemap), each followed by its payload. [static, data]
- The codec is the big-endian word at `0x21` (`f21`): 3 = RGBA8, 8 = R8, 10 = BC1, 11 = BC3. Every one of the 27,018 package entries fits this rule with no size conflicts. [data; bimage_format.md s.1-3; commit 7b4a397]
- ~~`0x1c` is a format code, and the codec histogram over it looked random~~ → `0x1c` is `numLevels`; the old histogram was counting mip counts (2026-11-17, bimage_format.md s.1, commit 7b4a397).
- ~~The exporter picks the codec by record size only (not `f21`), so an R8 map whose size equals BC3 (width and height multiples of 4) is decoded as BC3 with no error: 3,657 R8 textures across the 14 chapter packages (MAPF-OI-46; section 12; rebuild_test_textures_2026-11-17).~~ → the exporters now choose the codec from `f21` and check the record size against it (map `c81e2c0`, character `480d677`, 2026-11-18, MAPF-OI-46 verified in output; section 12) (2026-11-24, review).
- The engine loader trusts the header and each record's `dataSize`. It rejects only a wrong magic, a failed read, a width or height above 4096 and a truncated record table. [static]
- The writer (`tew_texture_import/scripts/bimage_writer.py`) rebuilds 20/20 shipped headers byte-identically and round-trips images at a mean 55.04 dB PSNR. [data; commit 7b4a397]
- No header field carries colour space or role. No sRGB GPU format exists in the loader's format switch. [static]

Evidence tags: `[static]` = read from `EvilWithin.exe` (retail build sha256 `6310988039db...14db`, 39,395,328 B); `[data]` = checked across shipped files; `[assumption]` = not proven. The source docs use "verified" for `[data]`.

## 1. Header (46 bytes, all multi-byte fields big-endian)

| offset | size | name | values seen (27,018 entries) | meaning | evidence |
|---:|---:|---|---|---|---|
| `0x00` | 4 | `sourceFileTime` | `0x53e294ef`, `0x545c0f22`, `0x54c2d152`, `0x54f0e93c`, ... (Unix time 2014-08-06 to 2015-02-27) | source timestamp; written by the writer, read and stored by the loader, never compared on this path | [static] [data] |
| `0x04` | 4 | magic word | `0x094D4942` (version byte `9`, then `MIB`) | the loader compares the whole 32-bit word | [static] [data] |
| `0x08` | 4 | reserved | `0` in every entry | unused by reader and writer | [data] |
| `0x0c` | 4 | `textureType` | `0` = 2D (26,544), `2` = cubemap (474) | selects the record count: 2D reads `numLevels`, cubemap reads `6 * numLevels`; `1` (3D) is handled by the loader but absent from the census | [static] [data] |
| `0x10` | 4 | `width` | 4 ... 4096 | top-mip width; loader uses the low 16 bits | [static] [data] |
| `0x14` | 4 | `height` | 4 ... 4096 | top-mip height; loader uses the low 16 bits | [static] [data] |
| `0x18` | 4 | `depth` | `0` for all 2D and cube entries | slice count; multiplies the record count only when `textureType == 1` | [static] [data] |
| `0x1c` | 4 | `numLevels` | 1 ... 11 | mip count (per face for a cube) | [static] [data] |
| `0x20` | 1 | `b20` | `0` (26,565), `1` (453) | `1` occurs only on cubemaps (453 of 474); the 2D load path never reads it | [data]; unused [static] |
| `0x21` | 4 | `f21` (format) | `3`, `8`, `10`, `11` | codec selector (section 3) | [static] [data] |
| `0x25` | 4 | `f25` (filter) | `0`, `1`, `4`, `5` | sampler filter enum (`DetermineSamplerStateFromOpts`); `5` is the character-map default, `1` the R8 material-map default, `4` the detail normals | [static] [data] |
| `0x29` | 4 | `f29` (repeat) | `0`, `1`, `4` | sampler wrap; `0` = repeat (most maps), `1` = clamp (UI, light, env), `4` = a special clamp | [static] [data] |
| `0x2d` | 1 | reserved | `0` in 55 sampled headers | unused | [assumption] |
| `0x2e` | 20 x N | records | section 2 | mip / face table, then payloads | [static] [data] |

### Corrections to the earlier field table (target_survey.md s.2)

- ~~`0x00` stamp (build/source hash), four variants per texture~~ → `sourceFileTime`, a Unix source timestamp; not a hash, not compared (2026-11-17, bimage_format.md s.5).
- ~~`0x08` `flags_u64`~~ → 4-byte reserved field, 0 (2026-11-17, bimage_format.md s.2).
- ~~`0x1c` format code 1-11, does not select the codec~~ → `numLevels` (2026-11-17, bimage_format.md s.1).
- ~~`0x20` `b20` is 0 for the two loose files and 1 for package textures~~ → `b20` is 1 only on cubemaps (2026-11-17, bimage_format.md s.2; the loose-file comparison in target_survey was of two files only).
- The earlier note that `0x21` "is left to loader analysis" is resolved: `f21` is the codec (section 3).

## 2. Mip / face records (20 bytes each)

| offset | size | name | meaning |
|---:|---:|---|---|
| `+0x00` | 4 | `level` | mip index, 0 = top |
| `+0x04` | 4 | `destZ` | face index for a cube, else 0 |
| `+0x08` | 4 | `width` | mip width in texels |
| `+0x0c` | 4 | `height` | mip height in texels |
| `+0x10` | 4 | `dataSize` | payload bytes; the loader allocates and reads from this value and does not recompute it [static] |
| `+0x14` | `dataSize` | data | BC1, BC3, R8 or RGBA8 payload |

Required `dataSize`: BC1 `ceil(w/4)*ceil(h/4)*8`; BC3 the same times 16; R8 `w*h`; RGBA8 `w*h*4`. Sub-4 mips and non-multiple-of-4 sizes use the 4x4 padding. [data; bimage_format.md s.2]

## 3. Codecs and counts (`f21`)

| `f21` | payload | bytes / 4x4 block | D3D format (`FUN_1401f0c40`) | entries | example |
|---:|---|---:|---|---:|---|
| 3 | RGBA8 | - (4 B/px) | 28 `R8G8B8A8_UNORM` | 151 | `textures/clut/default.bimage` |
| 8 | R8 | - (1 B/px) | 61 `R8_UNORM` | 5,266 | `pl0000_clothes_i_ng.bimage` |
| 10 | BC1 | 8 | 71 `BC1_UNORM` | 11,027 | `pl0000_head_p_ng`, `pl0010_hair_s_ng` |
| 11 | BC3 | 16 | 77 `BC3_UNORM` | 10,574 | `pl0010_hair_c_ng`, `pl0000_head_s_ng` |

- `f21` 4 and 9 are accepted by the switch (4 -> 28, 9 -> 61) but no shipped asset uses them. The writer does not need them. [static]
- Exporter rule for any other `f21` (2026-11-25, cold-read resolver) [code, `bimage.py` `parse` l.76-107, `block_codec` l.55-61, `decode_record` l.64-70]: a value outside {3, 8, 10, 11} (including 4 and 9) gives a `warnings.warn` and no codec; each record then takes its codec from the size alone (`size_codec`: BC1 when `size == 8*blocks`, BC3 when `size == 16*blocks`); a record that matches neither raises `ValueError`. A known `f21` whose record size differs from `expected_size` also raises `ValueError` (not a silent fallback). Record scan stops at the first record with `face > 5`, `w == 0`, `w > 8192` or a payload running past the file.
- The 8 vs 16 byte ambiguity at 1 B/px vs 16 B/block (both 1,048,576 B at 1024^2) is resolved by `f21`. [data]
- Format-code census: 3,648 names, 7,922 distinct payloads. Every historical "format code" occurs with both 8 and 16 B/block (target_survey.md s.5.3). That table is kept only for traceability.
- Alpha: BC1 gives 1-bit alpha or opaque; BC3 gives 8-bit alpha; R8 and RGBA8 have none of their own. [data]
- Palette rounding (2026-11-18, pass 3 phase B; [code `tew_map_export/scripts/bimage.py` `decode_bc1` l.114-135, `decode_bc3` l.137-157]): the palette is built in float and each texel is rounded once with `np.round` (half to even). "Rounded to nearest" elsewhere in this file means exactly this `np.round` (ties to even; ties occur in the float palette, e.g. `(e0+e1)/2` on odd sums) (2026-11-25, cold-read resolver). The 565 endpoints expand as `(r*255+15)//31`, `(g*255+31)//63`, `(b*255+15)//31`. BC1 four-colour: c2 = (2*c0 + c1)/3, c3 = (c0 + 2*c1)/3. BC1 three-colour (c0 <= c1): c2 = (c0 + c1)/2, c3 = transparent black. BC3 alpha, a0 > a1: `((7-i)*a0 + i*a1)/7` for i = 1..6; a0 <= a1: `((5-i)*a0 + i*a1)/5` for i = 1..4, then 0 and 255. Integer midpoints (`(a+b+1)//3`, `(a+b)//2`) are wrong by 1 on the blocks that use them: the pass-3 decode of hair `_s` (BC1, spec mode R) differed on 89 texels from the exporter; with the float rule, 0 texels differ (`history/notes/rebuild_test_e2e_char_pl0000_pass3_2026-11-18.md`). [data]
- Size ambiguity: a 4-aligned R8 payload (`w*h` bytes) is exactly the size of a BC3 payload (`16 * blocks` = `w*h` when w and h are multiples of 4). A reader that uses size alone cannot tell them apart; only `f21` can. [data; code arithmetic]

## 4. Role to codec (census, decl key + `f21`)

| decl key | codec(s) (count) | `f21` | `f25` | `f29` | levels | note |
|---|---|---|---|---|---|---|
| `materialmap` | R8 (5,266), BC1 (19) | 8 / 10 | 1 / 5 | 0 | 1 | `_i` map, 1 B/px, no mips |
| `ssssscattermask` | BC1 (3,406), BC3 (25) | 10 / 11 | 5 | 0 | 1-11 | mask |
| `translucencymask` | BC1 | 10 | 5 | 0 | 9-10 | mask |
| `transmap` | BC1 (2,018), BC3 (743) | 10 / 11 | 5 | 0 | 1-11 | BC3 when alpha is real |
| `diffusemap` | BC1 (900), BC3 (209) | 10 / 11 | 5 | 0 | 1-11 | opaque -> BC1, cut-out -> BC3 |
| `bumpmap` | BC1 (119), BC3 (48) | 10 / 11 | 5 | 0 | 1-11 | plain RGB normal, alpha unused |
| `specularmap` | BC1 (350), BC3 (40) | 10 / 11 | 5 | 0 | 1-11 | usually BC1 |
| `powermap` | BC1 (90), BC3 (12) | 10 / 11 | 5 | 0 | 1-11 | usually BC1 |
| `powermapfullres` | BC1 (1,955), BC3 (87) | 10 / 11 | 5 | 0 | 1-11 | usually BC1 |
| `diffusemap2` | BC1 (23) | 10 | 5 | 0 | 1-9 | second colour map |
| `bumpmap2` | BC1 (9) | 10 | 5 | 0 | 1-9 | second normal |
| `sparebumpmap` | BC1 (600), BC3 (264) | 10 / 11 | 5 | 0 | 1-11 | detail normal |
| `spare1map` | BC1 (137), BC3 (25) | 10 / 11 | 5 / 0 | 0 | 1-9 | 256^2 spare map |
| `lightprojectmap` / `lightfalloffmap` | BC1 (51/31), RGBA8 (19), BC3 (1) | 10 / 3 / 11 | 5 | 0 / 4 | 1-6 | light cookies |

Name suffixes are a weak signal (`_ng` covers all four codecs; `_px` is always BC1; `_i` is R8). Use the decl key plus `f21`, never the suffix. [data]

## 5. Mip layout

- Power-of-two top sizes use the full chain down to 4x4: 2048^2 -> 10 levels, 1024^2 -> 9, 512^2 -> 8. [data]
- Non-power-of-two shipped plain files (UI cards, 150^2, 19x33 ...) all have one level. The engine's source rule (`FUN_14022b430`) gives one level for NPOT, and halves otherwise, but for `f21` 10/11 it stops before a level whose width or height is not a multiple of 4. [static]
- The loader itself accepts any mip count, so a full chain for 1920 or 3840 is legal. No 1920 or 3840 plain file is shipped, so this is untested in game. [static, assumption]
- Mip filter (`FUN_1401f04c0`): 2x2 average of all four bytes in 8-bit space, no gamma. [static]
- Mip test against shipped mips (PSNR dB, mip 0 to 1): box beat gamma 2.2 and Lanczos on every texture tested.

| texture | box | gamma 2.2 | Lanczos |
|---|---:|---:|---:|
| `pl0010_hair_c_ng` | 40.32 | 38.64 | 31.21 |
| `pl0010_hair_n_ng` | 37.40 | 37.07 | 36.77 |
| `pl0000_head_s_ng` | 39.66 | 38.43 | 32.06 |
| `pl0000_head_p_ng` | 39.40 | 38.60 | 36.60 |
| `pl0000_clothes_sss_mask_ng` | 43.78 | 42.15 | 42.79 |

Writer default: power-of-two to 4x4; 1920 chains to 60^2 (6 levels); 3840 chains to 60^2 (7 levels). `--mips engine` gives the one-level NPOT rule; `--mips full` goes to 1x1. [data; bimage_assets.md]

## 6. Cubemaps

- `textureType` 2, `numLevels` mips per face, six faces, so 6 x `numLevels` records. `destZ` = face index. [static, data]
- 474 cubemap entries; `b20` is 1 on 453 of them. [data]
- Round trip of cubemap `env/default_px` top mip: 45.31 dB; cubemap header and records byte-identical in the 20/20 header test. [data]

## 7. Colour convention

- No colour-space field. The loader's switch only selects linear UNORM formats, and the mip filter has no transfer function. [static]
- Diffuse, `diffusemap2` and colour `transmap`: store the source sRGB bytes as they are, BC1 or BC3, box mips. This matches the game's own path. [data]
- Normal, specular, power, mask and material maps: store the channel values as they are. [data]
- Shipped plain normals are plain RGB tangent space (full-range red, constant 255 alpha), not DXT5nm. Examples: `pl0010_hair_n_ng` (BC3), `pl00_hair_n_ng` (BC1). [data]
- Raw game data is DirectX (green = Y down). The character export writes OpenGL (green up) by flipping G. The writer must know which convention the source uses (`gl` or `dx`). [data; tew_character_export docs cited in source]

## 8. Loader (static, EvilWithin.exe)

Ghidra names carry VA values (image base `0x140000000`). The source doc calls these RVAs; the names look like VAs, so the VA is given here. Open item TEX-OI-07.

| name | role |
|---|---|
| `FUN_1401c6a70` | `idBinaryImage::LoadFromGeneratedFile`: reads header, checks magic, reads records |
| `FUN_1401c7450` | matching writer (emits magic, header, records) |
| `FUN_1401c6f20` | open and load wrapper used by the image path |
| `FUN_14022b830` | image load: tries resource path, then `<name>_streamed.bimage`, then source image; rejects width or height above 4096 |
| `FUN_14022b640` | copies the 29 header dwords into the `idImage` options |
| `FUN_1401f06d0` / `FUN_1401f1470` | allocate D3D texture / upload one record |
| `FUN_1401f0c40` | `D3DFMT_FromOpts` (`f21` switch) |
| `FUN_1401f0de0` | `DetermineSamplerStateFromOpts` (`f25`, `f29`) |
| `FUN_14022b430` | source-side mip-count rule |
| `FUN_1401f04c0` | mip filter |
| `FUN_1401c56d0` | source image to binary image (normal, YCoCg and channel packing, box mips; no sRGB) |

Rejections: wrong magic ("has out of date magic"); open or read failure; width or height above 4096; truncated record table. Not rejected: stamp, mip count, NPOT size, zero `b20`, colour convention. [static]

Stamp: the loader reads `sourceFileTime` and never compares it. A loose file with any stamp loads on this path. The writer uses 0 for generated files; copying the source timestamp also works. [static]

Doom 3 BFG comparison: BFG's `LoadFromGeneratedFile` compares `sourceFileTime` with the source timestamp and TEW's reader does not (`tew_texture_import/docs/bimage_format.md` s.5, a static reference not re-checked against BFG source here) [assumption].

## 9. Writer and round-trip validation

Writer: `tew_texture_import/scripts/bimage_writer.py` (`--in`, `--out`, `--role`, `--mips auto|engine|full`, `--inspect`). BC1 and BC3 encoding with etcpak (8 and 16 B per block). Header built from fields, not copied from a donor. Full usage: `tew_texture_import/docs/bimage_assets.md`.

| test | result |
|---|---|
| header round trip, 20 shipped textures (BC1, BC3, R8, RGBA8, cube, NPOT, 1-mip, full chains) | 20/20 byte-identical, including the cubemap and R8 map; the stamp was copied for this test (`tew_texture_import/docs/bimage_assets.md` l.134) |
| image round trip (decode, re-encode, decode) | mean PSNR 55.04 dB; minimum 28.18 dB on `pl0010_face_m` mip 3 (32x32 mask, BC1 endpoint noise); BC3 normals 33-35 dB on top mips; R8 and RGBA8 lossless (99 dB sentinel) |
| magenta test file vs writer-built BC3 equivalent | all 16 header fields and every record field match (`inspect_magenta.txt` vs `inspect_writer.txt`) |

Worst-case diff: `<work>/bimage/validation/worst_diff.png`. Work folder is `dump\texture_import\` (git-ignored).

These are offline results. No writer-built file has been loaded in game except through the clothes loose-file test (see `pipelines/texture_import.md` and `experiments/texture_import_tests.md`).

## 10. Open points and assumptions

- `f21` 4 and 9, and header byte `0x2d`: unused by shipped assets. [assumption]
- NPOT (1920, 3840) full chains are accepted by the loader but untested in game. [assumption]
- `b20` meaning: observed only on cubemaps; the loader ignores it on the 2D path. [data, static]
- N2/N3 and power channel assignments belong to the VT side, not to this format (see `formats/virtual_textures.md`).

## Sources

- `$CC/tew_texture_import/docs/bimage_format.md` (checkpoint 2; supersedes target_survey.md on header fields)
- `$CC/tew_texture_import/docs/bimage_assets.md` (writer, validation, clothes assets)
- `$CC/tew_texture_import/docs/target_survey.md` (stage 1 header table, format-code histogram, texture census; partly superseded)
- `$CC/tew_texture_import/README.md`
- `$KB/history/claude_project/texture_import_bimage_checkpoint1.md`, `texture_import_bimage_checkpoint2.md`, `texture_import_bimage_format_prompt.md`
- Commit 7b4a397 (Stage 2) in `$CC/tew_texture_import`

## 11. Exporter decode path (2026-11-17)

Source: `tew_map_export/scripts/bimage.py`, `transmap_tex.py`, `emissive_tex.py`. [code]

- Parse (`bimage.parse` l.59-75): width, height, ~~format (0x1c)~~ → `numLevels` (0x1c; not a format code, see the summary), `f21` (0x21, the codec since c81e2c0), `f25`, `f29` are BE; records start at 0x2E,
  each 20 bytes BE `(mip, face, w, h, size)` followed by `size` bytes. [code]
- ~~**Codec in the exporter is chosen by record size, not by `f21`**: `block_codec` (l.43-46) gives BC1 when `size == 8 * blocks` and BC3 when `size == 16 * blocks`, where `blocks = ceil(w/4) * ceil(h/4)`. → fixed 2026-11-18 (c81e2c0): `parse()` sets each record codec from `f21` (BC1, BC3, R8, RGBA8); `block_codec` returns that codec when the record size equals its size, else None; `decode_record` raises on a mismatch. [code, 2026-11-18]
  ~~R8 (`f21` 8) and RGBA8 (`f21` 3) are not decoded by the exporter; they raise `record WxH is not BC1/BC3` (`transmap_tex.py` l.61-62)~~ → (2026-11-17, rebuild_test_textures) `transmap_tex.decode` (l.61) raises only when `block_codec` returns None. RGBA8 (`f21` 3) has no size that fits and raises (103 textures in the 14 packages). R8 (`f21` 8) with a 4-aligned size fits BC3 and is decoded as BC3 with no error (3,657 textures, MAPF-OI-46; section 12). [code, data; 2026-11-17] ~~(that R8-as-BC3 and RGBA8-raises state)~~ → superseded 2026-11-18 (`c81e2c0`): the codec comes from `f21`, R8 is decoded as grey RGBA and RGBA8 as `w*h*4` bytes (section 12, "Fixed 2026-11-18"); the arrow text above describes the 2026-11-17 exporter (2026-11-25, cold-read resolver).
- Mip choice (`transmap_tex.decode` l.50-63): sort records by width, descending; target width = top width `>> mip`
  (mip 1 for `--textures half`); take the record whose width is closest to the target. Only that record is decoded. [code]
- BC1 (`decode_bc1` l.81-103): 4-colour mode when `c0 > c1`, else 3-colour with transparent index. BC3 (`decode_bc3`
  l.104-125): BC3 alpha block. Output RGBA8. [code]
- **BC1 alpha bytes (2026-11-28 comparer; code `decode_bc1` l.127-128).** The palette's alpha is uint8, not a boolean: 4-colour mode (`c0 > c1`) sets 255 on all four entries; 3-colour mode (`c0 <= c1`) sets 255 on indices 0-2 and **0 on index 3** (the transparent entry). The exporter builds `pal[:, :, 3] = 255` then `pal[:, 3, 3] = where(four, 255, 0)`. A 2026-11-28 rebuild passed `idx == 3` as the alpha plane (0/1) and had the polarity inverted (opaque 0, transparent 1); 30 ch9 PNG differed on alpha with RGB identical. [data, `<rebuild_test>\map_06_full_exporter_2026-11-28\comparer\report.json`]
- Emission textures keep RGB only and reject a texture whose RGB is entirely zero (`emissive_tex.decode_to_png` l.92-104). [code]
- ~~**Stale code comment**: `bimage.py` l.13-16 and l.21 still say that 0x21 is `0x0a` and not a codec. The KB (s.1-3 above)~~ → fixed 2026-11-18 (c81e2c0): the header comment now gives `f21` as the codec, and `parse()` reads it. [code, 2026-11-18]
  ~~is newer and correct; the code comment is wrong. The code does not read `f21` for the codec.~~ → superseded: the code reads `f21` since c81e2c0 (2026-11-24, review). [code vs KB, 2026-11-17]
- **BC3 alpha table** (`decode_bc3` l.104-125, `pal` rows 0-7): when `a0 > a1`, index 0 = a0, 1 = a1, and index 2..7 = `((7-i)*a0 + i*a1)/7` for i = 1..6. When `a0 <= a1`, index 0 = a0, 1 = a1, index 2..5 = `((5-i)*a0 + i*a1)/5` for i = 1..4, **index 6 = 0 and index 7 = 255**. The 16 three-bit indices are read from bytes 2-7 as a little-endian 48-bit word, pixel 0 first. Values are rounded to nearest. **Apply the branch by `a0 > a1` exactly**: the sevenths table belongs to `a0 > a1`, the fifths table to `a0 <= a1`. A 2026-11-28 rebuild inverted that condition (fifths when `a0 > a1`, sevenths when `a0 <= a1`) and 3 ch9 BC3 PNG differed on alpha (max delta 58; RGB identical). [code, 2026-11-17; the KB did not state this table before, and a rebuild that swapped indices 6 and 7 produced 0/255 alpha errors on 4 ch8 transmaps; 2026-11-28 comparer]
- **BC3 colour sub-block** (`decode_bc3` l.107): calls `decode_bc1` on bytes 8-15, which uses 4-colour mode only when c0 > c1. ~~BC3 colour blocks are always 4-colour, so where c0 <= c1 the exporter gives index 2 the midpoint and index 3 black. Sample: `sd_glass_00_ng` (2048^2 top record) has 32,842 such blocks. The 8 ch8 transmaps show no RGB difference above 2 on opaque pixels; partly transparent pixels were not measured.~~ → no shipped output changes (2026-11-18, MAPF-OI-47 closed). In the 14 chapter packages 9,702,474 colour blocks have c0 <= c1 and none uses index 2 or 3, so the BC1 rule and the BC3 4-colour rule give the same RGB for every BC3 texture. The 32,842 blocks in `sd_glass_00_ng` are flat (c0 == c1, index 0 only). Latent: the exporter still applies the BC1 rule inside BC3, which differs from the BC3 spec for a block with c0 <= c1 that uses index 2 or 3; no shipped block does. [data; code; <rebuild_test>/fix_47/REPORT.md]
- **BC1 565 expansion** (`_rgb565` ~~l.77-79~~ → l.110-112 in `tew_map_export/scripts/bimage.py`, 2026-11-25): channels expanded as `(r*255+15)//31`, `(g*255+31)//63`, `(b*255+15)//31`, and interpolated colours are rounded to nearest (`np.round`, ties to even; s.3 "Palette rounding"). Bit replication (e.g. `r*8|r>>2`) differs by 1 level on some inputs (r=16: 131 here, 132 by replication). ~~The rebuild uses bit replication; which the GPU matches is not tested here [assumption].~~ → **SUPERSEDED 2026-11-25 (cold-read resolution): bit replication is not a rule of this KB and is not what either exporter does.** It was only what the 2026-11-17 KB-only rebuild did, which is why it differed; **every rebuild that must match an exporter uses the integer formula above** (2026-11-29 comparer, char_02: reworded so the struck sentence cannot be read as a second rule). Which one the GPU matches is still untested [assumption]. Effect in ch8: 17 of 1,241 PNG differ by at most 2 levels. [code, data]

## 12. Rebuild check against the exporter, 2026-11-17 (MAPF-OI-46, MAPF-OI-47)

Source: KB-only rebuild of the ch8 textures (`<rebuild_test>/tex`) compared with the exporter output for `a_planted_seed_will_grow` (`<rebuild_test>/tex_compare/REPORT.md`). [data]

- Codec scan, size rule against f21, all 14 chapter packages (`<rebuild_test>/tex_compare/bimage_scan_*.json`):

| package | `.bimage` entries | R8 (f21 8), decoded as BC3 | RGBA8 (f21 3), raises |
|---|---:|---:|---:|
| a_planted_seed_will_grow | 892 | 125 | 7 |
| an_emergency_call | 1,307 | 241 | 5 |
| an_evil_within | 1,500 | 334 | 6 |
| casualties | 1,063 | 220 | 13 |
| claws_of_the_horde | 1,196 | 257 | 5 |
| inner_recesses | 1,551 | 326 | 17 |
| losing_grip_on_ourselves | 1,369 | 294 | 7 |
| remnants | 1,253 | 268 | 7 |
| reunion | 1,344 | 316 | 7 |
| the_craftsmans_tools | 1,368 | 290 | 4 |
| the_cruelest_intentions | 1,391 | 300 | 6 |
| the_keeper | 1,142 | 219 | 11 |
| the_ride | 1,039 | 244 | 4 |
| ulterior_motives | 1,078 | 223 | 4 |
| **total** | **17,493** | **3,657** | **103** |

  The totals count a name once per package it appears in: ~~521 distinct R8 names~~ → **521 distinct names across the R8 and RGBA8 tables combined, of which 477 are R8-only paths** (2026-11-27 comparer, measured on all 14 packages with the exporter decoder; the prompt's "521 distinct R8 names" was a wording error), 412 of them in more than one package. Full list: `registries/_parts/tex__bimage_f21_mismatch.csv` (3,760 rows; the R8 rows give the top record size). [data]
- Example: `models/envobjects/oda/or_light_02_i_ng` (512^2, f21 8, one payload of 262,144 bytes, value 59 at every byte). Its `_i` map is in 12 of the 14 packages. The exporter decodes it as BC3 and writes `or_light_02_ng_e.png` with values 0 to 222 (noise, PSNR 10.0 dB against the R8 decode). It is the only R8 texture in the ch8 material set, so the visible effect in ch8 is one emissive texture. Emission path: `emissive_tex.decode_to_png` l.92-104 calls `transmap_tex.decode`. [data, code]
- R8 texel = one byte. A correct decode writes it as grey (`R=G=B=v`, alpha 255); the ch8 rebuild does this and gives a constant 59 for `or_light_02_i_ng`. [data, rebuild]
- ~~MAPF-OI-47 (BC3 colour sub-block, see section 11). [code]~~ → closed 2026-11-18: no affected data (section 11).
- Foliage: `ns_foliage00_ng` is BC1 with no 3-colour blocks, so its alpha is 255 everywhere and the MASK rule does nothing. The exporter's `tew_gltf_export.py` never reads the `_s_ng` G channel that `extract_foliage_tex.py` uses as the cut-out (grep, 2026-11-17). Both reference and rebuild match this. [data, code]

- **Fixed 2026-11-18 (MAPF-OI-46; `c81e2c0` tew_map_export, `480d677` tew_character_export).** Codec from `f21` (section 3); the record size is checked against it. R8 is decoded as grey RGBA (R = G = B = texel, A = 255), the layout the emission path reads (RGB). RGBA8 is decoded as `w*h*4` bytes in RGBA order. Tests in `<rebuild_test>/fix_46/`: all 17,493 `.bimage` entries (94,045 records) in the 14 chapter packages decode without error; 14,339 records of 2,240 sampled textures where size and `f21` already agreed are byte-identical to the old decoder; all 3,657 R8 and 913 RGBA8 records equal their payload; the R8 `or_light_02_i_ng` decodes to 59 everywhere, equal to the rebuild PNG. The other base packages (27,018 entries in the census) were not run. [code, data; 2026-11-18]
