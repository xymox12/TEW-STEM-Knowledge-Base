# Rebuild test: map lights, 2026-11-26 (comparer, re-verified 2026-11-27)

Role: comparer, not builder. Builder run: `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-26\`
(`BUILD_LOG.md`, `counts.json`, `lights/<package>.json` for all 14 packages, with
`tew_pkg.py`, `tew_entities.py`, `tew_lights_build.py` and `main.py` written from the KB
alone). The run was recovered from `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-25.zip`,
which also contains the second (2026-11-25) builder run; only the `2026-11-26` tree was
used. No reference output was available to the builder.

## Reference

The reference export in `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-26\reference\` was
**reused**, not regenerated: `tew_map_export` is still at head
`67dbea90a171590eb5e11c227ce0319427b1679b` and `git status --short --untracked-files=no`
in `tew_map_export` is empty, both before
and after the comparison. The reused export is the 14-chapter `--textures off` run recorded
in the previous comparer note (14 of 14 chapters, 0 failed, 0 cancelled, `reference_run.log`).
Each chapter has `lights.json`, `lights_stats.json` and `gltf/<package>.glb`.

Comparison: re-ran `comparer/compare.py` in the run folder with Python 3.13.17, numpy 2.5.5,
Pillow 13.0.0 (the same environment as the archived run). Node values come from the glb;
the decoded rows were also passed through the exporter's own `tew_lights.select_lights` and
`tew_lights.convert_light` to obtain drop reasons and parked categories. Floats were compared
at absolute tolerance 1e-5, absent glTF rotation normalised to identity and the builder's
`group` normalised to the reference parent node. The regenerated `comparer/report.json`
matches the archived report on every criterion field (`counts`, `conv`, `node_diff`, `extras`,
`centre` all equal); only the ordering of the non-criterion `ch9_extras.diffs` list differs
(set-iteration order). The 117 `conv` "translation != glb" differences are expected: the
reference glb applies the documented `add_lights` prop-frame transform (`inv(P)·world`) to
moveable lights, which `convert_light` alone does not.

## Criteria

| area | criterion | result |
|---|---|---|
| exported, skipped (radius, colour), per package and total | exact | **PASS.** 5,798 = 5,681 idLight + 117 moveable; skipped 83 = 71 radius + 12 colour. All 14 packages and every total key match (`report.json` `counts`, `per_package_diffs` empty). No `+40` `_dmg` signature. |
| point, spot, directional, parked (a)(b)(c), moveable | exact | **PASS.** 5,033 / 749 / 16; parked 208 = 110 zero-colour (a) + 98 large fill (b) + 0 startOff-only (c); moveable 117; `centre_applied_nodes` 5,785 (independently recomputed: 5,798 − 13 exported lights with an unreadable centre). Ch9 482 = 413/66/3, 10 parked, 7 moveable. |
| names and parents | exact (482 in ch9) | **PASS.** All 5,798 names paired (name + occurrence), all parents/groups equal, no missing or extra names; 482 of 482 in ch9. |
| translation, rotation, matrix, colour, intensity, range, spot cones | within 1e-5 | **FAIL.** Translation, colour, intensity, range and cones: 0 differences, including all 117 moveable prop-frame translations. Rotation and matrix: 763 differences each — every spot/directional node except two (`fileroom_vr00_light_point_34` in `a_planted_seed_will_grow`: builder `[0.705024, 0.0542326, 0, 0.707107]`, reference `[-0.705024, -0.0542326, -0, 0.707107]`; the matrix third row/column is flipped, so this is the inverse rotation, not a quaternion sign). 765 spot/directional nodes total; the two that pass are the antipodal/identity cases where both formulas agree. |
| extras: all 30 keys, values exact on every light; first differing key | exact | **FAIL.** Key set, definition==node equality and 29 keys PASS on all 5,798 lights. `confidence` differs as a list on 14 exported lights (first example `light_point_197`, `an_emergency_call`: builder `["radius implausible (21768,21952,5168): ignored", "block end does not line up with layer string (possible desync after a non-null ResourcePtr)"]`, reference has those two notes in the opposite order). Every key was checked, not just the first (`all_diff_by_key = {"confidence": 14}`). |
| lights moved by lightCenter | the 19 listed by the reference | **PASS.** All 19 names of `rebuild_test/fix_48/REPORT.md` are present with translations equal to the reference; 0 failures. |
| `+40` = the `_dmg` test applied to package data | detect 25 radius / 15 colour | No such difference: the builder ran with the damage filter off and matched 5,798 / 83 exactly. |

The builder's `counts.json` `ch9_extras` block is not a pass criterion but was checked: it
summarises 499 decoded rows instead of the 482 exported lights (77 differences in its key
counts and confidence-note counts). This is a builder-side output-schema choice, not a KB
rule; the per-light extras of the 482 exported lights are what the criteria compare.

## Gaps found and where they were filled

Every GUESS, BLOCKER and CONFLICT in `BUILD_LOG.md` was treated as a gap even where the
output passed. The four large gaps from the earlier comparer pass (inverse quaternion,
confidence note order, exact `<error>` templates, `iesPowerScale` note) were already in the
KB and were **verified against the code** in this pass (`tew_lights.py` l.83-95,
`light_records.py` l.279-312/367/403); they are correct and were left in place. Corrections
and additions below are in place with `[code]` / `[data]` evidence following `README.md`.

1. **New — multi-value note separators (GUESS, passed).** `BUILD_LOG.md` l.24 guessed a
   comma without a space and `%.0f` radius floats. The KB gave the templates and `%.0f`
   but not the join. `light_records.py` l.367, 398 and 403 use `",".join(...)` for
   `radius implausible (<x,y,z>): ignored`, `core fields damaged: <fields>` and
   `ResourcePtr flag damaged, assumed null (<fields>): fields after it moderately reliable`.
   Added to `formats/lights.md` s.8 pass 3 (2026-11-27, comparer, map_04 reproduction).
2. **New — moveable `lightAxis` (GUESS, passed).** `BUILD_LOG.md` l.26 guessed the entity
   record's axis. The KB said only "9 numbers, row-major". `pkg_lights.py` l.194 copies
   `r["axis"]` into the moveable row and `tew_lights.py` l.168-169 writes it to
   `extras.lightAxis` for both idLights and moveable lights. Added to `formats/lights.md`
   s.8 pass 3 "Remaining extras values" (2026-11-27, comparer, map_04 reproduction).
3. **New — `centre_applied_nodes` definition (GUESS, passed).** The prompt lists the key
   but the KB never defined it. It is the number of exported nodes with
   `extras.light_center_applied` true (`tew_lights.py` l.176), not the number of visibly
   moved lights: 5,785 = 5,798 − 13 exported lights with an unreadable centre, including
   the 117 moveable zero centres (verified by re-running `convert_light` over the reused
   reference: 5,798 exported, 13 not applied). Added to guide step 9 "Count-relevant
   rules" with a pointer in `prompts/map_04_lights.md` (2026-11-27, comparer, map_04
   reproduction) [code, data].
4. **GUESSes that passed, no KB change needed:** the `lights.json` / node result schema
   (a builder output choice, not a KB fact), decode-then-convert note staging (already in
   lights.md s.8 pass 3), `lightColor` alpha 1.0 / `lightMaterial` / `light_node` (already
   in lights.md s.8 pass 3 and guide step 9), `ch9_extras` key choice, prop-node existence
   via a same-name entity with a model string, and `skipped_radius` covering decode-nulled
   radii (all covered by guide step 9 and lights.md s.8 "Dropped lights").
5. **CONFLICTs resolved by the builder (no new gap):** moveable `noShadows` follows the
   `NUM`-regex correction (MAPF-OI-61 remains the open tool bug; no new row); VER-02 208
   over 215; post-fix 5,798 / 83 over 5,758 / 123. No tool bug was found in this
   comparison, so `registries/open_items.csv` was not changed.

Builder-side defects, not KB gaps: the inverse quaternion and the confidence note order
above (both rules are explicit in the KB) plus the `ch9_extras` summary using 499 rows.
`STATUS.md` was updated with the verification and the three additional gaps.

## Follow-up

A second cold build is still needed: the exact quaternion components, note order, `<error>`
templates, `iesPowerScale` note, note separators, moveable `lightAxis` and
`centre_applied_nodes` were gaps the builder hit, and the fixes are untested until a
builder uses them. All comparison output is under
`<WORK_DIR>/rebuild_test\map_04_lights_2026-11-26\` (`comparer/report.json`,
`comparer/compare.py`, `reference/`).
