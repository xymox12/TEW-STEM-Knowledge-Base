# CP5 CPU render fallback

Rendered actual skinned geometry from `sebastian_rigged.glb` and `sebastian_rigged_stored.glb` with a deterministic CPU rasterizer. The renderer reads each GLB's positions, indices, JOINTS_0, WEIGHTS_0, and inverse bind matrices, computes posed vertices, and depth-tests triangles into a z-buffer. It uses material base-color factors and fixed diffuse shading; it does not load textures. Old and stored exports share the same camera within each pair.

The camera is orthographic and frontal, looking from +X toward -X with Y up and Z across the image. Images are 680 x 680, with a fixed RGB background and implicit opaque alpha. Shading uses each triangle's geometric normal and a fixed directional light. This makes the comparison reproducible while keeping the actual geometry visible.

## Measured results

| Pose / view | Visible foreground pixels (old / stored) | Old-vs-stored changed foreground pixels | Max RGBA-channel delta | Old-vs-bind changed RGB pixels (old / stored) |
|---|---:|---:|---:|---:|
| Bind / full body | 66,181 / 66,181 | 0 | 0 | 0 / 0 |
| Head yaw 40° / head, collar, upper torso | 253,190 / 253,190 | 0 | 0 | 60,134 / 60,134 |
| Head pitch 25° / head, collar, upper torso | 249,603 / 249,603 | 0 | 0 | 65,272 / 65,272 |
| Wrist twist 90° / left wrist and hand | 93,016 / 94,088 | 58,019 | 201 | 89,170 / 41,536 |

The bind render has an exact old/new pixel match: maximum RGBA-channel delta is **0**, and 66,181 foreground pixels are visible. Both head poses also match pixel-for-pixel between exports while changing visibly from bind in the crop. The wrist pose produces a visible old/new difference in 58,019 foreground pixels. The contact sheet shows the frontal face, collar, sleeves, and close wrist/hand view for both exports.

The wrist pose uses `joint=l_hand`, world axis `[0.3064229521, -0.6135924073, -0.7277426277]`, and 90 degrees. Head yaw uses `joint=head`, axis `[0, -1, 0]`, 40 degrees; head pitch uses `joint=head`, axis `[1, 0, 0]`, 25 degrees. These axes are shared for the old and stored files.

## Reproduction and outputs

Run from the repository root with the existing PyCharm interpreter:

```powershell
$py = Join-Path $env:USERPROFILE 'PycharmProjects\PythonProject\.venv\Scripts\python.exe'
& $py scripts\cpu_render_cp5.py
```

The script writes paired PNGs, `cp5_pose_comparison.png`, and `cp5_pose_metrics.json` to `config.WORK/renders/stored/cpu_fallback/`. The full metric JSON records foreground counts, changed pixels, z-buffered triangle counts, and pose-versus-bind image deltas.

This is a geometry comparison, not a texture, material, or real-time renderer validation. Fixed flat material tints and diffuse shading simplify visual appearance; they do not affect the old/new geometry comparison.
