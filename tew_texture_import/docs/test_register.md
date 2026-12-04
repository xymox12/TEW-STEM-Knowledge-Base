# Test register: clothes material de-virtualisation

Date: 2026-11-19. Target: retail `EvilWithin.exe`
(`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`).
All patched runs target the same 21 packages.  Tests 1-8 edit the clothes decl
`generated/decls/material/characters/pl/pl0000/model/texture/pl00_clothes_c_ng.decl`;
test 9 replaces the VT page payloads; test 10 replaces the hair `.bimage`
payload.  Only one patch was installed at a time.  The package patches are
uninstalled (manifest original); the B7 real atlas (row 15) is currently
installed as the mod, with the original kept as its backup.

> **B1-B8f superseded by the Z_SYNC_FLUSH root cause (2026-11-20).** Rows 1-8 used the
> old `Z_FINISH` package streams.  The shipped streams end with
> `Z_SYNC_FLUSH` (`...0000ffff`); the background loader reuses one inflate
> state, and the load stopped at `183 -> 184` before the next entry.  B8c with
> the fixed patcher loads in game (row 11).  The materialmap is not the cause.
> Row 12 (magenta probe) answered the remaining question: the decl's map names
> are not sampled; the material stays atlas-backed, so this route is load-only.
> Row 13 tested the last candidate switch, the material-name association in
> `common_vmtr.vmtr`: the clothes changed to odd atlas-like textures but not to
> the magenta diffuse, so the bind may still be active with a lost rect, or the
> decl substitutes are visible with a different base slot. Row 14 is the
> loose-file dev gate.

Stall signature for every patched run with a diagnostic: the player
`Inner_Recesses` background batch is active with 2,931 files,
`next_index == decompressed == 184`, `resource_start == 183`,
`pending == 0`, loader thread idle, `abort == 1`, current resource
`pl00_clothes_c_ng` (material, state 6).

## 1. Register

| # | Test | Decl changes | Build | In-game result | Evidence | Failed resources vs baseline | Note |
|---:|---|---|---|---|---|---|---|
| 0 | baseline | none | unpatched | normal chapter-5 load | `logs/diag_baseline.json` | 47 failed (11 image); 1,305 live images (1,294 loaded / 11 failed) | reference |
| 1 | B1 | `usevirtualmapping 0.000000` | `patch_packages.py --variant b1` | **HANG** | no archived log/diag in this work folder | not captured | early chapter-6 run; later B2/B8 moved the diagnosis to the 2,931 batch |
| 2 | B2 | B1 + `virtualpagefilename "none"` | `--variant b2` | **HANG** at `BeginBackgroundLoads ... numFiles[2931]` | `qconsole_20261119-111909_b2-uninstalled.log` | not captured | first confirmed chapter-5 batch stall |
| 3 | B8 | B2 + six unshipped maps redirected to shipped textures | `--variant b8` | **HANG**, same signature | `qconsole_20261119-132106_b8.log`, `qconsole_20261119-141417_b8.log`, `logs/diag_b8.json` | **48**; +`image pl0000_clothes_i_ng` | six names not the trigger |
| 4 | B8b | B8, diffuse = BC1 `hand_p_ng`; `materialmap` unchanged | `--variant b8b` | **HANG**, same place | `qconsole_20261119-165411_b8b.log` | no diagnostic captured | diffuse change did not remove the materialmap request |
| 5 | B8c | B8b, `virtualpagefilename` left `""` (only B1 edit + six redirects) | `--variant b8c` | **HANG**, same signature | `qconsole_20261119-172041_b8c.log`, `logs/diag_b8c.json` | **48**; +`image pl0000_clothes_i_ng` | `"none"` is not the trigger |
| 6 | B8d | B8c + `materialmap` = BC1 `hand_sss_mask_ng` | `--variant b8d` | **HANG**, same signature | `qconsole_20261119-175203_b8d.log`, `logs/diag_b8d.json` | **49**; +`image hand_sss_mask_ng`, +`image pl0000_clothes_i_ng` | image identity is not the blocker; see section 3 |
| 7 | B8e | B8c + `usematerialmap 0.000000` | `--variant b8e` | **HANG**, same signature | `qconsole_20261119-182349_b8e.log`, `logs/diag_b8e.json` | **48**; +`image pl0000_clothes_i_ng` | `usematerialmap` did not gate the request; see section 3 |
| 8 | B8f | B8c + `materialmap` and `usematerialmap` lines removed | `--variant b8f` | **built, self-test + dry run; not installed** | `package_selftest_b8f/self_test.json` | not run; prediction: six ordinary maps only, no materialmap request | prediction: batch passes 183 and the chapter loads |
| 9 | B7 (tinted) | keep material virtual; replace the VT page payloads | `patch_vt_pages.py` + E3 tiles | **IN-GAME PASS**: chapter-5 load normal, Sebastian's clothes red with the modded paisley pattern; uninstalled afterwards | this sheet; `docs/b7_encoder_e3.md`; atlas sha256 `b24681fc...ee00` | n/a | segment encoder solved (E1-E3); atlas restored |
| 15 | B7 real (untinted) | keep the material virtual; replace the VT page payloads with the real baked diffuse (`vt_real\tiles`) | `patch_vt_pages.py install --tiles ...\vt_real\tiles --qp 100` | **IN-GAME PASS**: the bespoke diffuse is visible on the clothes, no tint; chapter-5 load normal. Atlas left installed as the mod. | `docs/b7_real.md`; atlas sha `a7b9d242...`; backup `b24681fc...` | n/a | closes TEX-T32/TEX-OI-19; uninstall with `patch_vt_pages.py uninstall` |
| 16 | Hair new image (2026-11-20) | replace the `pl0010_hair_c_ng` payload; R/G/B from the new image, shipped alpha | `patch_packages.py ... --payload ...hair_new...` | **IN-GAME PASS**: new grey hair visible; the shipped cutout and shading look normal; 21/21 packages patched | `docs/custom_textures.md`; `hair_new/`; screenshots | n/a | installed; uninstall with `patch_packages.py uninstall` |
| 17 | Clothes new image (2026-11-20) | rebuild B7 tiles from the new diffuse, install the atlas | `make_b7_tiles.py` + `patch_vt_pages.py` | **IN-GAME PASS**: teal/gold waistcoat and dark trousers visible; no scrambling; atlas `739707...` installed, original backup kept | `docs/custom_textures.md`; `vt_new/`; screenshots | n/a | installed; uninstall with `patch_vt_pages.py uninstall` |
| 18 | Hair fine alpha (2026-11-20) | binarized new alpha (0.35, then 0.25) on the hair payload | `patch_packages.py ... --payload ...hair_fine[_025]... --stack` | **0.35 installed; 0.25 built, not installed**: dry run 21 packages in-place (comp 1,848,468 -> 1,846,121) | `docs/custom_textures.md`; `hair_fine/`, `hair_fine_025/` | n/a | alpha test is hard; mesh/normal/spec unchanged; threshold tunable |
| 19 | Head texture (2026-11-20) | head diffuse with grey hairline/scalp, beard, clean face; atlas rect 28800,24960,1920,1920 | `make_b7_tiles.py` + combined `--pair` install | **NOT INSTALLED**: head tiles 343 pages, +2,380,160 B; combined clothes+head sandbox repack `67a1f57f...`, +8,578,624; head mip 6 shared page skipped via `--allow-overlap` | `docs/custom_textures.md`; `vt_head/`, `vt_both/` | n/a | head source `sebastian_head_2026-11-20.png`; beard is a separate bimage |
| 20 | Shoes/accessories inventory (2026-11-21) | enumerate Sebastian's remaining pl0000/pl0010 maps and their route | read-only: decl keys, `.vmtr` rects, `vt_rect_planes.py` decodes | **INVENTORY ONLY, nothing installed**: shoes are in `pl0000_tools_c_ng` (common `23040,26880,1920,1920`); accessories are `pl0000_tools_metal_c_ng` ~~and `pl00_leg_rope_c_ng`~~ (per-chapter `960x480`); beard is a plain 2048^2 BC3 bimage. ~~`pl00_leg_rope_c_ng` is Sebastian's~~ → it belongs to pl0006 (`m_leg_rope_rp`); corrected by row 22 | `docs/custom_textures.md` s.1d; `survey/` | n/a | per-chapter atlases are blocked by the installer path check |
| 21 | Beard grey payload (2026-11-21) | `pl0010_beard_c_ng` recoloured to grey (median L 47 -> 118); shipped alpha kept | `bimage_source.py extract/grey` + `make_hair_from_image.py --beard --alpha shipped` | **BUILT, NOT INSTALLED**: payload 5,592,646 B sha `7358d9ff...`; alpha bit-exact; self-test 4/4, in-place comp 1,146,698 -> 672,125, file +0; dry run 21 packages | `docs/custom_textures.md` s.1g; `beard_orig/`, `beard_new/` | n/a | same image is `transmap` and `sparespecularmap`; green is colour (corr 0.992) |
| 22 | Accessory sheet survey (2026-11-22) | enumerate every pl0000_ng submesh (default + damage kit), per-map storage, every `.vmtr` rect, sharing and island maps | `scripts/survey_accessories.py` (read-only; package/atlas opens only) | **SURVEY ONLY, nothing built or installed**: 9 accessory submeshes on 3 sheets. Boots/belt/holster/straps/pouches/buttons are one common sheet (`pl0000_tools_c_ng` 23040,26880,1920^2); buckle/ring/fittings are `pl0000_tools_metal_c_ng` with 23 different 960x480 rects; the damage-kit belt is on the clothes sheet. All three records are shared by 10+ other character meshes; ghost decls alias the two tools records; metal shares mips 3-6 pages with pl00_leg_rope_c_ng (pl0006); tools shares mip 6 with clothes/head. Island maps in `survey/accessories/`, summary in `docs/accessories_survey.md` | `scripts/acc_sheets.py`, `scripts/survey_accessories.py`; `survey/accessories/accessories.md` | n/a | fixes the row 20 leg-rope attribution; next is step 2 (export round trip), checkpoint 1 reported |
| 23 | Accessory export/importer/test profile (2026-11-22) | rect PNG export, island/masks, masked page builder, one-command installer with full/delta backups, tinted test | `scripts/export_accessories.py`, `make_accessory_tint.py`, `check_accessory_sheets.py`, `install_mod.py`, `atlas_delta.py`; profile `profiles/accessories_tint.example.json` | **BUILT, SANDBOX-VERIFIED, NOT INSTALLED**: export round trip 54.43 dB (tools) / 51.44 dB (metal) inside mask; all 23 metal sheets identical at mips 0-2 and differ at 3-6 (mip 0 identical, per-chapter PNGs kept); default mask excludes 46,970 metal px (em1300/np00xx/pl0003; the ring is 100 % pl0003); common repack includes clothes + damage C, 3,041 records, patched `3a7666cd…`, 3,563,636,352 B; ch5 46 records, patched `5d4e62de…`, 2,629,177,216 B; full backup common, reverse delta ch5 2,654,276 B; self-test install/uninstall restored both originals byte-exactly | `docs/accessories_import.md`; `accessory_install/build/build_report.json`; `accessory_install/renders/compare_*.png`; `sheet_check/check.json` | n/a | **superseded by row 24** (pl0003 allow-list and mask alignment) |
| 24 | Accessory review: pl0003 allow-list, mask alignment, real-art profile (2026-11-22) | pl0003 is Sebastian's gore sheet; diagnose the metal 94/97 and clothes 66; conservative atlas-aligned mask mips; per-page overlap; real-art build | `scripts/acc_mod.py` (`SEBASTIAN_IDS`, `build_masked_mips`, `overlap_pages`), `diagnose_neighbours.py`, `profiles/accessories_real.example.json`, `profiles/accessories_roundtrip.example.json` | **BUILT, SANDBOX-VERIFIED, NOT INSTALLED**: metal mask 208,075 px / 41,990 excluded (pl0003 ring included); the 94/97 deltas were the rect-origin mask chain selecting the half-covered mip-6 shared texel at y=10080; the atlas-aligned fully-inside chain drops them to own-art 11/7 (= unedited); clothes co-tenant own art 17 both builds, the 66 is JPEG XR lapping 1-2 texels from the tools edit inside the tools rect; worst own-art common 29, ch5 13, no page > 32, `overlap_pages: []`; tint shas now `89219354…` / `3197c714…`; real-art shas `1eecd11b…` (common, +15,940,416 B) / `7b39771e…` (ch5, +256,256 B); self-test PASS with a 2,651,311 B ch5 delta | `docs/accessories_import.md`; `accessory_install/build/build_report.json`; `accessory_install/build/neighbour_diagnosis.json`; `accessory_install/real_build/build_report.json` | n/a | install the real-art profile after uninstalling the tint; normal/spec/power still not encoded; the real profile points at the exported PNGs for the user's edit |
| 25 | Installer hardening: locked target and leftover restore temp (2026-11-22) | in-game uninstall with the game open failed on `os.replace` for ch5 with WinError 5 | `scripts/install_mod.py`: Windows `CreateFileW(GENERIC_WRITE|DELETE)` probe before any swap, "close the game" refusal, resumable partial manifest, backups kept until verified restore, leftover `.acc.restore.tmp` handled in status/uninstall, temp cleanup | **SANDBOX SELF-TEST PASS**: the locked target is refused up front (WinError 32) with both atlases left patched and backups intact; after release the rerun restores both originals; a seeded leftover restore temp is reported by status and used by uninstall; build/install/status/uninstall shas restored | `docs/metal_check.md` s.6; `install_mod.py` self-test | n/a | live folder was stock with no `.acc*` after the user's manual recovery; rerun the real install when ready |
| 26 | Metal evidence and magenta test (2026-11-22) | metal tint not confirmed in game; buckle/hooks/badge looked plain | tint recipe alpha 0.75; mask map; Inner_Recesses-forced render; decl `lppalbedocharacterwithspec`, specularmap, metalness 0.85, powergloss 105, envmapspecularstrength 1.25, speculartint (0.99,0.76,0.44), diffuse mean ~86, spec R mean 136.95; magenta solid (255,0,255) over the full 250,065 px mask | **BUILT, SANDBOX-VERIFIED, NOT INSTALLED**: badge is in the 41,990 excluded px (stays silver); buckle/hooks/back loop tint in the CPU render; spec/envmap dominates the in-game metal, so a diffuse tint is weak; magenta build common `89219354…` (3,563,636,352 B), ch5 `f54f4827…` (2,629,045,504 B, +145,664); self-test PASS incl. locked + leftover temp; ch5 delta 2,649,880 B | `docs/metal_check.md`; `accessory_install/metal_check/metal_mask_labelled.png`; `metal_render/renders/compare_*.png`; `magenta_build/build_report.json`; `profiles/accessories_magenta.example.json` | n/a | user installs magenta for ch5, checks the metal, then real art; `include_other_characters: true` is test-only |
| 21 | Hair pristine-reference colour (2026-11-21) | rebuild the hair payload against `package_backup` so the "shipped" alpha/flow are the game's; colour R/G/B from `sebastian_hair_2026-11-20.png` | `make_hair_from_image.py --alpha shipped --source ...\package_backup\inner_recesses.tangoresource`, then `patch_packages.py ... --payload ...hair_pristine_colour... --stack` | **INSTALLED, not yet played**: 21/21 packages; every sampled package decodes to entry sha `b86166a1...` with alpha bit-identical to the pristine payload (73.3% hard, 59.0% coverage); comp `2,034,985 -> 2,799,786`, +764,801 B per package (+16,060,821 B) | `docs/custom_textures.md` s.1f; `hair_pristine_colour/`, `hair_pristine_flow/` | n/a | same payload as row 16's in-game PASS; `--source` added to the builder; the flow-preserved rebuild `915a3884...` is magenta and not installed |
| 10 | Hair blue (package payload) | none; replace the `pl0010_hair_c_ng.bimage` payload | `patch_packages.py --replace-bimage ... --payload ...blue_rb.bimage` | **IN-GAME PASS**: pixel-identical control loaded, then R/B blue hair loaded with flow/alpha preserved; uninstalled afterwards | this sheet; `docs/hair_patch.md`; manifest payload sha `5c5f8ad9...` | n/a | root cause: package streams must end with `Z_SYNC_FLUSH`, not `Z_FINISH`; fixed in `deflate` |
| 11 | B8c (Z_SYNC_FLUSH) | B8c rebuilt with the fixed patcher: `usevirtualmapping 0`, `virtualpagefilename ""`, six shipped substitutes, materialmap unchanged | `patch_packages.py --variant b8c` | **IN-GAME PASS (load)**: ch4, ch5 and a ch6 autosave load normally. Logged run 2026-11-20 13:35 (`Saved Games\...\base\qconsole.log`, 1,430 lines): Reunion (ch6) and Inner_Recesses (ch5) every `BeginBackgroundLoads` has a matching `EndBackgroundLoads ... [n/n]`; no `183 -> 184` stall; no new image failure. B8c was fully installed 13:32-13:33, before the log; the uninstall came after. The clothes look unchanged (expected for the substitutes). | `package_selftest_b8c/self_test.json`; dry run; `qconsole.log` 2026-11-20; user report | n/a | supersedes rows 1-8; comp 714-717, 21 packages, file +0; decl-binding question is row 12. Caveat: the old 2,931-file player batch is not in this session (ch5 followed ch6), so a fresh main-menu -> ch5 load is still the cleanest single reproduction; the earlier ch4/ch5 run covers it. |
| 12 | Magenta decl-binding probe | B8c + the `hand_p_ng` payload replaced with solid magenta (BC1, header and record table unchanged) | `patch_packages.py ... --replace-bimage ... --payload ... --stack` | **IN-GAME RESULT: NO CHANGE.** The probe was verified installed (decl `usevirtualmapping 0`, image sha `fab08fa4...`); Sebastian's clothes stayed normal in ch5. A brief load-screen glitch/flash appeared on the first loads. | `dump/texture_import/magenta_probe/`; `docs/magenta_probe.md` | n/a | the decl's `diffusemap` is not sampled; the material is still atlas-backed. The decl route is load-only; the atlas route (B7) is the pixel route. |
| 13 | `.vmtr` name probe | B8c + magenta `hand_p_ng` + rename the clean clothes record in `common_vmtr.vmtr` to `..._novt` | `patch_vmtr.py install` (with rows 11/12 installed) | **IN-GAME RESULT: odd atlas-like clothes** (jacket wall/turquoise, legs skin with eyes) - not magenta. The head was fine. Either the bind remained with a lost rect, or the decl substitutes are visible and the base slot is not `diffusemap`. | `docs/vmtr_probe.md`; `scripts/patch_vmtr.py`; manifests (16:19-16:21) | n/a | in-game `findImageInMaterial .../hand_p_ng` listed no materials (stage filter 1-3); with the magenta result, the decl image is not a normal material stage. Six-slot probe not needed for the bind question. |
| 14 | Loose-file dev mode | No texture change; patch the loose-first gate `7D 74` -> `90 90` at `FUN_140084d90+0x22` in memory | `dev_mode.py enable` (with a loose blue-hair `.bimage`) | **IN-GAME: NO CHANGE.** Blue hair from the loose path was not visible; the FileCache was cleared (backup kept). The broader `--production 2` write **crashed the game**. The gate-only run may have been confounded by a preloaded hair image. | `docs/loose_mode.md`; `scripts/dev_mode.py`; `dev_mode.json`; filecache backup | n/a | loose route not usable as tested; B7 remains the pixel route. The gate tool now refuses `--production` without `--force-production`. |

B3-B6 (existing atlas, `materialid`, atlas-record rename, material rename)
were prediction-only in `docs/vt_wait_analysis.md`; none was installed or run.

## 2. Per-test detail

### Baseline

Unpatched, normal chapter-5 load. `diag_baseline.json` has `active=false`,
47 failed resources, 1,305 live image resources (1,294 state 6, 11 state 7),
1,149 live materials (1,147 state 6, 2 state 7). The 47 failures are the normal
missing fire/blink parms, tables, SSS masks/test images, one sample and one AAS
file. It is the comparison point for every patched run.

### B1

`usevirtualmapping 0.000000` only. The early chapter-6 run hung. No diagnostic
or archived qconsole from that run is in `logs/`; the later B2/B8 logs and the
live diagnostic are what place the chapter-5 failure in the 2,931-file player
background batch. Do not treat B1 as a failed-resource comparison.

### B2

B1 plus `virtualpagefilename "none"`. Installed on all 21 packages and hung at
`BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]` with no End
line. The log is `qconsole_20261119-111909_b2-uninstalled.log`. It was
uninstalled. No diag snapshot was taken.

### B8

B2 plus the six unshipped map names redirected to shipped textures. Hung at the
same `BeginBackgroundLoads ... 2931`. `diag_b8.json` is active, 48 failed, with
the same current material and batch indices. The only new `(type, name)` was
`image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng`. Live images:
1,297 (1,285 state 6 / 12 state 7). Superseded by B8b/B8c for the diffuse
question, but still the first evidence that the six names are not the trigger.

### B8b

B8 with `diffusemap = hand_p_ng` (BC1 2048^2) and `materialmap` left at the R8
`pl0000_clothes_i_ng`. It hung at the same batch. Only the qconsole log was
archived; no diag snapshot exists, so its failed-resource diff is unknown. The
diffuse change did not remove the materialmap.

### B8c

B8b with `virtualpagefilename` left at the shipped `""`; only B1's
`usevirtualmapping` edit plus the six redirects. Hung at the same material.
`diag_b8c.json`: 48 failed, live images 1,306 (1,294 state 6 / 12 state 7).
The only new failure was `pl0000_clothes_i_ng`. This rules out
`virtualpagefilename "none"` as the trigger.

The baseline and B8c live-image totals differ by one failed image, but loaded
image resources can retire, so the totals do **not** prove the baseline never
created `pl0000_clothes_i_ng`. The baseline has no clothes_i *failure*; that is
all the snapshot establishes.

### B8d

B8c with `materialmap = hand_sss_mask_ng` (BC1 2048^2, 10 mips, present in all
21 packages, not otherwise referenced by this decl). Hung at the same material.
`diag_b8d.json`: 49 failed, live images 1,299 (1,286 state 6 / 13 state 7). New
failures:

```text
image characters/pl/pl0000/model/texture/hand_sss_mask_ng
image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

`hand_sss_mask_ng` is a valid BC1 image, yet it fails in the materialmap role.
The six ordinary image keys in the same decl were requested first and did not
fail, including `hand_p_ng` (batch index 186) and `pl0000_head_p_ng` /
`pl0000_head_s_ng`, which are later in the batch than the clothes decl (183).
A later batch index therefore does not by itself cause a failure. The failure
is specific to the materialmap request path (`FUN_1401d0580`, image role bit
`0x20`), not to image availability; see section 3.

The extra `pl0000_clothes_i_ng` request is **not proven** to come from
`pl0020_clothes_c_ng.decl`. That decl is virtual (`usevirtualmapping 1`,
`virtualpagefilename ""`, `usematerialmap 1`) and its Inner_Recesses entry is
7404; the next-eight batch sample at index 184 is 7401, 7402, 7411, 7412, 7413,
7415, 7417, 7418, so 7404 is outside that sample. The diag does not record
loaded material names, so whether pl0020 is loaded in the baseline or B8d is
unknown. The only unpatched Inner_Recesses decl that names clothes_i is pl0020
(the only other decls anywhere are the patched pl00 and `pl0000_lwo_ng` in
`dlc2_chapter4`, which is not this chapter). Do not state pl0020 as the source
as a fact.

### B8e

B8c with `usematerialmap 0.000000` and the materialmap line left at
`pl0000_clothes_i_ng`. Hung at the same material. `diag_b8e.json`: 48 failed,
live images 1,298 (1,286 state 6 / 12 state 7), only new failure
`pl0000_clothes_i_ng`. The materialmap request was not suppressed. The string
`usematerialmap` is not present in the executable's analyzed string inventory;
the material keys are `materialmap` and `usePowerFromMaterialMap`. The edit
therefore did not test a recognized materialmap switch.

### B8f

B8c with the `materialmap` and `usematerialmap` lines removed from the decl.
Built as `patch_packages.py --variant b8f`; self-test and dry run passed.  It
is **not installed** and has no in-game result yet.

The two complete LF-terminated lines are deleted, not blanked:

```text
usematerialmap	1.000000
materialmap	characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

Self-test: six distinct payloads, changed 691-700 bytes, all changes inside the
patched ranges, every other entry identical.  Dry run: 21 packages, compressed
decl **699-703 B** (old 796-800 B), uncompressed **2,314 B**, all fit the old
payload slot; nothing written.

Structural parse check on the patched decl (the engine parser was not run):
57 -> 55 lines, brace counts unchanged at 11/11, no line starts with
`materialmap` or `usematerialmap`, the `usepowerfrommaterialmap` line is a
different key and remains, all six redirects are present,
`usevirtualmapping 0.000000` and `virtualpagefilename ""` are unchanged, and no
other line changed.

Prediction: the materialmap image request disappears, the batch passes index
183, and the chapter loads.  If it still hangs, the materialmap request is not
the trigger and the remaining problem is the material completion path itself.

### B7

Not a decl variant: keep the material virtual and replace the VT page payloads
instead. The segment encoder was solved in stages E1-E3 (`docs/b7_encoder_e1.md`,
`docs/b7_encoder_e2.md`, `docs/b7_encoder_e3.md`). The **tinted** B7 tiles were
installed on 2026-11-19: chapter 5 loaded normally and Sebastian's clothes
rendered red with the modded paisley pattern. It was then uninstalled; the atlas
is the original (`b24681fc...ee00`). The real untinted tiles are built in
`dump/texture_import/vt_real/tiles` for the next run.

### Hair blue (test 10)

A package payload test, not a decl edit.  All 21 packages contain
`generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage`
(four distinct copies; the chapter's own package wins).  A pixel-identical
control and then an R/B blue with the green/flow channel and alpha preserved
were installed in turn.  Early attempts with `Z_FINISH` streams froze the load
screen; the shipped package streams end with a `Z_SYNC_FLUSH` empty stored
block, and the background loader reuses one inflate state across files.
Switching `deflate` to `Z_SYNC_FLUSH` made both the control and the blue hair
load.  The patch was uninstalled; the manifest and all 21 packages are
original.  Payload shas and the full analysis are in `docs/hair_patch.md`.

## 3. Static analysis summary

The full analysis, with function addresses and REA evidence IDs, is in
`docs/diag_abort.md`. The conclusions relevant to the register:

* Every writer of the loader abort flag (`DAT_141d42158`) is either explicit
  loader termination (`FUN_140089e20`, called from `gResourceLoader Terminate`
  and the shutdown path), a decompressor size/check failure
  (`FUN_14008b290`), or file-info cleanup when an entry is already in state 3
  (`FUN_1400837b0`, `FUN_140088f30`, `FUN_140088ff0`, `FUN_1400890a0`,
  `FUN_14008a050`). No material/image load path writes it. The diag's
  `decompressIndex == nextIndex` rules out the decompressor path, so `abort=1`
  is downstream of the stall, not its cause.
* The material decl parser handles the `materialmap` key in
  `FUN_1401cc530` and builds the materialmap structure in `FUN_1401d0580`.
  Image parms are requested through `FUN_1402375d0`; the image resource loads
  in `FUN_14022b830`, which on failure calls `FUN_14007ff40("Streamed file load
  failed")` and sets flag `0x40` at `resource+0x44`. The resource ends state 7;
  the material stays state 6 and is never retired.
* `0xE1 = 0x80 | 0x40 | 0x20 | 0x01`. `0x40` is the observed streamed-load
  error flag. `0x20` is the materialmap/image-specific bit; it is absent from
  the baseline failures (`0x41`, `0x43`, `0xC1`, `0xC3`). The exact meaning of
  `0x20` is not established, but it is not a second failure code.
* The six ordinary image requests in the same decl (including `hand_p_ng` at
  batch index 186 and the head maps later than the decl) loaded successfully.
  A later batch index alone does not cause failure. Only the materialmap
  request fails, and it is the one that goes through `FUN_1401d0580` and
  creates an image with role bit `0x20`. The exact internal reason for that
  role's failure is not identified by static analysis.
* B8f is the remaining decl variant: it removes both the `materialmap` and
  `usematerialmap` lines, so the materialmap request should not exist. It is
  built, self-tested and dry-run; not installed. Prediction: the batch passes
  index 183 and the chapter loads. If it fails, no decl-only route remains;
  the next options are B7 or a job/thread-level fix.
