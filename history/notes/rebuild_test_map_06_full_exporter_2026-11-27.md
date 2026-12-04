# Rebuild test: map full exporter, end to end (chapter 9) — 2026-11-27

Comparer note for the KB-only build in `<WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-27\`
(prompt `prompts/map_06_full_exporter.md`; rules from `prompts/_comparer_brief.md`). Builder:
`BUILD_LOG.md`, outputs `the_cruelest_intentions.glb`, `textures\`, per-step JSON, `counts.json`,
`validate.json`, `png_check.json`, `cache\step_cache.json`. The comparer wrote a fresh reference
with the real tool:

```
python tew_map_export\scripts\export_chapter.py --game <OLD_GAME_ROOT> --chapter 9 --textures half --out <WORK_DIR>/rebuild_test\map_06_full_exporter_2026-11-27\reference
```

First run: 275.2 s, 11 steps, 21,142 records / 0 undecoded; `manifest.json` status `ok`. Second
run into the same folder: all 9 enabled steps `cached`, 4.3 s. Same Python environment as the
builder (numpy 2.5.5, Pillow 13.0.0, unicorn 2.1.4, pefile 2024.8.26), so PNG bytes are directly
comparable; decoded RGBA pixels were compared as well. Comparison scripts and the full evidence
are in the run folder under `comparer\` (`compare.py`, `detail.py`, `worked.py`, `report.json`).

## Pass criteria (guide "Chapter 9 acceptance", rows 1-19; prompt comparer table)

| area | result | evidence |
|---|---|---|
| counts (rows 1, 2, 8, 10, 11) | **PASS** | records 21,142; stage A 5,030 mesh + 10,980 foliage; stage B 4,956 used / 74 skipped; nodes 5,443; meshes 729; primitives 1,591; accessors 6,367; materials 764; images/textures 2,232; lights 482. Reference `manifest.json` `counts` and `steps.gltf.counts` agree on every one. |
| VT rects (guide row 11) | **PASS after KB correction** | 723 in reference glb (723 materials with `extras.vmtr`, 723 distinct `(atlas,x,y,w,h)`) and 723 in the builder's `counts.json`. The old acceptance value 696 was a pass-1 artifact (27 MD6 materials lost to E-OI-1); guide row 11, map_05 and map_06 corrected. |
| node pairing, names, parents (rows 3, 5) | **PASS** | 5,443 of 5,443 paired by full parent path; 0 parent and 0 scale mismatches. |
| world matrices (row 4) | **PASS** | 0 above 1e-5; max absolute element delta 1.0e-6. |
| vegetation (row 6) | **PASS** | 10,980 instances; dT 0, dR 5.96e-8, dS 1.19e-7; instance and parent extras equal. |
| meshes and primitives (row 7) | **FAIL** | 729 pairs, 1,591 primitives, 0 index mismatches on the matched pairs, POSITION/TEXCOORD_0 exact and NORMAL max 5.96e-8 — **except 5 meshes / 6 primitives** where the builder picked an `_l1` mesh instead of the reference's base mesh. First difference: `kn_iz_window_01_l1__4de9a0ab60c9.bmodel` (447 indices, POSITION delta 0.660156) against `kn_iz_window_01__0b3ade99ee4f.bmodel` (1,398 indices). Others: `throw_bottle_1`, `throw_bottle_2`, `ye_door_lock_01`, `ns_tree_fallen00`. |
| materials (row 9) | **FAIL** | 764 names equal; 20 records differ: 19 `extras.emission.decl_color_rgb` `[1,1,1]` against reference `null`; `models/envobjects/kakiuchi/kk_glass_1_ng` `baseColorFactor [0.6,0.75,0.8,1]` against reference `[0.78,0.86,0.9,0.22]` (glass placeholder takes the glass tint). |
| images (row 12) | **PASS** | 2,232/2,232 same URI basenames; all 2,232 decoded RGBA arrays identical (0 truncated, 0 PSNR cases). |
| normal and specular slots (row 13) | **PASS** | 723 / 723. |
| material extras (row 14) | **FAIL** | 1 differing key: `emission.decl_color_rgb` on 19 materials (builder `[1,1,1]`, reference `null`); all other extras keys equal on all 764. |
| lights (rows 15-17) | **PASS** | 482 / 413 / 66 / 3; 472 on / 10 off (8 / 2) / 7 moveable; 0 node definition/geometry/colour/intensity/range/cone/parent differences within 1e-5. |
| light extras (row 18) | **FAIL** | 17 lights differ, on 10 distinct definition/node keys: `confidence` (10 definitions + 10 nodes), `light_node` (7 + 7), `lightMaterial` (7 + 7), `targeted_by_changer` (3 + 3), `changer` (3 + 3). Key-by-key: 8 zero-colour lights miss the note `startOff light has zero/invalid colour; colour 1,1,1 and intensity 0`; 2 directional lights (`sun2`, `sd_boogeyman_light_light_point_2`) have the note order wrong (`parallel...` before `radius implausible...`, and `sun2` also misses `centre offset unreadable, origin used`); 7 moveable lights keep the decl's surrounding quotes in `light_node`/`lightMaterial`; 3 zero-colour lights are marked `targeted_by_changer: true` with a `changer` name where the reference has false/null (`sroomtrstn_light_point_14/15/17`; reference `zero_color_targeted_by_changer = 0`, all 8 false). |
| validator and PNG check (row 19) | **PASS** | builder `validate.json` 0 errors; `png_check` 2,232/2,232; reference validate step `OK, max placement error 0.0 over 20`. |
| tolerated (E-OI-16) | **PASS** | node index order, glb mesh index order, mesh names (hash), image URI prefix, extras key order; no 1-LSB differences in this run. |
| cache | **PASS** | builder rerun skipped all 9 steps (BUILD_LOG); reference rerun skipped all 9 enabled steps in 4.3 s. |

Verdict: **FAIL** on rows 7, 9, 14 and 18. Every difference is a builder-side coding error against a
rule that was documented or, in the cases below, ambiguous in the KB; no tool bug was found and
no open item was added.

## Gaps found and where they were filled

1. **VT rect count.** The acceptance value 696 was a pass-1 measurement, marked `(pass 1)` in
   guide row 11. The current exporter decodes 723 distinct rects, one per VT material
   (723 × 3 VT PNG + 34 transmap + 29 emission = 2,232 images). Fixed in guide row 11 and step 8,
   `prompts/map_05_materials_textures.md` ch9 row, `prompts/map_06_full_exporter.md` acceptance;
   the two historical statements in the guide's test-history table were labelled as pass-1 only.
   `history/` itself is untouched.
2. **Emission classifier (`emissive_tex.py` l.69-70).** `classify` reads `stageprogram` for the
   `lppsky`/`environmentadd` skips and `blendprogram` for the screen test (l.79); the ch9 screen
   material `materials/video/binkvideo_blend` gets its `lppbinkpassblend` from `blendprogram`.
   Added to the rule's home `pipelines/map_export.md` s.4.2 and restated in decl_material.md s.2,
   guide step 11, and prompts map_05 and map_06. The builder guessed this correctly and matched
   the reference (30 emissive, 1 screen).
3. **GUESS 1 — entry-table scan start.** Builder's vectorised scan started just before the string
   pool instead of directory byte 0. Code `tango_extract.py` `_find_entries` l.129 scans from byte
   0; the shortcut is outcome-equivalent on the 29 shipped packages (29/29, 460,029 resources, 0
   undecoded) but is not the coded rule. Recorded in guide step 1. **Matches in outcome, not in
   method.**
4. **GUESS 2 — `payload_peek` 8,192.** Builder removed an output cap of 8,192 and read at most
   8,192 *compressed* bytes. Code `pkg_entities._peek` l.82-89 is `decompress(raw[:8192], n)` with
   `n = 64`; the KB already said "8,192 compressed bytes" but did not contrast the output cap.
   Clarified in tangoresource.md s.8. **Matches the code and the KB.**
5. **GUESS 3 — md6def-by-basename fallback.** The coded fallback exists in
   `build_placements.resolve_md6` l.197-218; the builder omitted it. The fresh ch9 reference has
   `skipped_unresolved_model = 0` and all 10,980 vegetation models resolve via `extract_md6`, so
   the omission is outcome-equivalent for ch9 (MG7 already permits it). Recorded in
   entitysource.md s.6. **Matches the outcome, not the coded branch.**
6. **Model resolver double prefix (new gap found by comparison).** `models/A/B.lwo` must map to
   `generated/models/A/B.bmodel`; the builder built `generated/models/models/A/B.bmodel`, lost the
   exact-path tier and picked a lower-index `_l1` entry for 5 ch9 models. Worked example added to
   entitysource.md s.6 rule 1a, guide step 5 and the map_06 prompt. [code, `export_save_area_obj.py`
   `resolve_entry` l.133-143; data, `comparer\report.json`]
7. **`decl_color_rgb` vs factor (new gap).** `emissive_tex.color_rgb` returns null when the decl
   has no `color`; the `[1,1,1]` default is applied later to the emission factor. Clarified in
   decl_material.md s.8e, guide step 11, prompts map_05 and map_06.
8. **Changer slice and quoted lightInfo strings (new gaps).** `targeted_by_changer` uses
   `payload[o : min(next_row_offset, o+8000)]` over zero-colour lights only; `light_node` and
   `lightMaterial` store lightInfo `node`/`material` with quotes stripped. Clarified in lights.md
   s.8, guide step 9 and the map_06 prompt. The note list and order were already in lights.md s.8;
   the builder did not follow them (8 missing notes, 2 wrong orders).
9. **Glass placeholder factor (restatement).** A glass placeholder takes the glass tint
   `[0.78,0.86,0.9,0.22]` in the glb; added to map_export.md s.4.1 and the map_06 prompt (already
   in decl_material.md s.8c, guide step 8 and the map_05 prompt).

`registries/open_items.csv` is unchanged at 223 rows (36 high, 135 med, 52 low; 55 closed): no
tool bug was found, so README.md and STATUS.md row counts need no update.

## Worked values

Not added to the `map_06` acceptance table: the build does not pass all criteria, and the prompt
conditions that addition on a passing build. Candidate values measured from the fresh reference
are kept in `comparer\worked.py` / `comparer\report.json` for the next passing build: node
`mansion_16_basementmb_staticdef_kk_mirror_04_2` matrix `[1,0,0,0, 0,0,-1,0, 0,1,0,0,
-738.89453125,-7.9296875,-856.796875,1]`; PNG
`characters__cp__cp0250__model__texture__cp0250_c_ng_n.png` 180x180 RGB, sha256
`cf3c589b7bf60fe68fc7f97b26c08c360c7b325c8f2f5d3114f3ce8256d5e3d6` (builder bytes identical);
screen material `materials/video/binkvideo_blend` base texture index 1827, emissive factor
`[0.35,0.35,0.35]`, VMTR `(the_cruelest_intentions, 23760, 8880, 240, 240)`.

## Next step

Another cold build is needed: the VT count, emission-classifier, resolver, `decl_color_rgb`, changer
and quote rules were filled after this build, and four criteria still FAIL. The next builder should
use the corrected KB and the new reference in this run folder.
