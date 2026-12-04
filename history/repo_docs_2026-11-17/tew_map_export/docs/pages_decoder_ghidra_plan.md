# Virtual-texture (`.pages`) decoder — Ghidra plan

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md) →
> `save_entity_pipeline.md` (glTF section). This plan covers getting texture
> pixels for the materials already exported by `tew_gltf_export.py`.

## Goal

For every material in `dump/gltf_inputs/materials.json` that has a `vmtr`
rect, produce PNGs (diffuse, normal, specular) at full resolution, so the
glTF materials can reference real images.

We do **not** want to re-implement the codec. The game already contains it.
The Ghidra work is to find:

1. how `.vmtr` / `.pages` are laid out (header, page directory, layers, mips), and
2. the function that turns one compressed page into pixels, and how to call it.

Step 3 (calling it from an injected DLL) is a separate task after this one.

## What is already known (do not re-derive)

- `virtualtextures/<chapter>_vmtr.vmtr` is **text**: header
  `29 // file format version`, `1210 // num vmtrs`, then one line per material:
  `x y width height flags timeStamp mtrCheck "material/name"`.
  Coordinates are in a virtual atlas; chapter-6 extent is 61,440 × 38,400.
  `common_vmtr.vmtr` holds shared materials (e.g. `hg_plaster_colored_02_ng`
  at 46080, 24960, 1920 × 1920).
- `virtualtextures/<chapter>_vmtr.pages` is binary, 2.7 GB for chapter 6.
  First bytes: `04 99 33 77 00 08 00 00 00 00 00 00 0c 00 00 00 55 55 55 00
  40 00 00 00 80 47 16 a3 ...`. Magic is probably `0x77339904` (LE).
- Material decls (text, in the `.tangoresource`) name `diffusemap`,
  `specularmap`, `bumpmap`, `powermap`; these names are **not** separate
  images in the package — they resolve through the vmtr.
- Prior art (ZenHAX "Megatextures research", id-daemon): id Tech 5/6 tiles are
  a **modified, non-standard HD Photo / JPEG XR** bitstream; TEW1 pages carry
  several images per page (e.g. diffuse 3ch, normal 2ch, specular 1ch, plus
  two more). No public TEW1 decoder exists. Do not download third-party
  rippers (the old Wraith domain is compromised).
- `r_testVMTR`, `r_testVMTRLod`, `r_forceFullVirtualTextureLoad`,
  `vt_uncompressedPhysicalImages` and 96 `vt_*` cvars exist (see `cvars.md`).

## Anchor strings in `EvilWithin.exe`

**File offsets** from `strings -t x`, for reference only. Look each one up by
its text with REA `search_strings` to get the VA (see task A.5).

| Offset | String | Use |
|---|---|---|
| `0x1567200` | `../virtualtextures/%s.pages` | file open for pages |
| `0x15671f4` | `_vmtr` | name suffix |
| `0x15a2360` | `%s/%s_container.pages` | container variant (`vt_containers`) |
| `0x15b1ed8` | `.vmtr` | vmtr open |
| `0x15b1f08` | `idVirtualTexture::SetSource: Couldn't open '%s'` | **header reader** |
| `0x15b1f68` | `...SetSource: Failed to read header for '%s'` | header size |
| `0x15b1fa8` | `...SetSource: Bad magic %d for '%s'` | magic constant |
| `0x15b1fe0` | `...SetSource: Layout version mismatch (material: %d, vt: %d)` | layout fields |
| `0x15b2060` | `...SetSource: Failed to allocate page table image` | page-table dims |
| `0x15b20c0` | `...SetSource: Failed to allocate min-LOD image` | min-LOD image |
| `0x1591fb8` | `TranscodePage_JXR_DXT` | **page transcoder** (JXR → DXT) |
| `0x1592070` | `TranscodePage_JXR_DXT_upsample` | variant |
| `0x1596060` | `TranscodePage_DCT_DXT_upsample` | DCT variant (other codec) |
| `0x1596197` | `TranscodePage_DXT_DXT_upsample` | already-DXT pages |
| `0x158fcd0` | `HDPHOTO`, `0x15916b0` `WMPHOTO` | JXR library code nearby |
| `0x15b3590` | `idVirtualTexturePreloader::BeginPreloading()` | streaming thread |
| `0x159d348` | `TestVMTR` — "displays the given vmtr centered on the screen" | console cmd |
| `0x15831d0` | `_physicalVmtrPages0..3`, `_vmtrPageTable`, `_physicalVmtrMappings0..3` | GPU-side images |

The `TranscodePage_*` strings are likely job/profiler names passed to a job
system; the xref leads to the function pointer registered with it.

## Tasks

### A. REA + Ghidra setup and first checks (30–60 min, mostly analysis time)

The agent drives Ghidra through the **REA MCP server** (Reverse Engineer
Anything, `github.com/morluto/rea`, npm `rea-agents`). Tools used here:
`open_binary` / `close_binary`, `binary_overview`, `search_strings`, `xrefs`,
`procedure_callers`, `procedure_pseudo_code`, `batch_decompile`,
`get_call_graph`, `analyze_function`, `trace_feature`, `trace_call_path`.

1. **Check the toolchain.** `rea doctor` must show Ghidra 12.1.x (JDK 21+)
   with the native decompiler matching the platform (the Windows x86_64
   Ghidra ZIP ships it). Pin the REA version you installed and note it in the
   deliverables.
2. **Work on a copy.** Copy `EvilWithin.exe` (39 MB) to a folder outside the
   game install, e.g. `D:\re\tew\EvilWithin.exe`, and only ever open the copy.
   Never let REA run the game binary (its runtime-capture tools are not a
   sandbox).
3. **Use one long MCP session.** Call `open_binary` once and keep the session
   open for the whole task. Each `rea` **CLI** command re-imports into a
   temporary Ghidra project and deletes it, so a 39 MB binary would be
   re-analysed every call. Expect the first import/auto-analysis to take a
   while; if `binary_overview` returns before analysis finishes, wait and
   repeat it.
4. **Confirm the import.** `binary_overview` should report PE32+ / x86-64 and
   an image base (usually `0x140000000`). Record the image base: every VA in
   the deliverables must be given as **RVA = VA − image base** as well, so the
   injected DLL can add the live module base (ASLR).
5. **Find anchors by text, not offset.** The offsets in the anchor table below
   are **file offsets** from `strings -t x`, not VAs. Use `search_strings`
   with the text, for example `idVirtualTexture::SetSource: Bad magic` and
   `TranscodePage_JXR_DXT`, then `xrefs` on each hit to get the referencing
   function. Recording all anchor VAs is the acceptance test for this step.
6. **Class names.** If REA's import ran Ghidra's RTTI analyser, the
   `idVirtualTexture` / `idVirtualTexturePreloader` vtables will be named;
   check with `search_strings` for `.?AVidVirtualTexture@@`. If not, the
   `SetSource` error strings are enough to locate the class methods.
7. **Keep your own name map.** It is not confirmed that REA writes renames or
   struct types back into a persistent project. Keep
   `pages_re_names.md` as the source of truth: `RVA | proposed name |
   evidence (string/xref/pseudocode line) | confidence`. Mark each entry
   **observed** (seen in code) or **inferred** (guessed from usage).
8. **Save evidence.** For every function used in tasks B–D, save the
   `procedure_pseudo_code` output to `re_evidence/<rva>_<name>.c` so the next
   session (or I) can continue without re-decompiling.

Stop and report if `rea doctor` fails, the binary will not import as x64 PE,
or `search_strings` cannot find `TranscodePage_JXR_DXT`.

### B. `.pages` header and page directory (≈ ½ day)

Start at the `SetSource` error strings → the function that reads the header.

Deliver:
- The header struct: magic, version, layout version, page size, border width,
  number of layers/images per page and their formats, mip count, virtual
  width/height in pages, offset/size of the page directory.
- The page-directory entry struct and how a page is addressed: `(mip, x, y)`
  → `(file offset, compressed size, codec id)`. Note whether empty pages are
  marked, whether pages are shared/deduplicated, and how `_container.pages`
  differs.
- Confirm against real data: for `hg_plaster_colored_02_ng` (common vmtr rect
  46080, 24960, 1920 × 1920) list the page coordinates at mip 0 and their
  file offsets in `common_vmtr.pages`.

Output a Python reader (`pages_index.py`) that lists, for a vmtr rect, every
page needed at a given mip with offset/size/codec. This step needs no
decoding.

### C. Find the page decode / transcode function (≈ 1 day)

Starting points:
- xrefs to `TranscodePage_JXR_DXT` (and `_DCT_` / `_DXT_` variants);
- xrefs to `HDPHOTO` / `WMPHOTO` (JXR library);
- callers of the file read used by `idVirtualTexturePreloader` / page loads.

Deliver, for each codec variant:
- Function VA (relative to image base), calling convention and signature,
  e.g. `void TranscodePage_JXR_DXT(const uint8_t *src, int srcSize, uint8_t
  *dst, int dstPitch, const PageParms *p)` — parameter meanings, buffer sizes,
  output format (DXT1/DXT5/BC4/BC5 per layer, or RGBA) and page dimensions
  including borders.
- Any context/state the function needs (global tables, a decoder object,
  quantisation tables, thread-local scratch) and how it is initialised.
- Whether there is a lower-level "JXR → RGBA" function that the transcoder
  calls before DXT compression. **Prefer that one**: RGBA out avoids a DXT
  round-trip.
- Whether the function is self-contained enough to call from an injected DLL
  without the renderer running (no D3D device needed).

### D. Layers (≈ ½ day, overlaps C)

- Which image index in a page is diffuse, normal, specular, power/gloss, and
  the other(s). How the material decl's `diffusemap` / `bumpmap` /
  `specularmap` map onto layers.
- Colour space and channel packing (e.g. normal stored as 2 channels → rebuild
  Z; YCoCg or similar for diffuse).

### E. Quick-win check (optional, 1 hour)

`TestVMTR` / `r_testVMTR` displays a vmtr full-screen. With
`r_forceFullVirtualTextureLoad 1` this may give an exact image per material
via a screenshot or the D3D11 proxy. Find the command handler and note its
arguments (material name? index? LOD via `r_testVMTRLod`?). Useful as a
ground-truth for validating the decoder output.

## Deliverables (hand back)

1. `pages_format.md`: header + directory structs, page addressing, layer
   layout, codec ids, with VAs of the functions they came from.
2. `pages_index.py`: offline reader that maps a vmtr rect to page
   offsets/sizes (task B), tested on `hg_plaster_colored_02_ng`.
3. `pages_decoder_api.md`: decode function VA(s), exact signature, inputs,
   outputs, required state/initialisation, and a pseudo-C call sequence.
4. `pages_re_names.md` (RVA → name, evidence, observed/inferred) and the
   `re_evidence/` pseudocode files; plus the REA version and image base used.

## Out of scope for this task

- Writing the injected DLL and the batch decoder (next step; uses
  `hook/inject.py` tooling and the deliverables above).
- Re-implementing JPEG XR.
- Any download of third-party binaries.

## After this

1. Injected DLL loads `pages_index.py` output, calls the decode function for
   each page, writes raw pages.
2. Offline stitcher crops page borders, assembles each material rect, writes
   `textures/<material>_{d,n,s}.png`.
3. `tew_gltf_export.py` gets `--textures DIR` and references the PNGs.
   UV interpretation is verified on one simple material (`ye_floor_02_ng`).
