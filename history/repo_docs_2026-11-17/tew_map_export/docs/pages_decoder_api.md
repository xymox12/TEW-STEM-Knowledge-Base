# Page decode API (for the injected DLL)

Image base **`0x140000000`**. `live = module_base + RVA` (ASLR).

All functions below are **inside `EvilWithin.exe`**, are ordinary native
functions (no D3D device, no render-world state) and only touch the buffers
passed to them. They can be called from an injected DLL once the exe is mapped.
None of them needs the renderer to have created a window.

Verified with REA / Ghidra 12.1.4; evidence in `re_evidence/`.

---

## 1. Recommended entry point: JPEG-XR page -> RGBA

```
X  FUN_1402DD2C0   VA 0x1402DD2C0   RVA 0x2DD2C0
void __fastcall FUN_1402dd2c0(const uint8_t *jxr_page_header,   // rcx
                              const uint8_t *jxr_codestream,    // rdx
                              uint32_t       codestream_size,   // r8d
                              uint8_t       *out_planes);       // r9
```

* `jxr_page_header` = **page record + 0x28** (64-byte header, big-endian
  multi-byte fields, see `pages_format.md` §3.1).
* `jxr_codestream`  = **page record + 0x68**.
* `codestream_size` = `record_size - 0x68`.
* `out_planes` must be **`0x60000` bytes**. Layout on return:

```
out + 0x00000 : 128 x 128 RGBA8888 (interleaved, the composed colour image)
out + 0x10000 : plane 0 (luma/primary)     128x128, 8 bit
out + 0x20000 : plane 1                    128x128, 8 bit
out + 0x30000 : plane 2                    128x128, 8 bit
out + 0x40000 : plane 3                    128x128, 8 bit
out + 0x50000 : plane 4                    128x128, 8 bit
```

The function fills planes that are absent from the codestream with constant
colours taken from header `+0x30..0x3d`, so `out+0` is always a complete image.
It ends by applying the per-channel shifts from `header[6] & 3` and leaving
`header[6] >> 2 & 1` in the caller's `local_res8`; the caller uses that bit to
decide whether the image was already "composed".

Call sequence (pseudo-C):

```c
uint8_t *page  = pages + rec.off;
uint8_t *hdr   = page + 0x28;
// 1. convert the 64-byte header from big-endian to host order, in place
//    (exactly what the loader does before the transcode call)
byte_swap_header(hdr);              // FUN_1402D9060(hdr), RVA 0x2D9060
// 2. decode
uint8_t *planes = malloc(0x60000);
((void (__fastcall *)(const void*, const void*, uint32_t, void*))fn)(
        hdr, page + 0x68, rec.size - 0x68, planes);
// planes[0..0x10000) is a 128x128 RGBA image; 4-px border on every side
```

`byte_swap_header` must perform the swap that `FUN_1402D9060` (RVA `0x2D9060`)
does — the on-disk header is big-endian and the decoder reads native values:

```
swap bytes: 8<->9, 0a<->0b, 0c<->0d, 0e<->0f, 10<->11   (5 x u16)
            14<->17, 15<->16                            (u32)
            18<->1b, 19<->1a                            (u32)
            1c<->1f, 1d<->1e                            (u32)
```

You can call `FUN_1402D9060(hdr)` directly instead (single `void*` argument).
It only touches `hdr+8 .. hdr+0x1f`. Calling the decoder twice with the same
header would swap it back, so swap once per page.

Self-contained: all helpers it calls are the JPEG-XR ("HDPHOTO") decoder that
is statically linked into the exe (`FUN_1402E4990` init tables,
`FUN_1402E20F0/E2180/E2060/E2930/E2D20/E22F0/E25F0/E3060`). No global state has
to be set up by the renderer; the only implicit prerequisite is the C runtime
(allocator) that the exe already initialised.

## 2. Higher-level transcode job (adds mip generation)

```
void FUN_1402DE870(TranscodeParams *p)     VA 0x1402DE870  RVA 0x2DE870
```

`TranscodeParams` is the **0xA8-byte** struct built by the page loader
`FUN_1402D9240` (RVA 0x2D9240, see `re_evidence/0x2d9240_page_load_dispatch.c`
lines that write `puVar26[...]`). Observed layout:

| Offset | Type | Meaning |
|---|---|---|
| `+0x00` | u32 | job type (`0x27`) |
| `+0x04` | u32 | image/vt field (`image+0x2AC`) |
| `+0x08` | u32 | mip count of the vt image |
| `+0x0C` | u32 | layer index (0..N) |
| `+0x10` | u32 | mip |
| `+0x14` | u32 | page X |
| `+0x18` | u32 | page Y |
| `+0x1C` | u32 | page width  (from descriptor +0x2C) |
| `+0x20` | u32 | page height (from descriptor +0x2E) |
| `+0x24` | u32 | codec: 1, 2, 4 (JXR), 5 (DCT) |
| `+0x28` | u32 | for codec 1/2 must equal `+0x24` |
| `+0x2C` | u32 | compressed payload length (record size − 0x68 for codec 4) |
| `+0x34`,`+0x38` | u32 | source/dest page dims for codec 2 |
| `+0x3C` | u32 | scratch size (0x60000) |
| `+0x40..0x4C` | 4 x u32 | per-output strides (loader writes `0x200`) |
| `+0x50`,`+0x54` | u32 | horizontal/vertical sub-sample masks |
| `+0x58` | u32 | number of mip/upsample steps |
| `+0x5C` | u32 | global (`DAT_148edcc68`) |
| `+0x60`,`+0x62` | u16 | global rescale values |
| `+0x64..0x68` | u8 | flags (bit0 = "force", bit1.. = cvars) |
| `+0x70` | ptr | JPEG-XR page header (= record + 0x28) |
| `+0x78` | ptr | JPEG-XR codestream  (= record + 0x68) |
| `+0x80` | ptr | 0x60000-byte work buffer (allocated by the job if NULL) |
| `+0x88` | i64 | output base 0 |
| `+0x90` | i64 | output base 1 (+0x10000) |
| `+0x98` | i64 | output base 2 (+0x20000) |
| `+0xA0` | i64 | output base 3 (+0x30000) |

Codec dispatch inside `FUN_1402de870` (verified in disassembly):

| `+0x24` | Action |
|---|---|
| 1 | `FUN_1402DCF80(out=+0x88, stride=+0x40, layerMask, dst, size)` – copy/compose already-RGBA page |
| 2 | `FUN_1402DCC80(...)` + `FUN_1402DDAA0(...)` – upsample from a coarser page |
| 4 | `FUN_1402DD2C0(+0x70, +0x78, +0x2C, +0x80)` – **JPEG-XR decode** |
| 5 | `FUN_1402DDEC0(+0x70, +0x78, +0x2C, +0x80)` – **DCT (JPEG) decode** |

After decoding it builds the remaining mips with `FUN_140219520` (128x128
resample) into `+0x80`, so you normally only need to call this once per page and
copy the mips yourself, or call `FUN_1402DD2C0` and downsample offline (simpler
and avoids touching engine globals).

## 3. JXR -> DXT jobs (only if you want the physical DXT pages)

`vt_uncompressedPhysicalImages` / the physical-page path uses these; they
produce DXT blocks directly and are *not* needed if you use §1.

| Job name (string) | VA (RVA) |
|---|---|
| `TranscodePage` (generic dispatcher) | `0x1402DE870` (0x2DE870) |
| `TranscodePage_JXR_DXT` | `0x140216C90` (0x216C90) |
| `TranscodePage_JXR_DXT_upsample` | `0x1402187D0` (0x2187D0) |
| `TranscodePage_DCT_DXT` | `0x1402E02D0` (0x2E02D0) |
| `TranscodePage_DCT_DXT_upsample` | `0x14023D450` (0x23D450) |
| `TranscodePage_DCT_DXT_Video` | `0x1402E1190` (0x2E1190) |
| `TranscodePage_DXT_DXT` | `0x1402E15E0` (0x2E15E0) |

How the names were resolved: each name string is loaded by a 20-byte stub
`lea r8,[name]; lea rdx,[function]; lea rcx,[global]; jmp 0x140D6FCA0`, and
`FUN_140d6fca0` appends `(function, name)` to the job registry at
`0x149CBC950`. The stubs are at `0x14144C360` (JXR_DXT),
`0x14144C4E0` (JXR_DXT_upsample), `0x14144D850` (DCT_DXT_upsample),
`0x14145F3C0` (DCT_DXT), `0x14145F3E0` (DCT_DXT_Video),
`0x14145F560` (DXT_DXT), `0x14145F040` (TranscodePage).

`FUN_140216C90` signature (decompiled): `void FUN_140216c90(uint32_t *p)` with
`p[0]` = layer bitmask (bit0/1/2), `p[0xF]` (+0x3C) = JXR scratch size,
`p[0x10..0x12]` (+0x40/44/48) = output strides, `p[0x1C]` (+0x70) = JXR page
header, `p[0x1E]` (+0x78) = output base, `p[0x20]` (+0x80) = lazily allocated
JXR scratch pointer, `p[0x22/24/26]` (+0x88/90/98) = per-layer destination
bases. It calls the same in-exe JPEG-XR decoder
(`FUN_140206110/140206160/140206600/1402062C0/140206720/140206130/1402064E0`)
and then the DXT encoders `FUN_1402E9020` (DXT1/BC1),
`FUN_1402E8CC0`, `FUN_1402E99F0` (BC5), `FUN_1402E95E0` (BC4/DXT5), one 16-byte
block per 4x4 texels, 8x8 blocks = 32x32 texels per call region.

## 4. Page loader (reference, do not call)

`FUN_1402D9240` (RVA 0x2D9240) is the streaming job: it takes the packed GPU
page-table texel (`u64`):

```
bits  2..12 : page X (11 bits)
bits 13..23 : page Y (11 bits)
bits 24..27 : mip
bits 28..32 : layer / image index (5 bits)
bits 33..48 : page-table LOD offset
bits 49..53 : page-table texel index
```

and for each needed page looks it up in the image hash (key
`(x | y<<11 | mip<<22 | layer<<27)`), reads the record and calls
`FUN_1402DE870`. It needs the renderer's image objects, so an offline tool
should not call it; it is documented to explain the layer index and the packed
texture format.

## 5. Layers / channels (`task D`)

Observed:

* Every `.pages` record is **one page of one virtual texture layer**, 128x128
  texels, and carries up to **5 JPEG-XR planes** in one codestream
  (`header+0x08..0x10`, big-endian bit offsets; 4 planes present in 80 % of
  `common` mip-0 pages).
* The material decl maps `diffusemap` / `bumpmap` / `specularmap` / `powermap`
  onto those planes via the DXT path (`FUN_140216C90`), which writes up to
  three DXT outputs per page (branches on `p[0] & 1`, `& 2`, `& 4`):
  * `p[0] & 1` -> output 0, 16 bytes/block (DXT1/BC1: RGB) + optional
    `FUN_140216820` colour plane -> **diffuse (3 channels)**;
  * `p[0] & 2` -> output 1, `FUN_140206720` -> **normal (2 channels, BC5)**;
  * `p[0] & 4` -> output 2, `FUN_1402064E0` + `FUN_140216A50` + `FUN_140216B70`
    -> **specular / power (1-2 channels, BC4/DXT5)**.
* The four DXT encoders confirm the output formats:
  `FUN_1402E9020` (opaque RGB), `FUN_1402E99F0` (2-channel normal), and
  `FUN_1402E95E0`/`FUN_1402E8CC0` (BC4 / DXT5 with alpha).
* The `.vmtr` `flags` column (0/1) is *inferred* to select the VT layer (which
  set of planes a material uses); all maps of a material share one vmtr rect,
  so the layer split must come from the per-material `virtualmapping`
  parameters, not from separate rects.
* For a fully decoded page, `out+0` is the composed RGBA, which for a diffuse
  layer is the RGB image with alpha `0xFF`; normal/spec planes are the extra
  planes at `out+0x10000+`. Which plane is which is set by the `header[0..5]`
  colour-transform bytes and the fallback colours at `header+0x30`.
  **Not yet fully mapped to diffuse/normal/spec** — this needs one material
  decoded and compared visually (recommended next step).

## 6. Ground truth: `TestVMTR`

* Console command `TestVMTR` registered by `FUN_14145A010` (RVA 0x145A010);
  the handler passed to the command system is inside `FUN_14027D2A0`
  (RVA 0x27D2A0, 9.7 KB; handler entry `0x14027E2F0`).
* `r_testVMTR` cvar registered by `FUN_141459800`, `r_testVMTRLod` by
  `FUN_141459850`.
* Use `r_forceFullVirtualTextureLoad 1` + `TestVMTR <material>` and a
  screenshot as the pixel ground truth for validating §1.
