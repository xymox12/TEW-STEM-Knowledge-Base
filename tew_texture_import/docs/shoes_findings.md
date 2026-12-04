# Sebastian's shoes: can they be textured on their own?

Read-only investigation, 2026-12-01. No game file was written; no game resource is
copied into this repo or STEM. Evidence tags follow the KB: `[data]` = measured in
the shipped files, `[static]` = from the exe/format analysis already in the KB,
`[in-game]` = an existing in-game result, `[unchecked]` = designed but not tested in game.

**Answer.** Yes, on both levels that matter:

* The boots are **their own submesh and four own draw calls** in `pl0000_ng.bmd6model`;
  they do not share a draw call with the belt, holster, straps or pouches. [data]
* Each draw call carries its **own material path string**, which can be repointed to a
  new decl (`pl0000_shoes_c_ng`). The model patch is a same-length, in-place payload
  replacement and fits. [data]
* A new decl plus the shader route on the **plain** `lppalbedocharacterwithspec_onlyvmtrs`
  program gives the boots a texture of their own and leaves the rest of
  `pl0000_tools_c_ng`, the other ~9 characters and the atlas untouched. The machinery is
  the proven TEX-T57 recipe; this particular target is **not yet tested in game**. [static, in-game, unchecked]

The B7 atlas route (the ship route) **cannot** isolate them: it changes other
characters' boots, because 97-100 % of their boot UV pixels are inside Sebastian's boot
region (TEX-OI-42). [data]

## Route verdicts (detail in s.4)

| Route | Belt/holster/buttons stay stock | Other characters stay stock | Atlas repack | Proven in game |
|---|---|---|---|---|
| **a. New decl + plain `_onlyvmtrs` shader + own map** | **yes** | **yes** | no | machinery yes (TEX-T57); this target no |
| b. New decl as plain `.bimage`, same program, no shader swap | yes | yes | no | **no** (negative evidence) |
| c. B7 atlas edit, boot mask only | yes, 75 px overlap | **no** (97-100 % shared) | yes (3.55 GB common) | yes (TEX-T55) |
| d1. New decl + existing plain-map *stage program*, no shader swap | yes | yes | no | no (unchecked) |
| d2. New VMTR record + free atlas rect + stock shader | yes | yes | yes + new rect | no (no tooling) |
| d3. Add `sssprogram` to reuse the clothes shader | yes | yes | no | variant yes, shoes no (SSS blur) |

**Recommended for the STEM: route a** as the fast/development route. It is the only
route that isolates both the rest of the sheet and the other characters, and it reuses
proven code. Keep route c as the **ship** route for now (it is the only installed-pixel
route); a shipped look that must isolate the shoes needs the route-a pieces packaged
(model patch + new decl entry + shader), which is a tooling step STEM does not have
yet (s.2.3).

## 1. Mesh: the boots are already separate

`pl0000_ng` has 31 submeshes and **60 draw entries**. The material table at the end of an
MD6 is not `nMat == nSub`: it is a **draw list**. Each entry is

```
u32 LE  path length
char[]  material path
u32 BE  submesh index
u32 BE  first vertex (inclusive)
u32 BE  last vertex (inclusive)
```

Every entry's vertex range tiles its submesh exactly (0..vcount-1, contiguous, no
overlap) and its triangles are a contiguous block of the index buffer. Checked on 47
shipped MD6 meshes: 0 failures. [data; `shoes_model_audit.py`; KB `formats/models.md`
s.2c-bis has the format correction]

Sebastian's three `pl0000_tools_c_ng` surfaces:

| # | submesh | verts | tris | draw entries (vertex ranges) | covers |
|---:|---|---:|---:|---|---|
| 12 | `m_holster__lt` | 1,966 | 2,758 | 3: `0..177` (250 tris), `178..1267` (1,646), `1268..1965` (862) | belt, holster, pouches, shoulder/back straps |
| 14 | `m_botton__nv` | 250 | 230 | 1: `0..249` | vest buttons |
| 17 | `m_boots2__bt` | 869 | 1,187 | 4: `0..247` (393 tris), `248..495` (393), `496..633` (138), `634..868` (263) | both boots: two leg blocks and two narrow strip blocks (laces/cuffs; not labelled) |

[data, pl0000_ng payload sha256 prefix `1ac4beb5b2d2aed2` in the 14 chapter packages]

The four boot draws are separate draws, not one surface that also draws the belt. The
submesh record also repeats the material path, so the same material name appears once in
the record and once per draw (5 strings for the boots, 3+1 for belt/buttons). [data]

## 2. Material binding: per surface, by name

### 2.1 Where the name lives

Each draw call stores its own material path; the submesh record duplicates it. All 47
sampled models have record and draw materials identical, so the exporters (which read
the record only) are correct today. The draw list is the per-surface material structure;
the install changes both the boot draws and the record, so it works whichever the
renderer reads. [data]

The path is the decl key: `characters/pl/pl0000/model/texture/pl0000_tools_c_ng` resolves
to `generated/decls/material/characters/pl/pl0000/model/texture/pl0000_tools_c_ng.decl`.
The character inventory records exactly that mapping for every material. [data]

The stock decl (identical in the 14 chapter packages except the `virtualmapping` rect;
6 content variants) is:

```
lppalbedoprogram  lppalbedocharacterwithspec
diffusemap        "characters/pl/pl0000/model/texture/pl0000_tools_C_NG"
bumpmap/specularmap/powermap  pl0000_tools_{N,S,p}_*
usematerialmap 1, materialmap pl0000_tools_i_ng
virtualmapping {..}, usevirtualmapping 1
materialtype 0, materialid 511
```

It has **no `sssprogram`**. That matters: materials with no `sssprogram` are drawn with
the named program, which for the tools is the plain `lppalbedocharacterwithspec`
(colour probe 1: painting that program blue turned the belt/holster/buttons blue and
left the clothes unchanged). [in-game, TEX-T57; data]

### 2.2 Repointing one surface

Change the 52-character string
`characters/pl/pl0000/model/texture/pl0000_tools_c_ng` to
`characters/pl/pl0000/model/texture/pl0000_shoes_c_ng` (same length) at the boot
surfaces only:

| payload offset (uncompressed `pl0000_ng.bmd6model`) | what |
|---|---|
| `0x168d28` | submesh 17 record material |
| `0x1b801d`, `0x1b8061`, `0x1b80a5`, `0x1b80e9` | draws 30, 31, 32, 33 |

[data; `shoes_model_audit.py`]

* The model is 1,804,406 bytes uncompressed in 15 packages (14 chapters + modelviewer).
  The 14 chapter payloads are byte-identical (`sha256` prefix `1ac4beb5b2d2aed2`); the
  modelviewer payload differs in 194 bytes (stamp/pose data) but has the same material
  and draw offsets. [data]
* Recompressed after the five changes: **1,160,156 bytes**, against a **1,195,374-byte**
  slot: it fits in place with 35,218 bytes to spare (no insert, no offset shift). [data]
* Package entries: `a_planted_seed_will_grow` 12892, `an_emergency_call` 16347,
  `an_evil_within` 24186, `casualties` 18766, `claws_of_the_horde` 18453,
  `inner_recesses` 26656, `losing_grip_on_ourselves` 25453, `modelviewer` 2455,
  `remnants` 17847, `reunion` 22536, `the_craftsmans_tools` 20212,
  `the_cruelest_intentions` 21256, `the_keeper` 18106, `the_ride` 15723,
  `ulterior_motives` 18372. [data]

There is no decl-level or model-level "per-surface override" besides this draw list
entry, and no per-draw decl inside a material. [data]

### 2.3 Adding the new decl without a full repack

`patch_packages.py` replaces **existing** entries only; it cannot add a new entry
(`plan_replacement` fails with "not found"). Two ways remain:

1. **Loose decl (recommended for the fast route).** A name the packages do not contain
   takes the loose fallback in the resource wrapper (package miss -> direct loose open);
   with `loose_mode.py enable` the v3 hook serves it. The decl is a new name, so this is
   the same class of open as CON-23 T4 (loose `.decl`), which is **still untested**.
   [static, `engine/resource_loading.md` s.2/s.7; unchecked]
2. **New package entry.** Would need a directory/string-pool insert; no tool does this
   today. This is the missing piece for a package-only ship of route a.

`usevirtualmapping 0` is **not** an alternative: the non-virtual decl route loads but is
never sampled (TEX-T36/T44). [in-game]

## 3. Per-character isolation

* `pl0000_ng` is owned by **pl0000 only** (character inventory: one owner). [data]
* The other characters (pl0004, 0005, 0006, 0007, 0009, 0017, 0018, 0020, 0220, 0301 per
  TEX-OI-42; the survey sampled 0004/5/6/9/17/18/20/0220/0301) have
  **their own models** with their own boot submeshes, but all of them name the same
  material record `pl0000_tools_c_ng`. Repointing only `pl0000_ng`'s boot draws leaves
  every one of them on the old material. Their boot UV pixels are 90-100 % inside
  Sebastian's boot region (pl0017/18/0220_ng 100 %, pl0004/5/6/9/0301 97 %, pl0020 100 %),
  so an **atlas** edit would hit them; a **material repoint** does not. [data, TEX-OI-42]
* Belt, holster, pouches, straps and vest buttons in the same model keep
  `pl0000_tools_c_ng` and are untouched. [data]
* The other models' tools surfaces (survey `accessories.md` s.4), all left stock by a
  repoint of `pl0000_ng` only:

| model | submeshes listed in the survey | coverage / boot overlap |
|---|---|---|
| pl0004 | `m_boots4` | boots 97 % |
| pl0005 | `m_boots2` | boots 97 % |
| pl0006 | `m_boots` | boots 97 %, belt/holster/pouches 100 % |
| pl0009 | `m_boots__bt`, `m_holster__lt` | boots 97 %; belt/holster/straps/pouches 100 % |
| pl0017 | `m_holster__lt`, `m_botton__nv`, `m_boots2__bt` | 100 % (all categories) |
| pl0018 | `m_holster__lt`, `m_botton__nv`, `m_boots3__bt` | 100 % (all categories) |
| pl0020 | `m_boots1` | boots 100 %; vest buttons 100 %, belt 33 %, pouches 10 % |
| pl0220 `_l` | `m_holster__lt`, `m_boots__bt` | boots 90 %, belt 50 %, holster 86 %, straps 77 %, pouches 85 % |
| pl0220 `_m` | `m_holster__lt`, `m_boots__bt` | boots 95 %, belt 100 %, holster 96 %, straps 99 %, pouches 91 % |
| pl0220 `_ng` | `m_holster__lt`, `m_botton__nv`, `m_boots2__bt` | 100 % (all categories) |
| pl0301 | `m_boots__bt`, `m_holster__lt` | boots 97 %; belt/holster/straps/pouches 100 % |

  pl0007 is listed in TEX-OI-42 but is not in the survey's MD6 sample. [data]
* Other Sebastian models are separate: `pl0017_ng` (an_evil_within), `pl0018_ng`
  (inner_recesses, the knife event) and `pl0220_*` (DLC2). They stay stock; if one of
  them appears in a chapter you are testing, its boots will still be stock (visible in
  that scene, intended).
* **Shader side effect.** The route replaces the **plain**
  `lppalbedocharacterwithspec_onlyvmtrs` pixel program. Twenty stock material-decl
  *entries* name `_onlyvmtrs` (10 Ruvik `em8900/em8940/em8950` names, each copied into
  `an_evil_within` and `modelviewer`), and **every one of them has
  `sssprogram ssssskinvmtr`**, so they draw the `_outputseparatespecular` variant, not
  the plain program. The three cutscene render-program decls in `common` inherit the
  program but compile separate `...cutscene` programs. **No stock draw uses the plain
  `_onlyvmtrs` program.** [data; `check_onlyvmtrs.py`; KB `engine/renderprogs.md` s.5b]
  This is cleaner than the clothes route: TEX-T57 replaced the *variant*, which the
  Ruvik materials also use, hence its documented side effect.
* The common atlas is not touched. [data]

## 4. Routes, ranked

### a. New decl + plain `_onlyvmtrs` shader + own `transmissionmap` — **YES, recommended (fast route)**

This is the TEX-T57 recipe, with two deliberate differences:

1. **Program target: the plain `lppalbedocharacterwithspec_onlyvmtrs`, not the
   `_outputseparatespecular` variant.** The tools material has no `sssprogram`; giving
   the shoes decl an `sssprogram` would move it to the variant, add SSS blur and share
   the clothes shader. Do not add one.
2. **Single output.** The plain program's pixel shader has `SV_Target0` only (the
   shipped `_onlyvmtrs.pd3d` is 9,432 bytes, program id `0x12651aa0`, input
   TEXCOORD0/1/2/4 + SV_Position; `renderpositiontoviewtexture` at cb0 offset 48).
   Use a single-output variant of `shader_swap/albedo_tweed_lit.hlsl`:
   `o0 = albedo^2 * lightbuffer(t10) + specularbuffer(t11) * gain`. [data, static]

Steps (all reversible; nothing written by this investigation):

1. Patch the model: five 52-byte strings in `pl0000_ng.bmd6model` (s.2.2). Fast test:
   `inner_recesses.tangoresource` only. Full install: the 14 chapter packages +
   `modelviewer`.
2. Replace `generated/shader_retail/hlsl_pc/lppalbedocharacterwithspec_onlyvmtrs.pd3d`
   in `common.tangoresource` (entry 1684) with the compiled single-output shader,
   keeping the shipped 8-byte program header.
3. Write a new decl `generated/decls/material/characters/pl/pl0000/model/texture/pl0000_shoes_c_ng.decl`
   (loose, or a package entry once STEM can add one). Copy the stock tools decl, change
   `lppalbedoprogram` to `lppalbedocharacterwithspec_onlyvmtrs`, add
   `transmissionmap "characters/pl/pl0000/model/texture/pl0000_shoes"`, keep everything
   else (including the stock `virtualmapping` rect; the shader ignores the pages).
4. Write the loose sheet
   `base/generated/textures/characters/pl/pl0000/model/texture/pl0000_shoes.bimage`
   (BC1, full mips, 2048 is safe; the UV layout is the tools sheet).
5. `loose_mode.py enable` at the main menu.

Result: boots sample the new sheet; belt/holster/buttons, other characters, other
Sebastian variants and the atlas are untouched. One shader can serve several parts if
each has its own decl and `transmissionmap`.

**Open risks:** the loose decl is untested (CON-23 T4); the single-output lit shader on
the plain program is new (the proven shader was the two-output SSS variant); cutscenes
may select the `...cutscene` variant, where the custom sheet would not appear
(unchecked, shared with the clothes route).

### b. New decl as a plain non-VT `.bimage` material, no shader swap — **NO**

A decl-only change keeps the VT program, and every compiled character program that is
named by `lppalbedoprogram` reads atlas pages; it does not sample `diffusemap`,
`bumpmap`, `specularmap` or a loose `.bimage` (0 of 1,349 programs sample the decl maps;
magenta diffuse left the clothes unchanged, TEX-T35). The non-virtual route
(`usevirtualmapping 0`) also loaded but never changed the pixels (TEX-T36/T44). [in-game,
static] The plain-bimage materials that do work (hair, beard, eyelashes) use a
`stageprogram` (`lppalbedoalphaforward*`), not `lppalbedoprogram` (s.4, d1).

### c. B7 atlas edit of only the boot UV region — **YES, but not isolated**

* Edit mask: 403,781 px, 10.95 % of the 1920x1920 tools rect (23040,26880 in `common`).
  It is the `m_boots2__bt` UV region; the survey's
  `masks/pl0000_tools_c_ng_boots.png` is the same mask (IoU 0.9898). [data]
* It overlaps the belt/holster mask by 75 px (0.02 %) and the vest buttons by 0 px, so
  the belt, holster, pouches, straps and buttons stay stock. [data]
* It does **not** isolate the other characters: their boot UVs are 90-100 % inside this
  region (pl0017/18/0220_ng 100 %, pl0004/5/6/9/0301 97 %, pl0020 100 %). Editing these
  pixels changes all of their boots. [data, TEX-OI-42]
* This is the only route installed as pixels today (TEX-T55 proved the whole sheet;
  the same encoder/mask machinery drives a boot-only edit). Cost: one common atlas repack
  (3.55 GB `common_vmtr.pages`), with the B7 backup/manifest. [in-game]
* Page-sharing at deep mips (TEX-OI-41/TEX-OI-44) still applies: the encoder composites
  and keeps neighbours' own art below its threshold.

### d. Other routes found

* **d1. New decl + existing plain-map stage program (no shader swap).** Set
  `stageprogram lppalbedoalphaforward` and `transmap "…/pl0000_shoes"`, no
  `lppalbedoprogram`. This is a decl-only program change plus the model repoint; the
  loose bimage path is the proven hair route (TEX-T56). It avoids the common-package
  shader write. Shading comes from the forward path, not the LPP/SSS path, so the boots
  will not match the belt's look and the program was written for cards/hair, not leather.
  **Unchecked; medium look risk.** It may be the best *shipping* variant if it looks
  acceptable, because it needs no pixel-program replacement.
* **d2. New material record + new VMTR rect in free atlas space, stock shader.** Full
  isolation with stock shading, but it needs a new `.vmtr` record, new pages in the
  common atlas (a repack), and the model repoint. No tool adds a VMTR rect today; cost
  and risk are high. [unchecked]
* **d3. Reuse the clothes shader by adding `sssprogram ssssskin` to the shoes decl.**
  The shoes would move to the already-replaced `_outputseparatespecular` variant and the
  tweed shader. Quick to try if the clothes route is installed, but SSS blurs the shoes
  and the variant is shared with the Ruvik materials; not recommended.
* Per-surface override in the decl or the model beyond the draw-list material: **none**.

## 5. UV mask and template seed

Written to the work folder (game-derived; not in this repo or STEM):
`<COMMAND_CONSOLE>\dump\texture_import\survey\shoes\`

| file | what |
|---|---|
| `pl0000_boots_uvmask_1920.png` | boot UV region, 8-bit mask, 1920x1920 (403,781 px) |
| `pl0000_boots_uvmask_1920_dilate2.png` | 2 px dilation for a paint-outside-the-lines protect mask |
| `pl0000_boots_uvmask_1024.png` | 1024 downscale |
| `pl0000_holster_uvmask_1920.png`, `pl0000_buttons_uvmask_1920.png` | the other two tools surfaces, for a protect mask |
| `pl0000_boots_template_seed_2048.png` | stock boot art with alpha 0 outside the mask, 2048, for a template |
| `boots_uvmask_preview.png` | mask over the stock sheet |
| `boots_uvmask_on_checker.png` | mask alone on a checkerboard |
| `shoes_model_audit.py` | read-only audit that prints the draw list/offsets and regenerates the masks |

The mask matches the survey's existing boot mask at IoU **0.9898** (old 403,566 px, new
403,781 px; the difference is the fill rule at island edges). The survey generator
`acc_sheets.accessory_masks("pl0000_tools_c_ng", 1920, 1920)` produces the same mask
from `pl0000_ng`; use it for STEM template so there is one source. [data]

The boot UVs span u 0.048-0.990 and v 0.619-1.000 of the material; one triangle in
`m_boots2__bt` crosses the u=1 seam (UVs 0.048 / 0.924 / 0.878). The mask generator
unwraps and folds it; a naive 0..1 polygon fill would paint a wedge across the sheet.
[data]

## 6. Exact files a later install would write

**Fast test (chapter 5 only), route a:**

| file | write |
|---|---|
| `base\inner_recesses.tangoresource` | entry 26656 `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`: five 52-byte strings (s.2.2); recompressed 1,160,156 <= 1,195,374 |
| `base\common.tangoresource` | entry 1684 `generated/shader_retail/hlsl_pc/lppalbedocharacterwithspec_onlyvmtrs.pd3d`: new single-output pixel shader, shipped 8-byte header kept |
| `base\generated\decls\material\characters\pl\pl0000\model\texture\pl0000_shoes_c_ng.decl` | new loose decl (s.4a step 3) |
| `base\generated\textures\characters\pl\pl0000\model\texture\pl0000_shoes.bimage` | new loose sheet, BC1 + mips |

Backups in `TEW_WORK\shoes_route\manifest.json` (original entry bytes + loose-file
state); uninstall restores the two entries and deletes the two loose files. The shader
entry is separate from the clothes route's `_outputseparatespecular` entry, so both can
coexist; uninstalling one leaves the other.

**Full install:** the same two loose files and shader, plus the model entry in the other
13 chapter packages and `modelviewer` (entry list in s.2.2). The new decl must be a
package entry for a hook-free ship (s.2.3), or stay loose with `loose_mode.py`.

**Ship route c (atlas):** `virtualtextures\common_vmtr.pages` (+ `.b7.bak` + manifest)
only; no model, decl or shader write. Changes other characters' boots.

## 7. What is still unproven (test plan)

Nothing below was run: the investigation is read-only and the game was not touched.

1. **Offline, done here:** draw list, offsets, fit, decl census, mask. PASS.
2. **T1 (proposed TEX-T58): solid-colour probe.** Patch the ch5 model, replace the plain
   `_onlyvmtrs` with a solid magenta single-output shader, add the loose decl (no
   `transmissionmap` needed), enable `loose_mode`. Expect: boots magenta; belt, holster,
   buttons, other characters unchanged. This proves the draw-list binding, the loose
   decl and the program target in one run.
3. **T2: real sheet + lit shader.** Check lighting, darkness and specular gain; tune
   `SPEC_GAIN` for leather. The light-buffer path is proven for the SSS variant, not for
   this plain program.
4. **T3: full install** across chapters; stand in a scene with `pl0017`/`pl0018` to
   confirm they stay stock; check a cutscene (the custom sheet may not appear there).
5. If T1 fails because the loose decl is not served (CON-23 T4), the fallback is a
   package entry (tooling) or route d1.

Ask before any of these: they write to the game and need backups.
