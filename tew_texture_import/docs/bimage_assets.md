# Clothes `.bimage` assets and writer validation

Status: checkpoint 2. This document records what the writer produced, how the
modded source set was mapped, and the validation numbers. The format itself is
in `docs/bimage_format.md`; the generated artifact index is
`<work>/clothes/manifest.json`.

## 1. Inputs

| input | size | use |
|---|---|---|
| `sebastian_clothing.png` | 1254 x 1254 RGBA, alpha 255 | diffuse |
| `sebastian_clothing_normal.png` | 1024 x 1024 RGB | compared with the export; unchanged |
| `sebastian_clothing_metallic_roughness.png` | 512 x 512 RGB | ignored (`metallicFactor = 0`) |
| edited `sebastian_antique_gold_back.glb` | - | flat-colour material bake |

The images are copied to `<work>/bimage/modded_src/` under the original names
(`sebastian_clothing.png`, `sebastian_clothing_normal.png`,
`sebastian_clothing_metallic_roughness.png`).

## 2. Decisions

### 2.1 Diffuse

The 1254 x 1254 diffuse is opaque (alpha 255 everywhere). It is resampled to
2048 x 2048, the flat-colour waistcoat materials are baked in, and the result
is encoded as BC1 with the full 10-level chain (2048 ... 4).

### 2.2 Flat-material bake

The edited GLB uses three flat-colour materials on faces of the clothes
material. The bake uses the glTF `baseColorFactor`, converted linear -> sRGB,
and fills the material's UV triangles with 3 px of dilation. Triangles that
contain the exporter's (-1, 0) UV artefact are skipped.

| glTF mat | name | baseColorFactor | sRGB | pixels | baked |
|---:|---|---|---|---:|---|
| 14 | Antique gold woven fabric waistcoat back | (0.2, 0.135, 0.055) | (124, 103, 66) | 222,018 | yes |
| 15 | Black fabric waistcoat trim | (0.006, 0.007, 0.008) | (18, 20, 22) | 35,091 | yes |
| 13 | Original waistcoat buttons - brass | (0.48, 0.28, 0.085) | (184, 144, 82) | 18,953 | **no** |

Material 13 is not baked. Its UV islands overlap the trousers: **18,108 of
18,953 mask pixels (95.54%)** fall inside the UV rectangle
`(0.40, 0.53) - (0.62, 0.58)`. Baking it there would put brass colour on the
trouser fabric, so it is only reported.

Triangle counts: mat 14 kept 847 / skipped 1; mat 15 kept 356 / skipped 12;
mat 13 kept 230 / skipped 0.

The before/after and masks are in `<work>/bimage/bake/`:
`diffuse_before.png`, `diffuse_baked.png`, `material_overlay.png`,
`mask_mat13.png`, `mask_mat14.png`, `mask_mat15.png`.

### 2.3 Normal

The provided 1024 x 1024 normal is **pixel-identical** to the character
export's clothes normal (PSNR 99, MAE 0). Per the instruction, the writer uses
the original VT plane instead: the clothes rect `(26880, 26880, 3840, 3840)`
at mip 0, slot 2 (DXT5nm), converted to plain RGB in **DirectX** convention and
resampled to 2048 x 2048, BC1. No green flip is applied to this source because
it is already DirectX.

The VT normal at 1920^2 matches the export at 1024^2 with PSNR 46.59 / MAE 0.55;
at 3840^2 it matches with PSNR 42.20 / MAE 0.94. That is consistent with the
export having been made from mip 1.

### 2.4 Specular and power

The 512 x 512 metallic/roughness image is the exporter's own conversion and is
ignored: the clothes `metallicFactor` is 0. Specular and power come from the
original VT slot 0:

* specular = slot 0 R (mean 14.86, max 231) -> grayscale, 2048^2, BC1;
* power = slot 0 G (mean 126.30, max 255) -> grayscale, 2048^2, BC1.

The channel split is the documented `block 0 R = specular` plus the only other
varying channel (G) for power. It is **assumed** for power: the original
material's `powermap` is unshipped, so there is no separate ground truth.

### 2.5 N2 and N3

Both are treated as normal maps. The sampled clothes pages do **not** set the
JXR second-plane-set flag (`0x08`; the pages use `0x04`), and slot 4 is zero.
Slot 3 is a plain-RGB normal that is the same image as the main normal with
the green channel inverted:

* R correlation 0.855, G correlation **-0.904**, B correlation 0.815;
* visually the same wrinkles, buttons and vest islands.

It is therefore not a distinct second plane pair. Per the fallback rule, both
`pl00_Clothes_N2` and `pl00_Clothes_N3` are written as flat normals
(128, 128, 255), BC1, 2048^2, 10 levels. Confidence in a distinct N2/N3 is
**low**; the flat fallback is recorded in `manifest.json`.

The slot 3 preview is
`<work>/bimage/vt_clothes_mip0/slot3.png`; the slot 2 previews are
`slot2_normal_dx.png` and `slot2_normal_gl.png`.

## 3. Built files

Root: `<work>/clothes/loose/`. Internal path:
`generated/textures/characters/pl/pl0000/model/texture/<name>.bimage`.

| variant | role | name | size | mips | codec | f21 | f25 | f29 | bytes | sha256 |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---|
| normal | diffuse | `pl0000_Clothes_C_NG` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `eb498e5129b3` |
| normal | normal | `pl0000_Clothes_N_NG` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `a7a27976cff5` |
| normal | spec | `pl0000_Clothes_S_NG` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `dcba5643daaa` |
| normal | power | `pl0000_Clothes_P_ng` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `2e5a4a79da96` |
| normal | n2 | `pl00_Clothes_N2` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `e6ccf43f7b7c` |
| normal | n3 | `pl00_Clothes_N3` | 2048x2048 | 10 | BC1 | 10 | 5 | 0 | 2796446 | `e6ccf43f7b7c` |

All six files have `stamp = 0`, `texture_type = 0` (2D), `b20 = 0`, `depth = 0`,
`num_levels = 10`, `filter = 5`, `repeat = 0`.

The tinted test set is the same six files under `<work>/clothes/tinted/`. The
normal/spec/power/N2/N3 files are byte-identical to the normal set; the diffuse
is the baked diffuse shifted strongly to red (luminance-preserving red tint).
Use it to make a successful load unmistakable in a screenshot.

`manifest.json` stores every entry with name, internal path, role, source,
source/output size, mips, codec, header values, byte count and sha256. Paths in
the manifest are relative to the work folder.

## 4. Writer validation

### 4.1 Header round trip

20 shipped textures covering BC1, BC3, R8, RGBA8, cubemap, power-of-two,
non-power-of-two, one mip and full chains. The writer rebuilt the header and
every 20-byte record from the parsed fields with the original payload bytes.

Result: **20/20 byte-identical**, including the cubemap and the R8 material
map. The stamp was copied for this test. The full table is
`<work>/bimage/validation/validation.json`.

### 4.2 Image round trip

The same 20 textures were decoded, re-encoded with the writer's BC1/BC3 encoder,
and decoded again. PSNR is against the original decode, per record.

* mean PSNR: **55.04 dB**;
* minimum: **28.18 dB** on `pl0010_face_m` mip 3 (32x32 mask), which is a
  small mask where BC1 endpoint noise is proportionally large;
* BC3 normal maps are 33-35 dB on the top mips, expected for BC1/BC3 RGB;
* R8 and RGBA8 are lossless (99 dB sentinel);
* cubemap `env/default_px` top mip: 45.31 dB.

The worst diff is saved as `<work>/bimage/validation/worst_diff.png`, with
`worst_original.png` and `worst_reencoded.png` beside it.

### 4.3 Magenta test file vs writer

`session/swap/pl0010_hair_c_ng_magenta.bimage` and a writer-built BC3
equivalent were inspected field by field. All 16 header fields and all record
level/face/width/height/size fields match. The two inspect dumps are
`<work>/bimage/validation/inspect_magenta.txt` and `inspect_writer.txt`.

## 5. Regenerate

From the repository root, with the project venv:

```powershell
python scripts\bimage_field_map.py
python scripts\vt_rect_planes.py --atlas common --rect 26880,26880,3840,3840 --mip 0 --out ..\dump\texture_import\bimage\vt_clothes_mip0 --quiet
python scripts\bake_flat_materials.py --glb <edited.glb> --diffuse ..\dump\texture_import\bimage\modded_src\sebastian_clothing.png --out-dir ..\dump\texture_import\bimage\bake --size 2048
python scripts\build_clothes_assets.py
python scripts\validate_bimage.py
```

The diffuse/normal source images are extracted from the conversation
attachments into `<work>/bimage/modded_src/` by the one-off extraction used
for this checkpoint. If they are supplied as files later, put them there with
the same names.

## 6. Leftovers and assumptions

1. **N2/N3 are flat normals.** The second plane set was not a distinct pair in
   the sampled clothes pages. This is recorded, not hidden.
2. **Power = slot 0 G** is assumed. Specular = slot 0 R is the documented
   channel. The original `powermap` is unshipped, so there is no separate
   ground truth.
3. **Specular is dark** (mean 14.86) because it is the original VT specular
   plane, not a synthetic PBR conversion. That is intentional.
4. **The metallic/roughness map is ignored** per the `metallicFactor = 0`
   instruction; it is not used for spec or power.
5. **The diffuse is resampled 1254 -> 2048** with Lanczos, then the flat
   materials are baked at 2048. The original 1254 image is kept.
6. **No game load yet.** The decl edit (`usevirtualmapping 0`) and the package
   question are a separate stage. The loose files are under
   `<work>/clothes/loose/`, not in the sandbox.
7. **File-name case:** the decl's mixed case is kept. Windows is
   case-insensitive, and the shipped loose `constantcolor_1_1_1_1_.bimage`
   keeps the package's lower-case name, so either works on this platform.

