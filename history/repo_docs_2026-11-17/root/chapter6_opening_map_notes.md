# Chapter 6 opening-area map — method & limits

> Full write-up: [`chapter6_opening_map_report.md`](chapter6_opening_map_report.md).
> This file is the short version.

Deliverable: the repeatable OBJ export,
`Command_console/export_map_obj.py` (see `map_obj_export.md`).
`chapter6_opening_map.html` / `make_start_map_html.py` remain as an optional
viewer.

```powershell
cd Command_console
python export_map_obj.py --name world_whole            # whole chapter
python export_map_obj.py --drop-shell --name world_noshell
python export_map_obj.py --opening --name opening_area # 258-face start cluster
```

Outputs: `dump/losing_grip/obj/*.obj` + `.json` manifests. The exporter caches
the extracted `world` resource in `obj/raw/<map>.world`, so later runs are fully
offline (`--world dump/losing_grip/obj/raw/losing_grip_on_ourselves.world`).

## What was extracted

* **Geometry** — `base/losing_grip_on_ourselves.tangoresource` →
  `maps/root/chapter/losing_grip_on_ourselves/world`.
  The `world` resource is eight Havok 2013 binary tagfiles; the offline decoder
  in `tango_world_offline.py` yields 2,089 verts / 1,304 faces (the OBJ
  exporter writes the 2,077 referenced verts).
  The opening area is the isolated collision cluster around the chapter-start
  origin: **258 faces, bounds x −37.12…8.08, y −25.93…22.68, z −3.78…3.22**
  (local map units). The next collision cluster is >100 units away (the
  map-bounds shell and far-away blockers), so the opening area is unambiguous.
* **Player position** — retail engine log
  `<GAME_ROOT>\logs\Thu Nov 05 18.40.42 2026.log`:

  ```
  Could not find player_start[player_start]
  find spawn spot named player_start, using lgo_pl_start
  2: Player SpawnPos(0 0 -10000), Origin(2589.69 -439.26 -9.61)
  ```

  `render = local × 128` (verified in `Command_console/hook/STATUS.md`), so the
  log's fallback origin is **x 20.23, y −3.43, z −0.08** in local map units.
  That is **not the visual spawn**: it is ~12 units east of the nearest world
  triangle. The chapter starts with a cutscene in the **top-left locker room**
  (approx. −16, 17.5). The live `ew_layer_log.py --where` position after the
  load is the central **fileroom** at **(−4.56, 7.14, −0.17)**; the fileroom
  locker row is at x −6.5…−7.5, y 5.5…8.3. The map marks both.
  The map bounds printed by the same load
  (`250224.0, 248944.0, 99832.0` render units = 1955 × 1945 × 780 local) match
  the extent of the BSP shell in `*.mapfileinfo`, which is an independent check
  on the 128 scale.

## Why this is the first area

The chapter is one map split into streamed areas/layers. At the chapter start
the engine logs the active layer set
(`mapcontrol/saveroom_control/*`, `mapcontrol/fort/transition`,
`mapcontrol/fort_market_stationed`). Only the collision cluster around the
start is loaded nearby; the next cluster is over 100 units away, past the
map's southern edge. That is consistent with the opening section being a small
enclosed/edge area that streams the next section when you progress.

## What the HTML shows

* Top-down plan of the collision blocks (the pale shapes are the solid
  footprint of each wall/fence brush; the dark areas are open space).
* Green player marker: spawn/cutscene room (top-left locker room, approx.
  −16, 17.5). Amber hollow marker: live post-load `--where` position in the
  central fileroom (−4.56, 7.14). The engine log's `lgo_pl_start` fallback is
  shown in the provenance, not used as either marker.
* Chapter-map locator (full 1955 × 1945 bounds), so the opening area's position
  at the southern edge is visible.
* Pan (drag), zoom (wheel / buttons), layer toggles, live map-coordinate
  readout, auto scale bar.
* `dump/losing_grip/opening_area.obj` — the same 258 selected faces exported as
  OBJ (local map units, `walls`/`caps` groups, plus a `PLAYER_START` vertex).
  Rebuild with
  `python make_start_map_html.py --export-obj dump\losing_grip\opening_area.obj`.

## Limits

* Collision geometry only. The visual meshes, ground/terrain, props, prefabs
  placed by the map binary, NPCs and enemies are not in this extract, so the
  plan is sparser than the rendered level.
* The collision `world` resource only carries world-brush/clip geometry; prefab
  interiors carry their own live Havok shapes (see `hook/STATUS.md`).
* `player_start` is missing from the retail map data, so the engine falls back
  to `lgo_pl_start`; that fallback is not the visual start. The marker is placed
  in the scripted save-room locker/fileroom instead.

## Visual meshes (LMB) — new

The display meshes are `LMB` resources behind the `.lwo` names. The format is
mostly decoded (`lmb_parse.py`): 12-byte header, submeshes with material names,
32-byte vertices (BE x,y,z,u,v + packed normal/tangent + RGBA), BE u16 strip
indices with `0xFFFF` restarts. 78/78 `st12`/`st21` stage meshes parse without
exception. The earlier 5/9 save-room failures came from a second submesh header
variant (`marker=1` instead of `0xFFFFFFFF`); `lmb_parse.py` now accepts both,
and all nine save-room prefabs parse. The meshes are **mesh-local**; LMB carries
no instance transforms.

The spawn/cutscene room is the **top-left locker room** (approx. −16, 17.5);
its walls are in the chapter's world-brush collision, so the enclosure is
visible. The live post-load position is the central **fileroom** at (−4.56,
7.14, −0.17), 0.64 map units from the nearest `world` triangle. The prefab
interior (floor, lockers, props) is not in `world`; the live entity dump has
the fileroom locker entities at x −6.5…−7.5, y 5.5…8.3. The live
`hkpBvCompressedMeshShape` dump (`hook/dump_live_area.py`) is the optional
source for that interior.

The engine log's `lgo_pl_start` fallback is 12.17 map units from the nearest
`world` triangle and is not the visual spawn; the first HTML revision used that
point and put the marker outside the cluster.

Corrected effort: ~0.5 day to finish this one-area map (live collision dump
plus an optional top-down screenshot underlay); ~3–5 days for a reusable
game-wide visual pipeline. The earlier ~1.5-week / ~3–5-week offline estimates
are withdrawn — see the review and report §14.3.
