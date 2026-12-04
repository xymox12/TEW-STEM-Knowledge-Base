# Stage 9, Part 3: one command, the GUI characters tab, and two fixes

## Context
Part 2 is done on branch `stage9-generalise` in `Command_console\tew_character_export\` (commits `0482ad2`, `c35403a`, `8444101`, `ceee904`; not merged). Read first:
- `dump\characters\_inventory\checkpoint2.md`, `docs/character_table.md`, `docs/character_export.md`, `docs/stage9_regression.md`
- `scripts/export_one.py` (the per-id driver), `character_table.py`, `pkgscan.py`, `material_resolver.py`, `char_rig.py`
- `tew_map_export/scripts/export_chapter.py` and `export_gui.py`, and `tew_map_export/docs/export_chapter.md`: the CLI, cache, manifest, exit codes and GUI conventions to match

**Priority.** The user will mostly export one character at a time; `--all` is future-proofing. So picking, exporting and viewing **one** character must be quick and clear. `--all` must work and be resumable, but it doesn't need to be fast.

## Rules (unchanged)
- Never run `EvilWithin.exe`. The VT page decoder only emulates it in Unicorn, which is allowed. Don't modify the game install or the save folders.
- No third-party binary downloads or external modding tools (no Wraith).
- Python packages go into the PyCharm project venv only. In a sandbox shell, use a throwaway venv and say so.
- Don't delete user files. List leftovers under `dump\`. A pipeline may remove its own exact intermediate file.
- Repo holds code and docs only; extracted data is git-ignored. No personal names, user names or user paths in files, logs that get committed, or commit metadata. Author: `tew_character_export <tew_character_export@localhost>`. Note that the per-character logs under `dump\` currently record the full venv path including the Windows user name. That's fine in `dump\`, but keep it out of anything committed, including screenshots.
- Don't touch `tew_map_export\flythrough\serve.bat`, the fly-through's `sebastian*.glb`, `dump\characters_fixed\`, or Sebastian's legacy work folder `dump\characters\` (other than reading it).
- Sebastian's regression from Part 2 must still hold at the end (byte-identical `pl0000.glb` and `pl0000_rigged.glb`, 43 + 43 textures).
- Delegate bulk or mechanical work (tables, doc updates, repeated validation runs, screenshots) to a cheaper model (Haiku or Sonnet) where possible.
- Keep working on `stage9-generalise`. Commit after each step that passes its check. Merge to `main` only in Step 6, after the user-facing checks pass.
- If your shell kills background processes when a call ends, run long steps in the foreground in chunks. Every step must be resumable.
- **STOP at the final checkpoint and wait for the user.**

## Decisions (made by the user; implement as stated)
- **Multi-option records:** some entity records offer several alternatives for one slot. Never cross-multiply them. Export `default` plus the fully specified recorded combinations. The GUI gets an assembly picker for the recorded ones.
- **Variants and LODs:** the default is the main full-detail mesh (`_ng` or unsuffixed). `--variants` also exports outfit variants. LODs (`_l`, `_m`, `_l1`–`_l3`, `_lod`) are never exported by default; `--lods` is optional.
- **Helper rules:** Sebastian keeps his. Everyone else stays at bind pose in this stage. Applying the game's `expressions` tables is a later, separate stage.
- **Attachments:** off by default, with an option. The grip must be fixed first (Fix A).
- **Parts from another base model** (13 np00xx records use np01xx legs): stay excluded, and are listed in the report.
- **`--all`:** decoded textures are shared between characters, it runs in resumable chunks, and the GUI shows a disk estimate before it starts.

## Step 1: Fix A, attachment grip (Keeper's hammer)
The user confirmed that with `--attachments` the Keeper holds `wp8401` by the spiked head, not the handle.
1. Find out why. Candidates: the item's own bind origin and axes versus `attach_01`'s bind frame, a missing inverse of the item's bind transform, or the item's mesh being authored with its origin at the head.
2. Use shipped data wherever it exists: the weapon's md6 or md6def `offset`, its joints, entityDef attach keys, an animation event such as `ae_equipItem` and what it names. Say which piece of evidence decides the grip.
3. If no shipped data decides it, use a rule you can state (for example, grip = the item end nearest its own `attach`/`grip`/`handle` joint, or the end of its longest axis away from the heavy end), and flag it as a heuristic.
4. Apply the same rule to all 10 ids with attachments.
5. Check: render the Keeper, Kidman (`cp0376`) and one other attachment id front and side. The Keeper must hold the handle, with the head away from his hand. Report every id's result in one table: item, joint, rule, evidence.

## Step 2: Fix B, cut-out cards inside opaque materials (Sadist's laces)
Diagnosis (done at the review): `em1100`'s pale flat panel on his right boot is not a trouser or texture fault. It's the dangling-shoelace card: a quad in `em1100_body_c_ng` (which is OPAQUE) whose UVs cover the lace drawing plus the grey atlas background round it. The decode is complete (64/64 pages, 0 missing). Without a mask, the background renders as a flat pale grey panel. The left boot's lace card exists too, but the trouser hides it.
1. Find the mask the game uses for this. In order:
   - the VT planes: the decoder produces five planes; check whether one carries alpha or coverage for this rect (the manifest's slot stats show a non-zero 4th channel)
   - decl keys `covermap`, `materialmap` / `usematerialmap`, `twosided`
   - a stand-alone `.bimage`
2. Only if none of those exists: a stated fallback that keys out the atlas background inside card islands (islands whose UV area is mostly background), with the mask cut-off reported. Flag it as a heuristic.
3. Implement it generically: a material can be OPAQUE for most of its faces and still need MASK on card faces. Either split those faces into a MASK primitive (preferred, so the rest stays OPAQUE) or make the material MASK when the mask exists.
4. Scan every character for the same pattern (opaque material, card-like islands on background) and list the ids affected.
5. Check:
   - the Sadist's right boot shows the dangling laces and no pale panel (close-up render of both feet, front, 3/4 and side)
   - the other five Part 2 exports and Sebastian are unchanged, unless they had the same fault (then show before and after)
   - Sebastian stays byte-identical

## Step 3: `export_character.py`, one command
Make `scripts/export_character.py` (or a new entry point; keep the legacy flags working) the single command, mirroring `export_chapter.py`:
```
python export_character.py --list [--family pl|em|np|am] [--spawned] [--search TEXT]
python export_character.py --character <id> [--assembly <name>|--all-assemblies] [--attachments]
       [--variants] [--lods] [--textures off|half|full] [--rigged|--no-rigged] [--force] [--out DIR]
python export_character.py --all [same options] [--resume]
```
1. `--list` shows one row per id:
   - id, display name, entity class(es), entityDef name, family, chapters, spawn count, meshes, assemblies, export status (not exported / up to date / stale / failed)
   - **Entity class:** the `class` of the spawning entity records, for example `idEnemy1100_Chainsaw`, `idPartner02`, `idNpc_pl3100`, `idEnemy8400_Boxman`. Show the most common one, with a count when there are several. For ids no entity spawns, say so (`—`, with the reason if known, for example player or attachment-only). Put the classes in `characters.json` too.
2. Same build check (exe hash) and same exit codes as `export_chapter.py`.
3. Content-based cache per step. Shared, keyed caches for the package scan and decoded VT/bimage textures, so a second character sharing a texture doesn't decode it again.
4. Per-character `manifest.json` and `report.md`: inputs, versions, step timings, counts, warnings, materials and placeholders, assemblies, attachments, helper status.
5. `--all`: resumable and chunked, skips up-to-date ids, prints a disk estimate first, writes one summary table at the end.
6. Check: `--list` prints 209 rows with classes. A second `--character pl1000` run is fully cached. `--character em1100` runs end to end.

## Step 4: Characters tab in `export_gui.py`
Add a **Characters** tab next to the chapter tab, in the same style. The single-character flow comes first:
1. **List.** Searchable and sortable, with filters (family, spawned only, chapter). Columns:
   - id
   - name
   - **class name** (entity class, shown beside the name so characters are easy to tell apart)
   - entityDef
   - chapters
   - spawns
   - status
2. **Details pane** for the selected id:
   - meshes, variants, materials (with any placeholders), assemblies, attachments, helper status, disk estimate, last export time
   - a small preview: the latest contact sheet if one exists
3. **Options:** assembly picker (`default` + recorded combinations, each with its chapters and record count), attachments, variants, LODs, textures off/half/full, rigged on/off, force.
4. **Actions:** Export (selected), Cancel, Open output folder, and Open in viewer, which loads the glb in the fly-through `chapter.html` or a small character viewer page. If you add a character viewer, put it beside the fly-through, give it orbit controls, a skeleton toggle and bind/pose presets, and don't change `serve.bat`.
5. **Batch:** "Export all…" sits behind a confirmation that shows the disk and time estimate, with progress, a per-id log, cancel and resume.
6. Stream progress and the log the way the chapter tab does. Remember the last choices in `dump\characters\_gui.json`.
7. Check:
   - export Kidman, the ch6 Haunted assembly and the Sadist from the GUI
   - open one in the viewer
   - cancel one export midway and resume it
   - take screenshots

## Step 5: Acceptance run
1. Export these from the command line, each with default options:
   - Sebastian (regression)
   - Kidman, the Haunted `default` and the ch6 assembly, the Keeper (with and without attachments), Joseph, Laura, the Sadist
   - Leslie `pl3100`, Ruvik `pl8300`, a zombie `em0600` assembly, one animal `am0100`
2. Then run `--all` (resumable; it can run in chunks over several sessions). If disk or time makes a full run impractical, run it on all spawned ids (97) and say so.
3. Write one table: id, name, class, meshes, joints, skins, textures, placeholder materials (with causes), glb size (unrigged/rigged), time, validate, warnings. Flag outliers: zero textures, any placeholders, failed validation, unusual size or joint count, empty skins, bind mismatch.

## Step 6: Docs, README, screenshots, commit
1. README: how to regenerate everything (CLI and GUI), the `--list` columns, options, caches and disk use, exit codes, known gaps (helper rules not applied beyond Sebastian; attachment and card-mask rules where heuristic; cross-base parts excluded).
2. `docs/character_export.md`: the two fixes and their evidence.
3. GUI screenshots in `docs/` with no user paths or names visible.
4. Commit, then merge `stage9-generalise` into `main` (fast-forward or a merge commit; neutral author).
5. Check: `git status` is clean, no game data is tracked, the name/path scan is clean, Sebastian is byte-identical.

## Final checkpoint report (then STOP)
- Fix A: cause, evidence, rule, the per-id table, before and after renders.
- Fix B: mask source (or fallback), ids affected, before and after renders of the Sadist's feet.
- CLI summary, and `--list` sample rows with classes.
- GUI screenshots and what was tested (export, viewer, cancel and resume).
- The acceptance table, with outliers flagged.
- Regression result.
- Commits and the merge.
- Leftovers under `dump\` to delete.
- Open items for a later stage: applying helper `expressions` tables, the cross-base parts, anything else found.
