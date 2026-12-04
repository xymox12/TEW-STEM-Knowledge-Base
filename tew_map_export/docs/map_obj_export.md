# Map OBJ export

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md).

`export_map_obj.py` is the repeatable, offline OBJ pipeline for *The Evil Within*
chapter geometry. It replaces the HTML viewer as the deliverable: one command
reads the shipped chapter package, decodes the `world` collision resource and
writes OBJ + a JSON manifest.

No game process, no GPU capture, no manual mesh wrangling.

## Quick start

```powershell
cd <Command_console>

# whole chapter, faithful export (includes the map-bounds shell)
python export_map_obj.py --name losing_grip_on_ourselves_world

# whole chapter without the giant shell component
python export_map_obj.py --drop-shell --name losing_grip_on_ourselves_world_noshell

# only the chapter-start collision cluster (258 faces)
python export_map_obj.py --opening --name opening_area
```

Outputs land in `dump/losing_grip/obj/` by default:

```
obj/
  losing_grip_on_ourselves_world.obj        OBJ, local map units
  losing_grip_on_ourselves_world.json       manifest: source, sha256, stats, bbox
  losing_grip_on_ourselves_world_noshell.obj
  losing_grip_on_ourselves_world_noshell.json
  opening_area.obj
  opening_area.json
  raw/<map>.world                           cached extracted resource
```

Re-running with the cached `raw/<map>.world` works without the game install:

```powershell
python export_map_obj.py --world dump\losing_grip\obj\raw\losing_grip_on_ourselves.world
```

Every run rewrites the OBJ deterministically (fixed vertex/face order for the
same resource and filters). The manifest records the SHA-256 of the decoded
resource so an export can be traced back to an install.

## Options

| Option | Meaning |
|---|---|
| `--game DIR` | game install root (the folder containing `base\`) |
| `--map NAME` | chapter package name (default `losing_grip_on_ourselves`) |
| `--pkg FILE` | explicit `.tangoresource`, skips `--game/--map` |
| `--world FILE` | already extracted `world` resource; fully offline |
| `--out DIR` | output directory (default `dump/losing_grip/obj`) |
| `--name NAME` | OBJ basename |
| `--units local\|render` | local map units (default) or render units |
| `--scale F` | extra multiplier after `--units` (e.g. `0.01`) |
| `--blocks 1,2,3` | decode only selected Havok blocks |
| `--opening` | components within 70 units of the live chapter start |
| `--near x,y,z,r` | components with a vertex within radius `r` |
| `--component-at x,y,z` | single connected component nearest the point |
| `--bbox x0,y0,z0,x1,y1,z1` | faces fully inside the box |
| `--drop-shell` | drop components spanning >1000 units in x and y |
| `--list-components` | print component sizes/extents and exit |
| `--no-raw` | do not cache the extracted `world` resource |
| `--force` | re-extract instead of using the cached copy |

Use `--opt=value` for negative numbers, e.g.
`--bbox=-40,-30,-5,10,25,5`.

> Background moved to the knowledge base.
> - Distilled: <KB>\pipelines\map_export.md, <KB>\experiments\early_investigations.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_map_export\docs\map_obj_export.md

## Adding another chapter

Any chapter package works the same way:

```powershell
python export_map_obj.py --map an_emergency_call --out dump\an_emergency_call\obj
```

The resource name is resolved as
`maps/root/chapter/<map>/world`; if the game uses a different directory it
falls back to any `*/world` whose name contains the map name.

> Background moved to the knowledge base.
> - Distilled: <KB>\pipelines\map_export.md, <KB>\experiments\early_investigations.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_map_export\docs\map_obj_export.md
