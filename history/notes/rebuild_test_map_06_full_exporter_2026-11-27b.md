# Rebuild test: map full exporter, end to end (chapter 9) — 2026-11-27b

Comparer note for the KB-only build in `<WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-27b\`
(prompt `prompts/map_06_full_exporter.md`; rules from `prompts/_comparer_brief.md`). Builder:
`BUILD_LOG.md`, `the_cruelest_intentions.glb`, `textures\`, per-step JSON, `counts.json`,
`validate.json`, `png_check.json`, `cache\steps.json`.

**Reference reused.** `tew_map_export` is still at `67dbea90a171590eb5e11c227ce0319427b1679b`
(`67dbea9`) and `git status --porcelain` lists only untracked `*.prev*` backups — no tracked
changes. As the prompt permits, the 2026-11-27 fresh `--textures half` reference at
`<WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-27\reference\` was reused; its cache check
(rerun skips every step) was already confirmed there and was not re-run. Same Python environment
as that reference (numpy 2.5.5, Pillow 13.0.0, unicorn 2.1.4, pefile 2024.8.26), so PNG bytes are
directly comparable; decoded RGBA pixels were compared as well. The comparer's self-contained
reader and scripts are in the run folder under `comparer\` (`compare.py`, `detail.py`,
`interpret.py`, `crosscheck.py`, `notes_check.py`, `report.json`).

## Pass criteria (guide "Chapter 9 acceptance", rows 1-19; prompt comparer table)

| area | result | evidence |
|---|---|---|
| counts (rows 1, 2, 8, 10, 11) | **PASS** | records 21,142; stage A 5,030 mesh + 10,980 foliage; stage B 4,956 used / 74 skipped; nodes 5,443; meshes 729; primitives 1,591; accessors 6,367; materials 764; images/textures 2,232; lights 482. All agree with the reused reference manifest and glb. |
| VT rects (guide row 11) | **PASS** | 723 distinct `(atlas,x,y,w,h)` in both glbs (one per VT material), `counts.json` 723. |
| node pairing, names, parents (rows 3, 5) | **PASS** | 5,443 of 5,443 paired by full parent path; 0 parent and 0 scale mismatches. |
| world matrices (row 4) | **FAIL** | 69 node matrices above 1e-5 (max element delta 1.9877), all light nodes whose reference has a `rotation` and the rebuild has no `rotation` key (e.g. `sun2`, `saveroom_base_light_point_fileroomdoor`). Builder writer (`tew_glb.py` l.347) drops the rotation computed by its light step. |
| vegetation (row 6) | **FAIL** | 10,980 instances, dT 0, dS 0, **dR 1.346**. Every quaternion was written `[w,x,y,z]` instead of glTF `[x,y,z,w]` (reference `[-0.508672,-0.487449,-0.484975,0.518118]`, rebuild `[0.518118,-0.508672,-0.487449,-0.484975]`). |
| meshes and primitives (row 7) | **FAIL** | 729 mesh pairs, 1,591 primitives, POSITION/TEXCOORD_0 exact, 0 index mismatches — but **all 1,591 NORMAL accessors differ** (max delta 2.0). Cause: `tew_mesh.read_vertices` reads `3*n` contiguous bytes from `off+20`, mixing each vertex's tangent/colour bytes and later vertices; the coded rule is bytes 20-22 of **each** 32-byte vertex. |
| materials (row 9) | **FAIL (3 records)** | 764 names equal. 3 glassdirt materials have `baseColorFactor [1,1,1,1]` against the reference's `[1,1,1,0.45]` (`kt_glassdirt_00_ng`, `sd_glassdirt_00_ng`, `jn_cityglass_00_ng`): the VT-textured pane keeps the glass heuristic factor; the `[1,1,1,1]` override needs a transmap. **734 fields** with explicit `emissiveFactor [0,0,0]` against an absent field, and 28 with specular/emissive texture indices swapped, are TOLERATED (both resolve to the same PNG basenames / glTF default `[0,0,0]`). |
| images (row 12) | **PASS** | 2,232/2,232 same URI basenames; all 2,232 decoded RGBA arrays identical (0 truncated, 0 PSNR cases). |
| normal and specular slots (row 13) | **PASS** | 723 / 723. |
| material extras (row 14) | **TOLERATED** | `emission.decl_color_rgb` now matches on all 30 emissions (24 null in both). Only `extras.specularTexture.index` differs on 28 materials because the builder registered emissive before specular; the named PNG is identical. |
| lights (rows 15-17) | **FAIL** | Counts exact (482 / 413 / 66 / 3; 472 on / 10 off (8 / 2) / 7 moveable). 69 missing node rotations (above); 8 zero-colour parked lights have intensity 20 against 0; 3 lights have a `spot` cone object where the reference has none (`sun2`, `sd_boogeyman_light_light_point_2`, `sroomflower_light_point_1` — only `type == "spot"` gets a cone). |
| light extras (row 18) | **FAIL** | 290 lights differ on 10 keys (definition + node): `lightMaterial` (273 lights, builder null vs reference `lights/...` name), `confidence` (20, wrong note order, 8 missing the zero/invalid-colour note, 4 spurious `block end...` notes), `lightColor` (8, builder `[1,1,1,1]` vs raw `[0,0,0,1]`), `lightRadius` / `lightRadius_local` (2: `light_point_548`, `light_point_554`, builder null vs raw large-fill vector). |
| validator and PNG check (row 19) | **PASS** | builder `validate.json` 0 errors, `png_check.json` 2,232/2,232; reference validate step OK. |
| tolerated (E-OI-16) | **PASS** | node order, mesh index order, mesh names, image URI prefix, extras key order, emissiveFactor default, spec/emissive index order. |
| cache | **PASS** | builder `summary.json` all nine steps `skipped` on rerun; BUILD_LOG reports that bumping `gltf` to 6 rebuilt only that step. |

Verdict: **FAIL** on rows 4, 6, 7, 9, 15-18; rows 14 and the representation-only differences are
TOLERATED. Every FAIL is a builder-side coding error against a rule that was either documented
or, for the four items below, ambiguous/silent in the KB. No tool bug was found and no open item
was added.

## Gaps found and where they were filled

1. **Normal per-vertex stride (builder error, KB sharpened).** The layout (bytes 20-22 of a
   32-byte vertex) was in `formats/models.md` s.1b/s.4a and guide step 6, but did not warn that a
   vectorised read must step 32 bytes per vertex. Added the warning and the 1,591-primitive
   evidence to models.md s.4a, guide step 6 and the map_03/map_06 prompts.
2. **Vegetation quaternion order (builder error, KB sharpened).** `map_export.md` s.4.5 said
   `ROTATION (VEC4, xyzw)`; the cyclic-shift failure is now stated with the worked pair in
   map_export.md s.4.5, guide step 10 and the map_06 prompt.
3. **Glass factor branches (KB ambiguity).** `decl_material.md` s.8d and `map_export.md` s.4.1
   listed both `[1,1,1,0.45]` (textured glass) and `[1,1,1,1]` (transmap glass with a base
   texture) without stating that the latter requires `extras.transmap`; guide step 8 read as if
   any base texture selected `[1,1,1,1]`. Clarified in all three plus the map_06 prompt.
4. **`emissiveFactor` absent on non-emissive materials (TOLERATED rule).** Not stated anywhere;
   added to decl_material.md s.8d (30 present / 734 absent in the ch9 reference) and the map_06
   prompt.
5. **Texture index order (builder error, TOLERATED result).** Guide step 8 already said base,
   normal, specular, emissive; the builder reversed the last two. Confirmed in map_export.md s.11
   and guide step 8 that both slots still resolve to the same PNG basenames.
6. **`lightMaterial` on idLights (KB silent on the source).** `lights.md` s.1 lists the
   ResourcePtr and s.8 lists the key, but did not say the idLight extras value is the decoded
   `light_material` name (`tew_lights._raw_extras` l.188). Added with the 273/482 ch9 count to
   lights.md s.8, guide step 9 and the map_04/map_06 prompts.
7. **`lightColor` extras on parked lights (KB implicit).** Added that the raw RGBA is kept even
   when glTF colour/intensity use the `[1,1,1]` placeholder (8 ch9 lights), in lights.md s.8,
   guide step 9 and the map_04/map_06 prompts.
8. **`confidence` note order and the zero-colour note (KB silent in the topic file).** The
   `startOff light has zero/invalid colour...` template existed only in the 2026-11-27 history
   note; the ordered `_derive`/`convert_light` append list was not in lights.md. Added the full
   order, the "fire before placeholder substitution" condition and the `sun2` example to
   lights.md s.8, guide step 9 and the map_04/map_06 prompts.
9. **Spot cone object only for spot lights (KB silent).** Directions/ranges were documented, but
   not that `directional` gets no `spot` object. Added to lights.md s.4/s.8, guide step 9 and the
   map_04/map_06 prompts.
10. **VMTR atlas stem (builder GUESS).** The bare-stem value in `extras.vmtr.atlas` was implicit in
    a worked example only. Added to decl_material.md s.8b, guide step 8 and the map_05/map_06
    prompts. Evidence: `build_materials.py` l.28-30/l.172; the builder's GUESS matched both glbs.
11. **Builder BLOCKERs (negative results, no rule change).** Two cross-chapter values remain
    unmatched: `inner_recesses` 7,486 vs 7,488 mesh (two extra `duplicate` skips) and the
    14-package split 5,032/750 vs 5,033/749 (one light's type byte). Chapter 9 is exact in both.
    Recorded as unexplained builder-side differences in `map_export.md` s.5.1 and s.4.3.
    The builder's other GUESS (md6def-by-basename fallback) was already closed in
    `entitysource.md` s.6 by the 2026-11-27 comparer, and its CONFLICT (parked category (c)) is
    answered by the data statement in lights.md s.8 and guide step 9 (208 = 110 + 98, (c) never
    fires alone in the shipped data).

All edits follow the README conventions: one home per fact (topic file), evidence tags with code
line or data, and corrections in place. `history\` was only added to, not edited.

## Registries

`registries/open_items.csv` is unchanged at 223 rows (36 high, 135 med, 52 low; 55 with a status
beginning "closed"): no tool bug was found, so README.md and STATUS.md row counts need no update.

## Worked values

Not added to the `map_06` acceptance table: the prompt conditions that addition on a passing
build, and this build fails six criteria. Candidates measured from the reused reference for the
next passing build: node `mansion_16_basementmb_staticdef_kk_mirror_04_2` matrix
`[1,0,0,0, 0,0,-1,0, 0,1,0,0, -738.89453125,-7.9296875,-856.796875,1]`; PNG
`characters__cp__cp0250__model__texture__cp0250_c_ng_n.png` 180x180 RGB, sha256
`cf3c589b7bf60fe68fc7f97b26c08c360c7b325c8f2f5d3114f3ce8256d5e3d6`; screen material
`materials/video/binkvideo_blend` base texture index 1827, emissive factor `[0.35,0.35,0.35]`,
VMTR `(the_cruelest_intentions, 23760, 8880, 240, 240)`; spot light
`saveroom_01_light_point_9` node rotation `[-0.6326485,-0.0107229,0,0.7743648]`, outer cone
0.849283, range 2.443148.

## Next step

Another cold build is needed: the normal stride, quaternion order, glass factor, `emissiveFactor`,
`lightMaterial`, raw `lightColor`, note order, spot-cone and atlas-stem rules were filled after
this build, and six criteria still FAIL. The next builder should use the corrected KB and should
not reuse this run's glb as a reference.
