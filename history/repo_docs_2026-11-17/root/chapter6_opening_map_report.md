# Chapter 6 opening area — map extraction & analysis

**Target:** *The Evil Within* (PC, Epic build), map `root/chapter/Losing_Grip_on_Ourselves`.
**Deliverable:** `export_map_obj.py` — a repeatable offline OBJ export of the
chapter's `world` collision (see [`map_obj_export.md`](map_obj_export.md)).
`chapter6_opening_map.html` remains as an optional viewer.
**Date:** 2026-11-11.
**Scope:** collision-map extraction, LMB visual-mesh decoding, placement options
and effort estimate.

> **Start here (2026-11-11):** [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md)
> gives the reading order. The current placement pipeline is
> [`save_entity_pipeline.md`](save_entity_pipeline.md) (save `instance*.zwei`
> → entity table → visual OBJ); [`map_manifest_findings.md`](map_manifest_findings.md)
> explains why the package's `.entitysource`/`.sbsp` payloads are absent from
> retail.

> **OBJ pipeline (2026-11-11):** `export_map_obj.py` reads
> `base/losing_grip_on_ourselves.tangoresource`, extracts
> `maps/root/chapter/losing_grip_on_ourselves/world`, decodes it and writes
> OBJ + JSON. No game process is needed. Default outputs are in
> `dump/losing_grip/obj/`; the chapter-start cluster is
> `--opening` = 258 faces. Visual LMB placement is not in the package; it is
> recovered from a save snapshot by `save_entity_pipeline.md`.

> **Review note (2026-11-11):** see
> [`chapter6_opening_map_review.md`](chapter6_opening_map_review.md). The short
> version: the earlier §14.3 total (~1.5 weeks) priced a game-wide 3-D visual
> pipeline, not the one-area map deliverable; the engine log's `lgo_pl_start`
> fallback is ~12 local units from the nearest `world` triangle and is **not**
> the visual start; the spawn/cutscene room is the top-left locker room
> (approx. −16, 17.5), and the live post-load position is the central fileroom
> at (−4.56, 7.14, −0.17). The room's walls are in the collision mesh; its
> prefab interior is not. The live `hkpBvCompressedMeshShape` dump in `hook/` is the optional
> way to add that interior. The “baked world-space chunks” claim in §13.3 is
> also not supported by the mesh bounds — the stage LMBs are local-space.
> §14.2–§14.3 have been revised accordingly.

---

## 1. Result in one paragraph

The chapter-start location is a small, isolated collision cluster at the southern
edge of the level: **45.2 × 48.6 map units**, **258 collision faces**, height
**z −3.78 … 3.22**. The chapter starts with a cutscene in the **top-left locker
room**, approximately **(−16, 17.5)** map units. The live
`ew_layer_log.py --where` position after the load is the central **fileroom** at
**(−4.56, 7.14, −0.17)**; the fileroom locker row is around x −6.5, y 5.5. The
map marks both. The engine log's fallback `lgo_pl_start` origin,
**(20.23, −3.43, −0.08)**, is a spot east of the cluster and is **not** the
visual spawn. The map in the HTML is a top-down plan of the collision
cluster, drawn as filled wall-brush footprints with the open ground dark. The
room's walls are part of the world-brush collision, so the enclosure is visible;
the prefab interior (floor, lockers, props) is not in the offline `world`
resource. The collision mesh was extracted offline; the start position and the
entity placement table come from a live chapter-start dump. NPCs and enemies are
not included.

![opening area](dump/losing_grip/html_preview.png)

*(Screenshot: `Command_console/dump/losing_grip/html_preview.png`.)*

---

## 2. Deliverables & reproduction

| File | Purpose |
|---|---|
| `chapter6_opening_map.html` | The map (self-contained; no network/assets needed) |
| `Command_console/make_start_map_html.py` | Rebuilds the HTML from the extracted OBJ |
| `Command_console/chapter6_opening_map_notes.md` | Short method/limits note |
| `Command_console/chapter6_opening_map_report.md` | This document |
| `Command_console/bsp_slice.py` | BSP slice tool (used to rule out `mapfileinfo`) |
| `Command_console/bsp_raster.py` | PNG debug rasteriser for BSP slices |
| `Command_console/obj_topdown.py` | Top-down OBJ rasteriser used for QA |
| `Command_console/lmb_parse.py` | LMB (visual level mesh) parser |
| `Command_console/lmb_preview.py` | Top-down PNG preview of LMB meshes |
| `Command_console/sroom_bbox.py` | Bounding-box dump for the save-room prefabs |
| `Command_console/dump/losing_grip/collision_offline/collision_offline.obj` | Decoded `world` collision mesh (whole chapter) |
| `Command_console/dump/losing_grip/opening_area.obj` | OBJ export of the 258 faces shown in the HTML, plus a `PLAYER_START` vertex |
| `Command_console/dump/losing_grip/lmb/` | Extracted `st12`/`st21` LMB stage meshes |
| `Command_console/dump/losing_grip/lmb_sroom/` | Extracted save-room LMB prefabs |

Rebuild:

```powershell
cd <COMMAND_CONSOLE>

# current page: offline world-brush collision
python make_start_map_html.py

# live collision dump that includes the start-room interior
python make_start_map_html.py --obj dump\losing_grip\opening_live.obj --spawn-included

# also export the selected collision faces as OBJ (local map units)
python make_start_map_html.py --export-obj dump\losing_grip\opening_area.obj

# exact player point (use = because of the negative x)
python make_start_map_html.py --player=-4.56,7.14,-0.17

# writes <OLD_GAME_ROOT>\chapter6_opening_map.html
```

The generator reads the OBJ, selects faces within 90 map units of the log
fallback origin (overridable with `--filter-center`), classifies them by normal,
and embeds the result as JSON in the page. The player marker defaults to the
locker/fileroom start and can be overridden with `--player=x,y,z`. The
`--spawn-included` flag switches the page's warning/provenance text from
“world-brush only” to “live collision, start-room interior included”. The
`--export-obj` option writes the same selected faces as a compact OBJ, with
`walls` and `caps` groups and a `PLAYER_START` vertex.

---

## 3. Source data inventory

Package: `base\losing_grip_on_ourselves.tangoresource` (496,707,829 bytes).

The container format (magic `0xCDAB9423`, per-entry raw-deflate payloads) was
already decoded in `tango_extract.py`; the map-related entries are:

| Index | Resource | Uncompressed |
|---:|---|---:|
| 9646 | `generated/maps/root/chapter/losing_grip_on_ourselves.mapfileinfo` | 2,096,379 |
| 9647 | `maps/.../losing_grip_on_ourselves.proc` | 16 (stub) |
| 9648 | `maps/.../_area0.bmodel` | 16 (stub `LMB`) |
| 9649 | `maps/.../_area1.bmodel` | 112,664 (`LPP\x04`) |
| 9650 | `maps/.../losing_grip_on_ourselves.areaprobe` | 480,504 (`SND\x09`) |
| 9651 | `maps/.../losing_grip_on_ourselves/world` | 42,580 (Havok) |
| 9652 | `aas` | 1,507,814 (`2SAA`/AAS2) |

Supporting files read for the analysis:

* `Command_console/dump/losing_grip/...` — previous extraction of the above.
* `<GAME_ROOT>\logs\Thu Nov 05 18.40.42 2026.log` — retail engine log
  containing a chapter-start load.
* `base\maps\root\chapter\an_emergency_call.png` — chapter-select thumbnail
  (not a level map; mostly transparent with red marks).
* Save files under `%USERPROFILE%\Saved Games\TangoGameworks\...` — checked for
  map/checkpoint names; not needed for the map itself.

---

## 4. Coordinate system and scale

Two spaces are in play:

```
render units  =  are the values printed by the engine and stored in .mapfileinfo planes
local units   =  collision meshes, entities' map coordinates after conversion
render        =  local × 128        (verified previously in hook/STATUS.md)
```

Evidence collected again during this pass:

* Engine log at chapter 6 load: `map bounds are (250224.0, 248944.0, 99832.0)`
  (render). Divide by 128 → **1955 × 1945 × 780**.
* BSP shell extents in `*.mapfileinfo`: x −987.75…967.25, y −961.44…983.56,
  z −440.06…340.00 → widths **1955.0 / 1945.0 / 780.06**. Exact match.
* The engine log prints the fallback `lgo_pl_start` origin as
  `(2589.69 −439.26 −9.61)` render; ÷128 = `(20.23, −3.43, −0.08)` local.
  That point is ~12 units east of the nearest world triangle and is **not** the
  visual spawn. The spawn/cutscene room is the top-left locker room
  (approx. −16, 17.5); the live `--where` position after the load is the
  central fileroom at `(−4.56, 7.14, −0.17)` (see §5.1).
* The collision mesh (`world`) is in local units: bbox roughly
  x −877…715, y −26…585, z −3…61 (map-bounds members aside).

All coordinates in the HTML are local map units.

---

## 5. How the opening area was identified

### 5.1 Player spawn

From the retail log (a save that records `spawnSpot: player_start`):

```
Could not find player_start[player_start]
find spawn spot named player_start, using lgo_pl_start
2: Player SpawnPos(0 0 -10000), Origin(2589.69 -439.26 -9.61) : SpawnExecuteOnMainThread()
...
4: Player SpawnPos(0 0 -10000), Origin(2589.69 -439.26 -9.61) : LoadMap()
5: Player SpawnPos(0 0 -10000), Origin(2844.71 -1112.01 -15.95) : LoadMap().RunFrame()
```

Key finding: **`player_start` does not exist in the retail map data.** The
engine falls back to `lgo_pl_start`, and the log prints that fallback origin.
The later RunFrame origin `(2844.71, −1112.01, −15.95)` is only ~5.6 units from
the first one (`(22.22, −8.69, −0.13)` local), i.e. still the same fallback spot.

That fallback is **not the visual chapter start**. The chapter starts with a
cutscene in the **top-left locker room** (approx. −16, 17.5 local). The live
`--where` position *after* the load is the central **fileroom**:

```
ew_layer_log.py --where
-583.35  914.06  -21.58  (render)
= -4.56, 7.14, -0.17     (local)
```

Evidence:

* the user observes the spawn/cutscene in the top-left room;
* the live player after the cutscene is 0.64 map units from the nearest world
  triangle — inside the central fileroom;
* the fileroom locker entities are at local x −6.5…−7.5, y 5.5…8.3
  (e.g. `fileroom_vr00_static_hg_locker_00_a_186` at render
  `−835.2 707.8 −22.0` = local `−6.53 5.53 −0.17`);
* the chapter-start layer script `p03asrmst_spawn_layer_1` activates
  `saveroom_control/saveroom_lobotomy_props`,
  `saveroom_control/saveroom_fileroom` and
  `saveroom_control/saveroom_2nd_version`;
* the package contains `entitydef/prop/saveroom_key/spawn_from_locker`;
* a live entity dump at the chapter start returns **1,174 entities** with
  names and positions; it is saved as
  `Command_console/dump/losing_grip/live_entities_start.txt`.

The top-left room (x −20…−10, y 14…22) is the spawn/cutscene room; the live
post-load player is in the central fileroom. The map marks both positions.

The same load also reports the starting layer set:

```
layers: mapcontrol/saveroom_control/saveroom_operation
        mapcontrol/saveroom_control/saveroom_base
        mapcontrol/fort/transition
        mapcontrol/fort/fort_market_stationed
```

### 5.2 Isolating the first area

`collision_offline.obj` contains 1,304 faces / 2,089 vertices for the whole
chapter's `world` collision. Splitting it into connected components (shared
vertices) gives 192 components. Sorting components by distance from the log
fallback origin:

* one component is the **map-bounds shell** (x −2476…2528, y −2518…2461);
* the next 44 components are all within **~65 units** of the log fallback
  origin and together form the world-brush block shown here;
* the next components are at **~108+ units** and are far-away blockers
  (x 54…1206, y 100…1116).

So the world-brush geometry around the start is an isolated cluster: **258 faces**,
bounds **x −37.12…8.08, y −25.93…22.68, z −3.78…3.22**. This is consistent with
the section being a small streamed-in area; the next geometry is well away.

### 5.3 The player's relation to it

The spawn/cutscene room is the **top-left locker room** (approx. −16, 17.5);
its walls are part of the world-brush collision, so the enclosure is visible in
the plan. The live post-load player is in the central **fileroom** at
(−4.56, 7.14, −0.17), 0.64 units from the nearest triangle; the fileroom locker
row is at x −6.5…−7.5, y 5.5…8.3. The prefab interior (floor, lockers, props)
is not in the world-brush mesh. The map marks both positions. The long east–west
wall runs at y ≈ −25 are the southern boundary of the shown geometry.

The log's `lgo_pl_start` fallback is at x 20.23, ~12 units east of the block's
east edge (x 8.08). That is why the first HTML revision put the player marker in
empty ground outside the cluster; it was using the fallback origin, not the
scripted save-room start. See §12.5 and §14.2.

---

## 6. What the 258 faces are

Classification by face normal:

| Kind | Count | Notes |
|---|---:|---|
| Vertical (|nz| < 0.5) | 164 | wall sides and end caps |
| Horizontal (|nz| > 0.5) | 94 | top and bottom caps of the solid wall boxes |

Height distribution (rounded, face centroids):

```
z = −3.8  |  1
z = −3.4  |  1
z = −3.2  |  6
z = −1.1  | 24
z = −1.0  | 39
z = −0.3  |  4
z = −0.1  |  4
z =  1.0  |  6
z =  1.1  | 132
z =  3.2  | 41
```

The horizontal faces come in **identical-footprint pairs at two heights**
(e.g. a 9.4 × 2.4 rectangle at z −0.96 and at z 3.20). That is the signature of
solid, extruded box volumes (wall brushes), not floor slabs:
each block has a bottom cap, a top cap, and four side faces. The HTML therefore
renders the **highest cap per footprint** as a filled wall block (pale), with
the vertical sides as crisp edge strokes. This is why the map reads as a plan of
thick-walled rooms rather than a set of filled floor plates.

The small "gaps" along the long wall runs are separate blocks with real
openings/doorways between them, not rendering artefacts.

---

## 7. Dead ends ruled out (so they don't get re-tried)

These were investigated in this pass and are **not** usable for the plan:

1. **`*.mapfileinfo`** — 2,096,379-byte text dump, `mapProcFile005`, 49,948
   nodes, `numAreas = 2`, `numIAP = 0`. The BSP's leaves are only area 0 /
   area 1 (negative child = `-1-area`) plus one huge solid shell. Slicing at
   eye height produces 56 solid quads (all forming a single hollow box) and
   the rest as area leaves — there are **no interior solid leaves** and therefore
   no wall geometry. It is an area/portal BSP, not a collision BSP.
   (`bsp_slice.py`, `bsp_raster.py`.)
2. **`world` mesh as a whole** — dominated by the ±2500-unit map-bounds shell;
   its playable collision is sparse and concentrated at the level edges.
   Only the cluster around the start is useful here.
3. **`_area1.bmodel` (`LPP\x04`, 112,664 B)** — starts with identity 3×3
   transforms followed by records of `(position, 3×3 matrix)` on a regular
   100-render-unit grid around x ≈ −48,000, y ≈ 18,000, z ≈ 1,272 (the
   fort/market region), i.e. probe-like data in big-endian floats. It is not
   level geometry for the opening area and was not used.
4. **`.streamed` files** — despite sharing the `0xCDAB9423` magic, the
   `losing_grip_on_ourselves.streamed` directory (at 308,031,274, size
   226,918) lists only `compressed/sound/...` entries (2,814 strings). It is
   audio, not geometry.
5. **`archive_map_*.tga` resources** — 762-byte material declarations, not
   images (the textures are streamed/mega-texture pages). They are wall
   documents in-game, not level maps.
6. **`aas`** — a real AAS2 navmesh bundle (magic `2SAA`, version 3), 1.5 MB,
   with three setting names (`aas_monster48`, `aas`, `aas_monster`). The
   payload after the name list is big-endian structured data, but the lump
   layout was not decoded. This is the best remaining offline source for a
   **walkable** floorplan.
7. **`.areaprobe` (`SND\x09`, 480,504 B)** — starts with a plane/BSP-like
   big-endian structure, not mesh names or transforms. Not fully decoded. The
   log reports `AreaNum:23`, `ProbeNum:1853`; it likely holds the 23-area
   partition/probe data. Useful for boundaries, not for visual placements.
8. **Per-entity map resources** (e.g. `maps/.../phase00_enemy_root_1`,
   369 B) — these are Havok collision shapes (boxes/transform shapes) without
   the entity transform. The map's entity placement/`.sbsp` is not shipped as a
   named package resource, so entity origins are not available offline.

---

## 8. Confidence & unknowns

| Claim | Evidence | Confidence |
|---|---|---|
| Scale `render = local × 128` | log map bounds vs BSP shell widths; prior live camera tests | high |
| Spawn/cutscene room ≈ `(−16, 17.5)` local | user observation; top-left locker room; chapter-start cutscene | high |
| Live post-load position `(−4.56, 7.14, −0.17)` local | live `ew_layer_log.py --where`; fileroom lockers around x −6.5, y 5.5 | high |
| Engine log fallback `(20.23, −3.43, −0.08)` | retail engine log; 12.17 units from the nearest world triangle; **not** the visual spawn | high |
| Drawn cluster = world-brush collision around the save-room start | connected-component isolation; room walls are in the cluster | high |
| The cluster is the *complete* playable area | false: the prefab interior (floor, lockers, props) is not in `world` | high (negative) |
| Room walls are in `world` | nearest triangle is 0.64 units from the live post-load position | high |
| Wall blocks are solid extrusions | paired identical top/bottom caps; side faces | high |
| "First area" is one streamed section | layer set at load + isolation | medium |
| Start is the top-left locker room; post-load is the central fileroom | `spawn_from_locker`, `saveroom_fileroom` layer, fileroom locker entities | high |
| Wider opening block is interior vs outdoor | not checked in-game; layer set includes fort/market layers | open |
| LMB carries no instance transforms | submesh metadata is bounds/UV data; no placement records | high |

**Not included:** visual meshes, ground/terrain, prefab houses and props placed
by the map binary, the start-room interior, NPCs and enemies. The plan is a
world-brush collision survey, not the rendered level. See §12.5 for the
start-room details, §13 for the decoded visual-mesh format and §14.2 for the
live fix.

---

## 9. Recommended next steps

1. **Finish the map from the live collision dump.** With the game at the
   chapter-start save, run `hook/dump_live_area.py` at the start room and feed the
   OBJ to `make_start_map_html.py`. This adds the room's prefab interior
   (floor, lockers, props), which the offline `world` mesh does not contain.
   (~1–2 hours; §14.2.)
2. **Add an optional visual underlay.** A top-down debug-camera screenshot
   gives the exact rendered layout with no placement work. (~0.5–1 hour.)
3. **Validate** the result against that screenshot; this checks the
   `render = local × 128` scale, the room dimensions, and the player marker.
4. **Only for a game-wide visual pipeline:** harden the LMB parser
   (`lmb_parse.py` — multi-block boundaries, footers, LOD selection, material
   table), add live placement/model recovery, and export OBJ/glTF. Use the
   live entity inspector for transforms; do not start the offline compiled-map
   decode or collision-to-mesh registration. (~3–5 days; §14.3C.)
5. **Optional, later:** decode the AAS for a walkable floorplan and the
   `.areaprobe` for the 23-area partition; both are useful for a navigation
   view but are independent of the visual mesh pipeline.
6. **Optional:** merge the room mesh and the collision plan into one HTML
   viewer (the page already supports layers and a locator).

---

## 10. HTML features (for reference)

* Vector plan, 258 collision faces, z-tinted (lower tier steel, upper tier bone).
* Player marker with pulse/label at the logged spawn.
* Drag to pan, wheel to zoom, `R` reset, `+` / `−` / reset buttons.
* Layer toggles: wall edges, wall blocks, height tint, grid, labels.
* Live map-coordinate readout and an adaptive scale bar.
* Chapter locator showing the opening area's position in the full
  1955 × 1945 map.
* Provenance panel embedded in the page.

---

## 11. Key numbers (quick reference)

```
Map package        base/losing_grip_on_ourselves.tangoresource
World resource     maps/root/chapter/losing_grip_on_ourselves/world
World decode       2,089 verts / 1,304 faces total
Opening cluster    258 faces, 460 unique verts
Opening extent     x −37.12…8.08  y −25.93…22.68  z −3.78…3.22
Opening size       45.20 × 48.61 map units
Log fallback       2589.69, −439.26, −9.61 render
Log fallback local 20.23, −3.43, −0.08  (not the visual spawn)
Spawn/cutscene      ~(−16, 17.5) local  (top-left locker room)
Live post-load      −4.56, 7.14, −0.17 local  (--where, central fileroom)
Locker row          x −6.5…−7.5, y 5.5…8.3
Live entities       1,174 at chapter start (dump/losing_grip/live_entities_start.txt)
Chapter map size   1955 × 1945 × 780 local units
BSP nodes          49,948   (numAreas = 2, numIAP = 0)

LMB header         \x18LMB / 'T' / u32 BE numSubmeshes
LMB vertex         32 bytes: BE x,y,z,u,v + packed normal/tangent + RGBA
LMB indices        BE u16, 0xFFFF = strip restart
LMB stage meshes   78 parsed (st12 + st21), 0 errors
LMB max submesh    18,667 verts / 36,227 indices
Room prefabs       operation_body, fileroom_body,
                   saveroom_hallway_a/b/c, reception_room, ...
Placement data     not found offline (see §14)
```

---

## 12. Viewing the visual 3D model (render geometry)

The map so far is built from the **collision** resource. That is not what the
player sees. The two are separate on purpose:

* `maps/root/chapter/losing_grip_on_ourselves/world` — Havok collision only
  (what this map uses).
* `models/terrain/stage/st12/...` and `models/terrain/stage/st21/...` — the
  **display meshes** (fort and market). These are `LMB` level-mesh resources
  despite the `.lwo` names, and they contain material tables plus packed
  vertex/index data.
* `models/prefab/...` — prefab buildings/props, also `LMB`.
* `models/envobjects/...` — props, debris, foliage.

Example fort/market display meshes in the chapter package:

```
models/terrain/stage/st12/fort_terrainmeshb.lwo              276,774
models/terrain/stage/st12/fort_roof_ng.lwo                   250,774
models/terrain/stage/st12/fort_market_terrainmeshf_upper.lwo 204,818
models/terrain/stage/st12/fort_roujyousen_outer00_ng.lwo     190,154
models/terrain/stage/st21/market_terrainmeshb.lwo          1,566,384
models/terrain/stage/st21/market_room00_ng.lwo             1,307,138
models/terrain/stage/st21/market_tower.lwo                 1,236,364
```

The `.bmodel` files next to them are the collision versions; the `.lwo` files
are the render versions. These particular examples are the fort/market stage
chunks. The spawn area is prefab room/hallway geometry and uses the save-room
prefabs listed in §12.5, not these chunks.

### 12.1 Ways to view the real thing

| Method | Gets you | Effort | Limits |
|---|---|---|---|
| **In-game debug camera** (`toggledebugcamera`, `noclip`) | Exactly what the engine renders, immediately | Very low | Manual; screenshots only, not a mesh |
| **RenderDoc frame capture** | Exact draw-call meshes + textures for one frame | Low–medium | Static frame; export per draw call |
| **D3D11 buffer dump** (extend the existing `d3d11.dll` proxy) | All loaded vertex/index buffers as OBJ | Medium–high | Needs hooking `CreateBuffer` / `IASetVertexBuffers` / `DrawIndexed` and world matrices |
| **Offline `LMB` decoder** | Static level meshes from the package | Low–medium (format decoded) | Geometry only; instance placements still missing (§13/§14) |

### 12.2 Recommended: RenderDoc

1. Install RenderDoc.
2. Launch `EvilWithin.exe` through RenderDoc (File → Launch Application).
3. Load the chapter-6 start save.
4. Press **F12** to capture a frame.
5. In the Event Browser, select the world/terrain draw calls. The Mesh Viewer
   shows the actual vertex/index buffers; use **Mesh → Export** to write
   CSV/OBJ. The Texture Viewer can save the bound textures.
6. Open the exported OBJ in Blender or a small three.js/WebGL viewer. The
   engine's world coordinates are in render units; divide by 128 to align with
   the collision map and the player marker.

This is still the quickest exact view of what the player sees. The decoded LMB
path in §13 is the batchable offline alternative; it needs placement data (§14)
to assemble instanced room prefabs.

### 12.3 Quickest: debug camera

The console already accepts `toggledebugcamera` (see `consoleHistory.txt`).
With the chapter-6 save loaded:

```
toggleDebugCamera
noclip
# fly above/around the opening area
```

That gives an in-engine 3D view instantly; it is a screenshot workflow, not an
extract.

### 12.4 Offline decode (`LMB`)

The `LMB` format has since been decoded; it is described in detail in §13.
`LMB` gives mesh-local positions, UVs and triangles, but **not** instance
transforms. The opening area is assembled from local-space room prefabs, so
decoding `LMB` alone is not enough; §14 covers the placement problem.

An in-game RenderDoc capture remains a useful cross-check, but it is no longer
the only practical route and it is not game-wide or batchable.

### 12.5 Correction: the start room is the locker/fileroom; its interior is not in the extract

The spawn/cutscene room is the **top-left locker room** (approx. −16, 17.5);
its walls are world-brush collision, so the enclosure is visible in the plan.
The live post-load player is in the central **fileroom** at (−4.56, 7.14,
−0.17), 0.64 map units from the nearest world triangle. The **prefab interior**
(floor, lockers, props) is not in the offline `world` resource; the live entity
dump has the fileroom locker entities at x −6.5…−7.5, y 5.5…8.3.

The engine log's `lgo_pl_start` fallback is 12.17 units from the nearest world
triangle and is not the visual spawn. The first HTML revision used that point,
which is why the marker appeared outside the cluster.

The earlier overlays against `fort_terrainmeshb.lwo` /
`market_terrainmesh*.lwo` must not be used as evidence: those meshes are
mesh-local, not world-space. Their apparent alignment with the cluster is a
coincidence of both being centred near the origin (median nearest-vertex
distance 3.6–5.9 units). Their real placements are not in LMB.

The visual assets for the start room are the modular room/hallway prefabs,
which are **local-space** and require placement transforms:

```
models/envobjects/asylum/saveroom/operation_body_ng.lwo      ~ (5.7 x 4.2 x 2.3)
models/envobjects/asylum/saveroom/operation_hallwayend.lwo
models/envobjects/asylum/saveroom/saveroom_hallway_a_ng.lwo  ~ (1.4 x 6.8 x 2.3)
models/envobjects/asylum/saveroom/saveroom_hallway_b_ng.lwo
models/envobjects/asylum/saveroom/saveroom_hallway_c_ng.lwo  ~ (1.4 x 4.6 x 2.9)
models/envobjects/asylum/saveroom/reception_room_ng.lwo
models/envobjects/asylum/saveroom/fileroom_body_ng.lwo       ~ (10.1 x 8.8 x 2.2)
models/envobjects/asylum/saveroom/kt_chairroom.lwo
models/envobjects/asylum/saveroom/cell_00_ng.lwo
models/terrain/stage/st12/fort_leftroom_ng.lwo
models/terrain/stage/st21/market_room00/01/02.lwo
```

This is why the first-area map cannot be recovered from LMB alone: LMB carries
mesh geometry but **not instance transforms**, and these room modules are
placed by the map. The collision cluster tells us the room layout in world
space; it does not tell us which module goes where.

---

## 13. LMB visual-mesh format (decoded)

`LMB` is the display-mesh container behind the `.lwo` resource names. Despite
the extension, these are **not LightWave files**; they are Tango level meshes.
The format is now decoded far enough to extract positions, UVs and triangles
directly.

### 13.1 Container layout

```
file header:
  u8[4]   \x18 L M B
  u8      'T' (0x54)
  u8[3]   version/flags (5c 1a 99 or 5c 1a 98)
  u32 BE  numSubmeshes
  ...     first submesh starts at offset 12

submesh:
  u32 LE  nameLen
  char    name[]                 material / model path
  u32 BE  0xFFFFFFFF
  u32 BE  vertexCount
  u32 BE  indexCount
  u32 BE  flags                  (543 = normal, 31/33 = clip-ish)
  u8[72]  metadata               (bounds / UV data; not needed to draw)
  vertex[vertexCount]            32 bytes each
  u16[indexCount]                BE, 0xFFFF = triangle-strip restart
  footer / separator             (the count includes some footer entries)

vertex (32 bytes):
  f32 BE  x, y, z                RENDER units (divide by 128 for local)
  f32 BE  u, v
  u32     packed normal
  u32     packed tangent
  u8[4]   RGBA
```

Notes:

* The `u32 BE numSubmeshes` is correct for the extracted stage meshes.
* Some files contain **more than one LMB block** (e.g. `cell_00_ng.lwo` has a
  second 12-byte block header at offset 61,464), and some submeshes are
  introduced by another `\x18LMB` magic rather than a bare name length. A
  robust parser must locate the next block/submesh boundary instead of assuming
  one linear stream.
* The last few `u16` values before the next boundary are footer data, not
  indices. The parser trims at the first out-of-range index.

### 13.2 Parser status

`Command_console/lmb_parse.py` implements the above. Results over the extracted
`st12`/`st21` stage meshes:

* **78/78** stage meshes parsed with zero errors.
* Largest single submesh: **18,667 vertices / 36,227 indices** (u16 sufficient).
* `lmb_preview.py` renders top-down PNG previews for visual checks.
* Of 9 extracted save-room prefabs, 4 parse cleanly (`operation_body_ng`,
  `fileroom_body_ng`, `saveroom_hallway_a_ng`, `saveroom_hallway_c_ng`);
  5 (`cell_00_ng`, `kt_chairroom`, `operation_hallwayend`,
  `reception_room_ng`, `saveroom_hallway_b_ng`) hit the multi-block boundary
  and still need the boundary-scan fix.
  **Update 2026-11-11:** the boundary is a second submesh header variant
  (`marker=1` instead of `0xFFFFFFFF`). `lmb_parse.py` now accepts both; all
  nine prefabs parse, and the bytes after the last submesh are the material
  table.

This is a prototype, not production code: it does not yet resolve materials,
select LODs, or write OBJ/glTF.

Usage:

```powershell
cd <COMMAND_CONSOLE>

# summary: submeshes, counts, render/local bbox
python lmb_parse.py "dump\losing_grip\lmb\fort_terrainmeshb.lwo"

# top-down PNG; crop is x0,y0,x1,y1 in local units, last value is px/unit
python lmb_preview.py "dump\losing_grip\lmb\fort_terrainmeshb.lwo" out.png "-60,-80,45,35" 8

# save-room prefab bounds
python sroom_bbox.py
```

### 13.3 World-space vs local space

The earlier revision split LMB meshes into “baked world-space chunks” and
“local-space prefabs”. That split is not supported by the bounds. The stage
meshes are centred near the origin, not at the fort/market locations:

| Mesh | Local bbox (render ÷ 128) |
|---|---|
| `fort_terrainmeshb` | x −29.2 … 23.0, y −53.1 … 20.5 |
| `market_terrainmeshe_ng` | x −28.5 … 29.7, y −22.2 … 22.2 |
| `market_terrainmeshb` | x −43.9 … 43.9, y −69.0 … 69.0 |
| `market_sea` | x −424.8 … 424.8, y −428.9 … 428.9 |

A nearest-vertex test between the 460 opening collision vertices and these
meshes gives median distances of 3.6–5.9 units, so the overlay alignment in
`overlay_vis_coll.png` / `overlay_world.png` is coincidence, not a match.

Treat **all** LMB meshes as mesh-local. They need an instance transform; LMB
does not carry one. The start room is assembled from room/hallway prefabs
(`models/envobjects/asylum/saveroom/*`), so its placement still has to come
from the live map state (§14).

### 13.4 What LMB does not contain

* **Instance placements.** The 72-byte per-submesh block carries bounds/UV-ish
  data, not a world transform. There is no placement list in the mesh file.
* **Texture pixels.** Material names only; textures live in the VT/megatexture
  stream. A geometry-only viewer can use flat colours.
* **A single LOD policy.** `*_lod1` siblings and multi-block files need an
  explicit choice.

---

## 14. Instance placements — offline blocker, not a map blocker

The opening area is modular local-space room geometry. To assemble it *offline
from LMB*, we need the per-instance transform and model name for every
room/hallway/prop. LMB does not carry them. That is a blocker only for the
offline LMB path: the running game already has the materialised instances, and
the existing live tools can read them. For the delivered map, the simpler fix
is the live collision dump at the start room (§14.2).

### 14.1 Where it is not

| Source | What it actually is |
|---|---|
| `world` | Eight Havok 2013 tagfiles; collision only. |
| `*.mapfileinfo` | `mapProcFile005` area/portal BSP (2 areas, 49,948 nodes); no interior solid leaves, no instances. |
| `_area1.bmodel` (`LPP\x04`) | Probe-grid data (big-endian positions + 3×3 blocks on a regular grid), not placements. |
| `.areaprobe` (`SND\x09`) | BSP-plane/area-probe data; no mesh names or instance transforms. |
| `.streamed` | `compressed/sound/...` entries only (2,814 strings); audio. |
| Per-entity resources (e.g. `phase00_enemy_root_1`) | Havok shapes (boxes/transform shapes); the entity transform is not in the resource. |
| Package names | No `.sbsp`, `.entities` or compiled-map resource. Only `mapfileinfo`, `proc` stub, `_area*.bmodel`, `areaprobe`, `world`, `aas`. |

So offline placement data is the open problem, not the LMB geometry.

### 14.2 Options

| Option | What it gives | Effort | Risk |
|---|---|---:|---|
| Live collision dump at the start room | The room/hallway collision the player actually hits, as OBJ | 1–2 hours | Low; `hook/dump_live_area.py` already implements it |
| Live scene/entity dump | Transform + class + origin for every loaded instance | 0.5–1 day | Low; `ew_layer_log.py --dump-entities --positions` and `inspect_ambush.py` already read this |
| RenderDoc one-frame export | Exact visible meshes + materials for one view | 1–2 hours | Low; static frame is fine for a map |
| Draw-call dump via the existing D3D11 proxy | World-space geometry for every draw, game-wide | 0.5–1.5 days | Medium; add `IASetVertexBuffers` / `DrawIndexed` + VS constant read |
| Offline compiled-map decode | Instance lists, if the binary exists | 1–2 weeks | High; not needed while the game can be run |
| Collision-to-mesh registration | Fit prefab meshes to collision automatically | 2–4 weeks | High; do not start for this deliverable |
| Manual first-area fit | Place the room modules against the collision | 0.5–1 day | Low; superseded by the live spawn transform |

### 14.3 Effort estimate

The previous revision of this section priced a game-wide 3-D visual pipeline
(LMB + placements + a new viewer + optional textures) and reported ~1.5 weeks.
That is not the stated deliverable. The estimate is split by scope below.

#### A. The stated deliverable — this opening map

| Work item | Effort | Notes |
|---|---:|---|
| Finish the current collision plan | 0–2 hours | The HTML generator and viewer already exist |
| Add the start-room interior from live collision | 1–2 hours | Dump `hkpBvCompressedMeshShape` at the locker/fileroom, then feed the OBJ to `make_start_map_html.py` |
| Add a visual underlay (optional) | 0.5–1 hour | Top-down debug-camera screenshot; no placements |
| **Total for the one-area map** | **~0.5 day** | Collision-based, with an optional screenshot underlay |

#### B. Exact visual meshes (optional)

| Work item | Effort | Notes |
|---|---:|---|
| RenderDoc one-frame export | 1–2 hours | Exact visible geometry and materials; static frame |
| Draw-call dump through the existing D3D11 proxy | 0.5–1.5 days | World-space geometry, no placements; reusable game-wide |
| **Total for a one-area visual mesh** | **~0.5–2 days** | |

#### C. Reusable game-wide visual pipeline

| Work item | Effort | Notes |
|---|---:|---|
| Harden LMB parser (only if LMB is the chosen source) | done | Second submesh header variant handled; all nine save-room prefabs parse; LOD/material-table handling remains optional |
| Placement recovery, live | 0.5–1 day | Entity inspector already reads names, classes and origins; add the render-model name |
| Mesh assembly + OBJ/glTF export | 0–0.5 day | RenderDoc/draw-call dump; LMB only if needed |
| Viewer | 0–0.5 day | The HTML viewer exists; a 3-D orbit view is optional |
| Materials/textures | optional | VT/megatexture pipeline; skip for a map |
| **Total, game-wide** | **~3–5 days** | With live capture; no compiled-map decode |
| **Offline-only alternative** | **not recommended** | The live process already has the materialised transforms; the 3–5 week offline path and the 2–4 week registration path are not on the critical path |

The cheapest proof is the first area only: use the live collision dump at the
spawn (~1–2 hours) rather than fitting modules to the cluster manually. The
running game already has the transforms, so the LMB → placement → viewer
pipeline is optional, not a prerequisite for the map.

