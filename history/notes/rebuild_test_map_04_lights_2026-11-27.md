# Rebuild test: map lights, 2026-11-27 (comparer)

Role: comparer, not builder. Builder run: `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-27\`
(`BUILD_LOG.md`, `counts.json`, `lights/<package>.json` for all 14 packages, with
`tew_pkg.py`, `tew_entities.py`, `tew_lights.py`, `tew_convert.py`, `build.py` and
`verify.py` written from the KB alone). No earlier run was re-compared.

## Reference

The reference export was **reused**, not regenerated: `tew_map_export` is still at head
`67dbea90a171590eb5e11c227ce0319427b1679b` and `git status --porcelain` in
`tew_map_export` lists only untracked
`*.prev*` files (no tracked changes), both before and after the comparison. The reused
export is the 14-chapter `--textures off` run in
`<WORK_DIR>/rebuild_test\map_04_lights_2026-11-26\reference\` (14 of 14 chapters, each with
`lights.json`, `lights_stats.json` and `gltf/<package>.glb`).

Comparison: ran `comparer/compare.py` in the 2026-11-27 run folder with Python 3.13.17,
numpy 2.5.5. Node values come from the glb; the decoded rows were also passed through the
exporter's own `tew_lights.select_lights` and `tew_lights.convert_light` for drop reasons
and parked categories. Floats compared at absolute tolerance 1e-5; absent glTF rotation
normalised to identity, the builder's `group` normalised to the reference parent node.
The built-in `ch9_extras` frequency block was checked separately (not a criterion).
Full output: `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-27\comparer\report.json`.

## Criteria

| area | criterion | result |
|---|---|---|
| exported, skipped (radius, colour), per package and total | exact | **PASS.** 5,798 = 5,681 idLight + 117 moveable; skipped 83 = 71 radius + 12 colour. All 14 packages and every total key match (`counts.per_package_diffs` empty). No `+40` `_dmg` signature. |
| point, spot, directional, parked (a)(b)(c), moveable | exact | **PASS.** 5,033 / 749 / 16; parked 208 = 110 zero-colour (a) + 98 large fill (b) + 0 startOff-only (c); moveable 117; `centre_applied_nodes` 5,785. Ch9 482 = 413/66/3, 10 parked, 7 moveable. |
| names and parents | exact (482 in ch9) | **PASS.** All 5,798 names paired by name + occurrence, no missing or extra names; parents/groups equal; 482 of 482 in ch9. |
| translation, rotation, matrix, colour, intensity, range, spot cones | within 1e-5 | **FAIL.** Colour, intensity, range and cones: 0 differences. Translation 1,354, rotation 101, matrix 1,363 differences over 5,798 lights, all from one builder-side bug: `tew_convert.at_mul` computes `sum(A[3*i+j]*v[j])` = `A·v` although its docstring and the KB say `Aᵀ·v`. It is used both for the centre offset and the spot/directional direction. First examples: `light_point_121` (`an_emergency_call`) builder `[-378.701790, 9.918773, 2.806643]` vs reference `[-378.701793, 9.902628, 2.828263]`; `fileroom_vr00_light_point_34` rotation builder `[-0.705024, +0.0542326, 0, 0.707107]` vs reference `[-0.705024, -0.0542326, -0, 0.707107]`. The 117 `conv`-vs-glb translation mismatches are the documented moveable prop-frame transform and are expected. |
| extras: all 30 keys, values exact on every light; first differing key | exact | **PASS.** 0 of 5,798 lights have any extras difference; no first differing key (`extras.first_diff_by_key` and `all_diff_by_key` empty). Definition extras equal node extras on all 5,798 (31 keys on the 117 moveable). |
| lights moved by lightCenter | the 19 listed by the reference | **PASS.** All 19 names of `rebuild_test/fix_48/REPORT.md` are present with translations equal to the reference; 0 failures. |

The builder's `ch9_extras` frequency block is not a criterion, but was checked. Two
summary-only differences: `lightAxis` (the reference `lights.json` stores the axis rounded
to 6 decimals, the builder keeps full precision — every per-light value is equal at 1e-5),
and `parent_prop` (added to glb node extras by `add_lights`, absent from `convert_light`
extras from which the check was rebuilt — the per-light glb comparison passes). Both are
**TOLERATED** comparison artifacts, not builder defects.

## Gaps found and where they were filled

Every GUESS, BLOCKER and CONFLICT in `BUILD_LOG.md` was treated as a gap even where the
output passed. Corrections and additions are in place with `[code]` / `[data]` evidence
following `README.md`; nothing in `history\` was edited.

1. **New — row-major `Aᵀ·v` index formula (from the FAIL).** The KB stated `Aᵀ·v` but not
   the index formula, and the builder wrote `A·v` while describing it as `Aᵀ`. Added the
   formula (`sum(A[3*j+i]*v[j])`, not `sum(A[3*i+j]*v[j])`) and the 1,354/101/1,363 failure
   counts to `formats/lights.md` s.8 "Position", with pointers in guide step 9 and
   `prompts/map_04_lights.md` (2026-11-27, comparer) [code, data].
2. **New — exact `NUM` regex (GUESS, passed).** `BUILD_LOG.md` guessed the pattern; the KB
   gave only "number, quoted string or brace group". Added the exact `pkg_lights.py` l.34
   pattern (whose number branch has no `true` alternative) to `formats/lights.md` s.8 pass 3
   (2026-11-27, comparer) [code].
3. **New — moveable node local translation `[0,0,0]` (GUESS, passed).** Verified on the 7 ch9
   reference glb moveable nodes (one `-1e-06` from float rounding). Added to
   `formats/lights.md` s.8 "Moveable lights" (2026-11-27, comparer) [code, data].
4. **New — changer tie-break (GUESS, untested in shipped data).** The builder guessed
   first-in-offset-order; the code assigns `targeted[n] = r["name"]` for every changer in
   offset order, so the **last** wins. Added to `formats/lights.md` s.8 pass 3
   (2026-11-27, comparer) [code, `pkg_lights.py` l.130-142].
5. **New — lightType contradiction condition (GUESS, passed).** The builder guessed only
   `light/point`; the code also emits the note for `light/parallel` when lightType is not
   2/null. Added to `formats/lights.md` s.8 pass 3 (2026-11-27, comparer) [code,
   `light_records.py` l.295-299].
6. **New — node `group` for moveable lights (GUESS, passed).** The builder's logical
   `lights_on`/`lights_off` `group` is a node-result convention; the glb has no `group`
   property and a comparer normalises it to the parent node. Added to `formats/lights.md`
   s.8 "Groups" (2026-11-27, comparer) [code, data].
7. **New — post-fix per-chapter counts (BLOCKER, passed).** The KB was silent beyond ch1,
   ch8 and ch9. Tabulated all 14 post-fix exported (and parked-off) counts from the reused
   reference in `pipelines/map_export.md` s.4.3, and fixed the two other statements of the
   same "not tabulated" rule in guide step 9 and `prompts/map_04_lights.md` line 45
   (2026-11-27, comparer) [data].
8. **No KB change:** the BLOCKER "no reference glb/lights.json for the Builder" is a role
   constraint of the brief, not a KB fact. All six CONFLICTs (shadow regex / MAPF-OI-61,
   208 vs 215, zero-colour range, `_dmg` on packages, spot norms and inverse quaternion,
   large-fill note) were already resolved in the KB and are correct; no new claim.

**Tool bug:** none found in this comparison. MAPF-OI-61 (the bare `shadow = true;` not
matched by `NUM`) remains open; `registries/open_items.csv` was **not** changed and the row
counts in `README.md` / `STATUS.md` stay 223 (36 high, 135 med, 52 low; 55 closed).
The node-geometry failure is a builder-side coding error against the KB rule, not a tool bug.

## Follow-up

Another cold build **is** needed: the builder must fix `at_mul` to `Aᵀ·v` to clear the
geometry FAIL, and the seven gaps filled here (index formula, exact `NUM` regex, moveable
local translation, changer tie-break, contradiction condition, node `group`, per-chapter
counts) are untested until a builder uses them.
