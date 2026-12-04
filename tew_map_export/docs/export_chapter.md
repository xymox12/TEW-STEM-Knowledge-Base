# `export_chapter.py` — one-command chapter export

`scripts/export_chapter.py` turns one main-game chapter of *The Evil Within*
into a textured glTF scene from the retail install alone.  It is the supported
entry point; the manual steps in the top-level README remain the reference for
the individual scripts.

```
python export_chapter.py --game <game root> --chapter <package|number>
    [--out DIR] [--textures off|half|full] [--split-by-layer]
    [--flythrough] [--collision] [--force]
```

`--list` prints the 14 main-game packages with chapter numbers, titles, the
package's own `.entitysource` name, its VMTR atlas and the export status.

## Chapter discovery

The chapter table is `CHAPTERS` in the script, taken from
`nextmap.md (not in this repo)`.  Discovery opens each `base/<package>.tangoresource`,
finds the entity table by its content signature (`pkg_entities.find_entity_entry`),
and records:

* the table's real resource name (`generated/maps/root/<...>/<map>.entitysource`);
* the first record (`idWorldspawn` / `world` / `worldspawn`);
* the chapter VMTR atlas and its `.pages` file;
* warnings when the `.entitysource` basename does not match the package, or the
  atlas/pages are missing.

`inner_recesses` is one package used by chapters 4 ("The Patient") and 5
("Inner Recesses").  It is exported **once**: `--chapter 4` and `--chapter 5`
resolve to the same package and output folder, and the manifest/report record
both numbers and titles.

The discovery table is cached at `dump/chapters/_discovery.json`.  A package is
rescanned only when its size/mtime or the exe hash changes.

## Build check

The page decoder in `tew_page_emu.py` emulates `EvilWithin.exe` at fixed RVAs,
so it is build-specific.  `export_chapter.py` hashes the exe before starting:

| sha256 | size | meaning |
|---|---:|---|
| `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db` | 39,395,328 | known retail PC build |

The two local installs (`<stock install>` and
`<live install>`) have the same hash.  An unknown hash does not
stop the export: textures are skipped, the report says so, and everything else
(entities, placements, materials, glTF, validation) runs.  To support a new
build, add its hash to `KNOWN_BUILDS` after re-verifying the decoder RVAs.

## Steps

| step | reads | writes |
|---|---|---|
| `entities` | chapter package | `entities.json`, `entity_stats.json` |
| `placements` | package, entities JSON | `placements.json`, `materials_raw.json`, `cache/` |
| `mesh_cache` | placements, cache | `cache/manifest.json` |
| `materials` | `materials_raw.json`, chapter + common VMTR | `materials.json` |
| `textures` | `materials.json`, `.pages`, exe | `textures/*.png`, `textures/manifest.jsonl` |
| `emission` | `materials.json`, package, global `.bimage` index | `textures/<material>_e.png`, `textures/emission.json` |
| `lights` | package, `entities.json` | `lights.json`, `lights_stats.json` |
| `gltf` | placements, cache, materials, textures, emission, lights | `gltf/<package>.glb` (URI textures) |
| `validate` | glb, placements, cache | `logs/validate.log`, `validation.json` |
| `flythrough` | glb, materials, textures | `gltf/<package>_web.glb`, `flythrough.json` (optional route; needs `--route-waypoints` + `--route-bounds` + `--route-floor-z`; the embedded `_embed.glb` is an intermediate and is removed after slimming) |
| `collision` | package | `collision/<package>_world.obj` (+ manifest/raw) |

The entity decode happens once: `build_placements.py` accepts
`--entities-json`/`--entity-stats-json` so the placement step reuses the rows
written by the `entities` step instead of decoding the table twice.

## Cache

Each manifest step records:

* `inputs`: file size + mtime for JSON/VMTR inputs, the exe and the step's
  scripts; the package is identified by a **content key** (size + sha256 of the
  header and directory/entry table, no path or mtime); plus option values that
  change the output (`--textures` mip, `--split-by-layer`);
* `outputs`: file size + mtime, or count/bytes/latest mtime for a tree;
* `counts`: the numbers shown in the report.

A step is skipped when its recorded inputs and outputs still match the files on
disk.  `placements` additionally checks that every referenced mesh is present
in `cache/`; `mesh_cache` fails with a clear message if the cache is
incomplete.  `--force` bypasses all of it.

Steps also carry their own version: `STEP_VERSIONS` in `export_chapter.py` is
added to the inputs as `{"step_version": n}` when n > 1 (version 1 is omitted
so adding the table did not invalidate existing steps).  The global
`TOOL_VERSION` only changes the chapter status text; it never invalidates a
step by itself.  The JSON hand-offs (`placements.json`,
`materials_raw.json`, `materials.json`, `placement_stats.json`) are written
only when their content changes, so a placements re-run whose transforms did
not change leaves `materials` and `textures` cached.

The `emission` step writes one file per emissive material (plus
`emission.json`) rather than a whole-tree output, and the `textures` step's
tree signature excludes `_e.png`, so adding/re-running emissive textures does
not invalidate the VMTR texture step.  The global `.bimage` index is rebuilt
when any package's size/mtime changes and is part of the emission inputs; the
signature of every package actually borrowed from is added as well.
`--light-scale` is part of the glTF inputs, `--screen-emissive` part of the
emission/glTF inputs.

The package content key is what makes a copied or re-verified install stay
cached: `<live install>` has the same key as
`<stock install>` for chapter 6, so `--list` reports it as
“up to date”.  The source path is still recorded in `chapter.package_key.path`
for information, but it is not part of the cache comparison.

## Placeholder materials

"Placeholder" = a material used in the glb with no `baseColorTexture` (the
exporter writes its `placeholder_rgb`).  Grouping the 515 across the 14
packages by cause:

| cause | count | example |
|---|---:|---|
| glass/transmap | 379 | `materials/glass/sd_glass_00_ng`, blood/leak cards |
| decl texture missing | 84 | `vi_interior_atlas_env_ng` (decl names a texture that is not in the package) |
| decal | 34 | `tt_grass_dirt_01___tt_ground_mud_00__a_ng` blend cards |
| sky/dome | 18 | `kt_hdrovercast_00_ng`, the `hdrdome_*` materials |

The glass/transmap group is now decoded.  `transmap_tex.py` (run by the
`textures` step) reads the decl's `transmap`/`transmissionmap` `.bimage`
(BC1/BC3, mip matched to `--textures`), writes `<material>_d.png` next to the
VMTR textures and lists it in `textures/transmap.json`.  It is used **only**
when the material has no VMTR rect and no `diffusemap`; a material that names a
diffuse map is left to the VMTR/placeholder path (and a stale transmap PNG from
an older run is removed).  The glTF then uses it as `baseColorTexture`: glass
gets `alphaMode: BLEND` with the transmap's own alpha, blood/leak cards get
`alphaMode: MASK` (cutoff 0.5), so they are no longer flat rectangles.

| chapter | before | after | | chapter | before | after |
|---|---:|---:|---|---|---:|---:|
| 1 | 72 | 14 | | 8 | 12 | 4 |
| 2 | 53 | 24 | | 9 | 41 | 7 |
| 3 | 51 | 24 | | 10 | 26 | 5 |
| 4/5 | 51 | 17 | | 11 | 30 | 12 |
| 6 | 51 | 14 | | 12 | 24 | 11 |
| 7 | 10 | 1 | | 13 | 25 | 9 |
| | | | | 14 | 19 | 9 |
| | | | | 15 | 50 | 9 |
| **all** | **515** | **160** | | | | |

The remaining 160: 84 "decl texture missing" (the decl's `diffusemap` is not
shipped as a `.bimage` and has no VMTR rect), 34 decal blend materials (their
colour is a blend of two ground textures and needs both), 18 sky/dome
(`hdrdome` materials have no rect), and 24 glass/transmap without a usable
source — `kk_glass_1_ng` has no decl at all, and the `jf_neon_00_*` materials
declare a diffuse map, so their transmap is no longer used as base colour.

A scan of every base-colour texture in the 14 glbs (`dump/stage7/
check_basecolor_textures.py`, 9,587 unique images) finds **0** with zero alpha
and **0** transmap textures used by a material that has a VMTR/diffuse.  The
16 all-black base-colour textures are authored black materials
(`materials/etc/shadowonly_ng`, `mo_blackroom00_ng`, `ye_black_00_ng`) with a
real VMTR rect; they are supposed to be black.

## Emissive materials

TEW material decls have no `emissive*` key.  Emission is a second additive
draw stage, so `emission` (stage 8b) writes `<material>_e.png` and the glTF
sets `emissiveTexture`/`emissiveFactor`:

| source | rule | texture |
|---|---|---|
| add | `addprogram basicadd` | `transmap` (`*_add`, standalone `.bimage`) |
| i-map | `materialmap *_i_ng` on a light/sign name (not characters) | the `_i` `.bimage` |
| screen | `blendprogram lppbinkpassblend*` | the diffuse `_d.png` × 0.35 (`--screen-emissive`) |

`environmentadd` is the additive environment/reflection pass (lamp glass) and
`basicfilter` is its multiplicative/filter variant; neither is treated as
emission.  `lppsky` and probe areas are excluded.  `emissiveFactor` is the
decl `color` RGB, normalised with `KHR_materials_emissive_strength` when >1;
the raw decl values stay in `material.extras.emission`.

All 14 packages: **326 emissive materials** (295 add, 23 i-map, 8 screen).
Glow textures are resolved through `pkg_textures.py`'s global index of all
`.bimage` names in the 29 `base/*.tangoresource` packages
(`dump/textures/_index/global_bimages.json`).  A texture that only exists in
another package is borrowed and that package's signature is added to the
emission step's cache key; in the 14 main chapters every glow texture is
shipped locally, so there are no borrowings.  Two textures are absent from the
install: `or_searchlight_00_i_ng` (the decl has `envovjecta`) and
`sd_light_06_add_ng`; those materials stay non-emissive and are listed in
`emission.json`.

## Map lights

`lights` (`pkg_lights.py`) decodes `idLight` from the chapter package's own
entity table, so no save is needed.  On chapter 6 it matches the save-derived
decode for 167/203 records; the other 36 differ only where the save bytes were
damaged, and the package also holds lights the save had not loaded.

| class | count | exported |
|---|---:|---|
| `idLight` | 5,764 | point / spot / directional |
| `idProp_MoveableLight` | 117 | point from the entitydef `lightInfo`, parented to the prop node |
| `idLightProbeArea` | 457 | not a light; `light_probes.py` |
| `idLightning` | 17 | effect, skipped |
| `idTarget_LightParamChanger` | 288 | logic, skipped |
| `idTarget_LightControl` | 1 | logic, skipped |

Conversion (`tew_lights.py`): `intensity = max(lightColor) × 20` (candela for
point/spot, lux for directional; `--light-scale` overrides it and is in the
glTF cache key); `range = max(lightRadius) / 128 m` (the scalar range the glTF
extension allows; the full ellipsoid stays in `extras.lightRadius_local`); spot
outer `atan2(max(|right|,|up|), |target|)` clamped to 2–80°, inner =
outer − `penumbraAngle`.

Lights are placed at their **light centre**: node translation =
`(origin_render + axis.T @ lightCenter) / 128`, mapped to Y-up.  The entity
origin is the fixture mount (often on a wall or above the ceiling), while
`lightCenter` is where the lamp actually is; e.g. `fileroom_vr00_light_point_8`
moves from y=2.10 (above the ceiling) to y=0.73 (at the hanging lamp).
`--no-light-center` restores the old origin-only placement.  Raw `lightColor`,
`lightRadius`, `lightCenter`, `falloffExp`, `noShadows`, `startOff`, `def`,
`lightMaterial` and the parent prop are kept in the node's `extras`;
`extras.light_center_applied` records whether the offset was used.

Falloff: glTF punctual has no decay, so `extras.decay` carries `falloffExp`
clamped to 0.5–4 (the raw value stays in `extras.falloffExp` and
`decay_clamped` marks a clamp).  Both viewers set `light.decay` from it via
`map_lights.js`; chapter glbs that predate the field fall back to
`falloffExp`, so no chapter needs re-exporting just for the decay.

## Ceiling discs / near-surface hotspots

A point light a few centimetres below a ceiling used to draw a hard round
bright patch on it.  Three.js attenuates with `1 / max(d^decay, 0.01)`, so
inside 10 cm the patch is a flat, clamped plateau, and the default decay 2
peaks far higher than the game's falloff.  The fix is in three layers:

1. the light centre is applied (see above), which already lifts most lights
   out of the plaster;
2. `decay` comes from `falloffExp` instead of the fixed 2, so the fill lamps
   (falloff 1 and below) spread out and peak much lower;
3. `map_lights.js` (toggle **Clamp**, default on) clamps any *visible* point
   light that is still closer than `nearClamp` (0.25 units) to **static
   architecture** (room shells and `func_static` brushes by node name, plus
   plaster / ceiling / brick / tile / concrete / paint / floor materials) and
   pushes it along the surface normal to that clearance.  Lamp and fixture
   meshes, fans, furniture, the prop a light is parented to, glass and
   instanced vegetation are never tested.  The offset is recorded in
   `light.userData.nearClamped`, the number of moves in `__lights.clamped`, the
   largest move in `__lights.clampMax` (also logged to the console).
4. `index.html` used to make **borrowed** lights for lamp models without a
   light of their own.  On a glb with KHR lights that is switched off (the
   fileroom glb had six borrowers, each next to a genuine light); borrowing
   remains only as a fallback for a glb with no lights, and the old "drop
   borrowed lights under a ceiling" rule is gone.

Spots keep their cone and are not moved.  The viewers do not draw any
PointLightHelper, marker, sprite, flare or glow billboard at light positions.

Node groups: `lights` → `lights_on` / `lights_off`.  `lights_off` holds:

* real `startOff` lights;
* zero-colour lights (110), exported off rather than dropped.  No zero-colour
  light name appears in any `idTarget_LightParamChanger`/`LightControl`
  record, so no changer target colour could be attached;
* large fill lights whose raw radius is > 8,000 render units (98).  The
  `light_records.py` threshold is `0 < axis < 8000`; values of
  8,837–119,360 render (69–933 m, median 22,322 render = 174 m) are accepted
  as large fill lights and parked off.  Negative/tiny/>200,000 values are
  damaged and dropped (79 raw outliers + 17 with no radius).

Total: **5,758 lights added**, **208 off** (110 zero + 98 large fill), **123
invalid**.  The remaining 123: 96 radius implausible, 12 colour implausible,
15 colour unreadable.  The viewer never enables `lights_off`.

## Probe-area labels

`light_probes.py` `associate()` now labels each batch with the volume mesh of
the **entity** it belongs to and keeps the real file name in `mesh_file`: the
shipped file `..._probearea_N` holds the volume of entity
`..._probearea_(N+1)`, so the old `mesh` label was one lower than the entity.
`load_volumes()` also accepts the `records.json` schema
(`class: idLightProbeArea`) in addition to `type: probe_area`.

Proven on chapter 6: 23 batches / 1,853 probes, 16 labels corrected (e.g.
batch 1: entity `fort_light_lightprobe_probearea_2`, file
`..._probearea_1`, label now `..._probearea_2`), 3 batches without a supplied
volume (`probearea_1` and two market ones).  `probes.json` carries `mesh` and
`mesh_file`.

## World collision and AAS (what a full export needs)

`--collision` today runs `export_map_obj.py` over `world.dcm` and writes one
OBJ per Havok shape.  To become a full export it needs: coverage of the shape
types actually used (box/capsule/sphere/convex/poly soup), compound-body
transforms, the Havok filter/layer bits split into walkable vs blocking
(player/monster/camera clip), and a glTF node group (or `extras`) so collision
can be toggled like the `foliage` group.  It should also key each shape to the
visual placement where possible instead of writing a flat soup.

The AAS navmesh (`aas_monster48/<map>.aas_monster48`) is shipped but unused.
A navmesh export would need: the id Tech 4 AAS header/areas/portals parse
(areas, portals, reachability), the area bounding boxes and heights in local
units (the file is in render units like the entity table), then either a glTF
navmesh group (per-area quads + portal links) or a routing graph; with that,
`route_planner.py` could path over the graph instead of the current
room-scale waypoints/bounds/floor inputs.

## Vegetation, entitydef scale and instancing

`tngVegetationEntity` is not a render class, but its records name a real
model, so `placements` exports them separately:

* model from the entity def (`environment/plant_grass/sd_sunflower` →
  `bg/bg0516.md6`), transforms inline in each record (`origin_render`, `axis`),
  and the uniform/per-axis `renderModelInfo.scale` from
  `generated/decls/entitydef/<def>.decl`;
* only `the_cruelest_intentions` has them: 10,980 records of one 276-vertex,
  237-triangle sunflower, median spacing 0.60 m;
* `tew_gltf_export.py` writes them with `EXT_mesh_gpu_instancing` as one node
  per mesh under a `foliage` parent node (TRANSLATION/ROTATION/SCALE
  accessors), so 10,980 plants cost 0.42 MB of buffers and one draw call.
  `--no-instancing` writes them as ordinary matrix nodes instead (chapter 9:
  15,932 nodes, 51.8 MB versus 4,954 nodes, 47.4 MB).
* the mesh is written unskinned at its bind pose — only POSITION/NORMAL/
  TEXCOORD_0, no `skins`/`JOINTS_0`/`WEIGHTS_0` — so instancing is safe in
  engines that do not support skinned instancing.  `validate_glb.py` asserts
  this.

The entitydef scale is baked into the axis for **every** placement (row `i`
of the 3x3 axis multiplied by `scale[i]`), not only vegetation.  Across the 14
packages 11,241 records have a non-unit def scale, 11,115 of them placed:
10,980 vegetation (1.8x) and 19 sky domes (10x), plus smaller groups of
authored `renderModelInfo.scale` values (pickup notes 2x, upgrade items
0.7-1.5x, trap parts 1.25x, bus cars 2x / break cars 1.2x, a few key items
0.5x, animals 1.25x skipped).  Only the `scale` inside `renderModelInfo` is
read: the physics `inertiaScale` (IV stands 2, haystacks 5) is not a render
scale.  An earlier whole-decl search matched it, and also hid real render
scales that followed an `inertiaScale = 1`.  `scripts/check_scale_lookup.py`
re-runs only this lookup and prints before/after counts per chapter.
The domes are the visible effect: a 170 m dome only encloses the level at 10x.

Ceiling fans: `tngFuncKeyframed` records are normally dropped as non-render
classes; those whose name or model matches `ceilingfan` are placed (3 per
chapter in 12 chapters; an_emergency_call and the_ride have none).  The node
keeps the entity name (`fileroom_ceilingfan_00`, `_1`, `_2`).

`placement_stats.json` stores the counts under `vegetation` and
`entitydef_scale`; the manifest/report show `vegetation_placements` and
`entitydef_scaled_placements`.

## Diagnostics

`placement_stats.json` (and `manifest.steps.placements.placement_stats`) splits
every entity record into exactly one reason:

| reason | meaning |
|---|---|
| `placed` | became a placement |
| `non_render_class` | class is not a render class (`idInfo`, `idLight`, `idSound`, triggers, targets, particles, volumes, NPCs, …) |
| `no_model` | the record has no model strings |
| `unresolved_model` | it names a visual model that did not resolve; the paths are listed in `unresolved_model_paths` |
| `duplicate` | same mesh, position and rotation as an earlier row |
| `other` | name/layer filter (`sroomitm`, `common`, faveroom) or only non-visual models (`*_shadow`, `col_*`, clips) |

The step also stores the top non-render classes, the no-model classes and the
`other` name prefixes, so a low conversion rate can be explained without a
second pass.

`manifest.material_quality` (and `steps.gltf.material_quality`) records:

* `materials_json` — candidates in `materials.json`;
* `used_in_gltf` / `textured` — materials actually written, and how many got a
  base-colour texture from a VMTR rect;
* `placeholder` — used materials with no base-colour texture (the exporter
  writes the `placeholder_rgb` colour);
* `heuristic` — used materials with no VMTR rect (they go through the
  name/decl heuristics, including the glass tint);
* `neither_vmtr` — all candidates with no VMTR rect (includes unused ones);
* `glass_heuristic` — subset with the `*glass*` alpha heuristic.

## Material quality

| chapter | candidates | used | textured | placeholder | heuristic | neither VMTR | glass |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 `an_emergency_call` | 928 | 908 | 836 | 72 | 72 | 90 | 5 |
| 6 `losing_grip_on_ourselves` | 901 | 877 | 826 | 51 | 51 | 73 | 8 |
| 8 `a_planted_seed_will_grow` | 437 | 417 | 405 | 12 | 12 | 30 | 4 |

A cached re-run of an exported chapter prints `[n/9] <step> cached` and takes
about two seconds (chapter 6 measured 2.1 s).  Changing only `--textures`
re-runs the textures, glTF and validation steps; entities, placements, the mesh
cache and materials stay cached (verified chapter 8: half -> off -> half;
2.4 s and 4.2 s, with only textures/glTF/validate active).

## Output and report

Default output: `dump/chapters/ (not in this repo)<package>/`.  `--out` overrides
it.  The folder holds `manifest.json`, `report.md`, the intermediate JSON,
`cache/`, `textures/`, `gltf/`, `logs/`, and optional `collision/`.

`report.md` lists the build, chapter, steps with timings/counts, warnings, the
output files, and the exact command to reproduce the run.

## Failure behaviour

A non-zero subprocess or an exception marks that step `failed`, writes the
manifest and report with the error and the log tail, and exits 2.  Earlier
steps' outputs remain usable.  Logs are always kept in `<out>/logs/<step>.log`.

## Validated runs (2026-11-15)

All 14 main-game packages were exported at mip 1 from the retail install; the
10 new ones in one batch invocation:

```powershell
python export_chapter.py --game "<stock install>" --all `
    --skip-uptodate --textures half
```

`--all` walks every present package in chapter order, `--skip-uptodate` leaves
the already-finished chapters untouched, and a failure in one chapter does not
stop the rest (the batch prints `done / failed / cancelled` and returns 1 if
anything failed). `--chapter` also accepts repeats or commas, and in a batch
`--out` is the root so each chapter writes `<out>/<package>`. The batch took
1,609 s for 10 chapters; 0 failed.

| chapter | records | placed | unlimited* | heuristic / placeholder | glTF | folder | time | validate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 `an_emergency_call` | 12,243 | 9,972 (81.5%) | 11 (3) | 72 / 72 | 86.4 MB | 1.77 GB | 22.9 s | OK |
| 2 `remnants` | 8,138 | 5,425 (66.7%) | 2 (1) | 53 / 53 | 46.6 MB | 1.19 GB | 152.2 s | OK |
| 3 `claws_of_the_horde` | 5,431 | 2,619 (48.2%) | 1 (1) | 51 / 51 | 41.8 MB | 1.14 GB | 168.4 s | OK |
| 4/5 `inner_recesses` | 13,908 | 7,471 (53.7%) | 22 (4) | 51 / 51 | 66.4 MB | 1.60 GB | 234.4 s | OK |
| 6 `losing_grip_on_ourselves` | 12,479 | 6,287 (50.4%) | 0 (0) | 51 / 51 | 76.9 MB | 1.68 GB | 22.3 s | OK |
| 7 `the_keeper` | 8,127 | 4,101 (50.5%) | 0 (0) | 10 / 10 | 52.9 MB | 0.95 GB | 133.1 s | OK |
| 8 `a_planted_seed_will_grow` | 5,186 | 2,661 (51.3%) | 0 (0) | 12 / 12 | 30.1 MB | 0.99 GB | 9.0 s | OK |
| 9 `the_cruelest_intentions` | 21,142 | 5,026 + 10,980 foliage (75.7%) | 1 (1) | 41 / 41 | 47.4 MB | 1.34 GB | 184.2 s | OK |
| 10 `the_craftsmans_tools` | 8,578 | 4,627 (53.9%) | 2 (2) | 26 / 26 | 50.7 MB | 1.08 GB | 151.6 s | OK |
| 11 `reunion` | 11,024 | 6,021 (54.6%) | 4 (1) | 30 / 30 | 50.1 MB | 1.11 GB | 159.8 s | OK |
| 12 `the_ride` | 6,584 | 5,074 (77.1%) | 0 (0) | 24 / 24 | 40.4 MB | 0.79 GB | 120.9 s | OK |
| 13 `casualties` | 10,434 | 7,219 (69.2%) | 2 (1) | 25 / 25 | 51.6 MB | 0.81 GB | 127.9 s | OK |
| 14 `ulterior_motives` | 8,878 | 5,170 (58.2%) | 0 (0) | 19 / 19 | 39.0 MB | 0.94 GB | 136.1 s | OK |
| 15 `an_evil_within` | 13,248 | 8,334 (62.9%) | 0 (0) | 50 / 50 | 80.3 MB | 1.42 GB | 189.7 s | OK |

\* unresolved model records, with the number of distinct paths in brackets.
Total: 145,400 records, 80,007 mesh placements plus 10,980 foliage instances
(62.6% of records), 45 unresolved records over 15 paths, 515
heuristic/placeholder materials, 760.3 MB of glTF, 16.8 GB of output.

Time is dominated by the first VMTR decode (110–210 s per new chapter); a
cached re-run is about 2 s. Chapters 1 and 8 also wrote a fly-through web glb
(+~50–100 s each, 407 MB and 212 MB), which is why their folders are larger
than their glTF.

Outlier: chapter 9 used to convert only 23.8% because 10,980 of its 21,142
records are `tngVegetationEntity` (grass/foliage instancing).  Since stage 8
they are exported as `EXT_mesh_gpu_instancing` (5,026 mesh placements + 10,980
instances = 75.7%); the remaining skips are particles, lights, targets and
reference maps.  Chapter 12 `the_ride` is the other end (77.1%) — only 1,202
non-render records.

Why the conversion rates differ (the rest are `non_render_class` — lights,
sounds, triggers, targets, particles, volumes, NPCs — plus duplicates and
name-filtered props):

| chapter | records | placed | non-render class | no model | unresolved model | duplicate | other |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 12,243 | 9,972 (81.5%) | 2,048 | 6 | 11 | 48 | 158 |
| 2 | 8,138 | 5,425 (66.7%) | 2,533 | 4 | 2 | 21 | 153 |
| 3 | 5,431 | 2,619 (48.2%) | 2,553 | 7 | 1 | 5 | 246 |
| 4/5 | 13,908 | 7,471 (53.7%) | 5,958 | 22 | 22 | 204 | 231 |
| 6 | 12,479 | 6,287 (50.4%) | 5,492 | 3 | 0 | 344 | 353 |
| 7 | 8,127 | 4,101 (50.5%) | 3,826 | 11 | 0 | 10 | 179 |
| 8 | 5,186 | 2,661 (51.3%) | 2,354 | 7 | 0 | 8 | 156 |
| 9 | 21,142 | 5,026 (23.8%) | 15,882 | 9 | 1 | 46 | 178 |
| 10 | 8,578 | 4,627 (53.9%) | 3,747 | 17 | 2 | 12 | 173 |
| 11 | 11,024 | 6,021 (54.6%) | 4,722 | 17 | 4 | 17 | 243 |
| 12 | 6,584 | 5,074 (77.1%) | 1,202 | 3 | 0 | 10 | 295 |
| 13 | 10,434 | 7,219 (69.2%) | 2,850 | 4 | 2 | 6 | 353 |
| 14 | 8,878 | 5,170 (58.2%) | 3,393 | 13 | 0 | 27 | 275 |
| 15 | 13,248 | 8,334 (62.9%) | 4,562 | 20 | 0 | 41 | 291 |

Chapter 9's 15,882 skips are 10,980 `tngVegetationEntity`, 590 particles, 492
lights, 397 `idTarget_Count`, 361 `idReferenceMap` and the usual targets,
sounds and triggers.

Unresolved model paths (records in brackets):

* ch1: `bg/test_phys_rope.md6` (7), `bg/bg0059.md6` (3), `zz/zz7002.md6` (1)
* ch2: `zz/zz7002.md6` (2)
* ch3: `models/zwei/characters/exp_liquid/exp_liquid_00.lwo` (1)
* ch4/5: `bg/bg0059.md6` (12), `bg/test_phys_rope.md6` (5),
  `models/zwei/characters/exp_liquid/exp_liquid_00.lwo` (3), `tr/tr0017b.md6` (2)
* ch9: `bg/bg0260.md6` (1)
* ch10: `em/em1002.md6` (1), `em/em1001.md6` (1)
* ch11: `bg/bg0059.md6` (4)
* ch13: `bg/bg0059.md6` (2)
* chapters 6, 7, 8, 12, 14, 15: none

The “other” rows are records with only non-visual models (`*_shadow`, `col_*`,
clips) plus `sroomitm`/`common` props that the placement filter drops by name.

## Unresolved and excluded models

The md6 resolver follows three paths before giving up: the exact
`generated/models/<path>.bmd6model`, the `_ng` variant of the same stem
(`bg/bg0059.md6` ships as `characters/bg/bg0059/model/bg0059_ng.bmd6model`),
and the `md6def` decl `generated/decls/md6def/<stem>.md6.decl`, whose `mesh`
line names the real file (`tr/tr0017b.md6` -> `.../tr0017/tr0017.md6mesh`).
That closed every unresolved path in the 14 main-game packages:

| before (records / paths) | model | outcome |
|---|---|---|
| 11 / 3 (ch1) | `bg/bg0059.md6`, `bg/test_phys_rope.md6`, `zz/zz7002.md6` | 4 placed (`_ng`), 7 excluded (test) |
| 2 / 1 (ch2) | `zz/zz7002.md6` | placed (`_ng`) |
| 1 / 1 (ch3) | `exp_liquid_00.lwo` | excluded (collision-only) |
| 22 / 4 (ch4/5) | `bg0059` 12, `test_phys_rope` 5, `exp_liquid` 3, `tr/tr0017b.md6` 2 | 14 placed, 8 excluded |
| 1 / 1 (ch9) | `bg/bg0260.md6` | placed (`_ng`, 840 KB model) |
| 2 / 2 (ch10) | `em/em1001.md6`, `em/em1002.md6` | excluded (character models) |
| 4 / 1 (ch11) | `bg/bg0059.md6` | placed (`_ng`) |
| 2 / 1 (ch13) | `bg/bg0059.md6` | placed (`_ng`) |

27 records now place, 18 are deliberately excluded.  Excluded records get the
reason `excluded` (not `unresolved`) and appear in
`placement_stats.excluded_models` and in `report.md`:

* `bg/test_phys_rope.md6` — a physics-rope test asset whose md6def points at
  `tr/tr0021`; it is not level geometry.
* `models/zwei/characters/exp_liquid/exp_liquid_00.lwo` — only a `.dcm`
  collision proxy ships, no visual mesh.
* `em/em1001.md6`, `em/em1002.md6` — rigged enemies (28 joints, ~960 tris,
  shared material `characters/em/em1000/model/texture/em1000_body_c_ng`).
  Map export skips character md6 by design; they belong to
  `tew_character_export` (`generated/nextgen/characters/**/*.bmd6model`).

Chapter 6's `placements.json` and `materials.json` are row-identical to the
stage-6 v2 outputs.  The glb has the same node/mesh/material/accessor counts;
its 19,824-byte difference is exactly the shorter `../textures/` URI compared
with the old `../textures/mip1_v2/` (2,478 images x 8 bytes).

## Cross-install status

The exe hash is the same for both local installs. The package key is content
based — size plus a sha256 of the header and the directory/entry table, no
path or mtime — so outputs made from `<stock install>` are
reported `up to date` by `--list --game <live install>` (and by
the GUI) for chapters 1, 6 and 8. The source path is recorded in
`chapter.package_key.path` for information only.

## Fly-through cleanup

`--flythrough` writes `<out>/gltf/<package>_embed.glb`, runs `slim_glb.py` into
`<package>_web.glb.tmp`, replaces `_web.glb` with `os.replace` (atomic), and
only then unlinks the exact intermediate path it wrote
(`self.gltf_dir / (self.package + "_embed.glb")`; never a glob). If the slim
fails or writes nothing, the exception propagates before the unlink and the
intermediate is left in place for inspection — the web glb from a previous run
is not touched. Verified with `dump/stage7/check_flythrough_cleanup.py`, which
simulates both branches.

## Fly-through viewer (bloom + map lights)

`flythrough/chapter.html` now uses three.js's own `EffectComposer`,
`UnrealBloomPass` and `OutputPass` from `flythrough/lib/addons/` (already
shipped locally, nothing downloaded):

* **map lights** (default on) - only the nearest **N** KHR lights to the camera
  are made visible, where N is the `cap` box (default **16**, 0-256).  Lights
  in `lights_off`, i.e. `extras.startOff`/`extras.off`, are never enabled.
  The full set is 140-696 lights; three.js cannot compile a shader with all of
  them (the scene renders black), so the cap is also what makes the chapter
  view usable.
* **bloom** (default on) - `UnrealBloomPass` strength 0.55, radius 0.45,
  threshold 0.85.  Off falls back to a plain `renderer.render`.
* **fill** - the viewer's own hemisphere/sun lights; separate from the map
  lights.
* The HUD shows `fps · visible map lights (cap N) · bloom`.  The page exposes
  `__setCap(n)`, `__setMapLights(bool)`, `__setBloom(bool)`, `__setFill(bool)`,
  `__setExposure(v)`, `__bench(n)` (renders n frames and calls `gl.finish`) and
  the existing `__view`/`__snap`.

The original fileroom page (`flythrough/index.html`) imports the same
`map_lights.js` controller (nearest-camera cap, `lights_off` never enabled) and
adds Bloom / Map lights / Cap controls; it keeps its own bloom/grade look
pipeline.  `flythrough/fileroom.glb` was regenerated with 6 emissive materials
and 30 KHR lights; `fileroom.prev2.glb` is the previous file.

Measured at 1200x800, cap 16, chapter 1's asylum hall: **75 fps** with bloom,
**83 fps** with bloom off, **92 fps** with map lights off; chapter 11's street
view is **73 fps** with bloom.  The browser reports much lower RAF numbers when
the tab is backgrounded, so the `__bench` figures are the stable ones.

## Renders

The validation renders in `dump/stage7/` use `flythrough/chapter.html` (the
chapter viewer) served locally, with the shared sky dome hidden and the camera
framed on the densest 40-unit cluster of placed instances — a full-scene box is
useless because every chapter carries a large `hdrdome_*` mesh that spans ~800
x 1000 units and hides the level from above.

| file | view |
|---|---|
| `ch1_emergency_call_start.jpg` / `_top.jpg` | chapter 1, player start / overhead |
| `ch8_planted_seed_start.jpg` / `_top.jpg` | chapter 8, cave start / overhead |
| `top_claws_of_the_horde.png` | chapter 3 |
| `top_inner_recesses.png` | chapters 4/5 |
| `top_the_keeper.png` | chapter 7 |
| `top_the_cruelest_intentions.png` | chapter 9 |
| `top_the_craftsmans_tools.png` | chapter 10 |
| `top_reunion.png` | chapter 11 |
| `top_the_ride.png` | chapter 12 |
| `top_casualties.png` | chapter 13 |
| `top_ulterior_motives.png` | chapter 14 |
| `top_an_evil_within.png` | chapter 15 |
| `stage8b/part3_bulb_before.png` / `_after.png` | chapter 1 asylum hall, map lights/emissive/bloom off vs on |
| `stage8b/part3_neon_before.png` / `_after.png` | chapter 1 HOTEL neon sign, off vs on |

The page exposes `__scene`, `__model`, `__THREE`, `__view` and `__snap` for
this workflow; `top_view_frames.json` holds the camera target/distance used
per chapter.  The stage-8b bulb pair lowers the viewer fill to 0.2 and uses
cap 8 (the lamp is 0.1 m from the wall); the neon pair is the default cap 16.
No bloom in the "before" shots.
