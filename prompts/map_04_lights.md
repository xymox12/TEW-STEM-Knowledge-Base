# Rebuild prompt: map lights (decode and glTF conversion)
Depends on: map_01_package_reader (rules); map_02 passed (its decl-grammar rules, step 4, for moveable `lightInfo`; the parser is re-written here)   Run name: map_04_lights_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order (guide = pipelines/map_export_rebuild.md):
1. Guide step 9. Read with: formats/lights.md s.1, s.1b, s.5, s.8 (including the "Extras" bullets of pass 2 and pass 3), s.9; pipelines/map_export.md s.4.3, s.12 (MG10, MG13, VER-02).
2. Guide step 4 (decl grammar, only to read the moveable `lightInfo` block). Read with: formats/decl_material.md s.8a.
3. Guide "Acceptance numbers" rows "Lights" and "Lights, composition and skips"; "Chapter 9 acceptance" rows 15 to 18.

Inputs: the 14 chapter packages (`base\`); entityDef decls from the same packages for the moveable lights. No reference_code.
Build:
- Package light decode: slice rows, member walk from `O - 54`, radius and centre nulling, colour and type decode, `startOff`.
- Moveable lights from `idProp_MoveableLight` via the entityDef `lightInfo` block.
- glTF conversion: colour, intensity, range, spot cone and rotation, directional rotation, decay, parked state, drops.
- Per light the full extras dict (30 keys; `parent_prop` on moveable) as the same dict for the definition and the node.
- A `lights.json` per package and a node-level result (name, type, translation in Y-up, rotation quaternion, parent, colour, intensity, range, cone, group `lights_on` / `lights_off`). Writing a glb is optional.
Outputs (run folder): `lights\<package>.json`; `counts.json` with keys per package and total: `exported`, `idlight_exported`, `moveable_exported`, `skipped`, `skipped_radius`, `skipped_colour`, `point`, `spot`, `directional`, `parked`, `parked_zero_colour`, `parked_large_fill`, `parked_startoff_only`, `centre_applied_nodes` (definition in guide step 9: exported nodes with `extras.light_center_applied` true); for ch9 the extras comparison keys; BUILD_LOG.md.
Known traps (guide step in brackets):
- The `_dmg` float-damage test (two adjacent bytes from {0x62, 0x63, 0x65, 0x67, 0x68, 0x69, 0x6a, 0x6b} make a float unreadable) is for SAVE decoding only. Applied to package data it nulls 25 radius and 15 colour fields and drops 40 lights (5,758 instead of 5,798; MAPF-OI-48) [step 9].
- Do not use fixed offsets after the two variable-length resptrs; follow the member walk of s.1b. Anchor: `O = entityDef end + 424`, read from `O - 54`; entityDef regex `light/(point|parallel|spot)|func/emitter_tango` within 90 bytes; each row is sliced to the next light row, capped at 6,000 bytes [step 9].
- Radius nulling is per vector: if any component is outside `0 < v < 8000` the whole radius is null (raw kept). Large-fill promotion accepts raw values in `(1e-3, 200000]`, not for LIGHT_PARALLEL; values above or at or below are dropped (parked: placeholder) [step 9].
- lightCenter is readable only when every |component| < 3000; otherwise null and it is also left out of the translation (32 nodes in the pre-fix rebuild); `sun2` is the ch9 example. The 19 lights whose centre MAPF-OI-48 restores (with names and reference translations) are tabulated in lights.md s.1 (2026-11-27b comparer) [step 9].
- Parked beats dropped: a startOff light with a bad colour or radius gets a placeholder (colour 1,1,1; intensity 0; range 1/128 only for an unreadable radius), it is not dropped. A zero-colour parked light with a readable radius keeps `max(radius)/128` (E-OI-5) [step 9].
- Parked = union of (a) colour max <= 0, (b) non-directional large fill, (c) `startOff` true; the emitted `startOff`/`off` extras are the **post-parking** flag, set true by the (a) and (b) branches as well as by raw (c) (`pkg_lights.py` l.147/l.159), so all 10 ch9 parked lights are true; a build that copies the raw byte writes false on all 10 (2026-11-28 comparer); `off_reason` only for (a) and (b). If a light met both (a) and (b), the large-fill branch runs second and overwrites `off_reason` (lights.md s.8; 2026-11-27b comparer; untested in shipped data) [step 9].
- Drops (not parked): no origin; colour unreadable; max <= 0, negative component or max > 1000; radius outside `(1e-3, 1e6)` per axis for non-directional lights. Colour is checked first when both colour and radius are invalid, splitting the 83 skips into 12 colour and 71 radius (lights.md s.8; 2026-11-27b comparer) [step 9].
- Only spot and directional get a rotation; point lights stay identity (the header axis goes only to `extras.lightAxis`). The glTF `spot` **cone object** is written only for `type == "spot"` — directionals have a rotation but no cone (ch9: 3 of 3; 2026-11-27b rebuild added cones to all 3; lights.md s.4). Directional uses the spot direction rule `Aᵀ · (Loᵀ · target/|target|)`; the quaternion vector part is `(d_y, -d_x, 0)` with `c = -d_z` and `[1,0,0,0]` for `d = +Z` (lights.md s.8 Rotation; 2026-11-26 comparer, second rebuild) [step 9].
- Spot outer half-angle = `atan2(max(‖right‖,‖up‖), ‖target‖)` with EUCLIDEAN norms (66 ch9 spots differ with the max-of-components reading), clamped [2°, 80°]; inner = outer - penumbraAngle (floored at 0) if penumbraAngle > 0 else outer x 0.6, capped at outer - 1e-4; spot range = max(radius)/128 (not |target|); no range for directional; target default `+X` [step 9].
- colour = rgb/max; intensity = max x 20; position = origin/128 + Aᵀ·lightCenter/128 (when readable), Y-up `(x, z, -y)` — row-major `Aᵀ·v` index formula and the `A·v` transpose trap in lights.md s.8 "Position" (2026-11-27 comparer); decay = clamp(falloffExp, 0.5, 4), default 2.0, `decay_clamped` flag [step 9]. lightType 1 = spot is an assumption; a damaged lightType is taken from the entityDef [step 9].
- Moveable lights: lightInfo regex `lightInfo\s*=\s*\{(.*?)\}\s*\}` (DOTALL); keys lower-cased (`fallOff` = `falloff`, default 1); `radius` one number for 3 axes; `color` is a brace group `{ r = 1; g = 1; b = 1; a = 1; }` and `_vec` takes the first three numeric tokens (lights.md s.8; 2026-11-27b comparer; all 117 decls `[1,1,1]`); ~~`shadow` true only for the string `true`~~ → the `NUM` regex does not capture a bare `true`, so the shipped `shadow = true;` leaves `shadow` false and `noShadows` true (all 117; lights.md s.8 pass 3; 2026-11-26 comparer); point light whose PARENT is the prop node of the same name (position `inv(P)·world`; world under `lights_on`/`lights_off` if no mesh node), named as the prop, not `<name>_moveable`; `lightCenter` [0,0,0] applied; `falloffExp` from lightInfo (ch9 1.3), `decay` 1.3 [step 9].
- Extras, all 30 keys on both definition and node: idLight `lightMaterial` is the decoded record ResourcePtr name (ch9: 273 of 482 non-null), not a constant null; `lightColor` keeps the raw RGBA (`[0,0,0,1]` on the 8 parked zero-colour lights; the glTF colour/intensity use placeholders); `lightRadius`, `lightRadius_local` null for the 2 LIGHT_PARALLEL ch9 lights; `lightCenter`, `lightCenter_local` null for `sun2`; `lightRadius_raw` null on moveable; `noShadows` on moveable = `not shadow`; `inferred_from` = `"entitydef lightInfo"` (moveable), null otherwise; `targeted_by_changer` and `changer` null except zero-colour lights (ch9: all 8 false; exact changer slice `payload[o:min(next_row_offset,o+8000)]` and last-record-wins in lights.md s.8, 2026-11-27 comparer); moveable `light_node`/`lightMaterial` store lightInfo strings with quotes stripped (lights.md s.8, 2026-11-27 comparer); `game_type` = lightType name (LIGHT_POINT / LIGHT_SPOT / LIGHT_PARALLEL, `LIGHT_<n>`, `unknown`); `confidence` list with the default `"high: layout verified against reflection table, fields sane"` (note conditions, including `block end does not line up...` and `centre offset unreadable, origin used`, in lights.md s.8 pass 3; 2026-11-26 comparer; note order, the exact `<error>` templates and the `iesPowerScale implausible (%r): desync` note are in the same section, 2026-11-26 comparer, second rebuild); `startOff` true on parked lights (E-OI-14; lights.md s.8 is the home) [step 9]. No extra `parked` or `kind` keys.
- Use the `tew_map_export` copy as the reference, never the old root `tew_lights.py` (VER-01; deleted) [step 9].
- Group layout when a glb is written: root `lights` (extras `group: "lights"`), children `lights_on`/`lights_off` each with **both** `group: "lights"` and `state: "on"`/`"off"` (2026-11-28 comparer); lights with a parent prop go under the prop's node [step 12].
Acceptance (counts.json against):
| number / criterion | expected |
|---|---|
| exported, 14 packages | 5,798 = 5,681 idLight + 117 moveable (5,764 idLight records - 83) |
| skipped | 83 = 71 radius + 12 colour (pre-fix 5,758 and 123: do not match this) |
| point / spot / directional | 5,033 / 749 / 16 |
| parked | 208 = 203 point + 5 spot; ch9 10 (8 zero colour, 2 large fill); per chapter equal to the reference (VER-02 keeps 208 vs 215 open) |
| ch9 | 482 = 413 point (7 moveable) + 66 spot + 3 directional; 472 on, 10 off |
| lights whose centre is read after the fix | 19 move by up to 0.81 m |
| ch9 geometry | translation, rotation, matrix, parent, colour, intensity, range, cones within 1e-5; moveable parents 7 of 7 |
| ch9 extras | 30 keys per light, values per the traps above |
| ch9 worked value: centre-shifted point `sd_boogeyman_light_fire_12` | node translation `[-740.323727, 0.402402, -860.058848]` (Y-up, m) |
| ch9 worked value: centre-shifted point `light_point_1049` | node translation `[-544.554947, 49.855955, -768.350902]` (Y-up, m) |
| ch9 worked value: spot `saveroom_01_light_point_9` | node rotation quaternion `[-0.6326485, -0.0107229, 0.0, 0.7743648]` (x,y,z,w); outer cone 0.849283, inner 0.325684, range 2.443148 |
| ch9 worked value: moveable point `st07_boogeyman_a_environment_moveable_light_kt_lamp_02m_1` | local translation `[0, 0, 0]` (one of the 7, `sd_boogeyman_light_lamp_moveable`, is `[0, -1e-06, 0]` from float rounding), parent = prop of the same name, range 11.71875 |
~~Not in KB: per-chapter exported counts after MAPF-OI-48 other than ch9 (482), ch1 (455) and ch8 (291, web glbs); take them from the reference run.~~ → the 14-package post-fix exported (and parked-off) counts are now in `pipelines/map_export.md` s.4.3 (2026-11-27 comparer, data from the reused reference at `67dbea9`); a Builder can check every chapter without another run.

The four worked values above are [data, the reused 14-chapter `--textures off` reference at head `67dbea9`; glb node `translation`/`rotation` and KHR light `spot`/`range`, checked by the 2026-11-27b comparer]. They let a Builder self-check a centre-shifted translation, a spot quaternion and a moveable local frame without reading another run's folder.

## Comparer
Follow prompts/_comparer_brief.md.
Reference: `python <Command_console>\tew_map_export\scripts\export_chapter.py --game <stock install> --all --textures off --out <rebuild_test>\<run>\reference` (pipelines/map_export.md s.3; the lights step writes `lights.json` and `lights_stats.json` per chapter; the glb light nodes come from `gltf\<package>.glb`). The reference must be the `tew_map_export` code at the current head. Compare node-level values from the glb and extras from `lights.json` through the exporter's own conversion.
Pass criteria:
| area | criterion |
|---|---|
| exported, skipped (radius, colour), per package and total | exact |
| point, spot, directional, parked (a)(b)(c), moveable | exact |
| names and parents | exact (482 in ch9) |
| translation, rotation, matrix, colour, intensity, range, spot cones | within 1e-5 |
| extras: all 30 keys, values | exact on every light; first differing key reported. Compare float fields as float32, not as decimal strings: the reference `entities.json`/`lights.json` round some `lightAxis` floats to 6 dp, so 25 ch9 axes differ as text but are the same f32 (lights.md s.8 pass 3, 2026-11-27b comparer) |
| lights moved by lightCenter | the 19 listed by the reference |
Count differences of exactly 40 (25 radius, 15 colour) mean the `_dmg` test was applied to package data.

## History
| date | verdict | note |
|---|---|---|
| 2026-11-17 | not reproduced: 5,798 against 5,758 (the `_dmg` false positives); every other compared field equal; gaps filled (radius per vector, lightCenter 3000, directional rotation, moveable keys and frame, spot floor and range, parked beats dropped) | history/notes/rebuild_test_lights_2026-11-17.md |
| 2026-11-18 | E2E chapter 9 pass 1: cones (E-OI-4), zero-colour range (E-OI-5), moveable parents (E-OI-6) fail; pass 2 geometry pass, extras fail (E-OI-14); pass 3 geometry pass, 12 extras keys fail; no pass 4 recorded | history/notes/rebuild_test_e2e_map_ch9_2026-11-18.md, ..._pass2_..., ..._pass3_... |
| 2026-11-27b | fifth KB-only rebuild, compared with the reused 14-chapter `--textures off` reference at head `67dbea9`: all criteria PASS and extras TOLERATED (5,798 / 83, all 14 packages, 482 ch9 names and parents, geometry within 1e-5, all 30 extras keys, 19 centre-restored lights; 25 ch9 `lightAxis` text differences are float32-identical); GUESSes closed (lightInfo brace `color`, parked/drop precedence, 19 centre names, note-count bases, skip-count table) | history/notes/rebuild_test_map_04_lights_2026-11-27b.md |
