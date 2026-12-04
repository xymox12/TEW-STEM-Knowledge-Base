# TEW collision overlay — working pipeline

Status: **PARKED — see `STATUS.md` for the current, honest state.**

Live camera + projection capture works and the overlay draws in-game, but the
alignment result did not satisfy the user. Critically:

> **The offline `world` mesh is world-brush / clip collision, NOT the collision
> the player hits inside prefab rooms — the player walks straight through it.**

The correct collision source is the **live `hkpBvCompressedMeshShape` instances**
in the running process (see `dump_live_area.py`), not the offline `world`
resource. Do not present the offline mesh as "the room collision".

## What is installed

The game folder `<live install>\` now contains two files:

| file | purpose |
|---|---|
| `d3d11.dll` | our proxy; forwards all 51 exports to `d3d11_orig.dll` and hooks `D3D11CreateDeviceAndSwapChain` only to capture the context vtable |
| `d3d11_orig.dll` | a copy of `C:\Windows\System32\d3d11.dll` used by the proxy's forwarders |

**To revert completely:** close the game, delete `<live install>\d3d11.dll`
(keep or delete `d3d11_orig.dll`). The game then uses the system d3d11 again.

The proxy does **not** replace rendering. It only wraps `Map`/`Unmap` on the
game's `ID3D11DeviceContext` to look for the projection matrix in uploaded
constants.

## Captured data (`Local\TEW_OVERLAY_SHM`)

The proxy publishes the **view constant block** every frame. The observed
layout (208-byte buffer) is:

```
offset  0   misc params (16,16,20,0, light/shadow params)
offset 64   (0,0,-0.5,0.5)
offset 80   camera position (x, y, z, 1)        <- absolute render space
offset 96   view matrix, 3 rows of 4 floats      <- world -> view (row-major)
offset 144  projection matrix, 4x4 row-major     <- [sx 0 0 0; 0 sy 0 0;
                                                      0 0 -1 -2; 0 0 -1 0]
```

Projection: `ndc_x = sx*x/(-z)`, `ndc_y = sy*y/(-z)`, `z` is the view-space z
(negative in front).  Screen: `x=(ndc_x*0.5+0.5)*W`, `y=(0.5-ndc_y*0.5)*H`.

The shared memory struct (packed) used by `tango_overlay.py`:

```
0   LONG  seq
4   u32   magic 'TEWO'
8   u32   proj_count
12  u32   dump_size
16  u32   map_calls
20  u32   unmap_calls
24  u32   update_calls
28  u32   bufs_scanned
32  u32   tables_patched
36  u32   reserved (1 = view/origin valid)
40  f32[16] projection
104 f32[12] view (3x4)
232 f32[4]  camera position
248 u8[8192] last matched buffer window
```

## Overlay / minimap

```
python Command_console\hook\tango_overlay.py  [mesh.obj] [WxH]
python Command_console\hook\tango_minimap.py  [mesh.obj]
```

`tango_overlay.py` (3D):
* transparent, click-through, always-on-top, no focus stealing
* red = walls, blue = floors; far faces and the giant world shell are skipped
* filled translucent panels, sorted far→near (no true depth test: panels can
  still show through props — this is a known limitation)
* **F9** hide/show, **F8** walls-only, **F10** quit
* `TEW_TESTBOX=1` draws a synthetic cube 120 units ahead (projection check)
* `TEW_MAXDIST`, `TEW_MAXFACES` tune the distance/face budget

`tango_minimap.py` (top-down, clearer):
* green dot = player, green line = facing; red walls, blue floors
* **F6/F7** zoom out/in, **F9** hide/show, **F10** quit

The test cube was verified perfectly centered in-game, so the camera/view/
projection math is correct.

## Live-shape dumping (correct collision source)

```
python Command_console\hook\dump_live_area.py <pid> <out.obj> [radius]
```

Finds the live `hkpBvCompressedMeshShape` vtable, scans all instances, and
writes the shapes overlapping the camera as an OBJ in local coords (view with
scale 128). See `STATUS.md` for the open verification question.

## Scale is 128 (verified); source mesh is the problem

The collision geometry is in **1/128 of the render units**:

```
p_render = p_local * 128
```

No offset or rotation is needed. Evidence: dividing captured camera positions
by 128 lands inside the mesh domains (`x[-929,724] y[-26,613] z[-3.8,61.4]`),
and the synthetic test cube projects perfectly centered.

That only proves the **transform** is right. It does **not** make the offline
`world` mesh the right source: in prefab rooms the player passes through it.

### In-game validation (offline mesh — NOT authoritative)

`validation_indoor.png` is a capture of the offline-mesh overlay. The lines line
up with some room walls, but this mesh is not the room's actual collision, so
the capture must not be read as confirmation. Use the live-shape path instead.

## Area coverage

The decoded `world` resource covers the chapter's **world-brush** collision
only. Prefab rooms, props and outdoor cliff areas get their collision from
other data. In those areas the offline overlay shows holes, wrong panels, or
nothing — `drawn=0` is expected.

The live prefab collision (`hkpBvCompressedMeshShape`, see `STATUS.md`) is the
source that matches the rooms.
