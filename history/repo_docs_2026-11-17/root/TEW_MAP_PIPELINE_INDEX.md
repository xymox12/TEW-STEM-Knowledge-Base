# TEW map pipeline — reading index

> **Start here now:** [`tew_map_export/README.md`](tew_map_export/README.md) — the complete, self-contained pipeline (scripts, docs, fly-through) for map + textures.


Status: 2026-11-11. The working route is **save snapshot → entity table →
visual OBJ**, plus an independent **package world-collision OBJ** route.

## Read these three first

1. **[save_entity_pipeline.md](save_entity_pipeline.md)** — the current working
   pipeline. Explains `inventory.zwei` vs `instanceNNNN.zwei`, the entity record
   layout, the commands, the cleanup rules and the known gaps.
2. **[map_manifest_findings.md](map_manifest_findings.md)** — why the
   package-only route is empty: `.entitysource` and `.sbsp` are named but
   manifest-only. Read this before retrying package extraction.
3. **[map_obj_export.md](map_obj_export.md)** — the standalone offline
   collision OBJ exporter (`export_map_obj.py`), its units and limitations.

Those three are enough to understand and reproduce the work.

## Supporting documents

| Document | Why read it |
|---|---|
| `chapter6_opening_map_report.md` | Full investigation: collision extraction, spawn analysis, decoded formats, dead ends, effort table |
| `chapter6_opening_map_notes.md` | Short method/limits note |
| `chapter6_opening_map_review.md` | Review/corrections applied to the earlier report |
| `pages_format.md` / `pages_decoder_api.md` | `.pages` format and the game's page decoder (from the REA/Ghidra pass) |
| `pages_emu/README_vt_extract.md` | Texture extraction by emulating the decoder; outputs in `dump/textures/` |
| `pages_decoder_ghidra_plan.md` | Next step: Ghidra plan for the virtual-texture `.pages` decoder (textures) |

## Code map

| Script | Purpose |
|---|---|
| `parse_save_entities.py` | Decompress `instance*.zwei`, extract entity rows to JSON/CSV |
| `export_save_area_obj.py` | Resolve saved model paths to LMBs, transform and write a visual OBJ |
| `inspect_map_manifest.py` | Read the package entry table + 12-byte manifest; shows inline vs manifest-only |
| `export_map_obj.py` | Extract `world` collision from the chapter package and write OBJ |
| `md6mesh_parse.py` / `build_placements.py` | Animated-prop meshes (`.md6mesh`); rebuild placements/material inputs from a save |
| `lmb_parse.py` | LMB mesh parser (40-byte meta, 32-byte footer, list/strip topology; fixed 2026-11-11) |
| `tew_gltf_export.py` | Instanced `.glb` export with UVs, normals, per-submesh materials |
| `build_materials.py` / `validate_glb.py` | Material table from decls + `.vmtr`; GLB structural/geometry validation |
| `lmb_preview.py` | Triangle-strip expansion used by the OBJ exporter |
| `tango_extract.py` | `.tangoresource` package reader |
| `ew_layer_log.py` | Live-only helper (layers/entities/`--where`); not needed for the offline pipeline |

## Data produced

| Path | Contents |
|---|---|
| `dump/saves/QUICKSAVE_instance8598.bin` | Decompressed chapter-6 save snapshot |
| `dump/saves/QUICKSAVE_entities.json` / `.csv` | 7,505 entity rows, 4,472 with models |
| `dump/saves/saveroom_visual.obj` | Active fileroom + shell, 109k verts / 103k tris |
| `dump/saves/saveroom_props.obj` | Props only, no room shell |
| `dump/saves/saveroom_shell.obj` | `fileroom_body_ng` shell only |
| `dump/saves/saveroom_visual.json` | Placement manifest for the visual OBJ |
| `dump/saves/saveroom_visual_topdown.png` / `saveroom_props_iso.png` | Checks |
| `dump/losing_grip/obj/` | Offline `world` collision OBJs and manifests |
| `dump/losing_grip/map_manifest.json` | Package manifest inventory |

## Quick start

```powershell
cd <COMMAND_CONSOLE>

# 1. entity table from a save
python parse_save_entities.py `
  --in "C:\Users\...\savegame\QUICKSAVE\instance8598.zwei" `
  --out-bin dump\saves\QUICKSAVE_instance8598.bin `
  --json dump\saves\QUICKSAVE_entities.json

# 2. visual OBJ of the opening fileroom from that save
python export_save_area_obj.py `
  --save dump\saves\QUICKSAVE_instance8598.bin `
  --preset opening --center=-4.5,7.1,0 --radius=12 --no-ceilings `
  --out dump\saves\saveroom_visual.obj

# 3. package world collision only
python export_map_obj.py --drop-shell --name world_noshell
```

## Not part of the pipeline

- `xymox12/The-Evil-Within-Checksum-Scripts` — `inventory.zwei` checksum only;
  no entity data.
- `chapter6_opening_map.html` / `make_start_map_html.py` — optional HTML viewer.
- `cabin_ambush_notes.md`, `overlay_notes.md`, `resource_format.md`,
  `cvars.md`, `console_cmds.md` — separate engine/modding references.

## Current caveats

- The save is a checkpoint snapshot, not the canonical map. Use a save made at
  the area you want.
- The `QUICKSAVE` used here is at the fort; its `inventory.zwei` active layers
  are all `mapcontrol/fort/*`. The fileroom rows are serialized but inactive,
  so `--preset opening` reconstructs the chapter-start layer set explicitly.
- Axis convention is **rows** (id Tech `vec*mat`); the old `cols` default was wrong for rotated props (see save_entity_pipeline.md).
- Thin `switchcable`/`pipe`/`vent` meshes are real geometry and read as clutter;
  drop them with `--exclude-model switchcable,pipe,vent`.
- OBJ is geometry only; LMB materials/textures are not exported.
