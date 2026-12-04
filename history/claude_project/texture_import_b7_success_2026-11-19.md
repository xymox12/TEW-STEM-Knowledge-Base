# Texture import: the atlas route works (2026-11-19)

**Result:** Sebastian's clothes show the modded diffuse in game, in the real install (<GAME_ROOT>), chapter 5. First test used the red-tinted version of the user's modded diffuse (paisley waistcoat pattern visible, shirt/waistcoat/trousers red). Normal load, no hang. Screenshots taken 2026-11-19 21:03 and 21:04. The tinted build was then uninstalled; atlas confirmed original.

## How it works
- The clothes material `pl00_clothes_c_ng` stays virtual. No decl or package edits.
- The modded diffuse is written into the clothes rect (26880, 26880, 3840², mips 0–6) of `virtualtextures\common_vmtr.pages`, by re-encoding segment 0 of each page record with our own encoder (scripts/tew_page_encoder.py) and repacking the atlas (scripts/patch_vt_pages.py) with every child link/size recomputed.
- 1,366 clothes pages: 1,350 re-encoded at QP 100 (header bytes 0/1), 16 without a diffuse segment left unchanged. Slots 0 and 2–5 (spec/power, normal, etc.) byte-identical. Atlas +6,050,176 B. Seams: max 8/255 between neighbouring page borders.
- Install/uninstall: `.venv\Scripts\python scripts\patch_vt_pages.py install --tiles <tiles dir> --qp 100` / `status` / `uninstall` (from tew_texture_import). Backup `common_vmtr.pages.b7.bak` next to the atlas; uninstall restores it byte-for-byte. Original atlas sha256 b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00 (3,547,940,032 B).
- Quality ceiling: the diffuse format is 4:2:0 (chroma at half resolution), as for all of the game's own pages.
- Encoder details: docs/b7_encoder_e1.md, e2.md, e3.md (commits 1b03935, f37d6a4, 57719f1). The non-virtual (decl) route was abandoned after 11 hangs; see claude/texture_import_decl_patch_checkpoint1.md.

## Install note
The first install attempt refused because a `common_vmtr.pages.b7.bak` already existed. It came from the agent's own interrupted install run against the game folder (backup copied, swap never happened; atlas verified original). Rule since then: the agent runs only dry runs and sandbox copies; the user runs real installs. The script should clean its own .b7.bak/.b7.tmp on failure.

## Next steps (immediate)
1. Real mod: tiles from the lossless baked untinted diffuse → sandbox verify → user installs; check in several chapters, close up and at distance.
2. Clean-up: commit or park the b8c–b8f package-variant work; confirm all 21 packages original; record the B7 success in docs/test_register.md.
3. Epic "Verify files" or a game update restores the original atlas; re-run the install afterwards.

## Roadmap after the real clothes work (suggested 2026-11-19)
1. **Finish the clothes:** the damaged-clothes material `pl00_clothes_damage_c_ng` (own rect 23040, 19200, 3840² in common_vmtr) still shows the original. Same pipeline, second rect.
2. **Turn it into a tool:** `install_mod.py` driven by a mod profile (list of material name → source image). It looks up each material's rect in the .vmtr by name, builds the tiles, applies **all** rect edits in one repack (each install rebuilds from the original backup, so mods must be combined, not stacked), keeps the manifest, and uninstalls to the original. Detects materials sharing a sheet (e.g. damage variants) and warns.
3. **Round trip from the exporter:** make sure the character exporter's PNG for a VT material is exactly the layout the importer expects (rect crop, colour, orientation), so the workflow is export → edit in an image editor → import, with a check that an unedited export re-imports bit-identical (or within encoder tolerance).
4. **The face:** `pl0000_head_c_ng` (rect 28800, 24960, 1920² in common_vmtr). The diffuse route is the same; note the sheet also carries ears/teeth/tongue (pl0010_face_c_ng and pl0000_teethtongue_c_ng alias it).
5. **Plain .bimage textures** (hair, beard, eyelashes, other characters' non-VT maps): these are ordinary package entries, so replacing their payload in the packages (insert-at-position, proven offline; no decl change and no name change, so the hang trigger doesn't apply) should work. One in-game test with a hair-colour change would confirm it.
6. **Other atlas slots** (normal, spec/power, second plane set) only if a mod needs them: each has its own segment decoder (FUN_1402e2930, FUN_1402e2d20, FUN_1402e25f0, FUN_1402e22f0), so each needs its own encoder pass, validated the same way.
7. **Other atlases:** per-chapter `*_vmtr.pages` (map surfaces, some character parts such as pl0000_tools_metal_c_ng) use the same record format, so the tool generalises to map texture mods.
