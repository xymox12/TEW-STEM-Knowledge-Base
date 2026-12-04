# Live tools: injection/capture hook, live memory readers, overlay/minimap

Source folder: `hook/ (not in this repo)` (plus root `ew_layer_log.py`, `set_cvar_live.py`, `tango_collision_live.py`).
Summary:
- The working capture route is the **D3D11 proxy** (`d3d11.dll` placed in the game folder). It publishes the live camera, view and projection every frame to shared memory `Local\TEW_OVERLAY_SHM`. Camera/projection is verified [in-game] (synthetic test cube centred).
- The earlier **injection** route (`tew_capture.dll` + `inject.py`) and the **memory-scan** route are superseded by the proxy.
- The **live Havok shape** readers (`hkpBvCompressedMeshShape`) decode the prefab collision. Decoding works [data]; that it blocks the player is **not verified** (open).
- The **overlay** (3D) and **minimap** draw the wrong collision source by default. The user's in-game verdict was negative. Status: **parked since 2026-11-07**.
- `ew_layer_log.py` (runtime logger, layer/entity/position dumps) is the most-used live tool and is in use. `set_cvar_live.py` is undocumented.

## Status table

| Tool | Purpose | Status | Link |
|---|---|---|---|
| `hook/d3d11_proxy.c` (+ `.def`, `.lib`; game-folder `d3d11.dll` + `d3d11_orig.dll`) | Forwards 51 d3d11 exports to `d3d11_orig.dll`; hooks `D3D11CreateDeviceAndSwapChain`; wraps `Map`/`Unmap` on the context to find view/projection constants; writes `Local\TEW_OVERLAY_SHM`. Does not change rendering. | **Works** [in-game] for camera/view/projection. Installed 2026-11-07 (STATUS says "already installed"; current game-folder state not re-checked). Revert: delete game-folder `d3d11.dll`. | `hook/README.md`, `hook/STATUS.md` |
| `hook/tew_capture.c` / `tew_capture.dll` ("v6", data-only capture) | Earlier capture DLL, same SHM name and struct. | **Superseded** by the proxy (STATUS tooling table lists only the proxy). | `hook/STATUS.md` |
| `hook/inject.py`, `launch_inject.py`, `watch_inject.py` | Remote-thread injection of `tew_capture.dll` (`LoadLibrary` via `CreateRemoteThread`) into `EvilWithin.exe`, with launch/watch variants. | **Superseded** (earlier injection experiments). Not run after the proxy was chosen (no record). | `hook/STATUS.md` ("earlier injection experiments") |
| `hook/read_shm.py` | Prints seq/magic/counters, projection, view, inverse view, camera from the SHM. | **Works**; listed as the first check on resume. | `hook/STATUS.md` "How to resume" |
| `hook/read_models.py` | Reads the "world-model candidate" array after the dump (model count, 4x4 matrices, kind) at SHM offset 8440. | **Unverified.** Not in STATUS tooling table; no result recorded. | `hook/d3d11_proxy.c` (struct) |
| `hook/project_live.py` | Projects an offline OBJ into screen segments using the live camera; writes JSON to a Temp path. | **Unknown**: not in STATUS table, no recorded result. Written with the overlay. | script header |
| `hook/tango_overlay.py` | Transparent, click-through 3D overlay of an OBJ (scale 128); F8 walls-only, F9 hide, F10 quit; `TEW_TESTBOX=1` test cube; `TEW_MAXDIST`, `TEW_MAXFACES`. | **Drew, but rejected in-game**: user said "alignment is not working" and it "shows walls where there are none". No depth test (panels draw through props). Parked. Default OBJ = offline `world` mesh. | `hook/README.md`, `hook/STATUS.md` |
| `hook/tango_minimap.py` | Top-down live minimap (player dot, facing line; red walls, blue floors; F6/F7 zoom, F9, F10). | **Works** as a view; STATUS calls it the clearer presentation. **Default OBJ is still the offline `world` mesh** (wrong source per STATUS). | `hook/STATUS.md` "Recommended next improvements" |
| `hook/dump_live_area.py` `<pid> <out.obj> [radius] [cam xyz]` | Finds the live `hkpBvCompressedMeshShape` vtable, scans instances, writes shapes near the camera as OBJ in local units. | **Works** [data]: 77 shapes within 40 units, 7,034 verts / 4,769 faces. **Blocking not verified** (open). Vtable is session-specific. | `hook/STATUS.md` |
| `hook/find_live_shapes.py <pid>` | Scans for `world` tree domains, derives the shape vtable (`tree = hit-16`, `shape = tree-112`). | **Works**; must re-run after each game restart. | `hook/STATUS.md` |
| `hook/validate_shapes.py <pid>` | Checks a hard-coded list of candidate addresses. | **Stale**: addresses belong to one session. Keep as example only. | script |
| `hook/decode_live_shape.py <pid> <tree> <out.obj> [scale]` | Decodes one shape tree to OBJ at a scale (default 128). | **Works** (single shape). Has a hard-coded `sys.path` to `<Command_console>`. | script |
| `tango_collision_live.py` (root; copy in `tew_map_export/scripts`) | Library: `Proc` (process memory), `dump_shape`, `build_mesh`, `find_tree_domains`; also decodes `world` to OBJ/PLY. | **In use** by the live tools and the offline map exporter. | `pipelines/` (map pipeline) |
| `ew_layer_log.py` (root; repo copy in `tew_map_export/scripts/extras`) | Links the dormant `idLogFileWriter` into the print list, sets `logFile=2` and `g_debugLayers`. Commands: `--check`, `--undo`, `--off`, `--dump-layers`, `--dump-entities`, `--where`, `--save-info`, `--setcvar`, `--list-cvars`. | **Works and in use.** Most-referenced root script (49 refs). The chapter 6 live position (-4.56, 7.14, -0.17) came from `--where` [in-game]. Its RVAs are build-specific; the build is not stated in the source (engine/layers_state.md s.7, [assumption] Epic 39,395,328 B), and the clean-exit log rename target is unsettled (CON-04 open) (2026-11-24, review). | `layer_logging.md` (root); `tew_map_export/docs/map_manifest_findings.md` |
| `set_cvar_live.py` (root) | Finds a live idCVar by name and writes the cached value at `+0x28`, bypassing the retail `production >= 4` / flag `0x10` gate. Imports `ew_layer_log` for process access. | **Unverified and undocumented**: no doc references it; no recorded result. | script docstring only |

Early copy of `ew_layer_log.py` (`<live install>\Command_console`, 2026-11-05) puts the writer's log at `<install>\base\qconsole.log`, renamed to `<install>\logs\qconsole.log` on exit. The later copy's `--check` prints the Saved Games path instead. Both are kept, marked, in [engine/console.md](../engine/console.md) section 6; CON-04 is open.

## Shared memory `Local\TEW_OVERLAY_SHM` (proxy, `d3d11_proxy.c`) [static, hook/STATUS.md]

| Offset | Type | Field |
|---|---|---|
| 0 | LONG | seq |
| 4 | u32 | magic `'TEWO'` (0x4f574554) |
| 8 | u32 | proj_count |
| 12 | u32 | dump_size |
| 16 / 20 / 24 / 28 / 32 | u32 | map_calls / unmap_calls / update_calls / bufs_scanned / tables_patched |
| 36 | u32 | reserved (1 = view/origin valid) |
| 40 | f32[16] | projection, row-major |
| 104 | f32[12] | view, 3x4 row-major |
| 232 | f32[4] | camera position (absolute render space) |
| 248 | u8[8192] | last matched constant-buffer window |
| 8440+ | u32, f32 | model_count, model_scans, model[8][16], model_t[8][4], model_kind[8] (read by `read_models.py`) |

Projection: `sx = 1.5697`, `sy = 2.7904` (fov about 65 degrees, 16:9). `ndc_x = sx*x/(-z)`, `ndc_y = sy*y/(-z)`; screen `x=(ndc_x*0.5+0.5)*W`, `y=(0.5-ndc_y*0.5)*H`. [in-game: test cube centred]

## Coordinate transform

- `p_render = p_local * 128`, uniform, no offset, no rotation. [data: camera / 128 lands inside mesh domains] [in-game: test cube]
- ~~Per-area world-origin shift needed (`render = world + origin`), view translation about (-932.9, -410.1, 481.0)~~ → superseded: the proxy reads camera position directly; no origin shift is needed (2026-11-07, `hook/STATUS.md`; the older claim is in `experiments/early_investigations.md`).

## What works / what does not

Works:
- Camera, view and projection capture every frame (proxy). [in-game]
- Live shape decode: 77 shapes near the player, 7,034 verts. [data]
- Layer, entity and position dumps from `ew_layer_log.py`. [in-game]

Does not work / open:
- The offline `world` mesh is **world-brush / clip collision, not the prefab room collision**. The player walks through it. [in-game] Do not present it as room collision.
- Overlay alignment rejected by user (2026-11-07). [in-game]
- Live-shape collision not confirmed: nobody walked into a dumped shape in an open spot. Test: dump, view in minimap, walk into it. If it passes through, look for other shape classes (`hkpConvexVerticesShape`, `hkpBoxShape`, `hkpListShape`, `hkpStaticCompoundShape`). [assumption until tested]
- No depth or occlusion in the 3D overlay; use the minimap.
- Vtable and shape addresses are session-specific; re-find after restart. Coverage is manual (no auto re-dump on area change).

## Sources

- `hook/README.md (not in this repo)` (2026-11-07 16:37)
- `hook/STATUS.md (not in this repo)` (parked 2026-11-07)
- `hook/d3d11_proxy.c (not in this repo)`, `hook/tew_capture.c` (headers)
- `hook/ (not in this repo)*.py` (headers: inject, launch_inject, watch_inject, read_shm, read_models, project_live, tango_overlay, tango_minimap, dump_live_area, find_live_shapes, validate_shapes, decode_live_shape)
- `ew_layer_log.py (not in this repo)`, `set_cvar_live.py`, `tango_collision_live.py` (docstrings)
- `layer_logging.md (not in this repo)`
- `overlay_notes.md (not in this repo)` (superseded header)
