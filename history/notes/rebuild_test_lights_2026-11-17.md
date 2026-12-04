# Rebuild test: lights step, KB-only (2026-11-17)

## What
KB-only rebuild of the map lights step (`pipelines/map_export_rebuild.md` s.9) in `rebuild_test/lights/` (14 packages, `export_lights.py`), then compared with the current code and the chapter glbs in `rebuild_test/lights_compare/REPORT.md`. Reference: `dump/chapters/<pkg>/lights.json` run through the current `tew_lights.convert_light`, and the 14 glbs (they predate lightAxis but match the code counts per package).

## KB-only result
5,798 exported (5,681 idLight + 117 moveable), 83 skipped. KB: 5,758 exported, 123 skipped. Point 5,033 vs 5,000; spot 749 vs 742; directional 16 = 16; parked 208 = 208 (per chapter too).

## Verdict
Not reproduced. The rebuild was wrong by 40 on count. Every other compared field agrees with the code for records both sides export, except the gaps below.

## Gaps filled (all from code)
1. Float damage test (`light_records.py` `_dmg` l.25-31, `Rd._take` l.41-49). Applies to package decode too. Nulls 25 radius and 15 colour fields. These are the whole +40 and the 40-skip difference. The KB said "the package is not damaged this way [assumption]"; that is corrected in formats/lights.md s.1.
2. Radius nulling is per vector (whole radius nulled), not per component (formats/lights.md s.8).
3. lightCenter readable only if every component |v| < 3000 (`light_records.py` l.360-362). The rebuild still applied the offset to translation for 32 nodes.
4. Directional rotation: same direction rule as spot (`tew_lights.py` l.256-266). Closes OPEN-4 (16 nodes). Point lights stay identity (GUESS-3 closed).
5. Moveable lights: keys lower-cased, so `fallOff` = `falloff` (GUESS-4 closed); position is the record origin converted into the parent prop frame, or world if no mesh node (117 nodes).
6. Spot inner floored at 0 (GUESS-2 closed). Spot glTF range = max(radius)/128, not |target| (CONFLICT-1 closed). Parked beats dropped for bad colour or radius (GUESS-1 closed).

## Not a count gap
37 "misaligned" records (BUILD_LOG OPEN-1): 34 are skipped by both sides as radius implausible, 3 are exported by both. The reference's own confidence strings carry the same desync flag. the_ride +1 (OPEN-3) is one radius field: st24_area30_light_light_point_58.

## Still open
- Whether the 40 nulled floats are real damage or valid bytes. The code's rule decides the count; in-game check needed.
- The 5,758 result is predicted from the code, not measured: the rebuild has not been rerun with fixes 1-5.

## Edited
- `formats/lights.md`: corrections marked in place (s.1 damage, s.1a moveable, s.4 range, s.5 skip split, s.8 radius, damage test, moveable, position threshold, spot floor, rotation, parked order; s.7 moveable).
- `pipelines/map_export_rebuild.md` s.9: acceptance check bullet added. Other numbers unchanged.
- Not touched: README.md, STATUS.md.
