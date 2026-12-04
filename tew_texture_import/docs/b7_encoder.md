# B7 page encoder: findings and next step

Status: offline only.  No game file installed.  The success criterion (patched
clothes pages decode with `tew_page_emu` to the YCoCg targets at ~54 dB) is
**not met**; no compatible segment encoder has been produced yet.

## 1. `vt_genMissingPages` is not a page encoder

Evidence:

* the cvar is registered at `0x148edc7c0` by `FUN_14145d650`
  (`FUN_140d49540(&DAT_148edc7c0, "vt_genMissingPages", ...)`);
* the only code that sets it is `FUN_1402d7690`, the virtual-texture
  **throughput benchmark**.  It opens `wellspring.pages`, calls
  `idVirtualTexture::SetSource` (`FUN_1402ce230`), then loops
  `FUN_1402d9240` (page loader/transcoder) and prints CPU/MegaTexel/score
  statistics;
* the loader uses the global `DAT_148edc7e8` (set by that benchmark) to take a
  **static template page** at `DAT_141e31aa8` instead of reading a missing page
  and transcoding it.  The template is a prebuilt record (magic/version/x/y/mip
  plus a fixed header at `DAT_141e31ad0`), not an encoded JPEG-XR page;
* the template decodes under `tew_page_emu` (so it is a valid stand-in), but it
  is a fixed benchmark page, not the modded content;
* there is **no JXR encoder call** on this path.  The exe has the JXR decoder
  and the `TranscodePage_JXR_DXT` (JXR -> DXT) job only;
* `FUN_1402d9240` needs the renderer's page-table objects, job queue and file
  system.  Unlike `FUN_1402dd2c0` (self-contained decoder), it is not a
  standalone function that can be emulated with Unicorn to encode a page.

Conclusion: `vt_genMissingPages` writes **in-memory page-table/benchmark
state**, not page files or JXR segments.  It cannot produce B7 tiles.

## 2. The 0x40 record header, mapped to the decoder

The record header is **not** a standard JPEG-XR image header.  It is a custom
page header whose fields are **segment lengths**; the decoder builds each plane
from a cumulative offset.

| field | decoder use | output slot |
|---|---|---|
| `+0x0a` | length of segment 0; offset 0 | **slot 1 = YCoCg diffuse** (`FUN_1402e3060`) |
| `+0x0c` | length of segment 1; offset `+0x0a` | slot 2 (`FUN_1402e2930`) |
| `+0x0e` | length of segment 2; offset `+0x0a+0x0c` | slot 0 composed (`FUN_1402e2d20`) |
| `+0x10` | length of segment 3; offset after segment 2 | slot 1 temporarily, then expanded into slot 2 (`FUN_1402e25f0`); **not** the diffuse |
| `+0x14` | length of segment 4 | slot 3 (`FUN_1402e2d20`) |
| `+0x18` | length of segment 5 | slot 4 (`FUN_1402e22f0`) |
| `+0x1c` | length of segment 6 | slot 5 (`FUN_1402e2930`) |
| `+0x08` | optional extra alpha plane | `out+0x10400` (`FUN_1402e25f0`) |
| `+0x06` | flags: bits 0-1 shift, bit 2 one tile, bit 3 second plane set | decoder branches |
| `+0x30..+0x3d` | fallback RGBA colours for absent planes | filled planes |

The **diffuse** is segment 0 (field `+0x0a`), decoded **last** into
`out+0x10000`; the field `+0x10` plane is a different plane and is overwritten.
This corrects the earlier false-positive test.

The first 8 header bytes are the JPEG-XR signature/version bytes
(`5A 5A 5A 5A 64 5A ...`), and the diffuse QP selector is header byte `+0x02`
(`0x5A` = 90).  The rest of the 0x40 bytes is the game's plane-length table.
The diffuse segment is decoded by the 16x16-block JPEG-XR path
(`FUN_1402e3060 -> FUN_1402e3710 -> FUN_1402e3cf0`, 12 macroblocks per block,
`FUN_1402e4df0` inverse transform).  The page size is fixed 128x128; the core is
120x120.

## 3. jxrlib experiments

`imagecodecs` 2026.11.11 (jxrlib) can encode/decode its own images exactly, but
its codestream is **not** accepted as the game's diffuse segment:

* `jpegxr_decode` rejects the game record, segment 0, the game header + segment
  and every file-header wrapper tried (`WMP_errUnsupportedFormat` /
  `WMP_errFail`);
* a jxrlib codestream placed at segment 0 is partially parsed by the game
  decoder (for a constant gray the A/Y plane tracks roughly), but the chroma
  and component layout are wrong: the game's slot 1 expects the game's
  128-biased YCoCg layout, while the jxrlib RGBA/HD-Photo codestream uses a
  different transform/plane layout;
* tested levels 0-100, `photometric` RGB/YCbCr/NCH, 3/4 channels, alpha and no
  alpha, file-header offsets 0x58-0x70 and tile-data offsets 0-128.  None
  produced the target YCoCg (best MAE still ~64-120, never the ~54 dB target);
* the game's segment starts `fc af b7 b8 ...`; jxrlib's starts
  `0b 00 01 00 ...` (or `c0 42 c0 bc ...` after the header), so the tile
  header/component layout is different.

The game's **decoder** is usable as an oracle (`tew_page_emu.decode_page`), but
the **encoder** is not present in the exe.

## 4. Minimal encoder: what it must reproduce

A minimal encoder for exactly this configuration must write the game's
JPEG-XR-style tile bitstream, not an HD-Photo container:

* 128x128 page, 120x120 core, 16x16 macroblocks, one tile (`flag 0x04`);
* 8-bit, 4:4:4, 4 components in the game's YCoCg/alpha layout;
* QP/transform selection from header byte `+0x02` (90 for the diffuse);
* the exact tile header and DC/AC entropy syntax that
  `FUN_1402e3710`/`FUN_1402e3cf0` parses;
* the game's 128-biased chroma convention, so slot 1 is
  `R=Co, G=Cg, A=Y, B=0`.

This is a full bitstream writer.  The decoder is the oracle; the header/tile
syntax can be derived from `FUN_1402e3cf0`/`FUN_1402e4df0`, but it is a
substantial reverse-engineering task.  Building a library from source (jxrlib
with a custom encoder wrapper) may be faster, but the game's header/plane
layout still has to be mapped.

## 5. Options

1. **Minimal encoder**: write only the one configuration above, using the
   decoder as the oracle, and validate patched pages with `tew_page_emu` until
   the target PSNR is ~54 dB.  No external library; large effort.
2. **Build jxrlib from source** and add a custom encoder path that emits the
   game's image/plane header and YCoCg layout.  Faster for the entropy coding,
   but needs source and a build; ask first.
3. **Different route**: accept that B7 is encoder-blocked and keep the
   non-virtual/B8b result (closed) or pursue another render path.

The success criterion is not yet met.  No game files were installed.
