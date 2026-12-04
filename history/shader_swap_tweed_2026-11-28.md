# Raw checkpoint: shader-swap tweed on Sebastian's clothes, 2026-11-28

User-run in-game session (chapter 5, Inner_Recesses) with Claude, following the
static render-program binding RE (`history/renderprog_binding_2026-11-28.md`).
Full chronological log: `Command_console/shader_swap/FINDINGS.md`.
Distilled: `engine/renderprogs.md` s.5b, `STATUS.md`, TEX-T57, TEX-OI-53.

## Sequence (times local)

- 00:34-01:29: SSS-pass probes in `ssssskinvmtr` (passthrough, UV debug, tweed
  under several names, magenta loose file). UV debug covered the whole garment
  (TEXCOORD0 = 0..1 material UV); every texture sample returned a constant
  blocky image. Explained later by the `.shaderbin2` tables: t0 =
  `pagetablemap`, t3 = `viewcolormap`.
- 11:05-11:19: `samp_tex_` naming, shipped-slot (`maskprobe`) and
  full-signature (`fullsig`) probes, all the same blocky image -> Ghidra task.
- 17:16: Ghidra result (slot tables from `.shaderbin2`).
- 17:19-17:32: `_onlyvmtrs` tweed/red albedo + `ssssskinvmtr` t3 passthrough:
  clothes stock. UV debug SSS: whole garment. => the named albedo program
  does not draw the clothes.
- 17:35 colour probe 1 (stock decl): base albedo blue -> accessories blue,
  clothes stock (`__tess` red, cutscene green, `__tesscutscene` yellow,
  `_onlyvmtrs` magenta, `_onlyvmtrscutscene` cyan not seen).
- 17:38 colour probe 2: `lppalbedocharacterwithspec_outputseparatespecular`
  orange -> clothes, face, hands cream. SSS materials use this variant.
- 17:41 tweed shader in `_onlyvmtrs_outputseparatespecular`: our shader
  draws the clothes; t8 not the tweed (salmon panels).
- 17:44 raw t8: red waistcoat fronts + tie, black elsewhere (matches
  `pl00_clothes_m`). 17:46 key -> packaged `pl0000_clothes_sss_mask_ng`:
  mask shown correctly => key binding works, tweed path unresolved (no loose
  hook).
- 17:49 with `loose_mode.py enable`: tweed PASS; tie shiny.
- 17:55/17:58: spec gain 0.06 still plastic, 0 PASS.

## Shader facts (data, `sb2.py`/`sig.py` session scripts)

- `_onlyvmtrs` and `_onlyvmtrs_outputseparatespecular` fragment textures:
  t0 pagetablemap, t1 physicalvmtrmappingsmap0, t2 physicalvmtrpagesmap0,
  t3 physicalvmtrpagesmap1, t4 physicalvmtrpagesmap3, t5
  lightprepasssurfacepropertybuffer, t6 propertytablemap, t7
  lightprepassnormals, t8 transmissionmap, t9 dynamicenvmap, t10
  lightprepasslightbuffer, t11 lightprepassspecularbuffer, t12
  lightprepasstransmissionlightbuffer, t13 translucencymask.
- Albedo ISGN: TEXCOORD0,1,2,4 + SV_Position (v4); `__tess` variants
  TEXCOORD0,1,4,5 + SV_Position. `_outputseparatespecular*` OSGN: SV_Target0
  and SV_Target1. `ssssskin*` ISGN: TEXCOORD0-4 + SV_Position (v5).
- Program ids kept by `install_pd3d_package.py`: `_onlyvmtrs` 12651aa0,
  `ssssskinvmtr` fc7ced05, base 5e890ea1.

## State at end of session

Live: clothes decl patched (`apply_tweed.ps1`), `common.tangoresource` entry
`_onlyvmtrs_outputseparatespecular.pd3d` replaced, loose 2048 tweed. Undo:
`shader_swap/uninstall_shader_swap.ps1`. Texture iteration:
`shader_swap/update_tweed_texture.ps1 <png>`.
