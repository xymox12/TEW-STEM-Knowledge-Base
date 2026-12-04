# Review — chapter 6 opening map report

**Reviewed:** `chapter6_opening_map_report.md`, `chapter6_opening_map_notes.md`,
`chapter6_opening_map.html`, `make_start_map_html.py`, `lmb_parse.py`, and the
`hook/` tools.

**Verdict:** the extraction work is solid, but the **§14 effort estimate is
scoped to a different deliverable**. It prices a game-wide 3-D visual-mesh
pipeline, including optional textures and a new viewer. The stated deliverable
is one interactive top-down plan of one area. For that, the remaining work is
hours, not ~1.5 weeks. The report is also a little too confident about which
geometry the player starts in, and about the LMB meshes being world-space.

> **Applied:** §14.2–§14.3 of the report now carry the split estimate below;
> §1/§4/§5/§8/§11/§12.5/§13.3 were corrected for the log-fallback vs actual
> start, the start-room interior gap, and the local-space LMB meshes. The HTML
> marker is now in the locker/fileroom, with a “world-brush only / interior not
> included” provenance note and an “engine log fallback is not the start”
> explanation.

---

## 1. The estimate measures a bigger project than the deliverable

The deliverable in §1 is:

> a standalone, interactive top-down map of the first streamed section, with
> the player start marked.

The §14.3 totals are for “LMB + placements, **game-wide**”, and include
“Materials/textures (optional) 1–2 weeks” and a “Viewer (three.js)” line. That
is not the same job. For the one opening area:

* no game-wide placement system is needed;
* no compiled-map binary decode is needed;
* no collision-to-mesh registration is needed;
* no LMB hardening is needed if the plan is collision/visual-underlay based.

The current HTML already satisfies the stated deliverable, with one honest
caveat (below). The effort table should be split into “finish this map” and
“build a general pipeline”.

---

## 2. The marker was at the log fallback, not the start room

`hook/STATUS.md` says the offline `world` resource is **world-brush / clip
collision, not the collision the player hits inside prefab rooms**. That caveat
is still relevant, but the more immediate problem was the marker position.

Measured from the shipped data:

* engine log fallback `lgo_pl_start`: `(20.23, -3.43, -0.08)` local;
* nearest `world` triangle to the fallback: **12.17 local units**, at
  `(8.08, -2.79, -0.22)`; **zero** triangles within 12 units;
* nearest live `hkpBvCompressedMeshShape` to the fallback: **5.15 units** (a
  hallway shape ending at x = 15.36);
* **spawn/cutscene room**: top-left locker room, approx. `(-16, 17.5)`;
* **live post-load position**: central fileroom, `(-4.56, 7.14, -0.17)` from
  live `ew_layer_log.py --where`; locker row around x -6.5, y 5.5;
* nearest `world` triangle to the actual start: **~2.3 units** (the room's own
  walls).

So the fallback is outside the cluster, while the actual start is inside the
locker room/fileroom. Their **walls** are in the `world` mesh, so the
enclosures are visible in the plan; the **prefab interior** (floor, lockers,
props) is not.
The first HTML revision used the fallback origin, which is why the marker sat in
empty ground east of the cluster.

This is not a reason to rebuild the level. It is a marker correction plus an
optional live dump for the interior. The report's §1/§5.3 now say this
explicitly.

---

## 3. The “baked world-space chunks” claim is not supported by the data

§13.3 divides LMB meshes into “baked world-space chunks” and “local-space
prefabs”, and says the outdoor chunks need no transform. The mesh bounds do not
support that:

| Mesh | Local bbox (render units ÷ 128) |
|---|---|
| `fort_terrainmeshb.lwo` | x −29.2 … 23.0, y −53.1 … 20.5 |
| `market_terrainmeshe_ng.lwo` | x −28.5 … 29.7, y −22.2 … 22.2 |
| `market_terrainmeshb.lwo` | x −43.9 … 43.9, y −69.0 … 69.0 |
| `market_sea.lwo` | x −424.8 … 424.8, y −428.9 … 428.9 |

These are centred on the origin, not on the fort/market region
(x ≈ −342, y ≈ 189) or on the opening (x ≈ 20, y ≈ −3). They are local-space
meshes. A nearest-vertex test between the 460 opening collision vertices and
the candidate visual meshes gives median distances of 3.6–5.9 units
(`market_terrainmeshe_ng` 3.56, `fort_terrainmeshb` 5.67,
`market_terrainmeshb` 5.85). That is coincidence of overlap around the origin,
not a visual/collision match.

Consequences:

* The `overlay_vis_coll.png` / `overlay_world.png` alignment is **not**
  evidence that those meshes are the opening visuals.
* The report's reason for rejecting the overlay is wrong in detail: the chunks
  are not “world-space outdoor chunks elsewhere”; they are local-space chunks
  that happen to straddle the origin. The conclusion (do not use the overlay)
  is still right.
* If LMB is used, **every** stage mesh needs a placement, not just the prefabs.

The report should correct §12.5/§13.3 before anyone builds on the “free
world-space geometry” assumption.

---

## 4. LMB status is overstated

§13.2 says the format is “decoded” and reports 78/78 stage meshes parsed. But:

* 5 of 9 save-room prefabs still fail (`cell_00_ng`, `kt_chairroom`,
  `operation_hallwayend`, `reception_room_ng`, `saveroom_hallway_b_ng`);
* “parsed without exception” is not the same as “correct geometry”; the
  previews still show strip/footer artefacts;
* the parser docstring says the indices are little-endian, while the code and
  data are big-endian.

This does not block the map, but the format should be described as
“positions/UVs/triangles decoded for most meshes; multi-block boundary and
footer handling still open”.

---

## 5. The placement blocker is smaller than stated, because the live game has the data

The report's §14.1 table omits the tools that already read the live map state:

| Existing tool | What it already gives |
|---|---|
| `ew_layer_log.py --dump-entities --positions` | entity names + live origins |
| `inspect_ambush.py` | entity names, RTTI class names, origins, volumes, instructions |
| `hook/dump_live_area.py` | live `hkpBvCompressedMeshShape` geometry → OBJ |
| `hook/tango_minimap.py` | live top-down collision view |
| `hook/d3d11_proxy.c` | installed D3D11 proxy; already captures view, projection and scans model matrices |

The live process is a materialised map: entity transforms are already applied,
and the GPU already receives world-space vertices. That removes the need to
find the compiled-map binary at all. The report's “1–2 weeks offline” and
“2–4 weeks collision-to-mesh registration” rows are not on the critical path.

The report's “live scene/entity dump 3–4 days” is also high: the entity
inspector already does the hard part. Extending it to also read each static
entity's model/render-model name is ~0.5–1 day. For collision only, the map can
be regenerated in 1–2 hours.

---

## 6. Simpler routes, in increasing effort

### A. Top-down rendered frame (minutes)

The deliverable is a 2-D plan. Load the chapter-start save, use the debug
camera:

```text
toggleDebugCamera
noclip
# fly above the opening area and look straight down
```

Take a screenshot and use it as the map underlay (or trace it). This gets the
room the player is actually in, including prefab floors, props and materials,
with no placement problem at all. The report lists this as “very low effort” in
§12.1 and then does not use it. For this deliverable, it is the shortest path.

### B. Live collision dump at the start room (1–2 hours)

```powershell
# game running at the chapter-start save, proxy installed
python Command_console\hook\dump_live_area.py <pid> opening_live.obj 25
```

Then point `make_start_map_html.py` at `opening_live.obj` instead of
`collision_offline.obj`. This uses the collision the player actually hits and
adds the prefab interior. If the start room uses a different Havok shape class
(box/convex/list), add that class to the scan — still well under a day.

Note: the proxy is present in `_old/Command_console/hook/` but is not currently
installed in the live game folder (`<GAME_ROOT>`). Reinstall it
before using the live path.

### C. RenderDoc one-frame export (1–2 hours)

Position the camera top-down, press F12, export the visible draw calls. This is
the exact visual mesh with materials, no placements, no LMB parser. The report
calls it “static frame; export per draw call”; for a one-area map that is a
feature, not a limitation.

### D. Draw-call dump through the installed proxy (0.5–1.5 days)

Extend the existing proxy with `IASetVertexBuffers` / `IASetIndexBuffer` /
`DrawIndexed` and read the current VS constant buffer. The proxy already proves
the injection and vtable-patching work. Because the GPU receives already
transformed vertices/constants, the result is world-space geometry with **no
placement data required**. This is reusable game-wide and is the best
cost/benefit if you want an automated mesh dump.

### E. Live entity/model dump (0.5–1 day)

If you specifically want to assemble the LMB prefabs, use the existing entity
inspector to get origins/classes, then read the static entity's render-model
name. That is the “live scene dump” row, but at a fraction of the estimate.

---

## 7. Corrected effort table

| Work item | Report | Realistic | Comment |
|---|---:|---:|---|
| Finish **this** opening map (collision) | — | 2–4 h | live dump at spawn + existing HTML |
| Add a visual underlay | — | 0.5–1 h | debug-camera screenshot / trace |
| Exact visual mesh (one frame) | — | 1–2 h | RenderDoc |
| LMB parser hardening | 1–2 d | 0.5–1 d | boundary/footer/LOD/material; not critical path |
| Placement recovery, live | 3–4 d | 0.5–1 d | entity inspector already reads names/classes/origins |
| Placement recovery, offline | 1–2 wk | not needed | live process is the source of truth |
| Mesh assembly + OBJ/glTF | 1–2 d | 0–0.5 d | RenderDoc/draw-call dump; LMB only if needed |
| Viewer | 1–2 d | 0–0.5 d | HTML viewer exists; 3-D is optional |
| **Game-wide visual pipeline** | **~1.5 wk** | **3–5 d** | proxy/RenderDoc, no placements |
| Offline map-binary decode | 1–2 wk | **not needed** | do not start this |
| Collision-to-mesh registration | 2–4 wk | **not needed** | do not start this |
| Textures | +1–2 wk | optional | skip for a map |

For the stated deliverable: **half a day**. For a reusable game-wide visual
pipeline: **3–5 days**. The 3–5 week offline-only path should be dropped unless
the game cannot be run at all.

---

## 8. Recommended next steps (timeboxed)

1. **30 min — verify the area.** Load the chapter start, top-down debug-camera
   screenshot. Confirm whether the opening is the interior save-room/hallway
   complex or the fort/market outdoors. This settles §12.5 and the visual-asset
   choice.
2. **1–2 h — add the start-room interior from live collision.** Dump the live
   shapes at the locker/fileroom and rebuild the HTML. Keep the offline `world`
   plan as a secondary “world-brush” layer, clearly labelled.
3. **30 min — keep the provenance honest.** State that the marker is in the
   locker/fileroom, that the engine log's `lgo_pl_start` is a fallback outside
   the cluster, and that the room's prefab interior is not in the `world` mesh.
4. **Only if visuals are required:** use the screenshot as an underlay, or a
   RenderDoc/draw-call dump. Do not start the LMB placement pipeline for this
   deliverable.
5. **Defer** the compiled-map binary decode and collision-to-mesh registration.
   They are research projects, not blockers.

---

## 9. One-sentence answer

Yes — the estimate is over-scoped: the map can be finished from a top-down
rendered frame or the existing **live** collision/entity tools in hours, and the
“placement blocker” only exists if you insist on rebuilding the level offline
from LMB meshes.
