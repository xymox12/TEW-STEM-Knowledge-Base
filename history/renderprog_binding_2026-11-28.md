# Raw checkpoint: render-program texture binding, 2026-11-28

Static REA/Ghidra session on `EvilWithin.exe` build
`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`
(39,395,328 B). Read-only: no exe or package writes, no game run.

Deliverable: `Command_console/claude/shader_binding_finding.md`.
Tool: `Command_console/claude/shaderbin_tables.py`.
Distilled: `engine/renderprogs.md`.

## Raw table dumps (`claude/shaderbin_tables.py`)

`ssssskin`, table 8 (13):

```
t0  ssssscattermask                        samp_tex_ssssscattermask
t1  viewcolormap                           samp_tex_viewcolormap
t2  viewdepthmap                           samp_tex_viewdepthmap
t3  sssscolormap                           -
t4  lightprepasssurfacepropertybuffer      -
t5  pagetablemap                           -
t6  physicalmappingsmap                    -
t7  physicalpagesmap0                      -
t8  physicalpagesmap1                      -
t9  physicalpagesmap2                      -
t10 beckmannmap                            -
t11 dynamicenvmap                          -
t12 separatespecularrt                     samp_tex_separatespecularrt
```

`ssssskinvmtr`, table 8 (14): `pagetablemap, physicalvmtrmappingsmap0,
physicalvmtrpagesmap3, viewcolormap, viewdepthmap, sssscolormap,
lightprepasssurfacepropertybuffer, physicalmappingsmap, physicalpagesmap0,
physicalpagesmap1, physicalpagesmap2, beckmannmap, dynamicenvmap,
separatespecularrt` (no `ssssscattermask`).

`lppalbedocharacterwithspec_onlyvmtrs`, table 8 (14): `pagetablemap,
physicalvmtrmappingsmap0, physicalvmtrpagesmap0, physicalvmtrpagesmap1,
physicalvmtrpagesmap3, lightprepasssurfacepropertybuffer, propertytablemap,
lightprepassnormals, transmissionmap, dynamicenvmap, lightprepasslightbuffer,
lightprepassspecularbuffer, lightprepasstransmissionlightbuffer,
translucencymask`.

Base `lppalbedocharacterwithspec`, table 8: `transmissionmap` at index 7.

## Raw `.shaderbin2` header (ssssskin, first 0x30 bytes)

```
b6 88 6a 97 a1 4b e2 2a 00 00 00 00 00 00 00 00
00 00 64 40 00 00 00 0e 0e 00 00 00 76 65 72 74
65 78 78 79 7a 73 63 61 6c 65 ...
```
magic (byte-swapped to 0xB6886A97), checksum, name length 0, two floats,
count (BE) 14, then `[u32 LE len][name]`.

## Addresses confirmed in the session

`0x1401db4d0` program load; `0x1401e2190` shaderbin2 path; `0x1401db320`
shaderbin2 open/checksum; `0x1401e1bd0` metadata deserialize; `0x1401e1fb0`
parm table + registry lookup; `0x1401ede40` `.pd3d` load; `0x1402f1090` usage
mark; `0x1401d0ad0` material image enumeration; `0x1402ec650`/`0x1402ec490`
entry resolvers; `0x140248a40` `GetImage`; `0x1401cc530` material bind;
`DAT_149b8c0f0` renderparm registry; `DAT_142901188` parm array;
`DAT_1489e6d70` device; `DAT_1489e73a8`/`DAT_1489e73b0` contexts.

## Negative results

* No `D3DReflect`, `D3DCompile`-reflection, `GetResourceBindingDesc` or RDEF
  fourcc parser at runtime; `d3dcompiler_43.dll`/`D3DCompile` exists only for
  the build/compile fallback.
* `ssssskinvmtr` has no `ssssscattermask` parm: t0 is `pagetablemap`.
* No DXBC hash/size check; the `.pd3d` loader checks only the 4-byte program id.
* `.shaderbin2` checksum skipped at `productionMode = 3`.
