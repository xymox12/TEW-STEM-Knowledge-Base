# Material decls (`generated/decls/material/*.decl`), textures they name, and emission

Summary. Materials are brace-delimited text decls, one `key<TAB>value` per line. Colour, normal and specular
maps are virtual-texture (VT) rects (`.vmtr` + `.pages`); transmaps, foliage sets and additive glow passes are
standalone `.bimage` files. TEW has no `emissive` key: glow is a second additive stage (`addprogram basicadd` plus
`color`), and screens use Bink passes. In the glTF, emission goes to `emissiveTexture` / `emissiveFactor`. The
chapter exports leave 160 placeholder materials (causes in section 6). Normal maps are exported in OpenGL
convention and need a sign flip in three.js (section 5).

Evidence tags: [data] checked on shipped files, [static] exe, [assumption] unverified.

## 1. Decl keys

| Key | Meaning | Used by exporter |
|---|---|---|
| `diffusemap` | colour, VT rect via `.vmtr` | yes (base colour) |
| `bumpmap` | normal map, VT | yes (normal) |
| `specularmap` | specular, VT | decoded to `_s.png` (tentative), not wired into PBR |
| `transmap` | colour of **foliage**, with transparency; standalone `.bimage`, not a VT | used as base colour only when a material has no diffusemap and no VMTR rect |
| `sparebumpmap` | foliage normal (`<base>_n_ng`) | no |
| `sparespecularmap` | foliage `<base>_s_ng`: **R = specular, G = cut-out mask**, B roughly constant | G used as alpha (`extract_foliage_tex.py`) |
| `transmissionmap` | foliage light transmission (`<base>_t_ng`) | no |
| `surftype_foliage`, `lppalbedoprogram lppalbedofoliagemove_ws` | foliage shading and wind sway | no |
| `noshadows 1`, `translucentrate` | seen on `_l1_ng` foliage variants | no [data, material_notes] |

Foliage decl variants: `<base>_z10_ng`, `_z30_ng`, `_z40_ng` (distance variants, [assumption]) and `_l1_ng`. A mesh can
reference the image name directly (e.g. `ns_foliage00_ng`, fern `ns_deco_fern06`); then no decl exists
(`has_decl: false`) and the material gets a placeholder colour [data].

## 2. Emission (self-illumination)

| Mechanism | What it is | glTF handling |
|---|---|---|
| `addprogram basicadd` + `color {r,g,b,a}` | additive glow stage; texture `*_add*.bimage` (standalone, not in VMTR); `color` is HDR | `emissiveTexture` = `<material>_e.png`, `emissiveFactor` = decl colour, `KHR_materials_emissive_strength` when the value exceeds 1 |
| `materialmap` `*_i` / `*_i_ng` | illumination texture | ~~named in the stage 8b survey; whether the exporter treats them as emission is not confirmed [assumption]~~ → emissive only when the lowercase **material name** (not the `materialmap` path) matches the fixture pattern (`EMISSIVE_NAME`: bulb, lamp, neon, light_, sign, glow ... ) and is not under `characters/` (`emissive_tex.py` l.72/l.82; 2026-11-27 comparer); otherwise `i-map (non-fixture)`, skipped. Texture = the `_i` `.bimage`, source `i-map`. Factor = decl colour, or [1,1,1] when none. [code: `emissive_tex.py` l.42-44, l.66-84, l.191; 2026-11-17]. In-game meaning still open (MAPF-OI-11). |
| `lppbinkpassblend` in **`blendprogram`** (not `stageprogram`, which is read for `lppsky`/`environmentadd`; `emissive_tex.py` l.69-70, l.79; 2026-11-27 comparer) | video (Bink) screens | ~~4 screens~~ → 8 screens (map_export.md s.4.2; 2026-11-24, review) get a low emissive (`--screen-emissive`) |
| `environmentadd` | additive environment / reflection pass | **not emission** |
| `basicfilter` | multiplicative filter | **not emission** |
| `lppsky` | sky | not emission (sky domes are placeholders, section 6) |

- Decl values are kept under `extras.emission` [data, save_free_entities_finding 2026-11-16].
- Materials that became emissive: 326 across 14 packages (final), after stage 8b [data, save_free_entities_finding].
- Typical emissive examples from the survey (stage 8b, no per-example result recorded): bulbs (`add_tex_00`,
  `asylum_lamp_add*`), neon, and screens.
- Lamp bulbs with `materials/etc/add_tex_00`, `*_add_texture`, `asylum_lamp_add*` are flat grey additive surfaces. In
  the fly-through they render unlit and over-bright when a nearby light turns on [in-game, material_notes].

## 3. Textures: VT route and standalone route

- **VT route** (`diffusemap`, `bumpmap`, `specularmap`): the decl gives a `.vmtr` rect; `vt_extract.py` decodes pages with
  the emulated game decoder (`FUN_1402DD2C0`; the repo doc `pages_decoder_api.md` is not in the KB, the decoder facts are in `virtual_textures.md` s.9 and s.2.5 (2026-11-25, cold-read resolver)) and crops 4-pixel borders. Per decoded page:
  six 0x10000 slots of 128 x 128 RGBA; slot 1 = YCoCg diffuse (R=Co, G=Cg, A=Y); slot 2 = normal (X=A, Y=G, DXT5nm);
  slot 0.R = detail/spec candidate; slots 3-5 constant so far [data, save_entity_pipeline 2026-11-11].
- **Compiled programs do not sample `diffusemap`/`bumpmap`/`specularmap`** ~~(0 of 1,343 compiled pixel programs in `common.tangoresource`; 2026-11-22, [static, data], `common` only, per-chapter packages not scanned)~~ → **(2026-11-27, [static, data]): 0 of 1,349 compiled pixel programs across ALL 29 packages** — `common` 1,343 (matches the 2026-11-22 census), `init` 3 (`binkyuv`, `occluderqueryonly`, `virtualguiblend`), `p1` 3 (`fontgrayscalecompress2`, `occluderqueryonly`, `guiblend_coacgy`); every chapter/modelviewer/title/DLC package ships **zero** programs, and `lppalbedocharacterwithspec` ships only in `common`, so no per-chapter program override exists (census `dump/texture_import/offatlas_2026-11-22/shader_census_all_packages.csv`). For VT materials those decl keys are bake inputs for the atlas pages. VT programs read atlas pages, spare maps and the materialmap; non-VT programs sample `transmap`, `sparebumpmap`, `sparespecularmap`. So a decl-only edit cannot change a VT material's colour (`history/offatlas_2026-11-22.md` + 2026-11-27 addendum; `formats/virtual_textures.md`).
- **Compiled pixel programs load from `generated/%s/hlsl_pc/` through the fs object's filename builder `+0xb8`; the open is `+0x150`** (loader `FUN_1401EDE40` region, 4 refs to the path format string `0x14158F458`; the blob then goes straight to D3D11 `CreatePixelShader` — the adjacent string is `CreatePixelShader from '%s' failed`). ~~not the hooked slot +0x150~~ → the `loose_mode.py` hook targets the open (`+0x150`), so it can serve loose `.pd3d` files; the path builder is not the open. (Corrected 2026-11-28, [static]; see `engine/renderprogs.md`.) **Texture slots are not taken from the DXBC**: the per-program `.shaderbin2` metadata supplies the slot→renderparm table, so a replaced DXBC keeps the shipped bindings regardless of its resource names. (2026-11-28, [static]; `engine/renderprogs.md`.)
- **Standalone route**: `transmap`, `sparespecularmap`, `transmissionmap`, emission `addprogram` textures and
  `generated/textures/**/*.bimage` that a decl names directly.
- Counts (chapter atlas / common / neither): 521 materials at the 2026-11-11 stage, of which 332 in the chapter atlas,
  141 in `common`, 48 in neither [data]. Half-resolution decode: all 473 materials, 0 missing pages [data].
- Virtual-texture UVs are used raw (no V flip). Verified with plaster (blue wainscot correlates with low z only for raw v,
  r = -0.63 vs +0.44) and isotropic floor tiles (1 UV = 1.027 local units) [data].
- Transmaps are used as base colour only when a material has no diffusemap and no VMTR rect. Sixteen all-black
  textures are authored black materials and are kept on purpose [data, save_free_entities_finding].

### 3a. bimage texture payloads (decl-referenced 2D textures and cubemaps)

Full bimage container format: `formats/bimage.md`. Only the decl-facing points are kept here.

- Header format code (offset 0x1C) does **not** determine block compression. Codes 1, 6, 7, 8, 9 and 10 each occur with
  both 8 and 16 bytes per 4x4 block [data, material_notes].
- ~~Decide from the record size: `size / (ceil(w/4) * ceil(h/4))` = 8 -> BC1, 16 -> BC3 (this is what the code does, `bimage.py` `block_codec`; 2026-11-17).~~ → since 2026-11-18 (`c81e2c0` map, `480d677` character, MAPF-OI-46) the exporters take the codec from `f21` and check the record size against it (`bimage.parse`; 2026-11-24, review). The codec selector is the word at **0x21** (`f21`: 10 = BC1, 11 = BC3), and 0x1C is `numLevels` (`formats/bimage.md` s.1-3, 2026-11-17). The 0x1C column below is therefore the mip count, not a format. BC7 is also 16 bytes per block and
  cannot be told apart by size; no BC7 asset is confirmed. ~~`bimage.block_codec()` and `bimage.decode_record()` implement this.~~ → `bimage.parse()` sets the codec from `f21` (BC1, BC3, R8, RGBA8) and `decode_record()` raises when the record size does not fit it (2026-11-24, review).

| ~~Format code~~ `numLevels` (0x1C, mip count; not a format) | Seen in | Bytes per 4x4 block | ~~Decoded as~~ (2026-11-11 plausibility reading, **not a rule**: the codec is `f21`, bimage.md s.3; following this column decodes R8 maps as BC3 noise, MAPF-OI-46) (2026-11-25, cold-read resolver, second pass) |
|---:|---|---:|---|
| 5 | environment cubemaps (6 faces x 5 mips) | 8 | BC1 (see `probes_envareas.md` 3) |
| 11 | foliage colour, `_n`, `_s` (4096^2, 11 records) | 8 | BC1 |
| 9 | foliage `_t` (1024^2) | 8 | BC1, plausible (unconfirmed) |
| 10 | character hair/beard colour (2048^2) and others | 16 colour; 8 or 16 others | BC3 (alpha = cut-out mask) |
| 8 | eyelash `transmap` (512^2) | 16 | BC3 |
| 6 | eye occlusion (256 x 128) | 8 | BC1 |
| 7 | cornea (256^2) | 16 | BC3 and BC7 decode one constant block identically |

- Full mip chain, 4096^2 BC1: 11,185,074 bytes, matching the foliage entries [data].
- 2D textures: one record per mip with `face = 0`; cubemaps have six faces per mip [data].

## 4. Normal-map convention

- Exported normal maps are **OpenGL convention** (green = up). `vt_extract.py` writes `_n.png` in glTF convention (green
  inverted); `--normal-dx` keeps DirectX [data, save_entity_pipeline].
- The glTF has no TANGENT attribute. three.js builds the tangent frame from screen-space derivatives. `GLTFLoader`
  compensates with `normalScale.y = -1`; viewer code must not reset it [data, material_notes].
- The cabinet (`hg_locker_00`) normal maps are baked against smoothed vertex normals: vertex normals deviate from face
  normals by a median of 48 degrees. A sign error shows up strongly there [data].

## 5. Material families that need special handling

| Pattern | What it is | Handling |
|---|---|---|
| `textures/common/*`, `*clip*`, `*occluder*` | editor and collision surfaces | skipped by exporter |
| `materials/etc/heathaze_ng` | screen-space distortion cards | skipped |
| `materials/leaking/*`, `materials/splatter/*`, `*bloodshader*` | decals with no readable texture | skipped; hidden by "Hide known anomalies" toggle (~~default off~~ → default on since 2026-11-18, commit 6dcd778; viewers.md s.4) |
| `*glass*` (e.g. `sd_glass_00_ng`, no decl) | glass panes | exporter: alpha-blended tint; fly-through: less reflective; west window matte black |
| `materials/decal/*`, `*decal*` (textured) | textured decals | exported opaque; may show as rectangles (not fixed) |
| `add_tex_00`, `*_add_texture`, `asylum_lamp_add*` | lamp bulbs (additive) | see 2 |

## 6. Placeholder materials (160 final)

Causes from the stage 5 survey (stage 5 agent results) [data]:

| Cause | Count |
|---|---:|
| decl names an unshipped texture | 84 |
| two-texture decal blends | 34 |
| sky / dome | 18 |
| glass with no usable source | 24 |
| neon signs with diffusemap but no VMTR rect | 10 |
| **sum of listed causes** | **170** |

~~The sum (170) does not match the stated final total (160).~~ → 2026-11-17: the per-package `placeholder_materials` counts in the 14 current manifests sum to 160 [data]; the cause split above is not re-derived and stays open (map_export.md s.4.1, K7). The stage 8 fixes changed counts; the per-cause table was
not re-run after them. Open item in `registries/_parts/mapf__open_items.csv`.

Placeholder counts per chapter (final results table in `save_free_entities_finding.md`, 2026-11-16): ch1 14, ch2 24, ch3 24, ch4/5 17, ch6 14, ch7 1, ch8 4, ch9 7,
ch10 5, ch11 12, ch12 11, ch13 9, ch14 9, ch15 9 (sum 160 as well) [data, save_free_entities_finding].

## 7. Foliage in the glTF

- Foliage was untextured in early glbs because `transmap` was not used; `extract_foliage_tex.py` uses G as alpha [data].
- Vegetation (chapter 9): 10,980 `tngVegetationEntity` records (sunflower `bg/bg0516.md6`, def scale 1.8x) are written as one
  `EXT_mesh_gpu_instancing` group, unskinned; `--no-instancing` writes plain nodes [data, save_free_entities_finding].

## Open items

- Placeholder cause table (170) vs final total (160) (section 6).
- `specularmap` slot 0.R is "tentative" specular [assumption].
- `_i` illumination maps: exporter treatment is code-confirmed (section 2); in-game semantics not confirmed [assumption]. The `_i` textures are R8, and ~~the exporter decodes R8 wrongly~~ → the exporter decodes R8 correctly since c81e2c0 (2026-11-18; `bimage.md` s.12, MAPF-OI-46) (2026-11-24, review).
- Neon signs need their diffusemap `.bimage` decoded directly if it ships; `or_searchlight_00` glow missing due to a decl typo [data].
- BC7 assets not confirmed.

## Sources

- `tew_map_export/docs/material_notes.md` (identical in both copies, 2026-11-12)
- `save_entity_pipeline.md (not in this repo)` (VT pages, normal convention, foliage, 2026-11-11)
- `tew_map_export/docs/map_manifest_findings.md` (no material content; checked only)
- `history/claude_project/stage5_agent_prompt.md` (placeholder and emission results), `stage8_agent_prompt.md` (placeholder survey plan), `stage8b_lights_emissive_prompt.md` (emission plan and glTF rules)
- `history/claude_project/save_free_entities_finding.md` (final material and emission counts)
- `history/claude_project/fileroom_review_2026-11-16.md` (viewer normal and lighting notes)


## Character-side additions (2026-11-17)

The character exporter reads the same decls through `tew_character_export/scripts/material_resolver.py`. Its rules, in code order [code, material_resolver.py `resolve`]:

| Decl key | Character use |
|---|---|
| `diffusemap`, `bumpmap`, `specularmap` | VT rects; the first one found sets the storage class |
| `virtualmaterial` | alias: the material takes the target's maps (teeth and face use the head textures) |
| `transmap`, `texturemap`, `transmissionmap` | card storage; a missing image gives a placeholder with cause `video` (`_video` token) or `card` |
| `covermap` with `usematerialmap` | coverage plane (VT slot 0 alpha); used as a cut-out only when the card faces sample it. `covermap` alone is not a gate (em1000 cloth) |
| `clipthreshold` | MASK cutoff for hair, lash and transmap cards |
| `sparebumpmap`, `sparespecularmap` | hair and lash normal and spec maps; sibling names `<stem>_n_ng` / `<stem>_s_ng` when the decl has none |
| `stageprogram`, `surfacetype` | tokens for BLEND (cornea, glass, `alphaforward_eye`) |

Storage order: VT rect (atlas `Losing_Grip_on_Ourselves` first, then `common`), stand-alone `.bimage`, alias, card, missing. The full list of export rules is `pipelines/character_export.md` section 17.4. Sebastian's hair and lash constants are a legacy branch (`CUTOUTS`, `HAIR_SPEC`).

## 8. Decl grammar, VMTR lookup and glTF PBR mapping (2026-11-17)

Sources: `build_materials.py` (grammar, VMTR, placeholders) and `tew_gltf_export.py` `matidx` (l.363-449). [code] unless marked.

### 8a. Grammar
- Tokens: `"quoted"` strings (backslash becomes `/` in scalars), `{`, `}`, and bare words (`[^\s{}=",;]+`, so a lone `!` is a bare-word token; `parse_block` would take it as a value and drop the next `{` block as an anonymous block, which is why the entityDef `renderModelInfo = !` marker is not read with this parser, entitysource.md s.4b) (2026-11-25, cold-read resolver, second pass). Separators `=`, `,` and `;`
  and whitespace are skipped. `[build_materials.py tokenize/TOK_RE l.33-68]`
- Block: a key, then a value. A value that starts with `{` is either a list of numbers (all tokens are numeric, returns
  `float` list, e.g. `color`) or a nested dict. A scalar is a quoted string or, if it matches the number regex, a float;
  otherwise the bare word as text. `[parse_brace l.94-106, parse_block l.109-134, scalar l.71-77]`
- Duplicate keys inside a block: the first occurrence is kept and a counter is incremented. `[parse_block l.130-133]`
- The file is read as UTF-8 for the JSON stage. Decl text itself is read as latin-1 (`materials_raw.json` stores the decl
  text as a string). `[build_placements.py l.396-411; build_materials.py l.208]`
- Decl lookup from a mesh: the material name, lowercased, then `generated/decls/material/<name>.decl`. The first
  entry whose payload starts with `{` is used. `[build_placements.py l.396-411]` **Scope (2026-11-25, cold-read resolver): the chapter package only.** `by_name` is built from the one chapter package the placement step opened (`build_placements.py` l.157-164, 398-414); there is no lookup in the other 28 packages, and a name not found there stays `has_decl: false`. Candidate keys, in order: the name lowercased as it stands, then `generated/decls/material/<name>.decl` (added unless the name already starts with `generated/decls/material/`; l.401-405). [code]

### 8b. VMTR rect lookup
- Key = the **material name** (lowercased, `\` to `/`), not the `diffusemap` value. `[build_materials.py l.233-239]`
- Chapter atlas first, then `common`. A duplicate name in one `.vmtr` keeps the first line. `[load_vmtr l.153-175]`
- Data line regex: seven integers (`x y w h flags timeStamp mtrCheck`) and a quoted name. `[VMTR_DATA_RE l.36-38]`
- The atlas rect is in mip-0 texels of the 61,440-texel atlas (see `virtual_textures.md` 9).
- The `atlas` string stored in `materials.json` and in the glb `extras.vmtr.atlas` is the **bare atlas stem** (`the_cruelest_intentions`, `common`), not the `.vmtr` file name `the_cruelest_intentions_vmtr.vmtr` and not the suffix `_vmtr`; the page decoder later reconstructs `<atlas>_vmtr.pages` (s.9; `virtual_textures.md` s.1). [code, `build_materials.py` l.28-30, l.172; data, ch9 reference and the 2026-11-27b builder GUESS, which matched both atlas names]

### 8c. Placeholder colour (`placeholder_rgb`, used when a material has no base-colour texture)
- Text = material name plus `surfacetype` (if a string). `surfacetype` is the top-level key of the parsed material decl (the s.8a grammar: `params.get("surfacetype")` after `parse_decl`; a non-string value, e.g. a nested block, contributes nothing) (`build_materials.py` l.188; 2026-11-25, map_03 rebuild comparison: the builder's guess matched the code). Split on non-letters. Rules in order (first hit wins):
  glass; metal/iron/steel/pipe/rust; wood/plank/board; brick; plaster/wall/concrete/stone/rock/cliff/terrain/ground/floor/tile;
  plant/grass/leaf/foliage/ivy/bush/tree; water/sea/lake; blood; paper/newsp/map; fabric/cloth/curtain.
  Keywords of 3 letters or fewer match a whole token, longer ones match a token prefix. Default `0.6, 0.6, 0.6`.
  `[PLACEHOLDER_RULES l.40-54, placeholder_rgb l.187-194, kw_match l.180-184]`
- RGB per rule (2026-11-17, from the code, not guessed): glass `0.6, 0.75, 0.8`; metal/iron/steel/pipe/rust `0.45, 0.42, 0.40`; wood/plank/board `0.45, 0.32, 0.20`; brick `0.55, 0.30, 0.25`; plaster/wall/concrete/stone/rock/cliff/terrain/ground/floor/tile `0.62, 0.60, 0.56`; plant/grass/leaf/foliage/ivy/bush/tree `0.30, 0.45, 0.22`; water/sea/lake `0.20, 0.35, 0.45`; blood `0.40, 0.05, 0.05`; paper/newsp/map `0.85, 0.82, 0.72`; fabric/cloth/curtain `0.50, 0.45, 0.40`; default `0.60, 0.60, 0.60`. Text used is the material name plus `surfacetype`, so e.g. `surftype_metal` gives the metal row. [code]
- ~~Glass placeholder `kk_glass_1_ng` gets the glass tint from 8d, which overrides the placeholder RGB~~ → the two values live in different layers: `materials.json` keeps `placeholder_rgb` = the glass rule colour `[0.6,0.75,0.8]`, while the glTF `baseColorFactor` uses the 8d glass tint `[0.78,0.86,0.9,0.22]` (2026-11-27 comparer, [data]: reference `materials.json` and glb for `kk_glass_1_ng`). Check against ch8 reference glb: the 4 ch8 placeholders match with those values (2026-11-17 compare; re-verified 2026-11-27).

### 8d. glTF PBR mapping (`tew_gltf_export.py` `matidx`)
| glTF slot | source | value |
|---|---|---|
| `pbrMetallicRoughness.baseColorTexture` | `<safe>_d.png` (VT diffuse, or transmap for glass and cut-out cards) | factor becomes `[1,1,1,1]` when a texture exists |
| `baseColorFactor` (no texture) | `placeholder_rgb` + alpha 1.0 | section 8c |
| `metallicFactor` | constant | 0.0 (glass 0.0) |
| `roughnessFactor` | constant | 0.9; glass 0.05 |
| `normalTexture` | `<safe>_n.png` | top level of the material, not inside `pbrMetallicRoughness` (`tew_gltf_export.py` l.378-383; 406 of 406 in the ch8 reference glb). **Present when the file exists, not when the decl has a `bumpmap`**: the writer calls `find_tex(name, "_n.png")` (l.320-327, case-insensitive file lookup). Ch9 reference: 723 slots, and the rule agrees with the slot on all 764 materials (2026-11-18, E2E test A pass 2; the 15 materials with no `bumpmap` still get a slot). No scale key. The PNG is already glTF/OpenGL green-up (`vt_extract.py` inverts G) |
| specular `_s.png` | `extras.specularTexture` only | not wired into PBR; `--spec-ext` adds `KHR_materials_specular` (RGBA copy: `Image.open(_s.png).convert("L")` gives the 8-bit grey L, written as RGB 255 with A = L, named `<_s name>_a.png`; `tew_gltf_export.py` l.329-340 (2026-11-25, cold-read resolver, second pass)) |
| `doubleSided` | constant | `true` on every material |
| `alphaMode` | glass | `BLEND`, factor `[0.78,0.86,0.9,0.22]` (or `[1,1,1,0.45]` with a texture), roughness 0.05. Test is `"glass" in k and "frame" not in k` with k = lowercase material name only; `surfacetype` is not used (`tew_gltf_export.py` l.391-398; 2026-11-17) |
| `alphaMode` | transmap glass (not frame) | `BLEND` with its own alpha, factor `[1,1,1,1]`. **This second branch only fires when `extras.transmap` is set and a `baseColorTexture` exists** (`tew_gltf_export.py` l.403-411); it does not override the glass heuristic for a VT-textured pane. A 2026-11-27b rebuild applied it to `kt_glassdirt_00_ng` (which has a VMTR rect, no `transmap`) and wrote `[1,1,1,1]` against the reference's `[1,1,1,0.45]`; the other two glassdirt materials (`sd_glassdirt_00_ng`, `jn_cityglass_00_ng`) failed the same way. [code, l.391-411; data, ch9 reference glb] |
| `alphaMode` | transmap other | `MASK`, `alphaCutoff` 0.5 |
| `emissiveTexture` | `<safe>_e.png` (or the base texture for screens) | `emissiveFactor` clamped 0..1; `KHR_materials_emissive_strength` when strength > 1. Factor = decl `color` RGB, or [1,1,1] when the decl has none; strength = max channel when that is above 1, and the factor is divided by it (`emissive_tex.py` l.191-194). The texture is decoded by `transmap_tex.decode`, so ~~an R8 `_i` map is decoded wrongly~~ → an R8 `_i` map was decoded wrongly until c81e2c0 (2026-11-18); it is now decoded as grey RGBA (MAPF-OI-46; `bimage.md` s.12) (2026-11-24, review). `tew_gltf_export.py` l.416-447 |

- **`alphaCutoff` is written only on a MASK material** (value 0.5); OPAQUE and BLEND materials omit the key (2026-11-28 builder GUESS; ch9: the 30 MASK materials carry 0.5, the 734 OPAQUE/BLEND carry none). [code, `tew_gltf_export.py` l.415; data, ch9 reference glb]

- **`emissiveFactor` is written only when an emission texture was found; it is absent on the other materials** (glTF's default is `[0,0,0]`). The fresh ch9 reference has 30 `emissiveFactor` fields and 734 absent; a 2026-11-27b rebuild wrote an explicit `[0,0,0]` on all 734, which is semantically identical but not field-identical to the reference (TOLERATED in the comparison, `map_06` row 9). [code, `tew_gltf_export.py` l.416-447; data, ch9 reference glb]

Sampler: one sampler for all images: `magFilter 9729` (LINEAR), `minFilter 9987` (LINEAR_MIPMAP_LINEAR), `wrapS` and
`wrapT 10497` (REPEAT). Images are PNG, referenced by relative URI (`--texture-mode uri`). `[l.332-336, 357-360]` The sampler is added with the first texture, and `images`/`textures`/`samplers` are written only when at least one image exists, so a run with no textures (`--textures off`, or every texture lookup missing) has none of the three keys (`get_texture` l.333-334, `if images:` l.578; 2026-11-25, map_03 rebuild comparison: the ch8/ch9 `--textures off` reference glbs carry no samplers or images).

Colour space: no conversion is applied anywhere. The diffuse PNG holds the source bytes (box mips, no gamma). The glTF 2.0 spec
treats baseColor textures as sRGB, which the exporter relies on [assumption from the glTF spec, not re-checked here]. `[virtual_textures.md 7; l.332-359]`

Missing-page fill (VT only): diffuse 128 grey; normal (128,128,255); spec 128. `[vt_extract.py l.307-311]`

### 8e. Material extras as coded (`tew_gltf_export.py` `matidx`, l.369-447; pass 2, 2026-11-18)
Every material gets the same extras object (`extras`), added after the PBR block. Checked against the ch9 reference glb: 764 materials, 0 disagreements on each key below except where marked.
- **Always present (value may be null):** `diffusemap`, `specularmap`, `bumpmap` (decl string or null), `wrap` (float from the decl's `wrap` parameter, else **null**: `build_materials.py` l.241 `as_float`, l.256; ch9: `1.0` on 195, `null` on 569), `vmtr` (`{atlas,x,y,w,h}` or null), `has_decl` (bool). Written as keys even when the value is null (`tew_gltf_export.py` l.369 keeps every key present in the material record).
- **`transmap`:** only when the decl has `transmap` or `transmissionmap` and the material has no `vmtr` (ch9: 34).
- **`specularTexture`:** `{index, texCoord: 0, file}` when `<safe>_s.png` exists. `file` is the **basename** (`os.path.basename(ps)`, l.385), e.g. `models__envobjects__kakiuchi__kk_mirrorpanel_00_ng_s.png`; `index` is the glTF texture index (`get_texture`, l.329-359). Ch9: 723.
- **`transparent`** (string, glass only; test `"glass" in k and "frame" not in k`, k = lowercase material name, unless `--opaque-glass`): `"glass heuristic (--opaque-glass to disable)"` when the material has no transmap-with-base-texture (heuristic line l.401); `"transmap alpha (BLEND)"` when it has a transmap and a base texture (l.411). Ch9: 4 + 4 = 8 materials, names `kt_glassdirt_00_ng`, `sd_glassdirt_00_ng`, `jn_cityglass_00_ng`, `kk_glass_1_ng` (heuristic) and `sd_glass_00_ng`, `sd_glass_00c_ng`, `light_glass_00b_ng`, `light_glass_00_ng` (transmap alpha). **No other value exists.**
- **`alpha`:** `"transmap cut-out (MASK)"` for a non-glass transmap material with a base texture (l.415; ch9: 30).
- **`emission`:** object with exactly nine keys, written when an emissive texture index is set (dict l.433-443; ch9: 30, including the `screen` source `materials/video/binkvideo_blend`, which has `texture: null` because the base texture is reused): `source`, `decl_color_rgb`, `decl_color_alpha`, `texture`, `texture_package`, `strength` (float, default 1.0), `addprogram`, `materialmap`, `transmap`.
- **`emission` value types (2026-11-25, cold-read resolver) (`emissive_tex.py` l.145-197, `tew_gltf_export.py` l.433-443):** `source` is the string `add`, `i-map` or `screen`; `decl_color_rgb` a list of 3 floats or **null when the decl has no `color` key - not the default `[1,1,1]`** (the `[1,1,1]` default is the emission `factor`/glTF `emissiveFactor`; ~~19 of 30 ch9 emissions have `decl_color_rgb: null`~~ → **24 of the 30 ch9 emissions are null and 6 numeric**; 19 was the number of nulls the 2026-11-27 build wrote as `[1,1,1]`, not the null count (2026-11-28 comparer, reused ch9 reference glb) [data, fresh reference glb; code, `emissive_tex.py` l.59-63, l.148, l.191]); `decl_color_alpha` a float or null; `texture`, `texture_package` strings (`texture` null for `screen`); `strength` a float rounded to 6 places; `addprogram`, `materialmap`, `transmap` are the decl's own strings as written (`addprogram basicadd` gives `"basicadd"`) or null when the decl has no such key; a `screen` entry has none of the three, so they are null. `emission.json` also stores `stageprogram`, `texture_file`, `texture_entry`, `texture_name`, `cross_package`, `factor` and `size`; these do not go into the glb extras. `texture_name` is the **package entry name as stored**, e.g. `generated/textures/materials/etc/add_tex_00_add.bimage`, not the decl's short texture key (`emissive_tex.py` l.198; [data, 2026-11-27 comparer]); a rebuild that writes the short key into `emission.json` still matches the glb but not this field. PNG file names for transmap and emission come from `name.replace("/", "__")` (`transmap_tex.py` l.88, `emissive_tex.py` l.147), unlike the VT `safe_name` (map_export.md s.6; no ch8 difference). Materials whose texture is missing from every package, or whose texture decodes to all zero, get no `emission.json` entry (they are listed under `stats.missing_texture` and `stats.black_texture`), so they are not among the 326.
- **`emission` value rules (2026-11-18, E2E test pass 3; `emissive_tex.py` l.157-197).** `texture` = the decl bimage name as written (`transmap` for `add`, `materialmap` for `i-map`); null for `screen`. `texture_package` = the package whose `.bimage` was used (`hit["package"]`, chapter package first); for `screen` it is the **chapter package name** (l.157-158), not null. `strength` = max colour channel when above 1, else 1.0 (l.191-192). `decl_color_rgb` / `decl_color_alpha` = the decl colour's first three and fourth components, null when the decl has no colour. ch9 reference: 30 emission objects, one `screen` (`materials/video/binkvideo_blend`, `texture_package` `the_cruelest_intentions`). Rebuild pass 3 wrote null there (defect, see the pipelines E2E pass 3 block).
- **Texture index order:** indices follow the order in which `get_texture` first sees each file (material by material: base, normal, specular, emissive). A normal slot written for a material therefore moves the indices of every later texture. Index-only differences in `specularTexture` are a consequence of that, not a content difference.
- **Samplers:** one sampler, as in s.8d.

(There is no section 9: numbering runs 8e, then 10; 2026-11-24, review.)

## 10. Which name keys the decl for a submesh (E2E test A, 2026-11-18)
- **LMB (`.bmodel`) submesh**: the submesh name in the LMB is the material path itself (`models/envobjects/.../kn_picframe_10_ng`). All 1,516 LMB submeshes in chapter 9 that the reference writes carry a path-style name that is a decl key [data, reference glb].
- **MD6 (`.md6mesh` / `.bmd6model`) submesh**: the submesh name is an LWO surface name with no decl (`Mesh`, `body`, `body_model__`, `fixed`, `attach_em00_model`). The decl key is the submesh's `material` field, a path such as `models/envobjects/kanouchi/mansion/kn_cabinet_00_ng`. All 75 MD6 submeshes in chapter 9 carry a path there, and the reference uses that path as the glTF material name [data, reference glb; rebuild `build.py` l.217 `s.get("material", s["name"])`].
- So the 72 "no decl" names in `BUILD_LOG.md` B1 are MD6 surface names. They are not LMB material-table lookups, and the LMB material table after the submeshes is not needed for chapter 9. The rule is: `key = s["material"] if kind == "md6" else s["name"]`, then the decl lookup on that key.
- The rebuild loaded decls by `s["name"]` for every kind (`stage3.py` l.37-41), so MD6 materials never reached the decl lookup: 27 chapter-9 materials were placeholders with `has_decl: false` that the reference textures [data, E2E A]. Fixing this key removes 27 of the 35 rebuilt placeholders.
- ~~Open: the decl lookup order (chapter package first, then the global index, G1) is not needed for ch9 (all keys were found in `the_cruelest_intentions`); still unverified for other chapters.~~ → settled by the code: chapter package only, no global lookup (s.8a, 2026-11-25, cold-read resolver, `build_placements.py` l.398-414). Whether a material that has no decl in its chapter package but one in another would be textured by the game is not checked [assumption].
