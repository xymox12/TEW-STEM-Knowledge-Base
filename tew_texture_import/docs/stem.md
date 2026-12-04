# STEM commands

STEM is the Shader, Topology and Environment Modding toolkit.

One entry point, `stem`, run from `tew_texture_import` with `env.ps1` loaded first.
It only calls the existing scripts; the game logic is unchanged.

| Command | What it does | Writes to the game? |
|---|---|---|
| `.\stem doctor` | Setup check (Python, packages, game build, paths, game running) | No |
| `.\stem new <look>` | Copies `stem\looks\_template` to `stem\looks\<look>` | No |
| `.\stem check <look>` | Checks each sheet present (`clothes`, `hair`, `beard`, `face`) is a PNG and matches the template size. Any part may be left out | No |
| `.\stem build <look>` | Check, copy sheets to `stem\build\<look>`, build the clothes fast-route payload and the ship tiles (about 9 minutes, reads the stock atlas) | No |
| `.\stem test <look> [--parts clothes,hair,beard,face,boots]` | Sets the fast route for the parts (test chapter 5). Boots: the test route (`boots_route.py`), a lit sheet on Sebastian's boots | Yes, game files and loose files |
| `.\stem loose_mode` | Runs `loose_mode.py enable`; do this at the main menu each session | Yes, game memory |
| `.\stem ship <look> [--yes]` | Writes the install profile into `build\<look>\profile.json`, preflight, then permanent install | Yes |
| `.\stem templates [--force]` | Makes `stem\templates\hair`, `beard` and `boots` (from the survey seed, `TEW_BOOTS_SEED`) and fills `looks\_template`. Clothes not yet. Read only. | No |
| `.\stem status` | Reports the state of the ship and fast routes | No |
| `.\stem coat <action>` | Chapter 1 raincoat route (`coat_route.py`): `status`, `plan`, `build`, `verify`, `install`, `uninstall`, `update-texture --png/--wet/--normal`. See `docs\coat_route.md` | Yes, game files (game closed) |
| `.\stem longcoat <action>` | Coat model (`pl0020_route.py`): `status`, `build`, `apply/remove --feature boots\|coat [--packages ch1\|all]`, `sheet --png`. See `docs\pl0020_route.md` | Yes, game files (game closed) |
| `.\stem shoes <action>` | Leather shoes on the default Sebastian model (`shoes_route.py`): `status`, `apply`, `remove` `[--packages ch1\|all]`. See Shoes below | Yes, game files (game closed) |
| `.\stem uninstall` | Restores everything STEM touched, back to stock, then lists any package or atlas that still differs from the stock reference | Yes |

## Layout and setup

The repository runs from any folder.

| Folder or file | In git? | What it holds |
|---|---|---|
| `scripts\`, `lib\`, `shaders\`, `profiles\`, `docs\` | Yes | Code and documents |
| `local\` | No | Your artwork, sources derived from the game (coat and boots shaders and materials), the `stem` workspace, character inventory |
| `env.local.ps1` | No | This machine's paths (copy `env.example.ps1`) |
| `TEW_WORK` folder | No | Install ledgers, stock hashes and backups. Do not change it while anything is installed |

On a fresh clone: make the `.venv`, install `requirements.txt`, write `env.local.ps1`, then run
`python scripts\make_placeholders.py` for checker images where artwork is missing.

Not yet rebuildable from a user's own game, so these do not work on a fresh clone: the coat set and
coat shader (`local\coat`), the boots shader source (`local\pl0020\sebtools_port`) and the character
inventory (`local\characters`).

## Making a look

1. `.\stem new my_look`
2. Paint over the sheets in `stem\looks\my_look\`.
3. `.\stem check my_look`, then `.\stem build my_look`.
4. `.\stem test my_look`, start the game, run `.\stem loose_mode` at the main menu, load chapter 5.
5. Repeat from step 2.
6. When happy, `.\stem build my_look` (ship tiles), then `.\stem ship my_look`. Ship writes its own profile.

## Not built yet

- Clothes template: the stock clothes sheet is in the virtual-texture atlas, so it needs the page decoder. Hair and beard templates come from `stem templates`.
- Template UV check: the mask check against the in-game UVs is recorded as not run in `info.json`.
- Ship installs clothes C only. install_mod's `clothes_tiles_only` profile key does this; `clothes_damage_c` keeps the old behaviour (clothes C and damage C).
- Ship is not tested. Preflight is the first check.
- Face in ship: `face.png` tests through the head shader probe (`.\stem test`). `stem ship` has no face route yet; the B7 head route needs a head mask and profile edits that STEM doesn't write.
- Ship installs clothes (atlas route, `install_mod`), hair and beard (package payloads, `patch_packages`, the route proven in game). Face is not shipped. A look needs at least one of clothes, hair or beard.
- `stem build` makes the hair and beard payloads from their sheets, reading the stock install only.
- Spec and shine editing: waits for the encoder in the 22 November note.
- Boots ship: not built. The test route is built (`docs/shoes_findings.md`, route a): it needs a new decl entry in a package, and `patch_packages` can only replace existing entries. Until that tooling exists, boots are test-only. Chapter 5 (inner_recesses) only; other chapters need their own model patch (see the findings doc).

## Status (2026-11-30)

- `stem test tweed` works in game: clothes (shader route), hair and beard (loose files) show the tweed look in chapter 5 after `stem loose_mode` at the main menu. Confirmed by the owner.
- `stem templates` made hair and beard templates from `inner_recesses`. All 21 stock copies decode to the same picture.
- Not yet confirmed: `stem ship tweed` (preflight, self-test, install) and `stem uninstall` on a real install.
- Clothes template and face in ship: not done.

## Boots (test route, 2026-12-01)

`.\stem test <look> --parts boots` reads `<look>\boots.png` (2048, the tools sheet layout). It runs
`boots_route.py apply`: four draws of Sebastian's boots in chapter 5 point at a new decl
(`pl0000_shoes_c_ng`), which uses the plain `_onlyvmtrs` program with `shaders/boots_lit_single.hlsl`
and a loose `pl0000_shoes.bimage`. The same sheet and decl also cover the belt, holster and pouches (`holster`) and the vest buttons (`buttons`), by default. `--surfaces boots` keeps those stock. The template is now the full stock tools sheet, so the belt keeps its art. Other characters stay stock.

- Installed already: a second `stem test` only replaces the sheet (no game write).
- Undo: `.\stem uninstall` (boots first, then the package patches). Each side accepts the other's
  bytes, so the order is not fatal. Stock backups: `TEW_WORK\package_backup`.
- Boots and hair/beard can share `inner_recesses`. `patch_packages` now keeps the pristine backup as
  the original, accepts companion hashes from boots, and continues past a refused package
  (REFUSED lines, exit 1).
- Not yet tested in game for this version. The boots probe (`boots_probe.py`) must be uninstalled
  first; `boots_route.py` refuses to apply over it.
- Loose files: the decl and sheet are loose. Loose serving may already be on in this install; check
  before relying on it for ship.

## Shoes (default Sebastian model, 2026-12-04)

`.\stem shoes apply` points the boot draws of `pl0000_ng.bmd6model` at `pl0000_shoes_c_ng` in the 15
packages that hold the model, and copies the loose decl, sheet and matte program from `local\shoes`
(git-ignored, derived from the game, so a fresh clone does not have them). `.\stem shoes remove` puts the
model entry back to stock, backs up and deletes the loose files, and also undoes the earlier hand-made
patch, including its chapter 1 part in `pl0020_ng.bmd6model`. It needs no install record: it compares
each model entry with the states built from the stock reference, and refuses an unknown one.

`.\stem uninstall` runs the shoes removal first. At the end it compares every package and atlas with
the stock reference (by size and time, then by hash) and lists what still differs. It also lists loose
files that the stock reference lacks.

Tested on copies of the packages on 2026-12-04; not yet run against the live game or checked in game.

## Coat (chapter 1 raincoat, 2026-12-03)

`.\stem coat` installs the coat-only albedo program (`lppalbedocharacterwithspec_sebcoat`), the coat decl and the dry and wet sheets as loose files. Commands, installed files and findings are in `docs\coat_route.md`.
