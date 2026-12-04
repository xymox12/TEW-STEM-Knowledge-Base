# Sebastian's shoes: per-surface texture isolation (2026-12-01)

Read-only investigation. No game file was written and no game resource was copied into
the KB or the Look Kit. Sources: the stock Epic install
`<stock install>` (read-only), the accessory survey under
`Command_console\dump\texture_import\survey\accessories\`, the KB, and the Look Kit docs.
Evidence tags: `[data]` measured across shipped files, `[static]` exe/format analysis,
`[in-game]` an existing game result, `[unchecked]` designed but not tested in game.
Developer-facing version with the install steps: Look Kit
`tew_texture_import/docs/shoes_findings.md`.

**Question.** Can Sebastian's boots get their own texture without changing the belt,
holster, straps, pouches and vest buttons in `pl0000_tools_c_ng`, or the ~9 other
characters that share that material (TEX-OI-42)?

**Answer.** Yes, on the mesh side already and on the material side by a per-draw repoint:

* The boots are the separate submesh `m_boots2__bt` (869 verts, 1,187 tris) and **four
  separate draw entries** (vertex ranges 0..247, 248..495, 496..633, 634..868) in
  `pl0000_ng.bmd6model`; the belt/holster/straps/pouches are `m_holster__lt` (3 draws)
  and the vest buttons `m_botton__nv` (1 draw). They do not share a draw with the
  boots. [data]
* Each draw entry carries its own material path, so the four boot draws can be pointed
  at a new decl `pl0000_shoes_c_ng` while the other four tools draws stay on
  `pl0000_tools_c_ng`. [data]
* A new decl on the **plain** `lppalbedocharacterwithspec_onlyvmtrs` program plus a
  replaced single-output pixel shader and its own `transmissionmap`/loose `.bimage`
  gives the boots their own sheet and leaves the atlas, the other tools surfaces, the
  other characters and the other Sebastian variants untouched. The machinery is the
  TEX-T57 recipe; this target is not yet tested in game. [static, in-game, unchecked]

The B7 atlas route cannot isolate them: other characters' boot UV pixels are 90-100 %
inside Sebastian's boot region, so a masked atlas edit changes all their boots
(TEX-OI-42). [data]

## 1. The MD6 material table is a draw list (format correction)

`formats/models.md` s.2a said `nMat (== nSub)` with `7 x 00, u8` after the index. Both
are wrong. The record is:

```
u32 LE  path length
char[]  material path
u32 BE  submesh index
u32 BE  first vertex (inclusive)
u32 BE  last vertex (inclusive)
```

`nMat` is the number of draw entries and is usually greater than `nSub` (pl0000: 60
draws / 31 submeshes). Every entry's vertex range tiles its submesh exactly
(0..vcount-1, contiguous, no overlap) and its triangles are a contiguous block of the
index buffer. Checked on all 47 MD6 meshes in `survey/accessories/md6/`: 0 failures.
[data; `shoes_model_audit.py`]

This is what makes a per-surface material repoint possible: the draw entries are the
per-surface material list, and the submesh record repeats the same path. Patch both, so
the result does not depend on which one the renderer reads. The exporters read the
record only, and record/draw paths are identical in every sampled model, so no current
export is wrong; a model with per-draw materials would be merged (s.6, TEX-OI-55).

## 2. Sebastian's tools surfaces

| submesh | verts | tris | draws (vertex ranges) | covers |
|---|---:|---:|---|---|
| 12 `m_holster__lt` | 1,966 | 2,758 | 3: 0..177, 178..1267, 1268..1965 | belt, holster, pouches, shoulder/back straps |
| 14 `m_botton__nv` | 250 | 230 | 1: 0..249 | vest buttons |
| 17 `m_boots2__bt` | 869 | 1,187 | 4: 0..247, 248..495, 496..633, 634..868 | both boots (two leg blocks, two narrow strip blocks; part not labelled) |

All three name `characters/pl/pl0000/model/texture/pl0000_tools_c_ng`. [data]

The stock decl has `lppalbedoprogram lppalbedocharacterwithspec` and **no
`sssprogram`**, so the tools draw the plain program, not the
`_outputseparatespecular` variant (colour probe 1 in TEX-T57: painting the base program
blue turned the belt/holster/buttons blue and left the clothes unchanged). [in-game,
data]

## 3. Per-draw repoint, and the fit

Change the 52-character path to `characters/pl/pl0000/model/texture/pl0000_shoes_c_ng`
(same length) at five places in the uncompressed payload:

| offset | what |
|---|---|
| `0x168d28` | submesh 17 record |
| `0x1b801d`, `0x1b8061`, `0x1b80a5`, `0x1b80e9` | draws 30-33 |

[data]

* 15 packages contain `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`
  (14 chapters + modelviewer), uncompressed 1,804,406 B. The 14 chapter payloads are
  byte-identical (`sha256` prefix `1ac4beb5b2d2aed2`); modelviewer differs in 194 bytes
  but has the same offsets. [data]
* After the five replacements, recompression (zlib -15, level 9) gives 1,160,156 B
  against the 1,195,374 B slot: in-place replacement fits with 35,218 B headroom. [data]
* Entry indices: a_planted_seed_will_grow 12892, an_emergency_call 16347, an_evil_within
  24186, casualties 18766, claws_of_the_horde 18453, inner_recesses 26656,
  losing_grip_on_ourselves 25453, modelviewer 2455, remnants 17847, reunion 22536,
  the_craftsmans_tools 20212, the_cruelest_intentions 21256, the_keeper 18106, the_ride
  15723, ulterior_motives 18372. [data]

The material path is the decl key: the new path resolves to
`generated/decls/material/characters/pl/pl0000/model/texture/pl0000_shoes_c_ng.decl`
(the inventory records the same mapping for every material). [data]

A new decl cannot be added by `patch_packages.py`: it replaces existing entries only.
Two routes remain: (a) a loose decl, served by the `loose_mode.py` hook (the new name
takes the package-miss loose fallback; CON-23 T4 is still untested), or (b) a new package
entry, which needs a directory/string-pool insert tool that does not exist yet.
`usevirtualmapping 0` is not an alternative: it loads but is never sampled (TEX-T36/T44).
[static, in-game, unchecked]

## 4. Isolation on the shader side

The new decl must keep **no `sssprogram`** and name the **plain**
`lppalbedocharacterwithspec_onlyvmtrs`. That program is drawn by **no stock
material**: all 20 stock material-decl *entries* that name `_onlyvmtrs` (10 Ruvik
`em8900/em8940/em8950` names, each copied into `an_evil_within` and `modelviewer`) have
`sssprogram ssssskinvmtr`, so they draw the `_outputseparatespecular` variant. The
three cutscene render-program decls in `common` inherit the program but compile separate
`...cutscene` programs. Replacing the plain program therefore affects only the new
decl. [data; `check_onlyvmtrs.py`; this sharpens the TEX-T57 note that "no other decl
uses `_onlyvmtrs`"]

The plain program is the full shipped LPP shader (9,432 B, program id `0x12651aa0`,
input TEXCOORD0/1/2/4 + SV_Position, single `SV_Target0`, `renderpositiontoviewtexture`
at cb0 offset 48, t8 `transmissionmap`, t10 light buffer, t11 spec buffer). The
replacement is a single-output variant of `shader_swap/albedo_tweed_lit.hlsl`; the
clothes route's two-output `_outputseparatespecular` shader is the wrong output
signature here. [data, static]

## 5. Routes (Sh = isolates the sheet's other surfaces, Ch = isolates other characters)

| route | Sh | Ch | repack | proven | note |
|---|---|---|---|---|---|
| a. new decl + plain `_onlyvmtrs` + own map | yes | yes | no | machinery TEX-T57; target no | recommended fast route; needs model patch + loose decl + program replace + loose map |
| b. new decl as plain `.bimage`, no shader swap | yes | yes | no | **no** | VT programs do not sample decl maps (TEX-T35/T44) |
| c. B7 masked atlas edit | yes (75 px overlap) | **no** (90-100 % shared) | yes | yes (TEX-T55) | ship route today |
| d1. new decl + existing plain-map stage program | yes | yes | no | no | `lppalbedoalphaforward` + `transmap`; forward shading, look risk |
| d2. new VMTR rect + stock shader | yes | yes | yes + new rect | no | no tool adds a VMTR rect |
| d3. add `sssprogram` to reuse the clothes shader | yes | yes | no | variant yes; shoes no | SSS blur; not recommended |

Route c numbers: the boot UV mask is 403,781 px (10.95 % of the 1920x1920 tools rect
23040,26880 in `common`); it overlaps the holster mask by 75 px and the buttons by 0. The
survey's `masks/pl0000_tools_c_ng_boots.png` is the same region (IoU 0.9898). [data]

## 6. Masks and template seed

Work folder (game-derived, not versioned):
`Command_console\dump\texture_import\survey\shoes\`

* `pl0000_boots_uvmask_1920.png` and `_dilate2.png` (403,781 px; 2 px dilation)
* `pl0000_boots_uvmask_1024.png`
* `pl0000_holster_uvmask_1920.png`, `pl0000_buttons_uvmask_1920.png`
* `pl0000_boots_template_seed_2048.png` (stock art, alpha 0 outside the mask)
* `boots_uvmask_preview.png`, `boots_uvmask_on_checker.png`
* `shoes_model_audit.py` (prints the draw list/offsets, regenerates the masks)

The existing generator is `acc_sheets.accessory_masks("pl0000_tools_c_ng", 1920, 1920)`
(`scripts/acc_sheets.py`); it uses only `pl0000_ng` and folds the wrapped UV seam. One
triangle in `m_boots2__bt` crosses u=1 (0.048 / 0.924 / 0.878); a naive 0..1 fill paints
a wedge. [data]

## 7. Open items

* **TEX-OI-54**: boots isolation route designed (draw-list repoint + new decl + plain
  `_onlyvmtrs` single-output shader + loose map), not tested in game; depends on the
  loose-decl test (CON-23 T4) and on the new lit shader.
* **TEX-OI-55**: the MD6 draw list is now documented (s.1); the character/map exporters
  read only the submesh record material. No current error (record and draw materials are
  identical in all 47 sampled models), but a model with per-draw materials would be
  exported merged. Needs a reader that keeps the draw list.
* Proposed in-game test ids: TEX-T58 (solid-colour probe), TEX-T59 (real sheet + lit
  shader), TEX-T60 (full install / other characters). Not run, so not registered as
  results.

## 8. Sources

* `dump/texture_import/survey/accessories/ (not in this repo)` — `accessories.md` (sharing,
  rects), `md6/pl0000_ng.md6mesh` (payload used for all offsets), `masks/`
* `tew_map_export/scripts/md6mesh_parse.py` (parser; the draw list was
  read with a small extension, `shoes_model_audit.py`)
* `tew_texture_import/scripts/patch_packages.py` (PackageView,
  plan_replacement: replacement only, no add)
* `engine/resource_loading.md` s.2/s.7 (package miss -> loose fallback; gate)
* `engine/renderprogs.md` s.3/s.5/s.5b (slots, `_outputseparatespecular`, TEX-T57)
* `formats/models.md` s.2a/s.2b, `formats/character_rig.md` s.13.2 (corrected in s.1)
* `shader_swap/FINDINGS.md (not in this repo)`, `albedo_tweed_lit.hlsl`,
  `backup_lppalbedocharacterwithspec_onlyvmtrs_pd3d.asm`
* Look Kit `tew_texture_import/scripts/check_onlyvmtrs.py`, `scripts/acc_sheets.py`,
  `docs/shoes_findings.md`
