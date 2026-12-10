# Virtual textures (VT): `.vmtr` rect index, `.pages` atlas, page decode

Summary:
- A VT material is a rectangle in a shared atlas. `virtualtextures/<atlas>_vmtr.vmtr` gives the rect; `virtualtextures/<atlas>_vmtr.pages` holds the pages. The face sheet is in `common_vmtr` at (28800, 24960), 1920 x 1920. [data]
- **Decl route chain (2026-11-21, [static]):** decl `virtualmapping`/`usevirtualmapping` → render-param block at `material+0xa0`; bind `FUN_1401cc530` (idMaterial vtable slot 17) picks class `material+0x110`, resolves the `.vmtr` record via `FUN_1402cd340`/`FUN_1402cd090` (class table `VT+0x200+class*0x438`, name hash `+0x148`) into `material+0x220`, and writes `record+0x68..0x74 = (w,h,x,y)/245760` into the `virtualMapping` param (handle `0x5c0`), overwriting the decl value — **the `.vmtr` rect wins**. `virtualPageFileName` (handle `0x5c8`) is `material+0x120` when a record exists. ~~else `"_vmtr"`; no-record branch writes `{1,1,1,1}`~~ → with **no record nothing is written** (jump `0x1401cfa77` → `0x1401cfbb1`), so the decl's own stale `virtualmapping`, `useVirtualMapping` and `virtualPageFileName` stay; the `"_vmtr"` / `{1,1,0,0}` block (`0x1401cfb54`) is the `generic*`-material path (`strncmp(name,"generic",7)` at `0x1401cf8e4`), not a no-record branch (2026-11-22, history/offatlas_2026-11-22.md). A bound record also writes `useVirtualMapping = {1,1,1,1}` (`0x1401cfaf0`), overriding the decl's `usevirtualmapping 0`; the handle is only written (4 writes), never read by CPU code. A decl-vector branch (`0x1401cf944`: both `vt_allowDevelopmentPages` and `vt_loadDevlopmentVMTRPages` 0) is not taken in retail. ~~`material+0x220` = page source~~ → `material+0x220` = the `.vmtr` **record** pointer (return value of the binder `FUN_1402cd340`). Classes: 1 = shared `common_vmtr` (`FUN_1402d4c00`), 2 = `landDefinitionFile`, 3 = per-chapter `<chapter>_vmtr` (`FUN_140087220`, page source `0x148ED03D8`, table `0x148ED03E0`). Atlas size = `(1 << (mips-1)) * 120` = 245760 for `common_vmtr`; `virtualmapping` = (w,h,x,y)/atlas. `material+0x120` is a preload-only page-file-name cache. `material+0x120` is stamped only by the preload path `FUN_1401cbab0` (from class record[1] name at `*(VT+0x7c0)`); the bind path only reads it and null interns to `""`. `.vmtr` `mtrCheck` (record `+0x28`) is parsed but never read at runtime; do not compute it for runtime edits. See `history/vt_decl_route_2026-11-21.md`.
- A page is 128 x 128 texels with a 4-texel border (120 usable). Each page record = ~~64-byte JPEG-XR header (`+0x28`) + JPEG-XR codestream (`+0x68`)~~ → 0x28-byte record head (magic, child links, x/y/mip), a 64-byte page header at `+0x28` whose fields are segment lengths, and up to seven concatenated plane segments from `+0x68`; the diffuse segment is a JPEG-like baseline block code, not a JPEG-XR codestream (2026-11-19, tew_texture_import `docs/b7_encoder.md` s.2, `b7_encoder_e1.md`, `b7_encoder_e2.md`; commits f97ed0f, 1b03935, f37d6a4). Layout: s.2.4; codec: s.4a. [static, data]
- The emulated page decoder (`FUN_1402DD2C0`, run under Unicorn) returns a `0x60000` buffer: a composed RGBA image and five 128 x 128 planes. The planes are not BCn. [static, data]
- Slot mapping (verified by a visual comparison of the stitched face at mip 2): diffuse = YCoCg plane (A = Y), normal = DXT5nm plane (X = A, Y = G), specular = R of the composed image, second plane set = blue-dominant plane, plane 4 = zero. [data; stage 1 checkpoint 1]
- There is no per-material VT override: `vt_setSource` swaps a whole atlas. [data; console_tools_check via target_survey.md s.7] ~~Editing the face therefore means rewriting 348 page records in a 3.5 GB shared atlas. Deferred.~~ → A material's look is changed by re-encoding the diffuse segment of every page in its rect and repacking the atlas (s.2.5). Proven in game on Sebastian's clothes, 1,366 pages, tinted test 2026-11-19; the real (untinted) baked-diffuse tiles also PASSED in game 2026-11-20 (TEX-T32), and a newer custom clothes sheet passed on the same route (atlas `739707...`, TEX-T39) (2026-11-19, `experiments/texture_import_tests.md` TEX-T31). ~~The face (348 pages) can use the same route; not yet done.~~ → The face (348 pages) uses the same route: built, installed and PASS in game 2026-11-24 (C6, TEX-T53) (2026-11-24, review). [in-game]
- ~~Route used for clothes instead: set `usevirtualmapping 0` in the decl, so the material stops asking the atlas.~~ → disproven as a pixel route: the first tests hung because of our `Z_FINISH` package streams (fixed with `Z_SYNC_FLUSH`, B8c loads in game), but a solid-magenta diffuse left the clothes unchanged, so the decl's map names are not sampled (in a loaded ch5 save `findImageInMaterial .../hand_p_ng` also listed no materials; TEX-T35/TEX-T36), and the material stays atlas-backed (2026-11-20, TEX-T35; `experiments/texture_import_tests.md` s.2b; `engine/resource_loading.md` s.9). The clothes route is the atlas edit above. See `pipelines/texture_import.md`.

Evidence tags as in `formats/bimage.md`. Image base `0x140000000`; `live = base + RVA`. Ghidra names are VAs.

## 1. `.vmtr` (rect index)

`virtualtextures/common_vmtr.vmtr` (`pages_format.md` s.4, target_survey s.3):

```
29                          file format version
1210                        number of vmtrs (example header from the common file)
x      y     w     h    flags  timeStamp  mtrCheck  "material name"
46080  24960 1920  1920  0      0          1456151428  "materials/plaster/hg_plaster_colored_02_ng"
```

| field | meaning | evidence |
|---|---|---|
| `x y w h` | rect in the 61440 x 61440 atlas, mip 0 pixels | [data] |
| `flags` | 0 (987 rects) or 1 (156 rects) in `common_vmtr`; probably the second VT layer | [assumption] |
| `timeStamp` | 0 in shipped files | [data] |
| `mtrCheck` | ~~32-bit hash of the material name~~ → meaning unresolved: it is **not** the engine's rolling name hash (`h = h*0x1f + byte`) for the clothes record and three others (vt_wait_analysis.md s.3.6, which calls it a page/offset field), while b7_plan.md s.6 calls it `mtrCheck` and "not a page offset" (2026-11-19, conflict kept, TEX-OI-24). Not needed to address pages and not touched by the B7 repack. The atlas lookup uses the computed rolling hash plus an exact name compare (`FUN_1402ccc70`, table at `VTsystem+0x148`) [static, vt_wait_analysis.md s.3.6] | [data] |

- All coordinates are multiples of 120 (gcd over `common_vmtr` = 120). [data]
- A material's maps (`diffusemap`, `bumpmap`, `specularmap`, `powermap`) share one rect; channels come from different planes. [data]
- Face sheet (`pl0000_head_c_ng`): `common` rect (28800, 24960, 1920, 1920). Other head rects: long coat `pl0020_head_c_ng` (26880, 19200); DLC2 ghost `dlc2_chapter3` (23040, 11520) and `dlc2_chapter4` (13440, 9600), each 1920^2. [data; target_survey s.4]
  - The default and long-coat face sheets share one UV layout but are different art (2026-11-24, pixel diff of the decoded mip-0/mip-1 sheets): `pl0000_head_c_ng` (default outfit, every chapter except the coat scenes) carries painted dirt, grazes, a forehead scrape and neck marks; `pl0020_head_c_ng` (long coat, ch1, and pl0017 ch15; ~~also pl0011 via its decl~~ → pl0011 uses its own `pl0011_face_c_ng` record (stock pixel-identical to pl0020), not the pl0020 sheet, see below and TEX-T52 (2026-11-24, review)) is the same face clean. Mean abs diff 2.76, about 2 % of texels > 20, all in the grime areas. There is one default face rect, so the grime does not progress by chapter. Edits meant to be the same on both (hair, beard) must be applied as a delta on each sheet's own stock, not by copying one sheet onto the other. [data; `head_stage\grime_check.png`, `raincoat\export\head_compare_pl0000_vs_pl0020.png`]
  - **Face records are bound by material name (2026-11-24, C5/C6).** The `.vmtr` record wins over the material decl's `diffusemap` (TEX-T44), and each Sebastian head has its own record: `pl0000_head_c_ng` (common 28800,24960; used by pl0000/pl0001/pl0018/pl0020), `pl0020_head_c_ng` (common 26880,19200; pl0017/pl0020), and `pl0011_face_c_ng` (common 26880,17280; pl0011). `pl0011_face_c_ng` is pixel-identical to the pl0020 head stock, but it is a separate record; editing only the pl0020 head leaves the pl0011 face stock (the C4 in-game result). `pl0010_face_c_ng` has no `.vmtr` record (dirt material; decl diffuse `pl0000_Head_dirt_C_NG`, no record). An edit must cover every record the mesh can bind, not the decl name. **C6 (2026-11-24)** applies the user's painted face to all three; only `pl0000_head_c_ng` adds the game's grime (ratio `pl0000 stock / pl0020 stock`; form: [pipelines/texture_import.md](../pipelines/texture_import.md) s.0f) because the two stock sheets differ only in the painted dirt/grazes/scrape. The stock teeth and tongue blocks stay stock (the source has a 3-row layout); the installer mask is the 3,141,237 px UV coverage of the sheets' meshes, so unused texels stay stock. [data, in-game; `experiments/texture_import_tests.md` TEX-T51/T52/T53; repo `docs/raincoat_import.md` s.11]
- Clothes `pl00_clothes_c_ng`: rect (26880, 26880, 3840, 3840), `virtualmapping` scale 0.015625 = 3840/245760. [data] Two different units (clarified (2026-11-25, cold-read resolver, second pass)): the `.vmtr` `x y w h` are atlas mip-0 texels (61,440 across, s.1 table) and are what the exporter uses (s.9 step 3); 245,760 is the divisor the engine applies when it writes `(w,h,x,y)/245760` into the `virtualMapping` parameter at bind (header, [static]), which is 4 x 61,440 by arithmetic; the exporter never uses that divisor.
- Damage: clothes `pl00_clothes_damage_c_ng` (23040, 19200, 3840, 3840) and skin `pl0000_damage_c_ng` (26880, 24960, 1920, 1920), both read from the `.vmtr` at lines 379 and 445 on 2026-11-20 (the 2026-11-19 checkpoint numbers are confirmed). Segments/planes: s.2.6. [data]

## 2. `.pages` file
### 2.1 File header (`SetSource`, `FUN_1402CE230`) [static]

| offset | type | value (common_vmtr) | meaning |
|---:|---|---|---|
| `0x00` | u32 | `0x77339904` | magic (checked on the object at `+0x10` after the 0x48-byte read) |
| `0x04` | u32 | `0x800` (2048) | page-table width/height in cells (power of two); see open item TEX-OI-01 |
| `0x08` | u32 | 0 | unused |
| `0x0c` | u32 | 12 | mip count (`1 << (mips-1) == page-table dim`) |
| `0x10` | u32 | `0x00555555` | format id |
| `0x14` | u32 | 0x40 (64) | ~~DXT block bytes / page granularity~~ → record alignment (records start on 0x40 boundaries; child offsets and sizes are in 0x40 units) (2026-11-19, b7_plan.md s.6) [data] |
| `0x18` | u32 | 3,547,940,032 | ~~end of page-data region (rounded down), about file size~~ → exact file length; a repack must rewrite it (2026-11-19, b7_plan.md s.6; `patch_vt_pages.py` `write_repacked` l.304, verified by `verify_b7_atlas.py`) [code, data] |
| `0x20` | u32 | `0xCABFED04` | page-record magic |
| `0x28` | u32 | 2 | constant (inferred: page-table image count) |
| `0x38` | u32 | 135, 106, 20, 90 | file-scoped line count (inferred; not needed to read pages) |

- Header padding runs to `0x80`; the first record is at `0x80`. Records are contiguous and 0x40-aligned. [data]
- Errors on load (strings): "Couldn't open '%s'", "Failed to read header", "Bad magic", "Layout version mismatch", "Failed to allocate page table image", "Failed to allocate min-LOD image". [static]

Shipped `common_vmtr.pages`: 3,547,940,032 B, 242,414 page records over mips 0-11. [data, target_survey s.2]

### 2.2 Page record

| offset | type | meaning |
|---:|---|---|
| `0x00` | u32 | magic `0xCABFED04` (little-endian: bytes `04 ED BF CA` on disk, 2026-11-17 [code, vt_extract.py l.32, scan_pages l.47]) |
| `0x04` | u32 | version / codec id: 4 in every shipped record |
| `0x08`-`0x14` | 4 x u32 LE | ~~hash-chain links~~ → child record offsets / 0x40: the four 2 x 2 finer-mip pages of this page; 0 in leaf records (2026-11-19, b7_plan.md s.6, `patch_vt_pages.py` l.5-6, l.287, l.341). Not needed for offline reads; a repack must rewrite them |
| `0x18`-`0x1e` | 4 x u16 LE | ~~link sizes at `0x18`-`0x24`~~ → child record sizes / 0x40, one per child link; `0x20` onward is page X/Y/mip, not a size (2026-11-19, same sources) |
| `0x20` | u16 | page X |
| `0x22` | u16 | page Y |
| `0x24` | u16 | mip (0-11) |
| `0x28` | 64 B | ~~JPEG-XR page header~~ → page header: QP bytes, flags, segment-length table, fallback colours (big-endian multi-byte fields; s.2.3, s.2.4) |
| `0x68` | ... | ~~JPEG-XR codestream~~ → plane segments, concatenated in header order, then zero padding to the next 0x40 boundary; segment 0 is the diffuse (s.2.4) |

Record size = next record offset minus this offset. [data, pages_format.md s.3]

### 2.3 Page header (`+0x28`, 64 bytes; ~~JPEG-XR page header~~ → the fields are QP bytes and segment lengths, see s.2.4, 2026-11-19)

| offset | type | meaning |
|---:|---|---|
| `+0x00` | u8[6] | ~~colour-transform bytes~~ → QP bytes: byte 0 = diffuse Y QP, byte 1 = diffuse chroma QP, bytes 2-5 for the other segments; shipped `5A 5A 5A 5A 64 5A` (90, 90, 90, 90, 100, 90) (2026-11-19, b7_encoder_e2.md s.3, b7_encoder_e3.md s.2) |
| `+0x06` | u8 | flags: bits 0-1 output shift; bit 2 "one tile" (`0x04`); bit 3 second plane set (`0x08`) |
| `+0x08` | u16 BE | ~~bit offset of plane 0~~ → length of an optional extra alpha plane (decoded to `out+0x10400`); 0 on all 1,366 clothes pages |
| `+0x0a` | u16 BE | ~~bit offset of plane 1~~ → **byte length of segment 0 = diffuse** (0 = no diffuse segment) |
| `+0x0c` | u16 BE | ~~bit offset of plane 2~~ → byte length of segment 1 |
| `+0x0e` | u16 BE | ~~bit offset of plane 3~~ → byte length of segment 2 |
| `+0x10` | u16 BE | ~~bit offset of plane 4~~ → byte length of segment 3 (not the diffuse) |
| `+0x14`, `+0x18`, `+0x1c` | u32 BE | ~~byte lengths of extra (sub-sampled) plane data~~ → byte lengths of segments 4, 5, 6 |

Correction of the five rows above: they are segment lengths, not bit offsets (2026-11-19, b7_encoder.md s.2, decoder trace `_scratch/map_fields2.py`; commit f97ed0f) [static, data]. Segment-to-slot map: s.2.4.
| `+0x30`-`+0x3d` | 4 x 4 B | fallback RGBA colours for absent planes |

- Byte swap before decode: `FUN_1402D9060` swaps 8<->9, a<->b, c<->d, e<->f, 10<->11 (u16) and reverses the u32 words at 0x14, 0x18, 0x1c. [static, data]
- Common mip 0 (181,596 pages): 4 non-zero ~~plane offsets~~ → segment-length fields (2026-11-19, s.2.4) in 145,116; 3 in 17,480; 2 in 13,817; 1 in 4,917; 0 in 266 (constant pages). [data]
- Face rect pages: 4 non-zero segment-length fields, flags `0x04` ("one tile"), not `0x08`. [data]

### 2.4 Page record layout as used by the B7 encoder (2026-11-19)

Sources: tew_texture_import `docs/b7_plan.md` s.6, `b7_encoder.md` s.2, `b7_encoder_e2.md` s.3-4, `b7_encoder_e3.md` s.2; `scripts/patch_vt_pages.py`, `tew_page_encoder.py`. Commits d05c839, f97ed0f, f37d6a4, 57719f1. Static reading of `FUN_1402dd2c0` plus decoder-as-oracle tests under `tew_page_emu`. [static, data]

| offset (record) | type | field |
|---:|---|---|
| `+0x00` | u32 LE | magic `0xCABFED04` |
| `+0x04` | u32 LE | version 4 |
| `+0x08`..`+0x14` | 4 x u32 LE | child record offsets / 0x40 |
| `+0x18`..`+0x1e` | 4 x u16 LE | child record sizes / 0x40 |
| `+0x20`, `+0x22`, `+0x24` | u16 LE | page x, y, mip |
| `+0x28` | 64 B | page header (byte-swapped by `FUN_1402d9060` before decode) |
| `+0x68` | ... | segments, then zero padding to 0x40 |

Page header fields (offsets relative to `+0x28`):

| field | meaning | decoder routine | output slot |
|---|---|---|---|
| `+0x00`, `+0x01` | diffuse QP (Y, chroma); the only consumers of bytes 0/1 (`FUN_1402dd2c0` passes `*p, p[1]` to `FUN_1402e2060` before segment 0) | | |
| `+0x02`..`+0x05` | QP bytes for the other segments | | |
| `+0x06` | flags: bits 0-1 output shift, bit 2 one tile (`0x04`), bit 3 second plane set (`0x08`) | decoder branches | |
| `+0x08` | length of optional extra alpha plane | `FUN_1402e25f0` | `out+0x10400` |
| `+0x0a` | length of segment 0, offset 0 | `FUN_1402e3060` | **slot 1 = YCoCg diffuse**, decoded last |
| `+0x0c` | length of segment 1 | `FUN_1402e2930` | slot 2 |
| `+0x0e` | length of segment 2 | `FUN_1402e2d20` | slot 0 (composed) |
| `+0x10` | length of segment 3 | `FUN_1402e25f0` | slot 1 temporarily, then expanded into slot 2; overwritten by segment 0 |
| `+0x14` (u32) | length of segment 4 | `FUN_1402e2d20` | slot 3 |
| `+0x18` (u32) | length of segment 5 | `FUN_1402e22f0` | slot 4 |
| `+0x1c` (u32) | length of segment 6 | `FUN_1402e2930` | slot 5 |
| `+0x30`..`+0x3d` | fallback RGBA colours for absent planes | | filled slots |

Segment `k` starts at `+0x68 + sum(len(0..k-1))`. The slot order and the YCoCg layout of slot 1 are in s.4; the diffuse codec is s.4a.

- **No size field per record.** Record size is the gap to the next 0x40-aligned record. [data]
- **No persisted page directory.** The engine finds pages by scanning records at load (as `vt_extract.scan_pages` does) and rebuilds its page table in memory; the stored child links are the only offsets in the file. `.vmtr` is not changed by a repack, and `FileCache000.bin` / `FileCacheHeader.bin` are zero-filled in this install and hold no page offsets. Restart the game after a repack. [data; b7_plan.md s.6; in-game: the repacked atlas loaded normally on 2026-11-19, TEX-T31]
- 16 mip-0 clothes pages have `+0x0a == 0` (no diffuse segment; the slot comes from the fallback colour). The B7 tools leave them unchanged. [data, b7_encoder_e3.md s.1]

### 2.5 Repack rules (B7)

1. Change only segment 0: `new = rec[:0x68] + seg + rec[0x68+old_len:]`, set `+0x0a = len(seg)`, write the new QP into header bytes 0/1, pad with zeros to 0x40. Flags, fallback colours, the other lengths and segments stay byte-identical; decode then changes slot 1 only. [data, b7_encoder_e2.md s.4, b7_encoder_e3.md s.2]
2. In-place fit is rare (5 of 1,366 pages at QP 90), so the file is rewritten: all 242,414 records in their original order, 0x40-aligned, contiguous from `0x80` to EOF. [data, b7_plan.md s.4]
3. Rewrite every record's four child offsets and four child sizes for the new layout, and the file length at header `+0x18`. [code, `patch_vt_pages.py` `write_repacked`]
4. Verify: re-scan the record set and keys, check every link points at a live record and matches its child size, decode changed and unrelated pages (`verify_b7_atlas.py`). [code]
5. Atlas growth for the clothes rect at QP 100: +6,050,176 B (tinted tiles), +7,886,528 B (real tiles). [data, b7_encoder_e3.md, b7_real.md]

### 2.5a Second albedo (segment 4, slot 3) and the coat wet blend (2026-11-23)

Only the long coat (`pl0020_coat_c_ng`, common `28800,17280`) has a real
**segment 4**: header field `+0x14` gives its length, and the decoder writes it
to **slot 3** as a second albedo. It is not a BCn plane; it uses the same 4:2:0
block code as the diffuse (`tew_page_encoder.parse_segment`), decoded to RGB
with the YCoCg transform `R = Y + U - V + 128`, `G = Y + V + 128`,
`B = Y - U - V + 128` (least-squares on a coat page: mean error 0.05-0.08, max
2). The QP byte is header byte **5** (`+0x2d`). Re-encoding the decoded slot 3
reproduces it at **58.26 dB / max 3**; every other QP-byte candidate fails
(13 dB or worse). `encode_slot3` writes it; segment 4 is decoded to RGB, so the
encoder feeds **unbiased** Co/Cg (the diffuse slot 1 feeds Co/Cg + 128).
[static, data; `$CC/tew_texture_import/docs/raincoat_import.md` s.2b]

The coat's decl is `lppalbedocharacterwithspec_wetblend`; the compiled HLSL
blends `ConvertAlbedo(YCoCg)` (slot 1) with the slot-3 RGB by the global
`clothingwetness.y` parameter, and the specular x/z by `clothingwetness.x`.
The slot-3 alpha (mean 127, std 20) is **not** referenced by the program. The
console command `changeWetness <target> <seconds>` (`0x140266E90`) sets the
parameter, and the engine runs `changewetness 0 0` on Game Shutdown. Chapter 1
has `i_rain_1..5` emitters; chapter 5 has none. The Part B diagnostic tint (red
dry, green wet) passed in game in chapter 1, so both segments are visible and
the blend responds. [static; in-game; `docs/raincoat_import.md` s.2a, s.2b]


### 2.6 Damage rects and multi-rect repacks (2026-11-20)

Sebastian's damage materials use two more rects in `common_vmtr`:

| material | rect (x,y,w,h) | pages mips 0-6 | pages with no diffuse segment |
|---|---|---|---|
| `pl00_clothes_damage_c_ng` | 23040, 19200, 3840, 3840 | 1,366 | 16 |
| `pl0000_damage_c_ng` | 26880, 24960, 1920, 1920 | 1,366 | 16 |

- The clothes damage rect's **diffuse segment (segment 0) is byte-identical to the
  clean clothes rect** at 26880,26880, and so are segments 1, 2 and 5; segments 3,
  4 and 6 differ (4 missing on 52 mip-0 pages; 89 mip-0 pages carry flags `0x0C`).
  The exported maps are therefore identical: `_d`, `_n` and `_s` hash equal. [data,
  `dump\texture_import\damage\page_segment_diff.json`, 2026-11-20]
- What differs is in the other planes: slot 0 A is a **binary 0/255 cut-out**
  (405,494 texels = 2.75 % of the rect, ragged torn-cloth edge; 0 texels inside the
  clean submeshes' UVs), slot 0 G is a constant 54 (was the power plane), slot 3
  and slot 5 are flat per-island fills. Decl evidence: 4/4 damage decl variants ship
  `covermap`, 0/6 clean variants do, and the damage variant drops `usematerialmap`
  and sets `usepowerfrommaterialmap 1`. [data, 2026-11-20]
- The **skin damage** rect (`pl0000_damage_c_ng`) is a different picture: blood,
  gouged wound decals and stump caps on the head/limb sheet (99.7 % different from
  `pl0000_head_c_ng`). [data, 2026-11-20]
- `patch_vt_pages.py install` now takes repeated `--pair X,Y,W,H=DIR` and applies
  several rects in **one repack** from the original atlas; it prints a per-rect,
  per-segment identity count (segments 1-6 must stay byte-identical, only segment 0
  and the QP bytes change). `make_b7_tiles.py --rect/--mask/--base` builds a
  two-layer (masked) mip chain: each layer is filtered only over its own texels, so
  the mod colour cannot bleed into the shipped art at lower mips. `verify_b7_atlas.py
  --pair` verifies several rects, checks slot 0 alpha explicitly, and reports a mip-0
  PSNR and the max step across page seams. [code, 2026-11-20]

## 3. Page geometry

| item | value | evidence |
|---|---|---|
| page | 128 x 128 with 4-texel border, 120 usable | [data] [static: 0x60000 buffer, stride 0x200] |
| atlas `common_vmtr` | 61440 x 61440 px = 512 x 512 pages at mip 0 | [data] |
| grid at mip m | 512 >> m per axis (max page x/y per mip observed: 255 at mip 1, 127 at mip 2 ... 0 at mip 11) | [data] |
| page at (mip, x, y) | exactly one record per (mip, x, y) in the file; the layer index is not stored | [data] |
| validation | `title_vmtr` (83 materials): required page set equals present page set at every mip (1091/1091 at mip 0 ...) | [data] |

Face rect (1920^2) pages per mip (target_survey s.3):

| mip | page grid | pages | bytes |
|---:|---|---:|---:|
| 0 | 16 x 16 | 256 | 3,868,224 |
| 1 | 8 x 8 | 64 | 990,272 |
| 2 | 4 x 4 | 16 | 243,584 |
| 3 | 2 x 2 | 4 | 67,840 |
| 4-11 | 1 x 1 each | 8 | 206,528 |
| total | | 348 | 5,376,448 |

Top-mip page positions for the face: x 240-255, y 208-223. First mip-0 record at file offset 1,290,566,656 (size 11,200); mip-0 record sizes min 2,112, median 15,584, max 25,472. [data]

## 4. Decode: page to planes (~~JPEG-XR page~~ → the diffuse segment is a JPEG-like block code, s.4a; the other segment codecs are not documented, 2026-11-19)

Entry point (`FUN_1402DD2C0`, preferred) [static]:

```c
void FUN_1402dd2c0(const uint8_t *jxr_page_header,  // record + 0x28 (after byte swap)
                   const uint8_t *jxr_codestream,   // record + 0x68
                   uint32_t       codestream_size,  // record_size - 0x68
                   uint8_t       *out_planes);      // 0x60000 bytes
```

Output layout:

| offset | content (verified on face mip 2) |
|---:|---|
| `+0x00000` | 128 x 128 RGBA8 composed image; R = specular (mean 14.86 for clothes slot) |
| `+0x10000` | slot 1, YCoCg diffuse plane: R = Co (+128 bias), G = Cg (+128 bias), A = Y, B = 0. Diffuse is recovered from this block. Decoded from segment 0 (s.2.4) at **4:2:0**: one Co and one Cg sample per 2 x 2 texels (2026-11-19, b7_encoder_e2.md s.6). |
| `+0x20000` | DXT5nm normal plane: X = A, Y = G (green is flipped to OpenGL on export) |
| `+0x30000` | second plane set (blue-dominant plain-RGB normal-like; correlates with the normal at G -0.90) |
| `+0x40000` | unused (zero on the face and clothes sample) |
| `+0x50000` | constant fallback colours (255 / 54) |

Naming note: `pages_decoder_api.md` calls `+0x10000` "plane 0 (luma)" and `target_survey.md` calls it "block 1". Same offset, two labels. ~~Open item TEX-OI-05.~~ → the KB and the B7 docs use **slot n = `out + n*0x10000`**, so `+0x10000` is slot 1 (2026-11-19; TEX-OI-05 closed).

### 4a. Diffuse segment codec (segment 0) [static, data]

Sources: tew_texture_import `docs/b7_encoder_e1.md`, `b7_encoder_e2.md`, `b7_encoder_e3.md`; `scripts/tew_page_encoder.py` (constants l.19-34, `qp_scale` l.196, `quant_table` l.207). Commits 1b03935, f37d6a4, 57719f1. Exe addresses are VAs in the retail Epic build (`EvilWithin.exe`, 39,395,328 B, 2025-02-25); rows in `registries/exe_addresses.csv`. Validated: parsing the shipped segment 0 and reconstructing through the decoder routines reproduces `tew_page_emu` slot 1 exactly (`_scratch/recon.py`), and 1,350 re-encoded pages decode in the game decoder and in game (TEX-T31).

- **Container**: none. Raw block data from `record+0x68`, length `+0x0a`, read **MSB-first**. No tile header, no HD Photo / JPEG-XR container. A jxrlib codestream placed there decodes to noise (MAE 64-120) and `imagecodecs.jpegxr_decode` rejects the segment. Shipped segments start `fc af b7 b8 ...`. [data, b7_encoder.md s.3]
- **Macroblock**: 16 x 16 texels = six 8 x 8 blocks in the order `Y0 Y1 Y2 Y3 U V` (Y0 top-left, Y1 top-right, Y2 bottom-left, Y3 bottom-right). One U and one V block cover the whole macroblock, i.e. **4:2:0**; `FUN_1402e4410` expands each chroma sample to a 2 x 2 cell. A 12-block (4:4:4) branch exists in `FUN_1402e3710` but is dead: `FUN_1402e1f00` hardcodes the state format field `+0xc = 1`. A 128 x 128 page is 8 x 8 macroblocks. [static, data]
- **DC**: Huffman category 0-11 (`FUN_1402e3b70`) plus that many extra bits (`FUN_1402e3c30`); the value coded is `dc - prev`. Three **persistent** predictors (Y, U, V; decoder state `+0x198`, `+0x19c`, `+0x1a0`) start at 0 and carry across blocks and macroblocks. [static]
- **AC**: scan order from `DAT_1415b7b60` (the ordinary JPEG zig-zag). Symbols `(run << 4) | size` with `size` extra bits, `0xF0` = 16 zeros, symbol 0 = end of block. The AC tables cover run 0-15 x size 1-10, so coefficients must stay within +/-1023. Block reader: `FUN_1402e3cf0`. [static, data]
- **Huffman tables** (counts, symbols) read from the exe: Y DC `0x1415B7FD0` / `0x1415B7FE8`; Y AC `0x1415B8020` / `0x1415B8050`; chroma DC `0x1415B7FF8` / `0x1415B8010`; chroma AC `0x1415B8038` / `0x1415B8100`. Y blocks use the Y tables, U and V the chroma tables. Example: Y AC EOB = `1010`, chroma AC EOB = `00`. [static]
- **Dequantisation** (`FUN_1402e1f30` scale, `FUN_1402e1f60` table, built via `FUN_1402e2060`): `scale = 5000 // qp` for `qp < 50`, `(100 - qp) * 2` for `50 <= qp <= 100`; `factor = ((scale * 0x8f5d) >> 16) + 2 * scale`; `dq[i] = clamp((base[i] * factor) >> 16, 1, 255)`. Base matrices: Y `DAT_1415b7870`, chroma `DAT_1415b78f0`. QP 90 gives `scale 20, factor 51`; QP 100 gives `scale 0`, so every entry clamps to 1 (finest quantiser the format allows). [static, data]
- **Transform**: `FUN_1402e4df0(coef, quant, out)` multiplies by the dequant table and applies an integer 8 x 8 core transform; measured as a 64 x 64 matrix, DC column constant 256, scale `1/2048`. The encoder inverts it by least squares (`cq = round(2048 * pinv(T * dq) * p)`); the matrix is embedded in `tew_page_encoder.py`. [static, data]
- **Sample offsets**: Y samples get +128 from the decoder; chroma samples are written as decoded, so the 128 bias of Co/Cg is carried by the coefficients. For a DC-only block: `slot1.R = 3/8 * U_dc`, `G = 3/8 * V_dc`, `A = 128 + 3/8 * Y_dc`. [data, b7_encoder_e1.md s.3]
- **Quality ceiling**: 4:2:0 chroma limits a full-resolution target to about 40-47 dB on detailed pages even at QP 100 (largest per-texel error 31-41 at sharp chroma edges); re-encoding a decoded shipped page gives 55-77 dB. [data, b7_encoder_e2.md s.6, b7_encoder_e3.md s.5, b7_real.md s.3]

Slot / map summary:

| map | source | how recovered | status |
|---|---|---|---|
| diffuse | `+0x10000` YCoCg (A = Y) | `make_diffuse` (YCoCg to RGB) in `vt_extract.py` | matches the export; in-game match not checked |
| normal | `+0x20000` DXT5nm (X = A, Y = G) | `make_normal`, Z rebuilt, green flipped to GL | in-game match not checked |
| specular | composed R (`+0x00000`, R) | `_s.png` (README calls it "tentative") | consistent with the stitched mip-2 comparison; game-pixel check (`TestVMTR`) not run |
| power | composed G (assumed) | clothes writer | assumed; original `powermap` unshipped |
| diffusemap2 / bumpmap2 (N2, N3) | second plane set | not separately visible in clothes sample (JXR flag `0x08` not set) | assumed; clothes N2/N3 written flat |

Verified by: `survey/vt_page_mip2.png` (stitched mip-2 diffuse, normal, spec at 480 x 480), which reproduces face, ears, teeth, tongue and hairline. [data]

## 5. Transcode (engine path, not used offline)

`TranscodePage` (`FUN_1402DE870`, job struct 0xA8 bytes built by the page loader `FUN_1402D9240`). Codec at `+0x24`:

| codec | action |
|---:|---|
| 1 | `FUN_1402DCF80` compose already-RGBA page |
| 2 | `FUN_1402DCC80` + `FUN_1402DDAA0` upsample from a coarser page |
| 4 | `FUN_1402DD2C0` ~~JPEG-XR decode~~ → page decode (segment table, s.2.4; diffuse codec s.4a) (the usual case) |
| 5 | `FUN_1402DDEC0` DCT (JPEG) decode |

After decode, mips are built with `FUN_140219520` (128 x 128 resample). [static]

JXR to DXT jobs (`TranscodePage_JXR_DXT` `FUN_140216C90`, upsample variant `FUN_1402187D0`), branched on the layer mask `p[0]`:

| bit | output | encoder (static) | role |
|---|---|---|---|
| `& 1` | output 0, 16 B/block | `FUN_1402E9020` (BC1, RGB) | diffuse |
| `& 2` | output 1, 16 B/block | `FUN_1402E99F0` (BC5, 2-channel) | normal |
| `& 4` | output 2, 16 B/block | `FUN_1402E95E0` (BC4 / DXT5) | specular / power |

Encoder `FUN_1402E8CC0` is the DXT alpha-path block encoder. [static, I]

The game transcodes planes to DXT only at upload. Offline tools decode planes and never call the transcode path. [data]

## 6. Decoder and emulator (`tew_map_export/scripts/`; the root `pages_emu/` copy is older, do not use it)

Files (copies in `reference_code/`): `tew_page_emu.py` (Unicorn wrapper: maps the exe, sets up stack, TEB and stubs; calls `0x1402DD2C0` after `swap_header`), `vt_extract.py` (batch, resumable, multi-process extractor), `decode_all.py`, `make_out.py`, `stitch.py`. Usage: `README_vt_extract.md` in both `tew_map_export/docs/` and `pages_emu/` (identical text). [data]

- Install: CPython 3.9+ (64-bit) with `unicorn pefile numpy pillow`. [data]
- Dry run, smoke test, mip 0 and mip 1 runs: commands in the README. Index cache `_index/*.index.npz` is rebuilt when the `.pages` size or mtime changes. [data]
- Outputs per material: `<name>_d.png` (diffuse), `<name>_n.png` (normal), `<name>_s.png` (specular, "tentative"), `manifest.jsonl`, `name_map.jsonl`. Missing pages are filled grey or flat normal and counted. [data]
- Speed: about 25-35 ms per page per worker, plus about 10 s startup per worker. 473 materials are about 91k pages at mip 0, about 23k at mip 1. Mip 0 of the 7680^2 atlas materials needs 2-3 GB RAM per worker. [data]
- `pages_index.py` (reader): scans `0xCABFED04` records, checks version 4 and mip < 12 (its comment; `vt_extract.py` accepts mip < 16, see K18 in s.9 step 1), and reports which pages a `.vmtr` rect needs at a given mip. Referenced in `pages_format.md` s.6; not in the `pages_emu/` listing. [data]

## 7. RE function names (`pages_re_names.md`, Ghidra 12.1.4, REA 6.8.0)

Symbols: the exe references PDB `Zweid3d64_NGShippingRetail.pdb` (GUID 5be304d1-0d94-44bf-ad98-96ec5f3e2f7f, age 10), but Ghidra could not load it. Names are analyst names. Confidence O = observed, I = inferred. Full list with addresses is in `registries/_parts/tex__exe_addresses.csv`.

| VA | name | conf |
|---|---|---|
| `0x1402CE230` | `idVirtualTexture::SetSource` | O |
| `0x1402D9240` | page load / GPU page-table dispatch | O |
| `0x1402D8BD0` | page prefetch / request builder | O |
| `0x1402D1FF0` | VT cache-populate benchmark ("%1.2f seconds to populate virtual texture cache") | O |
| `0x1402D9060` | JPEG-XR page-header byte swap | O |
| `0x1402DE870` | `TranscodePage` | O |
| `0x1402DD2C0` | `JXR_DecodePage_RGBA` | O |
| `0x1402DDEC0` | `DCT_DecodePage` | O |
| `0x140216C90` | `TranscodePage_JXR_DXT` | O |
| `0x1402187D0` | `TranscodePage_JXR_DXT_upsample` | O |
| `0x1402E02D0` | `TranscodePage_DCT_DXT` | O |
| `0x140D6FCA0` | `RegisterJobName` | O |
| `0x14027D2A0` | `TestVMTR` handler (9.7 KB; command registered from `0x14145A010`) | I |
| `0x141459800` / `0x141459850` | cvars `r_testVMTR` / `r_testVMTRLod` | O |

Ground-truth tool `TestVMTR` (with `r_forceFullVirtualTextureLoad 1` and a screenshot) is documented but has not been run. [static; not run]

## 8. Open points

- Header `0x04` = 2048 is "page-table dim" (`1 << (mips-1)` = 2048 at 12 mips), but the observed page grid is 512 at mip 0. Interpretation unresolved. TEX-OI-01.
- Plane 2 (second plane set, `+0x30000`) is not decoded into `diffusemap2` / `bumpmap2`. TEX-OI-02.
- Power = composed G is assumed. TEX-OI-03.
- Specular = composed R is unconfirmed against game pixels (`TestVMTR` not run). TEX-OI-04.
- Engine per-material override does not exist (`vt_setSource` whole-atlas only). ~~Face edit needs a whole-atlas replacement or 348 record rewrites.~~ → The face edit is the B7 route on the face rect (348 pages, s.3): re-encode segment 0 and repack (2026-11-19, s.2.5). ~~Not yet built.~~ → Built, installed and PASS in game 2026-11-24 (TEX-OI-06 closed, TEX-T53) (2026-11-24, review). TEX-OI-06.
- Segment codecs other than the diffuse (normal, spec/power, second plane set) are not documented, so B7 changes the diffuse only. [data]
- ~~`mtrCheck` meaning (s.1): conflict between vt_wait_analysis.md and b7_plan.md. TEX-OI-24.~~ → closed 2026-11-21: `mtrCheck` is never read at runtime (TEX-OI-24; history/vt_decl_route_2026-11-21.md).
- **Decl route closed for VT characters (2026-11-22, [static, in-game]).** The clothes' albedo and depth-fill programs sample only atlas pages, spare maps and the materialmap; ~~no compiled pixel program in `common` samples `diffusemap`/`bumpmap`/`specularmap`~~ → no compiled pixel program in **any** package samples them (2026-11-27 full-install census: 0 of 1,349 pixel programs across all 29 packages; only `common`/`init`/`p1` ship programs at all; `history/offatlas_2026-11-22.md` addendum). B9 needs no separate run: test-register row 13 already combined the flag-0 decl and the hidden record, and the static model reproduces its result. (bake inputs; see `formats/decl_material.md` s.3). B7 (atlas re-encode) is the only pixel route; normal/spec mods need encoders for the other atlas segments (TEX-OI-37). Untried research option B10: TEX-OI-34.

- **A transplanted mesh draws from the atlas its host binds (2026-12-09).** Leslie's eye material `pl3110_eye_c_ng` is a rect in the chapter atlas; put on the player body (`pl0000_ng`), which binds the `common` atlas, it drew black. The body-swap build overrides it to the stock common `pl00_eye_c_ng` (fix not yet tested in game). The exact binding rule (which atlas a draw samples, chosen per mesh or per material) is not located. [in-game black; assumption for the rule; pipelines/body_swap.md s.8, CHR-O50]

## Corrections made in this file

- 2026-11-19 (tew_texture_import B7 work, commits d05c839, f97ed0f, 1b03935, f37d6a4, 57719f1): page header `+0x08`..`+0x1c` are segment lengths, not plane bit offsets; record `+0x08`..`+0x1e` are child offsets and sizes, not hash-chain links; header `+0x18` is the exact file length; `+0x00`..`+0x05` are QP bytes; the diffuse segment is a JPEG-like 4:2:0 block code, not JPEG-XR (s.2.3, s.2.4, s.4a).
- ~~"field +0x10 replacement gives an exact diffuse" (repo, cabd7fc)~~ → false positive: segment 3 (`+0x10`) is overwritten by segment 0 (`+0x0a`), so the test compared an untouched slot 1 (2026-11-19, b7_plan.md s.5.1, d05c839). Not previously stated in the KB; recorded so it is not repeated. `registries/bugs_fixed.csv` TEX-BUG-03.
- ~~"12 macroblocks per block" / 12-block macroblock (repo b7_encoder.md s.2)~~ → six 8 x 8 blocks per 16 x 16 macroblock (4 Y + U + V); the 12-block branch is dead (2026-11-19, b7_encoder_e1.md s.1, b7_encoder_e2.md s.6).
- ~~diffuse QP selector is header byte `+0x02` (repo b7_encoder.md s.2)~~ → diffuse QP is bytes 0 (Y) and 1 (chroma) (2026-11-19, b7_encoder_e2.md s.3, b7_encoder_e3.md s.2).
- ~~clothes rect is 1,371 pages (early b7_plan draft)~~ → 1,366 pages; the inclusive boundary test pulled in five outside pages (2026-11-19, b7_plan.md s.1).

- ~~`pages_decoder_api.md` s.5: "not yet fully mapped to diffuse/normal/spec"~~ → mapped by the stage 1 visual check on the face (2026-11-17, `target_survey.md` s.5.2; `vt_page_mip2.png`). The engine transcode-side plane assignment (bit 0/1/2 of `p[0]`) is still as documented in s.5 above.
- ~~`README_vt_extract.md`: `_s.png` "TENTATIVE, unconfirmed"~~ → still tentative for the game (no `TestVMTR` run), but consistent with the stitched-page comparison (2026-11-17).

## Sources

- `$CC/tew_map_export/docs/pages_format.md`, `pages_decoder_api.md`, `pages_re_names.md`, `pages_decoder_ghidra_plan.md` (not read in full; referenced for plan only), `README_vt_extract.md`
- `$CC/pages_emu/README_vt_extract.md`, `tew_page_emu.py` (head), `vt_extract.py` (head)
- `$CC/re_evidence/` (file list and headers: `0x2ce230`, `0x2d1800`, `0x2d1ff0`, `0x2d8bd0`, `0x2d9060`, `0x2d9240`, `0x2dd2c0`, `0x2ddec0`, `0x2de870`, `0x216c90`, `0x2187d0`; headers contain REA metadata only; function bodies not read)
- `$CC/tew_texture_import/docs/target_survey.md`, `bimage_assets.md`
- `$KB/history/claude_project/texture_import_checkpoint1.md`, `texture_import_stage1_agent_prompt.md`

## 9. Exporter extraction steps (2026-11-17)

Sources: `tew_map_export/scripts/vt_extract.py`, `pages_index.py`, `tew_page_emu.py`, `export_chapter.py` (mip choice). [code] unless marked.

1. **Record scan** (`scan_pages` l.43-102). Look for the LE bytes of `0xCABFED04`. Accept a hit when: offset >= 0x80;
   offset % 0x40 == 0; LE u32 at +4 == 4; LE u16 x at +0x20, y at +0x22, mip at +0x24 (mip < 16, x and y < 4096).
   Record size = next accepted offset minus this offset; the last record ends at EOF. (`pages_index.py` uses mip < 12 in
   its comment and checks the same bytes.) The exporter filter (`vt_extract.py` `scan_pages`) is mip < 16; the `pages_index.py` comment says mip < 12 and its header lists mips 0..11. Both read the same record bytes, so the bound is a looser filter, not a second format (K18, 2026-11-17).
2. **Index cache**: `<atlas>_vmtr.index.npz` keyed on `(INDEX_VERSION 1, .pages size, int mtime)`
   (`load_or_build_index` l.109-126). The map is `(mip, x, y) -> (offset, size)`.
3. **Rect to pages** (`page_range` l.141-143). Page length at mip m is `s = 120 << m` mip-0 texels. Then
   `px0 = rx // s`, `px1 = (rx+rw-1) // s`, and the same for y. A missing `(px,py)` at that mip is a missing page
   (grey fill, counted).
4. **Decode one page** (`tew_page_emu.decode_page` l.149-158). Header = `rec[0x28:0x68]`, byte-swapped by `swap_header`
   (l.15-21: swap bytes 8/9, 10/11, 12/13, 14/15, 16/17; reverse the 4-byte words at 0x14, 0x18, 0x1C). Codestream =
   `rec[0x68:]`. The game's decoder at VA `0x1402DD2C0` writes a 0x60000-byte output (six 0x10000 slots of 128x128 RGBA).
   The decoder runs under Unicorn from a PE image of `EvilWithin.exe`. **The JPEG-XR bitstream is not re-implemented anywhere; the game's own routine is emulated** (B1 resolved 2026-11-17, see s.9 step 4a). Code: [reference_code/tew_page_emu.py](../reference_code/tew_page_emu.py), [reference_code/vt_extract.py](../reference_code/vt_extract.py).
4a. **Emulator facts** (B1 resolved 2026-11-17, `reference_code/tew_page_emu.py`). Nothing here decodes JPEG-XR in Python.
   - Needs `EvilWithin.exe` from the game root (not in the KB). `Emu(exe)` maps every PE section at the image base, adds an 8 MiB stack, a TEB, and one stub per import (`STUB_BASE`).
   - Only `memset`, `memcpy` and `memmove` imports are emulated. Any other import sets a fault (`import called: <name>`); the page is then counted as failed (`pages_failed`) and filled grey or flat normal.
   - `init_statics` runs the function pointers in the CRT `.CRT$XCU` table between `0x141539af0` and `0x14154aa00` before any decode, so the SSE constant tables used by the JXR helpers are filled. Initialisers that fault are skipped. Without it the decode was not run in this pass; effect of skipping it is untested.
   - Header: `swap_header` (Python) by default; `swap_emulated` runs the game's swap routine at `0x1402D9060` when `use_emulated_swap` is set. Both are checked equal by the self-test in `tew_page_emu.py`.
   - Call: `DECODER` at `0x1402DD2C0` with `rcx = header (HDR)`, `rdx = codestream (CS)`, `r8 = len(codestream)`, `r9 = out (0x60000)`. Output read back as six 128 x 128 RGBA slots.
   - Cost: about 25 ms per page after about 10 s startup per worker (s.8 above).
   - Status: an offline rebuild works wherever `EvilWithin.exe` and `unicorn` + `pefile` are present. The route is emulation, not a standalone decoder. G31 closed on this basis.
5. **Crop** each slot to the 120 core texels (4-texel border removed on all sides, `BORDER = 4`, l.287-292).
6. **Mosaic and crop** (l.291-302). Core `(px-px0, py-py0)` goes at `*120`. The rect starts at `(rx >> m) - px0*120`
   and is `ceil(rw/2^m)` by `ceil(rh/2^m)`. Missing pages are masked.
7. **Channels**
   - Diffuse, slot 1: `Co = R-128`, `Cg = G-128`, `Y = A`; `t = Y - Cg`; out `R = t + Co`, `G = Y + Cg`, `B = t - Co`;
     clip to 0..255 (`make_diffuse` l.181-187).
   - Normal, slot 2: `X = A`, `Y = G`; `Z = sqrt(max(0, 1 - X'^2 - Y'^2))` with `X' = A/255*2-1`, `Y' = G/255*2-1`.
     Out `R = A`, `G = 255 - G` (inverted, unless `--normal-dx`), `B = (Z*0.5+0.5)*255` (`make_normal`, `_normal_band`
     l.193-213). Missing pages: `(128,128,255)`.
   - Specular, slot 0 R channel, grey PNG (l.311). Missing: 128.
   - Not written: power (composed G), second plane set (`diffusemap2`, `bumpmap2`). `[vt_extract.py l.305-311]`
   - **Character coverage masks use a different fill (2026-11-29 char_03 comparer; [code `tew_character_export/scripts/decode_vt_coverage.py` `decode_alpha` l.73-81; data: fresh 2026-11-29 reference]).** The mask mosaic starts as `np.zeros(..., np.uint8)`, and a page missing at the requested mip writes **0 into alpha (channel 3)**; it is not the 128 fill that `vt_extract.py` uses for diffuse and spec. The 128 fill applies only to `vt_extract.py`'s diffuse/spec/normal outputs above. A coverage rebuild must use 0 for missing pages (the cut gate's `alpha < 128` test would otherwise read a missing page as transparent).
8. **Mip**: `--textures half` is mip 1; `full` is mip 0 (`export_chapter.py` l.813). Mip 1 uses `120 << 1 = 240` texels per page.
9. **Output names**: `unique_names` (`safe_name` escapes `<>:"|?*%` and control characters as `%XX`, trims trailing dots and
   spaces, adds `~N` on a case-insensitive clash), then `<name>_d.png`, `<name>_n.png`, `<name>_s.png` (l.146-175).
   **Mismatch**: the glTF writer and the transmap/emission writers use `name.replace("/", "__")` only (see
   `pipelines/map_export.md` 6). No name in chapter 6 needs the escape (902 materials, 0 special characters, 0 case clashes).

**Note, decoder (not rebuildable from the code):** the decoder is the game's own function. The emulator
(`tew_page_emu.py` l.23-60) maps the PE sections, maps a stack, a TEB and a 1 MB stub region, and runs the C++ static
initialisers from `0x141539AF0` to `0x14154AA00` so the SSE tables are filled. Import calls go to stubs. `memset`,
`memcpy` and `memmove` are emulated. Any other import is logged and sets a fault. A rebuilder has two options: keep this
emulator (needs `unicorn`, `pefile`, the retail `EvilWithin.exe` with sha256 `6310988039db...`), or write a ~~JPEG-XR~~ decoder
for this variant from the header and planes in section 2.3 and 4. The code contains no such decoder. [code, tew_page_emu.py l.5-106] 2026-11-19: the diffuse segment syntax is now documented (s.4a) and `tew_texture_import/scripts/tew_page_encoder.py` has a parser that reproduces slot 1 exactly; the other segments still need the emulator.

## 10. Rebuild check against the exporter (2026-11-17)

- KB-only VT path (scan, index, rect-to-pages, decode, planes, `_d`/`_n`/`_s` PNG) rebuilt for the 406 ch8 VT rects at mip 1 and compared pixel by pixel with the exporter output for `a_planted_seed_will_grow`. All 1,218 PNG (406 each of `_d`, `_n`, `_s`) are identical: same size, same RGBA values, 0 missing pages in both. [data; <rebuild_test>/tex_compare/REPORT.md]
- So the page decode, the rect-to-page rule (s.3), the G-channel inversion for `_n` and the `_s` plane layout match the exporter on this chapter. Not tested: other chapters, and mip 0.

