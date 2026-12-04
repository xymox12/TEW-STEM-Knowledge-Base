# B7 status: diffuse-only clothes pages

Date: 2026-11-19.  Nothing was installed in the retail game folder.

> **Out of date (marked 2026-12-04).** The encoder block recorded below was solved in stages E1 to E3
> (`b7_encoder_e1.md`, `b7_encoder_e2.md`, `b7_encoder_e3.md`). The atlas route then passed in game: tinted
> (`test_register.md` row 9) and with the real diffuse on 2026-11-20 (row 15, `b7_real.md`). The rest of this
> page is the record as it stood on 2026-11-19.

## Short status

| part | result |
|---|---|
| page set / geometry | **done**: 1,366 pages, mips 0-6 |
| source -> slot-1 YCoCg | **done**: PSNR 53.4-54.3 dB, max diff 1 |
| page-record addressing | **done**: child offsets/sizes are stored and rewritten |
| repack / backup / status / uninstall | **done**: self-test passes on a 3.55 GB copy |
| segment bitstream encoder | ~~**blocked**: stock jxrlib output is not accepted~~ → solved (E1 to E3, marked 2026-12-04) |

## 1. What the page decoder actually returns

`FUN_1402dd2c0` writes six 128x128 slots:

```text
+0x00000  composed colour
+0x10000  slot 1 = YCoCg diffuse (R=Co, G=Cg, A=Y, B=0)
+0x20000  slot 2
+0x30000  slot 3
+0x40000  slot 4
+0x50000  slot 5
```

The diffuse is decoded from the **first record segment** (`record + 0x68`,
length at page-header **+0x0a**).  It is the last block in the decoder, so it
overwrites the field +0x10 result that was temporarily in slot 1.

The earlier claim "field +0x10 is exact" was a false positive: the test fed the
original slot-1 bytes back and compared the untouched slot 1.  Replacing field
+0x10 cannot change the diffuse.  The corrected mapping is in
`docs/b7_plan.md` section 5.

## 2. Geometry and colour validation

`scripts/vt_page_builder.py` builds the 128x128 YCoCg slot for every page from
a 2048^2 source.  The page window is the 128x128 atlas window (120x120 core +
4-texel border); the mip-6 rect is 60x60 in the bottom-right quadrant of its
page core.  The target arrays compare to the source mips at:

* tinted set: 53.68 / 53.73 / 53.73 / 53.94 / 54.00 / 54.07 / 54.07 dB;
* baked set: 54.29 / 54.26 / 54.24 / 54.16 / 53.85 / 53.65 / 53.40 dB.

Max diff is 1 (8-bit YCoCg rounding).  The diff images are under
`dump/texture_import/vt_validate/`.  This validates the mapping, not the
bitstream.

## 3. Why the bitstream is blocked

The first segment is a raw JPEG-XR-style bitstream, but not the HD Photo
container jxrlib writes:

* `imagecodecs.jpegxr_decode` rejects the segment and every wrapper tried;
* a jxrlib codestream at segment 0 decodes to noise (MAE 64-120) for the
  original slot, an RGB source and a YCoCg source, at levels 0-100;
* the original segment starts `fc af b7 b8 ...`; jxrlib's starts
  `0b 00 01 00 ...`;
* no in-exe encoder was found; the exe has the decoder and the
  `TranscodePage_JXR_DXT` transcode job only.

`vt_qualityJXR` is not an encoder switch.

## 4. Record offsets (repack must rewrite them)

Every non-leaf record stores four child record offsets (`+0x08..0x14`, u32 in
0x40 units) and their sizes (`+0x18..0x1e`, u16 in 0x40 units).  A repack that
moves a record must rewrite all links and the parent's child size.  `.vmtr`
field 7 is `mtrCheck`; the two `FileCache*.bin` files are zero-filled.

## 5. Installer

`scripts/patch_vt_pages.py`:

```powershell
python scripts/patch_vt_pages.py validate --source <bimage|png>
python scripts/patch_vt_pages.py install --tiles <dir> --dry-run
python scripts/patch_vt_pages.py install --tiles <dir>
python scripts/patch_vt_pages.py status
python scripts/patch_vt_pages.py uninstall
python scripts/patch_vt_pages.py self-test
```

`--tiles` expects one raw first-segment file per clothes page, named
`mip<m>_x<x>_y<y>.jxr` (no file/container header).  `install --source` refuses
with the encoder blocker above.

Safety: retail root and exe hash checked; the atlas is copied to
`common_vmtr.pages.b7.bak` and hashed; the new file is written to a temp name,
rescanned (242,414 records, keys, links, sizes, header size) and sampled through
`tew_page_emu`; `uninstall` refuses unless the atlas is the patched file and
restores the backup with a byte-exact sha256 check.

### Self-test result

`self-test` copied the real 3.55 GB atlas to
`dump/texture_import/vt_selftest`, grew one mip-6 record by 0x40 (the decoder
ignores trailing padding), verified all 242,414 records and every link, decoded
the changed page identically, then uninstalled and restored the original
sha256.  Result: **PASS**.

## 6. Next step

`vt_genMissingPages` is a benchmark-only synthetic page path, not an encoder
(see `docs/b7_encoder.md`).  The 0x40 header is mapped to the decoder, and
jxrlib has been tested with matching levels/formats; it still does not produce
an accepted segment.  The remaining option is a minimal encoder for the game's
exact tile configuration (or a source build of jxrlib), which needs approval
before starting.  The repack, backup, status and uninstall are ready for the
encoder hand-off.
