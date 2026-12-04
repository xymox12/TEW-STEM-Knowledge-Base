# Texture import: put an edited texture back so the game shows it

> **Work in progress (user, 2026-11-17).** Texture re-import is actively being developed. Statements about install state and tests record where the work stood on the date given, not settled findings; differences between dated sources reflect progress, not contradictions.
>
> **2026-11-19, corrected 2026-11-20:** the working route is the atlas route (B7, s.0). Proven in game with a tinted test; the real (untinted) mod PASSED on 2026-11-20, and a newer custom clothes sheet passed on the same route (atlas `739707...`, TEX-T39). The de-virtualising strategy (routes A/B, s.1) is **load-only**: the hangs were our `Z_FINISH` package streams (fixed with `Z_SYNC_FLUSH`, B8c loads), but the decl's maps are not sampled, so it does not change pixels (TEX-T35).


Summary:
- Goal: take an edited texture, put it back in the game's own file format, and see it in game. First target was Sebastian's face; the face is virtual-textured, so the route changed to ~~de-virtualising his clothes material~~ → replacing the clothes pages in the VT atlas (B7, s.0; 2026-11-19). [data; target_survey.md; texture_import_bimage_format_prompt.md]
- ~~Strategy has three parts: (1) loose-file override under `base\generated\...`, (2) a package patch that changes `usevirtualmapping 1` to `0` in the clothes decl inside the 21 packages that hold it, (3) the face VT atlas route, deferred.~~ → superseded 2026-11-19: (1) is closed as negative (loose decl ignored); (2) is re-test pending, not closed: the `usevirtualmapping 0` hangs were caused by our `Z_FINISH` package streams, not the decl (B8c rebuilt with `Z_SYNC_FLUSH`, in-game re-test pending → re-tested (B8c loads) and closed 2026-11-22 (TEX-T44) (2026-11-24, review); `experiments/texture_import_tests.md` s.2b); (3), the atlas route, is the working pipeline and now covers the clothes and, next, the face. Plain `.bimage` maps (hair, beard) go by package payload replacement (s.1 route E). [in-game]
- ~~Loose files alone do not work for a material whose decl is packaged: the packaged decl wins in production mode.~~ → true for the **unpatched** game only (in-game test 2026-11-17). Superseded 2026-11-26 for the patched session: the `loose_mode.py` v3 memory hook makes a loose file (image **or** decl) win over the package while it is enabled — blue hair PASS (TEX-T56). Route table A below describes vanilla behaviour; see [engine/loose_files_v2.md](../engine/loose_files_v2.md) s.7 for the hook route. [static; in-game]
- Built: six `.bimage` clothes maps under their unshipped names, a tinted test set, and a reversible package patcher. ~~The patcher is verified offline. Whether it was installed in the real game is not recorded in the texture docs.~~ → the package patcher was installed and uninstalled for each decl variant on 2026-11-19 (TEX-OI-08 closed). Added 2026-11-19: the VT page encoder, tile builder, atlas repacker/installer and verifier (s.0). [data, in-game]
- Commands live in the repo (`$CC/tew_texture_import/README.md`). This file records decisions, results and open points; it does not repeat commands.

Paths: `$CC` = `Command_console` in `<stock install>`. The real install is `<live install>`. Work folder `dump\texture_import\` is outside git.

## 0. Working pipeline: atlas route (B7, 2026-11-19)

The clothes material stays virtual. Its diffuse is replaced by re-encoding the diffuse segment (segment 0) of every page of its rect in `virtualtextures\common_vmtr.pages` and repacking the atlas. Format and codec: [formats/virtual_textures.md](../formats/virtual_textures.md) s.2.4, s.2.5, s.4a. Tests: [experiments/texture_import_tests.md](../experiments/texture_import_tests.md) TEX-T30 to T32. Commands with all arguments: repo `docs/b7_encoder_e3.md` s.4-s.6 and `docs/b7_real.md` s.3, s.5.

| step | what | tool (`$CC/tew_texture_import/scripts/`) | output | who |
|---|---|---|---|---|
| 1 | source PNG: the user's modded diffuse (`bimage\modded_src\sebastian_clothing.png`, 1254^2) | - | - | user |
| 2 | bake the flat waistcoat materials 14 and 15 into the diffuse, resample to 2048^2 (s.2) | `bake_flat_materials.py` | `bimage\bake\diffuse_baked.png` (lossless) | agent |
| 3 | build one raw segment-0 tile per page: resample to the 3840^2 rect, mips 0-6 (Lanczos / box), core + 4-texel border from the source, rect-edge ring edge-clamped (mips 0-5), encode at QP 100; skips the 16 pages without a diffuse segment | `make_b7_tiles.py --source <png> --out <tiles> --qp 100` | `vt_real\tiles\mip<m>_x<x>_y<y>.jxr` (1,350 files) | agent |
| 4 | repack a **copy** of the atlas with the tiles | `patch_vt_pages.py --atlas <copy> --manifest <m> install --tiles <tiles> --qp 100 --sandbox` | `vt_real\common_vmtr.pages` | agent |
| 5 | verify the copy: record set, keys, links, sizes, header length; slots 0/2-5 byte-identical; slot 1 PSNR; 20 unrelated records; seams | `verify_b7_atlas.py --patched <copy> --source <png>` | log | agent |
| 6 | dry run against the game atlas | `patch_vt_pages.py install --tiles <tiles> --qp 100 --dry-run` | sizes, record count; nothing written | agent or user |
| 7 | live install, test, status, uninstall | `patch_vt_pages.py install --tiles <tiles> --qp 100`, `status`, `uninstall` | game atlas patched; `common_vmtr.pages.b7.bak`; manifest `vt_patch\manifest.json` | **user only** |

Work folder paths above are relative to `<Command_console>\dump\texture_import`; see [paths.md](../paths.md) s.4a.

- Scripts added on 2026-11-19: `tew_page_encoder.py` (segment-0 encoder, parser, QP tables, record patch), `vt_page_builder.py` (page set and target slot), `make_b7_tiles.py`, `patch_vt_pages.py` (validate, install, status, uninstall, self-test), `verify_b7_atlas.py`. Earlier: `vt_rect_planes.py`, `bake_flat_materials.py`. [code]
- **Backup.** `install` copies the game atlas to `common_vmtr.pages.b7.bak` **next to the atlas** (`<live install>\virtualtextures\`), checks its sha256, writes a `.b7.tmp`, verifies it and swaps it in. `uninstall` refuses unless the atlas is the patched file, restores the backup with a sha256 check and removes it (`--keep-backup` keeps it). Since b16fd24 the backup and temp are made inside `try/finally`: on any failure before the swap, install removes its own `.b7.bak` and `.b7.tmp`, and a stale `.b7.tmp` is removed at the start. Tested by a forced failure on the sandbox copy. Peak disk about 7.1 GB (3.55 GB backup plus the new file). [code; b7_real.md s.4]
- **Install guards.** ~~Retail root~~ → The install root (only the folder named by `TEW_LIVE_ROOT`; with it unset the installers and Skin Studio refuse to write, since `tew_texture_import` `d4f25de`, 2026-12-04, [code `config.py` `ALLOWED_GAME_ROOTS`]) and exe sha256 are checked; `install` refuses if a backup already exists. The original atlas sha256 is `b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00`. [code; b7_real.md]
- **QP 100.** Header bytes 0/1 are set to 100 on every replaced page. QP 100 is the finest quantiser (every dequant entry 1); its growth (+6.05 MB tinted, +7.89 MB real) is well inside the 50 MB budget, and QP 90 / 95 lose 1.5-20 dB on the sample pages. [data; b7_encoder_e3.md s.2]
- **Quality ceiling.** The diffuse macroblock is 4:2:0, so chroma is one sample per 2 x 2 texels whatever the QP. Real tiles: slot 1 mean 52.96 dB against the target (mip 0 mean 54.35, worst page 39.51 dB at mip 2), largest error 31 at sharp chroma edges; seams max 4. Fine colour detail at texel scale cannot be reproduced. [data; b7_real.md s.3]
- **Scope.** Diffuse only. Normal, spec and power stay the shipped planes (the supplied normal equalled the export; spec/power come from the original planes). The other segment codecs are not documented. [data]
- **Rule: live installs are user-only.** Agents run dry runs and work on sandbox copies only (`--sandbox`, copies under the work folder); the user runs `install` / `uninstall` against the game folder ([DECISIONS.md](../DECISIONS.md), 2026-11-19).
- **Install state** (snapshot): tinted tiles installed, tested PASS and uninstalled on 2026-11-19 (atlas back to the original sha256); ~~real tiles installed for testing, result not yet recorded (TEX-T32)~~ → real tiles PASS 2026-11-20 (TEX-T32); live state is C6 (s.0f) (2026-11-24, review).

## 0b. Damage rect: variant C tiles, one repack for both rects (2026-11-20)

Same atlas route, second rect. What is different from the clothes build:

- The damage clothes rect's segment 0 is **identical** to the clean rect (so the mod
  target is the same picture), and the damage sheet adds an **alpha cut-out**
  (slot 0 A, binary, 2.75 %) plus flat extra planes. `formats/virtual_textures.md`
  s.2.6. [data]
- **Variant C** (chosen): the modded diffuse only where the **clean** submeshes
  sample (48.3 % of the rect); the shipped art elsewhere, which keeps the bloodied
  strips and the wound decal that the damage shells show. Applying the mod to the
  whole sheet silently repaints those islands too (mean RGB 43,34,29 -> 96,86,73 in
  the strip band). [data]
- Tile build: `make_b7_tiles.py --rect 23040,19200,3840,3840 --source
  <bake\diffuse_baked.png> --base <damage sheet _d.png> --mask <clean UV coverage>`
  (new `--rect/--mask/--base`). The mip chain 0-6 is built **per layer**: premultiplied
  sums and the mask are box-filtered separately and composited where the mask fraction
  is >= 0.5, so the mod colour cannot bleed across the mask boundary at lower mips;
  the 4-texel page borders follow the same `target_slot` edge clamp as the clothes
  tiles. Output: `damage\b7\tiles_C` (1,350 tiles, 16 pages skipped, +6,723,200 B). [data]
- Repack: `patch_vt_pages.py install --pair 26880,26880,3840,3840=<clothes tiles>
  --pair 23040,19200,3840,3840=<damage tiles> --qp 100` -> **one** repack from the
  original atlas, 2,700 records. Per-rect per-segment report: segments 1-6 identical
  in 2,700/2,700 records (damage rect: 144 flags `0x0C`, 42 segment-4-missing, 1,164
  other; clothes rect: 1 / 0 / 1,349). [data]
- Sandbox verify (`verify_b7_atlas.py --pair ...`): clothes rect slot-1 mean
  52.96 dB (mip 0 54.35, worst page 40.55 at mip 1), damage rect mean 56.40 dB
  (mip 0 58.24), mip-0 stitched PSNR 46.89 / 49.74 dB; slots 0 (alpha included),
  2, 3, 4, 5 byte-identical on all 2,700 pages; 20 unrelated records decode
  identically; max step across page seams 90/83 vs the target's own 81/76 (clothes)
  and 179/153 vs 174/152 (damage, whose target has the hard mask edge inside it).
  Atlas 3,547,940,032 -> 3,562,549,760 B, sha256 `867feb6d...`. [data]
- Exporter round trip (TEX-OI-21): `export_character.py --character pl0000
  --include-damage` against a game root whose `virtualtextures\common_vmtr.pages` is
  the patched sandbox copy: 31 primitives, 14 materials, damage clothes as MASK with
  the 2.75 % cut-out; renders in
  `dump\texture_import\damage\export_test\pl0000_sandbox_damage.glb\pl0000\renders\`
  (`bodydamage_kit.png`, `bodydamage_vest.png`). [data]

**In-game result (2026-11-22, TEX-T45): PASS.** Installed with the command below (`status`: atlas `867feb6d...`, 3,562,549,760 B, 2,700 records changed, backup `b24681fc...` ok). The clean outfit shows the mod on load. The damage rect is only visible in the cut-in-half death: chapter 3, `damage <player> damage/zwei/enemy/em1100_chainsaw/normal_cutter`, hits 1-2 survivable with no clothes change, hit 3 kills and the torso piece shows the modded vest pattern with the blood band and ragged edge (matches the exporter render; that it samples the damage rect is inferred). `bodydamage` is a death-only kit (static: [formats/character_rig.md](../formats/character_rig.md) s.13.13a); survivable hits show no blood even with the mod uninstalled, and `God` blocks the effect. A damaged look on a living Sebastian would need a `pl0000.md6.decl` meshKits edit (untested, TEX-OI-39). The user uninstalled afterwards (atlas back to `b24681fc...`). [in-game]

Where it lives (2026-11-22, `dump/texture_import/damage/REPORT.md` s.7-8): `tew_texture_import` branch `damage-rect` @ `a382517` (head ~~`a382517`~~ → `5683703` on 2026-11-24, 35 commits ahead of `master`; [data, git 2026-11-24]; → fast-forwarded into `master` 2026-11-30 together with the MIT licence and `scripts/loose_mode.py`, `master` @ `55ad2df`, branch deleted [git]) (multi-rect repack, layered tiles, verifier); `tew_character_export` branch `damage-export` @ `70a7c2c` (merged into `main` 2026-11-30); tiles `dump\texture_import\damage\b7\tiles_C`; one repack of both rects; expected atlas sha256 after install `867feb6d03facd4323c68dc403c132ade804257a8bd45b13e6e7a931f7859c52`, 3,562,549,760 B; `uninstall` restores `b24681fc...` byte-exactly. **Built and sandbox-verified, ~~NOT yet tested in game~~ → PASS in game 2026-11-22 (TEX-OI-28, TEX-T45; see above)** (TEX-OI-28). [data]

Install (user runs it; ~~the live atlas currently holds the clothes-only patch `a7b9d242...` with the original in `common_vmtr.pages.b7.bak`~~ → the game was back on the stock atlas `b24681fc...` on 2026-11-21 (STATUS.md) → 2026-11-24: the live atlas is C6 (s.0f); installs now go through `install_mod.py` profiles; this command is the standalone damage-only install (2026-11-24, review); `status` shows the live state):

```
python scripts\patch_vt_pages.py status
python scripts\patch_vt_pages.py uninstall            # back to b24681fc..., removes the backup
python scripts\patch_vt_pages.py install --qp 100 ^
  --pair "26880,26880,3840,3840=<work>\vt_real\tiles" ^
  --pair "23040,19200,3840,3840=<work>\damage\b7\tiles_C"
python scripts\patch_vt_pages.py status                # expect 867feb6d..., 3,562,549,760 B
```

## 0c. Accessory sheets: boots, belt, holster, straps, pouches, buckles, ring (2026-11-22 survey)

Read-only survey, checkpoint 1; nothing built or installed. Repo:
`tew_texture_import` `docs/accessories_survey.md`,
`scripts/survey_accessories.py`, `scripts/acc_sheets.py`; generated report and
island maps under `<work>\survey\accessories\`.

- **Submeshes.** Boots `m_boots2__bt`; belt/holster/straps/pouches are four
  regions of one submesh `m_holster__lt` (split by 3D-connected part: belt band,
  holster body, shoulder/back straps, pouches); vest buttons `m_botton__nv` -
  all on `pl0000_tools_c_ng`, common rect `23040,26880,1920,1920`, 343 pages.
  Belt buckle `m_vest_metal__nvm` (+ damage variant), holster ring `m_ring__rm`
  and buckles/clasps/badge `m_metal__mt`+`m_metal5` - all on
  `pl0000_tools_metal_c_ng`, 960x480, **23 different per-chapter rects**,
  46 pages each; the art is pixel-identical across chapters (ch1/ch4/ch5/ch10
  decoded with max diff 0). The damage-kit belt `m_vest_damage_belt__dv` is on
  the `pl00_clothes_c_ng` common rect (3840^2). [data]
- **Not Sebastian's.** `pl00_leg_rope_c_ng` (per chapter, 960x480) belongs to
  pl0006 `m_leg_rope_rp`; the 2026-11-21 inventory was wrong. [data]
- **Sharing.** The `.vmtr` record is keyed by material name; the two tools
  materials are used unchanged by pl0004/pl0005/pl0006/pl0007/pl0009/pl0017
  (`sebastian`)/pl0018 (`knife_event`)/pl0020 (long coat)/pl0220/pl0301, by
  em1300 (`oscar_monster`, metal only) and np00xx_01xx (metal only). Boots are
  97-100 % shared; metal fittings overlap em1300/np00xx at 18 %, the ring
  overlaps pl0003 at 100 %. `pl0000_tools_ghost_c_ng` and
  `pl0000_tools_metal_ghost_c_ng` (DLC2 ch3/ch4) alias the clean records through
  `virtualmaterial`. [data]
- **Page sharing.** `pl0000_tools_c_ng` shares the mip-6 page `(3,3)` with the
  clothes, the head and ~28 other records. `pl0000_tools_metal_c_ng` shares
  pages with `pl00_leg_rope_c_ng` (pl0006) at mips 3-6 in nearly every chapter
  (and with other records at deeper mips). A full-page tile at those mips would
  overwrite the neighbour, so the accessory tile builder must composite over the
  original page or skip the record (`--allow-overlap`). [data]
- **Plain maps.** `pl0000_tools_i_ng` (materialmap, 1024^2 BC3, 1 mip) has four
  payload variants: base 14 packages, DLC1 2, DLC2 3, box/viewer 2.
  `tools_metal` has no plain map. [data]
- **Disk.** Common (clothes + damage C + tools in one repack) ~3.565 GB,
  +16.99 MB; all 23 metal atlases 37.68 GB, +7.34 MB estimated. The current
  installer writes a backup plus a temp copy, so peak is ~3x the touched size:
  ~10.7 GB common, ~7.9 GB one 2.63 GB chapter, ~124 GB all 23. [data/estimate]
- **Open:** export round trip (step 2) ~~and the masked one-command installer
  (step 3)~~ (installer built as `install_mod.py`, s.0d; 2026-11-24, review) are the next steps; normal/spec/power still need segment encoders
  (TEX-OI-37). The installer path check only allows `common_vmtr.pages`; the
  per-chapter atlases need it relaxed. [code]

## 0d. Accessory export, importer and real-art profile (2026-11-22, checkpoint 2 + review)

Built and sandbox-verified. The tint and magenta builds were installed and tested in game on 2026-11-22 (s.0e); the real-art build was installed as part of C6 on 2026-11-24 and is PASS in game (TEX-T55). Repo:
`tew_texture_import` `docs/accessories_import.md`,
`scripts/export_accessories.py`, `make_accessory_tint.py`,
`check_accessory_sheets.py`, `diagnose_neighbours.py`, `install_mod.py`,
`atlas_delta.py`; profiles `accessories_tint.example.json`,
`accessories_real.example.json`, `accessories_roundtrip.example.json`.

- **pl0003 is Sebastian's gore sheet** (with pl0004/pl0005), not another
  character. It is now in `SEBASTIAN_IDS`, so the holster ring is in the default
  metal mask. Metal mask 208,075 of 250,065; excluded 41,990 (em1300 and
  np00xx_01xx overlap the same pixels), down from 46,970. Tools: 2,093,987,
  none excluded. [data]
- **The old metal 94/97 deltas were a mask-grid bug.** The mask mip chain was
  downsampled from the rect origin, but the page geometry uses the atlas mip
  origin. The metal rect starts at y=10080, so at mip 6 our row 0 is the atlas
  block starting at 10048 — half outside the rect and the same texel as
  `np6150_c_ng`'s bottom row. The old fraction >= 0.5 rule selected it.
  `build_masked_mips` now filters **atlas-aligned** blocks, pads outside the
  rect with mask 0, and edits only fully-inside blocks (fraction >= 0.999).
  Tinted own-art: `np6150` 11, `pl3110_eye_c2` 7, `pl4000_gom` 11,
  `pl00_leg_rope` 12; all equal the unedited build, so no tint reaches neighbour
  art. [data]
- **Clothes co-tenant on common page (6,3,3):** the 66 is not in the clothes
  art. Clothes art max 17 (same in the unedited build); the 66 is 1-2 texels
  from the tools edit inside the tools rect (JPEG XR lapping at the hard tint
  edge). The real-art build has 17 outside the mask and 7 near the edit. [data]
- **Decision 3:** composite stays the default. After the fix the worst own-art
  deltas are common 29 (`pl1000_leather_c_ng`, also 29 unedited) and ch5 13
  (`pl2000_head_c_ng`); none > 32, so `overlap_pages` is `[]`. The mechanism is
  per page (`"atlas:mip:px:py"`): a listed page keeps a single prebuilt tile
  byte-for-byte, else the original record, and is listed in the manifest. [data]
- **Export round trip** (unedited rect PNG re-imported): tools inside mask
  54.43 dB / max 10, outside 58.40 / 9; metal ch5 51.39 / 15, outside 48.57 /
  17. Segments 1-6 identical on every replaced record. [data]
- **Metal identity, all 23 atlases, mips 0-6:** mips 0-2 identical (max 0);
  mips 3-6 differ (mip 6 max 136). Mip-0 PNGs are identical 23/23; per-chapter
  PNGs are kept and the profile uses `source_dir`. [data]
- **Tint build (supersedes the checkpoint-2 shas):** common
  `89219354...`, 3,547,940,032 -> 3,563,636,352 B (+15,696,320), 3,041 records;
  ch5 `3197c714...`, 2,628,899,840 -> 2,629,177,600 B (+277,760), 46 records. [data]
- **Real-art build (unedited exports):** common `1eecd11b...`,
  3,547,940,032 -> 3,563,880,448 B (+15,940,416); ch5 `7b39771e...`,
  2,628,899,840 -> 2,629,156,096 B (+256,256). Tools 54.43/10 inside,
  metal 51.39/15 inside. [data]
- **Backups:** common full copy 3,547,940,032 B; ch5 reverse delta 2,651,311 B
  (0.10 %); self-test install/uninstall restored both originals byte-exactly.
  Peak 15.92 GB; the installer refuses if short. [data]
- **Install:** the standalone real-art shas were `1eecd11b...` / `7b39771e...`; the real art is now installed as part of C6 (common `d19957845a36...`, ch5 `7b39771e...`) and PASS in game (TEX-T55). The atlas uninstall restores `b24681fc...` / `54289fd4...`. [code, in-game]
- **Workflow (`install_mod.py`, 2026-11-22).** One profile lists the atlases and the
  sources. `install` writes `virtualtextures\common_vmtr.pages` and any listed
  per-chapter `virtualtextures\<atlas>_vmtr.pages` in one run, with one manifest and
  a backup per file; `status` reports leftovers and `uninstall` restores the stock
  sha256 (`b24681fc...` common, `54289fd4...` Inner_Recesses). Close the game first
  (s.0e). Profiles: `accessories_tint`, `accessories_magenta` (test only),
  `accessories_real`. [code, in-game]

## 0e. Metal check, magenta test and installer hardening (2026-11-22)

- **In-game tint result:** leather PASS (ch11 and ch5); metal not confirmed
  (buckle frame, clasp hooks and badge read as plain metal under the green
  chapter grade). [in-game, user]
- **Metal mask (default, pl0003 included):** fittings 227,702 px, belt_buckle
  17,383, holster_ring 4,980; selected 250,065; excluded 41,990
  (em1300/np00xx). **The badge is inside the excluded 41,990 px**, so the
  default mask never tinted it. Labelled map:
  `accessory_install\metal_check\metal_mask_labelled.png`. [data]
- **Tint recipe:** alpha 0.75 over the original diffuse; fittings
  (80,200,230), belt_buckle (230,60,200), holster_ring (255,150,30). [code]
- **Render from the patched Inner_Recesses decode:** the exporter was forced to
  Inner_Recesses by removing the metal vmtr line from the other atlases; the
  patched atlas was the tint build. Buckle frame, hooks and back loop take the
  tint; the badge stays silver (excluded).
  `accessory_install\metal_render\renders\compare_{views,belt,buckle_badge,holster_hip}.png`.
  The CPU render is diffuse-only, so it overstates the in-game tint. [data]
- **Why a diffuse tint is weak:** the decl is
  `lppalbedoprogram lppalbedocharacterwithspec`, `specularmap`, `powergloss 105`,
  `envmapspecularstrength 1.25`, `envmapcharacterambientstrength 0.65`,
  `speculartint (0.99,0.76,0.44)`, `metalness 0.85`,
  `usepowerfrommaterialmap 1`. Selected-mask means: diffuse RGB ~ (86,87,84)
  (dark grey), specular R 136.95/255. The visible metal is spec/envmap
  dominated; a 75 % diffuse tint is diluted. [data]
- **Magenta in game (TEX-T48, 2026-11-22): PASS.** The diffuse segment changes the
  metal's visible colour when the edit is strong, so the shared atlas and a
  per-chapter atlas both respond to an installed edit. The 75 % tint was diluted by
  the spec and envmap terms. [in-game, user]
- **Chapter:** Inner_Recesses is **chapter 5**. [data]
- **Magenta test:** `profiles\accessories_magenta.example.json`; solid
  (255,0,255) over the full 250,065 px mask (test-only
  `include_other_characters: true`, so the badge and ring are included), leather
  tint unchanged, clothes + damage C. common `89219354...`, 3,563,636,352 B;
  ch5 `f54f4827ca539365ac0bec7dffd4b130132f2eb49aa056822bc6c251983dc256`,
  2,629,045,504 B (+145,664). Metal verify 27.18/110 inside (hard boundary);
  neighbour own-art <= 12. Self-test PASS; ch5 delta 2,649,880 B. [data]
- **Installer hardening:** before any swap the installer opens each target with
  `CreateFileW(GENERIC_WRITE|DELETE, all share)`; a game holding it without
  delete sharing fails (WinError 32) and the command refuses with "close the
  game" before writing a temp. Install writes all temps first and rolls back
  this run on failure; uninstall skips already-original files and keeps backups
  until every target is verified original; the manifest stays `partial` so a
  rerun finishes. `status` reports `.acc.tmp`/`.acc.restore.tmp`/
  `.accdelta.check`; uninstall uses a leftover restore temp when its sha is the
  original. Self-test covers a locked target (refused, targets unchanged, rerun
  succeeds after release) and a seeded leftover temp. The first uninstall with the game open failed (WinError 5,
  TEX-T47); both targets were checked afterwards and were stock. [code, data, in-game]

## 0f. Raincoat `pl0020`: coat wet/dry, user clothes, combined profile (2026-11-23)

The long-coat outfit is three sheets: coat `pl0020_coat_c_ng` (common `28800,17280`, 1920^2), head `pl0020_head_c_ng` (common `26880,19200`), and clothes `pl0020_clothes_c_ng` (15 chapter/modelviewer atlases, 1920^2 each). The coat is a prop of the player scene (`pl/pl0000.md6.decl`), so it is worn through the player; story-wise it is only shown in chapter 1 (the rain chapter), not in chapter 5. [data; repo `docs/raincoat_import.md` s.7]

### Coat second albedo = the wet layer

The coat sheet is the only one with a real **segment 4** (decoder slot 3): a second albedo. It uses the same 4:2:0 block codec as the diffuse, decoded to RGB with the YCoCg transform `R=Y+U-V+128, G=Y+V+128, B=Y-U-V+128` (least-squares error 0.05-0.08, max 2). The QP byte is header byte 5 (`+0x2d`). Re-encoding the decoded slot 3 reproduces it at **58.26 dB / max 3**; every other QP-byte candidate fails. `tew_page_encoder.encode_slot3` and `patch_vt_pages.rebuild_segments_record` implement it. This is not the open normal/spec encoder item (TEX-OI-37). [static, data; `docs/raincoat_import.md` s.2b, `docs/b7_encoder*.md`]

The decl is `lppalbedocharacterwithspec_wetblend` with `diffusemap pl0020_Coat_dry_C_NG`, `diffusemap2 pl0020_Coat_C_NG`, `bumpmap2`, `specularmap2`, `sparepowermap2`, `sparebumpmap2 pl0020_coat_detail_dt`, `rainwetcolorscale (0.9,0.8,0.7,10)`. The compiled HLSL blends slot 1 and slot 3 by the **global `clothingwetness.y`** parameter, and the specular x/z by `clothingwetness.x`; the slot-3 alpha is not used. The console command `changeWetness <target> <seconds>` sets it (registered, not run in game), and the engine runs `changewetness 0 0` on Game Shutdown. Chapter 1 has `i_rain_1..5` rain emitters; chapter 5 has none. [static; shaderbin2 HLSL + exe strings]

The Part B diagnostic tint (red dry, green wet) PASSED in game in chapter 1: both segments are visible and the wet blend responds. The real charcoal/teal art is installed (see below). [in-game, user-run]

### User-painted clothes sheet (2026-11-23)

The clothes are the user's painted `pl0020` sheet, 1254^2 upscaled to 1920 (Lanczos), composited over the stock sheet inside the whole `pl0020` clothes mask; near-black art (26,436 px: the two shoe pieces plus thin edge fringes) keeps stock, and the art is dilated 8 px past the island edges (273,616 px band) so coarse mips keep colour. Per-island coverage is 99.4-100 % except the shoe pieces, with zero texels sampling a neighbouring painted piece. The four painted gold button discs on the right waistcoat panel were inpainted with surrounding paisley (residual gold 0), so only the 3D buttons show. [data; repo `docs/raincoat_import.md` s.8, `CHECKPOINT_C3.md`]

The `pl0020` waistcoat is two front panels joined by shoulder straps and has **no back panel**; a coat-hidden back view shows the inner face of the front panels, which shares their UVs, so it cannot be olive without turning the front olive. The long coat covers the back in game. [data; island render `clothes_waistcoat_panels.png`]

### Combined profile, shas and state

`profiles/raincoat_real.example.json` ~~is the installed profile~~ → was the installed profile 2026-11-23 to 2026-11-24, superseded by C6 (below) (2026-11-24, review) (coat both segments, user clothes on ch1/modelviewer, clothes B7 tiles + damage C + leather tools on common, metal on ch5). Built and installed 2026-11-23; ~~the live atlases are~~ → the atlases it produced were:

| atlas | sha256 | size |
|---|---|---|
| common | `64558d322112197ff80e1859b2c05132f49a192e68b623ce9f453ac66b981cca` | 3,566,832,512 |
| an_emergency_call | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` | 199,809,088 |
| modelviewer | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` | 1,026,929,024 |
| Inner_Recesses | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` | 2,629,156,096 |

Self-test PASS (foreground; all four atlases restored from the reverse-delta backups). ~~The formal in-game wet/dry and clothes test is the user's current session; no defect is reported yet.~~ → Formal test: PASS 2026-11-24 (TEX-T53; TEX-OI-50 closed) (2026-11-24, review). [in-game, user-run; `selftest_user.log`]

`profiles/full_real.example.json` adds the user-painted face on the **common** atlas so the face work installs once with the raincoat. **C6 (2026-11-24): the user's 2026-11-20 painted sheet is the face on all three records, not only its hair/beard.** `pl0020_head_c_ng` (pl0017/pl0020) and `pl0011_face_c_ng` (pl0011; its own record, common 26880,17280) get the sheet clean; `pl0000_head_c_ng` (pl0000/pl0001/pl0018/pl0020) gets the sheet plus the game's grime as a per-channel multiplicative ratio `(pl0000 stock + 8) / (pl0020 stock + 8)` (`build_head_edit.py`: `GRIME_EPS = 8.0`, l.54, l.174; [code, checked 2026-11-24]); the history records write it as the plain `pl0000 stock / pl0020 stock` without the +8 term; other files link here for the form clamped 0.4-2.2 where the stock delta >1 (476,056 texels, mean 1.86, max 81). The stock teeth/tongue stay stock (141,698 px), protected by the UV coverage of the meshes that sample them (`pl0001 m_mouth2`, `pl0020 m_mouth1`, the `pl0020 m_mouth3` teeth charts), so the ear islands are not clipped; ears 45,910/45,973 px, nose island 15,513 px, outside coverage 545,163 px. Installer mask 3,141,237 px (`head_coverage_mask.png`). Alignment: every landmark within 11 px = 0.6 % of the 1920 sheet (0.006 UV); the mouth is painted 86 px wider and the lower lip 52 px fuller (art). The C6 build is common `d19957845a36...` 3,573,768,192 B (+25,828,160 vs stock), ch1/modelviewer/ch5 byte-identical to C5; in-game PASS 2026-11-24 (face, raincoat and the real-art accessories, TEX-T53/T55). The hair (`b86166a1...`) and beard (`7358d9ff...`) are plain `.bimage` payloads in the 21 packages, independent of the atlas; the beard was stacked on the hair with `--stack`, so one `patch_packages.py uninstall` restores both, and a second payload install on patched packages needs `--stack`. A new install must start from stock: `install_mod.py uninstall` first, then preflight, then the combined install. [data, in-game; repo `docs/raincoat_import.md` s.11, `docs/full_real_test_sheet.md`; TEX-T53/T54]

**Install procedure notes (distilled 2026-11-24, review).** When the live install is not stock, a stock reference is restored from the previous install's manifest backups into `stock_ref` (C4 build: restored from the C3 manifest backups) and the build/self-test runs with `--stock-dir stock_ref`, so the live install stays untouched. Order for a new profile: uninstall the previous profile (`install_mod.py uninstall`; hair/beard: `patch_packages.py uninstall`), preflight, install the atlas profile, then the package payloads; the first payload on original packages needs no `--stack`. Backups of the `raincoat_real` install: common full copy 3,547,940,032 B; reverse deltas ch1 3,839,564 B, modelviewer 4,383,419 B, ch5 2,651,311 B; peak 18,382,614,518 B (17.1 GiB). [data; [history/head_stage_2026-11-24.md](../history/head_stage_2026-11-24.md), [history/raincoat_2026-11-23.md](../history/raincoat_2026-11-23.md)]


## 1. Strategy

~~De-virtualising strategy (routes A and B below)~~ - superseded as a pixel route: the B1-B8f hangs were our `Z_FINISH` streams (B8c loads with `Z_SYNC_FLUSH`), and the magenta probe shows the decl maps are not sampled, so the material stays atlas-backed (TEX-T35). The table is kept as the record.

| route | what it changes | status |
|---|---|---|
| A. Loose override | `base\generated\textures\...\<name>.bimage` (internal name under `base\`) | ~~works only for names absent from every package (static fallback). Loose-first is off in this exe (productionMode 3).~~ → **with `loose_mode.py` enabled (v3 memory hook, 2026-11-26): a loose file wins even for packaged names** (blue hair, TEX-T56; hook is memory-only and reversible). Vanilla behaviour (no hook): the old sentence stands. |
| B. Package patch (decl) | `usevirtualmapping 1.000000` to `0.000000` in `pl00_clothes_c_ng.decl`, 21 packages | **load-only**: B1-B8f hung with our old `Z_FINISH` streams; B8c with `Z_SYNC_FLUSH` loads, but the decl maps are not sampled (magenta probe left the clothes unchanged; `findImageInMaterial` lists no normal stage for the decl image in ch5), so no pixel change (`experiments/texture_import_tests.md` TEX-T34, TEX-T35; `engine/resource_loading.md` s.9). **Closed 2026-11-22**: a bound `.vmtr` record overwrites `usevirtualmapping` with 1, the record-less case samples a stale atlas rect (row 13), and no compiled program samples the decl maps (TEX-T44). Consequence: B7 is the only pixel route; normal/spec mods need encoders for other atlas segments (TEX-OI-37) |
| C. VT atlas pages (B7) | re-encode segment 0 of every page in the material's rect in `common_vmtr.pages`; repack | ~~deferred; no per-material override exists~~ → **working route** (s.0): clothes proven in game 2026-11-19 (tinted); ~~face (348 pages) next~~ → face built, installed and PASS 2026-11-24 (C6, s.0f) |
| E. Package payload replacement | replace a shipped `.bimage` payload in the packages by insert-at-position (`formats/tangoresource.md` s.9) | ~~offline-proven on a copy; not yet in game; planned for hair and beard~~ → in-place replacement PASS in game (hair 2026-11-20, beard 2026-11-24; TEX-T33/T38/T54, `formats/tangoresource.md` s.9); insert-at-position (payload larger than its slot) offline only (2026-11-24, review) |
| D. Plain donor swap | replace a shipped plain `.bimage` (hair donor test) | run status not in the texture docs; console session belongs to another agent |

### 1.1 Why loose files cannot replace a packaged decl

- Resource open (`FUN_140084D90`): loose-first only if `resource_loadLooseFiles` is 1 and `productionMode <= 2`. The exe always takes the production branch, so `productionMode = 3`. [static; C0 addendum, checkpoint 2]
- Package lookup (`FUN_1400866D0`) searches slots 7 to 0 from the top; the first hit wins. The map package (slot 6) holds the clothes decl. [static]
- The loose fallback fires only if no package has the name (`Loose file missing from package: ...`). Textures with unshipped names therefore load loose; decls that are packaged do not. [static]
- Result: loose textures (fine) plus loose decl (ignored) gave unchanged clothes. [in-game, 2026-11-17]

### 1.2 Why all 21 packages

- The decl exists in 21 packages in 6 distinct payloads. The engine reads the decl after the map package is mounted, but a cached decl from an earlier chapter may be reused. Patching all 21 makes the result independent of chapter and cache. [static; package_patch.md s.1, s.2.4]
- Backup cost: 8,693,751,706 B (8.10 GiB), written by `install` before each replacement. [data]
- The patch changes only the decl text (2,405 B, same length). The recompressed stream is 75-79 bytes shorter, so it fits the old slot. Only the 4-byte `compSize` and the stream bytes change. [data; offline self-test]

### 1.3 Donor and target survey (condensed)

- Face (`pl0000_head_c_ng`): virtual-textured, rect `common` (28800, 24960, 1920^2). Also a long-coat rect and two DLC2 rects. No `.bimage` exists for face diffuse, normal or spec. [data]
- Plain head maps (spec `pl0000_head_s_ng` BC3, power `pl0000_head_p_ng` BC1, masks, eye, hair, beard, eyelash): all `.bimage`, 20-21 identical copies, one stamp per copy. [data]
- Hair donors (2048^2, 10 mips, BC3, same as `pl0010_hair_c_ng`): `pl1010_hair_c_ng` (blonde, mean RGB 63/44/30) and `pl9000_hair_c_ng` (close, mean 24/23/22). Magenta test file built with the target's header. [data; target_survey.md s.6]
- Head spec donors: `pl9000_head_s_ng`, `pl8410_face_s_ng` (BC3, 2048^2). Power donors: `pl9000_head_p_ng`, `pl8310_head_p_ng` (BC1, 2048^2). [data]
- Clothes material `pl00_clothes_c_ng`: rect `common` (26880, 26880, 3840^2). Shipped supporting maps: `pl0000_clothes_sss_mask_ng`, `pl00_clothes_m`, `pl0000_clothes_i_ng` (R8), `pl00_clothes_detail_dt_ng`. The six unshipped names are in no package. [data]

## 2. Built assets: clothes set

Source: user-supplied modded maps (diffuse 1254^2 RGBA opaque; normal 1024^2; metallic/roughness 512^2). Built into `dump\texture_import\clothes\loose\` and `...\tinted\`; index in `clothes\manifest.json`. [data; bimage_assets.md]

| file (internal name) | role | size | mips | codec | source plane / decision |
|---|---|---|---:|---|---|
| `pl0000_Clothes_C_NG` | diffuse | 2048^2 | 10 | BC1 | user diffuse, baked (below), 1254 -> 2048 Lanczos |
| `pl0000_Clothes_N_NG` | normal | 2048^2 | 10 | BC1 | original VT slot 2 (DXT5nm), plain RGB DirectX, 2048^2 |
| `pl0000_Clothes_S_NG` | specular | 2048^2 | 10 | BC1 | original VT slot 0 R (mean 14.86), grayscale |
| `pl0000_Clothes_P_ng` | power | 2048^2 | 10 | BC1 | original VT slot 0 G (mean 126.30), grayscale; assumed |
| `pl00_Clothes_N2` | normal (N2) | 2048^2 | 10 | BC1 | flat normal (128, 128, 255); low confidence |
| `pl00_Clothes_N3` | normal (N3) | 2048^2 | 10 | BC1 | flat normal (128, 128, 255); low confidence |

Header on all six: `textureType 0`, `b20 0`, `depth 0`, `numLevels 10`, `f21 10`, `f25 5`, `f29 0`, `stamp 0`. [data]

Decisions:

- **Diffuse bake.** Flat-colour materials on the edited GLB baked into the diffuse with 3 px dilation, glTF `baseColorFactor` converted linear to sRGB:
  - mat 14 "Antique gold woven fabric waistcoat back", sRGB (124, 103, 66), 222,018 px, baked.
  - mat 15 "Black fabric waistcoat trim", sRGB (18, 20, 22), 35,091 px, baked.
  - mat 13 "Original waistcoat buttons - brass", sRGB (184, 144, 82), 18,953 px, **not baked**: 18,108 of 18,953 mask px (95.54%) sit inside the trouser UV rectangle `(0.40, 0.53)-(0.62, 0.58)`.
  [data; bimage_assets.md s.2.2]
- **Normal.** The supplied normal was pixel-identical to the export (PSNR 99, MAE 0), so the VT plane was used instead. The VT normal against the export: PSNR 46.59 / MAE 0.55 at 1920^2, and 42.20 / MAE 0.94 at 3840^2. That fits an export made from mip 1. [data]
- **Metallic/roughness.** Ignored: clothes `metallicFactor = 0`. [data]
- **N2/N3.** The second plane set was not a distinct pair (slot 3 is the main normal with green inverted; correlations R 0.855, G -0.904, B 0.815). Both written flat. [data; assumption on intent]
- **Power.** Slot 0 G is the only other varying channel. Unverified (the original `powermap` is unshipped). [assumption]
- **Tinted set.** Same six files, diffuse shifted strongly to red; normal, spec, power, N2, N3 byte-identical to the normal set. Used to make a successful load visible in a screenshot. [data]

## 3. Install state and tests

- Loose clothes textures were installed in the real game folder via `tew_addfiles.py` (manifest `dump\texture_import\clothes\manifests\addfiles_20261117_140616.json`). ~~They are harmless and are needed by the next test.~~ → the atlas route does not use them; at B2 install time all six hashed to the tinted set (package_test_sheet.md s.0). Whether they are still in the game folder is not recorded after 2026-11-19. [in-game, 2026-11-17; decl_package_patch_prompt.md]
- `tew_addfiles.py` is not in `tew_texture_import/scripts/`. Its location is not recorded. [open item TEX-OI-09]
- ~~Package patch: offline verified, not yet recorded as installed. `patch_packages.py status` decides.~~ → installed 2026-11-19 for each decl variant (B1-B8f), uninstalled after each run; the manifest shows all 21 packages `uninstalled`. The 8.10 GiB package backup is in `<work>\package_backup\` (paths.md s.4a). TEX-OI-08 closed (2026-11-19, test_register.md). [in-game]

Test sheet (`docs/package_test_sheet.md`): outcomes as written there.

| observed | meaning (from the sheet) |
|---|---|
| red clothes (tinted set) | decl loaded with `usevirtualmapping 0`; loose maps used. Success. |
| modded waistcoat diffuse, no red (normal set) | success, non-tinted set |
| original outfit unchanged | patched copy not used, or cached decl; relaunch and reload the save; run `status` |
| black, flat grey or checker | decl loaded; image set or shader path wrong |

Results in game so far: see `experiments/texture_import_tests.md`. Summary:

| test | where | result |
|---|---|---|
| loose clothes maps + loose decl with `usevirtualmapping 0` | real install | clothes unchanged (negative, static-consistent) |
| package patch (B1-B8f, `usevirtualmapping 0`) | real install, 2026-11-19/20 | HANG with our old `Z_FINISH` streams; B8c with `Z_SYNC_FLUSH` loads, but the decl maps are not sampled (no pixel change; TEX-T35). Row 11 (B8c alone): clothes unchanged; row 13 (`.vmtr` rename `..._novt`): atlas-like wrong clothes (TEX-T36); route closed 2026-11-22 (TEX-T44) |
| atlas route B7, tinted | real install, 2026-11-19 | PASS: red clothes with the paisley pattern, normal load |
| atlas route B7, real mod | real install | ~~installed for testing; result not yet recorded~~ → PASS in game 2026-11-20 (TEX-T32) (2026-11-24, review) |
| hair donor swap, magenta test | sandbox, console | not in texture docs; not run (CON-13); hair blue/grey via payload replacement PASS (TEX-T33/T38/T54) (2026-11-24, review) |
| face edit | ~~none~~ → real install | ~~not attempted~~ → PASS in game 2026-11-24, C6 (TEX-T53) (2026-11-24, review) |

## 4. Environment constraints

- The sandbox copy (`<sandbox copy>`, 58.349 GB, verify changed 0 / missing 0) cannot be launched. Tests run in the real install, so every change must be reversible by exact restore. [data; checkpoint 2, decl_package_patch_prompt.md]
- Profile folders (Saves, config, registry, cache) are not part of this pipeline. Backup is the user's step. [data]
- Retail exe sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`, Epic 39,395,328 B. Both installs match. [data]

## 5. Decisions and assumptions (dated)

| date | decision | by / source |
|---|---|---|
| 2026-11-15 | native route: rebuild the game's own file, no runtime injectors | stage 1 prompt |
| 2026-11-15 | console first, Cheat Engine as fallback | stage 1 prompt |
| 2026-11-16 | `resource_loadLooseFiles` default 1 is the lookup to test | console reference |
| 2026-11-17 | VT verdict: face is virtual, so no plain loose face swap | checkpoint 1 |
| 2026-11-17 | ~~de-virtualise the clothes material instead of patching the VT atlas~~ → superseded 2026-11-19 (atlas route) | bimage_format prompt |
| 2026-11-19, corrected 2026-11-20 | atlas route (B7) chosen as the working route; non-virtual decl route ~~abandoned after 11 hangs~~ → load-only: the hangs were our `Z_FINISH` streams, and the decl maps are not sampled (TEX-T35) | user, on Claude's recommendation (DECISIONS.md) |
| 2026-11-19 | live installs are user-only; agents run dry runs and sandbox copies | user, on Claude's recommendation (DECISIONS.md) |
| 2026-11-19 | QP 100 for the replaced diffuse pages | agent, b7_encoder_e3.md s.2 |
| 2026-11-19 | real tiles from the lossless baked PNG, not from the BC1 `.bimage` | agent, b7_real.md s.1 |
| 2026-11-17 | sandbox not launchable: tests run in the real install with exact restore | decl_package_patch prompt |
| 2026-11-17 | patch all 21 packages, not only chapter 6 | package_patch.md s.2.4 |
| 2026-11-17 | the damage decl is not patched in this stage | package_patch.md s.8 item 5 |
| 2026-11-17 (stage 2) | box filter mips, no gamma; diffuse bytes kept as sRGB | bimage_format.md s.7 |

Assumptions:
- Power = slot 0 G. [assumption]
- N2/N3 are flat normals; no distinct second plane pair. [assumption]
- The 2048 BC1 diffuse keeps the modded colours under the engine's shader. [assumption; not yet seen in game]
- NPOT full chains (1920, 3840) are accepted by the loader. [assumption; untested]

## 6. Next steps

2026-11-19: the current list is in [STATUS.md](../STATUS.md) ("Next steps (texture)"). The list below is the 2026-11-17 plan, superseded.

1. ~~Confirm the package patch state with `patch_packages.py status` (dry run, then install if not already done), following `docs/package_test_sheet.md`.~~
2. ~~Launch from the main menu with a save where Sebastian wears the clothes; screenshot; `qconsole.log` search for `Loose file missing from package` and `pl0000_Clothes`.~~
3. ~~If red clothes appear: record the result; then decide whether to patch the damage decl (`pl00_clothes_damage_c_ng`, 15 packages, same six names).~~
4. ~~Hot reload is untested. Not needed for the first result.~~
5. ~~Face: choose between a whole-atlas VT replacement and a second, face-specific de-virtualisation. Needs the 348-record analysis first. Deferred.~~
6. ~~Clean-up: `patch_packages.py uninstall` restores the originals; loose files need manual removal (no delete tool in this pipeline).~~

→ 2026-11-19, corrected 2026-11-20: items 1-3 done (decl route hung with the old `Z_FINISH` streams; B8c loads with `Z_SYNC_FLUSH` but is load-only, TEX-T19 to T35), item 4 still untested, item 5 replaced by the atlas route on the face rect, item 6: `uninstall` was run after every variant.

## 7. Load validation rules (package_patch.md s.4)

Static reading of `PackedResourceFile` (`FUN_140087F80`) and the open wrapper [static]:

- Magic must be `0x2394abcd`; otherwise the loader aborts with `resourceFileMagic != RESOURCE_FILE_MAGIC`.
- After inflate, `FUN_1400866D0` requires the produced byte count to equal `uncompSize`; a mismatch aborts that load.
- Our reader's table scan requires `compSize != 0` and `compSize <= uncompSize`; the engine trusts the table itself.
- No file checksum, per-entry hash or signature. The payload region is never checksummed, so a patched entry needs correct sizes and offsets, not a hash.
- The Epic launcher/EOS layer is outside this reader; no integrity check was observed there, which is an assumption, not a verified fact.

## Sources

- `$CC/tew_texture_import/README.md`, `docs/bimage_format.md`, `docs/bimage_assets.md`, `docs/package_patch.md`, `docs/package_test_sheet.md`, `docs/target_survey.md`
- Commits in `$CC/tew_texture_import`: 482124d (stage 1), 3da46e0 and f02baef (checkpoint 2), 1f2e02f (C0 addendum), 7b4a397 (stage 2), 23c0be7 (stage 3)
- `$KB/history/claude_project/texture_import_checkpoint1.md`, `texture_import_checkpoint2.md`, `texture_import_checkpoint2_addendum.md`, `texture_import_bimage_checkpoint1.md`, `texture_import_bimage_checkpoint2.md`, `texture_import_stage1_agent_prompt.md`, `texture_import_bimage_format_prompt.md`, `texture_import_decl_package_patch_prompt.md`
- Console-tool results (`console_tools_check.md`, `console_session_1.md`) are owned by another agent and only cited here where the loader decision depends on them.
