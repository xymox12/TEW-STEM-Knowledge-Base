# Map OBJ export

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md).

`export_map_obj.py` is the repeatable, offline OBJ pipeline for *The Evil Within*
chapter geometry. It replaces the HTML viewer as the deliverable: one command
reads the shipped chapter package, decodes the `world` collision resource and
writes OBJ + a JSON manifest.

No game process, no GPU capture, no manual mesh wrangling.

## Quick start

```powershell
cd <COMMAND_CONSOLE>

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

## Units and axes

The decoded Havok vertices are in **local map units**, the same frame used by
`ew_layer_log.py --where` after dividing render coordinates by 128:

```
render = local * 128
```

`--units local` (default) writes local units; `--units render` multiplies by
128. `--scale` is applied last, so `--scale 0.01` treats one local unit as one
centimetre.

The default chapter-start component is at
`(-4.5574, 7.1411, -0.1686)` local, the live post-load player position.

## What the OBJ contains

- Every `hkpBvCompressedMeshShape` stored in the chapter's `world` resource.
- For `losing_grip_on_ourselves`: 8 Havok blocks, 1,304 faces, 2,077 written
  vertices, bbox `-2476.00 -2517.76 -870.24 .. 2528.48 2461.12 1126.40` local.
- The `--opening` selection: **258 faces**, bbox
  `-37.12 -25.93 -3.78 .. 8.08 22.68 3.22` local — the same world-brush
  cluster used by the old HTML plan.

This is **world-brush / clip collision**. It is the same data the game uses to
block the player, not the rendered level.

## What is deliberately not exported

The visual level is made of LMB level meshes (`fort_*`, `market_*`, save-room
prefabs). `lmb_parse.py` decodes most of them, but:

1. LMB vertices are **mesh-local**; the file has no instance transform.
2. Instance transforms are not shipped as a named resource — the compiled map
   entity table is not in the package (`mapfileinfo` is an area/portal BSP with
   `numAreas = 2`, not geometry; `_area1.bmodel` is probe data; the per-entity
   `369`-byte resources are Havok box shapes without transforms).
3. `world` itself is world-space, which is why it is the one fully offline
   geometry source.

So a visual-map OBJ needs a placement source (live entity transforms and model
names). That is a separate step; this exporter does not fake it by dropping
unplaced meshes at the origin.

A 2026-11 pass on the package directory concluded that the entity source was
**named but not shipped**. That was wrong: the string-pool bug in
`tango_extract.py` shifted every resource name by 1–2 entries, so the payloads
were attributed to neighbouring names. `generated/maps/root/chapter/<map>.entitysource`
is inline (chapter 6: 9,899,845 B) and is decoded by `pkg_entities.py`;
`maps/root/chapter/<map>.sbsp` is also inline but is an `SND\x09` BSP, not an
entity list. See [`map_manifest_findings.md`](map_manifest_findings.md).

The placements are recoverable offline from the package itself (preferred) or,
as a fallback, from a **save snapshot**:
`instanceNNNN.zwei` is raw deflate and contains the entity table (name, class,
origin, axis, model path, layers). See
[`save_entity_pipeline.md`](save_entity_pipeline.md),
`parse_save_entities.py` and `export_save_area_obj.py`.

## Adding another chapter

Any chapter package works the same way:

```powershell
python export_map_obj.py --map an_emergency_call --out dump\an_emergency_call\obj
```

The resource name is resolved as
`maps/root/chapter/<map>/world`; if the game uses a different directory it
falls back to any `*/world` whose name contains the map name.

## Implementation notes

- Package parsing: `tango_extract.Package` (deflate payloads).
- Havok tagfile decode: `tango_world_offline` (`split_blocks`, `Schema`,
  `read_block`, `build_mesh`) — the same decoder verified against the live,
  deserialised shapes.
- Component selection uses shared vertex positions (quantised to 1e-4) plus
  within-face connectivity, so sections that repeat vertices are joined.
- OBJ vertices are always re-indexed after filtering; a face keeps its native
  triangle/quad size and winding.
