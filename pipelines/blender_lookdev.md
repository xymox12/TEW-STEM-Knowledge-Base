# Blender look-dev preview for Sebastian (`pl0000`)

Summary. A Blender 5.3 scene that reads the same PNG sheets the game builds use
and shades the 12 pl0000 default materials with groups built from the stock
pixel shaders. It is a **preview**: it never writes game files and never bakes
its output back into a sheet. The game remains the judge; B7 / package payloads
stay the shipping routes. Work folder:
`<Command_console>\blender_lookdev\` (not in this repo). Scene:
`pl0000_lookdev.blend`. Loader:
`tew_lookdev_addon.py`. Checkpoints:
`claude/blender_lookdev_checkpoint1.md` (inventory/spec), `…checkpoint2.md`
(scene/loader), `…checkpoint3.md` (ch5 calibration); `claude/` is not in this repo.

## 1. What the preview covers

The default export is body `pl0000_ng` + head `pl0010_ng`: 12 material slots,
one per game material. The exporter's 18-material table also contains
`pl0000_head_c_ng` (alias target) and the `pl0020` clothes/coat/cornea/head plus
`pl0010_eye_screen_ng`; those are not drawn on the default primitives and the
pl0020/coat set is out of scope for this phase.

| material | group | SSS | alpha |
|---|---|---|---|
| `pl00_clothes_c_ng` | `TEW_SkinCloth_SSS` | `ssssskin` | OPAQUE |
| `hand_c_ng` | `TEW_SkinCloth_SSS` | `ssssskin` | OPAQUE |
| `pl0010_face_c_ng` | `TEW_SkinCloth_SSS` | `ssssskin` | OPAQUE |
| `pl0000_teethtongue_c_ng` | `TEW_SkinCloth_SSS` | `ssssskin` | OPAQUE |
| `pl0000_tools_c_ng` | `TEW_Lit` | — | OPAQUE |
| `pl0000_tools_metal_c_ng` | `TEW_Metal` | — | OPAQUE |
| `pl00_eye_c_ng` | `TEW_Eye` | `ssssskin` | OPAQUE |
| `pl00_eye_cornea_c_ng` | glass shell (eye family) | — | BLEND |
| `pl0010_hair_c_ng` | `TEW_Hair` | — | MASK 0.9 |
| `pl0010_beard_c_ng` | `TEW_Hair` | — | MASK 0.9 |
| `pl0010_eyelash_c_ng` | `TEW_Hair` | — | MASK 0.9 |
| `pl0000_eye_occlusion_c_ng` | `TEW_Overlay` | — | BLEND |

The chapter 5 `inner_recesses` decl is the canonical parameter set. The engine
decl parser keeps the **first** occurrence of a duplicate key
([formats/decl_material.md](../formats/decl_material.md)); later duplicate
`ssssstrength`/`newspecularscale`/`clipthreshold`/`powergloss` lines are
ignored. The exporter's JSON already used the first values.

## 2. Shader maths used by the groups

Disassembled from the stock `.pd3d` in `common.tangoresource` with
`D3DCompiler_43.dll`/`D3DDisassemble`; see
[engine/renderprogs.md](../engine/renderprogs.md) s.5c for the instruction-level
summary. Read items:

- **Albedo:** VT diffuse is sRGB-decoded, YCoCg-R reconstructed, then squared
  (`r0 = r2*r2`). The direct `transmissionmap` sample is squared too. Look-dev
  Base Color = `linear(sheet)^2`.
- **Plain `lppalbedocharacterwithspec`:** one render target. Diffuse =
  `VT albedo² * lightbuffer * saturate(2*(1-metalness))`; spec from the
  light-prepass spec buffer t10 and env map t8, with a Beckmann-like lobe
  (`0.22*exp((n2-1)/(r2*n2))/(π*r2*n2²+1e-5)`, clamp 5; `n2 = NdotH²`,
  `r2 = r²`), `speculartint`,
  `newspecularscale`, Fresnel; transmission from t11. Tools/leather and metal
  use this plain program (no `sssprogram`).
- **`lppalbedocharacterwithspec_outputseparatespecular`:** same maths but two
  targets. o0 is the diffuse-only result when `ssssstrength > 0.001` and
  `wsssssseparatespecular != 0`; o1 is the spec/env/transmission result.
  Materials with an `sssprogram` are drawn with this variant (TEX-T57, in-game
  colour probes).
- **`ssssskin`:** 17-tap 1D depth-aware screen blur. t0 `ssssscattermask`, t1
  `viewcolormap`, t2 `viewdepthmap`, t12 `separatespecularrt`. Offset =
  `sssdirection * ssssstrength * kernel_i.w * 0.01 / max(depth,1)`, scaled by
  the scatter mask; depth reject `min(abs(depth_centre-depth_sample)*15,1)`;
  accumulate `kernel_i.xyz * colour`; add t12; write alpha 0. `ssssstrength` is
  a width multiplier, not a colour gain. `ssscolor1..5`, `ssscolor*radius/weight`,
  `ssssfalloffrgb`, `ssssstrengthrgb` and `sssubsurfacecolorscale` are **not in
  `ssssskin`'s cbuffer**; the consumer of those keys is open (TEX-OI-57).
- **`lppalbedoalphaforwardanisotropic` (hair/beard/lash):** t0 normal, t1
  transmap squared, t2 spec, t3 flow, t4 hair LUT, t5–t7 probes; anisotropic
  tangent highlight, probes/backlight, alpha from transmap. No `discard`; the
  MASK cut-out is an alpha-test state at `clipthreshold` 0.9. The separate
  `lppalbedohair`/`lppbeardng`/`lppeyelash` programs exist but no stock copy of
  these decls names them; the actual sound selector is open (TEX-OI-58).
- **`lppalbedoalphaforward_eye`:** `powergloss/128` roughness-like value,
  Beckmann/GGX-like lobes for parallel/multipass lights, env map with
  `envmapstrength`/`envmapdiffusestrength`/`envmapambientstrength`, Fresnel,
  `newspecularscale`, `metalness`; alpha from transmap. Cornea is BLEND.
- **`basicfilterocclusion`:** screen-space filter card (2 constants), not a lit
  material.

## 3. Node groups

`TEW_SkinCloth_SSS`, `TEW_Lit`, `TEW_Metal`, `TEW_Hair`, `TEW_Eye`, plus
`TEW_Overlay` for the eye-occlusion card. Albedo is exact; spec is close;
EEVEE lighting and subsurface are approximate; normal/spec/power are display
only (TEX-OI-37). The group frames state `READ / APPROX / VIEW ONLY`.

- `TEW_SkinCloth_SSS`: `Subsurface Weight = ssssstrength × scale / 7.5 × mask`;
  roughness `1 - powergloss/256 + bias`; spec level from the spec sheet;
  metalness-reduces-diffuse is exposed but the group keeps metallic at 0 for
  the cloth/skin pass.
- `TEW_Lit`: same albedo/roughness, no SSS; leather.
- `TEW_Metal`: metallic 0.85, spec tint (0.99,0.76,0.44), roughness from 105;
  `spec_gain` 0.5 / roughness bias -0.15 in the chapter 5 pass.
- `TEW_Hair`: Principled anisotropic 0.3–0.5, alpha mask, tint from the decl.
- `TEW_Eye`: eyeball; cornea is a transparent/glossy fresnel shell (a
  Principled alpha shell washed out the iris in EEVEE).

## 4. Loader and compression preview

`tew_lookdev_addon.py` (installed in Blender user add-ons; TEW sidebar) reads
`materials.json`, applies `look.json` global/per-part params, and for each part
uses a look-folder override if present, else `stock/`:

```
<part>.png      diffuse         <part>_sss.png   SSS mask
<part>_n.png    normal (view)   <part>_i.png     material map
<part>_s.png    spec (view)     <part>_t.png     translucency (created)
<part>_p.png    power (view)
```

The watch timer re-applies on a 1 s signature change. Size and MASK-alpha
warnings are the first `kit check` tier; protected-texel/mask-IoU checks are
open.

Compression preview calls `scripts/compress_preview.py`, which invokes
`tew_texture_import/scripts/bimage_writer.py` and the stock decoder. The tweed
look sets `encode_size [2048,2048]` and reports a 2048 BC1 10-mip preview; opaque
diffuse uses BC1, MASK/BLEND diffuse and hair normals use BC3, material maps R8.
The preview cache is `cache/compress/`.

## 5. Chapter 5 rig and calibration

`CH5_Morgue` is a second Scene with linked copies of the body/head, three
cameras and a light group from
`dump\chapters\inner_recesses\lights.json`. Conversion follows
[formats/lights.md](../formats/lights.md) s.5/s.8:
`color=rgb/max`, `intensity=max*20`, `range=max(radius)/128`,
`decay=clamp(falloffExp,0.5,4)` (2.0 when missing); Blender energy =
`intensity*0.35` first-pass W. The character is at the morgue-room centre
(local `-356.95, 427.10, 3.27`); the map light X is mirrored to the camera side.
Two non-map lights stand in: a 16 W neutral disk (0.7 m) for the game's
per-character lantern/flashlight and an 8 W cool disk (1.6 m) for the
tiled-wall bounce. Ellipsoid
falloff, light prepass/probes/shadows and the room geometry are not reproduced.

Cameras: `CH5_full (2.05,0,0.42)` 55 mm, `CH5_medium (1.30,0,0.55)` 65 mm,
`CH5_face (0.55,0,0.66)` 90 mm; 960×540; AgX, look None, exposure 0.9;
compositor Hue/Sat 0.72 and Color Balance lift (0.94,1,1)/gain (1,0.97,0.94).

Patch-based CIEDE2000 against four stock chapter 5 screenshots (hand-placed
boxes, not registered) [in-game, user]:

| part | ΔE00 |
|---|---:|
| hair | 0.98 |
| trousers | 0.84 |
| vest | 1.85 |
| shirt | 2.76 |
| leather strap | 3.10 |
| boots | 3.92 |
| skin cheek | 4.54 |
| skin forehead | 5.10 |
| metal buckle | 4.40 |

Character materials are close; the tiled room and exact camera coordinates are
not matched (the user did not supply `getviewpos`). The metal buckle is the
weakest at 4.40. Details, light table and caveats:
`claude/blender_lookdev_checkpoint3.md` (not in this repo); renders/comparison
in `<Command_console>/blender_lookdev/renders/`.

## 6. Regeneration

```powershell
$env:TEW_GAME_ROOT = "<stock install>"
$env:TEW_WORK = "<stock install>\Command_console\blender_lookdev\source"
python "<stock install>\Command_console\tew_character_export\scripts\export_character.py" `
  --character pl0000 --textures full --no-rigged --no-render `
  --out "<stock install>\Command_console\blender_lookdev\source"

& "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" --background --factory-startup `
  --python "<stock install>\Command_console\blender_lookdev\scripts\build_scene.py"
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" --background `
  --python "<stock install>\Command_console\blender_lookdev\scripts\build_ch5_rig.py"
```

`stock/` is assembled from the exporter's `textures/char` plus
`bimage_source.py` for the masks/material maps/power maps. `source/`, `stock/`,
`cache/`, the tweed PNG and logs are git-ignored; the `.blend` and the small
render references are the only binaries intended to travel.

## 7. Limits and open items

- Preview only; does not bake or ship. B7/package payloads remain the shipping
  routes.
- Normal/spec/power are display-only (TEX-OI-37); clothes/tools power maps are
  VT and not decoded by the exporter, so that input is blank.
- Eye-occlusion overlay is disabled at alpha 0 in the neutral scene; turning it
  on still washed the iris in the first pass.
- SSS is EEVEE subsurface, not the 17-tap screen blur; hair is Principled
  anisotropy, not the LUT/probe chain; cornea is a glass proxy.
- Chapter 5 exact camera/character coordinates are missing; the rig is a visual
  match. The per-character lantern light is a proxy.
- Open rows added: TEX-OI-57 (ssssskin kernel/SSS colour keys), TEX-OI-58 (hair
  program selector), TEX-OI-59 (ch5 reference coordinates), TEX-OI-60
  (character-light proxy). TEX-T62 records the preview calibration.

Evidence: [static, 2026-12-06 disassembly]; [data, full-texture export and
stock PNG sizes]; [in-game, user-run screenshots 2026-12-06]. The Blender
version is 5.3.0.0; no Blender MCP tools were available, so scene work was
headless.
