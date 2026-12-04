# Applying new hair and clothes images (2026-11-20)

Status: **PASS in game (2026-11-20)**. The new grey hair and the new teal/gold
waistcoat with dark trousers are visible on Sebastian in chapter 5. The hair
payload is installed in the 21 packages; the new clothes atlas is installed
(`73970755...`, +6,205,760 B; original backup `b24681fc...`).

Two independent changes:

- **Hair** is a plain `.bimage` (`pl0010_hair_c_ng`); replace its payload in the
  packages.
- **Clothes** is virtual-textured; rebuild the B7 atlas tiles from the new
  diffuse and install the atlas.

Sources (copied into the work folder):

| part | source | size |
|---|---|---|
| hair | `bimage/modded_src/sebastian_hair_2026-11-20.png` | 1254 x 1254 RGBA |
| clothes | `bimage/modded_src/sebastian_clothing_2026-11-20.png` | 1254 x 1254 RGB |

The clothes sheet has the same UV layout as the previous
`sebastian_clothing.png` (same panels: waistcoat, pants, cuffs), so the B7 rect
mapping is unchanged.

## 1. Hair payload

Built with `scripts/make_hair_from_image.py`:

```text
dump/texture_import/hair_new/pl0010_hair_c_ng_new.bimage   5,592,646 B
sha256 b86166a1dbd36b72...
```

Policy: R/G/B from the new image, **alpha from the shipped hair** (the cutout
stays the game's), 10 BC3 mips, shipped header and record table, alpha blocks
copied so the decoded alpha is bit-exact. Preview:
`hair_new/pl0010_hair_c_ng_new_on_black.png`.

Checks: 4 distinct package copies, self-test 8/8, in-place
`comp 2,905,132 -> 2,799,786`, file +0; dry run 21 packages, nothing written.

Install (user-run):

```text
cd tew_texture_import
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\hair_new\pl0010_hair_c_ng_new.bimage"
```

Uninstall: `patch_packages.py uninstall --game-root <GAME_ROOT>`.

If the hair shading looks wrong, rebuild with `--preserve-flow` (keeps the
shipped green channel). The preview of that variant is magenta because the
shipped green is a flow map, not the hair colour; the default uses the new
green.

## 1b. Hair alpha: why it looked heavy, and the fine variant

The first hair payload used the **shipped alpha** (the game's cutout); the new
image's own alpha was ignored. In game the hair therefore looked heavier than
the Blender render.

The hair material uses an alpha test (`clipthreshold 0.9`), so a soft alpha
would be clipped. The fine variant uses the new image's alpha, **binarized per
mip** at 0.35: alpha >= 89 becomes 255, the rest 0. The 0.9 test then keeps the
fine strands and drops the gaps.

```text
dump/texture_import/hair_fine/pl0010_hair_c_ng_new.bimage   5,592,646 B
sha256 fa596020ab817486...
```

Preview: `hair_fine/pl0010_hair_c_ng_new_on_black.png` (wispier edges than
`hair_new/...`). Checks: self-test 2/2 on one distinct copy (the 21 packages now
hold the same payload), dry run 21 packages, in-place `comp 2,799,786 ->
1,848,468`, file +0.

Install on top of the current hair payload:

```text
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "...\hair_fine\pl0010_hair_c_ng_new.bimage" --stack
```

Tune with `--alpha-threshold` (0.25 is wispier/sparser, 0.5 heavier). The alpha
test is hard, so edges are crisper than Blender's soft alpha; the hair mesh
cards and the shipped normal/spec maps are unchanged, which also affects how
heavy the hair reads.

A 0.25 build is also ready:

```text
dump/texture_import/hair_fine_025/pl0010_hair_c_ng_new.bimage
sha256 fd7092ef...; dry run 21 packages in-place, comp 1,848,468 -> 1,846,121
```

Use the full output path; the literal `...` is not expanded by PowerShell:

```text
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\hair_fine_025\pl0010_hair_c_ng_new.bimage" --stack
```

## 1c. Head texture (2026-11-20)

The head is virtual-textured: `pl0000_head_c_ng`, common rect
`28800,24960,1920,1920`. The scalp/hairline colour lives in this diffuse, so it
is the right place to fix the "heavy" hair.

Source: `bimage/modded_src/sebastian_head_2026-11-20.png` (1254^2; the same
layout as the 1920^2 extracted head: face, hairline, grey beard, ears, teeth).

```text
.venv\Scripts\python scripts\make_b7_tiles.py ^
  --source "...\bimage\modded_src\sebastian_head_2026-11-20.png" ^
  --atlas "<GAME_ROOT>\virtualtextures\common_vmtr.pages.b7.bak" ^
  --rect 28800,24960,1920,1920 ^
  --out "...\dump\texture_import\vt_head\tiles" --qp 100
```

| item | value |
|---|---|
| pages | 343 (0 skipped) |
| segment bytes | 3,343,327 |
| atlas growth | +2,380,160 B |
| time | 45.1 s |

The head and clothes share exactly one record, the mip 6 (3,3) coarse page.
`patch_vt_pages.py` now has `--allow-overlap`; it skips the later pair's tile
for that record, so the clothes tile wins at the lowest mip (the head's mip 0-5
pages are the new image). The effect is only at the farthest mip.

Combined sandbox repack (clothes + head, from the original backup):

```text
patch_vt_pages.py --atlas ...\vt_both\common_vmtr.pages ^
  --manifest ...\vt_both\manifest.json install ^
  --pair "26880,26880,3840,3840=...\vt_new\tiles" ^
  --pair "28800,24960,1920,1920=...\vt_head\tiles" ^
  --qp 100 --sandbox --allow-overlap
```

| item | value |
|---|---|
| replaced records | 1,692 (1 clothes + 1 head skipped) |
| new size | 3,556,518,656 B (+8,578,624) |
| sha256 | `67a1f57f8fb25fe2...` |
| sample decode | (0,224,224) and (6,3,3) slot 1 replaced, other slots identical |

Game install (the current clothes-only atlas must be uninstalled first):

```text
.venv\Scripts\python scripts\patch_vt_pages.py uninstall

.venv\Scripts\python scripts\patch_vt_pages.py install --pair "26880,26880,3840,3840=<COMMAND_CONSOLE>\dump\texture_import\vt_new\tiles" --pair "28800,24960,1920,1920=<COMMAND_CONSOLE>\dump\texture_import\vt_head\tiles" --qp 100 --allow-overlap
```

The head image includes the grey beard; the beard mesh has its own plain
`.bimage` (`pl0010_beard_c_ng`), so if the in-game beard stays brown it needs a
separate payload edit.

## 1d. Shoes and accessories (2026-11-21 inventory)

Sebastian's shoes are **not** in the clothes rect. `pl0000_tools_c_ng` is the
leather sheet: belt, holster, shoulder harness, pouches and both boots (with
soles). The clothes sheet has no footwear, so the boots and the leather gear
stayed original after the clothes edit.

| material | route | rect (ch5 = Inner_Recesses if per chapter) | pages | state |
|---|---|---|---|---|
| `pl0000_tools_c_ng` | virtual, common | `23040,26880,1920,1920` | 343 | original (shoes + harness) |
| `pl0000_tools_metal_c_ng` | virtual, per chapter | ch5 `15360,10080`; a different rect in each of 23 atlases | 46 | original (police badge, buckles, clasps) |
| `pl00_leg_rope_c_ng` | virtual, per chapter | `16320,9600,960,480` | 46 | **not Sebastian's** (pl0006 `m_leg_rope_rp`; corrected 2026-11-22, `docs/accessories_survey.md`) |
| `pl0000_damage_c_ng` | virtual, common | `26880,24960,1920,1920` | 343 | original (blood/damage) |
| `hand_c_ng` | virtual, common | `28800,23040,1920,1920` | 343 | original (hands) |
| `pl00_eye_c_ng` | virtual, common | `27840,24000,960,960` | 88 | original (eye colour) |
| `pl0010_beard_c_ng` | plain bimage | 2048^2 BC3, 10 mips | - | original |
| `pl0010_hair_n_ng`, `pl0010_hair_s_ng` | plain bimage | 2048^2 | - | original (normal/spec) |

Every rect above is read-only here; nothing was installed. Previews:
`survey/tools_mip0/slot1_diffuse.png` (1920^2 boots/harness),
`survey/tools_metal/slot1_diffuse.png` (960x480 badge),
`survey/leg_rope/slot1_diffuse.png` (960x480 rope), and the ch5 copies under
`survey/ch5_tools_metal/` and `survey/ch5_leg_rope/` (identical images).

> **Correction (2026-11-22).** `pl00_leg_rope_c_ng` is not Sebastian's: it is
> pl0006's (`m_leg_rope_rp`). The full accessory survey (submeshes, all 23
> per-chapter metal rects, sharing, island maps) is in
> `docs/accessories_survey.md`; regenerate it with
> `scripts/survey_accessories.py`.

The clothes sheet already paints a rope, but it lands in the clothes rect; the leg
rope is a separate per-chapter material on pl0006, so it does not change.

Extract an original rect to edit (writes PNGs only, never the atlas):

```text
.venv\Scripts\python scripts\vt_rect_planes.py --atlas common ^
  --rect 23040,26880,1920,1920 --mip 0 ^
  --out "...\dump\texture_import\survey\tools_mip0" --quiet
```

`slot1_diffuse.png` is the rect at full size; edit that, then build tiles the
same way as the head:

```text
.venv\Scripts\python scripts\make_b7_tiles.py ^
  --source "...\bimage\modded_src\sebastian_tools_2026-11-21.png" ^
  --atlas "<GAME_ROOT>\virtualtextures\common_vmtr.pages.b7.bak" ^
  --rect 23040,26880,1920,1920 ^
  --out "...\dump\texture_import\vt_tools\tiles" --qp 100
```

Then add it as a third `--pair` in the one combined install (clothes + head +
tools). All three share the mip 6 `(3,3)` page, so `--allow-overlap` is
required: 1,350 + 343 + 343 = 2,036 candidate pages, 2 skipped, 2,034 replaced.
`head` and `tools` do not share any other page.

Per-chapter rects (`tools_metal`, `leg_rope`) have a different rect in every
atlas (23 and 14 atlases). `patch_vt_pages.py` currently refuses any atlas but
`virtualtextures\common_vmtr.pages` (the `cmd_install` path check), so covering
them needs that check relaxed to `virtualtextures\*_vmtr.pages` under the
allowed root and one `--manifest` per atlas. `make_b7_tiles.py --rect` already
accepts the small rects, and `vt_rect_planes.py --atlas <chapter>` decodes them.

## 1e. Hair rebuild: R/B from the restored image (2026-11-21)

Rebuilt from the 2048^2 image that already carries the game flow and alpha:

```text
.venv\Scripts\python scripts\make_hair_from_image.py ^
  --image "C:\Users\<user>\Downloads\sebastian_hair_game_flow_alpha_restored_2048.png" ^
  --alpha shipped --preserve-flow ^
  --out "...\dump\texture_import\hair_fine"
```

| item | value |
|---|---|
| payload | `hair_fine/pl0010_hair_c_ng_new.bimage`, 5,592,646 B |
| sha256 | `6af5458cbe872416...` |
| policy | R/B new; green and alpha copied from `inner_recesses` **as installed at build time** |
| source | `source_sha256 fa596020...` (the 0.35-binarized fine build), not the pristine game file |
| decoded alpha | 100% hard, 54.0% coverage; pristine is 73.3% hard, 59.0% coverage |
| colour | PSNR 31.05 dB, green MAE 3.20 |

**`--alpha shipped` / `--preserve-flow` mean "the payload currently in
`base/<package>.tangoresource`", not the untouched game asset.** This build was
made while the earlier 0.35-binarized fine payload was installed, so the
"shipped" cutout and green flow it kept are that mod's, not the game's (the
decoded alpha is fully binarized and the green is the art's, which is why the
result is grey rather than the magenta the flow-preserved preview predicts). To
use the true game cutout/flow, uninstall first (`patch_packages.py uninstall`)
or read the package from `dump/texture_import/package_backup/`.

This build replaced the earlier 0.35-binarized `hair_fine` payload
(`fa596020...`, in-place `2,799,786 -> 1,848,468`) that was installed on
2026-11-20.

Checks and install: self-test 1 distinct copy, automatic and forced-insert both
pass; dry run 21 packages; every package took `insert`, `comp 1,848,468 ->
2,034,985`, file +186,517 B (+3,916,857 B in total), stacked on the previous
payload so the one original backup is reused.

```text
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\hair_fine\pl0010_hair_c_ng_new.bimage" --stack
```

`--stack` is required here: the packages already hold a different payload, and
the tool refuses (and suggests `--stack`) otherwise. This build was replaced the
same day by the pristine-reference colour build (`b86166a1...`, s.1f).

## 1f. Hair channels: what each flag really does (2026-11-21)

`pl0010_hair_c_ng` is one BC3 RGBA texture used three ways: R/B are albedo, G
is albedo **and** the flow map (the decl uses `flowmap _green`), A is the cutout
for the 0.9 alpha test. G cannot be both, so `--preserve-flow` is a trade, not
a quality setting.

| payload | flags | decoded RGB (cutout) | alpha | sha256 |
|---|---|---|---|---|
| pristine original | - | 35 / 29 / 27 | 73.3% hard, 59.0% coverage | `a8c34feb...` |
| colour | `--alpha shipped` | 101 / 95 / 90 | pristine | `b86166a1...` |
| flow | `--alpha shipped --preserve-flow` | 100 / 28 / 90 (magenta) | pristine | `915a3884...` |
| binarized fine | `--alpha binarize --alpha-threshold 0.35` | art colour | 100% hard, 54.0% coverage | - |

Choosing:

* colour change, same silhouette -> `--alpha shipped` and let G come from the
  art (no `--preserve-flow`). This is the only hair build with an in-game PASS.
* new silhouette -> `--alpha binarize --alpha-threshold 0.35` (0.25 is
  sparser, 0.5 heavier). `--alpha new` is mostly clipped away by the 0.9 test.
* `--preserve-flow` keeps the shading direction but replaces the art's G with
  the flow values (mean 29 against 95 for the art), so the colour reads
  magenta; use it only when the highlight direction matters more than the tint.

`--source` (added with this section) selects the package the "shipped" G and A
are read from. Without it they come from the package as currently installed;
`--source .../package_backup/inner_recesses.tangoresource` reads the pristine
copy. Rebuilding the colour recipe from the backup reproduces `b86166a1...`
exactly, and the tool warns when the live package is patched.

Payloads built this way: `dump/texture_import/hair_pristine_colour/` (grey,
pristine cutout, `b86166a1...`) and `dump/texture_import/hair_pristine_flow/`
(flow-preserved, magenta, `915a3884...`). `hair_pristine_colour` is the one
installed (stacked, `2,034,985 -> 2,799,786`, +764,801 B per package,
+16,060,821 B total; the sampled packages decode to `b86166a1...` with alpha
bit-identical to the pristine payload). `hair_pristine_flow` is not installed.

## 1g. Beard (2026-11-21)

`pl0010_beard_c_ng` is a plain `.bimage`: 2048^2 BC3, 10 mips, comp
1,146,698. Its decl maps the **same** image to `transmap` and
`sparespecularmap`, so the beard colour is also its spec map. The green channel
is colour, not flow (corr(G, L) 0.992 over the alpha>200 texels), so
`--preserve-flow` is wrong for the beard.

`make_hair_from_image.py` now takes the resource and its size/mip count from the
package, so the same builder does the beard: `--beard` (or `--resource <path>`),
with `--alpha shipped` keeping the beard cutout bit-exact.

Extract the shipped sheet, then recolour:

```text
.venv\Scripts\python scripts\bimage_source.py extract ^
  --resource generated/textures/characters/pl/pl0010/model/texture/pl0010_beard_c_ng.bimage ^
  --source "...\package_backup\inner_recesses.tangoresource" ^
  --out "...\dump\texture_import\beard_orig"

.venv\Scripts\python scripts\bimage_source.py grey ^
  --image "...\beard_orig\pl0010_beard_c_ng_color.png" ^
  --out "...\bimage\modded_src\sebastian_beard_2026-11-21.png" ^
  --target 118 --contrast 1.7
```

`grey` maps `L' = (L - median) * contrast + target` over the alpha>200 texels.
The shipped beard has median L 47 and little internal contrast, so the result is
L 108..153: a flat mid grey. Paint the PNG for more variation; the shape comes
from the alpha, which this keeps.

```text
.venv\Scripts\python scripts\make_hair_from_image.py --beard ^
  --image "...\sebastian_beard_2026-11-21.png" --alpha shipped ^
  --source "...\package_backup\inner_recesses.tangoresource" ^
  --out "...\dump\texture_import\beard_new"
```

| item | value |
|---|---|
| payload | `beard_new/pl0010_beard_c_ng_new.bimage`, 5,592,646 B |
| sha256 | `7358d9ffa22d3080...` |
| alpha | bit-exact at every mip |
| self-test | 4 distinct copies, in-place `comp 1,146,698 -> 672,125`, file +0 |
| dry run | 21 packages, all in-place |

Install (first beard payload, so no `--stack`):

```text
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_beard_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\beard_new\pl0010_beard_c_ng_new.bimage"
```

Uninstall with `patch_packages.py uninstall --game-root ...` restores both the
hair and the beard from `package_backup`.

## 2. Clothes tiles / atlas

`--atlas` above is the border source and is only read. The uninstall removes
`common_vmtr.pages.b7.bak`, so once the game is back to stock (2026-11-21)
pass the live stock atlas instead:

```text
--atlas "<GAME_ROOT>\\virtualtextures\\common_vmtr.pages"
```

The install then creates its own `.b7.bak` from that stock file.


Built with:

```text
.venv\Scripts\python scripts\make_b7_tiles.py ^
  --source "...\bimage\modded_src\sebastian_clothing_2026-11-20.png" ^
  --atlas "<GAME_ROOT>\virtualtextures\common_vmtr.pages.b7.bak" ^
  --out "...\dump\texture_import\vt_new\tiles" --qp 100
```

The `--atlas` is the **original** backup, so the page borders come from the
unmodded atlas.

| item | value |
|---|---|
| output | `dump/texture_import/vt_new/tiles` |
| pages | 1,350 encoded, 16 skipped (no diffuse segment) |
| segment bytes | 9,905,723 |
| atlas growth | +6,205,760 B |
| time | 584.9 s |

Sandbox repack (copy of the original backup) and verification:

```text
patch_vt_pages.py --atlas ...\vt_new\common_vmtr.pages ^
  --manifest ...\vt_new\manifest.json install --tiles ...\vt_new\tiles --qp 100 --sandbox

verify_b7_atlas.py --original "...\common_vmtr.pages.b7.bak" ^
  --patched "...\vt_new\common_vmtr.pages" ^
  --source "...\bimage\modded_src\sebastian_clothing_2026-11-20.png"
```

| check | result |
|---|---|
| records / links | 242,414; all child links/sizes valid |
| pages | 1,350 replaced; 16 no-diffuse whole decode equal |
| slot 1 | mean 53.42 dB, max diff 29 |
| slots 0/2/3/4/5 | byte-identical on all 1,350 pages |
| unrelated | 20 records decode identically |
| new atlas | sha256 `739707550cfe3726...`, 3,554,145,792 B (+6,205,760) |

The verifier needs `--original` when the game atlas is already modded; without
it, it compared against the old mod and faulted.

Install (the current B7 real atlas must be uninstalled first):

```text
.venv\Scripts\python scripts\patch_vt_pages.py uninstall

.venv\Scripts\python scripts\patch_vt_pages.py install --tiles "<COMMAND_CONSOLE>\dump\texture_import\vt_new\tiles" --qp 100
```

The install backs up the restored original and writes the new atlas. Uninstall
returns the original (`b24681fc...`).

## 3. Order

The two changes are independent: the hair patch edits the 21 packages; the
clothes patch edits `virtualtextures\common_vmtr.pages`. Either order works.
Both are reversible.

## 4. What to check in game

- Hair: the new grey/brown colour, with the game's hair shape (shipped alpha).
  If the cutout or flow looks wrong, the source alpha/flow policy is the first
  thing to change.
- Clothes: the new teal/gold waistcoat and black trousers on Sebastian; the
  source is 1254 x 1254 upscaled to the 3840 rect, so expect a soft/stylised
  look. The UV layout matches the previous sheet.
