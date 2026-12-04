# In-game collision overlay (#2): live camera investigation

> **Update (D3D11 proxy):** the memory-scanning approach below was superseded.
> `Command_console/hook/` now contains a working data-only D3D11 proxy
> (`d3d11.dll` + `d3d11_orig.dll` in the game folder) that captures the real
> camera, a 3x4 view matrix and the projection every frame into
> `Local\TEW_OVERLAY_SHM`. `tango_overlay.py` draws the mesh in a transparent
> click-through overlay; the projection was validated in-game with a synthetic
> cube. See `Command_console/hook/README.md` for the install/use and for the
> one remaining issue: the offline mesh is in **local map space**, so the
> per-area placement transform is still needed to align it with the absolute
> camera.
>
> The notes below are the earlier (failed) memory-scanning route; keep them
> only as background.

Status: **projection found, view matrix located, world-space origin unresolved.**
Offline mesh decode is done and validated (`tango_world_offline.py`).

## What is proven

### 1. The offline `world` mesh is only part of the collision
The decoded `losing_grip` mesh (2,089 verts / 1,304 faces) does **not** cover the
prefab interiors the player is in (asylum file room, burning house). It is the
world brush/clip collision: a few sparse clusters plus the giant block-0
world-bounds shell. Prefab/static-model interiors carry their own collision.

So projecting the offline mesh in the current room correctly shows nothing.

### 2. Projection matrix (found, unique)
Scanning the process for a row-major perspective matrix whose `sy/sx` equals the
16:9 aspect found exactly one hit:

```
0x1b8d428e60c   (heap; the address moves on level load)
row-major:
  [ 1.56969  0        0        0 ]
  [ 0        2.79043  0        0 ]
  [ 0        0       -1       -1 ]
  [ 0        0       -4        0 ]
```

=> OpenGL convention (near = 2, far = infinity), fov ≈ 65° horizontal.
sx = 1.56969, sy = 2.79043.  Screen: `x=(vx*sx/(-vz))*0.5+0.5`,
`y=0.5-(vy*sy/(-vz))*0.5`, with `v = view * world`.

Re-find it with a fast scan: look for `1.0f` at matrix+44, zeros at +4..+19 and
+24..+39 and +48..+55, and `|sy - sx*16/9| < 0.02* sy`.

### 3. A live view matrix that tracks the camera (found)
Immediately **after** the projection matrix:

```
0x1b8d428e64c   (same heap block, moves on level load)
```

It is stored **column-major** (idRenderMatrix style). Using the columns
`c0,c1,c2` and translation column `c3`:

```
v = c0*world.x + c1*world.y + c2*world.z + c3
```

Differential test (two full scans with a mouse yaw between them) showed its
rotation changing by exactly the mouse rotation (24.2°), while static matrices
did not. So it is the gameplay view (or a view directly derived from it).

### 4. There is a world-space origin shift
The view matrix translation is around `(-932.9, -410.1, 481.0)`, which is far
outside the playable area in the collision frame (the camera is in the file
room near `(-100, 200, 10)`). The renderer applies a per-frame world-origin
shift so coordinates stay near zero. The transform is:

```
render = world + origin        (origin is a float3; sign not yet confirmed)
```

Until `origin` is found, the view matrix cannot be combined with the offline
mesh.

## Useful live facts

* Process is `EvilWithin.exe`, 64-bit, ASLR base varies (e.g. `0x7ff79a620000`).
  PIDs change on restart; re-detect.
* Game is DX11 (imports `D3D11CreateDeviceAndSwapChain`).
* `world` resource of the current chapter is loaded in memory; scanning for its
  32-byte tree AABBs finds the shapes (see `tango_collision_live.py`).
* The per-frame camera buffer around `0x1b8d8e57xxx` (origin+viewaxis) is a
  transient scratch buffer and is overwritten; do not cache it.
* A desk lamp's shadow view (a good world-space reference) is at the same
  scratch region while it lives; its origin was `(-112.25, 193.18, 14.39)`.
* Sending relative mouse input works (`SendInput` with `MOUSEEVENTF_MOVE`);
  move the mouse up (negative dy) to pitch the view up.

## Next steps (recommended order)

1. **Find the world-space origin** (`tr.viewParms.worldSpaceOrigin` or the
   constant-buffer equivalent), then `world = render - origin`.
   - Search the renderer's view struct / constant buffer for a float3 that
     satisfies `origin = render_cam - world_cam`, using the desk lamp
     `(-112.25,193.18,14.39)` and its known screen pixel as the constraint.
   - Alternatively hook D3D11 `Map`/`UpdateSubresource` and read the constant
     buffer once (needs injection — ask first).
2. **Get collision for interiors.** The current room's collision is not in the
   chapter `world` resource. Options:
   - decode the prefab/bmodel collision (new format work; `_area1.bmodel`
     starts with `LPP` and is compressed/high-entropy), or
   - use the **live** Havok shapes (the runtime decoder in
     `tango_collision_live.py` already reads `hkpBvCompressedMeshShape`).
3. **Overlay.** Once the transform is known:
   - transparent, click-through, always-on-top window (tkinter chroma-key or
     Win32 layered window),
   - read the view matrix each frame + the fixed projection,
   - project the offline (or live) mesh, draw walls red / floors blue,
   - hotkeys to toggle and cycle chapter.

## Reusable probe scripts (temp dir)

`cam_scan.py`, `cam_scan_up.py`, `cam_diff2.py`, `cam_diff_col.py`,
`camfloatscan2.ps1`, `project_lamp.py`, `aabbscan.ps1`,
`m/search` helpers. The differential pattern is:

1. full scan for the candidate layout, store `addr -> values`;
2. send a mouse yaw with `SendInput`;
3. scan again, diff by address (rotation change ⇒ camera).
