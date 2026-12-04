# Save entity pipeline (TEW1 `instance*.zwei`)

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md).

This is the working offline placement pipeline. The package names the entity
source but does not ship its payload; the **save slot does ship the entity
table**, and it is a bare deflate stream.

## Two different `.zwei` files

| File | Contents |
|---|---|
| `inventory.zwei` | 4-byte MD5-reduced checksum followed by player/weapon/ammo/upgrade state. This is what `xymox12/The-Evil-Within-Checksum-Scripts` handles. |
| `instanceNNNN.zwei` | **bare RFC1951 deflate**, no checksum header. Decompresses to the serialized entity snapshot. |

The checksum repo is correct but out of scope for geometry: it does not contain
entity placements.

## What is in `instanceNNNN.zwei`

Decompressing the chapter-6 `QUICKSAVE` `instance8598.zwei` (1,000,669 B)
gives 9,900,287 B starting with:

```
1.1683.3
root/chapter/Losing_Grip_on_Ourselves
idWorldspawn
...
```

It contains one record per entity:

```
u32 LE class length
class name
3 x BE float   origin (render units)
9 x BE float   3x3 axis
u32 LE name length
entity name
...
entityDef
entityDef name
second origin / axis
model path(s)
layer name(s)
```

The first `QUICKSAVE` snapshot has **7,505 entities**, **4,472** of them with a
model path.

## Tools

### 1. Extract the entity table

```powershell
python parse_save_entities.py `
  --in "C:\Users\...\savegame\QUICKSAVE\instance8598.zwei" `
  --out-bin dump\saves\QUICKSAVE_instance8598.bin `
  --json dump\saves\QUICKSAVE_entities.json `
  --csv  dump\saves\QUICKSAVE_entities.csv
```

Filters:

```powershell
# one layer
python parse_save_entities.py --in ... --layer saveroom_fileroom

# one model
python parse_save_entities.py --in ... --model fileroom_body_ng

# a radius around the live chapter-start position (local units)
python parse_save_entities.py --in ... --min-origin=-4.5,7.1,0,22
```

Rows contain `name`, `class`, `entity_def`, `models`, `layers`,
`origin_render`, `origin_local`, `axis`.

### 2. Export a visual OBJ

```powershell
python export_save_area_obj.py `
  --save dump\saves\QUICKSAVE_instance8598.bin `
  --preset opening --center=-4.5,7.1,0 --radius=12 --no-ceilings `
  --out dump\saves\saveroom_visual.obj `
  --json dump\saves\saveroom_visual.json
```

`--preset opening` keeps the chapter-start layers, drops the inactive
`faveroom`/pickup variants and non-geometry classes. `--no-ceilings` removes the
roof so the room can be inspected from above.

Useful splits:

```powershell
# props only (no room shell)
python export_save_area_obj.py ... --exclude-model fileroom_body_ng `
  --out dump\saves\saveroom_props.obj

# room shell only
python export_save_area_obj.py ... --only-model fileroom_body_ng `
  --out dump\saves\saveroom_shell.obj
```

It resolves each saved model by basename in the chapter `.tangoresource`,
extracts the LMB, applies `world = axis * vertex + origin`, divides by 128 and
writes one `g` group per entity.

If props look mirrored, try `--axis-mode rows`. To remove thin cables/pipes,
use `--exclude-model switchcable,pipe,vent`. To keep the room shell when using
`--layer`, add `--keep-empty-layer` (the shell has no layer entry).

## Result for the chapter-6 `QUICKSAVE`

- Entity table: **7,505** rows, **4,472** with model paths.
- Saveroom export (`--preset opening --no-ceilings`, radius 12):
  **123 entities**, **109,816 verts**, **103,277 triangles**.
- Split outputs: `saveroom_props.obj` (122 entities, 88,758 verts) and
  `saveroom_shell.obj` (the `fileroom_body_ng` shell, 21,058 verts).
- Room shell `st07_levelsiart_func_siatic_10`, model
  `fileroom_body_ng.lwo`, bbox `-9.90..0.24, -0.06..8.71, -0.42..1.80` local.
- Props line up with the live dump:
  - `fileroom_hg_chair_0` bbox `-5.69..-5.42, 7.32..7.61`; live origin
    `(-5.56, 7.47)`.
  - `fileroom_maintable` bbox `-6.29..-5.29, 6.81..7.37`; live origin
    `(-5.79, 7.09)`.
  - `environment_st_cabinet_hg_medicalsherf_01_a_7` bbox
    `-4.49..-3.78, 4.99..5.22`; live origin `(-4.14, 5.12)`.

Top-down check: `dump/saves/saveroom_visual_topdown.png`.
Props-only check: `dump/saves/saveroom_props_iso.png`.

### Cleanup applied after the first export

- The earlier mixed export pulled inactive **`faveroom`** and pickup layers.
  `--preset opening` now keeps only the chapter-start layers
  (`saveroom_fileroom`, `saveroom_2nd_version`, `saveroom_lobotomy_props`),
  drops `faveroom`, pickups (`common_game_prop`, `sroomitm`) and non-geometry
  classes.
- The LMB parser now accepts the second submesh header variant (`marker=1`
  instead of `0xFFFFFFFF`). The five previously failing save-room prefabs
  (`cell_00_ng`, `kt_chairroom`, `archway_frame`, `reception_counter`,
  archive newspapers) now parse.
- Submeshes with non-finite vertices are skipped, so the OBJ no longer contains
  NaN vertices.
- LOD selection prefers `_ng` / base meshes over `_l1`, `_l2`, `_l3`, `_shadow`.
- `--no-ceilings` removes upward-facing horizontal faces above z 1.2 so the
  room can be inspected from above.

## Model path quirks

The save uses a few outdated paths:

- `models/envobjects/asylum/faveroom/...` → package path is
  `models/envobjects/asylum/saveroom/...`
- occasional `siatic` / `levelsiart` typos in entity names (not paths)
- LOD strings can have a trailing byte; the model resolver cuts at `.lwo`

The resolver matches by **basename**, case-insensitively, so these still work.

## Known parser gaps

- `lmb_parse.py` now accepts the `marker=1` submesh header variant, so the
  save-room prefabs listed above parse. The remaining bytes after the last
  submesh are the material table and are ignored.
- `axis` is applied as **column vectors** (`--axis-mode cols`, default). If a
  prop looks mirrored, try `--axis-mode rows`.
- The save is a checkpoint snapshot, not the canonical map file. Create a save
  at the area you want, or use a save whose map/layer set covers it.
- The `QUICKSAVE` used here is at the **fort** (`inventory.zwei` lists only
  `mapcontrol/fort/*` layers), so the fileroom entities are serialized but
  inactive. A save made in the opening fileroom is more authoritative.
- Thin `switchcable`/`pipe`/`vent` meshes are real geometry but read as clutter
  in a wireframe; drop them with `--exclude-model switchcable,pipe,vent`.
- The OBJ has geometry only; LMB material/texture data is not exported.

## Package vs save

The package finding still stands: `generated/maps/.../<map>.entitysource` and
`maps/.../<map>.sbsp` are manifest-only in retail. The save is the shipped
snapshot that actually contains the entity table. No live process is needed.

## 2026-11-11 LMB decode fix (messy/spiky renders)

The earlier renders joined vertices across unrelated parts of a room. Cause:
`lmb_parse.py` read a 72-byte submesh metadata block; it is **40 bytes**,
followed by the vertices, the u16 index buffer and a **32-byte footer**.
72 = 40 + 32, so the next submesh was still found, but every vertex was
shifted by one, the index buffer was read 16 indices late and the last
"vertex" was index bytes. Also, `flags == 31` buffers are **triangle lists**
(`indexCount == vertexCount`, no `0xFFFF`), and only `flags == 543` buffers are
strips with `0xFFFF` restarts.

`lmb_parse.SubMesh` now has `.topology` and `.triangles()`;
`export_save_area_obj.py` and `lmb_preview.py` use it, and occluder submeshes
are dropped. All 684 cached LMBs parse. Saveroom shell: 18,507 bogus tris ->
5,952 clean tris. Backups: `*.bak_20261111`. The `tmp_*.py` scripts still use
the old strip-only call and should not be trusted.

`dump/saves/chapter6_full_visual.obj` (made before the fix) is stale; regenerate.
Resolver fix (same day): 12 basenames exist twice in the package -- an
entityDef decl under `environment/st/...` and the LMB under `models/...`.
`resolve_entry` now prefers an exact path, then an LMB payload; if only a decl
is found, `extract_lmb` follows its `model` / `lodmodel[n]` (e.g.
`mo_gravewall_01` ships only `_l1`). Terrain cliffs and grave walls now export.

## Full chapter export (`dump/full_map/`)

```powershell
$C = @("--save", "dump\saves\QUICKSAVE_instance8598.bin", "--game", "..", "--preset", "static")
python export_save_area_obj.py $C --layer mapcontrol/fort --exclude-model fort_sea --out dump\full_map\ch6_fort.obj
python export_save_area_obj.py $C --layer mapcontrol/market --out dump\full_map\ch6_market.obj
python export_save_area_obj.py $C --layer mapcontrol/saveroom_control --out dump\full_map\ch6_saveroom_control.obj
python export_save_area_obj.py $C --only-model fort_sea --out dump\full_map\ch6_sea.obj
python export_save_area_obj.py $C --exclude-layer mapcontrol --out dump\full_map\ch6_nolayer.obj
```

| File | Entities | Tris |
|---|---:|---:|
| ch6_fort.obj (no sea) | 1,929 | 1.62M |
| ch6_market.obj | 1,523 | 2.79M |
| ch6_saveroom_control.obj | 315 | 0.33M |
| ch6_nolayer.obj | 70 | 47k |
| ch6_sea.obj (`fort_sea_ng`, ~860 units wide) | 1 | 9.7k |
| subway / village / mansion / reunion / camp | tiny | |

Only 7 animated `.md6` props are skipped. Entities in both fort and market
layers appear in both files. Layers include alternative states, so some
overlap is expected; filter further with `--layer mapcontrol/fort/<sublayer>`.
Checks: `ch6_topdown.png`, `check_fort_crop_oblique*.png`
(`obj_zbuffer_render.py OBJ OUT.png ELEV AZIM [WIDTH]` renders large OBJs).

## glTF export (stage 1 of texturing, 2026-11-11)

`tew_gltf_export.py` writes `.glb` with **mesh instancing** (one mesh per unique
LMB, one node per placement), per-submesh **materials**, **UVs** (TEXCOORD_0,
raw, not flipped), **normals** and Y-up coordinates in local map units.

Inputs in `dump/gltf_inputs/`:
- `placements.json` -- static placements from the save with the resolved LMB
  basename (3,854 rows, 577 unique LMBs). Rebuild when the save changes.
- `materials.json` -- built by `build_materials.py` from the material decls
  (`materials_raw.json`) and the `.vmtr` indexes: diffuse/spec/bump paths,
  `wrap`, the material's rect in the virtual texture atlas, placeholder colour.
  521 materials: 332 in the chapter atlas, 141 in `common`, 48 in neither.

```powershell
$A = @("--placements", "dump\gltf_inputs\placements.json", "--lmb-dir", "dump\saves\lmb_cache", "--materials", "dump\gltf_inputs\materials.json")
python tew_gltf_export.py @A --split-by-layer --out dump\gltf\ch6_full.glb
python tew_gltf_export.py @A --layer mapcontrol/fort --exclude-model fort_sea --split-by-layer --out dump\gltf\ch6_fort.glb
python tew_gltf_export.py @A --center=-4.5,7.1,0 --radius=12 --out dump\gltf\ch6_opening_fileroom.glb
python validate_glb.py dump\gltf\*.glb
python validate_glb.py dump\gltf\ch6_full.glb --crosscheck dump\gltf_inputs\placements.json dump\saves\lmb_cache
```

Full chapter: 3,853 placements, 576 meshes, 1,054 primitives, 506 materials,
40.6 MB (vs ~300 MB of OBJ). Cross-check vs `(M@v+origin)/128`: 0 error.

Decoded vertex fields: bytes 20..22 = normal, `(b-128)/127`. Verified against
face normals (mean |dot| 0.85-0.997). `flags 31` list meshes are stored with
the opposite winding to their normals; the glTF exporter reverses them.
Bytes 24..27 (tangent) and 28..31 are not exported.

Materials carry texture paths and the `.vmtr` rect in `extras`; no images yet.
Next: obtain texture pixels (offline `.pages` decode or live capture), then
write one PNG per material and reference it from the glTF material.

## Textures (stage 2, 2026-11-11)

Virtual-texture pages are decoded by **emulating the game's own decoder**
(`FUN_1402DD2C0`, see `pages_decoder_api.md`) in Unicorn; `EvilWithin.exe` is
never executed. Tools in `pages_emu/` (README: `README_vt_extract.md`):

- `vt_extract.py` -- per material with a `.vmtr` rect: index `.pages`
  (cached in `dump/textures/_index`), decode pages, crop 4-px borders, stitch,
  write `<material with / -> __>_d.png` (diffuse, from YCoCg slot 1),
  `_n.png` (normal, slot 2 DXT5nm, written in **glTF/OpenGL** convention --
  green inverted; `--normal-dx` keeps DirectX) and `_s.png` (slot 0 R,
  *tentatively* specular). Resumable, multi-process, Ctrl+C safe.
- `tew_page_emu.py` -- the Unicorn harness (needs the CRT static initialisers
  run once per process).

Decoded-page facts: six 0x10000 slots of 128x128 RGBA; slot1 = YCoCg diffuse
(R=Co, G=Cg, A=Y); slot2 = normal (X=A, Y=G); slot0.R = detail/spec
candidate; slots 3-5 constant so far. Pages: 120 px core + 4 px border, no flip.

Done: `dump/textures/mip1/` -- all 473 materials at half resolution, 0
missing pages, ~26 CPU-min. (Its normals were converted to glTF convention
afterwards; see `_normals_gl_converted.txt`.) Full resolution:
`--mip 0 --out dump\textures\mip0` (~4x the time, 2-3 GB RAM/worker for the
largest materials).

glTF: `tew_gltf_export.py --textures dump/textures/mip1` adds
baseColorTexture + normalTexture (spec in `extras`, or
`KHR_materials_specular` with `--spec-ext`). `--texture-mode uri` (default)
references PNGs relatively -- keep `dump/gltf` and `dump/textures` together;
`embed` packs them into the .glb. UVs are used **raw (no V flip)** --
verified: plaster's blue wainscot correlates with low z only for raw v
(r=-0.63 vs +0.44), floor tiles isotropic (1 UV = 1.027 local units).
Outputs: `dump/gltf/ch6_*_tex.glb`; preview `dump/gltf/fileroom_textured.png`.

## Correction: axis convention is ROWS (2026-11-11)

The saved 3x3 axis must be applied as **rows** (`world = M.T @ v + origin`,
id Tech `vec * mat`), not columns. The earlier "cols" check compared bounding
boxes only, which cannot see the 180 deg flip that cols/rows differ by for 90 deg
rotations. Evidence (fileroom renders): with cols the far bank of
`hg_locker_00` filing cabinets shows its backs and the key-locker wall faces
into the wall; with rows all drawers/doors face the room. Defaults changed in
`tew_gltf_export.py` (`--axis-mode`, falls back to placements.json
`axis_mode`), `build_placements.py` (writes `rows`) and
`export_save_area_obj.py`. OBJs made earlier with cols are wrong for rotated
props; older GLBs were renamed `dump/gltf/_old_cols_*`.

## Animated props (`.md6` -> `.md6mesh`)

Key lockers (`idGimmick_ItemBox`, `bg0405`), doors and gimmicks use `.md6`
decls pointing at `.md6mesh` (magic `\x1a6MM`). `md6mesh_parse.py` reads them
(format: `md6mesh_format.md`): model-space bind pose, render units like LMB,
32-byte vertices (same normal encoding), u16 BE triangle lists (written in
reverse winding, same as LMB lists), joint names + inverse-bind matrices,
material table. The exporter detects the magic and exports the bind pose.

`build_placements.py` rebuilds `placements.json` + `materials_raw.json` from
the save (now also doors/gimmicks/damageables and md6 props; characters and
pickups excluded): 4,084 placements (3,929 LMB, 155 md6), 638 meshes,
589 materials. Then `python build_materials.py dump/gltf_inputs` and
`vt_extract.py` (resumable: only new materials are decoded).
Remaining gap: ~70 doors/damageables/gates whose save row has no model (model
comes from their entityDef) are not placed yet.
