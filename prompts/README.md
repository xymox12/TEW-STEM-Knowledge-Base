# Rebuild prompt library

Ready-to-use agent prompts for rebuilding each function of the map and character exporters from this knowledge base alone, then checking the result against the real tools. Each prompt points its agent to the exact sections it needs, so a build starts with the least research.

## How to run one

0. Tell both agents your folders for the placeholders the prompts use (`<stock install>`, `<live install>`, `<Command_console>`, `<rebuild_test>`; defined in [paths.md](../paths.md), "About the paths in this KB"). The prompts never name a real path.
1. Pick a prompt below, and check its "Depends on" line: those prompts should have passed first.
2. Give a **builder** agent the prompt file and `prompts/_builder_brief.md`, and tell it to do the Builder part. It writes only to `<rebuild_test>\<run name>\`.
3. When it finishes, give a **separate comparer** agent the same prompt file, `prompts/_comparer_brief.md` and the builder's run folder, and tell it to do the Comparer part. The comparer fixes KB gaps in place and writes `history/notes/rebuild_test_<run name>_<date>.md`.
4. If the comparer filled any gap the builder hit, run the builder again on the failing parts. A function passes only when a cold build meets the criteria.
5. Add the run to the prompt's History table and to the "TEW release TODO" tracker (README convention 8).

Run names are `<prompt id>_<date>`, e.g. `map_02_placements_2026-11-26`. Use a separate agent for each role: a builder that has seen the tool code is no longer a test of the KB.

Before a round of builds, or after either rebuild guide has been edited, run `review_00_cold_read.md` first. It finds blockers and guesses without writing any code.

## The prompts, in dependency order

| Prompt | Function | Scope | Depends on | Last result |
|---|---|---|---|---|
| [review_00_cold_read](review_00_cold_read.md) | Cold read of a rebuild guide (no code) | map or character guide | none | 2026-11-17: 4 blockers, 33 guesses, all filled |
| [map_01_package_reader](map_01_package_reader.md) | `.tangoresource` directory, name pool, decompression | 29 packages | none | 2026-11-17 and 2026-11-25: exact match, 29/29 packages, 460,029 resources |
| [map_02_placements](map_02_placements.md) | Decl parser, entitysource parser, model resolver, placement filter | 14 chapters | map_01 | 2026-11-25: third build, comparison against a fresh 14-chapter reference — all criteria match at record level (145,400 records; 0 cache/resource mismatches; stage A/B counts); [note](../history/notes/rebuild_test_map_02_placements_2026-11-25.md) |
| [map_03_meshes_and_glb](map_03_meshes_and_glb.md) | LMB and MD6 readers, vegetation instancing, glb writer | chapters 8 and 9 | map_01, map_02 | 2026-11-25: second build, compared against a fresh ch8+ch9 `--textures off --no-lights` reference — all criteria PASS (0 index mismatches on 783 + 1,591 primitives; vegetation 10,980 within 1.2e-7); [note](../history/notes/rebuild_test_map_03_meshes_and_glb_2026-11-25.md) |
| [map_04_lights](map_04_lights.md) | Light decode and glTF lights | 14 chapters | map_01, map_02 (decls) | 2026-11-17: match except the exporter's `_dmg` bug (fixed) |
| [map_05_materials_textures](map_05_materials_textures.md) | `.bimage` decode, VT rects, PBR mapping, emission | chapter 8 | map_01, map_02, map_03 | 2026-11-17: 1,219 of 1,241 match; R8 codec bug found (fixed) |
| [map_06_full_exporter](map_06_full_exporter.md) | Map exporter end to end | chapter 9 | map_01 to map_05 | 2026-11-28: counts/geometry/materials PASS; FAIL on 33 PNG alpha and 10 parked lights' `startOff`/`off` → fix round: all criteria PASS (2,232/2,232 PNG pixel-identical, 0 light-extras differences); no further cold build needed |
| [char_01_reader](char_01_reader.md) | Character reader, stored skeleton, bind pose, helpers, bare skinned glb | Sebastian and 3 others | map_01 | 2026-11-17: pass on 2nd build |
| [char_02_sebastian_full](char_02_sebastian_full.md) | Character exporter end to end | Sebastian (`pl0000`) | map_01, char_01 | 2026-11-18: passes after 4 passes; normal-map truncation unconfirmed |
| [char_03_textures_set](char_03_textures_set.md) | Character textures and materials end to end | 7 variants of 5 characters | map_01, char_01 | ~~2026-11-18: all pass on 2nd pass~~ → 2026-11-29 comparer: geometry/skins, materials (occlusion slot, samplers), four image slots and the assembly storage table FAIL against a fresh `release-fixes` @ `29c0672` reference; gaps closed, cold build needed ([note](../history/notes/rebuild_test_char_03_textures_set_2026-11-29.md)); 2026-11-29b comparer: eight criteria PASS, FAIL on node names/joint slots/IBM/weights/materials/two image slots; fix round of the same run: eight criteria, all acceptance rows and all worked values PASS, FAIL left on em8400 `--attachments` geometry (glTF bind BP instead of game-space inverse IBM) and pl1000 `render_order` on hair/lash — both rules now in the KB, cold build still needed ([fix-round note](../history/notes/rebuild_test_char_03_textures_set_2026-11-29b.md)); fix round 2: both fixed criteria PASS, every other row unchanged, **char_03 now passes**, no further cold build |
| [tex_01_bimage_and_packages](tex_01_bimage_and_packages.md) | `.bimage` writer; replace a `.bimage` payload in the 21 packages (in place, stacked, insert-at-position) | hair and beard payloads, clothes diffuse | map_01 | not run yet (written 2026-12-04) |
| [tex_02_vt_tiles](tex_02_vt_tiles.md) | VT diffuse segment encoder and B7 tiles | clothes rect and damage rect (variant C) | map_01, map_05 | not run yet (written 2026-12-04) |
| [tex_03_atlas_repack_install](tex_03_atlas_repack_install.md) | Atlas repack, verify, install / status / uninstall on a throwaway game root | clothes + damage, `common` atlas | tex_02 | not run yet (written 2026-12-04) |
| [tex_04_profile_installer](tex_04_profile_installer.md) | Profile installer: masked edits into `common` and a chapter atlas, full and delta backups | `accessories_real` profile | tex_02, tex_03 | not run yet (written 2026-12-04) |
| [gui_01_export_gui](gui_01_export_gui.md) | Export GUI: command lines, settings, cancel, disk estimate, viewer URLs (drives the real exporters and viewers) | Chapters and Characters tabs, 11 scenarios | none | not run yet (written 2026-12-04); no acceptance numbers until the first comparer records them |

Open confirmations, still outstanding: map_06 metadata (E-OI-13/14)~~, char_02 normal truncation, and a further KB-only pass of char_03 (fix round closed the attachment bind-space and render-order rules but left two FAILs)~~ → char_02 normal truncation confirmed 2026-11-29c and char_03 passed in its fix round 2 (rows above; STATUS.md "Rebuild readiness") (2026-12-04).

## Shared rules

- [_builder_brief.md](_builder_brief.md): what a builder may read (the cited KB sections only; no `history\`, tool code, `dump\` or earlier rebuilds, except named earlier outputs as data), the stock install check, BUILD_LOG with GUESS, BLOCKER and CONFLICT, and the final report.
- [_comparer_brief.md](_comparer_brief.md): how to make the reference with the real tool (stock install, fresh folder, same environment), content comparison where bytes depend on the PNG encoder, how to close gaps in the KB, and when a second build is needed.

The prompts point at the build steps of [pipelines/map_export_rebuild.md](../pipelines/map_export_rebuild.md) and [pipelines/character_export_rebuild.md](../pipelines/character_export_rebuild.md). Since 2026-11-25 each step holds its own final rules and starts with a "Read with:" line, so a prompt can cite steps by number.

## Not covered

No prompt exists for these, because the KB has no build guide for them, or they were never part of the rebuild tests:

| Part | Why |
|---|---|
| Fly-through viewers (`index.html`, `chapter.html`) | Described in `pipelines/viewers.md` (controls, behaviour), but there is no build guide |
| Character pose viewer | Reused from `reference_code\character_viewer_index.html`, not rewritten |
| ~~Export GUI (`export_gui.py`)~~ | ~~Described in `pipelines/map_export.md` and `character_export.md`; no build guide~~ → covered by gui_01 (2026-12-04) |
| Fly-through slimming and route planner | Out of scope of the 2026-11-18 tests |
| Blender import | Not documented |
| Collision export | A separate future development stage |
| Virtual-texture page decoder | Reused by emulation (`reference_code\tew_page_emu.py`, needs `EvilWithin.exe`), not rewritten |
| ~~Texture importer (`tew_texture_import`)~~ | ~~Documented in `pipelines/texture_import.md` and `formats/virtual_textures.md`, but has no rebuild guide yet~~ → covered by tex_01 to tex_04 (2026-12-04), which cite the topic files directly (there is still no rebuild guide) |
| Loose-file hook (`loose_mode.py`) and the in-game tests | A memory patch of the running game; nothing to compare offline (`engine/loose_files_v2.md` s.7) |
| Texture-import art helpers (`make_hair_from_image.py`, `build_head_edit.py`, bakes, tints, the Skin Studio GUI) | Art-specific preparation of the source images; the prompts take their outputs as inputs |
