# Rebuild prompt: export GUI (chapters and characters)

Depends on: none to build. It drives the real exporters (`tew_map_export\scripts\export_chapter.py`, `tew_character_export\scripts\export_character.py`) and opens the existing viewers (`tew_map_export\flythrough\chapter.html`, the character viewer staged by `build_viewer.py`) through their command lines and URLs only. The viewers and exporters are **not** rebuilt here.   Run name: gui_01_export_gui_<date>

Scope: `tew_map_export\scripts\export_gui.py`, a Tkinter front end with a Chapters tab and a Characters tab. It builds exporter command lines from the options, runs them one at a time in a subprocess with a cancel file, keeps the last choices, estimates disk use, and serves the output to a browser viewer. The check is behaviour (the commands, files and URLs it produces), not pixels.

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md), with these changes for a GUI: Python standard library only (Tkinter, `http.server`, `webbrowser`, `subprocess`); you may **run** the two exporters' `--help` and `export_character.py --list --json <file>` to see their interfaces (running is not reading their code); never read their source or the GUI's.

Read, in order:
1. [pipelines/map_export.md](../pipelines/map_export.md) s.1.2 (the one-command run), s.1.3 (cache, failure and cancel: exit codes 0 / 2 / 3), s.3 (export flags, including `--cancel-file`).
2. [pipelines/character_export.md](../pipelines/character_export.md) s.2 (commands), s.10 (GUI features and the character viewer URL), s.17.2 (`--list --json` rows, manifest keys, `estimate_gb`), and the disk estimate line in s.17 ("Estimated disk per id").
3. [pipelines/character_export_rebuild.md](../pipelines/character_export_rebuild.md) step 12 (GUI and batch: exit codes of a batch, `--all --resume`, `--cancel-file`).
4. [pipelines/viewers.md](../pipelines/viewers.md) s.1 (serving: the GUI's local server and the chapter viewer glb choice), s.3 (chapter.html), s.7 and s.8 (what is viewer-only).

Inputs: the stock install `<stock install>` as the game folder; the two exporter repositories as they are (run only).

Build `<rebuild_test>\gui_01_export_gui_<date>\export_gui.py`:
- **Common**: game install row (path, browse, refresh, re-scan packages); two tabs; a log pane that prints `$ <command line>` before each run; one export at a time per tab; window close asks to cancel a running export.
- **Chapters tab**: chapter list from the map exporter's discovery (package name, numbers, titles, status); options textures off/half/full, split by layer, fly-through web glb, collision, force; output folder; disk estimate; Export selected (one subprocess per chapter, in order); Cancel after current step (writes the cancel file); open output folder, open `report.md`, open in fly-through.
- **Characters tab**: list from `export_character.py --list --json`; search, family, spawned-only and chapter filters; details; contact-sheet preview; options assembly, attachments, variants, LODs, rigged, force, textures; Export selected; Export all (confirm count and disk estimate, then one batch command); Cancel; open folder, Viewer, Report.
- **Settings**: last choices saved per tab and restored on start.
- **Viewers**: one local HTTP server for both tabs, bound to `127.0.0.1` on a free port, whose root lets one URL reach both the viewer and the glb; open the chapter viewer or the character viewer in the default browser.

Also write `harness.py` in the run folder: it imports your GUI, creates it with the window withdrawn, replaces `subprocess.Popen`, `subprocess.run` and `webbrowser.open` with recorders **in the harness only**, and runs the scenarios below, writing `harness_out.json` (one entry per scenario: the command lists, files written with their JSON content, URLs, refusals, estimates). Use a scratch copy of the output folders (`<run>\scratch\chapters`, `<run>\scratch\characters`) so nothing real is written.

Scenarios:
- S1 Chapters: chapter 8 selected, defaults (textures half, other options off) → the command.
- S2 Chapters: chapters 1 and 9 selected, textures full, split, fly-through, collision, force → two commands, in order.
- S3 Disk estimate for S1 and S2.
- S4 Cancel during S2 → the cancel file path and what the second chapter does.
- S5 Settings: change every chapter and character option, close, reopen → the saved file and the restored values; also the defaults with no file.
- S6 Characters: `pl1000`, attachments on, textures full, rigged on → the command.
- S7 Characters: `np00xx` with a recorded assembly selected → the command.
- S8 Characters: Export all with family `em`, spawned only, search `11`, chapter filter set → the batch command, the confirmation text (count and estimate).
- S9 Character viewer for `pl0000` with a rigged glb present in the scratch output (create a dummy file) → staging step and URL.
- S10 Fly-through for one chapter with (a) `flythrough.json` naming a glb, (b) only `gltf\<package>_web.glb`, (c) only `gltf\<package>.glb` → URL and any warning.
- S11 Fly-through with the output folder outside `Command_console` → refused, with the reason.

Outputs: `export_gui.py`, `harness.py`, `harness_out.json`, a screenshot of each tab (`tab_chapters.png`, `tab_characters.png`), `counts.json`, `BUILD_LOG.md`.

`counts.json` keys: `scenarios_run`, `chapter_rows`, `character_rows`, `settings_keys_chapters`, `settings_keys_characters`, `server_bind`.

Known traps:
- A cancelled chapter export exits 3 and a failed one 2 (map_export.md s.1.3); a character batch exits 1 if any id failed, else 3 if cancelled, else 0 (step 12). The GUI must report them differently.
- The GUI must not bind `0.0.0.0` (viewers.md s.1).
- `--textures` changes only textures, glTF and validate on a cached chapter (map_export.md s.1.3), so a "force" is not needed to switch texture mode.

Acceptance: there is no measured GUI acceptance in the KB yet (step 12 says so for the character side). The comparer measures the real GUI with the same scenarios and records the values; from then on they are the acceptance.

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: the real `tew_map_export\scripts\export_gui.py` on `main`, never modified. Write your own `reference_harness.py` that imports it with `TEW_WORK` and the output folders pointed at scratch copies, creates the app with the window withdrawn, patches `subprocess.Popen`, `subprocess.run`, `webbrowser.open` and the message boxes in the harness, drives the same widgets and methods for S1-S11, and writes `reference_out.json`. Reading the real GUI's code is allowed for you, to find the methods to drive.

Pass criteria:

| Scenario | Criterion |
|---|---|
| S1, S2, S6, S7, S8 | command lists equal, element by element (interpreter path excluded); order of chapters equal |
| S3 | estimates equal to 0.01 GB |
| S4 | cancel file path and behaviour equal |
| S5 | settings file paths, keys and default values equal; restored values equal |
| S9, S10, S11 | URLs equal up to the port number; warnings and refusals present in the same cases |
| Server | bound to 127.0.0.1, root that reaches both the viewer and the glb |
| Layout | tabs, option names and buttons present (information: list differences, no FAIL for wording) |

Close the gaps: the GUI is barely described in the KB. Add what the comparison needed (command construction, settings keys and defaults, estimate constants, URL forms, refusal rules) to `pipelines/map_export.md` s.1.2 or a new subsection, `pipelines/character_export.md` s.10 and `pipelines/viewers.md` s.1, with `[code export_gui.py ...]` tags, and copy the measured values into the Acceptance section of this prompt.

## History

- Not run yet (prompt written 2026-12-04).
