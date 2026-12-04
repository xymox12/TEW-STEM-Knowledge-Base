# `.pages` reverse-engineering name map

* Target: `D:\re\tew\EvilWithin.exe` (copy of the game exe)
  sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`
* Image base: **`0x140000000`** (PE32+ / x86-64). `RVA = VA - 0x140000000`.
* Toolchain: **REA `rea-agents` 6.8.0**, provider **Ghidra 12.1.4 PUBLIC**
  (`D:\bin\ghidra\ghidra_12.1.4_PUBLIC`), JDK **21.0.12.1** (`D:\bin\Java\jdk-21`),
  native decompiler `win_x86_64\decompile.exe`, `rea doctor` checks all OK.
  The MCP session was opened once and kept alive; no `rea` CLI was used.
* Symbols: the exe references PDB `Zweid3d64_NGShippingRetail.pdb`
  (GUID 5be304d1-0d94-44bf-ad98-96ec5f3e2f7f, age 10), but Ghidra could not
  load it, so all names below are analyst names. RTTI is present.

Confidence:
**O** = observed in decompiled code/disassembly,
**I** = inferred from usage/data.

| RVA | Proposed name | Evidence | Conf |
|---|---|---|---|
| `0x2CE230` | `idVirtualTexture::SetSource` | xrefs of all six `idVirtualTexture::SetSource: …` strings (`0x1415B3708..0x1415B38C0`); reads 0x48-byte header at offset 0, checks magic `0x77339904`, allocates `_vmtrPageTable`/`_minlod` renderer images | O |
| `0x2CD530` | `idVirtualTexture` sub-object ctor (`PAGESOURCE_TOTAL` variant) | called by SetSource when `param_5 == 2`; writes `.vmtr` suffix | I |
| `0x2CD8A0` | `idVirtualTexture::Free`/`Clear` | called on every SetSource error path | I |
| `0x2D9240` | page load / GPU-page-table dispatch job | parameter is an array of packed page-table u64 entries (`x` bits2-12, `y` 13-23, `mip` 24-27, `layer` 28-32); does the file reads and calls `0x2DE870`; callers `0x2D1FF0`, `0x2D38F0`, `0x2D6A10`, `0x2D7690`, `0x2DBB20` | O |
| `0x2D8BD0` | page prefetch/request builder | called in the retry loop of `0x2D1FF0` when `0x2D9240` returns 0; walks the same packed entries and builds `0x40`-byte descriptors (offsets +0x14, sizes +0x24, codec +0x0C, next +0x32) | O |
| `0x2D1FF0` | `idVirtualTextureSystem` cache-populate benchmark (`"%1.2f seconds to populate virtual texture cache using %d threads"` xref `0x140d47ea0`) | thread loop calling `0x2D9240` | O |
| `0x2D1800` | page descriptor builder (allocates/fills the 0x40-byte page entry) | called from `0x2D9240` with `(image, descriptor, idx, job)` | I |
| `0x2D9060` | JPEG-XR page-header byte-swap/init | swaps bytes 8..0x1F in place; called from `0x2D9240` for codec 4 and from the debug param path | O |
| `0x2DE870` | `TranscodePage` (generic page transcode job) | registered from stub `0x14145F040` with name `"TranscodePage"`; codec switch 1/2/4/5; contains `Transcode.cpp(1484)/(1551)` strings; allocates 0x60000 | O |
| `0x2DD2C0` | `JXR_DecodePage_RGBA` (JPEG-XR page -> 128x128 RGBA + 5 planes) | codec-4 branch of `0x2DE870`; only calls in-exe JXR helpers `0x2E2060/0x2E2930/0x2E2D20/0x2E22F0/0x2E25F0/0x2E3060/0x2E4990` | O |
| `0x2DDEC0` | `DCT_DecodePage` (JPEG/DCT -> planes) | codec-5 branch of `0x2DE870` | O |
| `0x2DDAA0` | `UpsamplePage` | codec-2 branch of `0x2DE870` | O |
| `0x2DCF80` | `ComposePage` (codec 1: copy/compose already-RGBA page) | codec-1 fast path of `0x2DE870` | O |
| `0x2DCC80` | `ComposePage2` (codec 2 fast path) | fast path of `0x2DE870` | O |
| `0x216C90` | `TranscodePage_JXR_DXT` | stub `0x14144C360` → `lea rdx,[0x140216C90]; lea r8,["TranscodePage_JXR_DXT"]; jmp 0x140D6FCA0` | O |
| `0x2187D0` | `TranscodePage_JXR_DXT_upsample` | stub `0x14144C4E0` → `0x1402187D0`, name string `0x141593870` | O |
| `0x23D450` | `TranscodePage_DCT_DXT_upsample` | stub `0x14144D850`, name string `0x141597860` | O |
| `0x2E02D0` | `TranscodePage_DCT_DXT` | stub `0x14145F3C0`, name string `0x1415B7698` | O |
| `0x2E1190` | `TranscodePage_DCT_DXT_Video` | stub `0x14145F3E0`, name string `0x1415B76B0` | O |
| `0x2E15E0` | `TranscodePage_DXT_DXT` | stub `0x14145F560`, name string `0x1415B76D0` (`@TranscodePage_DXT_DXT_upsample` at `0x141597997` is a second, unreferenced name) | O |
| `0x140D6FCA0` | `RegisterJobName(void *func /*rdx*/, const char *name /*r8*/)` | appends `{func,name}` 16-byte entries to table `0x149CBC950`, count at `0x149CBD15C`; returns third arg (`this`) | O |
| `0x2E4990` | JXR table init (`init_tables(plane, index)`) | called 4x at the top of `0x2DD2C0` | I |
| `0x2E20F0` | JXR decoder-state init | `0x2DD2C0` | I |
| `0x2E2060` | JXR colour-transform setup | `0x2DD2C0` | I |
| `0x2E2930` | JXR plane decode (luma) | `0x2DD2C0`, writes `out+0x20000` | I |
| `0x2E2D20` | JXR plane decode (chroma) | `0x2DD2C0`, writes `out+0x00000` / `+0x30000` | I |
| `0x2E25F0` | JXR plane decode (alpha / subsampled) | `0x2DD2C0`, writes `out+0x10000` / `+0x10400` | I |
| `0x2E22F0` | JXR plane decode (packed) | `0x2DD2C0` (flags bit2 branch) | I |
| `0x2E3060` | JXR plane decode (plane 4) | `0x2DD2C0`, writes `out+0x10000` | I |
| `0x2E9020` | DXT1/BC1 block encoder | `0x216C90` layer-0 loop, 16 B/block | I |
| `0x2E99F0` | BC5/2-channel block encoder | `0x216C90` layer-1 loop, 16 B/block | I |
| `0x2E95E0` | BC4/DXT5 block encoder | `0x216C90` layer-2 loop, 16 B/block | I |
| `0x2E8CC0` | DXT block encoder (alpha path) | `0x216C90` layer-0 `bStackX_18` branch | I |
| `0x219520` | 128x128 resample/mip kernel | `0x2DE870` mip loop, stride 0x200, 0x80 rows | I |
| `0x14145A010` | register console command `TestVMTR` | `lea rdx,["TestVMTR"]; …; call 0x140D6C570`; handler pointer inside `0x14027D2A0` | O |
| `0x14027D2A0` | `TestVMTR` command handler | 9.7 KB function containing `0x14027E2F0` (pointer passed to the command registrar) | I |
| `0x141459800` | register cvar `r_testVMTR` | `lea rdx,["r_testVMTR"]; mov r9d,4; call 0x140D495C0` | O |
| `0x141459850` | register cvar `r_testVMTRLod` | same pattern, string `0x14159E280` | O |
| `0x2A4A50` | `%s/%s_container.pages` opener | xref of `0x1415A3B60` | I |

## Anchor strings (VA, found with `search_strings`, not file offsets)

| VA | String |
|---|---|
| `0x1415B3708` | `idVirtualTexture::SetSource: Couldn't open '%s'` |
| `0x1415B3768` | `…Failed to read header…` |
| `0x1415B37A8` | `…Bad magic %d…` |
| `0x1415B37E0` | `…Layout version mismatch…` |
| `0x1415B3860` | `…Failed to allocate page table image…` |
| `0x1415B38C0` | `…Failed to allocate min-LOD image…` |
| `0x1415937B8` | `TranscodePage_JXR_DXT` |
| `0x141593870` | `TranscodePage_JXR_DXT_upsample` |
| `0x141597860` | `TranscodePage_DCT_DXT_upsample` |
| `0x1415B7698` | `TranscodePage_DCT_DXT` |
| `0x1415B76B0` | `TranscodePage_DCT_DXT_Video` |
| `0x1415B76D0` | `TranscodePage_DXT_DXT` |
| `0x1415B75B0` | `TranscodePage` |
| `0x141568A00` | `../virtualtextures/%s.pages` |
| `0x1415B36E8` | `%s/virtualtextures/%s.pages` |
| `0x1415A3B60` | `%s/%s_container.pages` |
| `0x14159EB48` | `TestVMTR` |
| `0x14159E270` / `0x14159E280` | `r_testVMTR` / `r_testVMTRLod` |

## Evidence files (`re_evidence/`)

| File | Function |
|---|---|
| `0x2ce230_idVirtualTexture_SetSource.c` | header reader |
| `0x2d9240_page_load_dispatch.c` | packed page-table dispatch + record parser |
| `0x2d8bd0_page_prefetch_build.c` | descriptor/prefetch builder |
| `0x2d1800_page_descriptor_builder.c` | 0x40-byte page descriptor |
| `0x2d9060_transcode_params_init.c` | JXR header byte swap |
| `0x2de870_TranscodePage.c` | generic transcode job |
| `0x2dd2c0_JXR_decode_page_RGBA.c` | JPEG-XR -> RGBA (preferred entry point) |
| `0x2ddec0_DCT_page_decode.c` | DCT/JPEG page decoder |
| `0x216c90_TranscodePage_JXR_DXT.c` | JXR -> DXT job |
| `0x2187d0_TranscodePage_JXR_DXT_upsample.c` | JXR -> DXT upsample |
| `0x2d1ff0_populate_vt_cache.c` | cache-populate driver |
| `disasm.py` | offline capstone helper (VA -> file offset, section aware) |
| `raw/` | raw `decompile_all` exports (79 functions) used above |
| `../dump/pages_index/` | page indexes for `common_vmtr` / `title_vmtr` and the verified mip-0 page list for `hg_plaster_colored_02_ng` |
