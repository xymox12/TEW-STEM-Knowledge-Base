# The Evil Within — texture import

The reverse of the two export projects: take an edited texture and put it back
so the game displays it. Stage 1 proved the loose-file path on plain
`.bimage` siblings and surveyed the virtual-textured face. Stage 2 is the
**plain `.bimage` writer** and the first de-virtualised clothes assets
(Sebastian's `pl00_clothes_c_ng` maps under their unshipped names). Stage 3
writes the one-line decl change into the shipped packages so the material stops
using the virtual texture.

This repository is **code and documentation only**. Everything extracted from
the game is git-ignored and is regenerated from a retail install. Nothing here
runs `EvilWithin.exe` or touches a save/profile folder. The retail install is
modified only by the explicit, reversible `scripts/patch_packages.py install`,
which backs up and verifies every file it replaces; everything else writes to
the sandbox or the work folder.

| | |
|---|---|
| Source | retail Epic Games Store install (`EvilWithin.exe`, `base/`, `virtualtextures/`) |
| Reference projects | [`../tew_map_export`](../tew_map_export/README.md) (packages, VT pages), [`../tew_character_export`](../tew_character_export/README.md) (characters, materials, decoder) |
| Stage 1 scope | survey (A), sandbox + console sheet (B, C), loader format question (D) |
| Stage 2 scope | `.bimage` field map, writer, validation, loose clothes assets (A-E of the format stage) |
| Stage 3 scope | de-virtualise `pl00_clothes_c_ng` inside the packages, with a reversible installer |
| Status | stage 3 tested 2026-11-19: B8e hung at the same material; the six ordinary maps load even later in the batch, so only the materialmap request (`FUN_1401d0580`, role bit `0x20`) fails and the abort flag is downstream. B8f removes the `materialmap` and `usematerialmap` lines; built, self-tested and dry-run, not installed (`docs/b8f.md`, `docs/diag_abort.md`, `docs/test_register.md`); B7 is encoder-blocked (`docs/b7_status.md`) |

## Clothes shader route

A texture on Sebastian's default clothes (chapter 5) without the atlas repack: see
[`docs/shader_route.md`](docs/shader_route.md). Command: `scripts/shader_route.py`; shader source: `shaders/albedo_tweed_oss.hlsl`.

## 0. This repository

```
tew_texture_import/
  README.md             this document
  config.py             the only place that knows paths
  requirements.txt      Python packages
  .gitignore            keeps game-derived files out of git
  scripts/              index, survey, decoder probe, sandbox, static refs,
                        .bimage writer/validator, VT plane and bake helpers,
                        package decl patcher
  docs/                 survey, console-tool check, console session, CE sheet,
                        bimage format/assets, package patch/test sheet
```

The work folder lives **outside** the repository (default
`Command_console\dump\texture_import\`) and is git-ignored:

```
dump/texture_import/
  index/       package, name, bimage, decl and .vmtr indexes; .pages record cache
  survey/      task A outputs (survey.json/.md, format histogram, decoder probe)
  decoded/     decoded reference images and console ground truth
  session/     console dumps, swap payloads and screenshots
  sandbox/     sandbox.py manifests (the manifest itself lives here, not in the sandbox)
  package_backup/  stage 3: original packages and the install manifest
  package_selftest/ stage 3: patched copies used by the offline self test
```

### Configuration

`config.py` resolves everything relative to this repository, so no absolute
user path is stored in the repo:

```
<game root>/tew_texture_import   <- this repo
<game root>/tew_map_export/scripts
<game root>/tew_character_export/scripts
<game root>/dump/texture_import (not in this repo)  <- work folder
```

Override with `TEW_GAME_ROOT`, `TEW_MAP_SCRIPTS`, `TEW_CHAR_SCRIPTS`,
`TEW_WORK`, and `TEW_SANDBOX` (sandbox only; there is no guessed default).

```
python config.py           # prints the resolved paths
```

### Python

Python packages go into the project virtual environment, never the global
interpreter:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

(the scripts also run in any environment that has `numpy`, `pillow`, `unicorn`,
`pefile`, `capstone` and `etcpak`).

## 1. Reused code

The reference projects' modules are **imported**, never copied:
`tango_extract.Package` (package reader), `bimage` (BC1/BC3 codecs),
`pages_index`/`vt_extract`/`tew_page_emu` (virtual-texture pages and the
emulated decoder), `md6mesh_parse` (mesh → submesh → material). `config.py`
appends both `scripts/` directories to `sys.path`.

## 2. Regenerating the outputs

Run from this repository's root with the venv's Python.

### Indexes (once; ~4 minutes, reads the packages)

```powershell
python scripts\index_game.py
```

Writes `index/packages.json`, `index/names.json.gz`, `index/bimages.json`
(every `.bimage` entry with header, codec, alpha and payload sha256),
`index/decls.json`, `index/vmtr.json`, `index/loose.json`.

The `.pages` record cache is reused from the map pipeline when present
(`Command_console\dump\textures\_index\*_vmtr.index.npz`); copy those into
`index/pages/` or let `vt_extract` rebuild them (~1–2 minutes per atlas).

### Task A — target survey

```powershell
python scripts\survey_target.py        # -> survey/survey.json, survey/survey.md
python scripts\format_histogram.py     # -> survey/format_histogram.json/.md
python scripts\probe_decoder.py --material "characters/pl/pl0000/model/texture/pl0000_head_c_ng" --bimages "pl0000_head_s_ng,pl0000_head_p_ng,pl0000_head_sss_mask_ng,pl0000_head_t_mask_ng,pl0010_face_m"
```

`probe_decoder.py` maps the exe into Unicorn, calls the game's JPEG-XR page
decoder on real page records and writes `survey/decoder_probe.json`, decoded
PNG(s) for the plain `.bimage` siblings, and a page preview.

### Task B — sandbox

```powershell
$env:TEW_SANDBOX = "<SANDBOX>"
python scripts\sandbox.py info
python scripts\sandbox.py manifest      # sha256 of every file, ~58 GB read
python scripts\sandbox.py verify
python scripts\sandbox.py restore
python scripts\sandbox.py clean         # list; add --yes to move to _to_delete\
```

### Swap payloads (stage-1 hair test)

```powershell
python scripts\make_test_textures.py
```

Writes `<work>/session/swap/pl1010_hair_c_ng_donor.bimage`,
`pl9000_hair_c_ng_donor.bimage`, `pl0010_hair_c_ng_magenta.bimage`,
`pl9000_head_s_ng_donor.bimage` and `swap_manifest.json`. The donors are
original bytes; the magenta file keeps the target's header and mip chain and
replaces every BC3 block. The script decodes the magenta result again and fails
unless pixel (0,0) is (255,0,255).

### Static analysis fallback (no REA)

```powershell
python scripts\static_refs.py build                              # ~1-2 minutes
python scripts\static_refs.py string "resource_loadLooseFiles"
python scripts\static_refs.py xrefs 0x1415a3b60
python scripts\static_refs.py func 0x140238cd0 --count 80
```

This is only a fallback for when the REA MCP provider is unavailable; its
output is labelled as such in the docs.

### Exhaustive gate scan (capstone)

```powershell
python scripts\gate_scan.py --out ..\dump\texture_import\gate_scan.txt
```

Linear disassembly of all 5.9 M `.text` instructions; lists every read and write
of `productionMode` and the cached plan cvars, and checks whether the address is
ever materialised for an indirect write. Used for C0 §1d.

### `.bimage` writer and clothes assets (stage 2)

```powershell
# field map over all 27,018 package entries
python scripts\bimage_field_map.py

# write any PNG/TGA, or inspect any .bimage
python scripts\bimage_writer.py --in diffuse.png --out diffuse.bimage --role diffuse --mips auto
python scripts\bimage_writer.py --inspect some.bimage

# decode one VT rect into slot previews (spec R/G, diffuse, normal DX/GL, slot 3)
python scripts\vt_rect_planes.py --atlas common --rect 26880,26880,3840,3840 --mip 0 --out ..\dump\texture_import\bimage\vt_clothes_mip0 --quiet

# survey Sebastian's accessory sheets (read-only): submeshes, rects, sharing,
# island maps and masks -> <work>/survey/accessories/
python scripts\survey_accessories.py

# accessory export, tint, metal all-mip check, and the one-command installer
python scripts\export_accessories.py                  # rect PNGs, masks, round trip
python scripts\make_accessory_tint.py                 # tinted test sources
python scripts\check_accessory_sheets.py              # 23 metal sheets, mips 0-6
python scripts\metal_mask_report.py                   # labelled metal mask, decl/spec evidence
python scripts\diagnose_neighbours.py --profile profiles\accessories_tint.example.json --build <work>\accessory_install\build --compare-profile profiles\accessories_real.example.json --compare-build <work>\accessory_install\real_build
python scripts\install_mod.py preflight --profile profiles\accessories_real.example.json --game-root <GAME_ROOT>
python scripts\install_mod.py install   --profile profiles\accessories_real.example.json --game-root <GAME_ROOT>
python scripts\install_mod.py status
python scripts\install_mod.py uninstall

# magenta metal test (ch5 only): full mask, leather tint unchanged, clothes + damage C
python scripts\install_mod.py preflight --profile profiles\accessories_magenta.example.json --game-root <GAME_ROOT>
python scripts\install_mod.py install   --profile profiles\accessories_magenta.example.json --game-root <GAME_ROOT>

# bake the edited GLB's flat-colour materials into the diffuse
python scripts\bake_flat_materials.py --glb <edited.glb> --diffuse ..\dump\texture_import\bimage\modded_src\sebastian_clothing.png --out-dir ..\dump\texture_import\bimage\bake --size 2048

# build the loose and tinted clothes sets, then validate the writer
python scripts\build_clothes_assets.py
python scripts\validate_bimage.py
```

The writer uses `etcpak` for real BC1 (8 B/block) and BC3 (16 B/block), builds
the header from fields, and generates the game's 2x2 box mips. The field map
and per-role conventions are in `docs/bimage_format.md`; the built assets,
bake report and validation numbers are in `docs/bimage_assets.md`.

### Package decl patch (stage 3)

```powershell
# offline: patch one copy per payload variant under <work>\package_selftest_<variant>
python scripts\patch_packages.py self-test --variant b8 --game-root <GAME_ROOT>

# inspect, install and restore the real install (b1 = usevirtualmapping 0,
# b2 = b1 + virtualpagefilename "none",
# b8 = b2 + six unshipped maps redirected to shipped textures)
# b8b = b8 with a BC1 hand_p_ng diffuse; b8c = b8b with virtualpagefilename ""
# b8d = b8c with a BC1 hand_sss_mask_ng materialmap
# b8e = b8c with usematerialmap 0
# b8f = b8c with materialmap and usematerialmap removed
# b1/b2/b8 all hung; they are kept for reference, not as the next test.
python scripts\patch_packages.py install --dry-run --variant b8 --game-root <GAME_ROOT>
python scripts\patch_packages.py install           --variant b8 --game-root <GAME_ROOT>
python scripts\patch_packages.py status                          --game-root <GAME_ROOT>
python scripts\patch_packages.py uninstall                       --game-root <GAME_ROOT>

# after an in-game test run: archive the log, then print the verdict
python scripts\check_clothes_log.py --variant b8 --game-root <GAME_ROOT>

# while the game is hung: read-only snapshot of the stuck batch/resource
python scripts\diag_batch.py
python scripts\diag_batch.py --json > ..\dump\texture_import\batch_diag.json
```

The only edit is `usevirtualmapping 1.000000` -> `0.000000` in
`generated/decls/material/characters/pl/pl0000/model/texture/pl00_clothes_c_ng.decl`,
written in place with a 4-byte `compSize` update. `docs/package_patch.md`
records which of the 21 packages the engine actually uses, the package layout,
what the loader validates, and the offline verification; the in-game steps and
outcome table are in `docs/package_test_sheet.md`.

### Outputs by script

| Script | Writes under the work folder |
|---|---|
| `index_game.py` | `index/{packages,names,bimages,decls,vmtr,loose,signature}` |
| `survey_target.py` | `survey/survey.json`, `survey/survey.md` |
| `format_histogram.py` | `survey/format_histogram.json`, `.md` |
| `probe_decoder.py` | `survey/decoder_probe.json`, `survey/bimage_*.png`, `survey/face_vt_page_mip*.png` |
| `sandbox.py` | `sandbox/<name>.manifest.json` (+ moves extras inside the sandbox) |
| `make_test_textures.py` | `session/swap/*.bimage`, `session/swap/swap_manifest.json` |
| `static_refs.py` | `index/xrefs.json.gz`, `index/funcs.json.gz` |
| `gate_scan.py` | `gate_scan.txt` (the `--out` path) |
| `bimage_field_map.py` | `survey/bimage_field_map.json`, `.md` |
| `bimage_writer.py` | the `--out` file; `--inspect` prints every field and record |
| `vt_rect_planes.py` | `bimage/vt_<name>_mip<N>/` slot previews and `summary.json` |
| `survey_accessories.py` | `survey/accessories/accessories.{md,json}`, island/overlay/sharing PNGs, `masks/` |
| `export_accessories.py` | `accessories/export/` rect PNGs, island/masks, per-chapter metal PNGs, `manifest.json`, round-trip report |
| `make_accessory_tint.py` | `accessories/export/*_tint.png`, `*_chapters_tint/` |
| `check_accessory_sheets.py` | `survey/accessories/sheet_check/<material>/` per-mip PNGs and `check.json` |
| `metal_mask_report.py` | `accessory_install/metal_check/` labelled mask, diffuse-vs-spec, slot previews, `metal_mask_report.json` |
| `diagnose_neighbours.py` | `accessory_install/build/neighbour_diagnosis.json`: per-neighbour mip/page, own-art vs shared max, mask edge, tinted vs unedited |
| `install_mod.py` | `accessory_install/build/`, `selftest/`, `manifest.json`, `stock_shas.json` |
| `atlas_delta.py` | reverse-delta backup files (`*.accdelta`) used by `install_mod.py` |
| `bake_flat_materials.py` | `bimage/bake/` before/after diffuse, masks, `bake_report.json` |
| `build_clothes_assets.py` | `clothes/loose/`, `clothes/tinted/`, `clothes/manifest.json` |
| `validate_bimage.py` | `bimage/validation/validation.json`, diff/inspect files |
| `patch_packages.py` | `package_backup/` (copies + `manifest.json`), `package_selftest_<variant>/` on `self-test` |
| `check_clothes_log.py` | copies `base\qconsole.log` to `<work>\logs\qconsole_<timestamp>_<variant>.log`, then prints a runtime verdict |
| `diag_batch.py` | nothing; read-only live snapshot of the stuck background batch and resource states |

## 3. Stage documents

| File | Content |
|---|---|
| `docs/target_survey.md` | stage 1 task A: trace, texture table, copies, decoder, swap donors |
| `docs/accessories_survey.md` | 2026-11-22 checkpoint 1: accessory submeshes, all 23 per-chapter metal rects, per-map storage, sharing/aliases/page sharing, island maps, disk plan |
| `docs/accessories_import.md` | 2026-11-22 checkpoint 2 + review: pl0003 allow-list, mask alignment/neighbour diagnosis, per-page overlap, real-art profile, shas, install commands |
| `docs/metal_check.md` | 2026-11-22 metal evidence: tint recipe, labelled mask/exclusions, Inner_Recesses-forced renders, decl/spec evidence, chapter 5, magenta test shas, installer hardening |
| `docs/console_tools_check.md` | C0: live/dead/settable table and the loose-file trace |
| `docs/console_session_1.md` | stage 1 task C: the one-sitting console sheet |
| `docs/ce_session_1.md` | stage 1 task D3: Cheat Engine sheet for the production-gate patch |
| `docs/bimage_format.md` | stage 2 A/B: header field map, loader notes, per-role conventions |
| `docs/bimage_assets.md` | stage 2 C/D/E: writer, validation numbers, clothes assets and assumptions |
| `docs/console_session_2.md` | stage 2 console sheet: image-name probes and `writeImage` ground truth |
| `docs/package_patch.md` | stage 3 A/B: which package wins, package layout, what is validated, the in-place patch |
| `docs/package_test_sheet.md` | stage 3 C: install, launch, look-for table, uninstall |
| `docs/vt_wait_analysis.md` | stage 3b: why `usevirtualmapping 0` hangs (B2/B8: player background batch), variant B options |
| `docs/nonvirtual_requests.md` | what the non-virtual path asks for and how the render permutation changes |
| `docs/texture_reuse.md` | which shipped textures are unique to this material or unused, for payload replacement |
| `docs/b7_plan.md` | B7 page replacement: 1,366 records, slot-1 YCoCg, record links, repack numbers |
| `docs/b7_status.md` | B7 status: geometry validated (PSNR ~54 dB), segment encoder blocked, repack self-test |
| `docs/b7_encoder.md` | `vt_genMissingPages` finding, 0x40-to-decoder map, jxrlib results, minimal-encoder options |
| `docs/diag_b8.md` | live B8 snapshot: the material completion stalls, not GetFile or the six maps |
| `docs/diag_compare.md` | baseline vs B8 failed-resource diff: only `pl0000_clothes_i_ng` is new |
| `docs/b8b.md` | b8b: BC1 `hand_p_ng` diffuse, substitute format table, dry run/self-test, packaging plan |
| `docs/b8c.md` | b8c: b8b with `virtualpagefilename ""`, isolating the `"none"` value; result: still hung, materialmap still the only new failure |
| `docs/b8d.md` | b8d: b8c plus the materialmap redirected to BC1 `hand_sss_mask_ng`; result: still hung, both R8 and BC1 fail in the materialmap role |
| `docs/b8e.md` | b8e: b8c plus `usematerialmap 0`; result: still hung, the edit did not gate the request |
| `docs/b8f.md` | b8f: b8c with the `materialmap` and `usematerialmap` lines removed; built, self-tested and dry-run, not installed |
| `docs/diag_abort.md` | static analysis: every abort-flag writer, the materialmap request path, and flag `0xE1` |
| `docs/test_register.md` | table of baseline and B1-B8f, evidence, failed-resource diffs and the remaining unknowns |

## 4. Rules

- Code and documentation only; no game-derived files, ever.
- No third-party binary downloads or external modding tools.
- No personal names, user names or user paths in files or commit metadata.
  Commits use a neutral author (`tew_texture_import <tew_texture_import@localhost>`).
- The pipeline never deletes files; leftovers are listed (`sandbox.py clean`
  moves them inside the sandbox).
