# Render programs and material texture binding (idTech5 / "tango", PC D3D)

Summary: a render program's texture slots are **not** derived from the compiled
DXBC. Each program ships two files: a metadata/definition file
(`generated/renderprogs/shader_retail/pc_d3d/<program>.shaderbin2`) and the stage
binaries (`generated/shader_retail/hlsl_pc/<program>.<stage>d3d`). The
`.shaderbin2` supplies eleven 16-bit renderparm tables; entry *i* of the
fragment texture table is the renderparm bound to register **t*i***. The `.pd3d`
is only the machine code handed to `CreatePixelShader`. Resource names in the
DXBC (`samp_tex_<parm>`) are build-time artefacts and are ignored at runtime.
[static, 2026-11-28; in-game results s.5b; build `6310988039db...`; full write-up
`claude/shader_binding_finding.md (not in this repo)`, dumper
`claude/shaderbin_tables.py`]

## 1. Files and load order

For program `P` in `common.tangoresource` (same pattern in every package that
ships programs):

| entry | path |
|---|---|
| decl | `generated/decls/renderprog/P.decl` (source text; the includes it names are **not** shipped) |
| metadata | `generated/renderprogs/shader_retail/pc_d3d/P.shaderbin2` |
| pixel | `generated/shader_retail/hlsl_pc/P.pd3d` |
| vertex | `generated/shader_retail/hlsl_pc/P.vd3d` |
| old/non-D3D | `generated/renderprogs/shader_retail/pc/P.shaderbin2` (not used by the PC D3D path) |

`FUN_1401db4d0` loads metadata first, then the stage binaries. In retail
(`productionMode = 3`) metadata load failure is fatal; there is no source
compile. [static]

```
prog = ...
FUN_1401e2190(name, profile=1)   -> generated/renderprogs/%s/%s/%s.shaderbin2
                                    %s = shader_retail, "PC_D3D", name
FUN_1401db320(reader, prog+0x70) -> magic 0xB6886A97, checksum, deserialize
FUN_1401e1bd0(prog+0x70)         -> 11 parm tables
FUN_1401ede40(prog)              -> .pd3d/.vd3d, then CreatePixelShader/VertexShader
```

* `+0xb8` on the fs object builds the filename; **`+0x150` is the open**
  (the `loose_mode.py` hook target). (Corrects the earlier KB wording.)
* The `.pd3d` payload is `[u32 id][u32 BE DXBC size][DXBC]`. The loader
  byte-swaps both fields and accepts the file when `id == hash(program name)`
  (`FUN_140d577b0`). **No DXBC hash, size or content check.**
* The `.shaderbin2` checksum is checked only when `productionMode == 0`;
  retail (3) skips it. The per-stage timestamp/id check also runs only when
  `productionMode > 4`, so a patched `.shaderbin2` loads. [static]

## 2. `shaderbin2` format and the tables

```
+0x00 u32 magic    b6 88 6a 97  (LE read 0x976A88B6; engine byte-swaps to 0xB6886A97)
+0x04 u32 checksum
+0x08 u32 name_len
+0x0c char[name_len]
+..   f32, f32 3.5
then 11 tables:
  u32 count (big-endian in the file)
  count * (u32 len (little-endian), char[len])
then include list ([u32 len][path][u32 hash] each) and the expanded HLSL source
```

`FUN_1401e1fb0` reads one table:

```c
count = bswap32(read_u32());
for (i = 0; i < count; i++) {
    name = read_string();                       // [u32 LE len][chars]
    parm = dict_find(&DAT_149b8c0f0, name);     // global renderparm registry
    if (!parm) { log("render parm '%s' not found for program"); return 0; }
    table[i] = (u16)parm->handle;               // idRenderParm+0x68
}
```

* `DAT_149b8c0f0` = renderparm registry (`idDict`), `FUN_1403ac660` = lookup.
* `DAT_142901188` = `idRenderParm*` array; `+0x08` name, `+0x68` handle,
  `+0x6c` type (1..3 = texture, 0 = vector).
* In-memory tables at `prog+0x120`, `+0x228`, `+0x330`, `+0x438`, `+0x540`,
  `+0x648`, `+0x6a0`, `+0x6f8`, `+0x750`, `+0x7a8`, `+0x800`; each is an
  `idList<u16>` (base `+0`, count `+8`, capacity `+0xc`).
* `FUN_1402f1090` marks per-stage usage bytes from these handles after load.

## 3. Slot -> parm for the clothes programs [data, dumper output]

`sssskin` (stock SSS), fragment texture table:

`t0 ssssscattermask, t1 viewcolormap, t2 viewdepthmap, t3 sssscolormap,
t4 lightprepasssurfacepropertybuffer, t5 pagetablemap, t6 physicalmappingsmap,
t7 physicalpagesmap0, t8 physicalpagesmap1, t9 physicalpagesmap2,
t10 beckmannmap, t11 dynamicenvmap, t12 separatespecularrt`

`ssssskinvmtr` (VT SSS variant): **no `ssssscattermask` at all**;
`t0 pagetablemap, t1 physicalvmtrmappingsmap0, t2 physicalvmtrpagesmap3,
t3 viewcolormap, t4 viewdepthmap, t5 sssscolormap, ..., t13 separatespecularrt`.

`lppalbedocharacterwithspec` (base albedo): `transmissionmap` at **t7**.
`lppalbedocharacterwithspec_onlyvmtrs`: `transmissionmap` at **t8**;
`translucencymask` t13; VT pages t0-t4; light-prepass buffers t9-t12.

The names line up 1:1 with the shipped DXBC's RDEF t-registers in every program
checked, which is what identifies the table. For `sssskin`/`ssssskinvmtr`/
`lppalbedocharacterwithspec*` only t00 (vertex constants), t04 (pixel constants)
and t08 (pixel textures) are non-empty; t04's names match `constantBufferP`.
[data]

## 4. Runtime binding model

For each draw:

1. The stage program is selected and its fragment texture table is walked in
   order; slot *i* is register *t*i*.
2. For handle `H` the engine finds the material stage's parm entry for the same
   renderparm. Material stage: `*(+0xa0)` entries (8 bytes each), `+0xa8`
   count, `*(+0xb0)` array of 16-byte image refs (`[0]` = `idImage*`).
3. Entry with `entry[0] & 0x1f == 0` = direct material image (`images[i]`);
   otherwise the entry's `+4` handle selects the global renderparm image
   (`manager + (handle+6)*0x10`).
4. The resulting images are set with `ID3D11DeviceContext::PSSetShaderResources`
   (vtable **+0x40**) and `PSSetSamplers` (**+0x50**) on `DAT_1489e73a8`
   (immediate) or `DAT_1489e73b0` (render thread). The exact wrapper function
   is still unidentified; the data path is proven. [static]

Material decl keys are overrides for these handles. The renderparm's default
comes from `generated/decls/renderparm/<name>.decl`:
`transmissionmap { Tex _black }`, `ssssscattermask { Tex _white }`,
`translucencymask { Tex _white }`, `separatespecularrt { Tex _viewColor0 }`,
`lightprepasslightbuffer { Tex _lightPrepassLightBuffer }`, etc. [data]

`useVirtualMapping` is a GPU shader constant; no CPU code reads it and it does
not disable plain image binding. [static; agrees with
`history/offatlas_2026-11-22.md`]

## 5. Consequences for a replacement shader

* The DXBC resource **name is irrelevant**; use any name at the right register.
* The replacement must keep the program's 4-byte id; the DXBC content is free.
* The program's `.shaderbin2` table is the whitelist. Adding a parm name to a
  DXBC does nothing; adding it to the table requires a registered renderparm
  (or reuse an existing name) and repacking the `.shaderbin2`.
* To show a decl image in a replaced shader, pick a program whose table already
  has that key at a slot you can sample: `ssssskin` t0 `ssssscattermask`,
  `lppalbedocharacterwithspec` t7 `transmissionmap`,
  `..._onlyvmtrs` t8 `transmissionmap`.
* A slot above the table count is never set; it keeps the previous SRV (the
  "stale" image seen in early probes).
* **Replace the program the draw actually uses.** For a material with an
  `sssprogram`, that is `<lppalbedoprogram>_outputseparatespecular` (two
  outputs), not the named program (s.5b). Confirm with a solid-colour probe
  whose input signature copies the shipped `.pd3d` ISGN.

## 5b. In-game results and the working replacement route (2026-11-28 evening)

User-run tests in chapter 5 (Inner_Recesses), all through
`shader_swap (not in this repo)` (`FINDINGS.md`, `apply_tweed.ps1`). [in-game, user-run; TEX-T57]

* **Materials with an `sssprogram` are drawn with the
  `<lppalbedoprogram>_outputseparatespecular` variant**, not the named program.
  Colour probe 1: base `lppalbedocharacterwithspec` painted blue turned the
  accessories blue (belt, holster, buttons, gun stock, lantern) but not the
  clothes, although the clothes decl names that program. Colour probe 2:
  `lppalbedocharacterwithspec_outputseparatespecular` painted orange turned the
  clothes, face and hands cream (orange through the SSS blur/exposure). The
  variant has **two render targets**: o0 colour, o1 separate specular, which
  `ssssskin` reads back as `separatespecularrt`. Every replacement of the plain
  `_onlyvmtrs` program was therefore invisible. The selecting code is not
  located (TEX-OI-53). [in-game]
* `lppalbedocharacterwithspec_onlyvmtrs_outputseparatespecular` has the same
  fragment texture table as `_onlyvmtrs` (t8 `transmissionmap`, t10
  `lightprepasslightbuffer`, t11 `lightprepassspecularbuffer`); its constant
  table adds `ssssstrength`, `wsssssseparatespecular` before `fogcolor`
  (`renderpositiontoviewtexture` still at offset 48). [data, dumper output]
* **`ssssskin` writes the final colour of SSS materials**: it blurs
  `viewcolormap` (the albedo-pass output) with the decl's SSS weights, adds
  `separatespecularrt`, writes alpha 0 and **replaces** the colour. A
  zero-output SSS shader blacks the material out regardless of the albedo
  pass. [static (shipped asm), in-game]
* **Decl key -> slot is confirmed in game**: with the raw-t8 shader,
  `transmissionmap` pointed at the packaged `pl0000_clothes_sss_mask_ng`
  showed that mask on the clothes. [in-game]
* **An unresolved image path falls back silently to another material image**:
  the loose tweed path without the loose hook gave a red/black mask matching
  `pl00_clothes_m` (`spare1map`) on t8, not the `_black` default. With
  `loose_mode.py enable` the loose tweed is sampled. [in-game; fallback rule
  not located statically]
* **Working per-material recipe** (Sebastian's clothes tweed, PASS):
  1. decl `pl00_clothes_c_ng`: `lppalbedoprogram
     lppalbedocharacterwithspec_onlyvmtrs`, add `transmissionmap
     "characters/pl/pl0000/model/texture/pl00_clothes_tweed"`, keep stock
     `sssprogram ssssskin`;
  2. replace `lppalbedocharacterwithspec_onlyvmtrs_outputseparatespecular.pd3d`
     with o0 = tweed² × t10 light, o1 = t11 spec × gain (**gain 0**: 0.15 and
     0.06 looked plastic, the stock shaders vary shine per texel from the VT
     spec map). ~~no other decl uses `_onlyvmtrs`~~ → the **variant** is also
     used by 20 Ruvik material decls (`em8900/em8940/em8950`, 10 each in
     `an_evil_within` and `modelviewer`), all with `sssprogram ssssskinvmtr`;
     they get the replacement too. The **plain** `_onlyvmtrs` program is drawn
     by no stock decl, so replacing it is per-material (2026-12-01, [data];
     `check_onlyvmtrs.py`). The three cutscene render-program decls in
     `common` inherit the program but compile separate `...cutscene` programs.
  3. loose 2048 BC1 full-mip `.bimage` + `loose_mode.py enable` for fast
     iteration (packing into `inner_recesses.tangoresource` is possible but
     not needed for development).
  The 1254x1254 single-mip loose file was replaced by 2048 + mips for safety
  (1254 is not a multiple of 4); not proven to be required. [in-game]

## 5c. Stock shader maths for the Blender look-dev (2026-12-06)

Disassembled read-only from the shipped `.pd3d` in `common.tangoresource` with
`D3DCompiler_43.dll` / `D3DDisassemble`; the full listings and the per-material
table are `<Command_console>/blender_lookdev/` and
`claude/blender_lookdev_checkpoint1.md` (both not in this repo). This section is the instruction-level
summary used by the Blender groups; it does not replace s.3-5b. [static,
2026-12-06; data, decl text]

- **Albedo is squared.** In `lppalbedocharacterwithspec` the VT diffuse plane is
  sRGB-decoded (`exp2(log2(Y)*2.2)`), YCoCg-R reconstructed, then
  `r0 = r2 * r2` (asm 136-145). The direct `t7` sample is also squared
  (`r6 = r6 * r6`, 175-176); VT materials normally read black/default there.
  `lppalbedoalphaforwardanisotropic` squares its `t1` transmap the same way
  (174-175). Base colour in the Blender groups is therefore
  `linear(sheet)^2`.
- **`lppalbedocharacterwithspec` (plain, one RT).** Diffuse =
  `VT albedo^2 * lightbuffer * saturate(2*(1-metalness))` (252, 275-278); the
  light buffer is t9 plus the `lppmultipasscharacterlight*` terms. Spec uses the
  light-prepass spec buffer t10 and env map t8 with a Beckmann-like lobe
  `0.22*exp((n2-1)/(r2*n2))/(pi*r2*n2^2+1e-5)`, clamp 5, where
  `r = 1 - surfaceproperty.r*0.998`, `n2 = NdotH^2` (211-228), then
  `envmapstrength`, `speculartint`, `newspecularscale` and the Fresnel pair
  (233-255); transmission is t11 x squared t7 x translucency mask
  (256-277). Final adds fog at 278-288. Tools leather and metal use this plain
  program: their decls have no `sssprogram`, and the in-game base-albedo blue
  probe hit the leather/metal (TEX-T57).
- **`lppalbedocharacterwithspec_outputseparatespecular` (two RTs).** Same maths,
  cbuffer adds `ssssstrength` (368) and `wsssssseparatespecular` (384), fog moves
  to 400. With `ssssstrength > 0.001` and `wsssssseparatespecular != 0`, o0 is
  the diffuse-only result (`saturate(2*(1-metalness)) * VT albedo^2 * light`,
  275-288) and o1 is the spec/env/transmission sum (289-291); otherwise o0 is
  combined and o1 = 0. Materials with an `sssprogram` are drawn with this
  variant (s.5b, colour probes; TEX-T57). The selector code is still open
  (TEX-OI-53).
- **`ssssskin`.** 17-tap 1D depth-aware screen blur. t0 `ssssscattermask`,
  t1 `viewcolormap`, t2 `viewdepthmap`, t12 `separatespecularrt`; cbuffer
  `sssdirection`, `ssssstrength`, `ssssclipdistance`, `sssskernel0..16`.
  Offset = `sssdirection * ssssstrength * kernel_i.w * 0.01 / max(depth,1)`,
  scaled by the scatter mask (104-118); depth reject
  `min(abs(depth_centre-depth_sample)*15,1)`, disabled when
  `ssssstrength <= 0.001`; accumulate `kernel_i.xyz * colour`; add t12; write
  alpha 0 and replace the colour (264-286). `ssssstrength` is a **width
  multiplier, not a colour gain**. The kernel constants are callback constants,
  not the decl; whether they sum to 1 is not verified. `ssscolor1..5`,
  `ssscolor*radius/weight`, `ssssfalloffrgb`, `ssssstrengthrgb` and
  `sssubsurfacecolorscale` are **not in this cbuffer**; their consumer is open
  (TEX-OI-57).
- **`lppalbedoalphaforwardanisotropic` (hair/beard/lash).** The decl's
  `stageprogram` names this program (20-21 copies each); the separate
  `lppalbedohair`/`lppbeardng`/`lppeyelash` programs are present but no stock
  copy of these decls names them (TEX-OI-58). t0 normal, t1 transmap (squared),
  t2 spec, t3 flow, t4 hair LUT, t5-t7 probes; anisotropic tangent/half-vector
  lobe, probe/backlight and `anisocolor0/1`, `hairparms`,
  `hairshinewhitecolor`; alpha from transmap, no `discard`. The MASK cut-out is
  an alpha-test state at `clipthreshold` 0.9 (first value; the later 0.85
  duplicate is ignored by the decl parser).
- **`lppalbedoalphaforward_eye`.** `powergloss` is scaled by `1/128`; the shader
  evaluates Beckmann/GGX-like lobes for the parallel and multipass lights
  (134-279), an env-map term with `envmapstrength`, `envmapdiffusestrength`,
  `envmapambientstrength`, Fresnel and `newspecularscale` (287-316), and writes
  alpha from the transmap x Fresnel (318). Cornea is BLEND.
- **`basicfilterocclusion`.** Two constants (`fogcolor`, `ditheralpharate`) and
  one `transmap`; screen-space filter card, not a lit material (52-61).

For the Blender groups this makes the albedo exact, the spec lobe/metalness/
tint close, and EEVEE lighting/subsurface approximate. The chapter 5 patch
comparison (CIEDE2000 0.9-5.0) is in `pipelines/blender_lookdev.md` s.5 and
`claude/blender_lookdev_checkpoint3.md` (not in this repo).

## 6. Negative / corrected results

* `ssssskinvmtr` probes (`maskprobe`, `fullsig`, plain `transmap`, `spare1map`)
  read t0 = `pagetablemap` — the blocky VT page table. The tests did not show
  "lost bindings"; they read the wrong program's table. `shader_swap/FINDINGS.md` (not in this repo) now carries the correction.
* `_onlyvmtrs` t8 = `transmissionmap` is the correct slot; ~~the white result in
  the old albedo test is a missing/white material image, not an unbound slot
  (the renderparm default is black). [inferred; needs a rerun]~~ → the old
  albedo tests never reached the screen: SSS materials use the
  `_outputseparatespecular` variant, and the white/purple looks came from the
  SSS-pass probes (2026-11-28 evening, s.5b, TEX-T57). [in-game]
* **`<program>_leslie` variants do not work on the player body** (2026-12-09).
  Leslie's hair decl (`pl3010_hair_c_ng`) names
  `lppalbedoalphaforwardanisotropic_leslie`, a variant built with
  `CUTSCENE_LIGHTING`/`SKIP_CHARACTER_SPEC`; drawn on the player body it rendered
  red/black. Patching the decl's stage program to the plain
  `lppalbedoalphaforwardanisotropic` is the body-swap fix (fix itself not yet
  confirmed in game). [in-game; data for the defines, handoff
  `../history/pl3100_swap_handoff_2026-12-09.md`; pipelines/body_swap.md s.8, CHR-O50]

## 7. Open

* Pin the exact `PSSetShaderResources`/`PSSetSamplers` wrapper (data path known).
* ~~Confirm the missing-image placeholder colour~~ → an unresolved decl image
  falls back to another material image (seen: `pl00_clothes_m`), s.5b; the
  rule is not located. Whether a decl override of a renderer-set global (e.g.
  `viewcolormap`) can win is still open.
* Locate the code that picks `<program>_outputseparatespecular` for SSS
  materials (and when `__tess`/`cutscene` variants are used) (TEX-OI-53).
* Map the remaining tables (0-7, 9-10) to their stages/types by dumping a
  program with vertex/tess textures.

## 8. Evidence addresses

| address | role |
|---|---|
| `0x1401db4d0` | program load |
| `0x1401e2190` | `.shaderbin2` path builder |
| `0x1401db320` | `.shaderbin2` open / magic / checksum |
| `0x1401e1bd0` | metadata deserialize (11 tables) |
| `0x1401e1fb0` | table reader + registry lookup |
| `0x1401ede40` | `.pd3d` load + `CreatePixelShader` |
| `0x1402f1090` | mark parm usage from handle tables |
| `0x1401d0ad0` | material image enumeration |
| `0x1402ec650` / `0x1402ec490` | material entry -> image / global parm |
| `0x140248a40` | `idParmBlock::GetImage` |
| `0x1401cc530` | material bind/parse (writes `useVirtualMapping`) |
| `0x1489e6d70` | `ID3D11Device*` |
| `0x1489e73a8` / `0x1489e73b0` | `ID3D11DeviceContext*` immediate / render |
| `0x149b8c0f0` | renderparm registry |
| `0x142901188` | `idRenderParm*` array |
