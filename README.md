# TEW STEM

**Notes and tools for *The Evil Within* (2014, PC). You can export its levels and characters to glTF, and put edited textures back into the game.**

*TEW* is short for *The Evil Within*. *STEM* (Shader, Topology and Environment Modding) is the name of the modding toolkit in `tew_texture_import`.

This repository holds two things side by side:

- **A knowledge base (KB).** The Markdown folders at the top level record what we have worked out about the game's engine (idTech5, "Tango"). That covers file formats, how the engine loads and draws things, exe addresses, console commands, and experiments, including the ones that failed.
- **Five Python tools** built on that knowledge:

| Tool | What it does | Writes to your game install? |
|---|---|---|
| [`tew_map_export`](tew_map_export/README.md) | Exports any of the 15 story chapters as a textured, instanced glTF scene with lights, plus a browser fly-through | No, read only |
| [`tew_character_export`](tew_character_export/README.md) | Exports any of the 209 character ids (Sebastian, enemies, NPCs) as a textured `.glb` and a skinned `.glb`, plus a pose viewer | No, read only |
| [`tew_texture_import`](tew_texture_import/docs/stem.md) | **STEM** (Shader, Topology and Environment Modding): paint a new look for Sebastian and install it in the game | **Yes**, with backups and an uninstall command |
| [`tew_body_swap`](tew_body_swap/README.md) | Replaces the player body with another character's, from a per-character profile: scans the candidate, proposes the joint map, builds and checks the mesh offline, then installs the mesh and decls | **Yes**, with backups and an uninstall command |
| [`tew_enemy_randomizer`](tew_enemy_randomizer/README.md) | Randomises enemy placements in a chapter by permuting whole enemy records in its `.entitysource` table, then builds and installs the chapter package (prototype) | **Yes**, on install, with a stock backup and a restore command |

> **Maintenance status: not actively maintained. Please fork it.** This repository is shared so that anyone who is interested can fork it, build on it and take it further. I'm not actively maintaining it and may not reply to issues or pull requests. I may still update it now and then if something catches my interest. Everything is MIT-licensed, and the knowledge base is written so that others can pick up where it stops: [STATUS.md](STATUS.md) lists the next steps and [registries/open_items.csv](registries/open_items.csv) lists the open questions.

This is an unofficial project and it contains no game files. Everything the tools write comes from your own copy of the game.

> **Read [DISCLAIMER.md](DISCLAIMER.md) before you run anything.** In short: back up your install and your Saved Games folder. Everything was built and tested on the Epic build listed below.

---

## Contents

1. [What you need](#what-you-need)
2. [Quickstart](#quickstart)
3. [Code examples](#code-examples)
4. [Finding your way around](#finding-your-way-around)
5. [Key ideas in two minutes](#key-ideas-in-two-minutes)
6. [Paths, placeholders and environment variables](#paths-placeholders-and-environment-variables)
7. [Status and limits](#status-and-limits)
8. [Contributing to the knowledge base](#contributing-to-the-knowledge-base)
9. [Licence](#licence)

---

## What you need

- **Windows.** The commands below are for PowerShell.
- **Python 3.9 or newer** for the exporters. For the texture importer (STEM), use Python 3.13: its pinned package versions were tested on it.
- **The Epic Games Store version of the game.** Only one build is supported:
  `EvilWithin.exe`, 39,395,328 bytes, SHA-256 starting `6310988039db58fc`. To check yours:

  ```powershell
  (Get-FileHash "C:\path\to\The Evil Within\EvilWithin.exe").Hash   # should start 6310988039DB58FC
  ```

  The texture decoder runs the game's own code at fixed addresses, so it only works on this build. On any other build the exporters still write geometry and materials but skip textures, and the texture importer should not be used.

  **Steam version:** much of this should carry over, but it has not been tested. The game data (packages, decls, meshes, `.bimage` files, virtual-texture atlases) is most likely the same, so most of the knowledge base and the parsing code should apply as they are. The parts tied to the exe will need work: the emulated texture decoder, the exe addresses in [registries/exe_addresses.csv](registries/exe_addresses.csv), the in-memory hooks and the build check. They would need the Steam `EvilWithin.exe` analysed and its hash added. This would be a good first project for a fork.
- **Disk space.** One chapter with half-resolution textures takes about 1–2 GB. All 15 chapters take about 17 GB and roughly an hour on the first run. All 209 characters take about 12 GB.
- **Something to view glTF files in.** Blender, any glTF viewer, or the browser viewers included here.

**Keep two copies of the game if you plan to mod.** The exporters must read an **unmodified** install: if you have installed texture mods, they will appear in your exports. The texture importer writes to the install you play. In these docs the two are called `<stock install>` and `<live install>` ([details](#paths-placeholders-and-environment-variables)).

---

## Quickstart

Run everything from the repository root in PowerShell, in one window: later steps reuse `$G` from step 1. Outputs go to `dump\` in the repository root, which git ignores.

> **If something won't start:** if `python` isn't found, use `py` (the Windows Python launcher) instead. If PowerShell refuses to run `env.ps1` or `stem`, allow scripts for the current window with `Set-ExecutionPolicy -Scope Process Bypass`.

### 1. Get the code and set up Python (once)

Clone or fork this repository anywhere, for example `git clone <repo-url> TEW_STEM`, then `cd TEW_STEM`. It does not need to be inside the game folder.

The two exporters use the same packages (numpy, pillow, unicorn, pefile, capstone), so they can share one virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r tew_map_export\requirements.txt

# Point the next steps at your unmodified game folder (the one that contains EvilWithin.exe)
$G = "C:\path\to\The Evil Within"
```

### 2. Export a chapter

```powershell
# List the 14 chapter packages (15 chapters: 4 and 5 share one) and their export status
.venv\Scripts\python tew_map_export\scripts\export_chapter.py --game $G --list

# Export chapter 6, "Losing Grip on Ourselves"
.venv\Scripts\python tew_map_export\scripts\export_chapter.py --game $G --chapter 6
```

The result is in `dump\chapters\losing_grip_on_ourselves\`:

| File | What it is |
|---|---|
| `gltf\losing_grip_on_ourselves.glb` | The chapter scene. Textures are linked from `..\textures\`, so keep the folders together |
| `report.md` | Readable summary: placements, materials, lights, warnings |
| `manifest.json`, `logs\` | What each step read and wrote. A second run skips finished steps and takes about two seconds |

Useful options: `--textures off|half|full` (default `half`), `--split-by-layer` (puts alternate map states in their own nodes so they can be toggled), and `--all --skip-uptodate` (every chapter). Every option and step is described in [tew_map_export/README.md](tew_map_export/README.md), section 3a.

Prefer a window? The [export GUI](#4-or-use-the-export-gui) does the same for chapters and characters.

### 3. Export a character

```powershell
$env:TEW_GAME_ROOT = $G                                                # see the note below
.venv\Scripts\python tew_character_export\config.py                     # checks the paths; any problem is printed as PROBLEM
.venv\Scripts\python tew_character_export\scripts\export_character.py --list
.venv\Scripts\python tew_character_export\scripts\export_character.py --character pl0000    # Sebastian
```

The result is in `dump\characters\pl0000\out\`: `pl0000.glb` (textured) and `pl0000_rigged.glb` (skinned, with a named armature), plus `report.md` one folder up. Other ids to try: `em1100`, `em8400 --attachments` (the Keeper, with the items he carries), and `np00xx --all-assemblies`.

Set `TEW_GAME_ROOT` because `config.py` otherwise assumes the repository sits inside the game folder and looks one level up. The character exporter also imports the map exporter's modules from `tew_map_export\scripts`, so keep both folders where they are.

### 4. Or use the export GUI

If you would rather not use the command line, both exporters have a desktop front end:

```powershell
$env:TEW_GAME_ROOT = $G                                   # used by the Characters tab
.venv\Scripts\python tew_map_export\scripts\export_gui.py
```

It uses only Python's standard library (Tkinter) and a dark theme. It runs the same `export_chapter.py` and `export_character.py` commands as above, so the cache, status and output are identical to the command line. It never writes into the game folder. It remembers your last folders and options (`dump\chapters\_gui.json`, `dump\characters\_gui.json`).

**At the top:** a game-folder picker with **Browse…**, **Refresh** and **Re-scan packages**, and a build badge. A green badge means the build is known. An orange badge ("unknown build — textures unavailable") means textures are switched off, but geometry and materials still export.

**Chapters tab**
- A table of every chapter showing its package, title and status (`not exported`, `up to date`, `outdated …`, `incomplete`, `failed`), plus the last run's placements, unresolved models, heuristic materials and warnings. Ctrl-click selects several chapters; double-click shows the last result.
- Options: textures Off/Half/Full, split by layer, fly-through web glb, collision OBJ, force rebuild and output folder.
- **Estimate disk use**, which compares the estimate with the free space on the output drive and asks before a run that won't fit.
- **Export selected** with a `[n/9] step` progress bar and a live log, and **Cancel after current step**, which finishes the current step and leaves everything else usable.
- **Open output folder**, **Open report.md** and **Open in fly-through**. The fly-through button starts a local web server on `127.0.0.1` and opens the chapter in `chapter.html` (orbit, pan, top view, lights and wireframe toggles). It only works for output folders inside this repository.

**Characters tab**

![The export GUI's Characters tab: the character table with filters, the details and preview panes, export options, and the last result and log below](tew_character_export/docs/images/character_tab.png)

- A table of all 209 ids with search, family, spawned-only and chapter filters. Click a column heading to sort.
- A details pane listing meshes, variants, LODs, materials, assemblies, attachments, helpers, the last export, a disk estimate, and a preview of the latest contact sheet.
- Options: an assembly picker, attachments, variants, LODs, textures, rigged and force.
- **Export selected**, **Cancel**, **Open folder**, **Report** and **Viewer**. The viewer is the pose viewer with orbit, presets, turntable, skeleton toggle and joint sliders.
- **Export all…** runs the filtered list as a resumable batch. It shows the id count, disk estimate and time estimate before it starts.

| Picking an assembly (the chapter 6 Haunted) | A finished batch (`am0` filter) |
|---|---|
| ![Assembly picker set to np00xx__0053_0150_0250](tew_character_export/docs/images/character_haunted_assembly.png) | ![Characters tab after a batch export, three ids up to date](tew_character_export/docs/images/character_batch.png) |

The Chapters tab has the same layout: the chapter table on the left, options and action buttons on the right, and the last result and log below. There is no screenshot of it yet.

More detail: [tew_map_export/docs/export_gui.md](tew_map_export/docs/export_gui.md) and [tew_character_export/docs/character_gui.md](tew_character_export/docs/character_gui.md).

### 5. Look at the results

- **Blender:** File → Import → glTF 2.0, then switch the viewport to Material Preview (Z). Chapter scenes use `EXT_mesh_gpu_instancing` for vegetation. If your importer does not support it, export with `--no-instancing`.
- **Browser:** the GUI's **Open in fly-through** (Chapters tab) and **Viewer** (Characters tab) buttons start a local web server and open the page for you. To serve a page by hand, see [tew_map_export/flythrough/README.md](tew_map_export/flythrough/README.md). Browsers will not load a `.glb` from a `file://` page.

### 6. Modding textures with STEM (writes to the game)

> **Before this step, make a full copy of your install and back up `%USERPROFILE%\Saved Games\TangoGameworks\`.** STEM keeps its own backups and has an uninstall command, but a full copy is the only sure way back ([DISCLAIMER.md](DISCLAIMER.md)).

STEM runs from the `tew_texture_import` folder and has its own environment, because its `stem` command expects `tew_texture_import\.venv`. Use a recent Python (3.13 was tested), because its pinned packages need one:

```powershell
cd tew_texture_import
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item env.example.ps1 env.local.ps1     # edit it: TEW_GAME_ROOT (stock), TEW_LIVE_GAME (the one you play), TEW_WORK
. .\env.ps1                                 # loads env.local.ps1 and the venv
.venv\Scripts\python scripts\make_placeholders.py   # plain checker images where artwork is missing (fresh clone)
.\stem doctor                               # checks Python, packages, game build and paths

.\stem templates                            # clothes, hair, beard and boots sheets, decoded from your stock install
.\stem new my_look                          # copies the template to local\stem\looks\my_look\
#   paint over the PNG sheets in local\stem\looks\my_look\
.\stem check my_look
.\stem build my_look                        # about 9 minutes; reads the stock atlas
.\stem test my_look                         # fast test route for chapter 5
#   start the game, then at the main menu run:  .\stem loose_mode
#   load chapter 5 and look at Sebastian
.\stem uninstall                            # puts everything STEM touched back to stock
```

What works today: `stem test` has been confirmed in game for clothes, hair and beard (2026-11-30). `stem ship` (the permanent install) and `stem uninstall` have not been confirmed on a real install. Boots and face are test-only, so they cannot be shipped yet. The full command table and current status are in [tew_texture_import/docs/stem.md](tew_texture_import/docs/stem.md). The older [tew_texture_import/README.md](tew_texture_import/README.md) documents the individual scripts and the research stages that led to STEM.

---

## Code examples

The exporter scripts are also small libraries. The modules in `tew_map_export\scripts` import each other by name, so put that folder on `sys.path` first, as the examples do. Run the examples from the repository root with the environment from step 1 (`.venv\Scripts\python my_script.py`), and change `C:\path\to\The Evil Within` to your game folder.

### List and extract package resources (command line)

Game data lives in `.tangoresource` packages under `base\`. `tango_extract.py` lists them and extracts their contents:

```powershell
# every resource whose name contains "pl0010_hair"
.venv\Scripts\python tew_map_export\scripts\tango_extract.py list "$G\base\inner_recesses.tangoresource" pl0010_hair

# extract them (decompressed) into a folder
.venv\Scripts\python tew_map_export\scripts\tango_extract.py extract "$G\base\inner_recesses.tangoresource" dump\extract pl0010_hair
```

### Decode a texture to PNG (Python)

Character and foliage textures are stand-alone `.bimage` resources (BC1, BC3, R8 or RGBA8). This example reads Sebastian's hair texture from a package and saves the top mip level as a PNG:

```python
import sys, tempfile
from pathlib import Path
sys.path.insert(0, r"tew_map_export\scripts")

from PIL import Image
import bimage
from tango_extract import Package

GAME = Path(r"C:\path\to\The Evil Within")
pkg = Package(GAME / "base" / "inner_recesses.tangoresource")

# entries are (name_index, offset, compressed_size, size); name_of() gives the resource path
want = "generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage"
index = next(i for i, e in enumerate(pkg.entries) if pkg.name_of(e[0]) == want)
data = pkg.payload(index)                     # decompressed bytes

# bimage.parse() reads from a file, so write the payload out first
tmp = Path(tempfile.gettempdir()) / "pl0010_hair_c_ng.bimage"
tmp.write_bytes(data)
header, raw = bimage.parse(str(tmp))
mip0 = header["records"][0]                   # largest mip; w, h and codec are in the record
rgba = bimage.decode_record(raw, mip0)        # numpy array (h, w, 4), uint8
Image.fromarray(rgba).save("pl0010_hair_c_ng.png")
```

Level and character clothing textures are not `.bimage` files. They are **virtual textures**: rectangles in a very large atlas, decoded by `vt_extract.py` ([key ideas](#key-ideas-in-two-minutes)). The exporters handle that for you.

### Read a chapter's placed entities (Python)

Each chapter package ships its full entity table: every placed object with its class, transform, model and layers.

```python
import sys
from collections import Counter
sys.path.insert(0, r"tew_map_export\scripts")
import pkg_entities

rows, stats = pkg_entities.decode_package(
    r"C:\path\to\The Evil Within\base\losing_grip_on_ourselves.tangoresource")
print(len(rows), "entities")                  # 12,479 for chapter 6
for cls, n in Counter(r["class"] for r in rows).most_common(5):
    print(f"{n:6}  {cls}")

first = rows[0]
print(first["name"], first["origin_local"], first["layers"])
```

The row fields (`name`, `class`, `entity_def`, `models`, `layers`, `origin_render`, `origin_local`, `axis`) and the transform convention (rows: `world = Mᵀ·v + origin`) are documented in [formats/entitysource.md](formats/entitysource.md).

### Check an exported file

```powershell
# map glbs: structure, accessors, normals, materials, lights
.venv\Scripts\python tew_map_export\scripts\validate_glb.py dump\chapters\losing_grip_on_ourselves\gltf\losing_grip_on_ourselves.glb

# character glbs (including skins and weights)
.venv\Scripts\python tew_character_export\scripts\validate_character_glb.py dump\characters\pl0000\out\pl0000_rigged.glb
```

For more, each tool's README walks through every script it uses step by step.

---

## Finding your way around

| I want to… | Start with |
|---|---|
| See what works, what is open and what comes next | [STATUS.md](STATUS.md) |
| Learn the vocabulary (decl, VT, page, IBM, B7…) | [GLOSSARY.md](GLOSSARY.md) |
| Understand a file format | [formats/](formats/): packages, `.bimage`, meshes, the character rig, material decls, entity tables, lights, probes, saves, virtual textures |
| Understand how the running game behaves | [engine/](engine/): resource loading, loose files, the console, layers, render programs |
| Understand how our tools work inside | [pipelines/](pipelines/): map and character export, texture import, viewers |
| Know why something was decided, and by whom | [DECISIONS.md](DECISIONS.md) |
| Look up a console command, cvar, exe address, open issue or fixed bug | [registries/](registries/) (CSV files) |
| See what was tried, including what failed | [experiments/](experiments/) |
| Rebuild an exporter from the KB alone | [prompts/README.md](prompts/README.md) and `pipelines/*_rebuild.md` |
| Trace a fact back to where it was found | [history/README.md](history/README.md) |
| Find any file | [INDEX.md](INDEX.md) |

### Layout

| Folder | Holds |
|---|---|
| `STATUS.md` | one page: what works, what's open, next step |
| `DECISIONS.md` | policies and choices, with date and who decided |
| `GLOSSARY.md` | terms used across the KB, with the file that defines each |
| `INDEX.md` | one line for every file in the KB |
| `paths.md` | install, sandbox, saves, config, cache, registry, backups |
| `formats/` | one file per file format: field tables + evidence |
| `engine/` | how the game behaves at runtime (resource loading, console, layers…) |
| `pipelines/` | how *our* tools work, key flags, known limits; links to repo docs for commands |
| `registries/` | tabular facts as CSV (commands, cvars, exe addresses, open items, bugs fixed) |
| `experiments/` | in-game / tool sessions: what was tried, result — **negative results included** |
| `reference_code/` | source copies (cp -p) of the code-only pieces the rebuild needs: VT page emulator and character viewer. See its README. |
| `prompts/` | ready-to-use agent prompts for KB-only rebuilds of each exporter function, with shared builder and comparer briefs; start at prompts/README.md |
| `history/` | verbatim copies of checkpoints, agent prompts and superseded notes. Never edited. What each kind of file is: [history/README.md](history/README.md). |
| `tew_map_export/`, `tew_character_export/`, `tew_texture_import/`, `tew_body_swap/`, `tew_enemy_randomizer/` | the five tools; each has its own README (how to run) and, where it has one, `docs/` (working notes) |

The KB holds the **knowledge**: formats, evidence and decisions. Each tool's README and `docs/` hold the **how to run**. When the two disagree, the KB topic file is current.

---

## Key ideas in two minutes

- **Packages.** Nearly all game data sits in `base\*.tangoresource` packages: a name pool, an entry table, and payloads that are stored as-is or deflate-compressed. One package per chapter plus shared ones such as `common`. → [formats/tangoresource.md](formats/tangoresource.md)
- **Decls.** Materials, entity definitions and model definitions are short text files ("decls") inside the packages, for example `generated/decls/material/<name>.decl`. → [formats/decl_material.md](formats/decl_material.md)
- **Meshes.** Static level meshes are LMB (`.bmodel`). Characters and animated props are MD6 (`.bmd6model`), which carries a skeleton and skin weights. → [formats/models.md](formats/models.md), [formats/character_rig.md](formats/character_rig.md)
- **Two kinds of texture.** Some textures are plain `.bimage` files (hair, foliage, cubemaps). Most level and clothing textures are **virtual textures**: a `.vmtr` index maps each material to a rectangle in a huge atlas stored as 128×128-pixel pages in `virtualtextures\*.pages`. → [formats/bimage.md](formats/bimage.md), [formats/virtual_textures.md](formats/virtual_textures.md)
- **The page decoder is emulated, not rewritten.** The pages use a custom codec. Instead of reimplementing it, `tew_page_emu.py` loads `EvilWithin.exe` into the Unicorn CPU emulator and calls the game's own decoder function. The game is never launched, but this is why only one exe build works.
- **Units and axes.** 128 engine "render units" make one glTF unit. The game is Z-up and glTF is Y-up: `(x, y, z) → (x, z, −y)`. UVs are not flipped.
- **Getting textures back in.** The working route (called **B7**) keeps the material virtual, re-encodes its pages and repacks the atlas. Hair and beard replace `.bimage` payloads in the packages. A memory-only hook (`loose_mode.py`) lets loose files override packaged ones for quick tests. → [pipelines/texture_import.md](pipelines/texture_import.md), [engine/loose_files_v2.md](engine/loose_files_v2.md)
- **Evidence tags.** Facts in the KB are tagged by how they are known: `[static]` from the exe, `[data]` checked across files, `[in-game]` seen in the running game, `[assumption]` unverified. Treat `[assumption]` as a guess.

---

## Paths, placeholders and environment variables

The docs never use real folder names. Substitute your own:

| Placeholder | Meaning |
|---|---|
| `<stock install>` | an **unmodified** install of the supported build. Every export reads from here |
| `<live install>` | the install you play and install mods into. Never export from it |
| `<Command_console>` | the folder that holds the three tools and their `dump\` work folder. **In this repository, that is the repository root** |
| `<KB>` | the knowledge base. **Also the repository root here** |
| `<dump>` | `<Command_console>\dump`, the default output folder (git-ignored) |
| `<rebuild_test>` | a scratch folder for the rebuild prompts |

How each tool finds things:

| Tool | Game (read) | Output / work folder | Notes |
|---|---|---|---|
| map export | `--game` | `--out` (default `dump\chapters\`) | |
| character export | `TEW_GAME_ROOT` | `TEW_WORK` or `--out` (default `dump\characters\`) | `TEW_MAP_SCRIPTS` if the map tool is elsewhere; check with `python tew_character_export\config.py` |
| texture import (STEM) | `TEW_GAME_ROOT` (stock, read only) | `TEW_WORK` (backups and install records; don't change it while a mod is installed) | `TEW_LIVE_GAME` is the install it writes to; `TEW_SANDBOX` is optional. Set them in `env.local.ps1` |

Where the game keeps saves, config, its log and its file cache, and which of them every install shares: [paths.md](paths.md).

---

## Status and limits

As of early December 2026 (details and dates in [STATUS.md](STATUS.md)):

- **Map export:** all 14 chapter packages (15 chapters) export and validate with 0 errors: 78,729 placed meshes, 10,980 vegetation instances and 5,798 lights.
- **Character export:** 209 ids and 1,157 meshes, with textured and skinned glbs and damage variants. The rig is forward kinematics only: animations are not imported, and skin has no subsurface scattering.
- **Texture import:** proven in game for Sebastian's clothes, damage clothes, face, raincoat, accessories, hair and beard. The STEM workflow wraps these routes, and its test route is confirmed in game.
- **Rebuildability:** every exporter function has been rebuilt from the KB alone by a separate agent and matched the real tools (11 prompts, all passing). The texture-import and GUI prompts are written but have not been run yet.
- **Open questions** are tracked in [registries/open_items.csv](registries/open_items.csv). The high-priority ones are summarised in STATUS.md.

---

## Contributing to the knowledge base

The KB follows these conventions. Other files refer to them by number ("README convention 2"), so keep the numbering.

1. **One home per fact.** Other files link to it rather than restating it.
2. **Evidence tag** on every non-obvious fact: `[static]` (from exe/disassembly), `[data]`
   (checked across shipped files), `[in-game]` (observed in the running game),
   `[assumption]` (unverified). Add the source: commit, doc, or script.
3. **Corrections are made in place and marked**:
   `~~old claim~~ → new claim (2026-11-16, commit d16fb27)`. Never leave a superseded claim unmarked.
4. **Negative results are findings.** "X cannot be done because Y" goes in the topic file and
   `experiments/`.
5. **Exe addresses** always note the build: `EvilWithin.exe` Epic, 39,395,328 bytes (2025-02-25).
6. Registries are CSV (UTF-8, comma, header row). Free text in quotes.
7. After any work session: distil findings into the topic files, update `STATUS.md`,
   and drop the raw checkpoint into `history/`.
8. **Release work is tracked in the "TEW release TODO" sheet** (https://claude.ai/artifact/DyqzmWrsYXGhz6vq9Z2BV8, claude.ai, private to the owner): one row per task, ticked with its date and evidence. After a session, tick or add its rows there as well; `registries/open_items.csv` stays the full record of findings (added 2026-11-24).

Also:

- **Never edit `history/`.** It is the verbatim record. Corrections go in the topic files ([history/README.md](history/README.md)).
- **Never commit game-derived files** (textures, meshes, packages, glbs, renders). `.gitignore` blocks the common ones, and everything can be regenerated from a user's own install. The one exception is screenshots of the tools' own windows in `tew_*/docs/images/`.
- Convention 8 is about the original author's private tracker. In a fork, track work in your own way, and keep `registries/open_items.csv` up to date.
- When you add a file, add a line for it in [INDEX.md](INDEX.md).

---

## Licence

MIT, "The TEW Knowledge authors" ([LICENSE](LICENSE)). The same licence is in each tool folder. It covers our notes and code only: it grants no rights in the game, its files, or anything exported from them. *The Evil Within* is a trademark of its owners. This project is not affiliated with Tango Gameworks, Bethesda, ZeniMax, Microsoft or Epic Games ([DISCLAIMER.md](DISCLAIMER.md)).
