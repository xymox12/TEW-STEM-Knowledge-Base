# Rebuild comparison: char_03_textures_set_2026-11-29

Comparer note. Builder's KB-only run: `<WORK_DIR>/rebuild_test\char_03_textures_set_2026-11-29\`.
Reference made in that run's `reference\` folder with `tew_character_export` on branch
**`release-fixes` @ `29c0672b9a031901e524c270dc46f7edeb9df798`** (`git rev-parse HEAD`;
commit "Fix texture-mode cache staleness and missing-texture validation (CHR-O29/CHR-O30)",
2026-11-24; unmerged). `TEW_GAME_ROOT=<OLD_GAME_ROOT>`, fresh
`TEW_WORK=...\reference\work`, `--textures half --rigged --no-render --out ...\reference\out`,
seven commands exactly as `prompts/char_03_textures_set.md` line 63-67 (`em1100`, `em8400`
default and `--attachments`, `np00xx` default and `--assembly np00xx__0053_0150_0250`,
`pl1000`, `am0100`; all exit 0). An isolated `np00xx` default run into
`reference\out_np00xx_default` with its own `TEW_WORK` was added after the shared `--out`
folder's table turned out to be from the assembly variant (CHR-O44). Python 3.13.17,
PIL 13.0.0, numpy 2.5.5 — bytes are encoder-dependent, so comparison is on glTF content,
accessor data and decoded image pixels.

Every number below was measured from the builder's glbs/tables/PNGs and the fresh
reference (scripts in the run's `comparer\` folder: `analyze.py`, `report.json`,
`diag_images.py`). None came from the builder's `counts.json` or `BUILD_LOG.md`.

## Pass criteria (per variant, unrigged and rigged)

| Area | Result | First differing value / where |
|---|---|---|
| Nodes and names | **PASS** (7 variants, 14 glbs) | node counts, name lists, order, parents, mesh names `<mesh>.md6mesh`, scene names and rigged root-last all equal. Tolerated: reference `children: []` on leaves and body skin name `body` (builder omits both). |
| Meshes and geometry | **FAIL** (all 7) | unrigged NORMAL max diff 0.01075 on the first vertex of every variant (builder `b/127-1`, reference `(b-128)/127`); rigged POSITION max 1.73 (YUP transpose), node matrices 0.015625; `em8400 --attachments` weapon primitive 4 POSITION 0.60413 / NORMAL 1.58505 at vertex 0. TEXCOORD_0 and indices equal (max 0); primitive counts equal. |
| Skins and IBM | **FAIL** (all 7) | joint counts/order equal (113, 111, 111, 125, 109/120/125, 127, 26), but IBM max diff 256.00003 (e.g. em1100 `origin` reference rows `[128,0,0]/[0,0,128]/[0,-128,0]` vs builder `[128,0,0]/[0,0,-128]/[0,128,0]`); the exporter's own validator gives bind-vs-unrigged deviation 1.73 on the builder vs 0.00 on the reference. |
| Weights | **PASS** | joint sets 0 diffs, max weight diff 0, slot order 0 diffs on every rigged vertex, JOINTS_0 u8 / WEIGHTS_0 u16 normalized in both, sums 65,535. |
| Helpers | **PASS** | `tew_role`/`skin_joint` equal by name; counts 8/8/8/32/35/16/0, zero differing nodes; `origin` has no role. |
| Materials | **FAIL** (em1100, pl1000; PASS other 5) | all counts PASS (5/6/7/3/4/11/1 glb materials, cut materials 1/1/1/1/1/2/0, cut prims 1/2/2/1/14/4/0, `doubleSided` true everywhere). The eye-occlusion material in em1100 and pl1000 writes `occlusionTexture` instead of `pbrMetallicRoughness.baseColorTexture`; all other fields, extras and notes equal. |
| Images | **FAIL** (4 of 7) | per material slot, RGBA-identical slots: em1100 9/9, em8400 13/14, em8400 attach 15/16, np00xx 7/7, np00xx assembly 7/9, pl1000 21/23, am0100 2/2. Non-identical slots: `em8400_body_c_ng` base 32.07 dB (5,836 px differ >50; builder zeros RGB under alpha 0); same slot in attach variant; `np00xx_eye0050_c_ng` base 37.16 dB and normal 50.52 dB (assembly part material); `pl1010_hair_c_ng` metalrough 61.43 dB (G max 2) and specular alpha max 11 (RGB identical). All other slots PSNR infinite (pixel-identical). |
| Extensions | **FAIL** (all 7) | reference emits one sampler (`9729/9987/10497/10497`) with `sampler: 0` on every texture; builder emits none. `extensionsUsed` is equal where present (`pl1000`: sorted `KHR_materials_anisotropy`, `KHR_materials_specular`), absent on the other six. |
| Storage | **FAIL** (np00xx assembly; PASS other 6) | builder 3 rows vs reference 5 VT rows (`np00xx_0053_head_c_ng`, `np00xx_eye0050_c_ng` added); em8400 default 7 rows / 6 glb materials, em1100 4 VT + 1 bimage, pl1000 7 VT + 4 bimage, am0100 1 VT all equal by path and kind. |
| Tolerated (content equal) | TOLERATED | generator string (`TEW character rebuild` vs `export_character.py`), reference `children: []`, body skin name, np00xx image/bufferView order, unused MAT4 accessor, unrigged JSON length, byte sizes (all smaller in the builder by the PNG encoder difference). |

Verdict: **char_03 does not pass** — five criteria fail on at least one variant.

## GUESSES (builder log vs code and reference)

| # | Builder choice | Matches code/reference? | KB state |
|---|---|---|---|
| 1 | Nested joint nodes with local matrices | **Yes** — fresh em1100 rigged glb has `origin.children=[1,108,110,111,112]`; flattening breaks the bind. | Guide step 9 now states nesting explicitly (was only implied by root children). |
| 2 | Occlusion emits only `_occlusion.png` | **Yes** — config has only `occlusion`; no `_base.png` for that material. | Was silent; added to `character_export.md` s.17.5 and guide step 8. |
| 3 | Occlusion PNG is `baseColorTexture` | **Choice correct, implementation wrong** — builder wrote `occlusionTexture` on em1100 and pl1000; code `build_character_glb.py` l.337-338 writes `baseColorTexture` (overwriting `base`). Validator: "transparent but no texture". | Added explicitly to s.17.5 and guide step 8; prompt trap added. |
| 4 | Material `name` = full lower-case path | **Yes** — code `make_material` uses the path; reference names are full paths. | Was ambiguous ("keyed by lower-case name"); now stated in s.17.5 / guide step 8. |
| 5 | No `samplers` array | **No** — code l.294-299/464-467 emits one sampler whenever images exist; every reference glb has it. Cause of the Extensions FAIL on all 7. | Added to s.17.5 / guide step 8 / prompt trap. |
| 6 | `extensionsUsed` sorted | **Yes** — code l.468 `sorted({...})`; `pl1000` matches exactly. | KB only required set equality; order now stated. |
| 7 | Missing VT coverage pages filled 128 | **No** — `decode_vt_coverage.py` `decode_alpha` l.73-81 fills **alpha 0**; 128 belongs to `vt_extract.py` diffuse/spec. The builder's fill contributed to the em8400 base-colour difference. | Added to `virtual_textures.md` s.9, `character_export.md` s.17.4 and guide step 7. |
| 8 | Assembly part materials get configs and images | **Yes** — fresh reference assembly has 5-row table, `material_config.json` entries and 9 images including both part materials. | Was stated as "base rows only (3)"; corrected in guide step 7, prompt table and s.17.4. |
| 9 | `em8400_d_body_c_ng` kept | **Yes** — `collect_materials.py` l.54/57/66/72 filters the literal substring `damage`; `_d_` is not matched; table and glb both contain it. | KB's "names containing `damage`" was correct; the em8400 7-vs-6 explanation is now unstruck in s.17.4. |

Still open in the KB: the exact cause of the small `np00xx_eye0050_c_ng` intermediate differences (builder vs reference `_d.png`, max 18 levels) was not pinned to a single decode parameter; the rule that part materials get their own configs/images is confirmed, but their VT-rect selection for the assembly is recorded only as "from their own rects". The tool's `--textures` help text also remains wrong on `release-fixes` @ `29c0672` (tool-side; CHR-O25 closed here as a KB gap, not a code fix).

## CONFLICTS (followed rule; losing statement check)

1. **BC1/BC3 palette** — builder followed float32 palette with one `np.round`, not bit replication: correct. `formats/bimage.md` s.11's "rebuild uses bit replication" is struck and marked superseded; no unstruck losing statement remains.
2. **`--textures half` mip** — builder followed "VT pages and coverage only; bimage at mip 0": correct. Fresh reference confirms `em1100_eye_occlusion_c` 64 x 64 (not 32 x 32) and VT `em1100_body_c_ng` 960 x 960. `character_export.md` s.17.4 and guide step 7 now carry this as reference-measured data; the code help text is still wrong (CHR-O25 closed as a KB gap, tool fix left to an owner commit). No unstruck "all textures at mip 1" claim remains in the KB.
3. **Coverage cut-out level** — builder followed per-material MASK, no split clone: correct (2 of 8 em8400 prims, 14 of 17 np assembly prims, one MASK material each). `character_export.md` s.5 and guide step 7 have the old clone rule struck; no unstruck loser remains.
4. **`D` scaling** — builder followed rows 0-2 of `D = diag(1/128,1/128,1/128,1)`: correct by code. `formats/character_rig.md` s.13.2 and s.13.5 strike "translation only". Caveat: the builder's local bind check was self-consistent but used a transposed YUP, so it does not prove the global bind (see skins/IBM FAIL).

## em8400: 7 materials in the table, 6 in the glb

Fresh reference table (`reference/out/em8400/textures/material_table.json`) has seven VT
rows: `em8400_body_c_ng`, `em8400_body_metal_c_ng`, `em8400_d_body_c_ng`,
`em8400_head_c_ng`, `em8400_meat_c_ng`, `np00xx_1001_head_c_ng` and
`characters/wp/wp8401/model/texture/wp8401_c_ng`. The default glb omits `wp8401_c_ng`
because weapon/attachment materials are skipped unless `--attachments` is set; the
`--attachments` glb has all seven. `em8400_d_body_c_ng` is retained (only the literal
substring `damage` is filtered). This is now stated unstruck in `character_export.md`
s.17.4 and in the prompt's acceptance table.

## KB gaps filled

- `pipelines/character_export.md`: sampler/material-name/occlusion-slot/extension order (s.17.5), coverage missing-page fill (s.17.4), re-measured mip rule (s.17.4), em8400 7-vs-6 explanation (s.17.4).
- `pipelines/character_export_rebuild.md`: normal-byte offset and 32-byte stride distinction (step 3), assembly table 5 rows and part materials (step 7), exact `fit`/coverage RGB order (step 7), glTF sampler/occlusion slot (step 8), nested joints and the YUP root matrix (step 9), coverage fill (step 7).
- `formats/virtual_textures.md` s.9: coverage-mask missing pages filled 0, distinct from `vt_extract.py`'s 128.
- `prompts/char_03_textures_set.md`: five new traps, corrected assembly acceptance (5/0), five reference worked values and this History row.
- `registries/open_items.csv`: CHR-O25 closed (mip rule settled from reference); **CHR-O44 added** (shared `--out` overwrites per-variant tables). CSV fields containing commas are quoted. Recount 227 rows, 36 high / 136 med / 55 low, 58 with a status beginning "closed"; README.md and STATUS.md updated, and the note added to the README index.

No exporter source was modified; the help-text fix remains an owner task.

## Next step

A cold builder run against the corrected KB is needed (the gaps filled here were hit by
this build and are untested in a builder): in particular NORMAL `(b-128)/127`, the rigged
YUP root/IBM, the exact `fit()` and coverage RGB order, glTF samplers and the occlusion
slot, and the 5-row assembly table.
