# Material, texture and light notes (found while matching the fly-through to in-game screenshots)

All of this was verified on chapter 6 (`losing_grip_on_ourselves`) unless noted otherwise.

## Material decl keys

Material decls in the packages are brace-delimited text, with one `key<TAB>value` per line.

| Key | Meaning | Used by the pipeline |
|---|---|---|
| `diffusemap` | colour (virtual texture via `.vmtr`) | yes |
| `bumpmap` | normal map (VT) | yes |
| `specularmap` | specular (VT) | decoded, not wired into PBR |
| `transmap` | colour of **foliage**, with transparency (a standalone `.bimage`, *not* a VT) | **no**, which is why foliage is untextured in the glbs |
| `sparebumpmap` | foliage normal map (`<base>_n_ng`) | no |
| `sparespecularmap` | foliage `<base>_s_ng`: **R = specular, G = cut-out mask**, B ≈ constant | no (`extract_foliage_tex.py` uses G as alpha) |
| `transmissionmap` | foliage light-transmission colour (`<base>_t_ng`) | no |
| `surftype_foliage`, `lppalbedoprogram lppalbedofoliagemove_ws` | foliage shading and wind-sway program | no |

Foliage decls come in variants of one texture set: `<base>_z10_ng`, `_z30_ng`, `_z40_ng` (distance variants?) and `_l1_ng` (adds
`noshadows 1`, `translucentrate`). A mesh can also reference the image name directly (`ns_foliage00_ng`). In that case
`build_materials.py` finds no decl (`has_decl: false`) and gives the material a placeholder colour.

Example: the fern (`ns_deco_fern06`) uses `ns_foliage00_ng`. Its UVs fall in the bottom row of the foliage atlas (v 0.75–1.0).

## 2D `.bimage` textures (package entries, not virtual textures)

`bimage.py`'s header and record parser works unchanged for 2D textures. The cubemaps (format 5) have six faces per mip;
2D textures have one record per mip, with `face = 0`.

**The format code (header offset 0x1c) does not determine the block compression.** In the chapter 6 package, codes 1,
6, 7, 8, 9 and 10 each occur with both 8 and 16 bytes per 4×4 block (found by the character export). Decide from each
record's size: `size / (ceil(w/4) × ceil(h/4))` = 8 → BC1, 16 → BC3. BC7 is also 16 bytes per block and can't be told
apart by size; no BC7 asset is confirmed. `bimage.block_codec()` / `bimage.decode_record()` implement this.

Codes seen so far, for reference only, not a lookup table:

| Format code | Seen in | Bytes per 4×4 block | Decoded as |
|---|---|---|---|
| 5 | env cubemaps | 8 | BC1 |
| 11 | foliage colour, `_n`, `_s` (4096², 11 records) | 8 | BC1; looks right for all three |
| 9 | foliage `_t` (1024²) | 8 | BC1 gives plausible colour (unconfirmed) |
| 10 | character hair/beard colour 2048² (normal/spec too) | 16 (colour), 8 or 16 (others) | BC3: alpha = cut-out mask |
| 8 | eyelash `transmap` 512² | 16 | BC3 |
| 6 | eye occlusion 256×128 | 8 | BC1 |
| 7 | cornea 256² | 16 | one repeated constant block; BC3 and BC7 decode it identically |

Size check: a 4096² BC1 texture with its full mip chain is 11,185,074 bytes, which matches the foliage entries.

## Material families that need special handling

| Pattern | What it is | Handling |
|---|---|---|
| `textures/common/*`, `*clip*`, `*occluder*` | editor and collision surfaces | skipped by the exporter |
| `materials/etc/heathaze_ng` | screen-space distortion cards | skipped by the exporter |
| `materials/leaking/*`, `materials/splatter/*`, `*bloodshader*` | decals blended over walls and floors, with no readable texture | skipped by the exporter (since this round); hidden by the fly-through |
| `*glass*` (e.g. `sd_glass_00_ng`, no decl) | glass panes | exporter: alpha-blended tint. Fly-through: less reflective; the west window is matte black |
| `materials/etc/add_tex_00`, `*_add_texture`, `asylum_lamp_add*` | lamp **bulbs** (id Tech additive "add" surfaces, flat grey texture) | fly-through: drawn unlit and over-bright when a light is switched on nearby |
| `materials/decal/*`, `*decal*` models (textured) | textured decals | exported opaque; may show as rectangles (not fixed) |

## Lights that need special handling (chapter 6 save)

| Light | Note |
|---|---|
| `itembox_light` | gameplay light for the key lockers (intensity 4, range 0.27, just under the ceiling). Not lit in normal play |
| `sroomtrstn_light_point_*` (15 lights, all saved as on) | saveroom-transition set. `_6` sits 0.16 units inside the fileroom's west window and lights the window bars |
| `fileroom_vr00_light_point_34`, `_5` | downward spots above the hanging lamps (locker-room entrance, fileroom table). Their origin is above the shade and their range ends before the floor |
| fileroom table desk lamp (`jn_desklamp_00`, west instance) | no light in the save. The identical lamp by the CRT has `fileroom_vr00_light_point_6` |

## Normal maps in three.js

The exported normal maps are OpenGL convention (green = up). The glbs have no TANGENT attribute, so three.js builds the tangent
frame from screen-space derivatives. GLTFLoader compensates by setting `normalScale.y = -1`, so viewer code must not reset it.
The cabinet (`hg_locker_00`) normal maps are baked against smoothed vertex normals: vertex normals deviate from face normals
by a median of 48°. Any sign error therefore shows up strongly there.
