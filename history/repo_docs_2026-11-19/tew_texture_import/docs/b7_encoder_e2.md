# B7 E2: AC coefficients on real clothes pages

Status: **E2 passes as an encoder**.  Real clothes pages are re-encoded with a
hand-built AC path, the game decoder accepts the new segment 0, and every other
plane stays byte-identical.  Two measured limits matter for the `~54 dB`
expectation and are reported in section 6: the diffuse macroblock is **4:2:0**
and the page QP is **90**, so the full-resolution YCoCg target is not reachable
through this segment.  Nothing was installed.

Files:

* `scripts/tew_page_encoder.py` - encoder, parser, QP quantiser, record patch.
* `dump/texture_import/_scratch/e2_final.py` - the validation run below.
* `dump/texture_import/_scratch/e2_results.txt` - raw output.
* `dump/texture_import/_scratch/recon.py` - parse + emulator reconstruction
  (exact match against `tew_page_emu`).

## 1. Entropy syntax added in E2

A 16x16 macroblock is still six 8x8 blocks, in this order:

```text
Y0 Y1 Y2 Y3 U V        (Y0 top-left, Y1 top-right, Y2 bottom-left, Y3 bottom-right)
```

Per block:

* **DC**: Huffman category (0..11) plus the category's extra bits.  The
  predictor is per component (Y, U, V), starts at 0, and is updated with the
  decoded difference; the encoder emits `dc - prev`.
* **AC**: scan order from the decoder table `DAT_1415b7b60` (ordinary JPEG
  zig-zag).  Each nonzero coefficient is emitted as `(run << 4) | size` with
  its extra bits; runs of 16 zeros use `0xF0`; trailing zeros use the
  end-of-block symbol 0.  No other syntax is present.
* Y uses `y_dc` / `y_ac`; U and V use `c_dc` / `c_ac`.

Both AC tables contain every `run 0..15 x size 1..10` combination, so AC
coefficients must stay within `+/-1023`; E2's largest observed AC coefficient
was 186.

`parse_segment` on the original segment 0 and a reconstruction through
`FUN_1402e4df0` / `FUN_1402e4410` reproduce `tew_page_emu`'s slot 1 **exactly**
(`recon.py: exact match True`).  That validates the scan order, the three DC
predictors, the 6-block layout, the Y offset 128, the chroma offset 0 and the
nearest 2x2 chroma expansion.

## 2. Core transform and forward direction

`FUN_1402e4df0(coef, quant, out)` multiplies the quantised coefficient array by
the component dequant table and applies the integer core transform.  A
64x64 integer matrix `T` was measured directly from it: column `j` is the 8x8
output block for a single dequantised coefficient `j = 2048`.  The DC column is
a constant 256, so the transform scale is `1/2048`.

The encoder forms `M = T * dq[j]` (per component) and solves the least-squares
forward transform

```text
cq = round(2048 * pinv(M) * p)
```

where `p` is the 8x8 target block (Y: `Y - 128`, chroma: the channel value).
The 64x64 matrix is embedded in `tew_page_encoder.py`; it is the only piece
that comes from running the decoder's static initialisers.

## 3. Quantisation from the QP

The page header QP byte is `h[0] = 0x5a = 90`; the chroma QP is `h[1] = 90`
(all 1,366 clothes pages use `90,90,90,90,100,90`).  The decoder derives the
tables with `FUN_1402e1f30` / `FUN_1402e1f60`:

```text
scale(qp)  = 5000 // qp            (qp < 50)
           = (100 - qp) * 2        (50 <= qp < 101)
factor     = ((scale * 0x8f5d) >> 16) + 2 * scale
dq[i]      = clamp((base[i] * factor) >> 16, 1, 255)
```

For QP 90: `scale = 20`, `factor = 51`.  The base matrices are the exe's
`DAT_1415b7870` (Y) and `DAT_1415b78f0` (chroma).  Calling `FUN_1402e1f60`
with `scale = 20` reproduces the decoder's two tables byte for byte:

```text
Y: 3 2 1 3 4 7 10 12 2 2 2 3 5 11 11 10 2 2 3 4 7 11 13 11 2 3 4 5 10 17 15 12
   3 4 7 11 13 21 20 15 4 6 10 12 16 20 22 18 9 12 15 17 20 24 23 20 14 18 18 19
   22 19 20 19
C: 3 3 4 9 19 19 19 19 3 4 5 13 19 19 19 19 4 5 11 19 19 19 19 19 9 13 19 19
   19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19 19
   19 19 19 19 19 19 19 19 19 19 19 19
```

## 4. Record replacement rule

Only segment 0 changes:

```text
new = rec[:0x68] + new_segment + rec[0x68 + old_length:]
field +0x0a = len(new_segment)
pad to a 0x40 boundary
```

The fallback colours, the flags byte, the other four lengths and the three
32-bit header fields are copied unchanged.  Decoding the modified record keeps
**slots 0, 2, 3, 4, 5 byte-identical** on every sample page; only slot 1 (the
diffuse) changes.

## 5. Validation (6 pages, mips 0, 1, 2, 4, 6 and the rect edge)

`(a)` is the round trip of the **decoded original** diffuse: encode it, decode
it, compare with the original record's decode.  `(b)` encodes the tinted
YCoCg target (slot window from `vt_page_builder.patch_slot1`).  `bits` is the
tinted segment.

| page | seg old | seg new | record old -> new | bits | encode | decode | (a) reenc | (b) YCoCg | Y / Co / Cg | RGB vs source |
|---|---|---|---|---|---|---|---|---|---|---|
| (0,224,224) | 3473 | 2716 | 26944 -> 26240 | 21721 | 13.8 ms | 69.6 ms | 64.31 dB | 42.85 dB | 52.2 / 38.3 / 42.8 | 38.9 dB |
| (0,255,255) | 372 | 817 | 4224 -> 4672 | 6531 | 9.7 ms | 24.0 ms | 76.71 dB | 52.48 dB | 63.2 / 50.2 / 49.0 | 49.2 dB |
| (1,112,112) | 3744 | 3330 | 28480 -> 28096 | 26634 | 14.0 ms | 41.7 ms | 62.43 dB | 39.76 dB | 48.8 / 35.1 / 40.0 | 35.6 dB |
| (2,56,56) | 3291 | 3005 | 25600 -> 25344 | 24036 | 14.1 ms | 38.9 ms | 65.17 dB | 40.05 dB | 46.9 / 35.3 / 40.8 | 35.7 dB |
| (4,14,14) | 4664 | 3892 | 35968 -> 35200 | 31132 | 15.2 ms | 51.0 ms | 59.25 dB | 37.94 dB | 45.5 / 33.3 / 38.3 | 33.5 dB |
| (6,3,3) | 6906 | 6766 | 30336 -> 30208 | 54126 | 21.2 ms | 48.4 ms | 55.08 dB | 41.71 dB | 46.1 / 37.5 / 41.8 | 31.2 dB |

* `(a)`: maximum absolute difference 1..12; the re-encode PSNR against the
  target is within **0.007 dB** of the original decode's PSNR against the same
  target.  The encoder reproduces the existing page far better than the 1 dB
  allowance.
* `(c)`: `all six slots identical: [True, False, True, True, True, True]` for
  every page (slot 1 is the intended change).
* Encode time is 10-21 ms per page (including the two 64x64 pseudo-inverses),
  decode 24-70 ms.

## 6. Why the tinted PSNR is not 54 dB

The diffuse MACROBLOCK is 4:2:0: one 8x8 U and one 8x8 V block cover the whole
16x16, and `FUN_1402e4410` expands each chroma sample to a 2x2 cell.  The
decoded original confirms it: **0.0%** of its 2x2 Co/Cg cells vary.  The dead
12-block branch in `FUN_1402e3710` is not selectable; `FUN_1402e1f00` hardcodes
the state format field `+0xc = 1`.

The `~54 dB` figure in `b7_plan.md` is the ideal target produced by writing the
full-resolution YCoCg reference into the slot (`patch_vt_pages.py validate`).
A 4:2:0 segment cannot produce full-resolution chroma.  The measured ceilings
decompose the loss:

| page | 4:2:0 projection ceiling | QP=90 quantisation only | combined |
|---|---|---|---|
| (0,224,224) | 46.61 dB | 45.07 dB | 42.85 dB |
| (1,112,112) | 43.05 dB | 42.48 dB | 39.76 dB |
| (2,56,56) | 42.36 dB | 43.78 dB | 40.05 dB |
| (4,14,14) | 40.02 dB | 42.07 dB | 37.94 dB |
| (6,3,3) | 43.97 dB | 45.59 dB | 41.71 dB |
| (0,255,255) | 99.00 dB | 52.48 dB | 52.48 dB |

The encoder is at that limit: the tinted result is the 4:2:0 projection loss
plus the QP=90 lattice, and the existing page re-encode is 55-77 dB.  Hitting
`~54 dB` against the full-resolution target would need 4:4:4 chroma (not
available in this decoder path) or a different target definition (the target
projected to 4:2:0, where the QP=90 ceiling is the `quantisation only` column).

No game file was written and nothing was installed.
