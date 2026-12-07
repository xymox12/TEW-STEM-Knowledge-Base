# Design notes

> **Prototype, Epic Games Store version only.** The tool rewrites chapter
> `.tangoresource` packages. Back up the live chapter package before first use;
> the installer's backup is a convenience, not a substitute. Close the game
> before installing.

## Configuration

`randomizer_config.py` holds two machine-specific settings:

- `randomizer_config.GAME_ROOT` — live game install root, empty by default.
  The `--chapter` options resolve `<GAME_ROOT>\base\<chapter>.tangoresource`.
  When the file value is empty it falls back to the `TEW_GAME_ROOT`
  environment variable, as the other tools do. With both empty, callers must
  pass full `--pkg` paths.
- `TEXTURE_IMPORT_SCRIPTS` — folder containing `patch_packages.py` from
  `tew_texture_import`, used by the package builder. Empty by default: the
  builder then uses the sibling `<repo root>\tew_texture_import\scripts`.

No game install path is hardcoded in the Python scripts. The docs tell the user
to update `randomizer_config.GAME_ROOT` before using `--chapter`.

## Why offline record permutation

The chapter `.entitysource` stores a complete entity record per map entity:
class, origin, axis, name, `entityDef`, a schema/resource block and an optional
second transform. The block after `entityDef` is not fully decoded, and it
carries type-specific model/fx/sound/weapon references. Swapping only the
`entityDef` string would leave that block pointing at the old type.

The safe unit is therefore the **whole record**. Moving a record's transform to
another authored enemy position changes which record stands there, without
touching its type block. The engine sees a coherent enemy of its
original type at a valid authored point.

## Record offsets used

For a record whose class starts at `offset`:

```text
class_len   u32 LE at offset
base        offset + 4 + class_len          # first byte after the class string
origin      3 x f32 BE at base
axis        9 x f32 BE at base + 12         # row-major
name_len    u32 LE at base + 48
name        bytes at base + 52, length name_len
header_end  base + 53 + name_len

entityDef:  u32 LE 9, "entityDef", u32 LE value_len, value
tag         u32 BE immediately after the entityDef value
if tag == 2:
    second origin   3 x f32 BE
    second axis     9 x f32 BE
```

The tool patches origin/axis in place (same byte count). For the second
transform it preserves the authored spawn-pose offset relative to the first
transform and sets the second axis to the new first axis.

## Pools and grouping

- Candidate class: `idNpcEnemy`.
- Excluded by name: `fall_corps_trap_*`.
- Excluded by layer: any `play_dead` layer.
- Excluded by `entityDef`: `00_turret_gun`.
- Other classes are excluded for now (they have different sizes/AI and need
  class-specific pools).

Same-layer grouping uses the exact sorted layer list as the group key.
`--cross-layer` collapses all candidates into one group.

The permutation is a derangement when possible, so no record keeps its own
transform in a group with more than one member.

## Payload validation

After mutating a bytearray copy, the tool re-runs `pkg_entities.decode_payload`
and checks:

- record count unchanged;
- zero undecoded records;
- every moved record's decoded `origin_render` equals the planned origin;
- every second transform parses and matches the planned values.

No package file is written during this step.

## Package build

The package writer is `patch_packages.build_replaced_bytes` from the
texture-import repo.

The entity-table entry is found by content (version 5 header plus
`idWorldspawn`), exactly as in `randomize_enemies.py`, and the entry's real
package name is used. `--entry` overrides it. The old prototype built the name
from the chapter name (`generated/maps/root/chapter/<map>.entitysource`), which
is only correct while the package index happens to agree.

A plain in-place replacement leaves the old compressed tail as a gap.
`tango_extract` rejects that layout because payloads no longer tile. Padding
the new stream to the old `compSize` keeps the tiling but makes the raw deflate
stream invalid for a strict decompressor. Insert is therefore the **default**
(the prototype's `--force-insert --no-pad`):

- the new compressed stream is inserted at the old offset;
- all later payload offsets are shifted by the size delta;
- `dataDirOffset` and the entry table are rewritten;
- the file shrinks when the new stream is smaller.

`--in-place` (no padding, gap) and `--pad` (old slot, zero tail) remain for
experiments only.

The writer then verifies the entry payload, the entry table and every other
payload (`verify_replaced_patch`).

## Stock check

`install` and `build --chapter` must not stack on another mod. The stock
identity of a package comes from `data/stock_packages.json`:
package name -> size + sha256, generated from a stock install's
`base\*.tangoresource` by `scripts/make_stock_table.py`. The hashes are
metadata about the user's own install, not game content, so the table is
shipped. `tew_body_swap` has no stock table; it compares with a `--stock-root`
passed at run time.

- First `install` (no backup yet) refuses unless the live package is stock.
  The message names the likely cause (another mod installed) and
  `--force-nonstock` overrides.
- With a backup present, `install` and `restore` refuse a live package that is
  neither stock nor this tool's own install (checked against the sidecar
  below), unless `--force-nonstock`. This stops them overwriting another
  tool's mod on the chapter.
- An existing **backup** is checked: a stock one is reused automatically (with
  or without `--reuse-backup`); a non-stock one is refused (no override:
  restoring it would not return the chapter to stock). Backups are never
  deleted automatically.
- **Install record**: every successful `install` writes
  `<pkg>.enemy_randomizer.json` with the installed sha256, size, the `--new`
  source path and the date. It is never deleted automatically; `restore` keeps
  it. Without it the live package can only be recognised as stock.
- `build --chapter` reads the stock backup when one exists, otherwise the live
  package, and refuses a non-stock source unless `--force-nonstock`.
- A package that is not in the table (another build, a DLC) counts as unknown
  and is refused the same way.
- `status` prints `stock`, `randomised (ours)` (live matches the sidecar) or
  `non-stock, not ours`, plus the sidecar and the backup's classification.

## Install and backup

- First `install` copies the live package to
  `<package>.bak_enemy_randomizer` and then atomically replaces the live file.
- An existing **stock** backup is reused automatically, with or without
  `--reuse-backup`; the live package may be stock or this tool's own
  randomised package (sidecar). A non-stock backup is refused. Backups are
  never deleted automatically.
- After a successful install the sidecar `<package>.enemy_randomizer.json` is
  written atomically. It records what is installed so a later install or
  restore can tell it from another mod.
- The installer checks for `EvilWithin.exe` with `tasklist` and refuses while
  the game is running. On Windows the check **fails closed**: if `tasklist`
  cannot run or fails, it refuses too. `--skip-process-check` is the explicit
  override. On other platforms the check is a no-op.
- `restore` copies the stock backup back through the same atomic temp-file
  path.

## Known limits / future work

- Enable class-specific pools for `idEnemy0600_Zombie`, `idEnemy0610_MiniZombie`,
  Boxman, Trauma, Chainsaw and others, grouped by class/size.
- Add an option to include the scripted/trap/turret records.
- Add composition changes by grafting a whole record body from a template
  record (not just moving transforms).
- Extend the same workflow to every chapter and add a batch report/install.
- A live `Spawn`-style randomiser remains a separate, riskier route; the
  offline package path is deterministic and reversible.
