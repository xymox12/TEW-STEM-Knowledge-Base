# CHR-O45: rigged pl0000 without hierarchy_stored.json (2026-12-04)

## Problem
`export_character_rigged.py` read Sebastian's joint tree and roles only from the generated `<work>\rig\hierarchy_stored.json` and stopped without it ("hierarchy JSON is missing"). The file is generated data, not in the repo. Its generator chain (`rig_hierarchy.py` → `hierarchy_search_collect.py` → `build_stored_hierarchy.py`) starts from `hierarchy_search/package_inventory.json`, which no script in the repo writes: it came from the stage 9 Part 1 scratch scan. A fresh user therefore got no rigged `pl0000` [code, `main` @ `05b1943`].

## Decision
Fall back to the generic path rather than ship the generator chain or the JSON (extracted game data). When the file is missing:
- the tree comes from the stored parent arrays of `pl0000_ng` and `pl0010_ng`, merged with `char_rig.merge_parents` (body parent wins; the `spine_02` conflict is printed);
- roles come from the new `stored_roles()`, the vertex-count rule of `rig_hierarchy.py` (character_rig.md, helper node extras);
- the armature is still `sebastian_rig`.

When the file is present it is used as before; an explicit `--hierarchy` path must still exist.

## Change
`tew_character_export` `3908bbd` "Rig pl0000 without hierarchy_stored.json (CHR-O45)", on `main` (fast-forward from `chr-o45-fallback`). Only `scripts/export_character_rigged.py` changed. The repo README "Sebastian (`pl0000`)" paragraph and the Known gaps row were updated the same day.

## Test [data]
`export_character_rigged.py --character pl0000 --no-textures`, using the 2026-11-30 smoke-test `_inventory`, against the stock install. Work folders are in `Command_console\dump\chr_o45_2026-12-04\`.

| Run | Result |
|---|---|
| `3908bbd`, with the file | 219 nodes, 216 skin joints (body 149, head 67), 21 primitives, sha256 `ebee1df74a90477929b86deddef3681b0122212cf37abef1f18ac2c2e7f71813` |
| `3908bbd`, without the file | byte-identical |
| `05b1943`, with the file | byte-identical |
| `05b1943`, without the file | stops: "hierarchy JSON is missing" |

Not run: a textured rigged export. It only adds embedded images; the skeleton code is the same. `export_character.py` has no separate check for the file.

## Registry
CHR-O45 closed; CHR-B28 added.
