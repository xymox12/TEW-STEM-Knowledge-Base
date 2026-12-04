# B7 E3: all clothes pages encoded, repacked copy verified

Status: **E3 passes**.  A patched copy of `common_vmtr.pages` was built and
verified end to end.  The game atlas itself was not modified (sha256 still
`b24681fc...ee00`) and nothing was installed.

Summary:

| item | value |
|---|---|
| clothes pages | 1,366 |
| encoded (has a diffuse segment) | 1,350 |
| left unchanged (no diffuse segment) | 16 (all mip 0) |
| QP written to header bytes 0/1 | **100** |
| patched copy | `dump/texture_import/vt_e3/common_vmtr.pages` |
| original size | 3,547,940,032 B |
| patched size | 3,553,990,208 B |
| size change | **+6,050,176 B** (+5.77 MiB) |
| patched sha256 | `e40a6fae044c284aa0e45f4f2aed7ee25cf0976741e9938398f83cf28d0f7e7a` |
| records re-scanned | 242,414 |
| slot 1 vs target | mean **50.21 dB** (per mip 36.31-99.00 dB) |
| tile generation | 453.7 s |
| sandbox repack | 84.7 s |
| full verification | 527.1 s |

## 1. Pages and border

`make_b7_tiles.py` reads the original atlas (read only), decodes each clothes
page to get the outside-rect content, builds the target slot, and writes one
raw first-segment `.jxr`.  The target is `vt_page_builder.target_slot`:

* `patch_slot1` fills the core and the 4-texel border from the tinted source;
  for interior pages the border is literally the neighbouring pages' core
  content (the slot window is 4 texels larger than the 120-texel core).
* For mips 0-5 the outermost ring at the rect boundary is also filled from the
  source by edge clamping, so modded pages share their borders instead of
  keeping the unmodded atlas border.
* Mip 6 is a single page whose 60x60 rect is a corner of the 120x120 core; it
  keeps the `patch_slot1` result (no neighbouring page at that mip).

The 16 pages whose record has no diffuse segment (field `+0x0a == 0`) are
skipped by both the tile builder and `patch_vt_pages.load_tiles`; their page
data (page header, fallback colour and every segment) is unchanged, and only
the mandatory repack child links/sizes shift, as for every record.  They are
all mip 0:
`(252,224) (253,224) (254,224) (253,225) (254,225) (247,231) (255,237)
(246,238) (247,238) (255,238) (239,240) (239,241) (224,242) (252,255)
(253,255) (254,255)`.

Seam check on the decoded patched copy: 2,559 adjacent page pairs (1,279
horizontal, 1,280 vertical).  Comparing each page's 4-texel border with the
neighbour's first 4 core texels gives **max difference 8, mean 0.147**; 14.34%
of border texels differ by 1+, only 1,024 of 5,240,832 differ by more than 2,
and none by more than 8.  The remaining difference is independent per-page
quantisation, not a content seam.

## 2. QP comparison and choice

The page decoder builds the diffuse dequant tables from header bytes 0/1 only
(`FUN_1402dd2c0` passes `*param_1, param_1[1]` to `FUN_1402e2060` before
decoding segment 0; the other segments use bytes 2-5, and field `+0x08` is zero
on all 1,366 pages, so byte 0 has no other consumer).

Writing QP 95/100 into bytes 0/1 **without touching the segment** leaves slots
0/2/3/4/5 byte-identical and changes only slot 1; the full E3 verification
repeats that check with the new segments.

E2 sample pages (segment / record sizes are from the rebuilt record):

| page | QP 90 seg, rec | PSNR | QP 95 seg, rec | PSNR | QP 100 seg, rec | PSNR |
|---|---|---|---|---|---|---|
| (0,224,224) | 2716, 26240 | 42.85 | 4022, 27520 | 44.53 | 7704, 31232 | 46.41 |
| (0,255,255) | 817, 4672 | 52.48 | 1017, 4928 | 59.07 | 1218, 5120 | 72.66 |
| (1,112,112) | 3330, 28096 | 39.76 | 5094, 29888 | 41.40 | 9914, 34688 | 42.92 |
| (2,56,56) | 3005, 25344 | 40.05 | 4637, 27008 | 41.10 | 9418, 31744 | 42.27 |
| (4,14,14) | 3892, 35200 | 37.94 | 5846, 37184 | 39.03 | 11531, 42880 | 39.92 |
| (6,3,3) | 6766, 30208 | 41.71 | 9360, 32832 | 42.74 | 14399, 37888 | 43.48 |

Full set (1,350 pages) size effect:

| QP | total diffuse bytes | atlas growth | max segment |
|---|---|---|---|
| 90 | 2,922,405 | -776,576 B | 6,766 |
| 95 | 4,587,005 | +887,680 B | 9,360 |
| 100 | 9,749,622 (final tiles) | **+6,050,176 B** | 14,399 |

All three are below the 50 MB budget; QP 100 is the finest quantiser the format
allows (scale 0 -> factor 0 -> every dequant entry clamps to 1) and gives the
best PSNR, so **QP 100** was used.  Header bytes 0/1 are 100 on every replaced
page; the other QP bytes and the fallback colours/flags are unchanged.

## 3. Tiles

`scripts/make_b7_tiles.py` produced 1,350 files
(`mip<m>_x<x>_y<y>.jxr`) in `dump/texture_import/vt_e3/tiles`:
9,749,622 bytes total, largest 14,399 bytes at mip 6 (3,3), 453.7 s.  The
16 no-diffuse pages have no tile.  `tiles_manifest.json` records the totals.

## 4. Repack copy

The copy was created by `patch_vt_pages.py` in sandbox mode:

```text
.venv\Scripts\python scripts\patch_vt_pages.py ^
  --atlas  ...\vt_e3\common_vmtr.pages ^
  --manifest ...\vt_e3\manifest.json ^
  install --tiles ...\vt_e3\tiles --qp 100 --sandbox
```

It scanned all 242,414 records, wrote the records in order, rewrote every child
link and child size, updated the atlas header file size, verified the record
set/links/sizes, sample-decoded two changed pages, and swapped the temp in.
Result: 3,553,990,208 B (+6,050,176), 1,350 changed records, 84.7 s.

`load_tiles` skips the 16 pages with `+0x0a == 0`, so their records are copied
unchanged (only their link/size fields shift, as for every record).

## 5. Verification

`scripts/verify_b7_atlas.py --patched ...\vt_e3\common_vmtr.pages` checked:

* 242,414 records, keys unchanged, records contiguous from 0x80 to EOF, header
  file size updated, every one of the four child links per record points at a
  live record and matches its child size.
* Every clothes page decoded from the original and the patched copy:
  * 1,350 replaced pages: slots 0, 2, 3, 4, 5 **byte-identical**; page header
    identical outside the QP bytes and field `+0x0a`; all non-diffuse segment
    bytes and original padding identical; new padding all zero.
  * 16 no-diffuse pages: the whole six-slot decode is identical.
* 20 unrelated records elsewhere in the atlas decode identically.
* Slot 1 PSNR against the target:

| mip | pages | min | mean | max |
|---|---|---|---|---|
| 0 | 1008 | 44.72 | 51.69 | 99.00 |
| 1 | 256 | 41.22 | 46.89 | 99.00 |
| 2 | 64 | 38.79 | 42.97 | 51.02 |
| 3 | 16 | 36.97 | 42.53 | 47.03 |
| 4 | 4 | 36.31 | 40.40 | 44.15 |
| 5 | 1 | 38.36 | 38.36 | 38.36 |
| 6 | 1 | 43.48 | 43.48 | 43.48 |

The overall mean is 50.21 dB; the largest per-pixel difference is 41, at sharp
chroma edges (the diffuse macroblock is still 4:2:0).  QP 100 removes the
quantisation loss, but the 4:2:0 chroma limit from E2 remains.

## 6. In-game install / uninstall (not run)

From `tew_texture_import`:

```text
.venv\Scripts\python scripts\patch_vt_pages.py install --tiles "<COMMAND_CONSOLE>\dump\texture_import\vt_e3\tiles" --qp 100
.venv\Scripts\python scripts\patch_vt_pages.py status
.venv\Scripts\python scripts\patch_vt_pages.py uninstall
```

`install` writes the default game atlas
`<GAME_ROOT>\virtualtextures\common_vmtr.pages`, keeps a
`common_vmtr.pages.b7.bak`, and records
`...\dump\texture_import\vt_patch\manifest.json`.  `uninstall` restores the
backup and removes it.  Add `--dry-run` to the install command to preview the
size/record counts without writing.

## Files

* `scripts/make_b7_tiles.py` - builds the 1,350 tiles from the tinted source.
* `scripts/verify_b7_atlas.py` - full record/link/decode verification.
* `scripts/patch_vt_pages.py` - adds `--qp`, `--sandbox`, skips no-diffuse
  pages, and verifies slots 0/2-5 on replacement installs.
* `scripts/vt_page_builder.py` - `target_slot` (core + 4-texel border).
* Patched copy and logs under `dump/texture_import/vt_e3/`.
