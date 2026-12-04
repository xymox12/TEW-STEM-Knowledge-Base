# Stage 7 agent prompt: one-command chapter export + GUI (and the character export fix)

Handed to the user's own agent on 2026-11-14, after stage 6 (commit `aab5aae`). Background: `claude/save_free_entities_finding.md`.

````markdown
# Stage 7: one-command chapter export + GUI (and fix the character export)

## Background
Repo: `tew_map_export\` (start with README.md, especially
§8.1 stale vs valid outputs and §10 follow-ups). After stage 6, every main-game chapter (15 chapters,
14 packages in `base\`) can be exported from the game install alone: the package `.entitysource` gives
placements, `.bmodel`/`.bmd6model` give meshes, the virtual-texture route gives textures, and the glTF is
split by layer. But a full export is still about 8 separate commands with hand-passed paths. The goal of
this stage is a repeatable process anyone with the game could run: pick the game folder, pick a chapter,
press export.

The string-pool fix in stage 6 (README bug #20) broke `tew_character_export`
(`Command_console\tew_character_export\`): it now finds 0 character meshes. That gets fixed first,
so both pipelines work before the GUI wraps them.

## Part 1: character export fix
- `extract_character_meshes.py`: accept `generated/nextgen/characters/**/*.bmd6model` (Sebastian is
  `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`; the payload is byte-identical to
  before, sha f7e75fa4…).
- `collect_materials.py`: material decls at `generated/decls/material/<material>.decl`, textures at
  `generated/textures/<path>.bimage`.
- Regression against the pre-bug outputs: the same 14 materials, decls back to 10, the 6 storage entries
  (eye occlusion, teethtongue, eye cornea, beard, eyelash, hair) resolved again, bimage jobs back,
  and the rigged/dance glbs rebuilt without changes to geometry or skinning. Some materials may now resolve
  *better* than before (as happened with the map). List every difference and say which side is right.
- Same repo rules as tew_map_export. Commit in `tew_character_export`.

## Part 2: `export_chapter.py` (single command, the basis of the GUI)
```
python export_chapter.py --game <game folder> --chapter <package or number> [--out <dir>]
       [--textures off|half|full] [--split-by-layer] [--flythrough] [--collision] [--force]
```
- **Chapter discovery:** list the 14 main-game packages found in `<game>\base\` with their chapter
  number(s) and display names. Take the number ↔ package mapping from `Command_console\nextmap.md`, and
  verify it against each package's `.entitysource` name and worldspawn data where possible. `inner_recesses`
  is two chapters; say how that's handled (one export or two). Ignore DLC, title, modelviewer and box packages.
- **Runs every step in order** (entities → placements → mesh cache → materials → textures → glTF → validate →
  optional slim glb and fly-through route), using only the stage-6 code paths. Nothing chapter 6-specific may remain:
  grep for `losing_grip`, `fileroom`, `saveroom` and fixed coordinates, and remove or parameterise each one.
- **One output folder per chapter** (default `Command_console\dump\chapters\<package>\`) with fixed subfolders, a
  `manifest.json` (inputs, versions, step timings, counts, warnings) and a short `report.md`.
- **Caching:** each step records its inputs' sizes/mtimes or hashes and is skipped on re-run if they're unchanged.
  `--force` reruns everything. Re-running an exported chapter should take seconds.
- **Build check:** fingerprint `EvilWithin.exe` (sha256) against the known builds. The texture decoder is emulated
  against a specific build, so if the exe doesn't match, export everything except textures and say so clearly.
  Don't assume the game folder is `TheEvilWithin_old`; the user also has `<GAME_ROOT>`, so check
  whether the two are the same build.
- **Errors:** a failing step stops that chapter with a clear message and leaves earlier steps' outputs usable.
  Keep logs in the chapter folder.
- **Single source of truth:** scripts in `tew_map_export\scripts\` are the canonical ones. Don't edit the old copies in
  `Command_console\` (don't delete them either); the README should say they're superseded.

## Part 3: GUI (`export_gui.py`, Tkinter only, no new dependencies)
- Game folder picker (remember the last one), with build status shown (✓ known build / ⚠ textures unavailable).
- Chapter list from discovery: number, name, and status (not exported / exported / outdated) read from each chapter's `manifest.json`.
- Options matching the CLI flags. Export one chapter or several (queued).
- A live log and per-step progress; the window must stay responsive (run the work in a worker thread or subprocess). A Cancel button that stops cleanly after the current step.
- Buttons for "Open output folder" and "Open in fly-through" (start the local server and open the browser on that chapter's glb).
  The fly-through needs to accept a chapter glb rather than only `fileroom.glb`.
- A "Characters" tab is optional this stage; if you add one, it only runs the fixed character export for Sebastian.

## Validation
- Part 2: chapter 6 via `export_chapter.py` reproduces the stage-6 v2 results (placement, mesh and material counts, and
  validate_glb OK). Then export two chapters that have never been run, ideally one early (`an_emergency_call`) and one
  late (`a_planted_seed_will_grow`), at half texture resolution. Report counts, timings, warnings and a render of each.
  Re-run one to show the caching works.
- Part 3: a screenshot of the window mid-export and one of a finished chapter opened in the fly-through.

## Rules
- Never run `EvilWithin.exe`. No third-party binaries or modding tools. Python packages only in the user's PyCharm venv
  (the GUI must need nothing beyond the existing requirements plus the standard library).
- Don't delete or modify files in the game install or the save folders. Don't delete files on the PC; list leftovers.
- Repo rules: code and docs only, extracted data git-ignored, outputs under `Command_console\dump\`, no personal names,
  user names or paths in files or commits, neutral git author. Update README (quick-start becomes "run the GUI or
  `export_chapter.py`"; the old step-by-step stays as reference).
- Delegate bulk listing, grepping and doc writing to a cheaper model where it's up to the job.

## Checkpoints: STOP after each one and wait for my reply
1. Character fix + regression report.
2. `export_chapter.py`: chapter discovery table, build check result, chapter 6 reproduction, the two new chapters, the caching re-run.
3. GUI + screenshots, README, commits.
````
