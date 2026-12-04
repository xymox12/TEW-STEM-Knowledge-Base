# Rebuild test: map lights, 2026-11-27b (comparer)

Run compared: `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-27b` only. Earlier runs
(2026-11-25, -26, -27) were not re-compared; their verdicts stand in STATUS.md.

## Reference

`tew_map_export` was still at head `67dbea90a171590eb5e11c227ce0319427b1679b`
with no tracked changes (`git status --porcelain --untracked-files=no` empty; only
untracked `*.prev*` files in the repo). **The 14-chapter `--textures off`
reference from `<WORK_DIR>/rebuild_test\map_04_lights_2026-11-26\reference\` was
therefore reused**, as the prompt allows; no new export was made. Node values
were read from each `gltf\<package>.glb`, and the lights/extras through the
exporter's own `tew_lights.select_lights` + `convert_light` on `lights.json`
(comparer script: `map_04_lights_2026-11-27b\comparer\compare.py`, report
`...\comparer\report.json`). The 117 convert-vs-glb translation offsets on
moveable lights are the known world-vs-prop-frame difference and are not
counted against the builder; the builder matches the glb on all 117.

## What was built

A from-scratch KB-only package reader, entity/decl parser, light decoder and
glTF light converter for all 14 chapter packages, with
`lights\<package>.json` (definitions, nodes, decoded rows, stats), `counts.json`,
`checks.json` (100 self-checks) and `BUILD_LOG.md`. No glb was written (optional).
The builder logged four GUESSes, one partial BLOCKER and two resolved CONFLICTs.

## Criteria table

| area | criterion | result | evidence |
|---|---|---|---|
| exported, skipped | exact per package and total | **PASS** | 5,798 = 5,681 idLight + 117 moveable; 83 = 71 radius + 12 colour; all 14 package rows equal; `report.json` `counts.per_package_diffs = {}` |
| point / spot / directional / parked / moveable | exact | **PASS** | 5,033 / 749 / 16; parked 208 = 110 zero-colour (a) + 98 large fill (b) + 0 startOff-only (c); 117 moveable, 7 in ch9 |
| names and parents (482 in ch9) | exact | **PASS** | `node_diff.by_field` has no `names` or `parent` entry; ch9 482 of 482 paired by name + occurrence; moveable parents 7 of 7; logical `group` matches too |
| translation, rotation, matrix, colour, intensity, range, cones | within 1e-5 | **PASS** | `node_diff.count = 0` over all 14 packages; no field mismatch in any of the five node fields, quaternion, the two cone angles or the derived matrix |
| extras: 30 keys, values on every light | exact, first differing key reported | **TOLERATED** | every light has 30 keys (31 with `parent_prop` on moveables), definition dict == node dict on all; 29 of 30 keys exact. First differing key `lightAxis`, e.g. ch9 `p01c_saveroom_light_point_1`: builder `[0.34661000967025757, 0.9380090236663818, ...]` vs reference `[0.34661, 0.938009, ...]`. 25 of 482 ch9 axes differ like this; every one is the **same float32 value** (the reference `entities.json` stores axis floats rounded to 6 dp). `ch9_extras` distribution: 32 entries, all `lightAxis`, all representation-only. No genuine extras mismatch. |
| lights moved by lightCenter | the 19 listed by the reference | **PASS** | the 19 names and reference translations are now in lights.md s.1; `centre.failures = []` (all 19 present with matching translation), max shift 0.8117 m on `light_inside_b_03` |

## Gaps found and where they were filled

Every GUESS / BLOCKER / CONFLICT in the builder's `BUILD_LOG.md` is a KB gap,
even though the output passed. All were closed in place:

| builder entry | gap | filled in |
|---|---|---|
| GUESS: lightInfo `color` brace group `{ r = 1; g = 1; b = 1; a = 1; }`, KB said "3 numbers" | KB silent on the decl form and on `_vec` taking the first three numeric tokens | `formats/lights.md` s.8 "Moveable lights" (~~old~~ → new, code `pkg_lights.py` l.34/45-46/53-55) |
| GUESS: precedence when a light is both zero-colour and large fill | KB ordered (a) then (b) but did not say which writes `off_reason` | `formats/lights.md` s.8 "Parked lights": large-fill branch runs second and overwrites `off_reason` [code, l.144-162] |
| GUESS: skip reason when colour and radius are both invalid | KB did not state precedence | `formats/lights.md` s.8 "Dropped lights": colour checked first (`convert_light` l.203-236), explaining 12 / 71 [code] |
| GUESS / limitation: moveable parent frame | already documented; no change needed (ch9 7 of 7 passed) | `formats/lights.md` s.8 "Moveable lights" (existing rule confirmed) |
| BLOCKER (partial): the 19 centre-shifted lights were only countable from an off-limits earlier run folder | the set of names and reference positions was not in the KB | `formats/lights.md` s.1: table of all 19 names with Y-up translations [data, reused reference] |
| CONFLICT: bare skip-count sequence could be misaligned against the chapter table | no labelled per-package skip rows | `pipelines/map_export.md` s.4.3: `skipped (radius / colour)` column added to the post-fix table; old sequence marked superseded |
| CONFLICT: note counts (499 decoded) vs acceptance rows (482 exported) | two bases were not called out together | `formats/lights.md` s.8 pass 3 "Extras: ..." `confidence` bullet |

Two further findings, not logged by the builder, were recorded:
- the float32/representation rule for `lightAxis` extras (25 ch9 text differences,
  TOLERATED) — `formats/lights.md` s.8 pass 3 and the comparer row of the prompt;
- four ch9 worked values (two centre-shifted translations, a spot quaternion, a
  moveable local translation) added to the acceptance table of
  `prompts/map_04_lights.md` so a future builder can self-check.

## Registries and follow-up

No tool bug was found: the reference and the builder agree on every compared
field; the bare `shadow = true` miss (MAPF-OI-61) is still open and was not
encountered as a new issue. No row was added to `registries/open_items.csv`, so
the row counts in `README.md` and `STATUS.md` are unchanged (223 rows; 36 high,
135 med, 52 low; 55 with a status beginning "closed").

**Another cold build is needed.** The fixes above were discovered after this
builder had read the KB; they are untested until a builder uses them. In
particular the lightInfo brace-group `color`, the two precedence rules, the
labelled skip table and the float32 extras comparison should be exercised by a
fresh KB-only build.
