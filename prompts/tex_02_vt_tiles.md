# Rebuild prompt: virtual-texture diffuse encoder and B7 tiles (clothes and damage rects)

Depends on: map_01_package_reader (package rules), map_05_materials_textures (VT rect lookup and page decode; their code is not reused, builder brief)   Run name: tex_02_vt_tiles_<date>

Scope: the encoder half of the atlas route (B7, texture_import.md s.0, s.0b): re-encode the diffuse segment (segment 0) of every page of a material's rect in `common_vmtr.pages` from an edited image. Output is one raw segment-0 tile per page; repacking the atlas is tex_03.

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md). `reference_code\vt_extract.py` and `reference_code\tew_page_emu.py` may be used to **decode** stock pages (with `unicorn`, `pefile` and the retail exe). The **encoder** must be your own.

Read, in order:
1. [pipelines/texture_import.md](../pipelines/texture_import.md) s.0 (the B7 table, QP 100, quality ceiling, scope) and s.0b (damage rect, variant C, layered mips).
2. [formats/virtual_textures.md](../formats/virtual_textures.md) s.1 (`.vmtr` rects), s.2.1-2.4 (file header, page record, page header, record layout), s.2.6 (damage rects, multi-rect), s.3 (page geometry: page size, borders, mip origin), s.4 (slots), s.4a (diffuse segment codec: the block code you must invert), s.6 (decoder).
3. [formats/virtual_textures.md](../formats/virtual_textures.md) s.9 and s.10 only for how the exporter locates a rect (you may already have this from map_05).
4. [experiments/texture_import_tests.md](../experiments/texture_import_tests.md) TEX-T30 to TEX-T32 and TEX-T45 (what passed in game).

Inputs (read only):
- Stock `<stock install>\virtualtextures\common_vmtr.pages` (3,547,940,032 B, sha256 `b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00`) and `common.vmtr`; `EvilWithin.exe` for the decoder.
- From `<Command_console>\dump\texture_import\` (data only): `bimage\bake\diffuse_baked.png` (the edited clothes diffuse, 2048^2), `damage\pl00_clothes_damage_c_ng_d.png` (the stock damage sheet, used as the base layer) and `damage\b7\clean_coverage_3840.png` (where the clean submeshes sample, the mask).

Build:
1. **Encoder.** A segment-0 encoder for the diffuse block code of s.4a at a given QP, whose output the stock decoder reads back. Check it first on stock pages: decode slot 1 of a few clothes pages, re-encode at QP 100, decode again, record PSNR.
2. **Clothes tiles (T1).** Rect `26880,26880,3840,3840`. Resample the source to the 3840^2 rect, build mips 0-6, and for every page of the rect at every mip build the page's target slot (core plus the 4-texel border taken from the source, the rect-edge ring edge-clamped as s.0 says), encode at QP 100 and write `t1\mip<m>_x<x>_y<y>.jxr`. Skip pages whose record has no diffuse segment (`+0x0a == 0`).
3. **Damage tiles (T2, variant C).** Rect `23040,19200,3840,3840`. The edited diffuse only where the mask says the clean submeshes sample, the base sheet elsewhere; mips built per layer (premultiplied sums and the mask box-filtered separately, composited where the mask fraction ≥ 0.5), borders as T1. Write `t2\...` the same way.
4. **Self-check.** Decode each of your tiles with the stock decoder inside its page record (segment 0 replaced, everything else stock) and record slot-1 PSNR against your target, per mip, mean and worst page.

Outputs (in `<rebuild_test>\tex_02_vt_tiles_<date>\`): `t1\` and `t2\` tile folders, `t1_manifest.json` and `t2_manifest.json` (pages, skipped, segment bytes, growth, max segment), `self_check.json`, `counts.json`, `BUILD_LOG.md`.

`counts.json` keys: `stock_reencode_psnr` (per sampled page), `t1` and `t2` (`pages`, `skipped`, `segment_bytes`, `growth`, `max_segment`, `slot1_mean_db`, `slot1_mip0_mean_db`, `worst_page_db`, `worst_page`).

Known traps:
- Page geometry follows the **atlas** mip origin, not the rect origin (texture_import.md s.0d, the metal mask-grid bug): a rect that does not start on a page boundary at a coarse mip shares that page with its neighbour.
- The diffuse is 4:2:0; chroma is one sample per 2 x 2 texels whatever the QP (s.0, "Quality ceiling"). Do not chase chroma PSNR above that ceiling.
- QP 100 is written into header bytes 0/1 by the repack (tex_03), but your encoder must quantise with the QP 100 tables.
- Layered mips (T2): filtering the composite instead of the layers bleeds the edit across the mask boundary at coarse mips (s.0b).

Acceptance (the reference tiles are deterministic, so the target is byte equality):

| Area | Number |
|---|---|
| T1 | 1,350 tiles, 16 pages skipped; segment bytes 11,585,613; growth +7,886,528 B; max segment 16,814 B |
| T2 | 1,350 tiles, 16 skipped; segment bytes 10,422,368; growth +6,723,200 B; max segment 17,004 B |
| Quality | T1 slot-1 mean 52.96 dB (mip 0 mean 54.35); T2 mean 56.40 dB (mip 0 58.24); texture_import.md s.0, s.0b |

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: two kinds, use both.
1. The recorded tiles from the real tool (built from the same inputs on 2026-11-19/20): `dump\texture_import\vt_real\tiles` (T1, `vt_real\tiles_manifest.json`) and `dump\texture_import\damage\b7\tiles_C` (T2, `tiles_C_build.json`).
2. A fresh run of `tew_texture_import` on `master` (its `.venv`, `TEW_WORK=<rebuild_test>\tex_02_vt_tiles_<date>\reference\work`):
   `python scripts\make_b7_tiles.py --source <diffuse_baked.png> --atlas <stock install>\virtualtextures\common_vmtr.pages --index <Command_console>\dump\pages_index\common_vmtr.index.json --out <ref>\t1 --qp 100`
   and the same with `--rect 23040,19200,3840,3840 --base <damage _d.png> --mask <clean_coverage_3840.png> --out <ref>\t2`. Each takes 7-9 minutes; run in the foreground in chunks if the shell stops background jobs. If the fresh run differs from the recorded tiles, report it: the tool or its inputs changed.

Pass criteria:

| Area | Criterion |
|---|---|
| Tile set | same file names in T1 and T2; same 16 skipped pages |
| Tile bytes | byte-identical for every tile (FAIL on any; report the count, the first page and the first differing byte, and whether the difference is in a block's DC, AC or chroma data) |
| Manifests | pages, skipped, segment bytes, growth, max segment equal |
| Quality | builder's measured PSNR within 0.01 dB of the reference numbers (they must be equal when the tiles are) |
| Encoder check | stock re-encode PSNR recorded; no criterion (information) |

## History

- Not run yet (prompt written 2026-12-04).
