# B7 E1: minimal DC-only diffuse segment

Status: **E1 passes**.  A hand-built segment decodes under `tew_page_emu` to a
solid 128x128 YCoCg page, exactly:

```text
slot 1 = [R=255, G=64, B=0, A=64]   (solid red in the game's YCoCg layout)
```

No game file was installed.  The encoder prototype is
`dump/texture_import/_scratch/encode_flat.py`; the parser/oracle scripts are
`parse_seg.py`, `trace_diffuse.py`, `dump_huff.py`.

## 1. What the bitstream is

The diffuse segment is **not** a standard JPEG-XR file and has **no tile
header**.  It is the raw block bitstream for the first page segment (`record +
0x68`, length at page-header field **+0x0a**), read MSB-first.

A 16x16 macroblock contains **six** 8x8 blocks, not twelve:

```text
4 x Y   -> DC state +0x198, Y DC table, Y AC table
1 x chroma U -> DC state +0x19c, chroma DC/AC tables
1 x chroma V -> DC state +0x1a0, chroma DC/AC tables
```

The three DC predictors are **separate** and persist across macroblocks.  The
six-block branch is the one used for the diffuse plane; the earlier 12-block
assumption was wrong.

## 2. Entropy syntax actually used for E1

Only this much of the syntax was needed:

* **DC**: the Huffman VLC category (0..11) plus the category's extra bits.
  Y uses the Y DC table; U and V use the chroma DC table.
* **AC**: only the **end-of-block** symbol (symbol 0).  The Y AC EOB code is
  `1010` (4 bits); the chroma AC EOB code is `00` (2 bits).
* No AC run/level coefficients, no zero-run escape, no tile header, no
  quantized AC tables.

`FUN_1402e3cf0` is the block reader: it reads the DC VLC (`FUN_1402e3b70`),
the DC extra bits (`FUN_1402e3c30`), then AC symbols until EOB.  The bit reader
is MSB-first; its 16-bit load is equivalent to reading the stored bytes in
order from the high bit.

The Huffman tables were taken from the running decoder (the exe's
`DAT_1415b7fd0` / `...fe8`, `...8020` / `...8050`, `...7ff8` / `...8010`,
`...8038` / `...8100`), not from a standard.

## 3. DC to pixel scale

For a DC-only block the decoder produces a flat value.  The measured mapping is:

```text
slot1.R = 3/8 * U_dc
slot1.G = 3/8 * V_dc
slot1.A = 128 + 3/8 * Y_dc
slot1.B = 0
```

The target solid red `RGB(255,0,0)` maps to game YCoCg
`[Co=255, Cg=64, Y=64]`, so the DC values are:

```text
Y_dc = -171   (A: 128 - 64 = 64)
U_dc =  680   (R: 3/8 * 680 = 255)
V_dc =  171   (G: 3/8 * 171 = 64.125 -> 64)
```

The first macroblock writes the absolute Y/U/V DC; every later block/macroblock
writes a zero differential, so the page is flat.

## 4. Segment size

`encode_flat.build(-171, 680, 171)` produces:

```text
2,092 bits = 262 bytes of block data
384-byte record (0x68 header + segment + 0x40 padding)
```

The record uses the original page header, with field +0x0a set to the segment
length, the other plane lengths zero, flag 0x04, and the fallback colours set.

`tew_page_emu.decode_page` returns a 128x128 slot 1 with every channel constant:

```text
R min/max/mean = 255/255/255
G min/max/mean =  64/64/64
B min/max/mean =   0/0/0
A min/max/mean =  64/64/64
```

Unique value count is 1 in every channel.

## 5. What E2 still needs

E1 only proves the **DC-only** block syntax and the flat-page header.  E2 adds:

* AC Huffman symbols (run/level) and their extra bits;
* per-block AC coefficients for real clothes pages;
* the full 6-block-per-macroblock ordering and DC prediction across a real
  image (already mapped, but exercised only with zero differentials);
* a decoder-vs-target PSNR loop on real pages.

No library was built and no game files were touched.
