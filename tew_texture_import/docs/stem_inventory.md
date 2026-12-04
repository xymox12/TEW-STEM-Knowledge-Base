# STEM phase 1: per-part inventory

Read-only. Built from the KB snapshot in `reference/kb` (taken 2026-11-30),
`reference/shader_swap/FINDINGS.md`, and the repo docs. No game files were read
for this pass. Tags: [in-game] user-run PASS, [data] measured in a dump, [static]
from disassembly or decl text, [inferred] from the above, [unchecked] still to do.

Route key. Ship = B7 atlas (`install_mod.py`) or package payload (`patch_packages.py`).
Fast = a dev-only loose or shader route.

| Part | Material(s) | Sheet (native) | Shader / program | Ship route | Fast route | Evidence | Still to check |
|---|---|---|---|---|---|---|---|
| Hair | `pl0010_hair_c_ng` | plain `.bimage` BC3, cut-out | n/a (plain bimage) | package payload, in 21 packages (TEX-T54) | loose `.bimage`, PROVEN (TEX-T56) | [in-game] | none for the proven case |
| Beard | `pl0010_beard_c_ng` | plain 2048² `.bimage` BC3 | n/a | package payload, 21 packages with `--stack` (TEX-T54) | loose, PROVEN in game 2026-11-30 (magenta test; object is only a few hairs, main beard is on the face VT) | [in-game] ship; [unchecked] loose | run loose test (CON-23 T1/T4 open) |
| Clothes, default | `pl00_clothes_c_ng` | VT rect 26880,26880, 3840² [data] | `lppalbedocharacterwithspec` + `sssprogram ssssskin`; variant `_onlyvmtrs_outputseparatespecular` | B7 atlas (TEX-T46 to 55) | shader swap, PROVEN for tweed (TEX-T57) | [in-game] | nothing for the tweed case; see damage |
| Clothes, damage | `pl00_clothes_damage_c_ng` (repo docs list `pl0000_damage_c_ng`, rect 26880,24960 1920²; name to confirm) | VT; cut-out on slot 0 A [static] | not checked | B7 (in the default damage set) | shader swap UNPROVEN | [unchecked] | which program it uses; whether the swap fits |
| Coat / raincoat (pl0020) | `pl0020_coat_c_ng` dry seg 0, wet seg 4 | common, rect 28800,17280 1920² [repo docs] | not checked | B7, PASS in game (TEX-OI-50, TEX-T53) | PASS in game 2026-12-03: coat-only program `lppalbedocharacterwithspec_sebcoat`, dry and wet sheets as loose files (`docs/coat_route.md`) | [in-game] ship | the coat route is the reference; ship still to do |
| Clothes, pl0020 | `pl0020_clothes_c_ng` | 15 atlases (14 chapters + modelviewer), 1920² rects [repo docs] | not checked | B7, PASS in game (TEX-T53) | UNPROVEN | [in-game] ship | program and decl copies |
| Leather accessories, boots | `pl0000_tools_c_ng` | common 23040,26880, 1920² [data] | not checked; shared with pl0004/5/6/7/9/17/18/20/0220/0301 (TEX-OI-42) | B7, PASS in game (TEX-T55) | shader route: flat-magenta probe PASS on `pl0000_head_c_ng`, ch5, 2026-11-30 (`shader_route.py --material head`); real-sheet look not yet checked. 2026-12-01: the boots are a separate submesh (4 draws) and can be repointed to a new decl; route designed, not tested (`docs/shoes_findings.md`, TEX-OI-54) | [in-game] ship | program; shared records mean a fast swap hits other characters; the per-surface repoint is the exception |
| Metal fittings | `pl0000_tools_metal_c_ng` | per-chapter 960×480 rects [data] | `lppalbedocharacterwithspec`, metalness 0.85, powergloss 105, envmap 1.25 [static] (TEX-OI-48) | B7, PASS in game ch5 (TEX-T55) | ship only (spec-driven; a diffuse-only shader will look wrong) | [in-game] ship; [static] spec | a variant that keeps the spec path |
| Face (optional) | `pl0000_head_c_ng` 28800,24960; `pl0020_head_c_ng` 26880,19200; `pl0011_face_c_ng` 26880,17280 | VT [data] | not checked | B7, PASS in game (TEX-T53) | UNPROVEN | [in-game] ship | program; `pl0011` is a separate record (TEX-T52) |

## Points that change the plan

1. **`_onlyvmtrs` is unused in chapter 5 only.** FINDINGS says "no other decl
   uses `_onlyvmtrs`" for chapter 5. The phase 1 requirement is all packages.
   [unchecked]. Until it is checked, the shader-swap route is proven for
   chapter 5 only.
2. **Shared records.** `pl0000_tools_c_ng` and the metal are used by other
   characters and map objects (TEX-OI-42). A fast-route swap on those records
   changes them everywhere. Scope the fast route to Sebastian's records only,
   or mark it ship-only.
3. **Coarse-mip page sharing.** The tools and metal rects share mip pages with
   clothes, head and other characters (TEX-OI-41, TEX-OI-44). A full-page tile
   overwrites neighbours. This matters for the ship route only, and the B7
   encoder already handles it, but any future spec or power work inherits it.
4. **Specular.** Metal and cloth look wrong with a diffuse-only shader (TEX-T57:
   uniform spec looked plastic). Metal is ship-only until a spec-keeping variant
   is proven.

## Taken from the repo docs (2026-11-30)

- `pl0020_coat_c_ng`: common atlas, rect 28800,17280 1920². Coat mask 3,085,936 px.
  The coat is pl0020-only (other characters do not share it), so it is the
  lowest-risk fast-route candidate. [docs/raincoat_import.md]
- `pl0020_clothes_c_ng`: 15 atlases (14 chapters and modelviewer), a different
  1920² rect in each. [docs/raincoat_import.md]
- `pl0000_tools_c_ng` boots and leather: common rect 23040,26880 1920². Shared
  with other characters (TEX-OI-42), so a fast-route swap is not scoped to Sebastian.
- Metal fittings: 23 per-chapter rects (the badge sits in the 41,990 px shared with em1300/np00xx).
- `pl0000_damage_c_ng`: rect 26880,24960 1920² in common. The name differs from
  `pl00_clothes_damage_c_ng` in the brief; confirm which is right before the damage row is used.

## Gaps this pass could not fill

- Decl copies and packages per material, and `lppalbedoprogram` and `sssprogram`
  for each, need reads of the stock install's packages. They are not in the KB
  snapshot. These are not done: the stock folder is not connected, and reading
  it is not in this pass (you asked that no game resource be packaged).
- Chapters per part beyond the cases above are not recorded.

## Fast-route verdicts (today)

| Part | Verdict |
|---|---|
| Hair | fast (loose), proven |
| Beard | fast (loose), proven; covers only the few beard hairs |
| Clothes, default (tweed) | fast (shader swap), proven for chapter 5 |
| Clothes, damage | unknown |
| Coat, pl0020 clothes, accessories, faces | unknown; test after the program check |
| Leather accessories, boots | fast route designed, not tested: repoint the four boot draws to a new decl + plain `_onlyvmtrs` shader + own map (`docs/shoes_findings.md`). The ship route (B7) changes other characters' boots |
| Metal fittings | ship only |

## Survey results (2026-11-30, stock install read-only)

Source: `survey_accessories.py` output (`dump/texture_import/survey/accessories/accessories.md`,
kept in the stock work folder, not copied here). Facts only; no game data is in this repo.

- **Damage naming resolved.** Both names are real. `pl0000_damage_c_ng` is the blood/head/body
  damage material (submeshes 20, 24, 27, 29). `pl00_clothes_damage_c_ng` is the clothes damage
  kit (submeshes 22, 25, 26, 28). The clothes row above should use `pl00_clothes_damage_c_ng`.
- **Correction.** `pl00_leg_rope_c_ng` is not Sebastian's; it belongs to pl0006. The 2026-11-21
  inventory was wrong on this.
- **Tools.** `pl0000_tools_c_ng` (boots, belt, holster, straps, pouches, vest buttons) is in the
  common atlas, 343 pages. Boots are 97 to 100% shared with pl0004, 0005, 0006, 0009, 0017,
  0018, 0020, 0220 and 0301. Belt and holster are 100% shared with several of them. This
  confirms TEX-OI-42.
- **Metal.** 23 per-chapter atlases, each with its own 960x480 rect. The art is pixel-identical
  across chapters, so one edited PNG serves all of them. Shared with the same characters as
  the tools.
- **Clothes.** `pl00_clothes_c_ng` is in the common atlas, 3840² rect, 1366 pages. Shared
  with other characters' clothes at mip 6 (np00xx pants and heads, 30 records). The
  damage belt is 81% shared by its own pixels.
- **Plain bimages.** `pl0000_tools_i_ng` (materialmap) and `pl0000_clothes_i_ng` are 1024²
  BC3, one mip, in 21 packages.
- **Install cost.** Common atlas about 3.55 GB. Metal atlases total about 37.7 GB across 23
  files. A full metal install peaks near 124 GB with the installer's backup and temp copy, so
  a chapter-by-chapter install is needed. A common-only or single-chapter install is 8 to 11 GB.
  The installer should take a chapter list and refuse an all-atlas install unless asked.

### What this changes in the plan

1. Clothes, tools and the coat each need one common-atlas repack. Combining them in one
   install keeps the cost to about 17 MB of growth and one backup. [survey s.6]
2. The metal fittings are the only part that needs per-chapter installs. Do them after the
   common part, and do the fast route for them later.
3. The fast route for tools changes shared records, so scope it to Sebastian's own submeshes
   or leave it ship-only.
