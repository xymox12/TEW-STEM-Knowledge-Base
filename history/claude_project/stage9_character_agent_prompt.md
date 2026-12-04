# Stage 9: character export for every main-game character

Context: the map export is finished (last commit `89dfd23` in `tew_map_export`). The character pipeline lives in `Command_console\tew_character_export\` (name-pool fix in commit `239eea9`). It exports Sebastian (`pl` meshes, 43 textures, rigged glbs, a dance bake) but was built around him. Goal: the same repeatable, one-command export for every character in the main game's 15 chapters, with a characters tab in the existing GUI. Read both READMEs, `tew_character_export/docs/name_pool_fix.md` and `tew_map_export/docs/export_chapter.md` first. Outputs go under `Command_console\dump\characters\<id>\` (make it a new folder per character; don't overwrite `dump\characters_fixed\`).

## Rules (unchanged)
- Never run `EvilWithin.exe`. Don't modify the game install or the save folders.
- No third-party binary downloads or external modding tools (no Wraith).
- Python packages go into the PyCharm project venv only, never the global Python.
- Don't delete user files; leave leftovers under `dump\` and list them. A pipeline removing its own exact intermediate file is fine.
- Repo: code and docs only; everything extracted is git-ignored. No personal names, user names or user paths in files or commit metadata (neutral author). README must say how to regenerate everything.
- Don't touch `tew_map_export\flythrough\serve.bat` or the fly-through's `sebastian*.glb` files.
- Delegate bulk or mechanical work (inventories, tables, doc updates) to a cheaper model (Haiku, or Sonnet) where possible.
- STOP at every checkpoint and wait for the user, even when the next part looks straightforward.

## Known so far
- Characters live under `generated/nextgen/characters/<prefix>/<id>/model/*.bmd6model` (skinned md6), with textures under `.../model/texture/` and md6 defs at `generated/decls/md6def/`.
- The map exporter treats basenames matching `^(pl|em|np|cp|am|ch)\d` (or `_l1/_l2/_l3.md6`) as characters.
- `em/em1001` and `em/em1002`: 28 joints, ~650 vertices, sharing the `em1000_body_c_ng` texture; found in inner_recesses, chapter 10 and DLC2.
- Sebastian-specific parts of the current pipeline: the helper-bone rules (13 parsed, 12 applied), the `pl` model lists, material aliases and cards (e.g. `pl0010_eye_screen_ng` → `_video0`), and the one-off dance bake.

## Part 1: scoping (no generalisation yet)
1. Inventory every skinned model across all 14 main-game packages (and say which also appear in shared or DLC packages, but scope is the main game). Group by character id. For each id give: prefix, mesh count, LOD and outfit variants, joint count, texture count, which chapters ship it, and the display name where a decl or entityDef makes it clear. Flag ids with no rig.
2. Cross-reference the chapter entity tables: which character ids are spawned by entities (and how many times per chapter)? This links ids to real characters.
3. Run the current pipeline **unchanged** on three characters that differ from Sebastian: one human NPC (Joseph or Kidman), one common enemy (a Haunted) and one boss (the Keeper or Laura). For each report what works and what breaks: meshes, skin weights, skeleton, helper bones, materials and textures, and a render of the bind pose.
4. Propose the changes needed to generalise, sorted by how many characters each one unblocks.

**Checkpoint 1:** stop and report.

## Part 2: generalise
1. Replace hard-coded `pl` lists with the inventory (a character table: id → meshes, variants, textures).
2. Helper bones: keep Sebastian's rules as his, and add a safe generic default for every other character (leave helpers at bind/parented pose rather than inventing rules). Report which characters have helpers that visibly need rules.
3. Materials: resolve per character via the decls, with the same placeholder/heuristic reporting as the map manifests. Report per character.
4. Regression: Sebastian's meshes, textures and rigged glbs must stay byte-identical (or explain every difference).
5. Export the three Part 1 test characters plus three more of your choice, and validate every glb.

**Checkpoint 2:** stop and report.

## Part 3: one command and the GUI
1. `export_character.py --list / --character <id> / --all`, with the same build check, content-based cache, per-character manifest and report, and the same exit codes as `export_chapter.py`.
2. A characters tab in `export_gui.py`: the character list with status, options, disk estimate, progress, cancel, open output and open the glb in the fly-through `chapter.html` (or a small character viewer).
3. Acceptance run: `--all` for every main-game character. Give one table: id, name, meshes, joints, textures, placeholder materials, glb size, time, validate, warnings. Flag outliers.
4. Docs, README and screenshots; commit.

Out of scope: animations beyond the bind pose (the dance bake stays as it is; the user decides separately on the new bake in `dump\characters_fixed\out\`).

**Final checkpoint:** stop and report.
