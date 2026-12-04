# Glossary

Terms used across the KB, in the order a reader meets them. Each entry names the file where the term is first defined or used in full. Evidence tags as in [README.md](README.md).

| Term | Meaning | Where |
|---|---|---|
| `.tangoresource` | Package container: header, name pool, directory, payloads (zlib or stored) | [formats/tangoresource.md](formats/tangoresource.md) |
| name pool | The string table inside a package directory, read by `Package._parse_string_pool` | [formats/tangoresource.md](formats/tangoresource.md) s.8 |
| entry table | 16-byte BE records `{nameIdx, offset, compSize, uncompSize}`, one per payload | [formats/tangoresource.md](formats/tangoresource.md) s.3 |
| `.bimage` | Texture payload, codec by `f21` | [formats/bimage.md](formats/bimage.md) |
| `.vmtr` | VT rect index: material to rect in the atlas | [formats/virtual_textures.md](formats/virtual_textures.md) s.1 |
| `.pages` | VT atlas: records of ~~JPEG-XR~~ pages, one page per record (2026-11-19: the codec is not JPEG-XR, see page record) | [formats/virtual_textures.md](formats/virtual_textures.md) s.2 |
| page record | ~~0x80-byte header area plus JPEG-XR codestream~~ → one 128 x 128 VT page: 0x28-byte head (magic `0xCABFED04`, version 4, four child offsets and sizes in 0x40 units, x/y/mip), 64-byte page header (QP bytes, flags, segment lengths, fallback colours), then up to seven plane segments; 0x40-aligned, no size field (2026-11-19) | [formats/virtual_textures.md](formats/virtual_textures.md) s.2.2, s.2.4 |
| page decode (~~JPEG-XR page decode~~) | The game's own routine at `0x1402DD2C0`, run under Unicorn by `tew_page_emu.py`; writes six 128 x 128 slots | [formats/virtual_textures.md](formats/virtual_textures.md) s.4, s.9 |
| slot n | The n-th 0x10000-byte 128 x 128 RGBA block of the page decode output (`out + n*0x10000`); slot 1 = YCoCg diffuse | [formats/virtual_textures.md](formats/virtual_textures.md) s.4 |
| YCoCg | Luma / orange chroma / green chroma colour space of the VT diffuse. Slot 1 holds R = Co, G = Cg (each +128), A = Y; RGB via `t = Y - Cg`, `R = t + Co`, `G = Y + Cg`, `B = t - Co` | [formats/virtual_textures.md](formats/virtual_textures.md) s.4, s.9 step 7 |
| 4:2:0 | Chroma subsampling: one Co and one Cg sample per 2 x 2 texels. The VT diffuse macroblock (4 Y + 1 U + 1 V 8 x 8 blocks per 16 x 16) is 4:2:0, which caps re-import quality | [formats/virtual_textures.md](formats/virtual_textures.md) s.4a |
| QP | Quantisation parameter, 1-100, in page header bytes 0 (Y) and 1 (chroma) for the diffuse; sets the dequant table; 100 = finest | [formats/virtual_textures.md](formats/virtual_textures.md) s.4a |
| segment 0 | The diffuse plane segment of a page record (`+0x68`, length at page-header `+0x0a`) | [formats/virtual_textures.md](formats/virtual_textures.md) s.2.4 |
| B7 | The atlas route for texture re-import: keep the material virtual, re-encode segment 0 of its pages, repack `common_vmtr.pages`. The working pipeline since 2026-11-19 | [pipelines/texture_import.md](pipelines/texture_import.md) s.0 |
| B1-B8f | The decl variants of the `usevirtualmapping 0` route; load-only: they hung with our old `Z_FINISH` streams (fixed), and the decl maps are not sampled (TEX-T35) | [experiments/texture_import_tests.md](experiments/texture_import_tests.md) s.2b |
| repack | Rewriting the whole atlas with changed records in the same order, links, child sizes and file length rewritten | [formats/virtual_textures.md](formats/virtual_textures.md) s.2.5 |
| insert-at-position | Replacing a package payload with a larger one in place, shifting later payloads and offsets, keeping the entry table sorted | [formats/tangoresource.md](formats/tangoresource.md) s.9 |
| materialmap | Material decl image key (the `_i` map, R8 in 5,266 of 5,285 uses, `formats/bimage.md` s.4); its image carries role bit `0x20` | [engine/resource_loading.md](engine/resource_loading.md) s.8a |
| core / border | A VT page is 128 px; 4 px border on each side; 120 px core | [formats/virtual_textures.md](formats/virtual_textures.md) s.9 |
| LMB | Static mesh format (`\x18LMB` magic) | [formats/models.md](formats/models.md) s.4a |
| MD6 / `.bmd6model` / `.md6mesh` | Animated mesh format (`\x1a6MM` magic); character meshes are `.bmd6model` | [formats/models.md](formats/models.md) s.4b, [formats/character_rig.md](formats/character_rig.md) s.13.1 |
| decl | Text declaration in the package (`generated/decls/...`): material, entityDef, md6def, env | [formats/decl_material.md](formats/decl_material.md) s.8a |
| entityDef | Decl that gives a class's default model, light and render settings | [formats/entitysource.md](formats/entitysource.md) s.6 |
| entitysource | Per-chapter table of placed entities (class, transform, models) | [formats/entitysource.md](formats/entitysource.md) |
| placement | One placed entity in the glb: name, model, origin, axis, layers | [pipelines/map_export.md](pipelines/map_export.md) s.4 |
| idLight | Light entity class; per-instance fields in the save snapshot | [formats/lights.md](formats/lights.md) s.1 |
| parked (`lights_off`) | Light exported with `startOff` true: the viewer never enables it | [formats/lights.md](formats/lights.md) s.8 |
| large fill | Light whose raw radius is above 8,000 render units; parked | [formats/lights.md](formats/lights.md) s.8 |
| falloffExp | Light falloff exponent; clamped to [0.5, 4] for `decay` | [formats/lights.md](formats/lights.md) s.1, s.8 |
| render units | Engine units; 128 render units = 1 map unit (glTF unit) | [formats/character_rig.md](formats/character_rig.md) s.13.5 |
| YUP | Axis change `(x,y,z) -> (x,z,-y)` from engine Z-up to glTF Y-up | [pipelines/map_export_rebuild.md](pipelines/map_export_rebuild.md) step 12 |
| `bmd6model` slot | A skin joint's index in the permutation list (`8t-1` bytes) | [formats/character_rig.md](formats/character_rig.md) s.13.3 |
| IBM | Inverse bind matrix; one per slot (`8t` entries in code) | [formats/character_rig.md](formats/character_rig.md) s.13.5 |
| stored tree / stored parents | Parent array stored in the mesh at `0x5D + 40 x 8t` | [formats/character_rig.md](formats/character_rig.md) s.4 |
| assembly | A character built from parts (`pl0000` head, coat, legs) | [pipelines/character_export.md](pipelines/character_export.md) s.17.3 |
| attachment | Item mesh moved onto a socket joint (`AttachingItemList`) | [pipelines/character_export.md](pipelines/character_export.md) s.6, [formats/character_rig.md](formats/character_rig.md) s.13.7 |
| socket | Joint an item is attached to; first present of `attach_00`, `r_hand`, `attach_01`, `l_hand`, `origin` | [formats/character_rig.md](formats/character_rig.md) s.13.7 |
| grip | The item's chain root (topmost weighted joint), not the dominant joint | [formats/character_rig.md](formats/character_rig.md) s.13.7 |
| helper joint | Driven joint (sleeve, wrist, twist) computed from driver rotations | [formats/character_rig.md](formats/character_rig.md) s.6, s.13.9 |
| `helper_role` | Name rule for helper joints: `helper:normalmap` or `helper:other` or none | [formats/character_rig.md](formats/character_rig.md) s.13.6 |
| TRIAL | Trial angle (degrees) used by the hinge search in `rig_hinges.py` (30) | [formats/character_rig.md](formats/character_rig.md) s.13.8 |
| hinge | Joint rotation axis chosen by the hinge search; presets are per joint | [formats/character_rig.md](formats/character_rig.md) s.13.8 |
| BARY | The 7 barycentric sample points used by the coverage test (3 vertices, 3 edge midpoints, centroid) | [pipelines/character_export.md](pipelines/character_export.md) s.17.4 |
| HEADLESS | The 13 `pl0000` submesh names kept in the body-only export | [pipelines/character_export.md](pipelines/character_export.md) s.17.5 |
| legacy branch | Sebastian's old hand-built hierarchy file (`rig/hierarchy_stored.json`) | [pipelines/character_export.md](pipelines/character_export.md) s.17.5 |
| `SCRIPT_INPUTS`, `STEP_VERSIONS` | Map exporter cache tables: which scripts and which version number each step depends on | [pipelines/map_export.md](pipelines/map_export.md) s.1.3 |
| `file_sig` | Cache signature of a file: size plus mtime_ns | [pipelines/map_export_rebuild.md](pipelines/map_export_rebuild.md) step 13 |
| placeholder | Used material with no base-colour texture; the exporter writes a flat colour | [formats/decl_material.md](formats/decl_material.md) s.6 |
| fileroom | The chapter 6 room set used as the fly-through test scene | [pipelines/map_export.md](pipelines/map_export.md) s.4.3 |
| CP1, CP2, CP5 | Checkpoint labels from the 2026-11 character work; the documents are in `history/` | [pipelines/character_export.md](pipelines/character_export.md) s.9 |
| stage 5, 7, 8, 8b, 9 | Map-export work stages; prompts are in `history/claude_project/` | [history/claude_project/INDEX.md](history/claude_project/INDEX.md) |
| actor class | Entity class whose name starts with the `ACTOR` prefix; such records are kept even without a model (`character_table.py` `_records`, l.368-378) | [pipelines/character_export.md](pipelines/character_export.md) s.17.3 |
| GENERIC_HAIR, CONST_ROUGH | Character material tables in `prepare_export_textures.py` (l.78, l.88): hair and lash fallback values; constant roughness by key | [pipelines/character_export.md](pipelines/character_export.md) s.17.4 |
| WRIST_LIMITS | Wrist angle limits in `retarget_bvh.py` (dance bake, out of scope for the core rebuild) | [pipelines/character_export_rebuild.md](pipelines/character_export_rebuild.md) s.14 |
| `[code]`, `[data]`, `[static]`, `[assumption]`, `[open]` | Evidence tags | [README.md](README.md) convention 2 |
