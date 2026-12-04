# Release build test, 2026-11-24

Fresh exports from the stock reference install, run by Claude in the desktop app's Linux shell on the user's PC (Python 3.10.12, numpy 2.2.6, Pillow 12.3.0, unicorn 2.1.4, pefile 2024.8.26, capstone 5.0.9). Earlier exports were made in Windows Python 3.13.

- Game root: `<OLD_GAME_ROOT>` (stock: `common_vmtr.pages` 3,547,940,032 B; exe 39,395,328 B, sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`). The live install `TheEvilWithin` was not used: it carries the C6 atlas (common 3,573,768,192 B) and the patched hair/beard packages.
- Output: `Command_console\dump\kb_release_test_2026-11-24\` (new folder; nothing else in `dump\` was written).
- Code: `tew_map_export` working tree on `main` @ `2bcb3fd`. `tew_character_export` `main` @ `9bcc6b6` and `damage-export` @ `3f46f48`, each taken with `git archive` into a scratch folder, so the user's checkout was not touched.
- The shell stops background jobs when each command returns, so every export ran in foreground chunks of up to 170 s. The step cache resumed each chunk.

## 1. Map, chapter 8 (`a_planted_seed_will_grow`), `--textures half`

`export_chapter.py --game <TheEvilWithin_old> --chapter 8 --out <test>/map_ch8`: status ok, validate OK, max placement error 0.0 over 20; 146.3 s for the last chunk.

| Count | Fresh 2026-11-24 | `dump\chapters` 2026-11-18 |
|---|---|---|
| records / placements / used / skipped | 5,186 / 2,664 / 2,619 / 45 | same |
| nodes / meshes / primitives / materials / images | 2,913 / 394 / 783 / 418 / 1,241 | same |
| lights (on / off / moveable) | 291 (283 / 8 / 19) | same |
| vertices / triangles | 773,978 / 556,628 | same |
| glb bytes | 30,861,600 | 30,861,600 |
| glb sha256 | `0c259d35dbf3dad87e31...` | `0c259d35dbf3dad87e31...` (byte-identical) |

**PASS**: byte-identical across OS and Python versions.

Side finding: `--list` reports every chapter in `dump\chapters` as "outdated (exporter code)". The manifest `code` hash is `521ee23d...` for the 2026-11-18 export and `d3d725bf...` now (code changed after that export). The glb output for ch8 is the same. Also, the README examples use `--game "<GAME_ROOT>"`, which is the modded live install (MAPF-OI-50).

## 2. Character `pl0000` (Sebastian), `--textures half` (default)

`TEW_GAME_ROOT=<TheEvilWithin_old> TEW_WORK=<test>/char_<branch> export_character.py --character pl0000 --out <same> --no-render`. The rig inputs (`rig/*.json`, `rig/hinges.js`, `hierarchy_search/package_inventory.json`) were copied from `dump\characters`. The table step gave 209 ids, 1,157 meshes and 781 materials. The export gave 18 materials (9 VT, 6 bimage), 149 joints, validate OK.

| Run | `pl0000.glb` | `pl0000_rigged.glb` |
|---|---|---|
| reference `dump\characters\pl0000\out` (2026-11-17) | 13,871,336 B | 14,523,644 B |
| fresh `main` | 13,896,036 B, sha256 `82a497465e66164a...` | 14,548,344 B, `06c8c5c5665b2446...` |
| fresh `damage-export` | identical to `main` (same sha256) | identical to `main` |

Diff of fresh `main` vs the reference: the glTF JSON differs only in `bufferViews`/`buffers` (offsets and lengths). Meshes, accessors and materials are equal. The 27 embedded images differ in PNG bytes, but all 27 are **pixel-identical** (RGBA compare). The +24,700 B is PNG encoding only. It explains the 2026-11-18 "cause not traced" sizes; the export content is unchanged. **PASS** (content); bytes depend on the PNG encoder.

## 3. Character `pl0000`, `--textures full`

| Run | decode | glb | images in glb | materials with baseColor texture |
|---|---|---|---|---|
| `main`, fresh work folder | 10 PNG, 14.9 MB | 7,096,072 B | 10 | **4 of 12** (VT materials untextured); validate still OK |
| `damage-export`, fresh work folder | 43 PNG, 119.7 MB | 16,224,804 B | 27 (12 at 1024^2, VT up from 960) | 11 of 12 |
| `main`, after a half export in the same work folder | step ran | byte-identical to the half glb (`82a49746...`) | 27, half-size | 11 of 12, but half-res |
| `damage-export`, after a half export in the same work folder | decode re-ran with `--vt-mip 0` but output stayed 42.2 MB; rerun "cached" | 13,896,036 B (same size as half) | 27, VT at 960^2 (half) | 11 of 12, half-res |

Results:
- The `main` bug (CHR-B25) is confirmed: `--textures full` leaves the VT materials untextured, and `validate` does not catch it (CHR-O30).
- `3f46f48` fixes it on a fresh work folder.
- New: on both branches, a `--textures full` run in a work folder that already holds a half export silently produces the half-res textures. The decode step's cache inputs (`bimage_jobs.json`, `material_table.json`, scripts) do not include the texture mode. When it does run, the decode output did not change either, so existing PNGs in `textures/char` are apparently not replaced. Workaround: use a fresh `TEW_WORK` or `--force` for full exports (`--force` not tested). CHR-O29.

## 4. Did the texture work after 2026-11-18 change what the cold rebuilds tested?

The KB-only rebuild tests (package reader, entity/placement resolver, character reader, map mesh readers and glb writer, lights, materials and textures, and the map ch9, pl0000 and five-character end-to-end builds) all ran on 2026-11-17/18. Checked here whether the later raincoat, accessory, VT and damage work changed the code or the KB rules behind them:

- **Map code:** no change to `tew_map_export/scripts` after the 2026-11-18 re-export. The only later commits (`6dcd778`, `2bcb3fd`) touch `flythrough/` viewer files, and the working tree has only an untracked `tew_lights.prev6.py`. `tew_texture_import` imports the map and character scripts read-only (its `config.py` says "imported, never modified"). The ch8 byte-identical result (s.1) agrees.
- **Character code:** `main` has no code change after 2026-11-18 (`9bcc6b6` is the docs move). `damage-export` changes 8 scripts. All of it is behind `--include-damage`, except the missing-`covermap` own-rect fallback in `material_resolver.coverage()`. Across all decls that fallback affects one prop decl (`or_door_02_barred_ng`) and no character material. `em1100` (the Sadist cut-out test character) is byte-identical on both branches: `em1100.glb` sha256 `6bedaa6fdc265fbf...`, rigged `b04e40a10fc880e7...`. The 2026-11-16 reference has the same size, 5,115,920 B; its hash was not compared.
- **KB rule files:** no commits after 2026-11-18 to `formats/bimage.md`, `entitysource.md`, `lights.md`, `models.md`, `probes_envareas.md`, `save_zwei.md`, `engine/layers_state.md`, `pipelines/map_export.md`, `map_export_rebuild.md`, `character_export_rebuild.md` or `reference_code/`. Changed:
  - `virtual_textures.md` (+158/-28): in-place corrections to page-record field meanings (segment lengths, child links, exact file length, diffuse codec). The exporters decode pages through the reused emulator and still treat those fields as not needed for offline reads.
  - `tangoresource.md` (+25/-2): payload replacement and loader wording.
  - `decl_material.md` (+1): the compiled-program sampler census.
  - `character_rig.md` (+69): damage shells and the mesh-kit trigger.
  - `character_export.md` (+32): s.17.14, `--include-damage`.
  - None of these changes a rule that a rebuild test used.
- **Conclusion:** the 2026-11-17/18 rebuild results still describe the current code. What has changed is the guide text. The 2026-11-24 review corrected the export docs to match code that already existed (codec from `f21`, mesh-cache key, light counts, a prerequisites block), so the guides as they stand now have not been cold-read or cold-built. The outstanding confirmation passes were already open before this: map E-OI-13/14, pl0000 normal truncation, and the five-character KB-only pass 3.

## 5. Not tested

All other chapters and characters; `--include-damage`; `--textures full` for maps; the viewers; the texture-import tools (they write to the game install).
