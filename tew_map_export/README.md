# The Evil Within (2014) — extracting a level map with textures

End-to-end, offline pipeline that turns a chapter of *The Evil Within* into a
textured, instanced glTF scene (and a browser fly-through), using only the
retail install. Unofficial; MIT licence ([LICENSE](LICENSE)); no game files are
included, and everything it writes comes from your own copy of the game.

Nothing in the pipeline runs the game (only the optional live tools in `scripts/extras/` attach to it). The one piece of game code that is used — the
virtual-texture page decoder — is **emulated** (Unicorn), never executed.

| | |
|---|---|
| Game build | Epic Games Store install, `EvilWithin.exe` 39,395,328 bytes, sha256 `6310988039db58fc…`; other builds are not supported |
| Status (2026-11-30) | **all 14 chapter packages (15 chapters) export and validate** with one command; re-run from a stock install on 2026-11-30 with every count unchanged: 145,400 entity records, 78,729 placed meshes, 10,980 vegetation instances, 5,798 lights. Each step was also rebuilt independently from the knowledge base and matched this tool |
| Output | `.glb` (glTF 2.0, instanced, colour/normal/emissive maps, `KHR_lights_punctual`), OBJ, PNG textures, Three.js fly-through with bloom |
| Knowledge | formats, engine behaviour, decisions, open items and bug history live in the separate knowledge base (`TEW_Knowledge`, start with `STATUS.md`); this repo's docs cover how to run the tools |

## Quick start

```powershell
cd <Command_console>\tew_map_export
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd scripts
..\.venv\Scripts\python export_chapter.py --game "<stock install>" --list          # the 14 packages
..\.venv\Scripts\python export_chapter.py --game "<stock install>" --chapter 6     # one chapter
..\.venv\Scripts\python export_chapter.py --game "<stock install>" --all --skip-uptodate --textures half
..\.venv\Scripts\python export_gui.py                                              # the same in a window
```

`--game` must be an **unmodded** install: anything installed with the texture-import tools would be
exported too. Output goes to `Command_console\dump\chapters\<package>\` (or `--out`). A full
`--all --textures half` run takes about an hour and about 20 GB; re-runs skip finished steps. The options
and every step are described below (s.3a).

Paths in this README and `docs/` are placeholders for your own folders: `<stock install>` (an unmodified install), `<live install>` (the one you play and mod), `<Command_console>` (the folder holding the three repos and `dump\`).

The sections after this one are the project's working notes, kept as written; where an older status line
below disagrees with the table above, the table is current.

---

## 0. This repository

This folder is a git repository holding **code and documentation only**. Everything
extracted from the game is git-ignored (`.gitignore`) and has to be regenerated
from your own copy of the game:

| Ignored path | Regenerate with |
|---|---|
| `flythrough/fileroom.glb` | Steps 1–6, then Step 7 (`slim_glb.py`) |
| `flythrough/env/*.png` | Step 4d (`export_cubemaps.py`, `make_three_cube.py`) |
| `flythrough/tex/*.png` | Step 7 (`extract_foliage_tex.py`) |
| `flythrough/sebastian.glb` | optional: copy `sebastian_rigged.glb` from the `tew_character_export` repo's output (`dump\characters\out\`) |
| `flythrough/sebastian_dance.glb` | optional: copy `sebastian_dance.glb` (made by `tew_character_export`'s `scripts\retarget_bvh.py`) from the same folder; used in place of `sebastian.glb` |
| `examples/*.png` | illustrations only; produced while developing the pipeline |
| `dump\chapters\*` | one-command export (§3a): `python export_chapter.py --game <root> --chapter <n>` |
| work folder (`$W`, e.g. `Command_console\dump`) | everything the steps write; keep it outside the repo |

Install the Python packages with `python -m pip install -r requirements.txt`.
`scripts/extras/` holds the optional collision and memory-hook tools the docs refer to;
they are not needed for a map.

## 1. Folder layout

```
tew_map_export/
  README.md              this document
  requirements.txt       Python packages
  .gitignore             keeps game-derived files out of git (see section 0)
  scripts/               every script the pipeline uses (flat: they import each other)
  scripts/extras/        optional collision / memory-hook tools the docs mention (not needed for a map)
  docs/                  format write-ups and reverse-engineering notes
  flythrough/            Three.js viewer (index.html, lib/, serve.bat; fileroom.glb, env/, tex/ are generated)
  examples/              reference renders and decoded textures (generated, not in git)
```

Scripts (`scripts/`):

| Step | Script | Purpose |
|---|---|---|
| all | `export_chapter.py` | One command: discovery, build check, every step below, cache, manifest/report |
| all | `export_gui.py` | Tkinter front end: chapter picker, options, disk estimate, live log, fly-through |
| 1 | `pkg_entities.py` | Decode the entity table shipped in the chapter package (save-free) |
| 1 | `parse_save_entities.py` | Decompress `instance*.zwei` → entity table (JSON/CSV); fallback source |
| 2 | `build_placements.py` | Entity table (save or package) + chapter package → `placements.json`, `materials_raw.json`, mesh cache |
| 2 | `tango_extract.py` | `.tangoresource` package reader (used by most scripts) |
| 2 | `validate_tango_names.py` | Self-test: name pool alignment + decl self-reference on every package |
| 2 | `compare_entity_sources.py` | Compare two entity/placement tables (validates the package route against the save) |
| 2 | `export_save_area_obj.py` | Model resolution helpers; also a standalone OBJ exporter |
| 3 | `lmb_parse.py` | Static mesh format (`\x18LMB`, `.lwo`) |
| 3 | `md6mesh_parse.py` | Animated-prop mesh format (`\x1a6MM`, `.md6mesh`), bind pose |
| 4 | `build_materials.py` | Material decls + `.vmtr` indexes → `materials.json` |
| 4b | `pkg_lights.py` + `light_records.py` | idLight **from the chapter package** (save-free) + moveable `lightInfo` → `lights.json`; `build_lights.py` remains the save fallback |
| 4b | `emissive_tex.py` + `pkg_textures.py` | additive `transmap` / `_i` maps → `textures/<material>_e.png`; global `.bimage` index for cross-package glow textures |
| 4d | `build_envareas.py` + `envarea_records.py` | idEnvArea / idEnvironment records → `envarea.json` (env decl per area) |
| 4d | `bimage.py`, `export_cubemaps.py`, `make_three_cube.py` | Env cubemaps (`bimage`, BC1) → PNG faces / crosses / Three.js cube faces |
| 4c | `light_probes.py` | Baked light probes (`_area1.bmodel`, LPP v4) → `probes.json` + plots |
| 6 | `tew_lights.py`, `add_lights_to_glb.py` | Lights → `KHR_lights_punctual`; add lights to an existing `.glb` |
| 5 | `vt_extract.py` + `tew_page_emu.py` | Decode virtual-texture pages (emulated) → per-material PNGs |
| 5 | `pages_index.py` | `.pages` reader: material rect → page records |
| 6 | `tew_gltf_export.py` | Instanced `.glb` with UVs, normals, materials, emissive textures and `KHR_lights_punctual` |
| 6 | `validate_glb.py` | Structural + geometric validation of a `.glb` |
| 7 | `slim_glb.py`, `route_planner.py` | Small web `.glb`; collision-free camera route |
| opt | `export_map_obj.py` + `tango_world_offline.py` | Havok `world` collision → OBJ |
| opt | `inspect_map_manifest.py`, `lmb_preview.py` | Package manifest inspector; LMB top-down preview |
| 7 | `extract_foliage_tex.py` | Foliage `transmap` `.bimage` → RGBA PNG (colour + cut-out mask) |

---

## 2. Requirements

- Windows, the game install (`EvilWithin.exe`, `base\`, `virtualtextures\`).
- Python 3.9+ (a PyCharm venv is fine) with:
  `python -m pip install -r requirements.txt` (numpy, pillow, unicorn, pefile, capstone)
  (`unicorn`/`pefile` only for textures; `capstone` optional for decoder fault messages.)
- A save made in the chapter you want **only for the fallback route** (see §8,
  "Which save"). The save-free route needs just the chapter package.
- Disk: ~1 GB for half-resolution textures of one chapter, ~4 GB at full resolution.

Commands below are PowerShell, run from `tew_map_export\scripts`:

```powershell
cd <Command_console>\tew_map_export\scripts
$G   = "<stock install>"            # game root
$W   = "$G\Command_console\dump"                     # work/output folder
$SAVE = "C:\Users\<you>\...\savegame\QUICKSAVE\instance8598.zwei"
```

---

## 3. Data flow

```
 save slot instanceNNNN.zwei ──(raw deflate)──► entity table  (name, class, origin, 3x3 axis, model, layers)
 chapter .tangoresource ──► entity table ─────┤  (save-free: every chapter ships the same table)
 chapter .tangoresource ──► .lwo (LMB) meshes ───────┤
                        └─► .md6 decl ─► .md6mesh ───┤──► placements.json + mesh cache
                        └─► material decls ──────────┴──► materials_raw.json ──┐
 virtualtextures\*.vmtr (text: material → atlas rect) ─────────────────────────┴─► materials.json
 virtualtextures\*.pages (JPEG-XR tiles) ──► [emulated game decoder] ──► <material>_d/_n/_s.png
                                                     │
                     placements + meshes + materials + PNGs ──► tew_gltf_export ──► .glb ──► Blender / fly-through
```

Why a save? It is no longer needed. The chapter package ships the compiled
entity list as `generated/maps/root/<...>/<map>.entitysource`, found by content
signature (`docs/pkg_entities_format.md`, `docs/map_manifest_findings.md`); the
save slot's `instanceNNNN.zwei` holds a runtime snapshot of the same table
(fewer records) and remains as a fallback.

---

## 3a. One-command chapter export

`scripts\export_chapter.py` runs the whole chain above for one chapter and
writes a self-contained output folder. It is the supported entry point; the
step-by-step §4 is the reference for the individual scripts and flags.

The Tkinter GUI (`scripts\export_gui.py`) wraps the same command: pick the game
folder, tick chapters, choose the options, see the disk estimate and press
Export. It shows each chapter's status and manifest summary and opens a finished
chapter in the chapter fly-through (`flythrough/chapter.html`).

```powershell
cd <Command_console>\tew_map_export\scripts

# GUI (also remembers the last game/options in dump\chapters\_gui.json)
python export_gui.py

# CLI: list the 14 main-game packages, chapter numbers/titles and export status
python export_chapter.py --game "<stock install>" --list

# CLI: export chapter 6 (default output: Command_console\dump\chapters\<package>\)
python export_chapter.py --game "<stock install>" --chapter 6 `
    --textures half --split-by-layer

# a chapter number or the package name both work
python export_chapter.py --game "<stock install>" --chapter an_emergency_call

# batch: every package, skipping chapters whose output is already up to date
python export_chapter.py --game "<stock install>" --all --skip-uptodate `
    --textures half
```

`--game` must point at an unmodded (stock) install: exports include any texture
mods installed in that game folder.

`--textures off|half|full` selects mip 0/1 or no textures (default `half`).
`--split-by-layer` writes the state variants as layer nodes. `--flythrough`
also builds an embedded, slim web `.glb` (a route also needs
`--route-waypoints`, `--route-bounds` and `--route-floor-z` because the route
planner's defaults are the chapter-6 fileroom); `--collision` also exports
`world.dcm` to OBJ. `--no-instancing` writes the `tngVegetationEntity`
instances as ordinary nodes instead of `EXT_mesh_gpu_instancing`, for
viewers/importers without that extension. `--force` ignores the cache. The
default output is next to this repository, never inside `base\`,
`virtualtextures\` or the save folders.

Record transforms get the entitydef `renderModelInfo.scale` baked in (row
`i` of the 3x3 axis multiplied by `scale[i]`), e.g. 1.8x for the chapter-9
sunflowers and 10x for the sky domes (the domes only enclose the level at 10x).
Only the `scale` inside the def's `renderModelInfo` block is used; the physics
`inertiaScale` is ignored (an earlier whole-decl search picked it up and gave
the IV stands 2x and the haystacks 5x; both are 1x).  Other authored values
(pickup notes 2x, upgrade items 0.7-1.5x, trap parts 1.25x, bus cars 2x /
break-car 1.2x, a few key items 0.5x) are applied too; `scripts/check_scale_lookup.py`
prints the per-chapter before/after counts. Vegetation is written as one instanced
node per model under a `foliage` parent node (easy to hide), unskinned at its
bind pose (`POSITION`/`NORMAL`/`TEXCOORD_0` only; no `skins`, `JOINTS_0` or
`WEIGHTS_0`).

### Chapters

| # | package | title |
|---:|---|---|
| 1 | `an_emergency_call` | An Emergency Call |
| 2 | `remnants` | Remnants |
| 3 | `claws_of_the_horde` | Claws of the Horde |
| 4 / 5 | `inner_recesses` | The Patient / Inner Recesses |
| 6 | `losing_grip_on_ourselves` | Losing Grip on Ourselves |
| 7 | `the_keeper` | The Keeper |
| 8 | `a_planted_seed_will_grow` | A Planted Seed Will Grow |
| 9 | `the_cruelest_intentions` | The Cruelest Intentions |
| 10 | `the_craftsmans_tools` | The Craftsman's Tools |
| 11 | `reunion` | Reunion |
| 12 | `the_ride` | The Ride |
| 13 | `casualties` | Casualties |
| 14 | `ulterior_motives` | Ulterior Motives |
| 15 | `an_evil_within` | An Evil Within |

The numbers/packages follow `Command_console\nextmap.md`; discovery also checks
each package's own `<map>.entitysource` name and its `idWorldspawn` record.
`inner_recesses` is **one package used by two chapters** (4 "The Patient" and
5 "Inner Recesses"), so it is exported once: `--chapter 4` and `--chapter 5`
resolve to the same package and output folder, and the manifest records both
numbers/titles.

### Build check

The texture decoder is an emulation of `EvilWithin.exe`'s page decoder at fixed
RVAs, so it is build-specific. Export starts by hashing `EvilWithin.exe`:

* `sha256 6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`
  (39,395,328 B) is the known retail build. Both local installs
  (`<stock install>` and `<live install>`) have this exact hash.
* Any other hash is still exported, but **textures are skipped** and the
  manifest/report say why; geometry, materials and validation still run.

### Output layout and cache

```
dump\chapters\<package>\
  manifest.json        inputs (sizes/mtimes), outputs, counts, timings, warnings
  report.md            human-readable summary of the same
  entities.json        decoded entity rows (+ entity_stats.json)
  placements.json      mesh instances (+ materials_raw.json)
  placement_stats.json why records were not placed + unresolved model paths
  cache\               extracted LMB/md6meshes (+ manifest.json)
  materials.json       decls + VMTR rects
  textures\            <material>_d/_n/_s.png (+ vt_extract manifest)
  gltf\<package>.glb   the chapter (URI textures by default)
  gltf\*_web.glb       optional embedded slim glb (--flythrough)
  collision\           optional world.dcm OBJ (--collision)
  logs\                one log per step
  validation.json
```

Each step records its inputs and outputs in `manifest.json`; a re-run whose
inputs and outputs are unchanged is skipped (`[n/9] step cached`), so the second
run of an exported chapter takes about two seconds. The package is keyed by
size + a hash of its header and directory/entry table, not by path or mtime, so
a copied install with identical files stays cached (`--list` reports “up to
date” for `<live install>` too). `--force` runs everything again.
A failing step stops that chapter with its log tail and leaves the earlier
steps' outputs usable.

Each step also has its own cache version (`STEP_VERSIONS` in
`export_chapter.py`, written as `{"step_version": n}` when it is > 1), so the
global tool version can move without rebuilding everything. A step is
re-run only when its own scripts, its inputs, its version or its outputs
change; `placements.json`, `materials_raw.json`, `materials.json` and
`placement_stats.json` are written only when their content changes, which stops
a changed placements file from cascading into the materials/textures steps.

`placement_stats.json` explains every non-placement record (non-render class,
no model, unresolved visual model path, duplicate, other); `manifest.json`
also stores the material-quality counts (textured / heuristic / placeholder /
neither-VMTR). Both are shown in `report.md`.

### GUI

`scripts\export_gui.py` is a Tkinter front end (standard library only). It uses a dark theme (`App.DARK` in the script holds the colours; on Windows 10/11 the title bar is dark too):

```powershell
python export_gui.py
```

* F11 switches full screen (no title bar or taskbar); Esc leaves it;
* game-folder picker; it remembers the last folder and options in
  `dump\chapters\_gui.json`;
* build badge: green “known build”, or orange “unknown build — textures
  unavailable” (the option switches to Off);
* chapter table from the same discovery, with status (`not exported` /
  `up to date` / `outdated …`), placements, unresolved models, heuristic
  materials and warnings;
* the same options as the CLI (textures off/half/full, split by layer,
  fly-through, collision, force, output folder);
* a disk estimate for the selected chapters/options and the free space on the
  output drive, with a warning if it will not fit; fly-through is off by
  default and labelled “adds ~200–400 MB per chapter”;
* a live log and `[n/9] step` progress bar, with **Cancel after current step**
  (the subprocess checks a cancel file between steps);
* **Open output folder**, **Open report.md**, and **Open in fly-through**,
  which starts a local server on an ephemeral port and opens
  `flythrough/chapter.html?glb=…` (the chapter viewer, not the fileroom page).

After a run the “Last result” panel shows placements/records, unresolved
models, heuristic/placeholder/neither-VMTR materials and warnings from the
manifest. Screenshots: `dump\stage7\gui_mid_export3.png` (mid-export),
`dump\stage7\chrome_window2.png` (chapter 8 open in the fly-through).

### Proven with this command

All 14 main-game packages were exported from the retail install at mip 1
(half textures, no fly-through unless noted), one batch:
`--all --skip-uptodate --textures half` (10 new packages in 1,609 s).
Every chapter validates with 0 error; the only warning is chapter 1's
"no route requested" note from its earlier `--flythrough` run.

| chapter | records | placed | unresolved (paths) | heuristic / placeholder | glTF | folder | time | validate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 `an_emergency_call` | 12,243 | 9,976 (81.5%) | 0 (0) + 7 excl | 72 / 14 | 87.5 MB | 1.84 GB | 22.9 s | OK, 0 err |
| 2 `remnants` | 8,138 | 5,427 (66.7%) | 0 (0) | 53 / 24 | 47.0 MB | 1.23 GB | 152.2 s | OK, 0 err |
| 3 `claws_of_the_horde` | 5,431 | 2,619 (48.2%) | 0 (0) + 1 excl | 51 / 24 | 42.5 MB | 1.18 GB | 168.4 s | OK, 0 err |
| 4/5 `inner_recesses` | 13,908 | 7,485 (53.8%) | 0 (0) + 8 excl | 51 / 17 | 68.0 MB | 1.64 GB | 234.4 s | OK, 0 err |
| 6 `losing_grip_on_ourselves` | 12,479 | 6,287 (50.4%) | 0 (0) | 51 / 14 | 77.6 MB | 1.72 GB | 22.3 s | OK, 0 err |
| 7 `the_keeper` | 8,127 | 4,101 (50.5%) | 0 (0) | 10 / 1 | 54.4 MB | 0.96 GB | 133.1 s | OK, 0 err |
| 8 `a_planted_seed_will_grow` | 5,186 | 2,661 (51.3%) | 0 (0) | 12 / 4 | 30.7 MB | 1.00 GB | 9.0 s | OK, 0 err |
| 9 `the_cruelest_intentions` | 21,142 | 5,027 + 10,980 foliage (75.7%) | 0 (0) | 41 / 7 | 49.4 MB | 1.40 GB | 184.2 s | OK, 0 err |
| 10 `the_craftsmans_tools` | 8,578 | 4,627 (53.9%) | 0 (0) + 2 excl | 26 / 5 | 52.0 MB | 1.10 GB | 151.6 s | OK, 0 err |
| 11 `reunion` | 11,024 | 6,025 (54.7%) | 0 (0) | 30 / 12 | 51.1 MB | 1.13 GB | 159.8 s | OK, 0 err |
| 12 `the_ride` | 6,584 | 5,074 (77.1%) | 0 (0) | 24 / 11 | 40.6 MB | 0.80 GB | 120.9 s | OK, 0 err |
| 13 `casualties` | 10,434 | 7,221 (69.2%) | 0 (0) | 25 / 9 | 52.5 MB | 0.83 GB | 127.9 s | OK, 0 err |
| 14 `ulterior_motives` | 8,878 | 5,170 (58.2%) | 0 (0) | 19 / 9 | 40.1 MB | 0.95 GB | 136.1 s | OK, 0 err |
| 15 `an_evil_within` | 13,248 | 8,334 (62.9%) | 0 (0) | 50 / 9 | 81.1 MB | 1.47 GB | 189.7 s | OK, 0 err |
| **all** | **145,400** | **80,007 + 10,980 foliage (62.6%)** | **0 (0) + 18 excl** | **515 / 160** | **774.5 MB** | **17.2 GB** | **1,609 s†** | **OK** |

† the 10 new packages; chapters 1/2/6/8 were already exported and are listed
with their own first full run. Times are dominated by the VMTR page decode
(110–210 s per new chapter on a cold texture cache); a cached re-run takes
about 2 s. Chapters 1 and 8 also carry a fly-through web glb (+~50–100 s),
which is why their folders are larger than their glTF.

Outlier: chapter 9 `the_cruelest_intentions` converts only 23.8% because
10,980 of its 21,142 records are `tngVegetationEntity` (grass/foliage
instancing), which is not a placed-mesh class. Excluding those it is in line
with the other chapters.

Chapter 6's placements/materials are row-identical to the stage-6 v2 outputs
and the glb has the same node/mesh/material/accessor counts; the only byte
difference is the shorter `../textures/` URI (the old run used
`../textures/mip1_v2/`).

> Status is not tied to the install path: the package key is size + a hash of
> the header and directory/entry table, so identical files in another folder
> (for example `<live install>`) report `up to date`.

### Stage 8b — emissive materials and map lights

The material decls have no `emissive*` key: emission is an additive pass.
`emissive_tex.py` writes `<material>_e.png` for `addprogram basicadd`
(295 materials, texture = `transmap`/`*_add`) and for `materialmap *_i_ng` on
fixture/sign names (23); the 4 `binkvideo` screen materials use the diffuse at
0.35 (`--screen-emissive`).  `environmentadd` (environment/reflection) and
`basicfilter` (multiplicative filter) are **not** emission, and `lppsky`/probe
areas are excluded.  The glTF gets `emissiveTexture`, `emissiveFactor` (decl
`color`, normalised when >1 with `KHR_materials_emissive_strength`) and the raw
decl values in `material.extras.emission`.

`pkg_lights.py` decodes the chapter package's own `idLight` records (save-free;
verified against the save on chapter 6) and the 117 `idProp_MoveableLight`
lamps from their entitydef `lightInfo`.  `tew_lights.py` writes
`KHR_lights_punctual`:

* intensity = `max(lightColor) * 20` (candela for point/spot, lux for
  directional; `--light-scale` overrides, cache-keyed);
* range = `max(lightRadius)/128 m` (the glTF range is spherical; the fly-through
  measures the cutoff in the light's per-axis ellipsoid from `extras.lightRadius`
  and `extras.lightAxis`, see `flythrough/README.md`);
* spot cone from `target/right/up`, inner cone = outer − `penumbraAngle`;
* `lights` group with `lights_on`/`lights_off`; moveable lights parented to
  their prop node; raw values in `extras`.

Total: **5,758 lights added** (4,800 point, 741 spot, 16 directional),
**208 parked off** (110 zero-colour, 98 large fill >8,000 render),
**123 invalid** (96 radius, 12 colour implausible, 15 unreadable).  The
viewer never enables `lights_off`.

`flythrough/chapter.html` uses the local three.js `EffectComposer` /
`UnrealBloomPass` with a bloom toggle and a map-lights toggle capped to the
nearest **16** lights (configurable 0–256).  At 1200×800, chapter 1's bulb
interior measures **75 fps** with bloom and cap 16 (83 fps bloom off, 92 fps
map lights off); the neon street is 73 fps.  Before/after renders are
`dump/stage8b/part3_bulb_*.png` and `part3_neon_*.png`.

The original fileroom page (`flythrough/index.html`) now shares the same
`map_lights.js` nearest-camera controller and has its own Bloom / Map lights /
Cap controls.  `flythrough/fileroom.glb` was regenerated through the current
pipeline (6 emissive materials, 30 KHR lights) and the old 49.15 MB file is
kept as `fileroom.prev2.glb`; before/after are
`dump/stage8b/fileroom_before.png` / `fileroom_after.png`.

Lights are now placed at their `lightCenter` (the entity origin is often the
wall/ceiling mount) and use the game's `falloffExp` as the three.js decay; the
viewers also push any visible point light closer than 0.25 m to architecture
out to that clearance.  That removes the round blown-out "discs" that decoded
point lights used to burn into the fileroom ceiling (before/after:
`dump/stage8b/ceiling_before.png` / `ceiling_after.png`).

### Single source of truth

`tew_map_export\scripts\` is canonical. The older copies at
`Command_console\*.py` (for example `Command_console\build_placements.py`,
`build_materials.py`, `export_map_obj.py`) are **superseded**; they are kept
for history and are not updated. Use the scripts in this folder.

---

## 4. Step by step

### Step 1 — Entity table (package, save-free)

```powershell
# one chapter: decode the table the package already ships
python pkg_entities.py --pkg "$G\base\losing_grip_on_ourselves.tangoresource" `
  --json "$W\entities\losing_grip_on_ourselves.json" --stats
```

The entry is found by content signature (`00 00 00 05` + `idWorldspawn`), not by
its package name (the index labels it wrongly). The decoder walks the record
chain, reports undecoded records instead of skipping them, and writes the same
JSON schema as `parse_save_entities.py` (plus `spawn_origin_render` /
`spawn_axis` where the second transform differs). Chapter 6: 12,479 records,
0 undecoded. All 14 chapters decode; `--stats` prints the class/layer counts,
non-unit/sheared axes and second-transform counts. Format and evidence:
`docs/pkg_entities_format.md`.

Fallback — entity table from a save:

```powershell
python parse_save_entities.py --in $SAVE --out-bin "$W\saves\save.bin" --json "$W\saves\entities.json"
```

`inventory.zwei` is a different file (checksum + player state, no geometry).
`instanceNNNN.zwei` decompresses to ~10 MB: per entity a class, BE float
origin (render units), 3×3 axis, name, entityDef, model path(s), layers.
Chapter 6 `QUICKSAVE`: 8,786 entity records (7,505 before the damaged-name fix,
§7.8). The save is a runtime snapshot: in chapter 6 it lacks 2,826 of the
package's 12,479 records (layers not active yet) and the parser drops ~870 more
through its class/axis filters — see `docs/pkg_entities_format.md` §8–9.

### Step 2 — Placements, mesh cache, raw material decls

```powershell
# save-free route (preferred): entities from the chapter package
python build_placements.py --pkg "$G\base\losing_grip_on_ourselves.tangoresource" `
       --cache "$W\saves\lmb_cache" --out-dir "$W\gltf_inputs"

# fallback route: entities from a save
python build_placements.py --save "$W\saves\save.bin" --game $G `
       --cache "$W\saves\lmb_cache" --out-dir "$W\gltf_inputs"
```

`--save` and `--pkg` are mutually exclusive; the class/name/layer filters and
the mesh/material resolution are identical for both. `placements.json` records
its source in `source` (plus `save` or `pkg`, `map`, and entity-table stats).

- Keeps static/prop/door/gimmick/damageable classes; drops characters and
  NPCs, pickups and spawn props (`common_game_prop`, `sroomitm`, …), logic
  entities and `faveroom` variants.
- Model resolution: `.lwo` model paths from the entity table map to the
  compiled `generated/models/**/*.bmodel` mesh (LMB), trying the exact stem,
  then `_ng` and `_l1.._l3` when a prop ships only a LOD. A decl is followed
  to its `model` / `lodmodel[n]` as a fallback. clip/shadow/occluder models are
  skipped. `.dcm` is Havok collision and is never used as a visual mesh.
- `.md6` models map to `generated/models/**/*.bmd6model`, cached as `<name>.md6mesh`.
- Writes `placements.json` (`axis_mode: "rows"`) and `materials_raw.json`; material
  decls are read from `generated/decls/material/<material>.decl`.
- Exact duplicates (same mesh, position, rotation) are dropped.
- Chapter 6: save route 4,712 placements (4,553 LMB + 159 md6; 196 duplicates
  dropped), 665 meshes, 620 materials; package route 6,287 placements
  (6,068 LMB + 219 md6), 975 meshes, 901 materials.

The package route adds the map's other layers/state variants: chapter 6 gets
6,287 placements (975 meshes) — most of the extras are only in layers that were
not active in the quicksave. Export those with `--split-by-layer`
(Step 6) so alternate states can be toggled.

Validate the package route against the save route (same filters, then match by
mesh + position + rotation):

```powershell
python compare_entity_sources.py --base "$W\gltf_inputs\placements.json" `
  --test "$W\gltf_inputs_v2\placements.json" --json "$W\compare_ch6.json"
# entities only (when you do not want a mesh-level comparison):
python compare_entity_sources.py --base "$W\saves\SLOT1_entities.json" `
  --test "$W\entities\remnants.json" --mode entities
```

Chapter 6 after the name fix: 4,612/4,712 = 97.88 % matched; the 100 residual
are 80 save-side damaged-name duplicates of the `mo_gravewall_*` set whose mesh
is now the `_ng` LOD (an upgrade), 9 settled positions, 9 same-name LOD picks
and 2 absent ropes. Against the old package route the new one keeps
6,182/6,269 identical rows, changes 87 `_l1`→`_ng` LODs, loses none and adds
18 `idDamageableEntity` placements that previously did not resolve.
`remnants` (SLOT1): 4,414/4,456 = 99.06 % at entity level.

### Step 3 — Mesh formats

**LMB (`.lwo`, static)** — `lmb_parse.py`, details in its docstring:

```
"\x18LMB" 'T' …   u32 BE numSubmeshes @8, submeshes from @12
per submesh: u32 LE nameLen, material name, u32 BE marker (0xFFFFFFFF | 1),
             u32 BE vcount, u32 BE icount, u32 BE flags,
             40-byte meta, vcount × 32-byte vertex, u16 BE indices[icount], 32-byte footer
vertex: f32 BE x y z u v | normal bytes (b-128)/127 | tangent | 4 bytes
flags 31 = triangle LIST, flags 543 = triangle STRIP with 0xFFFF restarts
```

**md6mesh (`.md6mesh`, animated props)** — `md6mesh_parse.py`,
`docs/md6mesh_format.md`: same 32-byte vertex encoding (bytes 28–31 are
joint indices), joint names + inverse-bind matrices, triangle lists,
vertices already in model space (bind pose), material table at the end.
Used by key lockers (`idGimmick_ItemBox`, `bg0405`), doors, gimmicks.

### Step 4 — Material table

```powershell
python build_materials.py "$W\gltf_inputs" "$G\virtualtextures"
```

Parses each decl (`diffusemap`, `bumpmap`, `specularmap`, `wrap`, …) and
looks the material up in `<chapter>_vmtr.vmtr` and `common_vmtr.vmtr` (text
files: `x y w h flags timeStamp mtrCheck "material"` in a 61,440² virtual
atlas). Writes `materials.json` with the atlas rect and a placeholder colour.
Chapter 6: 620 materials; 571 have a rect.

### Step 4b — Lights

```powershell
python build_lights.py --save "$W\saves\save.bin" --entities "$W\saves\entities.json" --out "$W\gltf_inputs\lights.json"
```

`idLight` records in the save carry idLight's members in declaration order
(confirmed against the member/reflection tables in `EvilWithin.exe`; see
`docs/light_format.md`): colour (RGB × brightness, no separate intensity,
max component 0.5–20), radius (3 floats, render units, ellipsoid), centre
offset, spot frustum (target/right/up/start/end), penumbra, falloff, flags
(noShadows, startOff, …), lightType (0 point, 1 spot, 2 parallel). Chapter 6:
209 lights (192 point, 16 spot, 1 parallel) + 34 light-probe areas; 205 fully
usable (a few records are damaged by the save's string artefacts).

### Step 4c — Light probes (ambient / bounce)

```powershell
python light_probes.py --pkg "$G\base\losing_grip_on_ourselves.tangoresource" `
  --probe-dir "$W\probe_re" --lights "$W\gltf_inputs\lights.json" --out-dir "$W\gltf_inputs"
```

`maps/root/chapter/<map>/_area1.bmodel` is an `LPP\x04` file: BE header,
batches (3×3 basis, box centre + half-extent in render units, probe count),
60-byte probes = position + SH L0+L1 for R, G, B. The writer in the exe
drops the L2 bands of its in-memory probes. Batch boxes match the
`*probearea*` volume meshes + `idLightProbeArea` entities. Chapter 6: 23
batches, 1,853 probes (fort and market underground). Details, open questions
(L1 axis signs, absolute scale): `docs/probe_format.md`.

**The fileroom/saverooms have no probes.** Across all 29 packages only six
chapters ship an LPP file, and no batch in any of them covers the saveroom.
The fly-through therefore keeps hemisphere ambient there.

### Step 4d — Environment areas and cubemaps (ambient for unprobed rooms)

```powershell
python build_envareas.py --save "$W\saves\save.bin" --entities "$W\saves\entities.json" --out "$W\gltf_inputs\envarea.json"
python export_cubemaps.py "$G\base\losing_grip_on_ourselves.tangoresource" "$W\envmaps\cubemaps"
python make_three_cube.py "$W\envmaps\cubemaps\_pkg\env__ng_env_maps__saveroom__saveroom_main_px.tga" ..\flythrough\env\saveroom_main
```

- `idEnvArea` is an `idLight` subclass with no members of its own: its record
  is the light dump (`light_records`), with `lightRadius` = the volume's
  half-extent and `envEffectsDecl` = the environment decl. `idEnvironment`
  saves only `envEffectsDecl`. The three fileroom areas name
  `ng_saveroom_s00_fileroom`; that decl's text is not shipped.
- `env/*_px` resources are `bimage` cubemaps: big-endian 0x2e-byte header
  (w, h, format 5 = BC1, 5 mips), then 30 records (mip-major, 6 faces:
  `u32 mip, face, w, h, size` + data). Faces are game +X,−X,+Y,−Y,+Z,−Z;
  per-face rotations/flips (`FACE_K` in `bimage.py`) were found by edge
  continuity — a unique minimum on all 20 maps. A whole-world mirror cannot be
  ruled out by that test (assumed none).
- The fileroom uses **`env/ng_env_maps/saveroom/saveroom_main`** (inferred,
  ~65%: the only `ng_` saveroom map; content matches). The fly-through uses it
  as image-based lighting (PMREM → `scene.environment`).
- `export_cubemaps.py` extracts the `env/*_px` resources from the package
  itself (into `<out>/_pkg`) and writes a cross + 6 faces per map.

### Step 5 — Textures (virtual-texture pages)

```powershell
# index the .pages files once and estimate
python vt_extract.py --exe "$G\EvilWithin.exe" --vt-dir "$G\virtualtextures" `
  --materials "$W\gltf_inputs\materials.json" --out "$W\textures\mip1" `
  --index-dir "$W\textures\_index" --mip 1 --dry-run
# decode (resumable; re-run to continue; only new materials are done)
python vt_extract.py --exe "$G\EvilWithin.exe" --vt-dir "$G\virtualtextures" `
  --materials "$W\gltf_inputs\materials.json" --out "$W\textures\mip1" `
  --index-dir "$W\textures\_index" --mip 1
```

Use `--mip 0 --out "$W\textures\mip0"` for full resolution (≈4× the pages,
2–3 GB RAM per worker for 7,680² materials; lower `--workers`). Keep one
output folder per mip.

How it works (`docs/pages_format.md`, `docs/pages_decoder_api.md`):

- `.pages`: 0x80-byte header (magic `0x77339904`), then 0x40-aligned page
  records (magic `0xCABFED04`), each with page `x, y, mip`, a 64-byte
  big-endian JPEG-XR page header and the codestream. A page is 128×128 with a
  4-px border (120 usable); mip-0 grid 512×512 pages.
- The codestream is a **modified JPEG-XR**. Rather than re-implementing it,
  `tew_page_emu.py` maps `EvilWithin.exe` into the Unicorn x86-64 emulator,
  runs the CRT static initialisers once (they fill the decoder's tables),
  and calls the game's own `FUN_1402DD2C0` (RVA `0x2DD2C0`) per page: about
  25 ms/page/worker, deterministic.
- Output per page: six 128×128 RGBA slots. Slot 1 = diffuse in YCoCg
  (R=Co, G=Cg, A=Y), slot 2 = normal (X=A, Y=G, DirectX convention), slot 0
  red = detail map (*probably* specular/gloss, unconfirmed).
- Pages are border-cropped, stitched (no flip), cropped to the rect and
  written as `<material path with / → __>_d.png` (RGB), `_n.png` (glTF/OpenGL
  convention: green inverted from the source) and `_s.png`.
- Chapter 6 at mip 1: 571 materials, ~25,200 pages, 0 missing, ~28 CPU-min.

### Step 6 — glTF export

```powershell
$A = @("--placements", "$W\gltf_inputs\placements.json", "--lmb-dir", "$W\saves\lmb_cache",
       "--materials", "$W\gltf_inputs\materials.json", "--textures", "$W\textures\mip1")
python tew_gltf_export.py @A --split-by-layer --out "$W\gltf\ch6_full_tex.glb"
python tew_gltf_export.py @A --layer mapcontrol/fort --exclude-model fort_sea --split-by-layer --out "$W\gltf\ch6_fort_tex.glb"
python tew_gltf_export.py @A --layer mapcontrol/market --split-by-layer --out "$W\gltf\ch6_market_tex.glb"
python tew_gltf_export.py @A --center=-4.5,7.1,0 --radius=12 --texture-mode embed --out "$W\gltf\ch6_opening_fileroom_tex_embedded.glb"
python validate_glb.py "$W\gltf\ch6_full_tex.glb" --crosscheck "$W\gltf_inputs\placements.json" "$W\saves\lmb_cache"
```

- One glTF mesh per unique mesh file, one node per placement (instancing):
  the whole chapter is ~44 MB plus textures (vs ~300 MB of OBJ).
- State variants: with the package route a chapter contains all layers, so use
  `--split-by-layer` to get one group node per layer and toggle overlapping
  states in the viewer. An entity is grouped under its first layer; `--layer`
  matches any of its layers.
- Non-unit axes (authored scale) are written as the exact node matrix and are
  not normalised away; the export prints how many nodes carry scale and how
  many are sheared (a shear cannot be expressed as TRS, so viewers that
  decompose the matrix approximate it — 23 chapter-6 nodes, see
  `docs/pkg_entities_format.md` §7).
- Per submesh: POSITION, NORMAL, TEXCOORD_0, material. Materials get
  `baseColorTexture` + `normalTexture`; `_s` goes to `extras` (or
  `KHR_materials_specular` with `--spec-ext`).
- `--texture-mode uri` (default) references PNGs relatively — keep
  `dump\gltf` and `dump\textures` side by side; `embed` packs them in.
- Lights: `--lights "$W\gltf_inputs\lights.json"` adds the lights selected by
  the same filters as `KHR_lights_punctual` (colour = rgb/max, intensity =
  max × `--light-scale` 0.5, range = max radius/128 × `--range-scale`; spot
  cone from the frustum, inner = 0.6 × outer). `add_lights_to_glb.py` adds
  lights to an existing `.glb` without re-exporting.
- Filters: `--layer SUBSTR` (repeatable), `--no-layer`, `--center/--radius`,
  `--only-model`, `--exclude-model`. `--split-by-layer` groups nodes.
- Viewing in Blender: File → Import → glTF 2.0, then **Material Preview**
  (Z), numpad `.` to frame. Backface culling for interiors:
  `for m in bpy.data.materials: m.use_backface_culling = True`.

### Step 7 — Fly-through (optional)

```powershell
# build the opening fileroom from the package route, then slim it for the web page
python tew_gltf_export.py --placements "$W\chapters\losing_grip_on_ourselves\placements.json" `
  --lmb-dir "$W\chapters\losing_grip_on_ourselves\cache" `
  --materials "$W\chapters\losing_grip_on_ourselves\materials.json" `
  --textures "$W\chapters\losing_grip_on_ourselves\textures" `
  --emission "$W\chapters\losing_grip_on_ourselves\textures\emission.json" `
  --lights "$W\chapters\losing_grip_on_ourselves\lights.json" `
  --center=-4.5,7.1,0 --radius=12 --texture-mode embed `
  --out "$W\stage8b\fileroom_candidate.glb"
python slim_glb.py "$W\stage8b\fileroom_candidate.glb" ..\flythrough\fileroom.glb 960 512
python route_planner.py ..\flythrough\fileroom.glb ..\flythrough\route.json --ascii
```

After the 2026-11-16 scale and fan fixes the previous file is `fileroom.prev3.glb`
(IV stands at 2x; no fans); the rebuilt one has 340 placements incl. the three
`fileroom_ceilingfan_*` nodes, IV stand height 0.86 and 30 KHR lights.
The previous `flythrough\fileroom.glb` was preserved as `fileroom.prev2.glb`
when it was regenerated for stage 8b (the new one is 49.5 MB, 132 textured
materials, 6 emissive materials and 30 KHR lights; the one before the
2026-11-14 name fix is `fileroom.prev.glb`). The page loads it with
`GLTFLoader`; keep its `normalScale.y = -1` (see §5) — the extracted normal
maps are already OpenGL.
Start `serve.bat` and open the page to check it.

`route_planner.py` slices the scene at body height into a 5 cm floor grid
and joins waypoints with A* (≥ 0.15 units clearance). The route is inlined
as `ROUTE` in `flythrough\index.html`; paste the new `points_zup` there.
Run `flythrough\serve.bat` (or `python -m http.server 8010 --bind 127.0.0.1` in that folder)
and open http://localhost:8010. Guided tour + free fly (WASD/mouse);
`#at-500` in the URL starts halfway, paused (`#at-500-lamps` / `-both`
for the other lighting modes). The page uses the glTF lights by default
(Lighting: Game lights / Simple lamps / Both, plus Exposure, Ambient, Gain)
and the decoded saveroom cubemap as environment lighting (Environment:
Saveroom cubemap / Hemisphere, Env intensity; `flythrough\env\`). More hash
options: `-hemi`, `-e0.8` (env), `-x1.3` (exposure), `-a0.6` (ambient).

**Game look and reference views.** Look → Game applies a grade fitted to
in-game screenshots (near-monochrome, green shadows, warm highlights, lifted
blacks, vignette, grain, bloom, haze) with Env 0.80 / Exposure 0.90 / Gain
0.35. View 1–6 (or `#shot-N`, `#shot-N-look`) puts the camera where each
reference screenshot was taken.

**Viewer-side adjustments** (applied when the page loads; the glbs are not
changed): untextured decals hidden, glTF normal-map orientation kept,
hanging-lamp spots moved into their shades, west window matte black, lamp
bulbs glowing (borrowing a light from a twin lamp is now only a fallback for a
glb without KHR lights), the three ceiling fans spinning with shadows from the
lights beside them, a 0.25-unit clearance clamp against static architecture
(toggle), fern textured from `flythrough\tex\`.  Two real exported lights
(`itembox_light`, `sroomtrstn_light_point_6`) look wrong in the viewer; they stay
visible unless the **Hide known anomalies** toggle (default off) is on. Details
in section 7 (items 11–17) and `flythrough\README.md`.

Foliage texture for the fly-through (once per texture):

```powershell
python extract_foliage_tex.py "$G\base\losing_grip_on_ourselves.tangoresource" models/envobjects/plant/grass/ns_foliage00_ng ..\flythrough\tex\ns_foliage00.png 1024
```

### Optional — world collision

`python export_map_obj.py --game $G --drop-shell --name world_noshell`
decodes the chapter's Havok `world` resource (world-brush/clip collision,
not the rendered level). See `docs/map_obj_export.md`.

---

## 5. Units and conventions (verified)

| Fact | Value | Evidence |
|---|---|---|
| Units | local map unit = render unit / 128; ≈ 1.7 m | player model 92 render units tall |
| Placement transform | **rows**: `world = Mᵀ·v + origin` (id Tech `vec * mat`) | cabinets, key lockers and drawers face the room only with rows |
| Up axis | game Z-up; glTF Y-up via `(x, y, z) → (x, z, −y)` | — |
| UVs | raw (u, v), **no V flip** | plaster's blue wainscot correlates with low z only unflipped (r = −0.63 vs +0.44) |
| Texture scale | 1 UV unit ≈ 1.03 local units on floors, isotropic | `ye_floor_02` tiles square |
| Normals | bytes 20–22, `(b−128)/127` | mean \|dot\| with face normals 0.85–0.997 |
| Winding | LMB lists and md6mesh are stored clockwise → exporter reverses | stored normals vs geometric normals |
| Normal maps | source slot is DirectX (Y down); `vt_extract.py` writes OpenGL/glTF (green inverted) | R/G vs luminance-gradient correlation; run-to-run pixels identical |
| Normal-map viewers | keep three.js `normalScale.y = -1` for glTF without TANGENT; do not flip again | GLTFLoader's derivative-tangent compensation; resetting to (1,1) turns bumps upside down |
| Mesh resources | visual meshes are `generated/models/**/*.bmodel` (LMB); `.dcm` is Havok collision; `.bimage` is the 545c texture | package names after the 2026-11-14 string-pool fix (`docs/pkg_entities_format.md`) |
| Page geometry | 128 px pages, 4 px border, 120 px core, no flip | seam test ratio 1.1 vs 2–6 for alternatives |
| Entity table | package entry found by signature; 12,479 records in chapter 6, 0 undecoded | `docs/pkg_entities_format.md` |
| Second transform | first copy is the placement; second is a spawn/state copy | 38 records differ; the save matches copy 1 in all 32 with a save row |
| Non-unit axis | kept as authored; glTF node matrix holds it exactly | 36 scaled/sheared chapter-6 nodes, world-position error 0 |

---

## 6. Validation done

- LMB: all 684 cached LMBs parse; md6mesh: all 71 samples parse to EOF.
- glTF: accessor/bufferView/index checks on every export; 20 random
  placements re-computed from raw meshes → 0 error.
- Package entity table: 14/14 chapters decode with 0 undecoded records; a
  chapter-6 glTF built from package placements validates with 0 error, and the
  package/save placements match 4,612/4,712 = 97.88 % (the rest are LOD
  upgrades and save-side damaged names). `remnants` entity rows match the SLOT1
  save at 99.06 %.
- Second full chapter without a save: `the_cruelest_intentions` from the
  package route — 5,026 placements (4,874 LMB + 152 md6), 749 meshes,
  787 materials (0 without decl), 722 textured from 725 materials decoded at
  mip 1 (28,940 pages, 0 problems), glb 47 MB, `validate_glb.py --crosscheck`
  0 error. Rendered in `dump\stage6\cruelest_interior.jpg`.
- Textures: emulated decode reproduced byte-identically across runs and
  between the prototype and the batch tool; seams verified; 0 missing pages.
- Visual: fileroom renders (walls, wainscot, tiles, lockers, cabinets),
  fort cliff/canyon renders, headless-browser fly-through captures
  (`examples/`).

---

## 7. Bugs found and fixed along the way (read before trusting older output)

1. **LMB parser misalignment.** The submesh meta block is 40 bytes plus a
   32-byte footer, not a 72-byte meta. 72 = 40 + 32, so the next submesh was
   still found, but every vertex was shifted by one and indices were read
   16 late → "spiky", wrongly joined rooms. Fixed 2026-11-11.
2. **Strip vs list.** `flags 31` submeshes are triangle lists, not strips.
3. **Axis convention.** Earlier tools used columns (`M·v`); bounding-box
   checks could not see the 180° error for 90° rotations. Now rows. Old
   files were renamed `_old_cols_*`.
4. **Decl/mesh name collision.** Terrain cliffs and grave walls resolved to a
   text decl with the same basename; resolver now prefers the LMB payload.
5. **Animated props missing.** Key lockers, some doors and gimmicks are
   `.md6mesh`; now parsed and exported in bind pose.
6. **Sea plane.** `fort_sea_ng` (~860 units) hides the fort in top-down
   views; export it separately (`--exclude-model fort_sea`).
7. **Normal-map convention.** Decoded normals were DirectX; extractor now
   writes glTF convention by default (`--normal-dx` to keep DirectX).
8. **Damaged names in the save.** A back-reference layer in the snapshot
   occasionally corrupts a byte of a string (`item_box_1x1_7\xbd` for
   `_70`, `idDoor_Par/aitric`). The parser rejected any non-printable name and
   lost 1,281 records (two key lockers among them). It now accepts up to 3
   damaged bytes (replaced with `?`).
9. **Heat-haze cards.** `materials/etc/heathaze_ng` quads are screen-space
   distortion effects; exported they were opaque panels (e.g. over two thirds
   of the fileroom window). Now skipped.
10. **Glass.** `sd_glass_00_ng` has no decl or texture; materials named
   `*glass*` are exported alpha-blended and tinted (`--opaque-glass` to
   disable).

11. **Untextured decal overlays.** `materials/leaking/*`, `materials/splatter/*`
   and `*bloodshader*` are blended over walls/floors in game but have no
   readable texture, so they exported as opaque grey/red sheets (the "white
   panels" under the fileroom window and in reception, the red blood pool).
   `tew_gltf_export.py` now skips them; the fly-through hides them in older glbs.
12. **Normal maps upside down in the fly-through.** The page reset
   `normalScale` to (1, 1), undoing GLTFLoader's y = -1 (needed when a glb
   has no TANGENT attribute). Worst on the filing cabinets, whose normal maps
   also compensate for smoothed vertex normals, so drawers looked dented. The
   glbs were fine; Blender computes its own tangents.
13. **Gameplay light left on.** `itembox_light` (key lockers; intensity 4,
   range 0.27, just under the ceiling) shows as a blown-out disc. It stays
   exported; the fly-through only hides it with the "Hide known anomalies"
   toggle (default off).
14. **Hanging-lamp spots that never reach the floor.** Some decoded spot
   origins sit above the lamp, inside the ceiling, with a range that ends
   before the floor. The fly-through moves a downward spot into the lamp
   shade below it and makes its reach ≥ 1.6 × its height above the floor
   (locker-room entrance lamp, fileroom table lamp).
15. **Window shows the modelled space outside.** The west window panes are
   faint glass; the fly-through draws them as an unlit dark tint with a black
   panel behind. A light within 0.3 units of the glass
   (`sroomtrstn_light_point_6`, one of 15 saveroom-transition lights saved as
   on, lights the window bars from 0.16 units) is flagged as a known anomaly
   (hidden only with the toggle). Other glass is less reflective.
16. **Bulbs drawn as grey plastic.** Lamp models carry id Tech "add"
   materials (`add_tex_00`, `*_add_texture`, `asylum_lamp_add*`) with a flat
   grey texture; in game they are additive. The fly-through draws them unlit
   and over-bright where a light is within 0.3 units. The old "borrow a light
   from an identical lamp" step is only used for a glb with no KHR lights: on
   the fileroom glb it added six duplicate lights on top of genuine ones 0.4-0.7
   units away, so lamps without a light inside 0.3 units now stay unlit.
17. **Foliage untextured.** Foliage decls use `transmap`, not `diffusemap`
   (see Known gaps and `docs/material_notes.md`).

18. **Package reader lost whole packages.** `tango_extract.py` searched for the
   entry table only at even byte offsets. 12 of the 29 packages store it at an
   odd offset (e.g. `an_evil_within`, 0x4EFCC3), so the reader fell back to a
   bogus short table (232 of 27,611 entries) and silently missed most
   resources, including every character mesh in those packages. It now steps
   one byte at a time; all 29 packages return their full `counts[0]` entries.
   Chapter 6 (`losing_grip_on_ourselves`) and `common` were never affected, so
   the chapter 6 map output is unchanged; other chapters need the fix.
   (Found by the character-export work.)

19. **Save-derived entity rows were contaminated.** Comparing the save route
   with the package table (`docs/pkg_entities_format.md` §8–9) showed that
   `parse_save_entities.py` (a) only accepts `id*`, `AI_*`, `Target*` and
   `func*` classes, so every `tng*`, `Volume_*` and `EnemySta_*` entity is
   invisible (977 candidate records in chapter 6); (b) drops scaled entities
   with its `0.5 < row_norm < 1.5` axis check (204 candidates); (c) attributes
   the next record's layer prefix to the current entity, so save layer lists
   are shifted/merged; (d) picks up the next record's model strings, so
   `build_placements` sometimes resolved the wrong mesh (8 of the 22 residual
   chapter-6 mismatches). The save route is kept working as a fallback; use the
   package route (`pkg_entities.py`) for new work.

20. **Package resource names were off by one or two.** `tango_extract.py` split
   the resource-name pool from byte 0, so the pool's own `u32 BE count` prefix
   produced one or two phantom names and every `name_of()` was shifted
   (21 packages by 1, 6 by 2, `init`/`p1` by 3). It made `.lwo`, `.dcm`,
   `.decl` and mesh/material lookups land on neighbouring resources: the
   chapter-6 map pipeline worked only because the pool lists alias names
   (`models/X.lwo`, `generated/models/X.bmodel`, `generated/decls/material/
   models/X.decl`) next to each other, and the 10 "non-LMB" chapters were an
   artefact for the same reason. The pool is now read strictly (u32 count, then
   exactly that many NUL-terminated names, hard error otherwise) and
   `validate_tango_names.py` proves shift 0 on all 29 packages (extension vs
   payload magic, material decl self-reference, entityDef decl → model).
   Consequences: visual meshes are `generated/models/**/*.bmodel` (LMB), visual
   props `.bmd6model`, `.dcm` is Havok collision, `.bimage` is the 545c
   texture; the entity table is `.../<map>.entitysource`; and the chapter-6
   window-glass/foliage/blood/paint materials now have their decls.
   **Old outputs to distrust:** the lists in §8.1.
   (Mapping was 1:1; the resolver in `export_save_area_obj.py` maps
   `models/A/B.lwo` → `generated/models/A/B.bmodel` with LOD fallbacks.)

---

## 8. Known gaps and notes

- **Which save.** The save is only a fallback now; the package ships the full
  entity table. A save is a *runtime* snapshot: in chapter 6 it lacks 2,826 of
  the 12,479 package records (935 with geometry) because their layers had not
  been active, and its per-entity layer list is the layer that spawned the
  entity, not the authored set. Layers include alternative states
  (`saveroom_*` versions, fort/market variants), so some areas overlap; filter
  with `--layer …/<sublayer>` and export with `--split-by-layer`.
- **Room selection.** Layers include alternative states and shared base
  layers (the fileroom shell `fileroom_body_ng` is on `saveroom_base`, not
  layerless): use `--center/--radius`, not `--layer`, for a room.
- **Entities with no model in the save** (~70 doors, gates, damageables)
  get their model from their entityDef; not placed yet.
- **Characters/NPCs** are excluded on purpose; `.md6` export is bind pose
  only (no animation).
- **Specular**: the `_s` map is plausible but unconfirmed (for foliage its red
  channel looks like specular and green is the alpha mask); it is not wired
  into the glTF PBR material by default.
- **33 materials without virtual textures** (mostly foliage/water) keep
  placeholder colours in the glbs. Cause found for foliage: the decl keeps the
  colour under `transmap` (plus `_s` green channel = cut-out mask), stored as
  ordinary `.bimage` files in the package (see `docs/material_notes.md`).
  `extract_foliage_tex.py` decodes one; build_materials.py / the exporter do
  not use it yet, so only the fly-through's fern is textured. Water not looked at.
- **Lighting**: dynamic lights are exported (step 4b). Absolute brightness
  is a tuned scale, not measured; the large falloff values on ~14 fire/bulb
  lights are clamped to decay 4; the centre offset (lightCenter) is applied
  now; no shadows; light probes are decoded (step 4c) but not used in the
  glTF (no glTF standard for SH probes) and the saveroom has none; its
  ambient comes from the env cubemap (step 4d), whose choice and strength are
  inferred, not read from the decl.  Env-area volumes are not blended per
  pixel (ambient is uniform per scene).
- **Collision**: the `world` resource is world-brush collision only; room
  collision lives in per-prefab Havok shapes (live-only so far, see the
  hook notes in `Command_console\hook\STATUS.md`).
- **Reception** lacks the grandfather clock, notice boards, pendant lamp and
  gated arch seen in game: at the edge of the export radius, or among the ~70
  entities whose model comes from the entityDef.
- **Key-locker room** is darker than in game (game lights it evenly; the
  decoded lights there are weak and `itembox_light` is off).
- **Decals** with no readable texture (water leaks, paint splatter, blood) are
  dropped, not drawn; textured decals (`materials/decal/...`, `*decal*`
  models) are exported opaque and may show as rectangles.
- **Light volumes are ellipsoids, the glb range is a sphere.** The exported
  `range` is `max(lightRadius)/128`; the viewers (`createEllipseFalloff` in
  `flythrough/map_lights.js`, toggle "Ellipsoid falloff", `-noellipse`) measure
  the cutoff along each light's own axes.  glbs built before `extras.lightAxis`
  existed (all current ones until rebuilt) have no axis: the viewer assumes
  world-aligned axes, right for the vertical extent (~97% of the 1,904 rotated
  lights are a pure yaw) but swapping the x/z extents of yawed lights.  The frame
  of `lightRadius` vs the entity axis is the unverified part (`light_format.md`).
  Blender and other glTF viewers still see the sphere.
- **Fly-through light tweaks are heuristics** (see Step 7): the clearance
  clamp, the spot reach rule and the lamp-bulb ownership radius are tuned, not
  decoded.
- **Open: locker-room ceiling bar lights.** The two ceiling bar lights in the
  locker room, `fileroom_vr00_environment_st_light_jn_light_02b_1` and `_2`,
  are on layer `saveroom_fileroom` and are present in the save.  Neither the
  layers nor the hide controllers explain whether they are shown in game; the
  only entity that references them is `fileroom_vr00_change_color`.  They stay
  exported and visible; their visibility in game is unconfirmed.
- **Ceiling fans** (`tngFuncKeyframed`, model `hg_ceilingfan_00_ng`) are
  exported as static meshes at their rest pose (3 in the fileroom: `_00`, `_1`,
  `_2`); the keyframed motion is not decoded, so the viewers spin them at a
  fixed visual speed about the mount axis.  Only fans are taken from that
  class (chapter 6 has 39 `tngFuncKeyframed` records; the others are not
  exported).  an_emergency_call and the_ride have none.

### 8.1 Outputs after the 2026-11-14 name fix (stale vs valid)

**Stale — regenerate, do not mix with new outputs:**

| path | why |
|---|---|
| `dump\gltf_inputs\` (save-route `placements.json`, `materials_raw.json`, `materials.json`) | 620 materials, 15 without decl, `.lwo` mesh labels |
| `dump\saves\lmb_cache\` | old `.lwo` basenames; the meshes are now `*.bmodel` (`dump\lmb_cache_v2`) |
| `dump\gltf\*.glb` | built from the old resolver/materials; the package-route glbs differ in 87 LOD picks and 18 placed damageables |
| `dump\pkg_entities\ch6_pkg.glb`, `dump\pkg_entities\ch6_inputs\` | old package route (6,269 placements, wrong glass/foliage decls) |
| `dump\textures\mip0`, `mip1` | incomplete for the package route (they only cover the save route's 620 materials); pixels are identical where they overlap |
| `dump\probe_re\*` | `_area1.bmodel` is a 16-byte stub now; the LPP data is `....areaprobe` |
| `dump\characters\*` | pre-2026-11-14 character work folder; content is still valid but the JSON resource labels are the old ones (`tew_character_export\dump\characters_fixed` is the post-fix regression copy) |
| `flythrough\fileroom.prev.glb` | kept only for comparison; `flythrough\fileroom.glb` is the regenerated v2 scene |

**Valid — no need to regenerate:** `dump\saves\*_entities.json` (save parser is
independent of package names), `dump\pkg_entities\*entities.json`,
`dump\textures\_index`, `dump\pages_index` (page indexes are content-keyed),
`dump\saves\lmb_cache` *payloads* (only the names are wrong).

**New in this round:** `gltf_inputs_v2\` (chapter 6 package route),
`lmb_cache_v2\`, `textures\mip1_v2\`, `gltf_inputs_cruelest\`,
`lmb_cache_cruelest\`, `textures\cruelest_mip1\`,
`gltf\cruelest_full_tex.glb`.  **2026-11-15 one-command outputs:**
`dump\chapters\{losing_grip_on_ourselves,an_emergency_call,
a_planted_seed_will_grow}\` (manifest, report, glTF, textures, cache),
`dump\stage7\` (validation renders), `dump\chapters_test\planted_notex\`
(textures-off check).

---

## 9. Reference documents (`docs/`)

| File | Content |
|---|---|
| `pages_format.md` | `.pages`/`.vmtr` format, page records, JPEG-XR header |
| `pages_decoder_api.md` | Decoder functions, RVAs, call sequence (superseded detail: output slots are RGBA, statics must be initialised) |
| `pages_re_names.md` | RVA → name map from the Ghidra/REA pass |
| `pages_decoder_ghidra_plan.md` | The reverse-engineering plan that found the decoder |
| `README_vt_extract.md` | Extractor usage and timings |
| `md6mesh_format.md` | Animated-mesh format |
| `pkg_entities_format.md` | Entity table shipped in a chapter package: record framing, layers, spawn args/state, axes, counts, save-route issues |
| `export_chapter.md` | One-command chapter export: discovery, build check, steps, cache, manifest/report, validated runs |
| `export_gui.md` | Tkinter front end: picker, statuses, disk estimate, cancel, chapter fly-through |
| `map_manifest_findings.md` | Map resources the package really ships (`.entitysource`, `.sbsp`, `world.dcm`, AAS) and the historical "manifest-only" mistake |
| `map_obj_export.md` | World-collision OBJ exporter |
| `resource_format.md` | Package/resource notes (name pool, entry table, payloads) |
| `light_format.md` | idLight record layout (step 4b) |
| `probe_format.md` | LPP light-probe format (step 4c) |
| `envarea_format.md` | idEnvArea records and env cubemaps (step 4d) |
| `material_notes.md` | Decl keys (`transmap`, add/decal/glass families), 2D `.bimage` textures, light names to treat specially |

History and earlier investigation: `Command_console\TEW_MAP_PIPELINE_INDEX.md`,
`save_entity_pipeline.md`, `chapter6_opening_map_report.md`.

---

## 10. Follow-ups

1. **Glass transmap `.bimage` — done in stage 8.** `transmap_tex.py` decodes the
   decl's `transmap`/`transmissionmap` `.bimage` to `<material>_d.png` (glass:
   BLEND with the transmap alpha; blood/leak cards: MASK).  Placeholder
   materials dropped from 515 to 160 across the 14 packages.  The transmap is
   used only when the material has no VMTR rect and no `diffusemap`.
2. **The 13 materials that gained correct `transmap`/`sparebumpmap`/
   `sparespecularmap` keys but still use heuristics**: the transmap ones
   (`sd_glass_00_ng`, the foliage set, the blood/leak cards) now get a real
   texture; the ones whose `diffusemap` is not shipped (`kk_glass_1_ng` and the
   "decl texture missing" group) still use the tint.
3. **`light_probes.py` probe-area labels — fixed in stage 8**: the volume file
   `..._probearea_N` is labelled with the entity it belongs to
   (`..._probearea_(N+1)`); `mesh_file` keeps the shipped name.  Proven on
   chapter 6 (16 labels, 23 batches, 1,853 probes).
4. **Character-side fix (`tew_character_export`) — done 2026-11-14.**
   `extract_character_meshes.py` now accepts
   `generated/nextgen/characters/**/*.bmd6model`, and `collect_materials.py` /
   `build_texture_jobs.py` map material names to
   `generated/decls/material/<material>.decl` and
   `generated/textures/<path>.bimage`.  The pre-fix materials, bimage jobs,
   decoded textures and rigged glbs are reproduced byte-for-byte; see that
   repository's `docs/name_pool_fix.md`.
5. **`world.dcm` (Havok world collision) and the AAS navmesh are now available
   for every chapter** (`.../world.dcm`, `.../aas_monster48/<map>.aas_monster48`).
   `export_chapter.py --collision` wraps `export_map_obj.py` for `world.dcm`;
   the AAS navmesh is still unused and is the better source for route planning
   than slicing the visual glb.
6. **Probe batches are not in the glTF** (no SH-probe extension); the saveroom
   still has no probes and uses the env cubemap.
7. **Whole-chapter fly-through routes.** `--flythrough` builds the embedded web
   glb, but `route_planner.py` is room-scale; a route also needs explicit
   `--route-waypoints`, `--route-bounds` and `--route-floor-z` (its defaults are
   the chapter-6 fileroom).  An automatic chapter-scale route, or a camera path
   derived from the AAS navmesh, is a follow-up.
8. **Unresolved models are now empty for all 14 packages.** The md6 resolver
   follows the `_ng` file name and the `md6def` decl, so `bg/`, `zz/` and
   `tr/` props resolve; the 18 remaining records are deliberate exclusions
   (physics test rope, collision-only effect, and the `em/` enemies, which are
   character-stage material).
