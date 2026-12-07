# Enemy randomiser (offline)

> [!WARNING]
> **Prototype, Epic Games Store version only.**
> This is an experimental tool for the **Epic Games Store** release of
> The Evil Within. It rewrites chapter `.tangoresource` packages. Other
> storefronts, builds or game versions are unsupported.
>
> **Make your own backup of the live chapter package before first use.** The
> installer creates a convenience backup (`*.bak_enemy_randomizer`), but that is
> not a substitute for a copy you keep somewhere else. Close the game before
> installing or restoring. Use at your own risk.

Tools for randomising enemy placements in a TEW chapter by rewriting the
chapter's `.entitysource` table. No live process calls: the game is only
touched when you install a finished package.

This is the `tew_enemy_randomizer` tool in the TEW STEM repository. It reads
its helpers from the sibling folders `tew_map_export\scripts` and
`tew_texture_import\scripts`, so a normal checkout needs no path settings.

## Before you start

- **Prototype**: expect rough edges. Test on a save you can afford to reload.
- **Epic only**: built and tested against the retail Epic build
  (`EvilWithin.exe`, 39,395,328 bytes, SHA-256
  `6310988039DB58FC27DCA9C8E6AC00CB45C898DA38BFCCBB00898FA56DD414DB`).
  This matches the build recorded in the knowledge base. Do not use it on
  another storefront or a different executable build.
- **Back up first**: copy the live chapter package
  (`<GAME_ROOT>\base\<chapter>.tangoresource`) to a separate folder. Keep that
  copy even if the installer creates its own `.bak_enemy_randomizer`.
- **Close the game** before installing or restoring a package.
- The installer refuses while `EvilWithin.exe` is running. On Windows the
  process check fails closed: if the running state cannot be checked, it
  refuses too (`--skip-process-check` overrides). Always verify yourself.

## Configure

`randomizer_config.py` has two settings, both empty by default:

```python
GAME_ROOT = ""              # live install root, for --chapter
TEXTURE_IMPORT_SCRIPTS = ""  # empty: use the sibling tew_texture_import\scripts
```

- `GAME_ROOT`: the **live** install root (the folder containing
  `EvilWithin.exe`). Leave it empty and set the `TEW_GAME_ROOT` environment
  variable instead, as the other tools do; `--chapter` reads it. If both are
  empty, pass full `--pkg` paths. The error message names all three options.
- `TEXTURE_IMPORT_SCRIPTS`: leave it empty to use
  `<repo root>\tew_texture_import\scripts`. Set it only if that tool lives
  somewhere else.

No game install path is stored in the code, so a normal user never edits
`randomizer_config.py`.

## Files

| File | Purpose |
|---|---|
| `randomize_enemies.py` | Parse the chapter entity table, classify enemy records, permute whole-record placements, validate the result, write a new `.entitysource` payload. |
| `enemy_randomizer_package.py` | Build a chapter `.tangoresource` with the new payload, verify the package, install/revert it with a stock backup, report status. |
| `randomizer_config.py` | `GAME_ROOT` and `TEXTURE_IMPORT_SCRIPTS`. |
| `scripts/make_stock_table.py` | Regenerate `data/stock_packages.json` from a stock install. |
| `data/stock_packages.json` | Stock size + sha256 per package, used by the stock check. |
| `LICENSE` | MIT, "The TEW Knowledge authors". |

Generated payloads, packages and JSON reports go to
`<repo root>\dump\enemy_randomizer\` by default (git-ignored; the build
package is ~344 MB). Nothing generated belongs in the tool folder.

## How it works

Each enemy is a complete record: class, `entityDef`, model/sound/weapon block,
layers and transform. The tool **moves the whole record's first transform**
(origin + axis) to another authored enemy position. The type at a spot changes
because a different record now stands there, while every record keeps its own
type data. It also updates the record's optional second transform so the
spawn pose stays consistent.

It never edits the record body, so the undecoded schema block is untouched.

Default pool:

- class `idNpcEnemy`;
- excludes `fall_corps_trap_*`;
- excludes records on a `play_dead` layer;
- excludes `00_turret_gun`;
- excludes other enemy classes (`idEnemy0600_Zombie`, Boxman, Chainsaw, etc.).

Default grouping is **same layer set**: enemies only move within the same
layer/phase group. `--cross-layer` puts all candidates in one pool.

The entity-table entry is found by content (version 5 header plus
`idWorldspawn`), not by its package name, and the tool uses that entry's real
name. `--entry` overrides it.

## Stock check

`data/stock_packages.json` records size and sha256 for the packages of a stock
install. The tool uses it to avoid stacking on another mod:

- **First install** (no backup yet) refuses unless the live package is stock.
  The message names the likely cause (another mod installed) and
  `--force-nonstock` overrides.
- **With a backup present**, `install` and `restore` go ahead only if the live
  package is stock or matches this tool's install record (below). A foreign
  live package is refused with the same "another mod installed?" message;
  `--force-nonstock` overrides.
- **An existing backup** is reused automatically when it is stock, with or
  without `--reuse-backup`. A non-stock backup is always refused: restoring it
  would not return the chapter to stock. Backups are never deleted
  automatically.
- **Install record**: every successful `install` writes
  `<pkg>.enemy_randomizer.json` next to the package: installed sha256, size,
  the `--new` source path and the date. It is never deleted automatically. If
  you remove it, `status` can no longer tell this tool's install from another
  mod's.
- **`build --chapter`** reads the stock backup when one exists, otherwise the
  live package, and refuses a non-stock source unless `--force-nonstock`.
- **`status`** says `stock`, `randomised (ours)` or `non-stock, not ours`,
  classifies the backup, shows the install record, and notes when a stock
  backup is present while the live package is also stock.

The hashes are metadata about your own install, not game content. Regenerate
the table for another build with:

```powershell
python .\scripts\make_stock_table.py --game-root "<stock install>"
```

## Do not combine with other mods on the same chapter

`tew_body_swap`, `tew_texture_import` and this tool all patch chapter packages.
Installing one over another mixes their changes, and a later restore can undo
the other mod. Before installing:

1. run `status` on the chapter;
2. if it is not `stock`, restore the other mod first (or use a separate copy of
   the game);
3. keep the stock backup of each tool separate.

The stock check refuses a non-stock package by default. With a backup present,
the install record lets the tool tell its own randomised package from another
mod's (`status`: `randomised (ours)` or `non-stock, not ours`). Do not bypass
the check with `--force-nonstock` unless you know exactly which mod is already
there.

## Quick start (chapter 3)

Run from the tool folder. These examples use the `--pkg` route:

```powershell
$Game = "<GAME_ROOT>"          # the install you play
$Pkg  = "$Game\base\claws_of_the_horde.tangoresource"
$Work = "<repo root>\dump\enemy_randomizer"
$New  = "$Work\claws_of_the_horde_seed1.tangoresource"
```

If `TEW_GAME_ROOT` is set, `--chapter claws_of_the_horde` can replace
`--pkg "$Pkg"` in every command (see [Chapter mode](#chapter-mode)).

### 1. Inspect the records

```powershell
python .\randomize_enemies.py catalog --pkg "$Pkg" --json "$Work\ch3_catalog.json"
```

### 2. Dry run / write payload

The dry run reads the package you give it. Use a stock package (or the stock
backup) so permutations do not stack:

```powershell
python .\randomize_enemies.py dry-run --pkg "$Pkg" --seed 1 --write-payload "$Work\claws_of_the_horde_seed1.entitysource" --json "$Work\ch3_seed1.json"
```

Add `--cross-layer` to mix the layer/phase groups.

### 3. Build the package

```powershell
python .\enemy_randomizer_package.py build --pkg "$Pkg" --payload "$Work\claws_of_the_horde_seed1.entitysource" --out "$New"
```

The default build mode inserts the new stream and shifts later payloads
(`--in-place` and `--pad` are experiments). The build verifies the entry
payload, the entry table, shifted offsets and every other payload before it
writes the output file.

### 4. Install (game must be closed)

```powershell
python .\enemy_randomizer_package.py install --pkg "$Pkg" --new "$New"
```

The first install creates `claws_of_the_horde.tangoresource.bak_enemy_randomizer`
and requires the live package to be stock. An existing stock backup is reused
automatically (no `--reuse-backup` needed); a non-stock backup is refused.
With a backup present, the live package must be stock or match the install
record, so another mod on the chapter is refused unless `--force-nonstock`.
Each successful install writes `claws_of_the_horde.tangoresource.enemy_randomizer.json`.
The installer refuses if `EvilWithin.exe` is running.

### 5. Check or restore

```powershell
python .\enemy_randomizer_package.py status --pkg "$Pkg"
python .\enemy_randomizer_package.py restore --pkg "$Pkg"
```

## Chapter mode

Instead of `--pkg`, set the game root once and use `--chapter`:

```powershell
$env:TEW_GAME_ROOT = "<GAME_ROOT>"     # or set GAME_ROOT in randomizer_config.py
python .\enemy_randomizer_package.py install --chapter claws_of_the_horde --new "$New"
```

`build --chapter` reads the stock backup automatically if it exists, otherwise
the live package, and refuses a non-stock source.

`--entry "generated/maps/root/chapter/<map>.entitysource"` overrides the
content lookup if you ever need to.

## Cross-layer

`--cross-layer` puts all eligible records in one group, so a `villagebase`
record can take a `vil_last_half` position and vice versa. This mixes phases;
test for stuck enemies or waves that no longer make sense. Same-layer is the
safe default.

## Seeds

The seed is the layout. Re-roll with another seed, e.g. `--seed 2`. Build from
the stock backup each time. Do not build from the currently installed
randomised package unless you intentionally want to stack permutations.

## Limitations

- Only the placement transform changes; enemy count and type composition stay
  the same.
- Scripted play-dead/trap records, the turret and the chainsaw are excluded.
- Cross-layer moves can put an enemy in a phase where it was not authored.
- Authored positions are assumed valid for `idNpcEnemy`; the tool does not
  query the AAS navmesh. Large/special enemies need a class-specific pool.
- Other enemy classes are not enabled yet.

## Safety

- `catalog` and `dry-run` are read-only with respect to the game packages.
- `build` writes a new file; it does not touch the live package.
- `install` is the only live write. It backs up the stock package once, swaps
  atomically, and refuses while the game is running.
- `restore` copies the stock backup back.
- **Prototype:** no warranty. Keep an independent copy of the original package
  and test on a save you can reload.
- **Epic Games Store build only.** Do not use this on another storefront or a
  different executable build.
