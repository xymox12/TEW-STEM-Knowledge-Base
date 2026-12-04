# Rebuild gap audit: map exporter (tew_map_export, package to glb)

Phase 1 of the map-rebuild task, 2026-11-17. Done from the KB only (STATUS, formats/tangoresource, entitysource,
models, decl_material, lights, probes_envareas, bimage, virtual_textures, engine/layers_state, pipelines/map_export,
pipelines/viewers). The code in `Command_console\tew_map_export\scripts\` was not read at this stage.

Each gap is one point where a rebuilder would have to guess. Phase 2 status is added at the end of each line:
`FILLED -> <file> s.<n>` (answer written to the topic file), or `UNKNOWN` (not in code either, or only in code too
large to describe). Texture import is out of scope and not listed.

## A. Package container and names (tangoresource.md)

- G01 Head name table: meaning of `nameA`, `nameB` and the `hash` word, and which one is the resource path. Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (head skipped; LE name lengths unused)
- G02 Data directory: the "(c3 + c4) entries" 2-byte offset tables are not described. Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (directory layout; pool starts at 24+2*(c3+c4))
- G03 Directory entries: `nameIdx` base (0 or 1) and whether it indexes the directory pool or the head table. Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (nameIdx 0-based into the pool)
- G04 Name pool text encoding (ASCII, Latin-1 or UTF-8). Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (NUL-terminated latin-1 names)
- G05 Payload decode: stored when `compSize == uncompSize`, else raw deflate `-15`. Already in the doc. Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (code checked)

## B. Entity table (entitysource.md)

- G06 Record end: is the end mark at `class start + size2` exactly, or relative to another point? Status (Phase 2): FILLED -> formats/entitysource.md s.8 (end mark at class_off + size2)
- G07 Second transform: position of the `2` tag relative to the schema block, and how the schema block is skipped. Status (Phase 2): FILLED -> formats/entitysource.md s.8 (tag BE u32 == 2 directly after the entityDef value); class-schema block still not decoded (MAPF-OI-07)
- G08 Spawn-arg pairs: where they start (after the `entityDef` pair and schema block?) and where they end. Status (Phase 2): UNKNOWN in this pass (spawn-arg pair bounds not traced; MAPF-OI-07)
- G09 `_find_prefix()` search rule after probe-area end marks (the u16 array length and search step). Status (Phase 2): FILLED -> formats/entitysource.md s.8 (_find_prefix: 600 bytes, then 0x20000)
- G10 Which spawn-arg keys carry model paths (`.lwo`, `.md6`, `lodmodel`, etc.). The doc says "found by scanning strings". Status (Phase 2): FILLED -> formats/entitysource.md s.8 (string scan, MODEL_EXTS, cut at extension, dedupe)
- G11 Full non-render class list and class-prefix rules (`idInfo`, `idSound`, triggers, targets, particles, volumes, NPCs). Status (Phase 2): FILLED -> pipelines/map_export.md s.5 (KEEP_CLASS and FAN/VEG rules; exclusion tuple). Full class list of non-render classes is in build_placements.py
- G12 Name field: whether the trailing `0x00` is included in `nameLen`. Status (Phase 2): FILLED -> formats/entitysource.md s.8 (NUL not counted in name length)

## C. Mesh formats (models.md)

- G13 LMB header and material table: where the first submesh starts and how the submesh count is stored. Status (Phase 2): FILLED -> formats/models.md s.4a (BE numSubmeshes at offset 8; per-submesh layout)
- G14 LMB 40-byte submesh metadata: offsets of vertex count, index count, `flags` (31/543) and the second-header `marker`. Status (Phase 2): FILLED -> formats/models.md s.4a and s.1a (BE marker/vcount/icount/flags, then 40-byte meta)
- G15 LMB endianness of vertex floats and u16 indices (not stated). Status (Phase 2): FILLED -> formats/models.md s.4a (BE f32 vertices, BE u16 indices)
- G16 LMB occluder-submesh identification rule (how the exporter drops them). Status (Phase 2): FILLED -> formats/models.md s.4a (skip_material and non-finite skip)
- G17 LMB vertex bytes 23, 24-27 and 28-31 (tangent and colour use). Status (Phase 2): OK, not needed (tangent and colour not exported)
- G18 MD6 vs LMB unit relation: is an md6 placed with the same `/128` as an LMB? Status (Phase 2): PARTLY -> pipelines/map_export.md s.11 (build_mesh applies /128 to meshes); whether MD6 goes through the same path was not traced. MAPF-OI-16 open
- G19 MD6 material binding: which material path (per submesh) maps to which decl, and whether the decl or the submesh path is used. Status (Phase 2): FILLED -> formats/models.md s.4b (per-submesh LE material path; material table)

## D. Model resolver (entitysource.md s.6, models.md s.2e)

- G20 LMB candidate order: base name vs `_ng` vs `_l1/_l2/_l3`. The doc says both "try `_ng` then `_l1..`" and "prefers `_ng` / base over `_l1..`". Status (Phase 2): FILLED -> formats/entitysource.md s.6 item 1 (order base, _ng, _l1, _l2, _l3; _pick_entry). Contradiction resolved
- G21 Decl fallback: `model` or `lodmodel[n]`, and which `n` is chosen. Status (Phase 2): UNKNOWN in this pass (lodmodel[n] choice not traced)
- G22 Twelve duplicate basenames (decl under `environment/st/` and LMB under `models/`): which one wins. Status (Phase 2): PARTLY -> pipelines/map_export.md s.6 (basename cache collision, MAPF-OI-41); which entry wins for the 12 duplicates (MAPF-BF-07) is covered by the resolver order
- G23 Exact string rewriting: `.lwo` to `generated/models/...bmodel`, `.md6` to `.bmd6model`, extension and prefix rules. Status (Phase 2): FILLED -> formats/entitysource.md s.6; generated path rule in export_save_area_obj.py l.154-155 (.md6 to generated/models/...bmd6model)

## E. Materials and textures (decl_material.md, virtual_textures.md, bimage.md)

- G24 Decl grammar: brace nesting, separators (tab or space), comments, quoting, the `materialmap`, `addprogram`, `color`, `usevirtualmapping` forms. Status (Phase 2): FILLED -> formats/decl_material.md s.8a (tokenize, parse_brace, parse_block)
- G25 glTF PBR mapping for metallic, roughness and occlusion (not stated; no spec or power input stated). Status (Phase 2): FILLED -> formats/decl_material.md s.8d and pipelines/map_export.md s.11 (metallic 0, roughness 0.9 default)
- G26 Diffuse, normal, specular to glTF slots: diffuse to baseColor, bump to normal (green flipped), specular `_s` not wired. Status (Phase 2): FILLED -> formats/decl_material.md s.8d (code checked)
- G27 sRGB vs linear handling for baseColor and emissive textures (the KB says "source sRGB bytes stored as they are"). Status (Phase 2): UNKNOWN (tagged assumption only: decl_material.md s.8d; whether the exporter converts is not confirmed)
- G28 VT rect to page addressing: page = rect / 120, mip scaling `>> m`, grid origin. Status (Phase 2): FILLED -> formats/virtual_textures.md s.9 (rect to pages, s = 120 << mip)
- G29 Rect assembly: how pages are cropped (4 px border) and stitched for a rect spanning several pages, and the edge rule. Status (Phase 2): FILLED -> formats/virtual_textures.md s.9 (4-px border crop, mosaic, crop)
- G30 Page lookup: scan of `0xCABFED04` records keyed by (mip, x, y), and the index-cache format. Status (Phase 2): FILLED -> formats/virtual_textures.md s.9 (record scan, npz index cache; pages_index.py)
- G31 JPEG-XR page decode (the 0x60000 output). The KB only offers the emulator route (`FUN_1402DD2C0` under Unicorn). A standalone JPEG-XR decoder is not described. Status (Phase 2): UNKNOWN, code only (emulator route tew_page_emu.py; a standalone decoder is not described). See section 2 item 1
- G32 Plane recovery: YCoCg diffuse, DXT5nm normal, specular = composed R, power = composed G (assumed), N2/N3 not decoded. Status (Phase 2): FILLED -> formats/virtual_textures.md s.9 (channel formulas; power, N2, N3 not written)
- G33 `--textures half` for standalone `.bimage` (transmap, emission): which mip is taken, and the decode path for BC1 vs BC3 by `f21`. Status (Phase 2): FILLED -> formats/bimage.md s.11 (mip choice) and pipelines/map_export.md s.1.3 (half = mip 1, full = mip 0)
- G34 STALE/CONFLICT: decl_material s.3a says BC1 vs BC3 is decided from record size and gives `0x1C` as a format code; bimage.md says `0x21` is the codec and `0x1C` is `numLevels`. Status (Phase 2): FILLED -> formats/decl_material.md s.3a corrected to bimage.md (0x21 = codec, 0x1C = numLevels)
- G35 Emission texture build (`<mat>_e.png`) from `*_add` `.bimage`: which channels, alpha handling, and the scale used for `emissiveFactor`. Status (Phase 2): FILLED -> pipelines/map_export.md s.4.2 (RGB only, zero reject, factor and strength)
- G36 Emission `_i` rule: exact name filter for "light/sign names". Status (Phase 2): FILLED -> pipelines/map_export.md s.4.2 (EMISSIVE_NAME list, l.42-44)
- G37 Glass and alpha: `alphaMode` choice, cutoff and alpha source for transmap glass and for MASK cards (0.5). Status (Phase 2): PARTLY -> pipelines/map_export.md s.11 (BLEND for glass, MASK cutoff 0.5). Alpha source for transmap not traced: UNKNOWN
- G38 glTF sampler, wrap, doubleSided and texture-mode (uri or embed) rules. Status (Phase 2): FILLED -> pipelines/map_export.md s.11 (REPEAT sampler 9729/9987/10497, doubleSided, texture mode)
- G39 Placeholder rule: `placeholder_rgb` value and the materials that get it. Status (Phase 2): FILLED -> formats/decl_material.md s.8c (PLACEHOLDER_RULES)

## F. Lights (lights.md, map_export.md s.4.3)

- G40 Package `idLight` offsets: the layout is from the save snapshot and is assumed to match the package. Status (Phase 2): FILLED -> formats/lights.md s.8 (offsets as coded). Match with the save snapshot is still an assumption
- G41 `idProp_MoveableLight` field decode (lightInfo from entityDef). Status (Phase 2): FILLED -> formats/lights.md s.8 (moveable lightInfo regex and keys)
- G42 Invalid-light thresholds: "96 radius implausible, 12 colour implausible, 15 colour unreadable" with no numeric limits. Status (Phase 2): FILLED -> formats/lights.md s.8 (radius 0<v<8000 nulled; colour max>1000 and radius (1e-3,1e6) dropped)
- G43 `lightCenter` frame and the rotation applied to it. Status (Phase 2): FILLED -> formats/lights.md s.8 and open-item strike (Aᵀ·lightCenter); not confirmed in game (MAPF-OI-18)
- G44 Parked-off group size: 208 (category sum) vs 215 (provisional). Status (Phase 2): UNKNOWN as a fixed number: the count is data-dependent (VER-02, MAPF-OI-21). The rule is in lights.md s.8
- G45 Spot inner cone: the KB says `inner = outer - penumbraAngle`, and the script option `--spot-inner-frac` (default 0.6) suggests another rule. Status (Phase 2): FILLED -> pipelines/map_export.md s.4.3 (penumbra when > 0, else outer x 0.6; tew_lights.py l.41-42, 272)
- G46 Decay mapping (`falloffExp` clamped 0.5 to 4, to `extras.decay`). Status (Phase 2): FILLED -> formats/lights.md s.8 and pipelines/map_export.md s.4.3 (falloffExp clamp 0.5 to 4)
- G47 Intensity scale 20 and the unit reading (candela, lux). Status (Phase 2): FILLED as a tool constant (intensity = max x 20); physical calibration not established (MAPF-OI-19)

## G. Vegetation (map_export.md s.4.5)

- G48 `EXT_mesh_gpu_instancing` attribute layout: TRANSLATION, ROTATION (quaternion or matrix) and SCALE; how the 3x3 axis is decomposed. Status (Phase 2): FILLED -> pipelines/map_export.md s.4.5 (TRANSLATION VEC3, ROTATION VEC4 xyzw, SCALE VEC3; column-norm scale)
- G49 Which transform the vegetation record uses (header or second transform) and where the 1.8 def scale is applied. Status (Phase 2): FILLED -> pipelines/map_export.md s.4.5 (entitydef scale baked into axis rows; not applied twice)

## H. Coordinates, units and transforms (entitysource.md s.4, models.md s.1d)

- G50 Y-up matrix used in the glb (`YUP @ [M^T | origin/128]`). The viewers use `(x, z, -y)`, the exporter's matrix is not written out. Status (Phase 2): FILLED -> pipelines/map_export.md s.11 (YUP @ [axisᵀ | origin/128], column-major)
- G51 Units: `/128` gives glTF units; whether one glTF unit is one metre is not established. Status (Phase 2): UNKNOWN (one glTF unit = 1 metre is not established; /128 is the only verified factor)
- G52 Axis baked into node or into vertices; mesh cache key (path only, or path plus transform). Status (Phase 2): FILLED -> pipelines/map_export.md s.11 (mesh shared per basename, transform in node); cache key is basename only (bug, s.6)
- G53 Duplicate rule (same mesh, position and rotation): tolerance. Status (Phase 2): FILLED -> pipelines/map_export.md s.5 (basename, origin 0.1, axis 0.001; build_placements.py l.373-374)
- G54 `render_scale_from_decl`: which decl path and lookup rule (renderModelInfo only). Status (Phase 2): FILLED -> build_placements.py l.85 (render_scale_from_decl, renderModelInfo only); formats/entitysource.md s.4b
- G55 Ceiling fan selection rule (name or model match, class `tngFuncKeyframed`). Status (Phase 2): FILLED -> pipelines/map_export.md s.5 (FAN_CLASS, FAN_RE l.59-60)

## I. glb assembly (map_export.md s.1.4, s.3)

- G56 Node hierarchy and names: layer groups, `foliage`, `lights`, moveable light parented to prop node, and the `extras` key list. Status (Phase 2): PARTLY -> pipelines/map_export.md s.11 (layer split, foliage parent, extras keys). Lights group and moveable-light parenting not traced
- G57 Normal map: `normalScale.y = -1` is a viewer workaround for three.js (no TANGENT). A glTF consumer needs no such step. Status (Phase 2): UNKNOWN for the glb (whether normalScale.y = -1 is kept). Viewer behaviour is in MAPP-12 (keep it, no TANGENT)

## J. Driver, cache and discovery (map_export.md s.1.2 to s.1.3)

- G58 `STEP_VERSIONS` values and cache-key composition (what is hashed per step). Status (Phase 2): FILLED -> pipelines/map_export.md s.1.3 (SCRIPT_INPUTS, STEP_VERSIONS, code_signature)
- G59 Package content key: "size plus sha256 of header and entry table". Length of header read is not stated. Status (Phase 2): FILLED -> formats/tangoresource.md s.8 (SHA-256 over size, head, directory, entry offset and count)
- G60 Chapter to package table (14 packages, 15 chapters, inner_recesses for 4 and 5). Status (Phase 2): FILLED -> formats/tangoresource.md s.5, pipelines/map_export.md s.2

## K. Validation (map_export.md s.1.2 step 9, s.2)

- G61 `validate_glb` check list and tolerances. The KB gives only the result ("0 errors"). Status (Phase 2): PARTLY -> pipelines/map_export_rebuild.md step 13 (structural checks named; per-check tolerances not traced)
- G62 Expected counts per chapter: placements, lights, emissive, placeholders, vegetation. Status (Phase 2): FILLED -> pipelines/map_export.md s.2, s.4.2, s.4.3
- G63 Name-pool self-test: 29 of 29 packages (validate_tango_names). Status (Phase 2): FILLED -> formats/tangoresource.md s.3

## L. Stale or conflicting statements (must be corrected in the KB, not only in this list)

- X01 decl_material s.3a: record-size rule and `0x1C` format code. CORRECTED in Phase 2 (see G34).
- X02 Placeholder causes sum 170 vs final 160 (decl_material s.6, open).
- X03 Light count 5,758 (save_free) vs 5,764 (fileroom review), not reconciled (lights s.5).
- X04 Parked-off 208 vs 215 (see G44).
- X05 Map-export README §3a total 80,007 vs 80,034 (map_export s.2.1, corrected in KB).
- X06 `--light-scale` 0.5 in an old README vs 20 in code (map_export s.3, corrected).

## Section 2. Known "code only, too large to describe" candidates (to confirm in Phase 2)

1. [UNKNOWN] JPEG-XR page decoder inside `EvilWithin.exe` (`FUN_1402DD2C0`), run through `tew_page_emu.py` under Unicorn. Reimplementing it means writing a JPEG-XR decoder for this variant. The KB has the header and plane layout only.
2. [FILLED] LMB and MD6 reader details: written in formats/models.md s.4a and s.4b, so not code-only.
3. [FILLED] Decl parser grammar: written in formats/decl_material.md s.8a.

## Section 3. New findings from Phase 2 (code, 2026-11-17)

- N01 **Cache collision (bug, open MAPF-OI-41)**: LMB cache and glb mesh lookup are keyed by basename only. Four basenames have two LMB entries; 12 of 80,034 placements draw the wrong mesh. Validator cannot see it. See pipelines/map_export.md s.6.
- N02 **Decl-follow branch in `extract_lmb` is dead code** (`_pick_entry` requires the LMB magic). Open MAPF-OI-42. See formats/entitysource.md s.6 item 3.
- N03 **bimage codec rule**: exporter chooses BC1 or BC3 by record size; a stale code comment still gives the old rule. Open MAPF-OI-43. See formats/bimage.md s.11.
- N04 **Texture name escaping mismatch** (`safe_name` in vt_extract vs `replace("/", "__")` elsewhere). No effect on chapter 6. Open MAPF-OI-44. See pipelines/map_export.md s.6.
- N05 **Stale root copy** `$CC/tew_lights.py` (VER-01) and the lights_off count (VER-02) are already in the registry. This pass did not re-check either one; the rebuild guide uses the tew_map_export copy.

## Phase 2 totals

- Gaps: 63. FILLED 50, PARTLY 5, UNKNOWN 7, OK 1 (computed from the status lines above).
- Code-only items still too large to describe: the JPEG-XR page decoder (G31). It stays UNKNOWN; the rebuild route is the emulator in tew_page_emu.py.
