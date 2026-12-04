# TEW collision overlay — STATUS (parked 2026-11-07)

Goal: make The Evil Within's **invisible collision barriers** visible in-game so
the level can be inspected for gaps and out-of-bounds routes.

**State: parked.** The camera/view/projection capture is proven correct and the
live Havok collision can be decoded and drawn, but the user's verdict on the
in-game result was *"alignment is not working"*. Do not assume the problem is
solved. What is verified vs. what is still uncertain is separated below.

---

## TL;DR

- ✅ D3D11 proxy captures the live camera, view matrix and projection exactly.
- ✅ The `world` resource decodes offline to world-brush / clip collision.
- ❌ That offline `world` mesh is **not** the collision the player hits in
  prefab rooms. The player walks straight through it. It must not be used as
  "the room collision".
- ✅ The live process contains `hkpBvCompressedMeshShape` instances that *do*
  appear to match the prefab room geometry, and they can be dumped to OBJ.
- ⚠️ Whether those live shapes are the collision the player actually collides
  with at the problem spot was **not confirmed in-game**. That is the open
  question.

---

## Verified facts

### Render transform

```
p_render = p_local * 128          (uniform scale, no offset, no rotation)
```

- Dividing captured camera positions by 128 lands inside the mesh domains.
- Applies to both the offline `world` mesh and the live prefab shapes.
- The overlay/minimap default to `SCALE = 128` (`TEW_SCALE` overrides).

### Projection / camera

- Projection `sx = 1.5697`, `sy = 2.7904` (fov ≈ 65°, 16:9), row-major:
  `[sx 0 0 0; 0 sy 0 0; 0 0 -1 -2; 0 0 -1 0]`
- `ndc_x = sx*x / -z`, `ndc_y = sy*y / -z`; view z is negative in front.
- Screen: `x = (ndc_x*0.5+0.5)*W`, `y = (0.5-ndc_y*0.5)*H`.
- The synthetic test cube (`TEW_TESTBOX=1`) was perfectly centered in-game, so
  camera/view/projection math is correct.

### Shared memory `Local\TEW_OVERLAY_SHM` (packed)

```
0    LONG  seq
4    u32   magic 'TEWO' (0x4f574554)
8    u32   proj_count
12   u32   dump_size
16   u32   map_calls
20   u32   unmap_calls
24   u32   update_calls
28   u32   bufs_scanned
32   u32   tables_patched
36   u32   reserved (1 = view/origin valid)
40   f32[16] projection
104  f32[12] view (3x4 row-major)
232  f32[4]  camera position (x, y, z, 1)  -- absolute render space
248  u8[8192] last matched constant buffer window
```

Per-buffer layout inside the scanned constant buffer: camera at `proj-64`,
view at `proj-48`, projection at `proj+0`.

### Offline `world` mesh

- Decoder: `Command_console/tango_world_offline.py`.
- Ch. 6 `losing_grip`: 2,089 verts / 1,304 faces.
- `an_emergency_call`: 1,193 verts / 765 faces.
- Reproduces the live arrays byte-for-byte.
- **It is world-brush / clip collision, not prefab room collision.**

### Live Havok shapes (the promising source)

- Type: `hkpBvCompressedMeshShape` (Havok 2013).
- Vtable observed: `0x7ff79bc93168` — **session-specific**, re-scan after restart.
- 129 vtable hits in the live process; 77 valid shapes within 40 physics units
  of the player.
- Main prefab room shape tree `0x25ac590b7d0` = 2,888 verts / 1,928 faces.
- Combined dump `live_area.obj` = 7,034 verts / 4,769 faces from 77 shapes.
- Shape layout: `tree = hit - 16`, `shape = tree - 112`, read vtable at `shape`,
  validate the tree at `shape + 112` (nodes / sections / primitives / packed
  arrays), then decode with `tango_collision_live.dump_shape/build_mesh`.

---

## What is NOT working / open questions

1. **The in-game result did not convince the user.** They reported passing
   through the mesh the overlay showed, and that it "shows walls where there are
   none." The offline `world` mesh was the source in those tests — that explains
   passing through, but it does **not** prove the live-shape overlay is correct.
2. **Live-shape vs. actual collision was not verified.** The live prefab shape
   visually aligned with the room in one capture (`drawn=400`), but nobody
   walked into it to confirm it blocks.
3. **No depth/occlusion in the 3D overlay.** It is a 2D tkinter transparent
   window; panels draw through props and walls. This made honest geometry look
   wrong. The top-down minimap is the clearer presentation.
4. **Coverage is per-shape, and discovery is manual.** `dump_live_area.py` dumps
   shapes near one camera position. Moving to another area needs a re-dump
   (currently manual), and the vtable must be re-found after a game restart.
5. **Vtable is ASLR/session specific.** Hard-coded addresses in notes are only
   valid for that session.

---

## Tooling inventory (all under `Command_console/hook/`)

| file | what it does |
|---|---|
| `d3d11.dll`, `d3d11_orig.dll` | installed proxy + system DLL copy |
| `d3d11_proxy.c`, `d3d11_proxy.def`, `d3d11_proxy.lib` | proxy source + 51 forwarded exports |
| `read_shm.py` | print camera / view / projection from shared memory |
| `tango_overlay.py` | external 3D wireframe overlay (scale 128, F8/F9/F10) |
| `tango_minimap.py` | top-down live minimap (F6/F7 zoom, F9/F10) |
| `dump_live_area.py` | dump live compressed-mesh shapes near camera → OBJ |
| `decode_live_shape.py` | decode one live shape tree → OBJ at a chosen scale |
| `find_live_shapes.py` | find the vtable and list instances/domains |
| `validate_shapes.py` | check which candidate addresses are valid shape trees |
| `inject.py`, `launch_inject.py` | earlier injection experiments |
| `validation_indoor.png` | capture of the offline-mesh overlay (not authoritative) |

Offline decoder: `Command_console/tango_world_offline.py`.
Format notes: `Command_console/resource_format.md` (§8 — do not re-derive).

---

## How to resume

1. Start the game (proxy already installed); confirm the proxy writes shared
   memory: `python read_shm.py`.
2. Re-find the current session's shape vtable:
   `python find_live_shapes.py <pid>`
3. Dump the area around the player (physics units, default radius 40):
   `python dump_live_area.py <pid> <out.obj> 40`
4. View it:
   - `python tango_minimap.py <out.obj>` (clearer), or
   - `python tango_overlay.py <out.obj>` (3D, no occlusion).
5. **Verify before optimizing:** walk into a shape the minimap shows in an open
   spot. If it blocks, the live-shape source is confirmed. If it passes
   through, the domains you are dumping are not the player's collision — look
   for a different shape class (e.g. `hkpConvexVerticesShape`, `hkpBoxShape`,
   `hkpListShape` / `hkpStaticCompoundShape`) rather than `BvCompressedMesh`.

### Recommended next improvements

- Automate re-dump on area change, with the vtable cached per session.
- Make the minimap the primary view; filter to barriers only (faces that do not
  coincide with visible geometry).
- If 3D is needed, add depth/occlusion or render only near-camera faces filled
  with transparency.

---

## Reverting the game folder

Close the game, then delete `<GAME_ROOT>\d3d11.dll` (keep or
delete `d3d11_orig.dll`). The game falls back to the system `d3d11.dll`.
