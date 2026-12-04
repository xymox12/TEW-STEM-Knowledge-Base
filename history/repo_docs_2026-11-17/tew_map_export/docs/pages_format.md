# `.pages` format (The Evil Within 1, `EvilWithin.exe`)

REA 0.0.0 / Ghidra 12.1.4 / JDK 21.0.12, image base **`0x140000000`**.
All addresses below are `VA (RVA)`. RVAs are what a DLL adds to its live module
base (`GetModuleHandleW(nullptr)`), i.e. `live = base + rva`.

Evidence: `re_evidence/0x2ce230_idVirtualTexture_SetSource.c`,
`re_evidence/0x2d9240_page_load_dispatch.c`,
`re_evidence/0x2de870_TranscodePage.c`,
`re_evidence/0x2dd2c0_JXR_decode_page_RGBA.c`,
`re_evidence/0x2d9060_transcode_params_init.c`.

Everything in this document is **observed** in the shipped executable unless it
is marked *inferred*.

---

## 1. File header

`idVirtualTexture::SetSource` (`0x1402CE230`, RVA `0x2CE230`) opens the file,
seeks to 0, reads at least `0x48` bytes and copies the first `0x48` bytes into
the `idVirtualTexture` object (`*(u64*)(param_1+4) = header[0]` … `param_1+0x14`).
The check is `if (*(u32*)&obj[0x10] == 0x77339904)` — i.e. the magic is at
**file offset 0x00**, and the object stores the header at `+0x10`.

| Offset | Type | Observed value (common) | Meaning |
|---|---|---|---|
| `0x00` | u32 | `0x77339904` | magic (LE bytes `04 99 33 77`) |
| `0x04` | u32 | `0x800` (2048) | page-table width/height in cells (power of two) |
| `0x08` | u32 | `0` | unused/zero |
| `0x0c` | u32 | `12` | mip count (`1 << (mips-1) == page_table_dim`) |
| `0x10` | u32 | `0x00555555` | constant (format id) |
| `0x14` | u32 | `0x40` (64) | constant (DXT block bytes / page granularity) |
| `0x18` | u32 | ≈ file size | end of the page-data region (rounded down) |
| `0x1c` | u32 | `0` | unused/zero |
| `0x20` | u32 | `0xCABFED04` | page-record magic, repeated in every record |
| `0x24` | u32 | `0` | unused/zero |
| `0x28` | u32 | `2` | constant (*inferred*: number of page-table images) |
| `0x2c` | u32 | `0` | unused/zero |
| `0x30` | 16 B | `0` | reserved |
| `0x38` | u32 | varies (135, 106, 20, 90) | file-scoped page-line/line-count value (*inferred*; not needed to read pages) |
| `0x3c` | u32 | `0` | reserved |
| `0x40` | u64 | `0` | reserved |

The header is followed by zero padding up to **`0x80`**. The first page record
always starts at file offset **`0x80`**. Records are contiguous and 0x40-byte
aligned, so a record's payload is `next_record_offset - record_offset`.

Sizes from `SetSource`: the loader reads `0x48` bytes at offset 0 (it rounds the
read up to the stream's block size; `if (read < 0x48) fatal "Failed to read
header"`). There is no separate on-disk page directory — see §3.

## 2. Page geometry and addressing

* A page is **128 x 128 texels** with a **4-texel border**, i.e. **120 x 120
  usable texels**. Evidence:
  * every `.vmtr` rect coordinate/size in all atlases is a multiple of **120**
    (gcd of all values in `common_vmtr.vmtr` is 120);
  * `FUN_1402dd2c0` writes 5 planes of `0x40000/4 = 65536` bytes = 128x128
    pixels per page, and `FUN_1402de870` copies rows with stride `0x200` (512 B
    = 128 px RGBA).
* The atlas extent for `common_vmtr` is 61440 x 61440 px = **512 x 512** pages
  at mip 0. `61440 / 120 = 512`.
* Mip grid: `grid(m) = 512 >> m` cells per axis (observed: max page x/y in the
  file per mip is `0,0,1,3,7,15,31,63,127,255` for mips 11..1).
* A page is addressed by `(mip, x, y)`. The engine additionally keeps a
  "layer/image index" (5 bits, one per virtual-texture layer); that index is
  **not** stored in the `.pages` file — every `(mip,x,y)` occurs exactly once
  in the file, and one record holds all channels of that page.
* Mip 0 is the highest resolution; mip `mips-1` is 1 page.

Validation (`title_vmtr`, small atlas, 83 materials):
for every mip 0..11 the set of `(x,y)` required by the 83 `.vmtr` rects equals
**exactly** the set of pages present in the file (1091/1091 at mip 0, 298/298
at mip 1, …, 1/1 at mip 11). Same check on `common_vmtr` passes at mip 0.

## 3. Page record (`.pages`)

Each record is one page:

| Offset | Type | Meaning |
|---|---|---|
| `0x00` | u32 | magic `0xCABFED04` |
| `0x04` | u32 | record version / codec id — **4** in every record of the shipped atlases |
| `0x08` | u32 | link[0] — index of another record (`byte_offset / 0x40`) |
| `0x0c` | u32 | link[1] |
| `0x10` | u32 | link[2] |
| `0x14` | u32 | link[3] |
| `0x18` | u16 | size of link[0]'s record, in 0x40 units |
| `0x1a` | u16 | size of link[1] |
| `0x1c` | u16 | size of link[2] |
| `0x1e` | u16 | size of link[3] |
| `0x20` | u16 | page X |
| `0x22` | u16 | page Y |
| `0x24` | u16 | mip (0..11) |
| `0x26` | u16 | 0 |
| `0x28` | 64 B | JPEG-XR page header (multi-byte fields **big endian**) |
| `0x68` | … | JPEG-XR codestream; length = `record_size - 0x68` |

The four `link`/`link_size` pairs are the page's hash-chain neighbours
(verified: `link*0x40` is always another record's offset, 2016/2017 sampled).
They are only needed by the engine's page-table hash; an offline reader can
ignore them and use `(mip,x,y)` directly.

### 3.1 JPEG-XR page header (`+0x28`, 64 bytes)

The header is read as a struct and its multi-byte fields are byte-swapped by
`FUN_1402D9060` (RVA `0x2D9060`) before use, so on disk they are big-endian:

| Offset | Type | Meaning (from `FUN_1402dd2c0`) |
|---|---|---|
| `+0x00` | u8[6] | colour-transform bytes; shipped files use `5A 5A 5A 5A 64 5A` (90,90,90,90,100,90) |
| `+0x06` | u8 | JXR flags (`bit0-1` = output shift, `bit2` = "no tiling/one tile", `bit3` = second plane set, `bit8` = …) |
| `+0x07` | u8 | 0 |
| `+0x08` | u16 BE | bit offset of plane 0 (0 = plane absent) |
| `+0x0a` | u16 BE | bit offset of plane 1 (luma) |
| `+0x0c` | u16 BE | bit offset of plane 2 (chroma U) |
| `+0x0e` | u16 BE | bit offset of plane 3 (chroma V) |
| `+0x10` | u16 BE | bit offset of plane 4 (alpha) |
| `+0x14` | u32 BE | byte length of an extra (sub-sampled) plane / tile data |
| `+0x18` | u32 BE | same |
| `+0x1c` | u32 BE | same |
| `+0x30..0x3d` | 4x4 B | fallback RGBA colours used when a plane is absent (per-plane) |
| `+0x3e..0x3f` | 2 B | unused |

Observed distribution at `common_vmtr` mip 0 (181,596 pages): 4 non-zero plane
offsets in 145,116 pages, 3 in 17,480, 2 in 13,817, 1 in 4,917, 0 in 266.
Typical record size 13.8 KB (min 512 B, max 64 KB). A 0-plane page means the
page is a constant colour (the fallback colours are used).

Validation: for 3,000 random `common_vmtr` mip-0 pages every non-zero
big-endian plane offset is `< 8 * (record_size - 0x68)` (i.e. it lands inside
the record's own codestream), and bytes `+0x00..0x05` are `5A 5A 5A 5A 64 5A`
in all of them. That confirms both the 0x28 header / 0x68 stream split and the
byte order.

`FUN_1402d9060` byte swap order proves the header layout:
`08<->09, 0a<->0b, 0c<->0d, 0e<->0f, 10<->11` (5 x BE u16), then
`14..17`, `18..1b`, `1c..1f` as BE u32.

## 4. `.vmtr` text file (recap + layer flags)

`virtualtextures/<atlas>_vmtr.vmtr`:

```
29                        // file format version
1210                      // number of vmtrs
//   x      y width  hght flags  timeStamp    mtrCheck
46080  24960  1920  1920     0          0  1456151428 "materials/plaster/hg_plaster_colored_02_ng"
```

* `x y w h`: rect in the 61440x61440 virtual atlas (mip 0 pixels).
* `flags`: 0 or 1 in `common_vmtr` (987 x 0, 156 x 1). *Inferred*: bit 0 =
  "this vmtr also owns the second virtual-texture layer".
* `timeStamp`: 0 in shipped files.
* `mtrCheck`: 32-bit hash of the material name (not needed to address pages).
* No rect appears twice; all of a material's maps (`diffusemap`, `bumpmap`,
  `specularmap`, `powermap`) resolve to the **same** rect, i.e. the page's
  channels carry all of them (see `pages_decoder_api.md` §5).

## 5. `_container.pages`

`%s/%s_container.pages` (`0x1415A3B60`) is opened by
`FUN_1402A4A50` (RVA `0x2A4A50`) and is the *container* variant used when
`vt_containers` is enabled (materials inside `.resources`). The shipped
`virtualtextures/*.pages` in this install are plain atlases; container support
is **out of scope** here (no `*_container.pages` file exists in
`virtualtextures/`).

## 6. Reader

`pages_index.py` implements this document: it scans a `.pages` file for
`0xCABFED04` records, validates `(version==4, mip<12)`, derives each payload
size from the next record offset, and answers "which pages does this `.vmtr`
rect need at mip m, and where are they".

```powershell
python pages_index.py ..\virtualtextures\common_vmtr.pages `
       ..\virtualtextures\common_vmtr.vmtr hg_plaster_colored_02_ng --mips 0
```

Example (common, `hg_plaster_colored_02_ng` at 46080,24960,1920x1920):
mip 0 needs 16x16 = 256 pages, first page `(384,208)` at file offset
`0x8E35BFC0`, size 11648, JXR header `offset+0x28`, stream `offset+0x68`.
The full listing is in `dump/pages_index/hg_plaster_colored_02_ng_mip0.txt`.

## 7. Open questions

* The exact semantics of header `+0x38` and of the record `link` fields' order
  are not needed for pixel extraction and were not fully resolved.
* `flags` in the `.vmtr` (0/1) is probably the VT layer, but only the engine's
  page-table entry carries the definitive layer index (5 bits at bit 28 of the
  packed page-table texel, see `FUN_1402d9240`).
