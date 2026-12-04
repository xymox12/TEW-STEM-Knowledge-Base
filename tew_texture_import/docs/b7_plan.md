# B7 plan: put the modded clothes into `common_vmtr.pages`

Status: geometry and colour transform validated; page-segment encoder blocked;
repack/installer implemented and self-tested.  Nothing was installed.

B7 keeps the material virtual (`usevirtualmapping 1`) and replaces the page
content at the clothes rect. It avoids the `usevirtualmapping 0` path entirely.

## 1. Geometry

`common_vmtr.vmtr` record:

```text
x=26880 y=26880 w=3840 h=3840  "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"
```

The page grid uses a **120 px core** inside a **128 px page** (`PAGE_CORE=120`,
`PAGE_PX=128`, `BORDER=4` in `tew_map_export/scripts/vt_extract.py`). The
clothes rect at mip 0 is 32x32 pages; the complete mip chain is:

| mip | pages | JXR bytes |
|---|---|---|
| 0 | 1024 | 17,639,872 |
| 1 | 256 | 5,201,792 |
| 2 | 64 | 1,541,568 |
| 3 | 16 | 467,072 |
| 4 | 4 | 137,472 |
| 5 | 1 | 36,096 |
| 6 | 1 | 30,336 |
| **total** | **1,366** | **25,054,208** (23.9 MiB) |

`vb.pages()` and `vt_extract.page_range` both return exactly these **1,366**
records.  An earlier draft counted 1,371 because its inclusive boundary test
pulled in five pages outside the rect; the builder replaces 1,366.

The atlas file is `virtualtextures/common_vmtr.pages`, **3,547,940,032 B**
(3.55 GB decimal). The page index is `dump/pages_index/common_vmtr.index.json`
(242,414 records).

## 2. What the page decoder gives

`scripts/vt_rect_planes.py` decodes the rect to six 128x128 RGBA slots per page
(120x120 core after the 4 px border):

| slot | contents |
|---|---|
| 0 | specular R, power/gloss G |
| 1 | YCoCg diffuse (R=Co, G=Cg, A=Y) |
| 2 | DXT5nm normal (X=A, Y=G) |
| 3 | second plane set (plain-RGB normal in these pages) |
| 4 | zero in the sampled pages |
| 5 | fallback/composed image |

The stage-2 sources already exist:

* `dump/texture_import/bimage/vt_clothes_mip0/slot0_r_spec.png`
* `dump/texture_import/bimage/vt_clothes_mip0/slot0_g_power.png`
* `dump/texture_import/bimage/vt_clothes_mip0/slot2_normal_dx.png`

and the modded 2048^2 diffuse / normal / spec / power from
`dump/texture_import/bimage/bake/` and `bimage/vt_clothes_mip0/`.

## 3. Plan

1. **Back up** `common_vmtr.pages` (3.55 GB) to `<atlas>.b7.bak`, record
   sha256 and an uninstall manifest.  `.vmtr` is not touched; its field 7 is
   `mtrCheck`.
2. **Decode** the clothes rect mips 0-6 with `vt_rect_planes.py`; compare the
   slot planes with the stage-2 ground truth to confirm the page layout.
3. **Build the modded plane** at 3840^2 (and its mip chain).  The decision is
   **diffuse-only**: the modded normal was identical to the export and
   spec/power come from the original planes, so only slot 1 changes.  Keep
   slots 0/2/3/4/5 and the record's fallback colours byte-exact.
4. **Encode** each 128x128 page (120x120 core) as a first-segment bitstream the
   game's decoder accepts.  This is **blocked**: see section 5.  The installer
   reads prebuilt raw tiles with `--tiles`; it refuses to invent them.
5. **Write the pages** into a copy of the atlas.  In-place fit is only 0.4%, so
   it is a **repack**: write the records in order at 0x40 alignment, rewrite
   every child link/child size (section 6), preserve the header and update the
   file size at +0x18.
6. **Verify**: re-scan the new file (record set, keys, links, sizes, header
   size), decode sample pages and compare them with the originals, and hash.
7. **Install/uninstall**: copy the backup, swap the temp file in, test the
   chapter-5 save, then restore the backup and verify the original sha256.
   `scripts/patch_vt_pages.py` implements this; its self-test passes on a copy.

## 4. Size and time

| item | size |
|---|---|
| changed page data (1,366 records) | **25.1 MB** |
| atlas backup | **3.55 GB** |
| patched atlas copy (repack) | **3.55 GB + growth** |
| peak disk during patch | **~7.1 GB** |
| diffuse-only growth (level 90, 1,366 pages) | mean ~9.1 KB/page, **~12.5 MB** total |
| modded 3840^2 RGBA plane (one) | 59 MB (before JXR) |
| in-place fit, diffuse-only | **5 / 1,366 (0.4%)** |
| in-place fit, full four-map edit | lower than 0.4% |

Because in-place fit is effectively zero, a repack is the expected path and the
3.55 GB file is rewritten. A diffuse-only B7 grows the atlas by roughly 12.5 MB;
a full normal/spec/power edit needs its own size estimate after the formats are
solved.

## 5. Encoder work: the earlier "exact" result was a false positive

`imagecodecs` 2026.11.11 (jxrlib) is installed in the venv and its own
encode/decode round-trip is exact.  It still **cannot produce a page segment
the game accepts**.

### 5.1 Where the diffuse really is

The game decoder `FUN_1402dd2c0` writes six 128x128 slots:

```text
out + 0x00000  composed colour
out + 0x10000  slot 1 = YCoCg diffuse   (R=Co, G=Cg, A=Y, B=0)
out + 0x20000  slot 2
out + 0x30000  slot 3
out + 0x40000  slot 4
out + 0x50000  slot 5
```

The diffuse is decoded **last**, from the **first record segment** at
`record + 0x68`, whose length is page-header field **+0x0a**.  The block that
uses field **+0x10** writes slot 1 earlier in the function, then a copy loop
expands it into slot 2, and the +0x0a block overwrites slot 1.  Replacing the
+0x10 segment therefore does not change the diffuse at all.

That is why the old test looked exact: the "replacement" was the original
slot-1 bytes, and the compared slot was the untouched original produced from
segment 0.  Mutating the +0x10 segment leaves slot 1 unchanged, while a real
replacement must target segment 0.

Confirmed by `_scratch/map_fields2.py`: changing each header length in turn
changes slot 2 / slot 0 / slot 3 / slot 4 / slot 5, never slot 1.  Replacing
segment 0 changes slot 1 (and only slot 1).

### 5.2 The game's bitstream is not jxrlib's

The first segment is a raw JPEG-XR-style tile bitstream, but not the HD Photo
container that jxrlib writes:

* `imagecodecs.jpegxr_decode` rejects the segment, the record and
  `jpegxr_header + segment` (`WMP_errUnsupportedFormat` / `WMP_errFail`);
* a raw jxrlib codestream (`jpegxr_encode(...)[0x68:]`) placed at segment 0
  decodes to noise (MAE 64-120, maxdiff 255) for the original slot, an RGB
  source and a YCoCg source, at levels 0-100;
* the original segment starts `fc af b7 b8 ...`, jxrlib's starts `0b 00 01 00
  ...`; the entropy-coded layout differs;
* the game's decoder functions (`FUN_1402e3710`, `FUN_1402e3cf0`,
  `FUN_1402e4df0`, `FUN_1402e4410/4600`) are the JPEG-XR macroblock/inverse
  transform path, but they consume the game's **ISO-style** image header at
  record +0x28, not jxrlib's `II\xbc\x01` / `0xBC01` container.

No in-exe encoder was found: the retail exe has the decoder and the
`TranscodePage_JXR_DXT` transcode job (JXR -> DXT), but no encoder entry point.
The `vt_qualityJXR` cvar is not an encoder switch.

The geometry and colour transform are correct and validated independently:
`patch_vt_pages.py validate` builds the 1,366 target YCoCg slots from either
2048^2 source and compares them with the source mips.

| source | mip 0 | mip 1 | mip 2 | mip 3 | mip 4 | mip 5 | mip 6 |
|---|---|---|---|---|---|---|---|
| tinted bimage | 53.68 dB | 53.73 | 53.73 | 53.94 | 54.00 | 54.07 | 54.07 |
| baked diffuse | 54.29 dB | 54.26 | 54.24 | 54.16 | 53.85 | 53.65 | 53.40 |

Max diff is 1 (YCoCg 8-bit rounding); the diff PNGs are in
`dump/texture_import/vt_validate/`.

### 5.3 Consequence

**Diffuse-only B7 is blocked on the segment encoder, not on the geometry.**  A
replacement tile must be a bitstream the game's ISO-style decoder accepts; none
of the available Python encoders produces one.  The installer therefore takes
prebuilt raw tiles (`--tiles`) and refuses to invent them from `--source`.

## 6. Page addressing and in-place fit

`common_vmtr.pages` header:

```text
+0x00  0x77339904   file magic
+0x04  0x00000800   page-table dimension (2048 cells)
+0x0c  12           mip count
+0x14  0x00000040   record alignment
+0x18  <file size>  exact file length (3,547,940,032 in the shipped file)
```

Each record starts at a 0x40-aligned offset with `0xCABFED04`, version 4,
`x,y,mip` at +0x20, the 64-byte page header at +0x28, and the codestream at
+0x68.  There is **no per-record size field**: the length is the gap to the
next record.  The page lookup is the magic/alignment scan implemented by
`vt_extract.scan_pages`.

**Record offsets are stored** in every non-leaf record:

```text
+0x08  u32  child 0 offset / 0x40
+0x0c  u32  child 1 offset / 0x40
+0x10  u32  child 2 offset / 0x40
+0x14  u32  child 3 offset / 0x40
+0x18  u16  child 0 size / 0x40
+0x1a  u16  child 1 size / 0x40
+0x1c  u16  child 2 size / 0x40
+0x1e  u16  child 3 size / 0x40
```

The four children are the 2x2 finer-mip pages.  A repack that moves any record
must rewrite **every** link and the child size of the parent; changing a
record's size also requires updating its parent's u16.  This is mechanical and
implemented in `scripts/patch_vt_pages.py` (validated by the self-test).

`.vmtr` field 7 is `mtrCheck` (a 32-bit hash of the material name); it is not a
page offset.  `FileCache000.bin` and `FileCacheHeader.bin` are zero-filled in
this install and do not store offsets.

Therefore:

* in-place reuse only works when the new record fits the old gap; measured
  **5 / 1,366 (0.4%)** for a diffuse-only re-encode at level 90, ~2% in a
  100-page level-50 sample;
* the practical edit is a **repack**: write the records in the same order at
  0x40 alignment, rewrite every link/child size, update the file size at
  +0x18, and restart the game so its in-memory page index is rebuilt;
* no other index/repoint is needed.

## 7. Expected result

With the modded pages in place, the material stays virtual and the chapter-5
load should follow the normal baseline:

```text
Read 1324 vmtrs from ../virtualtextures/Inner_Recesses_vmtr.vmtr
...
---------- idRenderWorldLocal::SpecificationComplete ----------
  1 pages locked in ..\virtualtextures\Inner_Recesses_vmtr.pages
 0.0 seconds for FinishFeedback()
...
map loaded without GL_OUT_OF_MEMORY
```

The clothes should show the modded diffuse/normal/spec/power without any decl
or package change.
