# Save files (`.zwei`, `game.details`, `mapstart.zwei`): what they contain and what they do not

Summary. A save slot holds an entity snapshot (`instanceNNNN.zwei`), an inventory and layer header
(`inventory.zwei`), a map-start record (`mapstart.zwei`) and a `game.details` file with the map ID. The entity
snapshot is a runtime copy of the chapter's entity table, not the authored table: it is missing ~~about a third~~ → about a quarter (2,826 of 12,479 chapter-6 records, 22.6%; 2026-11-24, review) of
the package records and has damaged strings. Saves are **not** needed for placements any more: the package
`.entitysource` (see `entitysource.md`) holds the full table. Saves remain the only authoritative source of the
active layer set at one moment (`inventory.zwei`), which `nextmap` takes as its layer argument.

Evidence tags: [data], [in-game], [assumption], [open].

## 1. Files in a save slot

| File | Format | Contents | Evidence |
|---|---|---|---|
| `instanceNNNN.zwei` | bare RFC1951 deflate (no zlib header, no checksum) | the entity snapshot: starts with version string `1.1683.3`, then the map path (`root/chapter/<Map>`), then `idWorldspawn`, then one record per entity | [data, save_entity_pipeline] |
| `inventory.zwei` | 4-byte MD5-reduced checksum, then player, weapon, ammo and upgrade state | map name, checkpoint/spawn name, then the active layer names (plain ASCII, length-prefixed), the layer count is the one big-endian field | [data, save_entity_pipeline; layer_logging] |
| `mapstart.zwei` | text-like record | map name and the spawn spot the game used (example: `root/chapter/inner_recesses`, `st06_asylummain_player_start_chapter4_division`) | [data, nextmap] |
| `game.details` | binary | the **map ID** the game stores (table in `tangoresource.md` 5) | [data, nextmap] |

Save folders are named `QUICKSAVE`, `SLOT1`..`SLOTn`, with the `instanceNNNN` number varying per save (e.g. `instance8598`
in `QUICKSAVE`, `instance5056` in `SLOT1`) [data]. The pipeline docs write save files under a `savegame\` folder (e.g. `savegame\QUICKSAVE\instance8598.zwei`); the
full save and log locations are in `paths.md` (not restated here) [data for the folder name, assumption for its root].

`inventory.zwei` checksum: the repository `xymox12/The-Evil-Within-Checksum-Scripts` handles it. It is correct but has no entity or
placement data [data, save_entity_pipeline].

## 2. Entity snapshot (`instanceNNNN.zwei`)

- Record framing is the same table format as the package (`entitysource.md` 2): prefix block (flag `0x03`/`0x04` in saves vs
  `0x01`/`0x02` in packages), class, origin, axis, name, `entityDef`, spawn args, second transform, layers, end mark
  `D7BDC47D`. Header `header_count` is `0x3E6E` in both the save and the package for chapter 6 [data, pkg_entities_format 8].
- Size: chapter 6 QUICKSAVE decompresses to 9,900,287 B [data].
- Entity count: the first chapter-6 QUICKSAVE snapshot is reported as 7,505 entities with 4,472 model paths
  (`save_entity_pipeline`, first parser) and as 8,786 rows (`stage 5` prompt and `pkg_entities_format`, later parser). The
  two numbers are not reconciled; the later parser is used for comparisons [open].
- Comparison with the package (chapter 6, same filters): 12,479 package records vs 8,786 save rows. A permissive scan finds
  10,111 candidate records in the QUICKSAVE; about 1,300 of the parser's rows are lost by its own filters, and
  2,826 package records have no record with the same class and origin in the save. 935 of those have a visible model;
  1,891 are logic, light or sound entities. They sit in layers that were not active in the save's playthrough (e.g.
  `fort/field_b` 1,140, `fort/elevator` 260) [data].
- Placement agreement: 4,612 of 4,712 save placements match the package route on mesh, position and rotation (97.88%) [data].

### 2a. What the snapshot does not contain or gets wrong

| Issue | Detail | Evidence |
|---|---|---|
| Missing records | 2,826 package records absent (section 2 above); inactive-layer entities only | [data] |
| Damaged strings | the string layer corrupts a byte occasionally (`item_box_1x1_7\xbd` for `_70`, `ohase01_...` for `phase01_...`). The parser replaces up to 3 bytes with `?` | [data] |
| Layer list merged | the parser attributes every `[len]string` between a record's end and the next candidate to the current record, so the next record's layer prefix is added here (`fort_plant_..._2` gets `[field_a, fort_inside_b]`; the package says `[field_a]`) | [data] |
| Neighbouring model strings | the same window adds the next entity's model list (a ladder inherits `bg/bg0300.md6`) | [data] |
| Class whitelist | only `id*`, `AI_*`, `Target*`, `func*` accepted, hiding every `tng*`, `Volume_*`, `EnemySta_*` record (977 in chapter 6) | [data] |
| Axis-norm filter | `0.5 < row_norm < 1.5` rejects scaled entities (204 records, e.g. the 0.0043 plant) | [data] |
| Settled positions | movables and pickups may have a different origin in the save (0.05-3.3 render units, `kn_barchair` 43 units) | [data] |
| Stale JSON | `SLOT1_entities.json` has 4,456 rows; the current parser gives 5,017 from `SLOT1_instance5056.bin` | [data] |
| Visibility | no visibility argument in the snapshot either (`startOff`, `hidden`, `spawnflags`, `startOn` absent) | [data] |
| Layer list | the save's per-record layers are runtime-derived and can differ from the authored list (`mapcontrol/fort/field_b_01` in the package vs `mapcontrol/fort/field_b` in the save) | [data] |

Fallback status: `parse_save_entities.py` and the save route still work. Use the package route for placements; use the save
only for runtime questions (section 3).

## 3. What a save is authoritative for

- **Active layer set at one moment**: `inventory.zwei` lists the layers that were active when the save was made. The live
  registry (`--dump-layers`) accumulates names and is **not** that set (`layer_logging.md`) [data].
- **Map and spawn for `nextmap`**: `nextmap <map> <checkpoint> "<layers>" 0` takes the checkpoint name and the layer list from
  `inventory.zwei` (`nextmap.md`). A checkpoint name is a save trigger, not a spawn point, for the jump (`nextmap.md`) [data].
- **Save-to-package layer differences**: the QUICKSAVE in the chapter-6 test was made in the fort (inventory lists only
  `mapcontrol/fort/*`), so fileroom entities are serialised but inactive [data, save_entity_pipeline].

What loading a save does (in-game):
- Loading chapter 6 from chapter select, or from a chapter-start save, reads only `game.details`, `inventory.zwei` and
  `mapstart.zwei` from the save folder, yet builds the whole chapter. The `.tangoresource` is memory-mapped, so its reads do not
  show in Process Monitor [in-game, save_free_entities_finding evidence].
- Starting chapter 6 from chapter select overwrote the `QUICKSAVE` slot. The decompressed copy of the old `instance8598.zwei`
  is kept at `dump\saves\QUICKSAVE_instance8598.bin` [in-game, stage 5 side note].

## 4. Negative results

- "The package does not ship the entity source" (2026-11-11): **wrong**. It came from the string-pool shift (`tangoresource.md` 2).
  The package does ship `.entitysource`. ~~Saves are the only source of entity placements~~ → the package is the source (2026-11-14).
- "The `.sbsp` is a Havok tagfile bundle" (2026-11-11): wrong, mislabel of the `world.dcm` entry.
- `writeEntitiesFile` cannot work in retail: it wants the text `.map` / `.entities` source, which is not cooked into the package or the
  save [in-game, nextmap, layer_logging].
- `lgo_pl_start` is an entity that `teleport` accepts, but it drops the player into the void; not the chapter start [in-game, nextmap].

## 5. Open items

- Entity count for the same chapter-6 QUICKSAVE (7,505 vs 8,786) (section 2).
- Save header bytes and the `1.1683.3` version string meaning.
- Save record flag bytes `03` / `04` (meaning unknown).
- Whether the save's layer list in `inventory.zwei` always equals the live set at save time (not tested here).

## Sources

- `save_entity_pipeline.md (not in this repo)` (save files, parser, 2026-11-11)
- `layer_logging.md (not in this repo)` (`inventory.zwei` layer header, `--save-info`)
- `nextmap.md (not in this repo)` (map IDs, `inventory.zwei` layers, `mapstart.zwei`, `nextmap` argument rules)
- `tew_map_export/docs/pkg_entities_format.md` (save-route comparison, 2026-11-14)
- `tew_map_export/docs/map_manifest_findings.md` (save vs package status, correction 2026-11-14)
- `history/claude_project/save_free_entities_finding.md` (Process Monitor evidence, QUICKSAVE handling)
- `history/claude_project/stage5_agent_prompt.md` (QUICKSAVE overwrite note, SLOT1 comparison)
