# `.bimage` format map and per-role writer conventions

Status: checkpoint 2 (field map, loader statics, writer, validation, clothes
assets). The generated tables are in `<work>/survey/bimage_field_map.md` and
`bimage_field_map.json`; the writer/asset results are in
`docs/bimage_assets.md` and `<work>/clothes/manifest.json`.

Evidence classes used below:

* **verified** - data or an emulated/decoded result shows it.
* **static** - read from `EvilWithin.exe` with REA/Ghidra (image base
  `0x140000000`); no game code was executed.
* **assumed** - plausible from the surrounding data, not proven.

The executable analysed is the known retail build
`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`.

## 1. The one-sentence correction

The byte at `0x1c` is **`numLevels`**, not a format code. The codec is the
32-bit big-endian word at `0x21` (`f21`): `10` = BC1, `11` = BC3, `8` = R8,
`3` = RGBA8. This is why the earlier "format code" histogram looked random:
it was tabulating mip counts. All 27,018 package entries fit the new rule with
no exceptions (**verified** by record size; **static** by the loader's
`D3DFMT_FromOpts` switch).

## 2. Header field map

All multi-byte fields are big-endian. The header is 46 (`0x2e`) bytes, followed
by one 20-byte record per mip (and per face for a cubemap).

| offset | size | name | values seen (27,018 entries) | meaning | evidence |
|---:|---:|---|---|---|---|
| `0x00` | 4 | `sourceFileTime` | `0x53e294ef`, `0x545c0f22`, `0x54c2d152`, `0x54f0e93c`, ... | source file timestamp; as Unix time 2014-08-06 ... 2015-02-27. Written by `WriteGeneratedFile`, read and stored by the loader, **never compared** on this path | static, verified |
| `0x04` | 1 | `version` | `9` | part of the magic word; the loader compares the whole 32-bit word, not the version separately | static, verified |
| `0x05` | 3 | magic `MIB` | constant | bytes of `0x094D4942` after the version byte (`"BIM"` little-endian source) | static, verified |
| `0x08` | 4 | reserved | `0` in every entry | unused by the reader/writer; the writer emits zero | verified (data), static |
| `0x0c` | 4 | `textureType` | `0` = 2D (26,544), `2` = cubemap (474) | selects the record count: 2D reads `numLevels`, cubemap reads `6 * numLevels` | static, verified |
| `0x10` | 4 | `width` | 4 ... 4096 | top-mip width; the loader reads the low 16 bits | static, verified |
| `0x14` | 4 | `height` | 4 ... 4096 | top-mip height; the loader reads the low 16 bits | static, verified |
| `0x18` | 4 | `depth` | `0` for all 2D/cube entries | slices for a 3D texture; multiplies the 2D record count when `textureType == 1` | static, verified |
| `0x1c` | 4 | `numLevels` | `1` ... `11` | number of mip levels (per face for a cube); **this is the old "format code"** | static, verified |
| `0x20` | 1 | `b20` | `0` (26,565), `1` (453) | `1` only on cubemaps; a legacy cube/source flag. The 2D load path never reads it | verified (data), static (unused) |
| `0x21` | 4 | `format` (`f21`) | `3`, `8`, `10`, `11` | **codec selector** (see section 3) | static, verified |
| `0x25` | 4 | `filter` (`f25`) | `0`, `1`, `4`, `5` | sampler filter enum; `5` is the normal character-map default, `1` is the R8 material-map default, `4` is used by the detail normals | static (`DetermineSamplerStateFromOpts`), verified (data) |
| `0x29` | 4 | `repeat` (`f29`) | `0`, `1`, `4` | sampler wrap enum; `0` = repeat (most textures), `1` = clamp (UI/light/env), `4` = a special clamp mode | static, verified |
| `0x2d` | 1 | reserved | `0` in all 55 sampled headers | unused | assumed (sample only) |
| `0x2e` | 20 x N | records | see below | mip/face table | static, verified |

Record (20 bytes, repeated):

| offset | size | name | meaning |
|---:|---:|---|---|
| `+0x00` | 4 | `level` | mip index, 0 = top |
| `+0x04` | 4 | `destZ` | face index for a cube, otherwise 0 |
| `+0x08` | 4 | `width` | mip width in texels |
| `+0x0c` | 4 | `height` | mip height in texels |
| `+0x10` | 4 | `dataSize` | payload bytes for this record |
| `+0x14` | `dataSize` | data | BC1/BC3/R8/RGBA8 payload |

The loader uses `dataSize` to allocate and read; it does **not** recompute the
size from `format`/`width`/`height` (**static**, `FUN_1401c6a70`). The writer
must therefore keep `dataSize = ceil(w/4) * ceil(h/4) * bytes_per_block` for
BC1/BC3, `w*h` for R8, and `w*h*4` for RGBA8, including the 4x4 padding of a
sub-4 mip or an odd/non-multiple-of-4 dimension.

## 3. Codec selection (`f21`)

| `f21` | payload | bytes / pixel | bytes / 4x4 block | entries | example |
|---:|---|---:|---:|---:|---|
| `3` | RGBA8 | 4 | - | 151 | `textures/clut/default.bimage` |
| `8` | R8 | 1 | - | 5,266 | `pl0000_clothes_i_ng.bimage` |
| `10` | BC1 | 0.5 | 8 | 11,027 | `pl0000_head_p_ng.bimage`, `pl0010_hair_s_ng.bimage` |
| `11` | BC3 | 1 | 16 | 10,574 | `pl0010_hair_c_ng.bimage`, `pl0000_head_s_ng.bimage` |

Every top-mip record size matches this table (**verified**). `f21 = 4` and `9`
are accepted by the exe's format switch but no shipped asset uses them; the
writer does not need them.

The old decoder's "BC3 vs R8 is ambiguous at 16 B/block / 1 B/px" problem is
resolved by `f21`: `11` is BC3, `8` is R8. At 1024x1024 both are 1,048,576
bytes, which is exactly why size alone could not separate them.

## 4. Cross-tabs: role, name suffix, header values

The full tables are generated in `survey/bimage_field_map.md`. The useful
summary:

| decl key | codec(s) | `f21` | `f25` | `f29` | levels | note |
|---|---|---|---|---|---:|---|
| `materialmap` | R8 (5,266), BC1 (19) | 8 / 10 | 1 / 5 | 0 | 1 | the `_i` map; 1 byte/pixel, no mips |
| `ssssscattermask` | BC1 (3,406), BC3 (25) | 10 / 11 | 5 | 0 | 1-11 | mask, usually BC1 |
| `translucencymask` | BC1 | 10 | 5 | 0 | 9-10 | mask |
| `transmap` | BC1 (2,018), BC3 (743) | 10 / 11 | 5 | 0 | 1-11 | cut-out colour; BC3 when alpha is real |
| `diffusemap` | BC1 (900), BC3 (209) | 10 / 11 | 5 | 0 | 1-11 | opaque -> BC1, cut-out -> BC3 |
| `bumpmap` | BC1 (119), BC3 (48) | 10 / 11 | 5 | 0 | 1-11 | plain RGB normal, alpha unused |
| `specularmap` | BC1 (350), BC3 (40) | 10 / 11 | 5 | 0 | 1-11 | BC1 usually |
| `powermap` | BC1 (90), BC3 (12) | 10 / 11 | 5 | 0 | 1-11 | BC1 usually |
| `powermapfullres` | BC1 (1,955), BC3 (87) | 10 / 11 | 5 | 0 | 1-11 | BC1 usually |
| `diffusemap2` | BC1 (23) | 10 | 5 | 0 | 1-9 | second colour map |
| `bumpmap2` | BC1 (9) | 10 | 5 | 0 | 1-9 | second normal |
| `sparebumpmap` | BC1 (600), BC3 (264) | 10 / 11 | 5 | 0 | 1-11 | detail normal |
| `spare1map` | BC1 (137), BC3 (25) | 10 / 11 | 5 / 0 | 0 | 1-9 | 256^2 spare map |
| `lightprojectmap` / `lightfalloffmap` | BC1 (51/31), RGBA8 (19), BC3 (1) | 10/3/11 | 5 | 0/4 | 1-6 | light cookies |

No header field selects a **role** or a **colour space**. Role comes from the
material decl key and the name suffix; colour space is not stored (section 6).

Name suffixes are only a weak signal: `_ng` covers 17,424 entries and all four
codecs; `_px` is always BC1; `_i` maps are R8. Do not infer the codec from a
suffix. The decl key + `f21` is the reliable pair.

## 5. Line-up against Doom 3 BFG's `bimageFile_t`

Doom 3 BFG (GPL, `neo/renderer/BinaryImageData.h`) writes a packed 32-byte
header (**static reference**, not copied code):

```
sourceFileTime u32, headerMagic u32, textureType u32, format u32,
colorFormat u32, width u32, height u32, numLevels u32
```

TEW's header is 46 bytes and is not a byte-for-byte BFG struct. The first two
words and the 20-byte record match; the rest is reordered/extended:

| BFG field | TEW offset | comment |
|---|---:|---|
| `sourceFileTime` | `0x00` | same |
| `headerMagic` | `0x04` | same idea; TEW uses version 9, BFG version 10 |
| `textureType` | `0x0c` | TEW: 0 = 2D, 2 = cubemap |
| `format` | `0x21` | TEW's codec selector; BFG's `format` is at `0x0c` |
| `colorFormat` | - | no file field; TEW derives/keeps it at runtime |
| `width` / `height` | `0x10` / `0x14` | TEW uses the low 16 bits |
| `numLevels` | `0x1c` | same role |
| - | `0x08` | reserved zero |
| - | `0x18` | depth (3D only) |
| - | `0x20` | `b20`, cube/source flag |
| - | `0x25` / `0x29` | sampler filter / wrap |
| - | `0x2d` | reserved zero |

Stamp hypothesis: `0x00` is the BFG `sourceFileTime`, and the values are
plausible Unix times (2014-08-06 ... 2015-02-27), not a hash. **However**, unlike
BFG's `LoadFromGeneratedFile`, TEW's reader does not compare it with the source
timestamp; it stores it and continues. A loose file with any stamp is accepted
by this path (**static**). The safe default for the writer is to copy the
timestamp of the source image, or write `0` for a generated asset; neither
changes loading.

## 6. Loader notes (static)

Addresses are RVAs into the analysed build.

* `FUN_1401c6a70` - `idBinaryImage::LoadFromGeneratedFile(idFile*)`.
  Reads `sourceFileTime`, checks `headerMagic == 0x094D4942` ("out of date
  magic" on failure), reads the rest of the header, computes
  `numImages = numLevels` for `textureType == 0`, `numLevels * depth` for
  `textureType == 1`, `6 * numLevels` for `textureType == 2`, then reads that
  many 20-byte records. It does not validate the stamp, the version
  separately, the mip count against the dimensions, or the payload size
  against the format.
* `FUN_1401c7450` - the matching writer. It emits `0x094D4942`, the header
  fields in the order above, and the records. This confirms the offsets.
* `FUN_1401c6f20` - open + load wrapper used by the image path.
* `FUN_14022b830` - image load. It tries the resource path, then
  `<name>_streamed.bimage`, then a source image; on success it copies the
  header into the image options and uploads the records. It rejects
  `Width > 4096` and `Height > 4096`; there is no explicit mip-count or stamp
  rejection. The loose-file fallback is the one described in
  `docs/console_tools_check.md` section 3.
* `FUN_14022b640` - copies the 29 header/option dwords from the binary-image
  object to the `idImage` options.
* `FUN_1401f06d0` - allocates the D3D texture; `FUN_1401f1470` uploads one
  record. `FUN_1401f0c40` is `D3DFMT_FromOpts` and maps `f21` 10 -> 71
  (`BC1_UNORM`), 11 -> 77 (`BC3_UNORM`), 3/4 -> 28 (`R8G8B8A8_UNORM`),
  8/9 -> 61 (`R8_UNORM`). There is **no `_SRGB` variant** in this switch.
* `FUN_1401f0de0` - `DetermineSamplerStateFromOpts`; `f25` is the filter,
  `f29` is the wrap mode. These are sampler states, not colour formats.
* `FUN_14022b430` - the source-side mip-count rule: if `numLevels == 0`, a
  non-power-of-two width/height (or a name starting with `_`) gives **one**
  level; otherwise it halves until 1, but for `f21 == 10/11` it stops before a
  level whose width or height is not a multiple of 4.
* `FUN_1401f04c0` - the mip filter: a 2x2 average of the four bytes of each
  pixel, in 8-bit space, with no gamma conversion.
* `FUN_1401c56d0` - source-image -> binary-image conversion. It applies the
  normal-map / YCoCg / channel-packing conversions, then the box mips. It
  does not apply an sRGB transfer function.

### What makes the loader reject a file

1. Wrong magic (`headerMagic != 0x094D4942`) - "has out of date magic".
2. File cannot be opened or a read fails.
3. Width or height greater than 4096 (image path, `FUN_14022b830`).
4. A truncated record table (`dataSize`/read failure).

It does **not** reject a file for an unusual stamp, a mip count that is not
the full chain, a non-power-of-two size, a zero `b20`, or an RGB/BC choice that
differs from the source-material convention.

## 7. Conventions per role

### 7.1 Normal maps

The shipped plain normals are **plain RGB tangent-space**, not the DXT5nm
swizzle used by the virtual textures. Decoded examples:

| texture | codec | header | alpha | R | G | B | reading |
|---|---|---|---|---|---:|---:|---:|---|
| `pl0010_hair_n_ng` | BC3 | `f21=11, f25=5, f29=0` | 255 constant | 0-255 | 16-235 | 165-255 | plain RGB normal |
| `pl00_hair_n_ng` | BC1 | `f21=10, f25=5, f29=0` | 255 | 0-255 | 16-235 | 165-255 | same pixels as the BC3 copy |
| `objdetail_n` | BC3 | `f21=11, f25=4, f29=0` | 255 | 8-255 | 16-247 | 197-255 | plain RGB normal, detail filter |
| `splatterset_n_ng` | BC1 | `f21=10, f25=5, f29=0` | 255 | 58-197 | 65-195 | 255 | flat-ish RGB normal |
| `pl9010_eye_n_ng` | BC1 | `f21=10, f25=5, f29=0` | 255 | 49-214 | 45-206 | 222-255 | plain RGB normal |

A DXT5nm map would have X in alpha and a near-zero red channel; these have a
full-range red channel and constant 255 alpha. **Verified** by decode.

The raw game data is DirectX convention (green = Y down). The character export
writes its PNGs in OpenGL/glTF convention (green = Y up) by flipping G; the
green-flip check is in `tew_character_export/docs/character_notes.md` section 5.1.
The writer therefore needs a convention switch: a source authored in
OpenGL/glTF must have G flipped before storage; a source already in DirectX
convention is stored as-is. Default to `gl` for maps derived from the export,
and ask for `<MODDED_MAPS>` convention (see checkpoint 1).

### 7.2 Colour space

There is **no sRGB/colour-space field** in the `.bimage` header, and the
loader's format switch selects only linear UNORM DXGI formats (`BC1_UNORM`,
`BC3_UNORM`, `R8_UNORM`, `R8G8B8A8_UNORM`). The source converter and the mip
filter also work in 8-bit space without a transfer function. **Verified** by
the static switch and by the mip comparison in section 7.3.

Consequence for the writer:

* diffuse / `diffusemap2` / colour `transmap`: take the source sRGB PNG bytes
  as they are (do not linearise), encode BC1/BC3, generate mips by box
  averaging the stored bytes. This matches the game's own path.
* normal / specular / power / mask / material map: store the source channel
  values as they are; do not apply gamma.
* If a source is 16-bit or explicitly linear, convert to 8-bit in the same
  space the corresponding shipped map uses; do not silently apply sRGB.

### 7.3 Mip convention

* Power-of-two top sizes use the full chain down to 4x4: 2048^2 -> 10 levels
  (2048 ... 4), 1024^2 -> 9, 512^2 -> 8. **Verified** across the shipped entries.
* No shipped plain `.bimage` has width or height 1920 or 3840. Non-power-of-two
  plain files exist (UI cards, 150^2, 100^2, 19x33, ...) and all have **one**
  level. The engine's source rule also gives one level for a non-power-of-two
  size. The loader itself accepts any level count, so a full chain for 1920 or
  3840 is legal and will be uploaded.
* Mip generation is a 2x2 box average of all four bytes, in 8-bit space, no
  gamma. Comparing each shipped mip with a box / gamma-2.2 / Lanczos
  downsample of the previous decoded mip gives the box filter the best match
  every time. Examples (PSNR, dB, mip 0->1):

  | texture | box | gamma 2.2 | Lanczos |
  |---|---:|---:|---:|
  | `pl0010_hair_c_ng` | 40.32 | 38.64 | 31.21 |
  | `pl0010_hair_n_ng` | 37.40 | 37.07 | 36.77 |
  | `pl0000_head_s_ng` | 39.66 | 38.43 | 32.06 |
  | `pl0000_head_p_ng` | 39.40 | 38.60 | 36.60 |
  | `pl0000_clothes_sss_mask_ng` | 43.78 | 42.15 | 42.79 |

  The residual is BC re-encode noise; box is consistently first. **Verified.**
* Default writer behaviour: for power-of-two sizes, full chain to 4x4. For
  1920/3840, generate the chain down to the last level whose width and height
  are both multiples of 4 (1920^2 -> 6 levels ending at 60^2; 3840^2 -> 7 levels
  ending at 60^2), because that is the deepest chain the engine's DXT rule
  would accept without padding a sub-4 level. `--mips engine` reproduces the
  engine's one-level NPOT rule instead; `--mips full` continues to 1x1 for
  experiments. The loader accepts all three.

### 7.4 Clothes key -> source plane -> writer output

Material `characters/pl/pl0000/model/texture/pl00_clothes_c_ng`
(`usevirtualmapping 1`, VT rect 3840^2 at `common` `(26880, 26880)`):

| decl key | unshipped name | source plane | writer codec | header values | layout |
|---|---|---|---|---|---|
| `diffusemap` | `pl0000_Clothes_C_NG` | plane set 1, slot 1 (YCoCg, A = Y) | BC1 (BC3 only if real alpha) | `textureType=0, b20=0, f21=10 (11), f25=5, f29=0, depth=0` | plain RGB, source as-is |
| `bumpmap` | `pl0000_Clothes_N_NG` | plane set 1, slot 2 (DXT5nm: X = A, Y = G) | BC1 (BC3 acceptable) | `f21=10, f25=5, f29=0` | plain RGB normal, G flipped for an OpenGL source |
| `specularmap` | `pl0000_Clothes_S_NG` | slot 0 R | BC1 | `f21=10, f25=5, f29=0` | grayscale in R (G/B zero or as authored) |
| `powermap` | `pl0000_Clothes_P_ng` | slot 0 G (assumed; the only other varying channel of the spec block) | BC1 | `f21=10, f25=5, f29=0` | grayscale in R |
| `diffusemap2` | `pl00_Clothes_N2` | second plane set (not conclusively present; see note) | BC1 | `f21=10, f25=5, f29=0` | plain RGB |
| `bumpmap2` | `pl00_Clothes_N3` | second plane set (slot 3 is a blue-dominant plain-RGB normal in the sampled pages) | BC1 | `f21=10, f25=5, f29=0` | plain RGB normal |

Supporting shipped maps from the same material (out of scope for writing):
`pl0000_clothes_sss_mask_ng` (2048^2, 10 mips, BC1, `f21=10`),
`pl00_clothes_m` (256^2, 7 mips, BC1), `pl0000_clothes_i_ng` (1024^2, 1 level,
`f21=8` R8), `pl00_clothes_detail_dt_ng` (2048^2, BC1).

VT note: the sampled clothes pages set JXR flag `0x04` (one tile) and **not**
bit 3 (`0x08`, the documented "second plane set" bit), and slot 4 of the
decoder output is zero. Slot 3 is a blue-dominant plain-RGB normal-like image,
consistent with `bumpmap2`, but `diffusemap2` is not separately visible in the
sampled slots. The N2/N3 writer conventions above are therefore **assumed**
from the shipped `diffusemap2` / `bumpmap2` files (all BC1), not proven from
the clothes atlas. This does not block the loose-file writer because the
modded N2/N3 images come from the user, not from the atlas.

## 8. Checkpoint 2 result

The `<MODDED_MAPS>` question is resolved. The supplied set was diffuse
(1254^2), normal (1024^2) and a metallic/roughness map (512^2); the normal was
pixel-identical to the export and was replaced by the original VT plane, and
the metallic/roughness map was ignored because the clothes `metallicFactor`
is 0. Specular and power were rebuilt from the original VT slot 0 R/G. N2/N3
fall back to flat normals because block 3 is the main normal with green
inverted, not a distinct second plane pair.

Writer and validation:

* `scripts/bimage_writer.py` builds the header from fields, encodes BC1/BC3
  with `etcpak` (real 8/16 B per block), supports R8/RGBA8, generates the
  game's 2x2 box mips, and has `--inspect` for every header field and record.
* Header round trip: 20/20 shipped textures are byte-identical, including a
  cubemap, R8 and RGBA8.
* Image round trip: mean PSNR 55.04 dB, minimum 28.18 dB on a small BC1 mask
  mip; the worst diff is in `<work>/bimage/validation/worst_diff.png`.
* The hand-built magenta hair file and a writer-built BC3 equivalent match on
  every header and record field.
* The clothes assets are under `<work>/clothes/loose/` and
  `<work>/clothes/tinted/`, with `<work>/clothes/manifest.json`.

Remaining assumptions are listed in `docs/bimage_assets.md` section 6. The
decl edit and the in-game load are the next stage; this stage did not put
anything in the sandbox.


