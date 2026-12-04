# B7 real diffuse: tiles, sandbox atlas and verification

Status: **PASS in game (2026-11-20)**.  The real (untinted) modded diffuse was
installed into the game atlas and is visible on Sebastian's clothes in chapter 5
-- the bespoke diffuse without the red/tinted test overlay.  The build used for
that pass was `a7b9d242...` (1,350 records, +7.89 MB); the original is the
backup (`b24681fc...`).  The atlas has since been replaced by the newer custom
clothes build (`73970755...`, `docs/custom_textures.md`); the B7 package patches
are uninstalled.

Earlier state (offline): the real diffuse was encoded into 1,350 diffuse tiles,
a patched sandbox copy was built and verified, and the dry run of the real
install reported the game atlas.

## 1. Source

Used the **lossless baked diffuse**:

```text
dump/texture_import/bimage/bake/diffuse_baked.png
```

2048 x 2048 RGBA PNG.  It is the 1254 x 1254
`bimage/modded_src/sebastian_clothing.png` resampled to 2048 and baked with the
flat waistcoat materials (`bake_report.json`):

* material 14, antique gold woven fabric waistcoat back, sRGB (124, 103, 66);
* material 15, black fabric waistcoat trim, sRGB (18, 20, 22).

The BC1 `pl0000_Clothes_C_NG.bimage` was **not** used.  `build_mips` resamples
the 2048 PNG to the 3840 rect and builds mips 0-6 with LANCZOS/BOX as in E3.

## 2. Tiles

`scripts/make_b7_tiles.py --source ...\bake\diffuse_baked.png --qp 100`:

| item | value |
|---|---|
| output | `dump/texture_import/vt_real/tiles` |
| pages encoded | 1,350 |
| skipped (no diffuse segment) | 16 (all mip 0) |
| total segment bytes | 11,585,613 |
| largest segment | 16,814 B at mip 2 (60, 57) |
| atlas growth | +7,886,528 B |
| time | 508.9 s |

Target construction is the E3 rule: core and 4-texel border from the source,
outer ring edge-clamped at the rect boundary for mips 0-5, mip 6 keeps the
`patch_slot1` result.  The 16 no-diffuse pages have no tile and stay untouched.
`vt_e3` was not modified.

## 3. Sandbox repack and verification

A copy of the game atlas was repacked with the real tiles:

```text
.venv\Scripts\python scripts\patch_vt_pages.py ^
  --atlas  ...\vt_real\common_vmtr.pages ^
  --manifest ...\vt_real\manifest.json ^
  install --tiles ...\vt_real\tiles --qp 100 --sandbox
```

| item | value |
|---|---|
| patched copy | `dump/texture_import/vt_real/common_vmtr.pages` |
| original size | 3,547,940,032 B |
| patched size | 3,555,826,560 B |
| size change | **+7,886,528 B** (+7.52 MiB) |
| patched sha256 | `a7b9d242816c6178d1a096a0fe0d79067e690485c101fb346b87fdbb26d82f36` |
| repack time | 89.3 s |

`scripts/verify_b7_atlas.py --patched ...\vt_real\common_vmtr.pages --source
...\bake\diffuse_baked.png`:

* 242,414 records, keys unchanged, contiguous 0x80 to EOF, header size updated,
  every child link/size valid.
* 1,350 replaced pages: slots 0,2,3,4,5 byte-identical; header identical
  outside the QP bytes and field `+0x0a`; non-diffuse segments and original
  padding identical; new padding zero.
* 16 no-diffuse pages: full six-slot decode identical.
* 20 unrelated atlas records: decode identically.
* Slot 1 PSNR vs target:

| mip | pages | min | mean | max |
|---|---|---|---|---|
| 0 | 1008 | 44.42 | 54.35 | 99.00 |
| 1 | 256 | 40.55 | 49.91 | 99.00 |
| 2 | 64 | 39.51 | 45.90 | 50.93 |
| 3 | 16 | 40.54 | 45.01 | 50.64 |
| 4 | 4 | 42.38 | 44.09 | 48.51 |
| 5 | 1 | 43.33 | 43.33 | 43.33 |
| 6 | 1 | 47.95 | 47.95 | 47.95 |

Overall mean **52.96 dB**; largest per-pixel difference 31 (sharp chroma edges;
the macroblock is still 4:2:0).  Verification time 537.8 s.

Seam check on the decoded copy: 2,559 adjacent page pairs, border vs neighbour
core **max 4, mean 0.125**; 368 of 5,240,832 texels differ by more than 2, none
by more than 8 (113.1 s).

## 4. Install cleanup change

`patch_vt_pages.py install` now creates the backup and temp inside a
`try/finally`; if anything fails or is interrupted before the atomic swap, it
removes its own `common_vmtr.pages.b7.bak` and `common_vmtr.pages.b7.tmp`.  A
deliberate forced failure after the backup was tested on the sandbox copy:
both files were removed and the copy stayed original.  A stale `.b7.tmp` is
removed at the start of the install.  The backup is kept only after a
successful swap, where `uninstall` needs it.

## 5. In-game commands (the user runs the install)

Dry run of the real tiles (already run; shows the game atlas and nothing
written):

```text
.venv\Scripts\python scripts\patch_vt_pages.py install --tiles "<COMMAND_CONSOLE>\dump\texture_import\vt_real\tiles" --qp 100 --dry-run
```

Real install, status and uninstall:

```text
.venv\Scripts\python scripts\patch_vt_pages.py install --tiles "<COMMAND_CONSOLE>\dump\texture_import\vt_real\tiles" --qp 100
.venv\Scripts\python scripts\patch_vt_pages.py status
.venv\Scripts\python scripts\patch_vt_pages.py uninstall
```

The dry run printed:

```text
atlas     : <GAME_ROOT>\virtualtextures\common_vmtr.pages
size      : 3547940032 bytes
exe sha   : 6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db
records   : 242414
mode      : tiles
new size  : 3555826560 bytes (+7886528)
changed   : 1350 record(s)
DRY RUN: nothing written
```

`install` writes the game atlas, keeps `common_vmtr.pages.b7.bak`, and writes
the manifest at `dump/texture_import/vt_patch/manifest.json`; `uninstall`
restores the backup and removes it.
