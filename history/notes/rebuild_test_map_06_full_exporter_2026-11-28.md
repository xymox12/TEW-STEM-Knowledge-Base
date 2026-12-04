# Rebuild test: map full exporter, end to end (chapter 9) — 2026-11-28 (fix round)

Comparer note for the KB-only build in `<WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-28\`
(prompt `prompts/map_06_full_exporter.md`; rules from `prompts/_comparer_brief.md`). Builder:
`BUILD_LOG.md`, `the_cruelest_intentions.glb`, `textures\`, per-step JSON under `cache\`, `counts.json`,
`validate.json`, `png_check.json`, `summary.json`, `cache\state.json`. This note compares this run only;
the 2026-11-27 runs were not re-compared.

**Reference reused.** `tew_map_export` is still at `67dbea90a171590eb5e11c227ce0319427b1679b`
(`67dbea9`) and `git status --porcelain` lists only untracked `*.prev*` backups, so there are no tracked
changes. The 2026-11-27 fresh `--textures half` chapter-9 reference was reused from
`<WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-27\reference\` (`gltf\the_cruelest_intentions.glb`
49,539,952 B, `textures\`, `manifest.json`). Its cache check (a second run skipped every step) was already
confirmed on 2026-11-27 and was not re-run, as the prompt allows. The comparer ran in the same Python
environment as that reference (Python 3.13.17, numpy 2.5.5, Pillow 13.0.0, unicorn and pefile importable),
so PNG bytes could be compared directly as well as decoded pixels.

**What was built since the first 2026-11-28 comparison.** That comparison FAILED rows 12 and 18 (33 alpha
PNG and `startOff`/`off` on 10 parked lights). The builder re-read the corrected KB and rebuilt
`materials`, `textures`, `emission`, `lights`, `gltf` and `validate` through the step cache (`entities`
and `placements` were skipped); a following run skipped all eight steps. This note re-compares rows 12
and 18 against the reused reference and confirms the other rows are unchanged. The earlier `report.json`
was kept as `comparer\report_before_fixround.json`; the fresh report is `comparer\report.json`, made by
the same self-contained GLB reader (`comparer\glb.py`) and comparer (`comparer\compare.py`) as the first
pass. Those scripts had a stale nested reference path carried over from the first note; it was corrected
to the actual path above before this run. No tool code was changed.

## Pass criteria (guide "Chapter 9 acceptance", rows 1-19; prompt comparer table)

| area | result | evidence |
|---|---|---|
| counts (rows 1, 2, 8, 10, 11) | **PASS (unchanged)** | Every `counts.json` value equals the target: records 21,142; stage A 5,030 mesh + 10,980 foliage; stage B 4,956 used / 74 skipped; nodes 5,443; meshes 729; primitives 1,591; accessors 6,367; triangles 851,962; materials 764; images/textures 2,232; lights 482 (413 point / 66 spot / 3 directional); normal/specular 723/723; placeholders/heuristic/emissive 7/41/30; VT rects 723; vegetation 10,980 at 1.8; scaled nodes 31; parked 10 (8 zero-colour / 2 large fill); moveable 7; validator 0; PNG failures 0. Both glbs hold the same counts. |
| node pairing, names, parents (rows 3, 5) | **PASS (unchanged)** | 5,443 of 5,443 paired by full parent path; 0 parent and 0 scale mismatches. |
| world matrices (row 4) | **PASS (unchanged)** | 0 above 1e-5; max absolute element delta 1.0e-6. |
| vegetation (row 6) | **PASS (unchanged)** | 10,980 instances; dT 0, dR 2.38e-7, dS 1.19e-7; group extras equal. |
| meshes and primitives (row 7) | **PASS (unchanged)** | 729 pairs, 1,591 primitives; 0 index, 0 POSITION/TEXCOORD_0, 0 material-assignment and 0 primitive-count differences; NORMAL max delta 5.96e-8. Mesh names are exactly equal. |
| materials (row 9) | **PASS (unchanged)** | 764 names equal; 0 differences in factors, slots (resolved image basenames), alphaMode, doubleSided, emissive, `extensionsUsed` (set; only list order differs). No `emissiveFactor` or texture-index tolerance was needed. |
| images (row 12) | **PASS (fixed)** | 2,232 images in each glb and 2,232 decoded with 0 failures; **2,232 of 2,232 pixel-identical** (was 2,198 identical + 1 at 50.48 dB + 33 below 50 dB). The 30 BC1 PNG now write uint8 255/0 rather than the inverted boolean plane, and the 3 BC3 PNG (`kt_spiderweb_ng_d`, `sd_glass_00_ng_d`, `sd_glass_00c_ng_d`) use the `a0 > a1` sevenths branch. 2,169 files are byte-identical; the rest differ only in PNG encoding with identical decoded pixels. No 1-LSB tolerance was needed. |
| normal and specular slots (row 13) | **PASS (unchanged)** | 723 / 723 slots and 30 emissive textures in both. |
| material extras (row 14) | **PASS (unchanged)** | Same keys and values on all 764 materials; `emission.decl_color_rgb` matches on all 30 (24 null, 6 numeric). |
| lights (rows 15-17) | **PASS (unchanged)** | 482 / 413 / 66 / 3; 472 on / 10 off (8 zero-colour, 2 large fill) / 7 moveable; 0 definition or node translation/rotation/colour/intensity/range/cone/parent differences above 1e-5; 0 missing node rotations. The 66 `spot` objects differ only in decimal text (reference 6 dp), float32-identical, TOLERATED as before. |
| light extras (row 18) | **PASS (fixed)** | 30 keys per definition and node (`parent_prop` on the 7 moveable, so 31), **0 differing values** on all 482 lights (was 40 values on the 10 parked lights). `startOff` and `off` are now `true` on both copies of `labo_saveroom_light_after_00`, `light_point_548`, `light_point_554`, `p01c_saveroom_light_point_1` and `sroomtrstn_light_point_7/12/14/15/16/17`. |
| validator and PNG check (row 19) | **PASS (unchanged)** | Builder `validate.json`: 0 errors, max abs err 0.0 over 20 seeded placements; `png_check.json`: 2,232 checked, 0 failures; all 2,232 PNG load and decode. |
| tolerated (E-OI-16) | **PASS** | Node index order, glb mesh index order, image URI prefix, extras key order, `extensionsUsed` list order and spot-cone decimal text. Mesh names, PNG pixels and light extras now match exactly, so the image, mesh-name, emissiveFactor and texture-index tolerances are unused. |
| cache | **PASS (with the same weakness)** | `summary.json` records all eight steps `skipped` on the final rerun; BUILD_LOG reports bumping `textures` 4 → 5 rebuilt only that step. As in the first pass, `cache\state.json` still records `sig: null` for the five intermediate JSON outputs (entities, placements, materials, emission, lights) because their descriptors are resolved against the run root rather than `cache\`; deleting one would not invalidate its step. The rerun criterion itself passes. |

**Unlisted output difference (not one of rows 1-19), unchanged:** the reference `lights_on` and `lights_off`
nodes carry `{group: "lights", state: "on"|"off"}`; this build still writes only `{state: ...}`, so the
builder has 3 `group` extras against 5. The rule is already in `map_export.md` s.11, `lights.md` s.8,
guide step 12 and the map_04/map_06 prompts; the builder did not take that fix in this round, and no
acceptance row measures it.

Verdict: **PASS** on all criteria. Rows 12 and 18 are fixed; every other result is the same as in the
first 2026-11-28 comparison. No tool bug was found and no open item was added.

## Gaps found and where they were filled

1. **BC1/BC3 alpha bytes in `prompts/map_05_materials_textures.md` (KB silent; this comparer).** The home
   rule is `formats/bimage.md` s.11 and it is already in guide step 8 and the map_06 prompt, but the
   map_05 trap list had only the a0 <= a1 BC3 table and the BC1 565 expansion. Added a trap giving the
   uint8 0/255 BC1 alpha output (255 on indices 0-2 and 0 on index 3 in 3-colour mode; 255 everywhere in
   4-colour), the `a0 > a1` sevenths / `a0 <= a1` fifths branch, and the two 2026-11-28 failure counts.
   Evidence: reference and builder ch9 PNG compared in `comparer\report.json` (both rounds); `decode_bc1`
   l.127-128 and `decode_bc3` l.104-125. Searched the guide and all topic files named by its "Read with"
   lines: no other statement of either rule needed correction.
2. **`alphaCutoff` only on MASK, also in the map_05 prompt (KB implicit; 2026-11-28 builder GUESS).**
   `formats/decl_material.md` s.8d was already corrected in the first pass ("written only on a MASK
   material"; ch9 30 with 0.5, 734 OPAQUE/BLEND without); the map_05 trap list still only said "MASK,
   cutoff 0.5". Added the omission rule with a pointer to s.8d. No guide or other topic file restates it.

The first-pass gaps (`startOff` post-parking flag, BC1/BC3 alpha bytes, `decl_color_rgb` 24-vs-19,
`lights_on`/`lights_off` group, `probearea`, `_ng` pair, MD6 table cursor, vegetation double-YUP,
`alphaCutoff`, cache output path) were already in the KB before this build; this build confirms those it
implemented (`startOff`, alpha, `decl_color_rgb`, MD6, YUP, `alphaCutoff`). No new tool bug was found.

Builder GUESS/BLOCKER/CONFLICT audit of `BUILD_LOG.md`: the GUESSes (vectorised package prefilter,
resolver variant order, MD6 material table, vegetation translation, untested `light/parallel` note,
moveable prop matching) all have a home in the KB already; the transient `MemoryError` BLOCKER and the
one-block-per-record codec-scan DEVIATION are validation-method notes, not rules; the `build_materials`
return-type CONFLICT is internal to the assignment; and the stale 19-vs-24 `decl_color_rgb` CONFLICT is
already corrected in `decl_material.md` s.8e, guide step 11 and the prompt. No new KB text needed for
those.

`registries/open_items.csv` was not changed by this comparer: no tool bug was found, so no row was
added. A recount found **224 rows (36 high, 136 med, 52 low; 55 with a status beginning "closed")** —
the extra row is TEX-OI-52, added 2026-11-28 by the unrelated shader-binding RE, so the "223" quoted in
the first pass's note was already out of date. The row counts in README.md and STATUS.md were corrected
in place for that pre-existing row; this comparer added no open item.

## Worked values

Added four ch9 values to the acceptance table of `prompts/map_06_full_exporter.md`, all read from the
reused reference glb/`textures\` and re-checked in this run: the sky-dome node world matrix
(`st07_prop_season1_environment_sky_overcast_hdr_1_1`, scale 10), the screen material
`materials/video/binkvideo_blend` (texture names, factors and nine-key `emission`), the 60x60 RGB PNG
`models__envobjects__ktmodel__kt_glassdirt_00_ng_d.png` and its sha256, and the 10 parked lights'
`startOff`/`off` values plus the 30/31 key-count split.

## Next step

No further cold build is needed for `map_06`: every criterion now passes and the rules this build fixed
were already in the KB before the fix round. The map_05 prompt clarification above was not exercised by
this run (it builds materials and textures, but used the map_06 prompt), so a future `map_05` builder
would be the first to test it. The same reference may still be reused while `tew_map_export` remains at
`67dbea9` with no tracked changes.
