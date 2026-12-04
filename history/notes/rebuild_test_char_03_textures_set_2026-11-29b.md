# Rebuild comparison: char_03_textures_set_2026-11-29b

Comparer note. Builder's KB-only run: `<WORK_DIR>/rebuild_test\char_03_textures_set_2026-11-29b\`.
Reference **reused** from `<WORK_DIR>/rebuild_test\char_03_textures_set_2026-11-29\reference\`:
verified `tew_character_export` is on `release-fixes` @
`29c0672b9a031901e524c270dc46f7edeb9df798` with `git status --porcelain` empty
(no tracked changes). No new exporter run was made. Python 3.13.17 / PIL 13.0.0 /
numpy 2.5.5 match the reference environment family; comparison is on glTF content,
accessor data and decoded image pixels, not bytes.

Per CHR-O44, each variant's storage table was read from where that variant's export
left it: `np00xx` default from `reference\out_np00xx_default\np00xx\textures\`, the
assembly from `reference\out\np00xx\assemblies\np00xx__0053_0150_0250\` (shared
`out\np00xx\textures\` was overwritten by the assembly run), and the other ids from
`reference\out\<id>\textures\`. The em8400 default and `--attachments` variants share
one 7-row table, which is correct for both.

Every number below was measured from the builder's glbs, tables and PNG/JPEG files
(scripts in the run's `comparer\`: `analyze.py`, `final_check.py`, `diag*.py`,
`final_report.json`). None came from its `counts.json` or `BUILD_LOG.md`.

## Pass criteria (per variant, unrigged and rigged)

| Area | Result | First differing value / where |
|---|---|---|
| Nodes and names | **FAIL** (7 variants, 14 glbs) | Unrigged node `body_mesh` vs reference file stem (`em1100_ng`, `em8400_ng`, `np00xx_ng`, `pl1000_ng`, `am0100`; assembly `np00xx_0053_ng`/`np00xx_0150_ng`/`np00xx_0250_ng`). Rigged joint order differs from index 1 (`prop_00`, `prop_01` at builder 1/2 vs reference 110/111); em8400 attach root `em8400_attach_rig` vs `em8400_rig`, assembly root `np00xx__0053_0150_0250_rig` vs `np00xx_rig`. Counts, mesh names `<mesh>.md6mesh`, scene names, root-last, parents (except the two renamed nodes) all equal. |
| Meshes and geometry | **FAIL** (em8400 `--attachments`; matrices all 7) | POSITION/NORMAL/TEXCOORD_0/indices max 0 on the unrigged and rigged files of the other six variants (rigged NORMAL 5.96e-08 float32); unrigged node matrices (16-float YUP) equal, max 0. `em8400 --attachments`: POSITION 0.94844, NORMAL 1.80670 in both glbs (weapon transform from grip `cloth_17`). Node matrices by name max 12.75 (am0100) to 64.43 (em8400) on all seven rigged glbs, from the wrong joint binds. |
| Skins and IBM | **FAIL** (all 7) | Joint counts equal (113, 111, 111, 125, 109/120/125, 127, 26), but skin joint order differs in every skin; IBM by joint name max 256.000015-256.000076. |
| Weights | **FAIL** (all 7) | WEIGHTS_0 values equal (max 0, except em8400 attach 61,439 on the moved weapon); JOINTS_0 joint sets and slot order differ on **every** rigged vertex: 9,739 (em1100), 35,410 (em8400), 37,140 (attach), 2,118 (np00xx), 3,616 (assembly), 20,452 (pl1000), 482 (am0100). Root cause: builder resolved the slot CONFLICT with 0-based `slot = index_of(id)` instead of the KB's `+1`, shifting every joint name by one; the first vertex of em1100 is `r_shin`+`r_thigh` in the builder vs `r_foot`+`r_shin` in the reference. |
| Helpers | **PASS** | `tew_role`/`skin_joint` equal by name on every helper; counts 8/8/8/32/35/16/0, zero differing nodes; `origin` has no role. |
| Materials | **FAIL** (all 7) | Counts correct (5/6/7/3/4/11/1 glb materials; cut materials 1/1/1/1/1/2/0, cut prims 1/2/2/1/14/4/0, `doubleSided` true everywhere), but every material of every variant writes `normalTexture` inside `pbrMetallicRoughness` instead of at material top level. Cut-out materials use `extras.role = "opaque"` with no `notes` instead of `"cutout"` + the s.17.11 string; Kidman hair uses the legacy notes and `render_order` 2 instead of 0/2. |
| Images | **FAIL** (pl1000 only) | Per material slot, 79/81 slots RGBA pixel-identical (PSNR infinite); no non-identical pixel slot anywhere. em1100 9/9, em8400 14/14, em8400 attach 16/16, np00xx 7/7, assembly 9/9, am0100 2/2 — all slots identical. pl1000 22/24: builder writes `metalrough` on `pl1000_cloth_c_ng` (reference has none) and omits it on `pl9000_metaltools_c_ng` (reference has one), after the builder extended the rough token list from `clothes` to `cloth`. Both glbs still have 23 images, so the count row alone does not catch it. |
| Extensions | **PASS** (all 7) | One sampler (`9729/9987/10497/10497`) with `sampler: 0` on every texture in both; `extensionsUsed` equal (absent on six, sorted anisotropy/specular on pl1000). |
| Storage | **PASS** (all 7) | Table equal by path and kind: em1100 4 vt / 1 bimage, em8400 and attach 7 vt / 0 bimage (7 rows, 6 glb materials in the default), np00xx 3 vt, assembly **5 vt** (part materials included, CHR-O44), pl1000 7 vt / 4 bimage, am0100 1 vt. Zero differing rows. |
| Tolerated (content equal) | **TOLERATED** | Generator string (`KB rebuild tew character exporter` vs `export_character.py`), byte sizes (all builder files slightly smaller), glTF JSON length, reference `children: []` on rigged leaves and skin name `body`, np00xx image/bufferView order, unused MAT4 accessor. np00xx unrigged JSON chunk is 5,768 B vs 5,972 B (204 B shorter) — shorter than the recorded 64 B because node/material names differ; not a content difference. |

Verdict: **char_03 does not pass** — seven of the ten criteria fail on at least one
variant. The corrected rules were already present in the KB; build 2 regressed by
resolving a documented CONFLICT against them.

## Acceptance table (all rows PASS on all 7 variants)

Measured from the glbs and material tables, not from `counts.json`: glb materials
5/6/7/3/4/11/1; cut-out materials 1/1/1/1/1/2/0; cut prims 1/2/2/1/14/4/0; prims
5/8/9/4/17/13/1; images = textures 9/13/15/7/9/23/2; joints 113/111/111/125/128/
127/26 and assembly skins 109/120/125; storage vt/bimage 4/1, 7/0, 7/0, 3/0, 5/0,
7/4, 1/0. Every value equals the prompt's acceptance table including the corrected
5/0 assembly row.

## Reference worked values (all PASS)

- em1100 material order in the glb and the 5 names match; `..._body_c_ng_base.png`
  960 x 960, 1,307,848 B, sha256 `9580d2e8...` byte-identical; `_normal.png` 960 x 960,
  sha256 `f5f370a0...` byte-identical; occlusion material BLEND with only
  `_occlusion.png` at 64 x 64 on `baseColorTexture` (both files).
- em8400 material order (6) and the 7-row table with `wp8401_c_ng` last match;
  `em8400_body_c_ng_base.png` 1024 x 1024, sha256 `7cecc5df...` byte-identical.
- em8400 `--attachments` material order (7, weapon material at index 4) matches.
- np00xx assembly material order (4) and 5 VT rows match; `np00xx_eye0050_c_ng` base
  (JPEG) and normal (PNG) both 60 x 60, normal sha256 `ed9b1266...` byte-identical.
- pl1000 material order (11) matches; hair intermediates 2048 x 2048 and export
  `rough`/`spec` 512 x 512 with sha256 `a5f68fa2...` / `90ea444d...` byte-identical;
  `specularColorFactor [0.48,0.43,0.31]`, `anisotropyStrength 0.75`,
  `anisotropyRotation 1.5707963267948966` in both glbs.
- am0100 material order (1) matches.

The prompt's "base/normal PNGs" wording for `np00xx_eye0050_c_ng` was corrected to
base (JPEG) / normal (PNG) in place.

## GUESSES / BLOCKER / CONFLICT (builder log vs code and reference)

| # | Builder choice | Matches code/reference? | KB state |
|---|---|---|---|
| CONFLICT | 0-based `slot = index_of(id)` (KB says `+1`) | **No** — `names[0] = origin` is the root prepended to skin lists, not slot 0; the reference tree and JOINTS_0 require the 1-based map. Cause of the node, skin, IBM, weight and matrix failures. | KB was right but the "why" was silent; s.13.3/s.13.4 now state the root-joint reason and the measured consequences. |
| CONFLICT | Keeper grip = body-joint root `cloth_17` | **No** — s.6 and `plan_weapons` give `wp8401_00`, computed on the item's own chain with 1-based ids; same root cause as above. | KB was right; s.13.7 and guide step 10 now say the two statements are one rule and name the 0-based trap. |
| GUESS | Rough tokens extended `clothes` → `cloth` | **No** — reference has no metal-rough on `pl1000_cloth_c_ng` and does on `pl9000_metaltools_c_ng`. | s.17.4 / guide step 7 now state the exact token list and the swapped-slot evidence. |
| GUESS | `am0100` default mesh has no `_ng` suffix | **Yes** — reference unrigged node is `am0100`. | Already answered by the file-stem rule. |
| GUESS | images/textures counted from glb arrays | **Yes** — matches the acceptance pairing. | No change. |
| GUESS | occlusion PNG at native bimage size | **Yes** — 64 x 64 in both. | Already stated (s.17.4 half-mip rule). |
| GUESS | `material_config.json` top-level literals from the short convention | **No** — reference uses the LONG `normal_convention` sentence; this is information-only for the glb checks and was already recorded in s.17.4 from char_02. | No change; builder should read s.17.4. |

No BLOCKER was logged. The four image-slot failures that the first comparer could not
pin down (np00xx assembly `eye0050` intermediate differences) are gone in this build:
all assembly slots are pixel-identical.

## KB gaps filled

- `formats/character_rig.md`: s.13.3 (1-based slot evidence, root-joint explanation,
  per-variant vertex counts), s.13.4 (`slot < n` uses 1-based slots), s.13.7
  (item-chain-root grip, 1-based ids, `cloth_17` counterexample).
- `pipelines/character_export.md`: s.17.4 (exact rough tokens and the swapped-slot
  counterexample), s.17.5 (top-level `normalTexture`, cut-out role/notes reminder).
- `pipelines/character_export_rebuild.md`: step 7 (rough tokens), step 8 (unrigged
  node name vs rigged `body_mesh`; top-level `normalTexture`), step 10 (grip).
- `prompts/char_03_textures_set.md`: five new traps, corrected worked-value wording
  and this History row.
- `STATUS.md` and `README.md`: result rows / index entry. No tool bug was found and
  no open item was added; the registry stays at 227 rows (58 closed).

## Next step

Another cold build is needed: the CONFLICT and GUESS resolutions that caused this
regression were hit by the builder and the clarifications are untested by a builder.
The next run should be measured again on nodes/names, JOINTS_0 joint sets and slot
order, IBM/matrices, Keeper attachment geometry, material field placement and the
two pl1000 metal-rough slots.

## Fix round (same builder run, 2026-11-29b)

The builder rebuilt all seven variants from the edited KB text after fixing joint
slots/order, unrigged node names, top-level `normalTexture`, the `wp8401_00` grip and
the rough-token slots. The reference was reused again: `tew_character_export` is
still on `release-fixes` at `29c0672b9a031901e524c270dc46f7edeb9df798` with
`git status --porcelain` empty; no new exporter run. Storage tables and export paths
were read per CHR-O44 as before. Every number below was re-measured from the
builder's glbs/tables/PNGs and the reference with the scripts in the run's
`comparer_fixround\` (`analyze.py`, `final_check.py`, `diagnose.py`, `diag_attach2.py`,
`worked_values.py`); nothing came from its `counts.json` or `BUILD_LOG.md`.
Python 3.13.17 / PIL 13.0.0 / numpy 2.5.5; comparison on glTF content, accessor
data and decoded pixels, not bytes.

### Pass criteria (fix round)

| Area | Result | First differing value / where |
|---|---|---|
| Nodes and names | **PASS** (7 variants, 14 glbs) | Counts, names, order, parents, mesh names `<file>.md6mesh`, scene names (`TEW character` / `TEW character (rigged)`), rigged root last and rigged mesh node names all equal. The unrigged stems (`em1100_ng`, `em8400_ng`, `np00xx_ng`, `pl1000_ng`, `am0100`, three `np00xx_0xxx_ng`) and roots (`em8400_rig` also for `--attachments`, `np00xx_rig` also for the assembly) now match. |
| Meshes and geometry | **FAIL** (em8400 `--attachments` only) | Weapon primitive (index 4, 1,730 vertices): POSITION max 1.29522, NORMAL max 1.58720 in both the unrigged and rigged glbs. The other six variants: POSITION / NORMAL / TEXCOORD_0 / indices max 0 (rigged NORMAL 5.96e-08 float32); node matrices by name max 0 on all seven rigged glbs. |
| Skins and IBM | **PASS** (all 7) | Joint counts 113 / 111 / 111 / 125 / 109,120,125 / 127 / 26 equal and in node-index order; IBM by joint name max 0.0 in every skin. |
| Weights | **PASS** (all 7) | WEIGHTS_0 max 0; 0 differing JOINTS_0 sets and 0 slot-order differences on every vertex (9,739 / 35,410 / 37,140 / 2,118 / 3,616 / 20,452 / 482), including the 1,730 weapon vertices (skinned 100% to `attach_00` in both). |
| Helpers | **PASS** | `tew_role` / `skin_joint` equal by name; counts 8/8/8/32/35/16/0, zero differing nodes. |
| Materials | **FAIL** (pl1000 only) | Two field diffs only: `pl1010_hair_c_ng` and `pl1010_eye_lash_ng` write `extras.render_order` 2 where the reference has 0. Every other field of all materials of all seven variants is equal (factors, alphaMode, alphaCutoff, `doubleSided`, extensions, extras, role, notes, `normalTexture` top-level). Counts 5/6/7/3/4/11/1, cut materials 1/1/1/1/1/2/0, cut prims 1/2/2/1/14/4/0. |
| Images | **PASS** (all 7) | 80/80 slots RGBA pixel-identical: em1100 9/9, em8400 14/14, attach 16/16, np00xx 7/7, assembly 9/9, pl1000 23/23, am0100 2/2. The metal-rough slot is now only on `pl9000_metaltools_c_ng`, absent from `pl1000_cloth_c_ng`; image counts still 23. Hair `_d`/`_n`/`_s` intermediates are pixel-identical (2048 x 2048; only `_n`/`_s` PNG bytes differ). |
| Extensions | **PASS** (all 7) | One sampler (`9729/9987/10497/10497`) with `sampler: 0` on every texture; `extensionsUsed` equal (absent on six, sorted anisotropy/specular on pl1000). |
| Storage | **PASS** (all 7) | Equal by material path and kind; vt/bimage 4/1, 7/0, 7/0, 3/0, **5/0** (assembly, CHR-O44), 7/4, 1/0; zero differing rows. |
| Tolerated (content equal) | **TOLERATED** | Generator string, byte sizes, unrigged JSON 151-561 B shorter, accessor/bufferView/image index order (including the reference's unused MAT4 IBM accessor first in rigged glbs), `mimeType` on builder images, reference `children: []` on rigged leaves and skin name `body`. No content difference behind any of these. |

Verdict: **char_03 still does not pass** — two of the ten criteria fail (em8400
`--attachments` geometry, pl1000 materials); the other eight PASS on every variant.

### Acceptance table (all rows PASS on all 7 variants)

Re-measured from glbs and material tables: glb materials 5/6/7/3/4/11/1; cut-out
materials 1/1/1/1/1/2/0; cut prims 1/2/2/1/14/4/0; prims 5/8/9/4/17/13/1; images =
textures 9/13/15/7/9/23/2; joints 113/111/111/125/128/127/26 and assembly skins
109/120/125; storage vt/bimage 4/1, 7/0, 7/0, 3/0, 5/0, 7/4, 1/0. Every value
equals the prompt's acceptance table.

### Reference worked values (all PASS)

- em1100 material order (5) and names match; `..._body_c_ng_base.png` 960 x 960,
  1,307,848 B, sha256 `9580d2e8...` byte-identical; `_normal.png` 960 x 960,
  sha256 `f5f370a0...` byte-identical; occlusion PNG 64 x 64 byte-identical on
  `baseColorTexture`, `alphaMode BLEND`, no `occlusionTexture` (both).
- em8400 material order (6) and the 7-row table containing `wp8401_c_ng` match;
  `em8400_body_c_ng_base.png` 1024 x 1024, sha256 `7cecc5df...` byte-identical.
- em8400 `--attachments` material order (7, weapon material at index 4) matches.
- np00xx assembly material order (4), 5 VT rows and `np00xx_eye0050_c_ng` base
  (JPEG) / normal (PNG) both 60 x 60, normal sha256 `ed9b1266...` byte-identical.
- pl1000 material order (11), hair intermediates 2048 x 2048 (pixel-identical),
  `rough`/`spec` 512 x 512 with sha256 `a5f68fa2...` / `90ea444d...` byte-identical;
  `specularColorFactor [0.48,0.43,0.31]`, `anisotropyStrength 0.75`,
  `anisotropyRotation 1.5707963267948966` in both glbs; `render_order` 0 on hair
  and lash, 2 on occlusion, 3 on cornea (new worked value).
- am0100 material order (1) matches.

### GUESSES / BLOCKER / CONFLICT (fix-round builder log)

| # | Builder choice | Matches code/reference? | KB state |
|---|---|---|---|
| CONFLICT (slot numbering) | 1-based `slot = index_of(id)+1` | **Yes** — JOINTS_0, WEIGHTS_0, skins and matrices all equal on all seven variants. | Closed in the first comparison; s.13.3/s.13.4 correct. |
| CONFLICT (Keeper grip) | item chain root `wp8401_00`, target `attach_00` | **Grip yes, transform no** — grip and socket equal, but the T matrix is built in the glTF bind space, leaving POSITION 1.29522 / NORMAL 1.58720. | s.13.7 now says B is the game-space `inverse(IBM)` bind, not `BP = C4·D·B` (guide step 10, prompt trap). |
| GUESS | rough tokens = `clothes, coat, head, face, teethtongue, hand, tools` | **Yes** — 23 images per pl1000 glb, metal-rough only on `pl9000_metaltools_c_ng`. | s.17.4 / guide step 7 correct. |
| GUESS | `am0100` default mesh `am0100` (no `_ng` suffix) | **Yes** — reference unrigged node is `am0100`. | Already answered by the file-stem rule (prompt trap line 50). |
| GUESS | images/textures counted from glb arrays | **Yes** — matches the acceptance pairing. | No change. |
| GUESS | occlusion export image at native bimage resolution | **Yes** — 64 x 64 in both. | Already stated by the mip-0 / size rule in s.17.4. |
| GUESS | `material_config.json` top-level literals from s.17.4 | **Yes** — long `normal_convention` sentence used. | Already recorded in s.17.4. |

No new BLOCKER, GUESS or CONFLICT was logged by the fix round.

### Root causes and KB gaps filled

- **em8400 `--attachments` geometry.** The builder applied
  `T = BP[attach_00] · inverse(BP[wp8401_00])` with `BP = C4·D·inverse(IBM)` (the
  glTF bind) to raw model vertices before `C` and `/128`. The reference uses
  `B = inverse(IBM)` in game space (`char_rig.py bind_globals`, `build_character_glb.py`
  l.413-417). Measured from the shipped `em8400_ng` mesh: the correct B gives T with
  translation `[-0.277, -42.481, 66.386]`, reproducing the reference weapon vertices
  to 3e-8; the YUP/D-conjugated T reproduces the builder glb to 1.5e-8 and differs
  from the reference by 1.29522 / 1.58720. Filled in `formats/character_rig.md` s.13.7
  (binding to the s.13.5 definition), `pipelines/character_export_rebuild.md` step 10
  and a new prompt trap.
- **pl1000 `render_order`.** `prepare_export_textures.py` l.276/286/315 sets
  `renderOrder = 0` by default, 3 for cornea and 2 for eye occlusion; the glb copies
  it verbatim (`build_character_glb.py` l.349). Hair, lash and beard cut-outs are 0 on
  both legacy and non-legacy ids. The KB listed the values (0, 2, 3) but not the
  mapping, and the builder wrote 2 on hair and lash. Filled in
  `pipelines/character_export.md` s.17.4 (one home) with pointers from s.17.5, guide
  step 8, a prompt trap and a new worked value.
- Other statements of the two rules were searched before editing: `character_rig.md`
  s.13.5 (`B_n = inverse(IBM)`, `BP_n = C4·D·B_n`), guide step 5, `character_export.md`
  s.17.5 and guide step 8 (value lists), `char_02` prompt (extras list), the viewer
  `renderOrder` values (viewer-specific, not the exporter) and `history\`. None
  contradicted the corrections; `history\` was not edited.

No tool bug was found and no open item was added; `registries/open_items.csv` stays
at 227 rows (36 high, 136 med, 55 low; 58 with a status beginning "closed"), so no
row-count change was needed in `README.md` or `STATUS.md`; their index/result rows
were updated for this fix round.

### Next step (fix round)

Another cold build is needed: the attachment bind-space and render-order rules were
silent/ambiguous until this pass and are untested by a builder. The next comparison
should re-measure em8400 `--attachments` POSITION/NORMAL and pl1000 hair/lash
`render_order`, with every other criterion re-checked.

## Fix round 2 (same builder run, 2026-11-29b)

The builder rebuilt only `em8400_attach` and `pl1000` with the two rules closed in
the fix round; the other five variant folders were not written. The reference was
reused again: `tew_character_export` is still on `release-fixes` at
`29c0672b9a031901e524c270dc46f7edeb9df798` with `git status --porcelain` empty
(no tracked changes), and no new exporter run was made. Storage tables were read
per CHR-O44 as before. Python 3.13.17 / numpy 2.5.5 / PIL 13.0.0; comparison on
glTF content, accessor data and decoded image pixels, not bytes. Every number
below was measured from the builder's glbs, tables and PNG/JPEG files by the
scripts in this run's `comparer_fixround2\` (`analyze.py`, `final_check.py`,
`focused.py`, `worked_values.py`, `worked_pixels.py`; reports `final_report.json`,
`focused_report.json`, `worked_pixels.json`). Nothing came from its `counts.json`
or `BUILD_LOG.md`.

### Pass criteria (fix round 2)

| Area | Result | First differing value / where |
|---|---|---|
| Nodes and names | **PASS** (7 variants, 14 glbs) | Counts, names, order, parents, mesh names `<file>.md6mesh`, scene names (`TEW character` / `TEW character (rigged)`), rigged root last and rigged mesh node names equal; no first difference. |
| Meshes and geometry | **PASS** (7 variants) | em8400 `--attachments`: all 9 primitives equal in the unrigged glb (POSITION / NORMAL / TEXCOORD_0 / indices max 0), including weapon primitive 4 (1,730 vertices, 0/0/0/0); rigged POSITION 0, NORMAL max 1.19e-07 on the weapon and 5.96e-08 elsewhere (float32 rounding), TEXCOORD_0 / indices 0; node matrices by name max 0 in both glbs. Fix round 1 had POSITION 1.29522 / NORMAL 1.58720 in both. The other six variants remain POSITION/NORMAL/TEXCOORD_0/indices 0 (rigged NORMAL 5.96e-08). |
| Skins and IBM | **PASS** (all 7) | Joint counts 113 / 111 / 111 / 125 / 109,120,125 / 127 / 26 equal and in node-index order; joint order equal and IBM by joint name max 0 in every skin. |
| Weights | **PASS** (all 7) | WEIGHTS_0 max 0; 0 differing JOINTS_0 sets and 0 slot-order differences on every vertex, including the 1,730 weapon vertices (skinned to `attach_00` in both glbs). |
| Helpers | **PASS** | `tew_role` / `skin_joint` equal by name; counts 8/8/8/32/35/16/0, zero differing nodes. |
| Materials | **PASS** (all 7) | 0 material field differences in both the unrigged and rigged glbs of every variant (factors, alphaMode, alphaCutoff, `doubleSided`, extensions, extras, role, notes, top-level `normalTexture`). pl1000 `extras.render_order`: hair 0, lash 0, cornea 3, eye occlusion 2, all other materials 0 — equal to the reference in both glbs (fix round 1 had 2 on hair and lash). Counts 5/6/7/3/4/11/1; cut materials 1/1/1/1/1/2/0; cut prims 1/2/2/1/14/4/0. |
| Images | **PASS** (all 7) | 80/80 slots RGBA pixel-identical: em1100 9/9, em8400 14/14, attach 16/16, np00xx 7/7, assembly 9/9, pl1000 23/23, am0100 2/2. Metal-rough only on `pl9000_metaltools_c_ng`; hair `_d`/`_n`/`_s` intermediates 2048 x 2048 and pixel-identical in RGBA. |
| Extensions | **PASS** (all 7) | One sampler (`9729/9987/10497/10497`) with `sampler: 0` on every texture; `extensionsUsed` equal (absent on six, sorted anisotropy/specular on pl1000). |
| Storage | **PASS** (all 7) | Equal by material path and kind, 0 differing rows; vt/bimage 4/1, 7/0, 7/0, 3/0, **5/0** (assembly, CHR-O44), 7/4, 1/0. The em8400 7-row table contains `wp8401_c_ng` in both; the builder puts that row before `em8400_d_body_c_ng` where the reference puts it last — row order is not a storage criterion ("by material path and kind"). |
| Tolerated (content equal) | **TOLERATED** | Generator string, byte sizes (`em8400_attach` unrigged 9,794,576 B vs the reference's 9,794,912 B; information only), glTF JSON length, reference `children: []` on rigged leaves and skin name `body`, image/bufferView order (including the unused MAT4 accessor), `mimeType`, and PNG bytes of the hair `_n`/`_s` intermediates (2048 x 2048, RGBA pixel-identical, max diff 0 — encoder-only, per s.9a). |

Verdict: **char_03 now passes** — all ten criteria PASS (or TOLERATED with content
equal) on all seven variants.

### Acceptance table (all rows PASS on all 7 variants)

Re-measured from glbs and material tables: glb materials 5/6/7/3/4/11/1;
cut-out materials 1/1/1/1/1/2/0; cut prims 1/2/2/1/14/4/0; prims 5/8/9/4/17/13/1;
images = textures 9/13/15/7/9/23/2; joints 113/111/111/125/128/127/26 and
assembly skins 109/120/125; storage vt/bimage 4/1, 7/0, 7/0, 3/0, 5/0, 7/4,
1/0. Every value equals the prompt's acceptance table.

### Reference worked values (all PASS)

- Material order in the glb matches on all seven variants (5/6/7/3/4/11/1 names, in order).
- em1100: `..._body_c_ng_base.png` 960 x 960, 1,307,848 B, sha256 `9580d2e8...`;
  `_normal.png` 960 x 960, sha256 `f5f370a0...`; occlusion image 64 x 64 on
  `baseColorTexture`, `alphaMode BLEND`, no `occlusionTexture` (both glbs) — byte-identical.
- em8400: `em8400_body_c_ng_base.png` 1024 x 1024, sha256 `7cecc5df...` byte-identical;
  7-row table contains `wp8401_c_ng` (see the storage row for the order note). Both
  the default and `--attachments` variants match.
- np00xx assembly: 5 VT rows; `np00xx_eye0050_c_ng` base (JPEG) and normal (PNG) both
  60 x 60, normal sha256 `ed9b1266...` byte-identical.
- pl1000: hair intermediates 2048 x 2048 (`_d` byte-identical; `_n`/`_s` pixel-identical
  in RGBA with different PNG bytes), export `rough`/`spec` 512 x 512 with sha256
  `a5f68fa2...` / `90ea444d...` byte-identical; `specularColorFactor [0.48,0.43,0.31]`,
  `anisotropyStrength 0.75`, `anisotropyRotation 1.5707963267948966` in both glbs;
  `extras.render_order` 0 on hair and lash, 2 on eye occlusion and 3 on cornea in
  both glbs (the fix-round 2 worked value).
- am0100: single material in order matches.

### Unchanged from fix round 1

The fix-round 1 report (`comparer_fixround\final_report.json`) and this report
were compared field by field for every criterion group on every variant (ignoring
the tolerated generator/byte-size/JSON-length fields). Nodes/names, skins/IBM,
weights, helpers, images, extensions/samplers, storage, acceptance and all worked
values are **UNCHANGED** on all seven variants. Geometry is unchanged everywhere
except the intended em8400 `--attachments` fix (1.29522 / 1.58720 → 0 / 1.19e-07),
and materials unchanged everywhere except the intended pl1000 fix; pl1000's
worked-value group changed only in that direction (builder hair `render_order`
2 → 0, matching the reference's 0). No other value moved.

### GUESSES / BLOCKER / CONFLICT, KB gaps and tool bugs

No new GUESS, BLOCKER or CONFLICT was logged by fix round 2. Both corrected rules
were verified against all other statements before anything was edited: `renderOrder`
/ `render_order` in `character_export.md` s.17.4 (the one home) and s.17.5, guide
step 8, both char_03 prompt traps/worked values, char_02 prompt and the viewer's
own `renderOrder` values (viewer-specific, not the exporter); the attachment bind
in `character_rig.md` s.13.5 (`B_n = inverse(IBM)`, `BP_n = C4·D·B_n`) and s.13.7,
guide steps 5/10, the char_03 prompt trap and the STATUS/README/prompts-README
result rows. None contradicted the closed text, so **no further KB rule edit was
needed**. No tool bug was found and no open item was added; `registries/open_items.csv`
stays at 227 rows (36 high, 136 med, 55 low; 58 with a status beginning "closed"),
so no row-count change was needed in `README.md` or `STATUS.md` — only their
result/index rows were refreshed.

### Next step (fix round 2)

No further cold build is needed for char_03: the two rules closed in the fix round
were applied by the builder in this round and verified against the reused reference,
so **char_03 passes**. Remaining open work is unrelated (Blender and render check
B4, Keeper socket CHR-O07).
