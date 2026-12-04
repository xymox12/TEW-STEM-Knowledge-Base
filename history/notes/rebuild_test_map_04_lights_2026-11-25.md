# Rebuild test: map lights, 2026-11-25 (comparer; re-verified 2026-11-26)

Role: comparer, not builder. Builder run: `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-25\`
(`BUILD_LOG.md`, `counts.json`, `lights/<package>.json` for all 14 packages). The builder
wrote every code file from the KB alone; no reference output was available to it.

## Reference (first run's export, reused here)

The reference was made by the first comparer run with:

```
python tew_map_export\scripts\export_chapter.py ^
  --game <OLD_GAME_ROOT> --all --textures off ^
  --out <WORK_DIR>/rebuild_test\map_04_lights_2026-11-25\reference
```

This comparison reused that export: `tew_map_export` was still at head `67dbea9` (2026-11-24)
with no tracked changes when checked on 2026-11-26, so no new export was made.

Run in `tew_texture_import\.venv` (Python 3.13.17; numpy 2.5.5, Pillow 13.0.0, unicorn,
pefile). 14 of 14 chapters, 0 failed, 0 cancelled, 311.6 s; logs in `reference_run.log`.
The reference is the `tew_map_export` head `67dbea9` (2026-11-24), with no tracked changes
at the time of the 2026-11-26 verification. Each chapter has `lights.json` (decoded rows),
`lights_stats.json` and `gltf/<package>.glb`. Node values were read from the glb; the decoded
rows were also passed through the exporter's own `tew_lights.convert_light` (in
`comparer/compare.py`) to obtain drop reasons and parked categories, and that conversion was
checked against the glb (all 5,681 idLights agree; the 117 moveable differ only by the
`add_lights` prop-frame transform). Float comparisons used abs tolerance 1e-5, with an absent
glTF rotation normalised to identity and the builder's `group` normalised to the reference
parent node.

## Verification pass (2026-11-26)

`comparer/compare.py` was re-run against the stored reference and reproduced the report:
totals 5,798 / 83 (71 radius + 12 colour), node diffs 117 translation + 118 matrix +
1 rotation, extras first-diff 1,422 `confidence` + 117 `noShadows` (1,539 lights).
`comparer/final_check.py` found 0 count differences between the builder's `counts.json` and
the reference, and confirmed the 19 centre-restored names from `fix_48/REPORT.md`.
`comparer/check_anydiff.py` checked *all* differing extras keys, not just the first: `confidence`
differs on 1,422 lights and `noShadows` on 117, with no overlap. The earlier one-line summaries
in `STATUS.md` and the `README.md` index ("`confidence` (1,539 lights)") therefore conflated the
1,539 lights with any difference with the `confidence` key; both were corrected in place with
`~~old~~ → new` markers. The duplicated "Origin of the 90 bytes..." sentence in guide step 9
was also removed. No rule statement changed in this pass.

## criteria

| area | criterion | result |
|---|---|---|
| exported, skipped (radius, colour), per package and total | exact | **PASS.** All 14 packages and totals: 5,798 = 5,681 idLight + 117 moveable; skipped 83 = 71 radius + 12 colour. Per-package values in `comparer/report.json` → `counts_rows`. |
| point, spot, directional, parked (a)(b)(c), moveable | exact | **PASS.** 5,033 / 749 / 16; parked 208 = 110 zero-colour (a) + 98 large fill (b) + 0 startOff-only (c); moveable 117. Ch9 482 = 413/66/3, 10 parked, 7 moveable. |
| names and parents | exact (482 in ch9) | **PASS.** 5,798 names and all parents (group nodes under `lights_on`/`lights_off`, prop node for moveable); ch9 482 of 482. No missing or extra names. |
| translation, rotation, matrix, colour, intensity, range, spot cones | within 1e-5 | **FAIL.** All idLight values pass, including the 19 centre-shifted lights. 117/117 moveable node translations are the world position instead of `inv(P)·world` (e.g. ch9 `st07_boogeyman_a_environment_moveable_light_kt_lamp_02m_1`: builder `[-736.057, 1.512, -807.432]`, reference `[0,0,0]`), so their matrices fail too. One rotation: `p01a_saveroom_light_point_3` (`claws_of_the_horde`) builder `[0,-1,0,0]`, reference `[1,0,0,0]` (antipodal `-Z -> +Z` case). Colour, intensity, range and cones: 0 differences. |
| extras: all 30 keys, values exact on every light; first differing key | exact | **FAIL.** 1,539 of 5,798 lights have a first differing key: `confidence` on 1,422, `noShadows` on 117 (all moveable: builder `false`, reference `true`). First differing example, ch1 `light_point_191`: builder `["radius implausible (12344,16698,6040): ignored", "radius > 8000 render accepted as a large fill light"]`, reference only the first note. Keys, set and definition==node equality: PASS. |
| lights moved by lightCenter | the 19 listed by the reference | **PASS.** All 5,681 idLight translations match, including the 19 centre-restored lights of `rebuild_test/fix_48/REPORT.md` (0.018 m group, up to 0.81 m for `light_inside_b_03`). |
| `+40` = the `_dmg` test applied to package data | detect 25 radius / 15 colour | No such difference: the builder ran with `damage_filter=False` and matched the 5,798 / 83 reference. |

## What was wrong, and where it was fixed

Each builder `GUESS`, `BLOCKER` and `CONFLICT` in `BUILD_LOG.md` was treated as a gap even
where the output passed. Corrections are in place with `~~old~~ → new` markers and
`[code]` / `[data]` evidence, following README.md conventions.

1. **BLOCKER — `block end does not line up with layer string (possible desync after a non-null ResourcePtr)`.** The builder could not implement the condition; reference has it on 1,312 exported lights (49 in ch9), builder on none, which also added the default `high:` note on 1,100 lights. Condition from `light_records.py` `_derive` l.305-309: no `_error`, no `mapcontrol` in the 40 bytes after the block end, block end more than 4 bytes before the slice end, slice shorter than 6,000 bytes. Filled in `formats/lights.md` s.8 pass 3 "confidence"; repeated condition pointer in `pipelines/map_export_rebuild.md` step 9 "Light extras".
2. **GUESS — other confidence-note conditions.** `centre offset unreadable, origin used` (`tew_lights.py` l.249) was absent from the KB and from the builder: reference has it on 13 lights (1 in ch9, `sun2`). Added to the same `confidence` bullet. The bullet also now states that `radius > 8000 render accepted as a large fill light` cannot fire on package exports (`pkg_lights.py` promotes the raw radius before conversion; builder emitted 98) and that `core fields damaged` names fields, not byte values, and does not fire with `damage_filter=False` (builder emitted 3 malformed notes).
3. **GUESS — parse-stopped drop path.** The KB defined the note but not what happens to the record. It keeps pre-error fields and falls through the ordinary colour/radius drops: ch9 16 rows, 4 radius and 12 colour. Added to `formats/lights.md` s.1b and s.8, and step 9 "Count-relevant rules".
4. **GUESS — remaining extras values.** `parent` null on idLights, `noSpecular` null on moveable, moveable `lightMaterial`/`light_node` from the lightInfo strings, and `def` falling back to `entity_def` were guessed. Added as an explicit value bullet in `formats/lights.md` s.8 pass 3 [code, `tew_lights.py` `_raw_extras`, `pkg_lights.py`].
5. **CONFLICT — moveable `noShadows`.** The KB said `not shadow` but also "`shadow` is true only for the string `true`; ch9: 7 of 7 true". The `NUM` regex does not capture a bare `true`, so the shipped `shadow = true;` leaves `shadow` false and `noShadows` true on all 117 moveable lights. Corrected in `formats/lights.md` s.8 pass 3, both restatements in `pipelines/map_export_rebuild.md` step 9 ("Moveable lights", "Light extras") and the trap line in `prompts/map_04_lights.md`; the confidence-note conditions are linked from that prompt too. The underlying tool behaviour is a bug, logged as `MAPF-OI-61` (open, low) in `registries/open_items.csv`; the tool was not modified.
6. **CONFLICT — VER-02.** `formats/lights.md` s.5 still said the registry row read `open - conflict`; the row is closed 2026-11-25 and the fresh reference counts 208 again. Corrected in place.
7. **CONFLICT — MG13 / `lightType` 1 = spot.** Already marked as an assumption in both files; no change.
8. **New finding from the comparison — antipodal rotation.** The KB said only "quaternion turns `-Z` onto it", which permits any 180° axis when the target is `+Z`. The reference `quat_from_minus_z` returns `[1,0,0,0]`. Added to `formats/lights.md` s.8 "Rotation" and step 9 "Orientation and cone".
9. **GUESS — entity-table `_resync`.** Already in `formats/entitysource.md` s.8 and step 5 as a safety path that never fired (ch9 21,142 rows, 0 undecoded). No gap. **GUESS — harness `columns`** is the builder's own output, not a KB fact. No gap.

Builder-side defects, not KB gaps: the 117 moveable world-frame translations (the prop-frame
rule is explicit in `lights.md` s.8 and step 9), the 98 spurious large-fill notes, and the
3 `core fields damaged: <byte values>` notes (the KB says field names). No other tool defect
was found; the single tool bug (`noShadows`) is `MAPF-OI-61` above.

## Follow-up

A second cold build is needed: the confidence-note condition, centre-offset note, `noShadows`
wording, parse-stopped path, extras values and antipodal quaternion were all gaps the builder
hit, and the fixes are untested until a builder uses them. Comparison scripts and the full
per-package report are in `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-25\comparer\`
(`compare.py`, `final_check.py`, `check_anydiff.py`, `report.json`).
