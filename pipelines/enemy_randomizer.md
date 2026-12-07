# Enemy randomiser (`tew_enemy_randomizer`)

Summary. An offline, **prototype** tool that randomises enemy placements in a
TEW chapter by rewriting the chapter's `.entitysource` payload inside its
`.tangoresource` package. It never touches the running game: `catalog` and
`dry-run` are read only, `build` writes a new package, and `install`/`restore`
swap the live chapter package with a stock backup. Two entry points:
`randomize_enemies.py` (`catalog`, `dry-run`) and `enemy_randomizer_package.py`
(`build`, `install`, `restore`, `status`). It ships no game data. MIT, "The TEW
Knowledge authors".

Location: `<Command_console>/tew_enemy_randomizer`. User guide (commands,
stock check, safety): `README.md`; design record: `DESIGN.md`.

## 1. What it does

Every placed enemy is a complete record in the chapter entity table: class,
origin/axis, name, `entityDef`, a model/sound/weapon block, layers, and an
optional second (spawn) transform. The tool picks the eligible enemy records,
**moves each record's first transform to another authored enemy position**,
and leaves the record body alone. The enemy type at a spot therefore changes
because a different whole record now stands there, without decoding or editing
the type-specific block. [code; `DESIGN.md` "Why offline record permutation"]

The optional second transform is moved too: its authored offset relative to
the first transform is preserved, and its axis follows the new first axis.
Origin and axis are patched in place (same byte count), so the payload length
never changes. [code]

After mutating a copy, the tool re-decodes the payload and checks the record
count, zero undecoded records, every moved record's decoded origin, and every
second transform. A failure exits 2 and no package is built. [code]

## 2. Pools and grouping

Default pool: class `idNpcEnemy`; exclude names containing `fall_corps_trap`;
exclude records on a `play_dead` layer; exclude `entityDef` `00_turret_gun`.
Other enemy classes are not in the pool. [code]

Grouping is by the exact sorted layer list (same-layer), so records only move
between positions in the same layer/phase group. `--cross-layer` collapses all
candidates into one group. The permutation is a derangement when the group has
more than one member, so no record keeps its own transform (checked on 10
runs, section 6). [code, data]

## 3. Chapter coverage (stock install, 2026-12-07)

The entity-table entry is found by content (version 5 header plus
`idWorldspawn`), not by the package index name; the real entry name is used
everywhere. Every one of the 14 stock chapter packages decodes with 0
undecoded records, and every entry name equals
`generated/maps/root/chapter/<package>.entitysource`. [data;
`<dump>\enemy_randomizer_2026-12-07\catalog_14.json`]

| chapter | records | `idNpcEnemy` | candidates | layer groups |
|---|---:|---:|---:|---:|
| `an_emergency_call` | 12,243 | 0 | 0 | 0 |
| `remnants` | 8,138 | 57 | 57 | 8 |
| `claws_of_the_horde` | 5,431 | 26 | 21 | 3 |
| `inner_recesses` | 13,908 | 75 | 75 | 15 |
| `losing_grip_on_ourselves` | 12,479 | 166 | 159 | 8 |
| `the_keeper` | 8,127 | 3 | 3 | 1 |
| `a_planted_seed_will_grow` | 5,186 | 0 | 0 | 0 |
| `the_cruelest_intentions` | 21,142 | 39 | 39 | 6 |
| `the_craftsmans_tools` | 8,578 | 45 | 45 | 4 |
| `reunion` | 11,024 | 139 | 125 | 10 |
| `the_ride` | 6,584 | 15 | 3 | 1 |
| `casualties` | 10,434 | 16 | 16 | 3 |
| `ulterior_motives` | 8,878 | 23 | 23 | 4 |
| `an_evil_within` | 13,248 | 25 | 25 | 1 |

The two zero-candidate chapters have enemies, just none of class
`idNpcEnemy`: `an_emergency_call` has `idEnemy1100_Chainsaw` 4 and
`idTarget_EnemyInstruction` 1; `a_planted_seed_will_grow` has
`idEnemy0610_MiniZombie` 53, `idEnemy0600_Zombie` 8,
`idTarget_EnemyInstruction` 2 and `idEnemy8801_Alpha1_Cave` 1. [data;
ENR-OI-01]

## 4. Package build mode

The writer is `patch_packages.build_replaced_bytes` from `tew_texture_import`.
The default is **insert**: the new deflate stream goes at the old offset, all
later payload offsets shift by the size delta, `dataDirOffset` and the entry
table are rewritten, and the file shrinks when the stream is smaller. [code,
data]

Why: a plain in-place replacement leaves the old compressed tail as a gap, and
`tango_extract` rejects that layout because payloads no longer tile. Padding to
the old `compSize` keeps the tiling but the raw deflate stream is then invalid
for a strict decompressor. Insert avoids both. `--in-place` and `--pad` remain
for experiments only. A chapter-3 build with the defaults is byte-identical to
the prototype's explicit `--force-insert --no-pad` (344,023,169 bytes, sha256
`76d58cd6…54b49`). [data]

The build then verifies the replaced entry payload, the entry table, the
shifted offsets and every other payload (`verify_replaced_patch`). Re-extracting
the chapter-3 build compared 20,128 other entries and found no difference from
stock. [data]

## 5. Stock check

`data/stock_packages.json` holds package name -> size + sha256 for the stock
install's `base/*.tangoresource` (29 packages), generated by
`scripts/make_stock_table.py --game-root <stock install>`. The hashes are
metadata about the user's own install, not game content, so the table ships.
`tew_body_swap` has no stock table (it compares against a `--stock-root` at run
time), which is why one was added here. [code; DECISIONS.md]

- First `install` (no backup) refuses a non-stock live package; the message
  names the likely cause (another mod) and `--force-nonstock` overrides.
- With a backup present, `install` and `restore` accept only a live package
  that is stock or matches this tool's install record; a foreign one is refused
  unless `--force-nonstock`. This is what stops a second randomise from
  silently wiping, say, an installed body swap.
- An existing stock backup is reused automatically, with or without
  `--reuse-backup`; a non-stock backup is refused. Backups are never deleted.
- Every successful `install` writes `<pkg>.enemy_randomizer.json` (sha256,
  size, `--new` source, date). It is never deleted automatically, and
  `restore` keeps it.
- `build --chapter` reads the stock backup if present, else the live package,
  and refuses a non-stock source unless `--force-nonstock`.
- `status` reports `stock`, `randomised (ours)` (live matches the record) or
  `non-stock, not ours`, classifies the backup, and notes a stock backup while
  the live package is also stock.

## 6. Tests (2026-12-07)

Offline, against copies in `<dump>\enemy_randomizer_2026-12-07\` (the game
folders were only read): T1 dry-run determinism, T2 seeds 1-5 same-layer and
cross-layer, T3 default build vs prototype flags, T4 entry comparison, T5
install/status/restore on a fake game root, T6 non-stock refusal and override,
T7 `build --chapter` non-stock refusal and override, T8 every chapter with
candidates, T9 fresh copy of all five tools with a new venv, T10 foreign live
package with a stock backup (install and restore refuse; `--force-nonstock`
proceeds), T11 a second seed installed over the first (accepted through the
install record). All passed; T8 built and verified the 11 chapters with
candidates. Details and hashes:
[../experiments/enemy_randomizer_tests_2026-12-07.md](../experiments/enemy_randomizer_tests_2026-12-07.md).

In game [in-game]: the user installed the chapter 3 (`claws_of_the_horde`),
seed 1, same-layer package (`76d58cd6…54b49`) on the live install, played
from chapter start, and restored it: PASS 2026-12-07 (enemies at new spots, no
crash, waves triggered; no T-posing/stuck enemies reported).

## 7. Limits

- Only `idNpcEnemy` is pooled; other enemy classes need class-specific pools
  (ENR-OI-01).
- Scripted play-dead/trap records, the turret and the chainsaw are excluded
  (ENR-OI-02).
- Cross-layer moves can put an enemy in a phase where it was not authored; not
  tested in game (ENR-OI-03).
- Authored positions are assumed valid; no AAS/navmesh check (ENR-OI-04).
- Only placement transforms change; count and type composition stay the same
  (ENR-OI-05).
- Only chapter 3 has been tested in game; the other chapters are offline-only.

## Sources

- `<Command_console>/tew_enemy_randomizer`: `README.md`, `DESIGN.md`,
  `randomize_enemies.py`, `enemy_randomizer_package.py`, `randomizer_config.py`,
  `scripts/make_stock_table.py`, `data/stock_packages.json`.
- Helpers: `tew_map_export/scripts/pkg_entities.py`, `tango_extract.py`;
  `tew_texture_import/scripts/patch_packages.py`.
- Evidence: `<dump>\enemy_randomizer_2026-12-07\` (catalog, stage-2 results).
- Registry: ENR-OI-01 to ENR-OI-05.
