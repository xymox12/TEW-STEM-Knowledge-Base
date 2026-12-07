# Enemy randomiser: checkpoint reports (2026-12-07)

Tool: `<Command_console>\tew_enemy_randomizer`. Stage 1 (move and fix) and
Stage 2 (offline tests) reports as sent, verbatim. The in-game result and the
post-test fixes are recorded in
[../experiments/enemy_randomizer_tests_2026-12-07.md](../experiments/enemy_randomizer_tests_2026-12-07.md);
in game [in-game]: chapter 3 seed-1 same-layer PASS 2026-12-07.

## Checkpoint 1

### What changed, per file

Compared with the prototype (`git diff --no-index --stat` on the copied folder):

| File | Change |
|---|---|
| `randomizer_config.py` | `TEXTURE_IMPORT_SCRIPTS` is now `""` (was `D:\games\TEW_STEM\tew_texture_import\scripts`); comment says the sibling `tew_texture_import\scripts` is used. `GAME_ROOT` stays empty. |
| `randomize_enemies.py` | `find_entity_payload` now delegates to `pkg_entities.find_entity_entry` (content signature + short peek instead of fully decompressing every entry). Same API and result; it is the single lookup. |
| `enemy_randomizer_package.py` | Entry found by content and its real name used (`--entry` still overrides); insert is the default (`--in-place`, `--pad` opt out); stock table checks for first install, `--reuse-backup` backup and `build --chapter`, with `--force-nonstock`; `status` classification; `game_running()` fails closed on Windows with `--skip-process-check`; corrected build comment. |
| `README.md` | Rewritten for `tew_enemy_randomizer` in TEW STEM: sibling helper paths, `dump\enemy_randomizer` work folder, new build defaults, stock check, "Do not combine with other mods on the same chapter", `--skip-process-check`. Prototype and Epic-only warnings kept. |
| `DESIGN.md` | Typo "changes which while record stands there" → "changes which record stands there"; entry-by-content; insert as default mode; new stock-check section; fail-closed process check; sibling texture-scripts default. |
| `.gitignore` | Ignores `work/`, `dump/`, `state/`, `*.entitysource`, `*.tangoresource`, `*.bak_enemy_randomizer`, temp install files, and all `*.json` except `data/stock_packages.json`. |
| `LICENSE` | New, byte-identical to `tew_body_swap\LICENSE` (MIT, "The TEW Knowledge authors"; both sha256 `1771EB7C…E3755F`). |
| `data/stock_packages.json` | New: 29 base packages → size + sha256. |
| `scripts/make_stock_table.py` | New: regenerates that table from `--game-root`. |

Work folder decision: I moved the documented default to `<repo root>\dump\enemy_randomizer` rather than adding `work/`. `dump/` is already ignored at the root and is this repo's standard work folder, so game-derived files stay out of the tool folder. `git check-ignore -v` confirms:

```
tew_enemy_randomizer/.gitignore:10:dump/  .../dump/enemy_randomizer/ch3_catalog.json
tew_enemy_randomizer/.gitignore:12:*.entitysource  .../claws_of_the_horde_seed1.entitysource
tew_enemy_randomizer/.gitignore:9:work/  .../work/x.tangoresource
data/stock_packages.json: NOT ignored (shipped)
```

### The 14 chapter packages (stock install)

```
chapter                       entry  records  undec  idNpcEnemy  candidates  layer groups
an_emergency_call               23    12243     0        0           0           0
remnants                        25     8138     0       57          57           8
claws_of_the_horde              27     5431     0       26          21           3
inner_recesses                  29    13908     0       75          75          15
losing_grip_on_ourselves        31    12479     0      166         159           8
the_keeper                      33     8127     0        3           3           1
a_planted_seed_will_grow        35     5186     0        0           0           0
the_cruelest_intentions         37    21142     0       39          39           6
the_craftsmans_tools            39     8578     0       45          45           4
reunion                         41    11024     0      139         125          10
the_ride                        43     6584     0       15           3           1
casualties                      45    10434     0       16          16           3
ulterior_motives                47     8878     0       23          23           4
an_evil_within                  49    13248     0       25          25           1
```

Entry names: every package has `generated/maps/root/chapter/<package>.entitysource`, exactly as expected. **None flagged.** Full per-package data (entry index/name, payload sha256, group keys and sizes) is in `dump\enemy_randomizer_2026-12-07\catalog_14.json`. Undecoded records: 0 in all 14.

### Stock-check design

`tew_body_swap` has no stock hash table (it compares against a `--stock-root` given at run time), so I added one: `data/stock_packages.json`, generated from `<stock install>\base\*.tangoresource` by `scripts/make_stock_table.py` (29 packages, size + sha256). Shipping it is fine: DECISIONS.md forbids game-derived content, and hashes are metadata about the user's own install, not game content (the exe hash is already published in the README).

- **First `install`** (no backup): refuses unless the live package is stock. Message names the likely cause (another mod installed) and `--force-nonstock` overrides.
- **`--reuse-backup`**: the backup must be stock; a non-stock backup is refused with no override (restoring it would not return the chapter to stock).
- **`build --chapter`**: reads the stock backup if present, else the live package; refuses a non-stock source unless `--force-nonstock`.
- **Unknown package** (not in the table: other build/DLC) is refused like non-stock.
- **`status`**: `stock`, `randomised (backup present)` or `unknown/non-stock`, plus the backup's classification.

### Evidence from the fix pass (pre-checks, not the Stage 2 table)

- Path resolution with untouched config: `MAP_SCRIPTS = D:\games\TEW_STEM\tew_map_export\scripts`, `TEXTURE_SCRIPTS = ['D:\games\TEW_STEM\tew_texture_import\scripts']`.
- `dry-run` chapter 3 seed 1, twice: payload sha256 `ee2db9eeef7f947c16f76b8c575a911e06c1e0b8e84cc89b5511dde579add9f2` both times, `validate: OK`.
- New default build: 344,023,169 bytes, sha256 `76d58cd60b87355984db389757026938e33682b2fcdd03fef1c9aa16ffc54b49`. The prototype with `--force-insert --no-pad` on the same payload: same sha256, byte-identical.
- Sandbox copy of stock chapter 3 (`fde78ec8…65ff1`): `status` = stock → `install` created backup → `status` = randomised, backup stock → `restore` → live back to `fde78ec8…65ff1`.
- One byte flipped (`7ea3e460…4fdb0`): `install` refused with the "another mod" message; `--force-nonstock` proceeded. `--reuse-backup` on that non-stock backup was refused.
- `game_running()` with `tasklist` raising → `True`; normal no-game output → `False`; nonzero exit → `True`.
- Exe check: measured 39,395,328 bytes, SHA-256 `6310988039DB58FC27DCA9C8E6AC00CB45C898DA38BFCCBB00898FA56DD414DB`. It agrees with the KB build note's size/build and with the README prefix; the prototype README's full hash matches exactly.

### Could not do / deferred

- No blockers. T1–T9 are not run as a table yet (Stage 2). `build --chapter` was checked to the point of source resolution and stock classification (stock backup classified `stock`; non-stock backup classified `non-stock`), but the end-to-end non-stock build refusal is T7.
- The root `README.md` still says "Four Python tools" and does not list this tool; I left it for Stage 3/owner review rather than touching the release README twice.
- My run of the prototype created a `__pycache__` in the prototype folder; I moved it to `dump\enemy_randomizer_2026-12-07\_to_delete\prototype_pycache`, so the prototype folder is unchanged.

### git status (TEW_STEM)

```
?? tew_enemy_randomizer/
```

Waiting for your go-ahead before Stage 2.

## Checkpoint 2

### .gitignore narrowed (BOM removed)

The file now ignores only output folders and generated report names; `data/stock_packages.json` and any future `data/*.json` or config JSON stay trackable. The UTF-8 BOM (`EF BB BF`) is gone (file now starts `23 20`).

```text
tew_enemy_randomizer/.gitignore:10:dump/            .../dump/enemy_randomizer/ch3_catalog.json
tew_enemy_randomizer/.gitignore:19:*_catalog.json   .../ch3_catalog.json
tew_enemy_randomizer/.gitignore:20:*_seed*.json     .../ch3_seed1.json
tew_enemy_randomizer/.gitignore:21:*_report.json    .../ch3_report.json
tew_enemy_randomizer/.gitignore:12:*.entitysource   .../claws_of_the_horde_seed1.entitysource
tew_enemy_randomizer/.gitignore:9:work/             .../work/x.tangoresource

config.json ignored? False        data/stock_packages.json ignored? False
```

### Stage 2 test table

| # | Test | Result |
|---|---|---|
| T1 | `dry-run` ch3, seed 1, twice | **PASS**: payload sha256 identical both times `ee2db9eeef7f947c…dd9f2`; validation OK both |
| T2 | seeds 1–5, same-layer and `--cross-layer` | **PASS**: 10/10 validate; 0 fixed points in any group of 2+ |
| T3 | `build` ch3 seed 1, new defaults vs prototype `--force-insert --no-pad` | **PASS**: byte-identical, 344,023,169 B, sha256 `76d58cd6…54b49` |
| T4 | Re-extract T3 package, compare all other entries | **PASS**: entity entry 27 skipped; 20,128 other entries byte-identical |
| T5 | install/status/restore on a copy in a fake `<GAME_ROOT>\base\` | **PASS**: stock `fde78ec8…65ff1` → backup created → status `randomised (backup present)` → restore → stock `fde78ec8…65ff1` |
| T6 | install on non-stock copy (one byte flipped) | **PASS**: refused with the "another mod" message; `--force-nonstock` installed; `--reuse-backup` refused the non-stock backup |
| T7 | `build --chapter` with a non-stock source | **PASS**: refused, no output written; `--force-nonstock` built 344,023,169 B `e9ba1d31…57fc` |
| T8 | dry-run + build every other chapter with candidates | **PASS**: 11/11 built and verified (table below) |
| T9 | fresh copy of all five tools, new venv, untouched config | **PASS**: `catalog --pkg <stock ch3>` exit 0 with no setup |

The two zero-candidate chapters are **no candidates, by design** (the pool is `idNpcEnemy` only), not failures:

| Chapter | Records | Enemy classes present |
|---|---|---|
| `an_emergency_call` | 12,243 | `idEnemy1100_Chainsaw` 4, `idTarget_EnemyInstruction` 1 |
| `a_planted_seed_will_grow` | 5,186 | `idEnemy0610_MiniZombie` 53, `idEnemy0600_Zombie` 8, `idTarget_EnemyInstruction` 2, `idEnemy8801_Alpha1_Cave` 1 |

These class counts are carried into the Stage 3 open-items row for other enemy classes.

### Hashes for every output

T2 (all payloads 4,384,308 bytes):

```text
same  seed 1 ee2db9eeef7f947c16f76b8c575a911e06c1e0b8e84cc89b5511dde579add9f2
same  seed 2 88f6e8c51ac9f2a305ff68ce4c4a69786efc1221a332a139ac4593c69a28c3f5
same  seed 3 40d87d8d1155d4a1ad9d91502b6a6b9462f77fb98c7a50dd98a9bc9f1c0bae6e
same  seed 4 b97ed1c3c5862ff26191391352ae44dd1f5b225c6ed5a66bc6af100fd824243f
same  seed 5 20a74920539b3bfa1c2b677058e1c0997734da772de50ca21dbcbd6c7a888c6b
cross seed 1 c5e9325878c5f36ac6869e2128ed66b65516e3a9c7335119e3a99afba7300960
cross seed 2 25f0aa2981ee7062c3a16cd0e6321cd9ff7f9231f9788c7f1dca232abea5979d
cross seed 3 2b3957a48958f78b2b9043e7d54c20d54ef38404561d26f841bf4d5a0e08d1ea
cross seed 4 c9b8b3779d634fc2d48919f18d7f0b7a744344ce38e2f9d17e985377e0583e41
cross seed 5 0b8da2950e607ae8f444d11cfa08f52090975740d36bba869877f149fa4c64a0
```

T8 (`payload size / sha256`, `package size / sha256`):

```text
chapter                     payload B  payload sha256                                                    package B   package sha256
an_evil_within               10257985  da3536b7a4c28360be664613e167118d063354b47fb28f0f4b098f2da7f8065d   576799777  95e41909a4e73f7af12d0eef8813b660493ed559b777a0b2534b4a061b2805a3
casualties                    8189531  f647fcad0c931fe6ef2277f82290fb59c1de8eabf5df9d7d02330ef501b7b3a2   355120946  220ce33bb045fe03c38e64e578337c5855d2557c43599d76489ba58a8d95059c
inner_recesses              11151896  98fd1b024621314a8a03cabf7abe362de69f93eb93587ac68f9bad922a732549   500015699  0f10c8572dc13c4a0711b2245564d67a90e686abd22b39278a222f61ac6f5af3
losing_grip_on_ourselves     9899845  286548347031f07a281b9c137be91ab1dc5a0ac8289298521dd8561592d77e40   496397241  7905213f282735b94e7b61121f3fa4d5dd0586f7c552f63e0efba4a632069609
remnants                    6399495  2907d8c3f9d4e02de60302a7f6603b0c86f7c31b1295fd70a5e5b50fda9918b4   395458987  e6cb9b053ad2139544c56d2fca98726930aae5d1cc19f51a4fb8e2b6c6edfaf0
reunion                     9120075  79b067f18068b1a3abb75e2d87ecdc97e91ac470d44f321d8bad9347c8eb750c   425963353  17db019f1c9125ecac5b5331922de3477248529f2d20953bb44759a4a4a151b8
the_craftsmans_tools        6913990  66750e22179cfd449f878224a2940be2ba7f779394fded11166ea62ea7c1862f   456912987  20ea99c91f7cf1193b54bd2fbf1a56b0d0c5c96814271925c1bedbd855823081
the_cruelest_intentions     16623989  04c7bc7147486ecb70c76a61a48e8fc6907f2d351dcdc541adf0238794bde8cf   468339188  e6dddb24545d313ca9cbcb81114988160553f225d0f646b667832f59afd5344e
the_keeper                  6611384  f7d6d28b76c2b2ee5ecb22945249ab7b4f94e90949d1f64e27d2d82b95078e02   385642824  4c97ec2ced39b4007a45e5ba9c8a8ed8db6f79ff2b5cae329e7658d8b10e9c1a
the_ride                    5769000  8643a2c1cc74756df013f097dfedc27ae03b123b976bee4902ee01026300738a   328274639  a61cc7ed0e7a1730843888bc4c80ec2d28440574262f9416c6710f2cd8fa63ca
ulterior_motives            7002486  71b02362651a22463b0682afbdce5c6fa2db3bf765593a351c74ff415eba696d   363587052  65012aac594dea95a6271e892f9136c18bf20b44ed313f37905315e9efb29eb9
```

Key single outputs: T1/T2 seed-1 payload `ee2db9ee…dd9f2` (4,384,308 B); T3 package `76d58cd6…54b49` (344,023,169 B); T5 stock/restored `fde78ec8…65ff1`; T6 flipped copy `7ea3e460…4fdb0`; T7 forced build `e9ba1d31…57fc` (344,023,169 B). Full per-test JSON is in `stage2\t1_t2_results.json`, `t3_t4_results.json` and `t8_results.json`.

### In-game test sheet (chapter 3, seed 1, same-layer)

Package to install: `<dump>\stage2\t3\new_default.tangoresource`, 344,023,169 bytes, sha256 `76d58cd60b87355984db389757026938e33682b2fcdd03fef1c9aa16ffc54b49`.

First set `GAME_ROOT` in `randomizer_config.py` to your **live** install (or use `--pkg`), back up the chapter package yourself, and close the game.

```powershell
cd <TEW_STEM>\tew_enemy_randomizer

# before: expect "state : stock"
python .\enemy_randomizer_package.py status --chapter claws_of_the_horde

python .\enemy_randomizer_package.py install --chapter claws_of_the_horde --new "<dump>\stage2\t3\new_default.tangoresource"

# expect "state : randomised (backup present)", backup classified stock
python .\enemy_randomizer_package.py status --chapter claws_of_the_horde

# after testing, expect "state : stock" with sha256 fde78ec8...65ff1
python .\enemy_randomizer_package.py restore --chapter claws_of_the_horde
```

What to look for in game (chapter 3, Claws of the Horde): enemies appear at new spots (positions permuted among authored enemy spots), no T-posing, no stuck or frozen enemies, no crash on chapter load, waves still trigger. Then restore and confirm `status` shows `stock`.

No blockers. Stage 3 is on hold until your in-game result.
