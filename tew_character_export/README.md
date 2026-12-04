# The Evil Within (2014) — exporting characters

Character counterpart of [`tew_map_export`](../tew_map_export/README.md). That
repository exports level chapters; this one exports **any of the game's 209 character ids**
(Sebastian, enemies, NPCs, assemblies) as a textured `.glb` and a skinned `.glb`, plus a
Three.js viewer with manual pose controls. Unofficial; MIT licence ([LICENSE](LICENSE)); no
game files are included, and everything it writes comes from your own copy of the game.

Nothing here runs the game. The only game code used is the virtual-texture page
decoder, and that is **emulated** with Unicorn — `EvilWithin.exe` is mapped into
an emulator, never executed natively.

| | |
|---|---|
| Source | retail Epic Games Store install (`EvilWithin.exe` 39,395,328 bytes, sha256 `6310988039db…`; `base/`, `virtualtextures/`); other builds are not supported |
| Output | per id: `<id>.glb` (glTF 2.0, materials and textures) and `<id>_rigged.glb` (skins, named armature, helper-joint metadata); pose viewer; PNG textures |
| Status (2026-11-30) | 209 ids, 1,157 meshes; `--textures off/half/full`, `--attachments`, assemblies and `--include-damage` all on `main`. Re-run from a stock install on 2026-11-30 for six ids (`pl0000`, `pl1000`, `em1100`, `em8400`, `am0100`, `np00xx`): every export validates and matches the earlier exports. Each part was also rebuilt independently from the knowledge base and matched this tool |
| Limits | forward kinematics only (no IK, no animation decode: bind pose plus hinge presets); no subsurface scattering |
| Knowledge | formats, rig details, decisions and open items live in the separate knowledge base (`TEW_Knowledge`, start with `STATUS.md`); this repo's docs cover how to run the tools |

## Quick start

```powershell
cd <Command_console>\tew_character_export
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:TEW_GAME_ROOT = "<stock install>"                                  # see config.py for the defaults
.venv\Scripts\python scripts\export_character.py --list                 # the 209 ids
.venv\Scripts\python scripts\export_character.py --character em1100     # one id
.venv\Scripts\python scripts\export_character.py --character em8400 --attachments
.venv\Scripts\python scripts\export_character.py --character np00xx --all-assemblies
.venv\Scripts\python scripts\export_character.py --all --spawned --resume
```

Output goes to `Command_console\dump\characters\<id>\out\` (`TEW_WORK` or `--out` to change it). The
map repo's `export_gui.py` has a **Characters** tab with the same options. Use a stock install: texture mods
installed in the game folder would be exported too.

Paths in this README and `docs/` are placeholders for your own folders: `<stock install>` (an unmodified install), `<live install>` (the one you play and mod), `<Command_console>` (the folder holding the three repos and `dump\`).

**Sebastian (`pl0000`):** his rigged export uses `<work>\rig\hierarchy_stored.json` if it is there (generated
data from the earlier rig work, not in this repository). Without it, his skeleton is built from the stored
parent arrays of his body and head meshes, like every other id, with the same joint roles; both routes give
a byte-identical rigged glb (knowledge base CHR-O45, fixed 2026-12-04). No extra file is needed.

The sections after this one are the project's working notes, stage by stage, kept as written; where an
older status line below disagrees with the table above, the table is current.

---

## 0. This repository

Code and documentation only. Everything extracted from the game is git-ignored
(`.gitignore`) and is regenerated from a retail install:

| Ignored path | Regenerate with |
|---|---|
| work folder, e.g. `Command_console\dump\characters\` | the commands in *Regenerating the outputs*; the *Outputs by script* table maps every generated file to its command |

The work folder lives **outside** this repository by default and is not part of
git. Its layout:

```
dump/characters/
  extract/        package payloads as shipped (md6mesh, bimage, decl text)
  materials/      collected material/decl inventories, one JSON per character id
  mesh/           parsed / normalised mesh caches and the rig/weight reports
  textures/       decoded PNG textures (char/, vt_mip1/, export/, probe/)
  out/            .glb files
  renders/        preview renders and per-stage comparison sheets
  rig/            rig stage outputs (facts, hierarchy, weights, validation, pose renders)
  viewer/         staged viewer page, Three.js lib, saveroom env, serve.bat
```

The virtual-texture page indexes are **not** kept in this work folder: the
emulated decoder reuses the map pipeline's `dump\textures\_index` cache (see
*Stage 4*).

Python packages go into your own project virtual environment, never the global
interpreter. Create a venv and install the requirements (the venv itself stays
out of the repository):

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

(On this machine the pipeline is run with the venv that already has
`numpy`, `pillow`, `unicorn` and `pefile` installed; any 3.9+ environment with
those packages works.)

## 1. Layout

```
tew_character_export/
  README.md          this document
  config.py          the only place that knows paths (game root, work folder, imported scripts)
  requirements.txt   Python packages
  .gitignore         keeps game-derived files out of git
  scripts/           pipeline scripts; the map pipeline's modules are imported, not copied
  docs/              format notes
  viewer/            Three.js turntable source (`index.html`); lib/ and env/ are staged in the work folder
```

`config.py` resolves the game root and the map pipeline relative to this
repository, so no absolute user path is stored in the repo:

```
<game root>/tew_character_export   <- this repo
<game root>/tew_map_export/scripts <- imported modules
<game root>/dump/characters (not in this repo)        <- work folder
```

Override with `TEW_GAME_ROOT`, `TEW_MAP_SCRIPTS`, `TEW_WORK`. Check the
configuration with:

```
python config.py
```

## 2. Reused code

The map pipeline's parsers are imported directly from
`..\tew_map_export\scripts` (added to `sys.path` by `config.py`). They are not
copied. If a script has to change, the copy lives in `scripts/` and its first
lines state where it came from and what changed.

| Module | Used for |
|---|---|
| `tango_extract.py` | `.tangoresource` package reader (handles entry tables at odd offsets — some packages looked empty before that fix) |
| `md6mesh_parse.py` | animated/skinned mesh (`\x1a6MM`) bind-pose parser |
| `build_materials.py` | material decl parsing + `.vmtr` lookup |
| `bimage.py` | stand-alone `.bimage` texture decoder (BC1) |
| `vt_extract.py`, `tew_page_emu.py` | emulated virtual-texture page decoder |
| `validate_glb.py` | glTF structural/geometric validation |
| `extract_foliage_tex.py` | example of a `.bimage` + mask texture extraction |

## 3. Stages

Work is done in stages; each one ends with a written checkpoint.

1. Setup — repository skeleton, path config, first commit. **(done)**
2. Find Sebastian — packages, meshes, LODs, outfit variants, entityDef, materials. **(done)**
3. Mesh — parse the main outfit at full LOD, bind pose, untextured `.glb`, validation. **(done)**
4. Materials and textures — decl keys, VT and `.bimage` decoding, cut-out masks. **(done)**
5. Textured model — textured `.glb` + turntable viewer, renders. **(done)**
5b. Hair pass — spec/roughness, anisotropy, two-pass edges, cutoff comparison. **(done)**
5c. Hair lighting — overhead/back light for the behind views, anisotropy A/B. **(done)**
6. Rigging — report only: hierarchy, IBMs, weights, morpheme check, effort. **(done, baseline)**
7. Docs and final commit for the textured bind-pose model. **(done)**
8. Rig stage 1 — re-establish the skeleton facts. **(done)**
9. Rig stage 2 — the 219-joint hierarchy. **(done)**
10. Rig stage 3 — the 3/4-bone weight decoding. **(done)**
11. Rig stage 4 — the skinned glTF. **(done)**
12. Rig stage 5 — pose test, anatomical hinges, Blender import check. **(done)**
13. Rig stage 6 — final docs, known gaps and hygiene. **(done)**
14. Character inventory (Stage 9 Part 1) — 209 character folders, spawn chain, assemblies. **(done)**
15. General character export (Stage 9 Part 2) — character table, generic rig, per-character materials, assemblies/attachments. **(done, checkpoint 2)**

## 4. Regenerating the outputs

Every file below is written under the work folder (`config.WORK`); nothing
next to the game is modified. Run all commands from this repository's root
with the venv's Python. The *Outputs by script* table at the end of this
section maps each generated file to its command.

### 2026-11-14 package-name fix

`tew_map_export` fixed its `.tangoresource` string-pool reader (bug #20 in
that repository's README), so every resource is now reported under its real
name. For characters that means:

| item | shipped resource |
|---|---|
| mesh | `generated/nextgen/characters/**/*.bmd6model` (`\x1a6MM`, same payload as the old `.md6mesh` name) |
| material decl | `generated/decls/material/<material>.decl` |
| stand-alone texture | `generated/textures/<material>.bimage` |

`extract_character_meshes.py` accepts both mesh spellings and writes the
stable `characters/<family>/<id>/model/<name>.md6mesh` layout under the work
folder, so every script and every path in this README keeps working.
`collect_materials.py`, `build_texture_jobs.py` and
`decode_character_textures.py` translate material names to the prefixed decl
and `.bimage` resources. See `docs/name_pool_fix.md` for the regression
numbers; the outputs are byte-identical to the pre-fix ones (geometry,
skinning and decoded textures) with the corrected resource names in the JSON.

### Stage 2 — inventory (no decoding)

```powershell
python scripts\inventory_characters.py --packages common,losing_grip_on_ourselves --prefix pl
python scripts\extract_character_meshes.py --family pl
python scripts\parse_meshes.py
python scripts\render_meshes.py --package losing_grip_on_ourselves --out renders/ch6_all_pl.png
foreach ($id in "pl0000","pl0001","pl0010","pl0016","pl0020") {
  python scripts\collect_materials.py --id $id --out "materials\$id.json"
}
```

`inventory_characters.py` prints its table; add `--out inventory.json` to keep
it. Outputs: `mesh/manifest.json`, `mesh/report.json`, `materials/*.json`,
`extract/<package>/characters/pl/...`, `renders/ch6_all_pl.png`.

### Stage 3 — body/head splits and untextured exports

```powershell
# work folder (the same value as config.WORK unless TEW_WORK overrides it)
$W = "$((Resolve-Path ..\..).Path)\Command_console\dump\characters"

# overlap + skin analysis (writes mesh/analysis_pl0000.json)
python scripts\analyze_mesh.py --id pl0000

# stage-3 reference: headless body + pl0010 head prop, no textures
python scripts\export_character.py --id pl0000 --no-textures --out out/sebastian_untextured.glb
# alternative: body with its built-in head
python scripts\export_character.py --id pl0000 --no-textures --assembly builtin --out out/sebastian_builtin_head.glb
# long-coat outfit (no runtime head prop is shipped for it; builtin head)
python scripts\export_character.py --id pl0020 --no-textures --out out/sebastian_coat.glb

# the damage shell is excluded by default; --include-damage keeps it
python ..\tew_map_export\scripts\validate_glb.py "$W\out\sebastian_untextured.glb"
```

Renders (front/side/back, material groups, damage shell, head comparison):

```powershell
python scripts\render_meshes.py --id pl0000 --exclude-material damage --exclude-submesh damage `
    --views 90,0,270,135 --size 480 --out renders/sebastian_body_views.png
python scripts\render_meshes.py --id pl0000 --group-by-material --views 90,135 `
    --size 420 --out renders/pl0000_material_groups.png
python scripts\render_meshes.py --id pl0000 --only-submesh-contains damage `
    --views 90,135,270 --size 420 --out renders/pl0000_damage_overlays.png
```

The two head variants are made with the same renderer: `--views 270,135,90`,
once with the damage filter and once with the body-only submesh set +
`--attach pl0010_ng.md6mesh --exclude-submesh m_eye_screen` (the set is listed in
`docs/character_notes.md` §1).

These commands do **not** create `out/sebastian_body.glb` or
`out/sebastian_headprop.glb`; those are older stage-3 duplicates and can be
deleted (see *Leftovers* below).

### Stage 4 — materials and textures

Virtual textures (emulated page decoder, mip 1; reuses the map pipeline's cached
page indexes):

```powershell
$G = (Resolve-Path ..\..).Path; $W = "$G\Command_console\dump\characters"
# the damage shell is excluded here, as in the export
python scripts\build_texture_jobs.py --id pl0000 --id pl0010 --id pl0020 --exclude-material damage
python "$G\Command_console\tew_map_export\scripts\vt_extract.py" `
    --exe "$G\EvilWithin.exe" --vt-dir "$G\virtualtextures" `
    --materials "$W\textures\vt_materials.json" --out "$W\textures\vt_mip1" `
    --index-dir "$G\Command_console\dump\textures\_index" --mip 1
```

The job lists are `textures/vt_materials.json` (9 virtual textures),
`textures/bimage_jobs.json` (4 stand-alone payloads, 2 cards), and
`textures/material_table.json` (the full decl/shader inventory).

Stand-alone `.bimage` textures, alias copies, contact sheets:

```powershell
python scripts\decode_character_textures.py
```

Outputs: `textures/vt_mip1/`, `textures/char/` (every material as `_d/_n/_s`,
aliases included), `renders/texture_contact_sheet.png`, `renders/hair_cutout.png`,
`renders/alpha_masks.png`.

### Stage 5 — textured .glb and turntable viewer

glTF-ready images and the material config (sizes, alpha modes, factors, roles):

```powershell
python scripts\prepare_export_textures.py
python scripts\check_normal_maps.py
```

Final runtime-head model (textured, embedded images):

```powershell
python scripts\export_character.py --id pl0000 --out out/sebastian.glb
python scripts\validate_character_glb.py out\sebastian.glb
python ..\tew_map_export\scripts\validate_glb.py "$W\out\sebastian.glb"
```

Textured alternatives (same materials, different head/outfit):

```powershell
python scripts\export_character.py --id pl0000 --assembly builtin --out out/sebastian_builtin_head_textured.glb
python scripts\export_character.py --id pl0020 --out out/sebastian_coat_textured.glb
```

Viewer: stage the page, Three.js lib, saveroom env map, and the stored rigged
model's matching hinge table in the work folder, then serve the work folder:

```powershell
python scripts\build_viewer.py
# from this repository root, run: python -m http.server 8000 --directory ..\dump\characters
# then open http://localhost:8000/viewer/
# or run Command_console\dump\characters\viewer\serve.bat from the game root
```

Comparison renders (existing Chrome/Edge in headless mode, no downloads):

```powershell
python scripts\capture_renders.py
```

The viewer URL loads the stored rigged GLB. Choose **arms raised 90°**, **jaw
open**, **elbow bend**, **knee bend**, **head turn**, or **wrist twist** in the
Pose menu; the preset magnitudes are 90°, 18°, 60°, 60°, 40°, and 90°
respectively. Limb helpers follow `rig/helper_rules.json`, parsed from the
game's `expressions` table. The **Joint** selector
and X/Y/Z sliders pose one joint directly, and the skeleton checkbox toggles
the armature display. `Reset` returns to bind pose and resets the camera/look.

Outputs: `textures/export/` (base/normal/roughness/specular/occlusion + config),
`out/sebastian.glb` and the textured alternatives listed in
`docs/character_notes.md` §8.4, `viewer/` (staged copy, `lib/`, `env/`,
`serve.bat`), `renders/stage5/*.png`, `renders/stage5_plain_views.png`,
`renders/stage5_game_look.png`, `renders/stage5_closeups.png`,
`renders/stage5_manifest.json`.

Viewer URL options: `#view=front|threeq|side|back|behind_shoulder|behind_3q|face|hair`,
`&look=plain|game`, `&hair=twopass|mask|hash`, `&pose=arms|arms_raised|head|jaw|elbow|knee|wrist|fingers`,
`&joint=<name>&rx=&ry=&rz=`, `&skel=1`,
`&cut=0.35`, `&aniso=1.5708`, `&henv=0.4`, `&htint=0.3`,
`&shot=1` (square, UI hidden, ready flag).

### Stage 5b — hair pass

`prepare_export_textures.py` now also writes the hair/eyelash strand spec maps
and their spec-derived roughness maps; the glb carries `KHR_materials_specular`
and `KHR_materials_anisotropy`.

```powershell
python scripts\prepare_export_textures.py
python scripts\export_character.py --id pl0000 --out out/sebastian.glb
python scripts\build_viewer.py
python scripts\capture_hair.py
```

Outputs: `renders/stage5b_compare.png` (before/after: hair plain, hair
alphaHash, behind-shoulder plain/game, face plain/game),
`renders/stage5b_cutoff.png` (mask 0.35 vs 0.50), `renders/stage5b/` before/after
frames and `stage5b_manifest.json`. The glb keeps `MASK 0.5`; the viewer defaults
to the two-pass hair.

### Stage 5c — hair lighting/anisotropy follow-up

The viewer adds a warm overhead/back light for the `back`, `behind_shoulder`,
`behind_3q` and `hair` presets, so the dark hair keeps the strand highlights the
game's ceiling lamps give. Anisotropy was A/B tested at 0 vs π/2; π/2 (V strand
axis) stays. `env 0.40` and a 30 % haircolor diffuse blend are available as
comparison options but are not the default; the overhead light already fixes the
flat back.

```powershell
python scripts\build_viewer.py
python scripts\capture_hair_light.py
```

Outputs: `renders/stage5c_compare.png` (before/after: hair plain,
behind-shoulder plain/game), `renders/stage5c_aniso.png` (0 vs π/2),
`renders/stage5c_options.png` (env 0.25 / 0.40 / 0.40+30 % tint),
`renders/stage5c/` frames, `renders/stage5c_manifest.json`.

### Stage 6 — rigging report (no implementation)

```powershell
python scripts\analyze_rig.py
python scripts\test_weights.py
```

`analyze_rig.py` writes `mesh/rig_report.json`: 161 joints, 167-slot padded
permutation, 161 IBMs (5 identity), weight classes and the Morpheme checks.
`test_weights.py` writes `mesh/weight_test.json`,
`renders/stage6_weight_test.png` (neck rotation) and
`renders/stage6_weight_checks.png` (rigid + branch sanity checks) for the four
candidate 3/4-bone decodings (`nibble`, `pair`, `equal` control, `rigid2`
baseline). The rigid control gives max stretch 1.000 for every decoding; the
branch check puts all stretch on the collar seam. The decode itself remains
unproven. See `docs/rigging_report.md` for the hierarchy, Morpheme finding,
glTF plan and relative-size estimate.

At the stage-6 report checkpoint, the `.glb` was still bind pose; the later
rig stages below add and validate the skinned export and viewer controls.

### Rig stage 1 — re-establish the skeleton facts

The rigging implementation re-derives every skeleton and weight number from the
shipped mesh instead of trusting the stage-6 report, and re-runs the stage-6
weight checks:

```powershell
python scripts\check_rig_facts.py     # -> rig/facts.json   (all checks PASS)
python scripts\test_weights.py        # -> mesh/weight_test.json + stage6 renders
python scripts\analyze_rig.py         # -> mesh/rig_report.json
```

`check_rig_facts.py` prints one PASS/FAIL line per fact (joints, permutation,
IBMs, id→slot mapping against body-part geometry, weight classes, bind space,
head-prop skeleton) and exits non-zero if any fact changed. All pass; the
numbers and the new head-prop finding are in `docs/rigging_report.md` §7.

### Rig stage 2 — joint hierarchy

```powershell
python scripts\rig_hierarchy.py            # -> rig/hierarchy.json + rig/renders/skeleton_*.png
python scripts\rig_hierarchy.py --no-render
python scripts\test_md6skin.py             # unit test for the id -> slot/name/IBM map
```

`rig_hierarchy.py` builds the 219-joint export skeleton (161 body joints + the
head prop's 58 facial joints, 21 shared names merged into single nodes) and
records, for every link, which evidence it rests on and how long the bone is.
`rig/hierarchy.json` is retained as the inferred comparison hierarchy. The adopted export uses `rig/hierarchy_stored.json`, built from decoded parent arrays in both primary `.md6mesh` files; the locator was verified across 143 distinct mesh payloads. The source trees disagree at shared `spine_02`; the stored merge uses the body parent map for shared names and passes both source-tree restriction checks. See `docs/rigging_report.md` and `docs/hierarchy_stored.md`. Renders: `skeleton_front.png`, `skeleton_side.png`,
`skeleton_head.png` (the facial rig) and `skeleton_sheet.png`.

Regenerate the adopted stored map and rigged GLB at the dedicated paths:

```powershell
python scripts\build_stored_hierarchy.py
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
python scripts\rig_hinges.py --glb out\sebastian_rigged_stored.glb --out rig\hinges_stored.json
```

The exporter defaults to the stored hierarchy and `out/sebastian_rigged_stored.glb`.
To generate the inferred hierarchy as a separate comparison, use
`python scripts\export_character_rigged.py --hierarchy rig\hierarchy.json --out out\sebastian_rigged_inferred.glb`.
See `docs/hierarchy_stored.md` for stored maps and their shared-node difference.
Run these commands from this repository root in the existing project virtual environment.

### Rig stage 3 — the 3/4-bone weight decoding

```powershell
python scripts\test_weights34.py              # -> rig/weights34.json + rig/renders/w34_*.png
python scripts\test_weights34.py --no-render
```

`test_weights34.py` decides the 3/4-bone byte with hierarchy-free checks: a
logical elimination (does the formula reproduce the proven 2-bone weights, can
every stored id receive weight), per-edge weight-field smoothness against the
proven 2-bone edges, the beard's jaw/head blend against a calibration curve
taken from the proven 2-bone beard vertices, and jaw-open / head-turn
deformation at 25° and at 8°/10° (normalised by the proven edges). It runs on
both shipped skeletons: the body and `pl0010`, whose face is what the final
model shows. The result and the full tables are in `docs/rigging_report.md`
§9–§10.

### Rig stage 4 — skinned glTF

```powershell
python scripts\export_character_rigged.py --out out/sebastian_rigged_stored.glb
python scripts\export_character_rigged.py --weights nibble --out out/sebastian_rigged_nibble.glb
python scripts\validate_character_glb.py out\sebastian_rigged_stored.glb --unrigged out\sebastian.glb
python scripts\rig_pose_check.py out\sebastian_rigged_stored.glb --joint l_upperarm --axis z --deg 55 --render
```

`export_character_rigged.py` writes the same mesh, materials and textures as
`out/sebastian.glb` plus one 219-joint hierarchy under the named armature root
`sebastian_rig` (222 nodes with the two meshes), two skins that share the 21
common joints (`body` 149 joints, `head` 67), IBMs and joint transforms in the
same Z-up → Y-up / 128-unit space, and `JOINTS_0` / `WEIGHTS_0`. The 12
`*_normalmap` helpers are nodes outside every skin. `--weights nested|nibble`
switches the 3/4-bone decode. The unrigged exporter and its outputs are
unchanged.

`validate_character_glb.py` now also checks the skins (joint/IBM counts, joint
index range, weight sums, bind pose) and `--unrigged` compares the exported
bind pose against another `.glb`. `rig_pose_check.py` reads the `.glb` back,
poses one joint offline and renders it — see `docs/rigging_report.md` §11.

### Rig stage 5 — pose test and anatomical hinges

```powershell
python scripts\export_character_rigged.py --out out\sebastian_rigged_stored.glb
python scripts\rig_hinges.py --glb out\sebastian_rigged_stored.glb --out rig\hinges_stored.json
python scripts\validate_character_glb.py out\sebastian_rigged_stored.glb --unrigged out\sebastian.glb
python scripts\rig_pose_check.py out\sebastian_rigged_stored.glb --joint l_upperarm --axis z --deg 43 --render
python scripts\build_viewer.py
python scripts\capture_poses.py
```

The viewer loads the stored hierarchy GLB and its matching hinge JSON. Presets
include arms down (43°), head turn (40°), jaw open (18°), elbow bend (60°),
knee bend (60°), wrist twist (90° bilateral), and finger curl (40°). Select a
joint and use the X/Y/Z sliders for a custom rotation; wrist twist pivots each
hand around its local forearm direction. `skel=1` enables the skeleton overlay.
`capture_poses.py` renders every preset front and 3/4 into
`renders/stage5_pose/` plus `renders/stage5_poses.png` and
`renders/stage5_skeleton.png`. The inferred hierarchy and its older tie-break
record remain available for comparison; they are not prerequisites for
regenerating the adopted stored export.
`rig_hinges.py` derives each preset's anatomical hinge from the joint's own
bind frame (the rotation part of `inverse(IBM)`). For the adopted export it
writes `rig/hinges_stored.json`, which `build_viewer.py` stages as
`viewer/hinges_stored.json`. Results and the joint-by-joint tearing notes are
in `docs/rigging_report.md`.

### Rig stage 5b — Blender import check

Blender 5.3 is installed as a packaged app. The AppExecutionAlias works even
though `blender.exe` cannot be started directly:
`$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe`.

Headless, from the repository root:

```powershell
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" -b --factory-startup `
    --python scripts\blender_check.py -- `
    out\sebastian_rigged_stored.glb renders\blender
```

From the GUI: open `scripts\blender_check.py` in the **Scripting** tab and run
it with no arguments; it defaults to
`<work>\out\sebastian_rigged_stored.glb` and `<work>\renders\blender\` (set `TEW_WORK`
to override). A GUI run clears the current scene's objects.

Either way the script writes `renders/blender/blender_report.txt` and five
Workbench renders (`blender_bind`, `blender_jaw`, `blender_jaw_face`,
`blender_elbow`, `blender_knee`). It reports every armature, the chosen one
(most bones), the modifier/parent of both meshes, the 12 helper nodes as
empties, and re-measures the jaw/elbow/knee hinge axes with Blender's pose API
against the hinge table. The successful user-run check found one armature
`sebastian_rig` with 207 bones, both meshes bound, 12 helpers as empties, and
`MATCH` for all five measured axes. Compared with the CPU render, 269 of
810,000 pixels changed with maximum channel delta 23; the CPU bind comparison
had zero changed pixels. See `docs/checkpoint5.md` for this visual comparison.

### General character export (Stage 9 Parts 2-3)

The pipeline is no longer Sebastian-only. `character_table.py` reads the retail
packages once (content-keyed cache) and writes
`<work>/_inventory/characters.json`: 209 character ids, 1,157 meshes, the
spawning entityDefs and entity classes, per-chapter spawn counts, every mesh
variant/LOD with its package, joint count and submesh materials, the storage
class of those materials, and the entity-record assemblies. Re-running with
unchanged packages reads the cache in under a second.

```powershell
# 209 rows with the spawning entity class, entityDef, chapters, spawns and status
python scripts\export_character.py --list
python scripts\export_character.py --list --spawned --family em --search zombie

# one character: extract -> materials -> jobs -> VT -> coverage -> decode ->
# prepare -> report -> glb -> rigged -> validate -> render
python scripts\export_character.py --character pl1000
python scripts\export_character.py --character em1100
python scripts\export_character.py --character em8400 --attachments

# the Haunted's ch6 record assembly, then its default
python scripts\export_character.py --character np00xx `
    --assembly np00xx__0053_0150_0250
python scripts\export_character.py --character np00xx
python scripts\export_character.py --character np00xx --all-assemblies

# every spawned id, resumable, in chunks
python scripts\export_character.py --all --spawned --resume
python scripts\export_character.py --all --spawned --resume --limit 10
```

The legacy glb-only entry point is `build_character_glb.py`; `--id`, `--mesh`,
`--attach`, `--keep-submesh`, `--exclude-*`, `--no-textures` and
`--texture-mode` are forwarded unchanged. `scripts\export_one.py` remains as a
compatibility wrapper.

`<work>/<id>/manifest.json` records each step's inputs, outputs, script
signature (name + sha256 of the script's contents, so a git checkout alone never
makes an export stale), version, timing, counts and warnings; a second run of an exported id
is fully cached (0.1 s for Kidman). `--force` reruns everything. `report.md` is
the human-readable summary. Exit codes match `export_chapter.py`: 0 ok, 2
failed, 3 cancelled (1 for a batch with failures).

Decoded textures are shared: VT d/n/s under `<work>/_textures/vt_mip1/`,
`.bimage` maps under `<work>/_textures/bimage/`, coverage masks under
`<work>/_textures/coverage/`, keyed by package content, atlas rect and map. A
second character hard-links the same files instead of decoding them again.

The GUI's **Characters** tab (next to Chapters) has the same table, a details
pane with the latest contact sheet, an assembly picker, attachments/variants/
LODs/textures/rigged/force options, Export/Cancel, Open output/report and
Open in viewer, plus a confirmed "Export all…" batch. It remembers the last
choices in `<work>\_gui.json`.

Outputs go in one folder per character:
`<work>/<id>/{extract,mesh,textures,materials,out,renders,logs,manifest.json,report.md}`.
An assembly has its own `assemblies/<name>/out/` (unrigged + rigged) and the
character's `renders/` also gets `<assembly>_views.png` and
`<assembly>_pose.png`. Render front is yaw 270; the contact sheet is
`renders/contact_sheet.png`. The CPU pose render picks the first available
forearm/upper-arm/thigh/wing joint, so animals do not fail when `l_forearm` is
absent.

Assemblies replace the base's default pieces: slot 0 (`00xx`/`50xx`) is the
head, 1 (`01xx`/`51xx`) the upper body, 2 (`02xx`/`52xx`) the lower body;
`3xxx`/`6xxx` folders are extras. A record that lists several parts in one slot
is a runtime choice, not a combination; it is reported as ambiguous and creates
no assembly. Damage meshes (`_btm`, `_d`) are excluded. Attachments
(`AttachingItemList` items and weapon submeshes from `wp/cp/it/tr`) are off by
default. With `--attachments` the grip is the item's own chain root (not the
dominant joint): the Keeper's `wp8401` sack is held by `wp8401_00`, the right
hand is `attach_00` (under `r_hand`), and a weapon already authored on a body
joint (`pl5100`'s holstered `wp0800`) stays where it is. See
`docs/character_export.md` for the evidence.

Opaque materials can still carry cut-out cards. A decl's `covermap` plus
`usematerialmap = 1` means VT slot 0 alpha is the game's coverage; the pipeline
decodes it, samples the actual triangles and switches only the materials that
hit transparent texels to MASK (cut-off 0.5). This removes the Sadist's pale
shoelace panel and the Keeper's straight apron edge, and leaves materials whose
UVs never leave the opaque island untouched (`em1000_cloth_c_ng`). Sebastian has
no such material and is byte-identical.

Materials are resolved through each material's decl by
`material_resolver.py`: storage class, alpha mode/cut-off (`transmap`,
`clipthreshold`, hair/lash/cornea/glass shader tokens) and the placeholder
cause. Hair/eyelash normal and spec maps come from the decl's
`sparebumpmap`/`sparespecularmap`, which reproduces Sebastian's four fixed maps
exactly. `materials_report.py` writes `<id>/materials_report.md`; the pipeline
puts the same rows in `manifest.json` and `report.md`.

Helpers: Sebastian keeps `rig/helper_rules.json`; every other character keeps
its `sup_*`/`bn_*`/`*twist*`/`*_normalmap` helpers at the bind (parented) pose.
Applying the game's `expressions` tables to them is a later stage.
`helpers_report.py` lists them, the parsed `expressions` rule count, and a
60°/60°/43° pose test; the report is
`<work>/_inventory/helpers_report.md`.

```powershell
python scripts\helpers_report.py --report-only
python scripts\helpers_report.py --pose pl1000,em8400,np00xx
python scripts\glb_render.py <work>\pl1000\out\pl1000.glb --views 270,315,0,90
```

### Dance — BVH motion retarget

`scripts/retarget_bvh.py` bakes a BVH mocap clip onto the rigged model and
writes `out/sebastian_dance.glb`: the same meshes and skins plus two glTF
animations, `dance` (with the actor's root travel, centred on his spot) and
`dance_inplace` (horizontal travel removed). Numpy only.

Tested with `dataset-1_dance-short_normal_001.bvh` from the Bandai Namco
Research motion dataset (github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset,
dataset 1: 22-joint skeleton, Y-up, centimetres, 30 fps, 1,901 frames, 63 s).
The dataset is licensed for non-commercial use only (the repository README
says CC BY-NC 4.0; some announcements say CC BY-NC-ND 4.0); credit: Bandai
Namco Research Inc. Neither the BVH nor the baked glb is committed (`*.bvh`
and `*.glb` are ignored); keep the BVH outside the repository:

```powershell
# put the clip in <work>\motion\ (e.g. dump\characters\motion\), then from the repository root:
python scripts\retarget_bvh.py <work>\motion\dataset-1_dance-short_normal_001.bvh
# defaults: --glb <work>\out\sebastian_rigged_stored.glb (else sebastian_rigged.glb)
#           --out <work>\out\sebastian_dance.glb --name dance
#          --start/--end (frame range) --calib N (calibration frame)

# parse the helper table, run the static A/B, compare a new bake with the old one
# (keep the previous bake at <work>\helper_drivers\sebastian_dance_old.glb)
python scripts\helper_rules.py
python scripts\check_helper_rules.py --variants
python scripts\compare_dance_helpers.py --new <work>\out\sebastian_dance.glb
```

How it maps the motion (details in the script's docstring):

* **Joints.** Hips→`pelvis`, Spine/Chest→`spine_00`/`spine_02` (`spine_01`
  takes the halfway rotation), Neck/Head→`neck_00`/`head` (`neck_01`
  halfway), Shoulder/UpperArm/LowerArm/Hand→`shoulder`/`upperarm`/`forearm`/`hand`,
  UpperLeg/LowerLeg/Foot/Toes→`thigh`/`shin`/`foot`/`toe`. Fingers, face,
  clothing and helpers not in the expression table keep their bind transform;
  the helper table is applied after the mapped limbs (next bullets).
* **Calibration.** The script picks the actor's most upright, head-level frame
  with both feet down (frame 1124 for this clip) and poses Sebastian to match
  it once: arms and legs are aimed along the actor's bones; the torso, neck,
  head, hands and feet keep the bind pose, because their BVH segments do not
  correspond anatomically (aiming the neck tipped his head back ~22°, aiming
  the feet pushed the toes into the floor). After that every joint copies the
  actor's rotation change since the calibration frame, except the arms (next).
* **Arms and wrists.** Upper arms, forearms and hands are mapped by anatomical
  axes instead: upper arm and forearm by bone direction and elbow hinge (the
  BVH elbow is a pure hinge about the LowerArm's −Y; Sebastian's is his
  forearm's +Y), the hand by its long axis and wrist-flexion axis (the actor's
  is long × palm normal in the palms-down rest pose; Sebastian's is the
  finger-curl axis, `middle_00` local +Z). In both rests the wrist-flexion
  axis sits 88–92° round the forearm from the elbow hinge, so the actor's
  rest pronation matches the bind pose. Aim-only calibration had left the arm
  bones' roll at bind: the left elbow bent up to 38° out of its plane, and
  the hands kept the actor's calibration-frame bend and turn (11–18°,
  50–70°) as a constant offset, so flexion turned into sideways bending
  (beyond the natural range in 45 left / 119 right frames). Now the elbows
  stay in plane (≤ 0.2°), the hands point within 2° (median) of the actor's,
  and the wrist is soft-limited to flexion 75°, extension 65°, radial 20°,
  ulnar 35° (`WRIST_LIMITS`; the mocap's own wrist data is noisy, with
  sideways bends almost as large as flexion).
* **Helper joints (game data).** `scripts/helper_rules.py` parses the game's
  `expressions` table from `pl/pl0000.md6` (and the coat `pl0000.bmn` variant)
  and returns `(helper, joint_ref, s0, s1)`; no shares are hard-coded. The
  retarget and viewer apply
  `helper_local = bind_local(h) . Q`, where `Q` is the reference joint's local
  change since bind, conjugated into the helper's bind frame via the bind world
  rotations, split into twist about the reference's incoming bone axis and
  swing, then `twist^s0 . swing^s1`. The table gives the forearm helpers
  `(0.4, 0)` / `(0.7, 0)` of the hand, the knees `(0, 0.5)` of the shin, the
  elbows `(0.5, 0.5)`, and the upper-arm helpers `(0.3, 0.5)` / `(-0.3, 0)`.
  The rolled shirt cuff (`l/r_sleeve`) has no expression record; `HOLD` keeps
  it on the forearm. `docs/helper_drivers.md` has the derivation, the static
  A/B against the older FOLLOW/TWIST stand-ins, and the dance numbers.
* **Helpers on the game's stored skeleton.** The stored hierarchy hangs
  `sup_upperarm_00` off the shoulder, `sup_elbow` off the upper arm,
  `sup_knee` off the thigh, and the rolled sleeve cuff straight off the
  forearm. Those parents are exactly the ones the expression rule assumes:
  each reference origin is a fixed local offset from the helper's parent, so
  `helper_local = bind_local . Q` keeps the bind placement without a
  translation correction. The old `FOLLOW`/`TWIST` constants are gone from the
  retarget and the viewer; only `HOLD` remains for the sleeve cuff.
* **Legs and feet.** Thighs, shins and feet are mapped the same way as the
  arms: thigh and shin by bone direction and knee hinge (the BVH knee is a
  pure hinge about the LowerLeg's +Y; Sebastian's is his shin's +Y), the foot
  by its ankle-to-toe direction and the same lateral axis, the toes by the
  actor's toe bend relative to the foot. The actor's ankle-to-toe segment
  slopes down more steeply than Sebastian's, so each foot gets one fixed
  pitch correction (−18° left, −14° right for this clip) that makes it as flat
  as in the bind pose at the calibration frame. Before, the feet kept the
  bind pose at the calibration frame, where the actor's right foot is turned
  ~26°, so Sebastian's right foot pointed inwards for the whole clip (heading
  off the actor's by 42° median; now 0.4°, left 3°).
* **Floor.** Sebastian's lowest sole point sits on the floor (y = 0) while
  the actor's lowest foot joint is within 2 cm of its standing height
  (`CONTACT_CM`), and he lifts by the excess above that (scaled, smoothed over
  ~0.2 s), so jumps survive. The actor's foot *joints* (ankle, ball) rise a
  little whenever he rolls a planted foot; following them directly made
  Sebastian hover ~1 cm (median; > 1.2 cm in a third of frames). Now the
  median gap is 0 and only real lifts (~6 % of frames) leave the floor.

Check: the fly-through (`tew_map_export/flythrough`, branch `dance`) loads
`sebastian_dance.glb` when it is present. A frame grid of the in-place clip
was checked headless at 0/8/16/24/32/40/50 s and at the calibration frame
(soles 0.000–0.018 above the floor, the actor's lowest foot point is 0.022
up at 16 s).

### Outputs by script

| Script | Writes under the work folder |
|---|---|
| `inventory_characters.py` | stdout; optional `inventory.json` |
| `pkgscan.py` | `_inventory/pkgscan.cache.json`, `_inventory/pkgsignatures.cache.json` |
| `character_table.py` | `_inventory/characters.json` |
| `extract_character_meshes.py` | `extract/<package>/characters/pl/...`, `mesh/manifest.json`; with `--character`: `<id>/extract/`, `<id>/mesh/manifest.json` |
| `collect_materials.py` | `materials/<id>.json`; with `--character`: `<id>/materials/<id>.json` |
| `build_texture_jobs.py` | `textures/vt_materials.json`, `bimage_jobs.json`, `material_table.json`; with `--character`: `<id>/textures/...` |
| `material_resolver.py` | no files (reads the package scan) |
| `decode_vt_coverage.py` | `_textures/coverage/`, `<id>/textures/coverage/`, `<id>/textures/coverage.json`; with `--all`, every character |
| `analyze_coverage_usage.py` | `<id>/textures/coverage_usage.json` |
| `scan_coverage.py` | `_inventory/coverage_scan.json`, `.md` (which opaque materials need a cut-out) |
| `shared_textures.py` | no files; shared VT/bimage cache keys + link helper |
| `export_character.py` | `<id>/{extract,materials,textures,out,renders,logs}`, `manifest.json`, `report.md`; `_all_summary.md` for `--all` |
| `export_one.py` | compatibility wrapper for the per-id steps; `export_report.json` |
| `build_character_glb.py` | the `--out` unrigged `.glb` (legacy `--id` entry point) |
| `materials_report.py` | `<id>/materials_report.md` (and the manifest materials block when run directly) |
| `helpers_report.py` | `_inventory/helpers_report.md`, `_inventory/helper_pose_metrics.json` |
| `glb_render.py` | the `--out` render image(s) |
| `make_contact_sheet.py` | `<id>/renders/contact_sheet.png` |
| `char_rig.py` | no files; stored-parent/merge/attachment helpers |
| `parse_meshes.py` | `mesh/report.json` |
| `collect_materials.py` | `materials/<id>.json` |
| `analyze_mesh.py` | `mesh/analysis_pl0000.json` |
| `build_texture_jobs.py` | `textures/vt_materials.json`, `bimage_jobs.json`, `material_table.json` |
| `vt_extract.py` (map repo) | `textures/vt_mip1/` |
| `decode_character_textures.py` | `textures/char/`, `renders/texture_contact_sheet.png`, `hair_cutout.png`, `alpha_masks.png` |
| `prepare_export_textures.py` | `textures/export/` (maps + `material_config.json`) |
| `check_normal_maps.py` | stdout check only |
| `export_character.py` | `<id>/{extract,materials,textures,out,renders,logs}`, `manifest.json`, `report.md`; `_all_summary.md` for `--all` |
| `build_character_glb.py` | `out/*.glb` |
| `validate_character_glb.py`, `validate_glb.py` | stdout check only |
| `build_viewer.py` | `viewer/index.html`, `viewer/lib/`, `viewer/env/`, `viewer/hinges_stored.json`, `viewer/helper_rules.json`, `viewer/serve.bat` |
| `capture_renders.py` | `renders/stage5/*.png`, `stage5_*.png`, `stage5_manifest.json` |
| `capture_hair.py` | `renders/stage5b/*.png`, `stage5b_*.png`, `stage5b_manifest.json` |
| `capture_hair_light.py` | `renders/stage5c/*.png`, `stage5c_*.png`, `stage5c_manifest.json` |
| `analyze_rig.py` | `mesh/rig_report.json` |
| `check_rig_facts.py` | `rig/facts.json` |
| `rig_hierarchy.py` | `rig/hierarchy.json`, `rig/renders/skeleton_*.png` |
| `build_stored_hierarchy.py` | `rig/hierarchy_stored.json` (requires hierarchy-search candidate manifest and primary payloads) |
| `test_weights34.py` | `rig/weights34.json`, `rig/renders/w34_*.png` |
| `export_character_rigged.py` | `out/sebastian_rigged*.glb` |
| `rig_pose_check.py` | `rig/renders/pose_check*.png` |
| `rig_tiebreak.py` | `rig/tiebreak.json` (and edits `rig/hierarchy.json` with `--apply`) |
| `rig_hinges.py` | `rig/hinges_stored.json` when passed `--out`; table copied into the viewer |
| `capture_poses.py` | `renders/stage5_pose/`, `renders/stage5_poses.png`, `stage5_skeleton.png`, `stage5_pose_manifest.json` |
| `blender_check.py` | `renders/blender/blender_report.txt` + `blender_bind/jaw/jaw_face/elbow/knee.png` |
| `helper_rules.py` | `rig/helper_rules.json` (parsed helper tables) |
| `check_helper_rules.py` | `renders/helper_rules/*.png`, `renders/helper_rules/metrics.json` |
| `compare_dance_helpers.py` | `renders/helper_rules/dance_metrics.json` |
| `retarget_bvh.py` | `out/sebastian_dance.glb` (clips `dance`, `dance_inplace`) |
| `test_weights.py` | `mesh/weight_test.json`, `renders/stage6_weight_test.png`, `renders/stage6_weight_checks.png` |
| `render_meshes.py` | the `--out` paths in the Stage 2/3 commands |

### Leftovers you can delete

These are not produced by any documented command and are safe to remove (the
pipeline never deletes anything itself):

| Path under `dump\characters\` | Why |
|---|---|
| `extract\_probe.bimage` | early `.bimage` probe |
| `textures\probe\` (5 files) | codec probes: `cornea_bc2/bc3`, `eyelash_bc3`, `occlusion_bc1`, `probe_sheet` |
| `renders\_chrome_test.png`, `renders\_chrome_front2.png` | headless-browser test frames |
| `renders\neck_probe.png`, `renders\neck_back_probe.png` | neckline probes |
| `renders\vest_probe.png` | vest probe |
| `renders\stage5_neckline_front.png` | stage-5 neckline probe |
| `out\sebastian_body.glb` | stage-3 duplicate (byte-identical to `out\sebastian_builtin_head.glb`) |
| `out\sebastian_headprop.glb` | stage-3 head-prop-only export |
| `materials\pl0000_allpkg.json` | duplicate (byte-identical to `materials\pl0000.json`) |
| `renders\ch6_all_pl.png`, `ch6_player_parts.png`, `sebastian_parts.png`, `heads_compare*.png`, `head_attached*.png`, `head_builtin*.png` | exploratory stage-2/3 sheets; no script recreates them |
| `renders\_chk_*.png`, `renders\_unrigged_check.png` | ad-hoc stage-2/4 comparison frames |
| `renders\_blender_grid_preview.png`, `renders\_blender_jaw_zoom.png` | scratch comparisons from the manual Blender GUI run |
| `blender_check_gui.py` (in `dump\characters\`) | temporary in-memory patcher used before `scripts\blender_check.py` was runnable; the repo script now works from the GUI, so this is no longer needed |

The Blender check itself is a real output: keep `renders\blender\blender_*.png`
and `blender_report.txt`.

The headless captures leave one Chrome profile per run in the system temp
folder (`tew_chrome_*`, including `tew_chrome_hair_*`, `tew_chrome_light_*` and
`tew_chrome_pose_*`). Remove them with:

```powershell
Get-ChildItem $env:TEMP -Directory -Filter "tew_chrome*" | Remove-Item -Recurse -Force
```

## 5. Known gaps

The rig is implemented and validated; these are the limits of what the shipped
data proves.

| Gap | State |
|---|---|
| **Runtime hierarchy assembly is established for the exported meshes** | Every character export builds its skeleton from the stored parent arrays (`char_rig.stored_parents`); multi-mesh exports merge by joint name with the base/body parent winning (Sebastian uses `rig/hierarchy_stored.json` when it is in the work folder; the generic merge reproduces it joint-for-joint, including the `spine_02` body/head difference, and is used when it is not). The full runtime BMA assembly is still undecoded; the stored maps describe the shipped meshes, not the animation stream. See `docs/hierarchy_stored.md`. |
| **~~`pl0000` needs `rig/hierarchy_stored.json`~~ → fixed 2026-12-04** | Without the file, Sebastian's rigged step now builds the tree from the stored parent arrays and the joint roles with `stored_roles()` (the rule `rig_hierarchy.py` used to write the file). With the file, without it, and the previous code with it all give the same `pl0000_rigged.glb` (`3908bbd`, knowledge base CHR-O45). The file's generator chain (`rig_hierarchy.py`, `hierarchy_search_collect.py`, which reads a Part 1 `package_inventory.json` that no script here writes, then `build_stored_hierarchy.py`) is no longer needed for an export. |
| **Helper rules are Sebastian-only** | Sebastian's `expressions` table drives `rig/helper_rules.json` in the viewer/retarget. Every other character leaves `sup_*`/`bn_*`/`*twist*` helpers at the bind pose in this stage; `helpers_report.py` lists the 110 ids with helpers, the 47 ids whose md6defs carry an `expressions` table, and the pose-test tearing. Applying the other tables is a later stage. |
| **Attachment grip** | The shipped data decides the grip end (the item's own chain root; the Keeper's `wp8401_00`, not the heavy `wp8401_04`) and the hand (`attach_00` under `r_hand`). The bind-pose hand socket does not include the animation's carry rotation, so a prop can sit over the shoulder in the T/A-pose; no animation is imported. |
| **Cross-base parts** | 13 `np00xx` records use `np01xx` legs. They remain excluded from assemblies and are listed in the report; a multi-base skeleton merge is a new case. |
| **Variants/LODs are opt-in** | The default is the full-detail mesh (`_ng` or unsuffixed). `--variants` exports the other outfits and `--lods` the `_l/_m/_l1.._l3/_lod` meshes; they are separate glbs under `out/variants/` and `out/lods/`. |
| **`--all` is resumable, not instant** | 209 ids × half textures is roughly 12 GB and 1–2 h; `--all --spawned --resume` is the practical acceptance run (97 ids). Decoded textures are shared, so later ids are much faster. |
| **3/4-bone weights are not byte-proven** | `nested` is the chosen decode: it reproduces the proven 2-bone case, gives every stored id weight, and wins the smoothness, beard-calibration and small-angle deformation tests. `nibble` leaves the 4th id dead on 6,380 body / 7,304 head vertices. The `--weights nibble` switch stays for A/B. |
| **No animation import** | The `.bma` payload is bit-packed and undecoded. The skinned export starts in bind pose; manual poses are available in the viewer, but game animation is not imported. The decode is estimated at 5–8 exporter-units by itself and would also give the decisive hierarchy test. See `docs/rigging_report.md` §13.4. |
| **No SSS in glTF** | The head/hand materials use the game's `ssssskin`/translucency shaders. glTF 2.0 has no subsurface-scattering model; the export keeps base colour, roughness and specular, so skin is slightly flatter than in-game. |
| **Cornea BC7/BC3 ambiguity** | `pl00_eye_cornea_c_ng` (code 7, 16 B/block) is a single repeated block; BC3/BC2 and BC7 mode 0 all decode to the same flat white. Visually unaffected, codec not formally identified. |
| **No IK** | The rig is FK. The knee preset lifts the feet instead of keeping them planted, which is correct for an FK pose; foot IK would be a viewer/retarget feature, not part of the exported skin. |

## 6. Conventions

Inherited from the map pipeline and documented there; repeated here because they
apply to every mesh and texture step:

| Fact | Value |
|---|---|
| Units | render units; 128 render units = 1 map unit (≈ player height 92 render units) |
| Up axis | game Z-up; glTF Y-up via `(x, y, z) → (x, z, −y)` |
| Mesh space | `md6mesh` vertices are stored in model space, bind pose |
| Winding | stored triangles are clockwise w.r.t. normals; emit `(a, c, b)` for CCW |
| UVs | raw `(u, v)`, no V flip |
| Normal maps | source DirectX (Y down) → written OpenGL/glTF (Y up) in both paths: VT DXT5nm reconstruction and `.bimage` plain RGB green flip |
| glTF normals | no TANGENT attribute; GLTFLoader sets `normalScale.y = -1` — keep it, never reset to (1, 1) |

## 7. Reference documents

| File | Content |
|---|---|
| `docs/character_notes.md` | Sebastian's asset family, spawn chain, damage shells, the `.md6mesh` joint-id permutation and weight findings, expanded meshes, `.bimage` codes 6/7/8/10, normal-map channel layout, textured export/viewer notes (§8) |
| `docs/rigging_report.md` | The full rig record: skeleton facts, Morpheme check, 2/3/4-bone weights, the 219-joint hierarchy and its evidence, the skinned export, hinge presets, the Blender check, final proven/inferred status and the animation-import estimate |
| `docs/hierarchy_stored.md` | Stored `.md6mesh` parent arrays, 143-payload locator validation, BMA mirror and body/head comparison |
| `docs/helper_drivers.md` | The `expressions` helper table, animation-channel/declaration trace, the implemented rule and its A/B/dance checks |
| `docs/viewer_finger_curl.md` | The mirrored right-hand finger-curl axis correction and its verification |
| `docs/character_table.md` | The 209-id character table: cache key, schema, counts, assembly rule |
| `docs/character_export.md` | The general character pipeline: one command, list/classes, caches, materials, generic rig, attachments, coverage cut-outs, helpers, renderer |
| `docs/character_gui.md` | The Characters tab: single character, assembly picker, viewer, batch, cancel/resume, screenshots |
| `docs/stage9_regression.md` | Sebastian byte-identity and the explained differences after the generalisation |

## 8. Repo rules and final hygiene

- Code and documentation only; no game-derived files, ever.
- The viewer source is tracked; `lib/`, `env/` and `serve.bat` are staged into the
  git-ignored work folder, never committed.
- No personal names, user names or user paths in files or commit metadata.
  Commits use a neutral author (`tew_character_export <tew_character_export@localhost>`).
- Files on the local machine are never deleted by the pipeline; leftovers are
  reported instead. `capture_renders.py` leaves its headless-browser profile in
  the system temp folder and prints the path.

Final checks (rig stage 6):

```powershell
git ls-files                     # code + docs only, no .glb/.png/.md6mesh/.bma
git status --short               # clean after the final commit
git log -1 --format="%an <%ae>"  # neutral author
Get-ChildItem -Recurse -File | Select-String -Pattern "C:\\Users\\|PycharmProjects|<your-username>"
```

Results: only the source, docs and viewer page are tracked; the `.glb`, decoded
textures, renders, extracted packages and staged viewer assets are ignored. The
scan finds no personal names or user paths — its only match is the scan command
itself (the documented Blender launcher is referenced through
`$env:LOCALAPPDATA`, not an absolute user path). The author is the neutral
`tew_character_export <tew_character_export@localhost>`; the tree is clean at
the final commit. The pipeline did not run `EvilWithin.exe` and did not modify
the game install.
