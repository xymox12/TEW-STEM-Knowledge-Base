# Hair `.bimage` package patch: `pl0010_hair_c_ng`

Status: **verified in game**.  The pixel-identical control and the R/B blue
payload (green/flow preserved) both loaded after the `Z_SYNC_FLUSH` fix.  The
patch was then uninstalled; `patch_packages.py status` shows all 21 packages
`original` and `patch_vt_pages.py status` shows the atlas not installed.

## 1. Packages containing the hair maps

`generated/textures/characters/pl/pl0010/model/texture/`:

* `pl0010_hair_c_ng.bimage` (colour / `transmap`), BC3 2048^2, 10 mips
* `pl0010_hair_n_ng.bimage` (normal / spare bump), BC3 2048^2, 10 mips
* `pl0010_hair_s_ng.bimage` (specular / spare specular), BC1 2048^2, 10 mips

All **21** chapter `.tangoresource` packages contain all three maps.  No
`p1`, `common`, `init`, title, or `modelviewer_dlc1` `.tangoresource` contains
them (the `bimages.json` index has exactly these 21 copies).  The copies are
**not all identical**; there are four groups, identical within each group:

| group | packages | c comp/uncomp, sha16 | n comp/uncomp, sha16 | s comp/uncomp, sha16 |
|---|---|---|---|---|
| A base (14) | a_planted_seed_will_grow, an_emergency_call, an_evil_within, casualties, claws_of_the_horde, inner_recesses, losing_grip_on_ourselves, remnants, reunion, the_craftsmans_tools, the_cruelest_intentions, the_keeper, the_ride, ulterior_motives | 2,905,132 / 5,592,646 `a8c34feba351a660` | 2,151,954 / 5,592,646 `271ffb34ef7436d0` | 1,453,178 / 2,796,446 `5e7c63f88d0d3964` |
| B DLC1 (2) | dlc1_chapter1, dlc1_chapter2 | 2,905,132 / 5,592,646 `55b3936e0f6577f4` | 2,151,955 / 5,592,646 `91e94674e0814d3b` | 1,453,178 / 2,796,446 `c5918ad74e62a110` |
| C DLC2 (3) | dlc2_chapter3, dlc2_chapter4, modelviewer_dlc2 | 2,905,132 / 5,592,646 `107b7786152a9d4d` | 2,151,955 / 5,592,646 `2c440ea07bcab244` | 1,453,179 / 2,796,446 `c2a1c5dcd63798d6` |
| D box/viewer (2) | dlc_box_stage_0_main, modelviewer | 2,905,132 / 5,592,646 `aaca754cb49dac46` | 2,151,954 / 5,592,646 `2c890386899863b6` | 1,453,178 / 2,796,446 `2f39f22609e1cd86` |

Compressed sizes are the package entry `compSize`; uncompressed is the whole
`.bimage`.  The colour payloads have the same compressed size but four different
pixel contents; only the header `stamp` differs between some groups (base
1,415,319,343; DLC1 1,422,053,733; DLC2 1,425,074,510; box 1,406,683,395).

### Which copy wins

The loader's package array is searched from the highest occupied slot down:
**7 p1, 6 map, 5 common, 4/3 map `.streamed`, 2/1 common `.streamed`, 0 init**.
`p1` and `common` have no hair entry, and the map `.streamed` slots are lower
than 6, so for each of the 21 chapters the chapter's **own package (slot 6)** is
the winning copy.  Group A for the 14 base chapters, B for `dlc1_chapter1/2`, C
for `dlc2_chapter3/4` and `modelviewer_dlc2`, D for `dlc_box_stage_0_main` and
`modelviewer`.

## 2. Other materials using these maps

A full scan of all 32,576 material decls found:

* `pl0010_hair_c_ng.decl` (one per package): `transmap` = colour,
  `sparebumpmap` = normal, `sparespecularmap` = specular.
* `pl0010_eyelash_ghost_c_ng.decl` (dlc2_chapter3/4): `sparebumpmap` = the
  hair normal.
* `pl0210_hair_c_ng.decl` (modelviewer_dlc2): `sparebumpmap` = the hair normal,
  `sparespecularmap` = the hair specular.

The **colour** map is used only by the hair material.  The normal/specular are
also borrowed by the DLC2 ghost eyelash and the `pl0210` hair material as spare
maps; they are not patched.

## 3. Blue test payload

Built by `scripts/make_hair_test.py` from the base-group copy
(`inner_recesses#7364`, sha `a8c34feba351a660...`):

* top mip decoded to RGBA; tint `R=0.20R`, `G=0.35G+20`, `B=140+0.60B`;
  alpha unchanged;
* 10 BC3 mips (2048..4) encoded with `bimage_writer`; each 16-byte BC3 block's
  first 8 bytes (alpha endpoints/indices) are copied from the original, so the
  decoded alpha is bit-exact;
* header `0x00..0x2d` copied byte-for-byte (stamp 1,415,319,343, version 9,
  format 11, filter 5, repeat 0, 10 mips, 2048x2048) and the original record
  table dimensions/sizes reused.

Result: `dump/texture_import/hair_test/pl0010_hair_c_ng_blue.bimage`,
5,592,646 bytes, sha256
`b608450af53b307bdf48b9cc1d2a43ea7d35ca5ff2fe43d3a0d4c8218b62fcf0`.

Round trip: colour **39.95 dB**, MAE 1.79; alpha **exact on the top mip and
every mip**, MAE 0.000.  Raw deflate compresses it to **2,418,797** bytes, so
it fits the shipped 2,905,132-byte slot (in-place, -486,335 bytes).

## 4. Patcher extension

`scripts/patch_packages.py` now has a payload mode:

```text
install --replace-bimage <resource> --payload <file>
status
uninstall
self-test --replace-bimage <resource> --payload <file>
```

`PackageView` computes the entry-table offset from the string-pool layout
instead of the old gap heuristic, so a large in-place gap is accepted.  The
rewrite chooses:

* **in-place** when `new_comp <= old_comp`: write at the old offset, update
  `compSize`/`uncompSize`, leave the old tail as an ignored gap;
* **insert-at-position** otherwise: write the new payload, shift every later
  byte, update `dataDirOffset`, add the delta to every later entry offset, and
  update the entry sizes.  The entry table stays sorted and contiguous at the
  patch point.

`verify_replaced_patch` checks the new payload, every other stored payload byte
before/after the insertion, every other table record (name index, sizes, shifted
offset), and the directory prefix/suffix.  Backups, the manifest, `status` and
`uninstall` use the existing machinery; uninstall restores the backup and
checks the original sha256.

### Self-test on copies

`self-test` copied one package per distinct original payload (4 groups) and
patched each copy two ways:

| package | automatic | forced insert |
|---|---|---|
| dlc2_chapter3 | in-place, comp -> 2,418,797, file +0 | insert, comp -> 3,119,332, file +214,200 |
| dlc1_chapter1 | in-place, comp -> 2,418,797, file +0 | insert, comp -> 3,119,324, file +214,192 |
| a_planted_seed_will_grow | in-place, comp -> 2,418,797, file +0 | insert, comp -> 3,119,321, file +214,189 |
| dlc_box_stage_0_main | in-place, comp -> 2,418,797, file +0 | insert, comp -> 3,119,331, file +214,199 |

Every case reports `other entries identical`; the forced insert uses a payload
with 700 KB of trailing bytes specifically to exceed the old slot.  The entry
table and the stored payload bytes of every other entry were compared, and a
spread of entries was also decompressed and compared (the small test package
has 1,791 entries).

A throwaway game-root test (copy of `modelviewer_dlc2.tangoresource` plus the
exe, allow-list and backup dir pointed at the copy) ran install -> status ->
uninstall:

```text
modelviewer_dlc2  patched  entry 1464  variant payload  backup ok
modelviewer_dlc2  restored (sha 8df900024cee67af...)
byte-exact restore: True
modelviewer_dlc2  original  entry 1464  variant payload  backup ok
```

The existing B1 decl self-test still passes after the parser change (6 copies,
714-723 bytes changed, all inside the patch, other entries identical).

## 5. Dry run against the game root

```text
python scripts\patch_packages.py install --game-root <GAME_ROOT> ^
  --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage ^
  --payload ...\dump\texture_import\hair_test\pl0010_hair_c_ng_blue.bimage --dry-run
```

It found **21 packages**, all **in-place**, `comp 2,905,132 -> 2,418,797`,
`file +0`, backup **8.10 GB**, and printed `DRY RUN: nothing written`.  The
real game packages were not changed (`status` shows all 21 `original`).

## 6. Commands (the user runs the real install)

```text
python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\hair_test\pl0010_hair_c_ng_blue.bimage"
python scripts\patch_packages.py status --game-root <GAME_ROOT>
python scripts\patch_packages.py uninstall --game-root <GAME_ROOT>
```

The install backs up each package under
`dump/texture_import/package_backup/`, writes
`package_backup/manifest.json`, and patches the 21 entries in place.  Uninstall
restores the backups and verifies the original hashes.  The existing B8
manifest rows are `uninstalled` and are not affected; the install replaces the
row for each package it patches.

### Caveat on the test content

The blue payload is the **base-game** copy (group A) for all 21 packages.  The
DLC1/DLC2/box groups have different pixel content and stamps; the test replaces
them with the base blue hair (alpha mask and blue tint intact).  If the goal is
to preserve each group's own hair shape and alpha while only tinting blue, build
four payloads from the four source groups and patch each package with its own;
the current CLI takes one payload.  Say the word and I can extend it to a
package-to-payload map.

## 7. Follow-up: the first in-game run froze

The full blue payload (section 3) was installed and the game froze on the load
screen.  Uninstall restored all 21 packages; `patch_vt_pages.py status` then
showed the atlas not installed and `patch_packages.py status` showed all 21
packages `original`.  The B7 atlas was therefore not active during the failed
run; the hair package patch is the change to explain.

The package reader is offset/`compSize`-based (`FUN_1400866d0` blocking,
`FUN_14008b290` background); it does not walk payloads sequentially, so the
in-place gap is not a plausible cause.  The bimage header/records are copied
from the original and the loader does not compare the stamp.  The hair decl
uses `flowmap _green`, so the full tint also changed the green/flow channel.

Two follow-up payloads are prepared:

* `pl0010_hair_c_ng_original.bimage` - the original bimage bytes, recompressed
  with our deflate (2,681,452 B, in-place).  **Control**: if this loads, the
  package patch/stream is sound and the blue content is the problem; if it
  freezes, the package write/decompression path is.
* `pl0010_hair_c_ng_blue_rb.bimage` - blue tint with the green/flow channel
  preserved (`R=0.20R`, `G=unchanged`, `B=140+0.60B`), 40.15 dB / MAE 1.61 vs
  its tinted source, alpha exact; 2,593,204 B, in-place.

```text
# control, pixel-identical original
python scripts\\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload ...\\dump\\texture_import\\hair_test\\pl0010_hair_c_ng_original.bimage
python scripts\\patch_packages.py uninstall --game-root <GAME_ROOT>

# blue with flow preserved
python scripts\\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload ...\\dump\\texture_import\\hair_test\\pl0010_hair_c_ng_blue_rb.bimage
```

The dry run of the R/B payload is 21 packages, all in-place,
`2,905,132 -> 2,593,204`, file +0, backup 8.10 GB, nothing written.

## 8. Root cause: package streams must end with Z_SYNC_FLUSH

The pixel-identical control (`pl0010_hair_c_ng_original.bimage`) was installed
in-place and the game froze again; padding it to the old `compSize` also froze.
The padded control leaves only the compressed stream bytes different from the
shipped package, so the problem is the stream, not the content or the layout.

The shipped package streams end with `...0000ffff`, a **Z_SYNC_FLUSH** empty
stored block, not Z_FINISH.  The background loader reuses one inflate state
across files.  The engine's own inflater (`FUN_1403b9ad0` / `FUN_1403b9d00`)
gives:

| stream | bytes | status | total | `avail_in` |
|---|---:|---:|---:|---:|
| shipped | 2,905,132 | -5 | 5,592,646 | 0 |
| Z_FINISH original | 2,681,452 | 1 | 5,592,646 | 0 |
| Z_SYNC_FLUSH original | 2,681,456 | -5 | 5,592,646 | 0 |
| Z_SYNC_FLUSH R/B blue | 2,418,802 | -5 | 5,592,646 | 0 |

A Z_FINISH stream returns Z_STREAM_END (status 1), leaving the shared inflate
state in a mode that breaks the next entry; the sync-flushed stream behaves
exactly like the shipped one.  `deflate` now uses Z_SYNC_FLUSH; in-place is the
correct write.  The `--pad-to-old` experiment is superseded and should not be
used for this engine.

Result: **both the control and the R/B blue loaded in game**.  The blue hair
is confirmed with the green/flow channel and alpha preserved.  The patch was
uninstalled afterwards; the packages and atlas are original.  The same
`deflate` helper is used by the B8 decl variants, so their earlier `Z_FINISH`
streams are also explained by this fix; the materialmap analysis remains
separate.

```text
python scripts\\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload ...\\dump\\texture_import\\hair_test\\pl0010_hair_c_ng_original.bimage
python scripts\\patch_packages.py uninstall --game-root <GAME_ROOT>

python scripts\\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload ...\\dump\\texture_import\\hair_test\\pl0010_hair_c_ng_blue_rb.bimage
```

## Files

* `scripts/make_hair_test.py` - builds the blue `.bimage` and the round-trip
  report.
* `scripts/patch_packages.py` - payload mode, in-place/insert rewrite,
  verification, self-test.
* Artifacts: `dump/texture_import/hair_test/` (blue file, `hair_test.json`),
  `dump/texture_import/package_selftest_hair/` (`self_test.json`).
