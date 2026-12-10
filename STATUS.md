# TEW Knowledge: status (2026-11-30)

Start here. Read [DISCLAIMER.md](DISCLAIMER.md) first. Each line links to the topic file that holds the detail; evidence tags as in [README.md](README.md). The long-form status as it stood on 2026-11-30 (per-test results, texture-import history, superseded next steps) is kept verbatim in [history/status_2026-11-30.md](history/status_2026-11-30.md); references elsewhere to a STATUS.md section that is no longer here point to that copy.

**Open items:** [registries/open_items.csv](registries/open_items.csv), ~~227 rows (36 high, 136 med, 55 low)~~ → ~~228 rows (36 high, 137 med, 55 low; CHR-O45 added 2026-11-30 from the README review)~~ → ~~230 rows (36 high, 138 med, 56 low; TEX-OI-54/55 added 2026-12-01 from the shoes draw-list work)~~ → ~~**237 rows (38 high, 140 med, 59 low)**~~ → ~~**238 rows (38 high, 141 med, 59 low)**~~ → ~~**239 rows (38 high, 142 med, 59 low)** (CHR-O49 added 2026-12-07 for the body-swap tool)~~ → ~~**244 rows (38 high, 145 med, 61 low)**~~ → **247 rows (38 high, 147 med, 62 low)** (ENR-OI-01..05 added 2026-12-07 for the enemy randomiser; CHR-O50 to O52 added 2026-12-10 from the Leslie build) (237 recount with `csv.DictReader` 2026-12-06: the 230 line was one short and 36 high was one short; TEX-OI-57..60 added from the Blender look-dev pass; CHR-O46 added 2026-12-07 from the meshKit/cloth analysis; CHR-O47 added closed from the her-rig load crash; CHR-O48 added 2026-12-07 from the Joseph swap feasibility scan); ~~61~~ → ~~62~~ → 63 with a status beginning "closed" (recounted 2026-12-01 with `csv.DictReader`; CHR-O45 closed 2026-12-04; CHR-O47 closed 2026-12-07). The 2026-11-30 trim counted 166 rows as not closed; some of those say "verified in output" or "fixed" without the word "closed" (for example MAPF-OI-41, -46, -48).
**Release tracker:** the "TEW release TODO" sheet (README convention 8, private to the owner).

## What works

- **Map export** (`tew_map_export`, `main` @ `67dbea9`). All 14 packages (15 chapters) export and validate with 0 errors: 80,070 mesh placements at stage A, 78,729 used in the glb, 10,980 vegetation instances, 5,798 map lights, 326 emissive materials (2026-11-18 re-export; chapter 8 re-exported byte-identical 2026-11-24). [pipelines/map_export.md](pipelines/map_export.md)
- **Character export** (`tew_character_export`, `main` @ `29c0672`). 209 ids, 1,157 meshes. One command gives a textured glb, a skinned glb with the stored armature and a Three.js pose viewer; `--include-damage` and `--textures full` work on `main`. FK only, no animation decode, no subsurface scattering. [pipelines/character_export.md](pipelines/character_export.md), [formats/character_rig.md](formats/character_rig.md)
- **Viewers**: fileroom tour and chapter viewer in `tew_map_export/flythrough/`. [pipelines/viewers.md](pipelines/viewers.md)
- **Texture re-import** (`tew_texture_import`, `master` @ `55ad2df`). Proven in game: re-encoding a virtual-texture atlas rect (route B7: Sebastian's clothes, damage clothes, face on all three head records, raincoat, accessories), and replacing `.bimage` payloads in the packages (hair, beard), all through `install_mod.py` / `patch_packages.py` with backups and uninstall. The live install was returned to stock on 2026-11-24. [pipelines/texture_import.md](pipelines/texture_import.md), [experiments/texture_import_tests.md](experiments/texture_import_tests.md)
- **Loose files in game** (memory-only hook, `loose_mode.py`): a loose `.bimage` overrides the packaged one (blue hair, TEX-T56; reversible by restart). [engine/loose_files_v2.md](engine/loose_files_v2.md)
- **Shader swap** (development route): a replaced pixel shader plus a loose texture changed Sebastian's clothes in game (tweed, TEX-T57). B7 stays the shipping route. [engine/renderprogs.md](engine/renderprogs.md)
- **Body-swap tool** (`tew_body_swap`, 2026-12-07): one CLI (`bodyswap.py`) with `scan`/`map`/`build`/`check`/`decl`/`render`/`dry-run`/`install`/`uninstall`/`status`/`package`, driven by a per-character JSON profile; the offline regression rebuilds the Joseph build byte-for-byte (mesh, both player decls, prop decl, both chapter-6 dry runs) and the scan rejects Tatiana's profile as a poor candidate. [pipelines/body_swap.md](pipelines/body_swap.md) Leslie (`pl3100`, poor verdict, built with `--accept-poor`) installed on chapter 6 2026-12-09 with material overrides for hair, lashes, eye and eye occlusion; **in-game test pending** (CHR-O50, body_swap.md s.8).
- **Enemy randomiser** (`tew_enemy_randomizer`, **prototype**, 2026-12-07): offline permutation of whole enemy-record placement transforms in a chapter's `.entitysource` (same-layer default), package build with insert-and-shift, stock check before install. Chapter 3 seed-1 same-layer package PASS in game 2026-12-07 (enemies at new spots, no crash, waves trigger; restored afterwards); all 14 chapters decode, and the 11 with candidates build and verify offline. [pipelines/enemy_randomizer.md](pipelines/enemy_randomizer.md)
- **Blender look-dev preview** (2026-12-06, TEX-T62): a Blender 5.3 scene for `pl0000` with the 12 default game material slots, five `TEW_*` groups plus an overlay, a look loader with a 1 s watch and a bimage compression preview; a chapter 5 `CH5_Morgue` rig from the `inner_recesses` lights. Patch CIEDE2000 0.8-5.1 per part; preview only, no game writes. [pipelines/blender_lookdev.md](pipelines/blender_lookdev.md)
- **Negative results** worth knowing: the non-virtual decl route (`usevirtualmapping 0`) loads but is never sampled, so it cannot change a texture; `productionMode 3` blocks loose files without the hook. [DECISIONS.md](DECISIONS.md), [formats/virtual_textures.md](formats/virtual_textures.md)

## Rebuild readiness (2026-11-30): all 11 prompts pass

Every exporter function was rebuilt by a fresh agent from the KB alone and compared with the real tools (map: `tew_map_export` @ `67dbea9`; characters: `29c0672`). Prompts, briefs and the History of each run: [prompts/README.md](prompts/README.md).

| Prompt | Function | Result |
|---|---|---|
| map_01 | package reader, 29 packages | PASS first build (2026-11-25) |
| map_02 | entity records, resolver, placements, 14 chapters | PASS first build (2026-11-25) |
| map_03 | meshes, vegetation, glb writer (ch8, ch9) | PASS first build (2026-11-25) |
| map_04 | lights, 14 chapters | PASS on build 4 (2026-11-27b) |
| map_05 | materials and textures (ch8) | PASS first build (2026-11-27) |
| map_06 | full map exporter (ch9) | PASS on build 3 after a fix round (2026-11-28) |
| char_01 | character reader, skeleton, skinned glb | PASS after two fix rounds (2026-11-29) |
| char_02 | Sebastian `pl0000` end to end | PASS on build 3 after a fix round (2026-11-29) |
| char_03 | textures and materials, 7 variants | PASS on build 2 after two fix rounds (2026-11-30) |
| review_00 | cold reads of both guides | two rounds, all items resolved (2026-11-25) |

Each failed build left the KB more exact; the per-run notes are in [history/notes/](history/README.md) (`rebuild_test_*`). Lessons now in the prompts and briefs: value-level worked values catch slips that counts miss; builders must report only measured values ([prompts/_builder_brief.md](prompts/_builder_brief.md)); the 32-byte vertex stride and the packed-normal formula are the most repeated slips (traps in the char prompts, [formats/models.md](formats/models.md), [formats/character_rig.md](formats/character_rig.md)). Not covered by a rebuild prompt: viewers, ~~GUI,~~ Blender import, ~~texture-import tools,~~ collision; the loose-file hook. → Prompts for the texture importer (tex_01 to tex_04) and the export GUI (gui_01) written 2026-12-04, not run yet ([prompts/README.md](prompts/README.md)).

## Release state (2026-11-30)

- Release blockers fixed and merged: CHR-O29/CHR-O30 (character texture-mode cache and validation) and MAPF-OI-50 (map README `--game` examples). [history/release_build_test_2026-11-24.md](history/release_build_test_2026-11-24.md), [history/release_fixes_2026-11-24.md](history/release_fixes_2026-11-24.md)
- Repos, all on their release branch with an MIT `LICENSE` commit on top (2026-11-30): `tew_map_export` `main` @ `37e96a9` (code as tested at `67dbea9`); `tew_character_export` `main` @ `05b1943` (code as tested at `29c0672`); `tew_texture_import` `master` @ `55ad2df` (`damage-rect` fast-forwarded, plus `scripts/loose_mode.py`, which had never been committed). The release branches (`release-docs`, `release-fixes`, `damage-export`, `damage-rect`) are merged and deleted; older side branches (`dance` in the map and character repos, `helper-drivers` and `hierarchy-search` in the character repo) are unmerged and not part of the release. None has a remote; git bundles of all three and the KB are backed up off the machine (2026-11-30). [paths.md](paths.md)
- Licence: MIT, "The TEW Knowledge authors", in the KB and all three repos ([LICENSE](LICENSE)).
- Done 2026-11-30: `Command_console\dump\` pruned from the approved Cleanup list (about 250 GB); developer email cvar defaults redacted; `_tmp_*` drafts and byte-identical duplicates removed from `history/`.
- Smoke test PASS (2026-11-30): all 14 chapters and six characters exported fresh from the stock install on the release branches; every export validates and matches the existing exports in every compared count ([history/smoke_test_2026-11-30.md](history/smoke_test_2026-11-30.md)). ~~No release items remain open.~~ → Repo READMEs rewritten at the top for the release (2026-11-30). ~~One decision left before publishing the character exporter: rigged `pl0000` for new users (CHR-O45).~~ → CHR-O45 fixed 2026-12-04: without `rig/hierarchy_stored.json`, `pl0000` is rigged from the stored parent arrays, byte-identical to the export with the file (`tew_character_export` `main` @ `3908bbd`, [history/chr_o45_fallback_2026-12-04.md](history/chr_o45_fallback_2026-12-04.md)). No release items remain open.

## Open questions worth knowing

High-priority rows still open in the registry, grouped:
- **Console and launch** (static only, never tested in game): `+set` on the launch line (CON-01), `vt_setSource` handler identity (CON-05, CON-06, IDX-01), live cvar writes (CON-15), console gating (CON-18), sessions not run (CON-09 to CON-11, CON-13, CON-14). [engine/console.md](engine/console.md)
- **Sandbox**: a copied install was never launched (CON-08, CON-12). [paths.md](paths.md)
- **Map**: save-route class filter (MAPF-OI-08), probe-area label (MAPF-OI-29, IDX-02), README light-scale doc error (MAPP-O19).
- **Characters**: ~~a fresh user gets no rigged `pl0000` without the generated `rig/hierarchy_stored.json` (CHR-O45, med)~~ → fixed 2026-12-04 (CHR-O45 closed); Keeper hammer socket (CHR-O07); 15 spawned ids dropped by backslash md6def paths, so 97 should be 112 (CHR-O43, low); a second variant in a shared `--out` overwrites the first one's texture tables (CHR-O44, low). Joseph (`pl9000_ng`) player-body swap scanned 2026-12-07: uniform 96.4 % scale, no skirt/cloth, hands solved; face albedo binds via the common `pl9010_head_c_ng`, eye/arm rects are missing in 7/6 chapters, and his own head prop `pl9010` matches `pl0010` on 76/77 joint names (CHR-O48). → automated 2026-12-07 as `Command_console/tew_body_swap` (one CLI + profiles; the Joseph rebuild is byte-identical, CHR-O49). [experiments/joseph_swap_scan_2026-12-07.md](experiments/joseph_swap_scan_2026-12-07.md), [pipelines/body_swap.md](pipelines/body_swap.md)
- **Textures**: VT header page-grid size (TEX-OI-01); normal/spec atlas segments have no encoder yet (TEX-OI-37); exact shader-resource bind wrapper (TEX-OI-52); Sebastian's boots can be isolated from the rest of `pl0000_tools_c_ng` by a per-draw material repoint plus a shader on the unused plain `_onlyvmtrs` program, not yet tested in game (TEX-OI-54; [experiments/shoes_isolation_2026-12-01.md](experiments/shoes_isolation_2026-12-01.md)).

## Next steps

1. ~~Finish the release items above (owner).~~ → done 2026-11-30; publish when ready (from a fresh history: the developer emails are in earlier KB commits).
2. Optional texture work: normal/spec segment encoders (TEX-OI-37); loose-route protocol items T1/T4 (CON-23).
3. Optional map/character fixes from the registry (CHR-O43, CHR-O44, MAPF-OI-61 moveable-light `noShadows`).

## Canonical locations

- **Working copy**: `<Command_console>` (repos and `dump\`); the only stock install is `<stock install>`, the live install is `<live install>` (placeholders for your own folders, defined in [paths.md](paths.md), "About the paths in this KB").
- **Knowledge base**: `<KB>`. Index in ~~[README.md](README.md)~~ → [INDEX.md](INDEX.md) (moved 2026-12-05; README.md is now the newcomer introduction and quickstart), policies in [DECISIONS.md](DECISIONS.md), tables in [registries/](registries/), history in [history/README.md](history/README.md).
- **Project history**: claude.ai project "Character and Map" (private); copies in [history/claude_project/](history/claude_project/INDEX.md).
