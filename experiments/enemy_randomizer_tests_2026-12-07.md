# Enemy randomiser tests (2026-12-07)

Tool: `<Command_console>\tew_enemy_randomizer` (prototype). Work and outputs:
`<dump>\enemy_randomizer_2026-12-07\`. The stock install was only read; every
install/restore ran on package copies in fake game roots under the dump folder.
Python 3.13.17 on Windows.

## In game [in-game]

User, 2026-12-07: chapter 3 `claws_of_the_horde`, seed 1, same-layer package
sha256 `76d58cd60b87355984db389757026938e33682b2fcdd03fef1c9aa16ffc54b49`,
installed on the live install with `--pkg` and `--reuse-backup`, played from
chapter start, then restored. **PASS**: enemies appeared at new spots, no
crash on chapter load, waves still triggered, no T-posing or stuck enemies
reported. No other chapter has been played in game.

## Offline tests [data]

| # | Test | Result |
|---|---|---|
| T1 | `dry-run` ch3 seed 1 twice | PASS: identical payload sha256 `ee2db9ee…dd9f2`; validation OK both |
| T2 | seeds 1-5, same-layer and `--cross-layer` | PASS: 10/10 validate, 0 fixed points in groups of 2+ |
| T3 | default `build` vs prototype `--force-insert --no-pad` | PASS: byte-identical `76d58cd6…54b49`, 344,023,169 B |
| T4 | re-extract T3 package, compare entries | PASS: entity entry 27 skipped; 20,128 other entries byte-identical |
| T5 | install/status/restore on a fake game root | PASS: stock `fde78ec8…65ff1` → backup → `randomised (backup present)` → restore → `fde78ec8…65ff1` |
| T6 | install on non-stock copy (one byte flipped) | PASS: refused with the "another mod" message; `--force-nonstock` installed; `--reuse-backup` refused the non-stock backup |
| T7 | `build --chapter` on a non-stock source | PASS: refused, no output; `--force-nonstock` built `e9ba1d31…57fc` |
| T8 | every other chapter with candidates | PASS: 11/11 built and verified (table below) |
| T9 | fresh copy of all five tools, new venv, untouched config | PASS: `catalog --pkg <stock ch3>` exit 0 with no setup |

## Hashes

T2 payloads (all 4,384,308 bytes):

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

Two chapters have no candidates, by design (pool is `idNpcEnemy` only):
`an_emergency_call` (12,243 records: `idEnemy1100_Chainsaw` 4,
`idTarget_EnemyInstruction` 1) and `a_planted_seed_will_grow` (5,186 records:
`idEnemy0610_MiniZombie` 53, `idEnemy0600_Zombie` 8,
`idTarget_EnemyInstruction` 2, `idEnemy8801_Alpha1_Cave` 1). No T8 chapter
failed.

## Post-test fixes (same day)

Found during the in-game test, fixed and re-tested:

1. **Game root**: when `GAME_ROOT` is empty, `--chapter` now uses
   `TEW_GAME_ROOT` (as the other tools do). The error names `GAME_ROOT`,
   `TEW_GAME_ROOT` and `--pkg`. T5 was re-run through the environment variable
   with no wrapper.
2. **Stale backup**: `install` now reuses an existing backup when it is stock,
   with or without `--reuse-backup` (the live package may be stock or
   randomised). A non-stock backup is still refused, and backups are never
   deleted. `status` notes a stock backup while the live package is also stock.

Re-run results:

| Test | Result |
|---|---|
| T5 (env route) | PASS: stock `fde78ec8…65ff1` → install → `76d58cd6…54b49` → restore → `fde78ec8…65ff1`; status after restore notes the stock backup |
| T5b (new: stock live + stale stock backup, plain install) | PASS: install reused the backup (`existing stock backup`) and wrote `76d58cd6…54b49`; after restore the backup is still stock |
| T5b refusal (backup one byte flipped) | PASS: `7ea3e460…4fdb0` backup refused, install exit 1 |
| T6 (re-run) | PASS: non-stock live `7ea3e460…4fdb0` refused; `--force-nonstock` installed; `status` warns the backup is non-stock |

## Install-record guard (same day)

Problem found after the in-game test: once a backup existed, `install` and
`restore` did not check the live package, so a plain install could overwrite
another tool's mod on that chapter (randomise ch6 → restore → body swap →
randomise again loses the body swap).

Fix: every successful `install` writes `<pkg>.enemy_randomizer.json` (installed
sha256, size, `--new` source, date; never deleted automatically). With a backup
present, `install` and `restore` accept the live package only if it is stock or
matches that record; otherwise they refuse with the "another mod installed?"
message and accept `--force-nonstock`. `status` reports `randomised (ours)` on a
match and `non-stock, not ours` otherwise.

| Test | Result |
|---|---|
| T5 (re-run) | PASS: stock `fde78ec8…65ff1` → plain install `76d58cd6…54b49` + sidecar `76d58cd6…54b49` → status `randomised (ours)` → plain restore → stock `fde78ec8…65ff1` (sidecar kept) |
| T5b (re-run) | PASS: stock live + stale stock backup → plain install succeeded, sidecar written; after restore the backup is still stock |
| T5b refusal | PASS: backup flipped to `7ea3e460…4fdb0` → plain install refused |
| T10: stock backup + foreign live | PASS: foreign live `e9ba1d31…57fc` (flipped copy of the T3 package) → plain install refused, plain restore refused (live unchanged both times) → `install --force-nonstock` wrote `76d58cd6…54b49` → foreign put back → plain restore refused → `restore --force-nonstock` returned stock `fde78ec8…65ff1` |
| T11: seed 1 then seed 2, no flags | PASS: seed 1 `76d58cd6…54b49` installed; seed 2 package 344,023,191 B `6f5f57a5…280f7` installed over it with no flags because live matched the sidecar; sidecar updated to seed 2; backup stayed stock `fde78ec8…65ff1` |

T10's foreign package hash equals T7's forced build because the flipped byte
(at offset 1,000,000) lies outside the entity region the build rewrites.

## In-game test sheet (corrected commands)

The checkpoint-2 sheet used a bare `<dump>` placeholder. For the next in-game
run, back up the live chapter package, close the game, and use the `--pkg`
route first (paths are examples):

```powershell
cd <TEW_STEM>\tew_enemy_randomizer
$Game = "<GAME_ROOT>"
$Pkg  = "$Game\base\claws_of_the_horde.tangoresource"
$New  = "<repo root>\dump\enemy_randomizer\claws_of_the_horde_seed1.tangoresource"

python .\enemy_randomizer_package.py status  --pkg "$Pkg"
python .\enemy_randomizer_package.py install --pkg "$Pkg" --new "$New"
python .\enemy_randomizer_package.py status  --pkg "$Pkg"
# play chapter 3, then:
python .\enemy_randomizer_package.py restore --pkg "$Pkg"
python .\enemy_randomizer_package.py status  --pkg "$Pkg"   # expect stock
```

The `--chapter` route needs `TEW_GAME_ROOT` (or `GAME_ROOT` in the config):

```powershell
$env:TEW_GAME_ROOT = "<GAME_ROOT>"
python .\enemy_randomizer_package.py install --chapter claws_of_the_horde --new "$New"
```

Look for: enemies at new spots, no T-posing, no stuck enemies, no crash on
chapter load, waves still trigger, and `restore` returning the stock sha256
(chapter 3: `fde78ec8…65ff1`).

## Limits

- Cross-layer moves are only checked offline (decode/validation), not in game.
- Only chapter 3 has an in-game result. The other chapters are offline builds
  and verifies.

Machine-readable results: `<dump>\enemy_randomizer_2026-12-07\stage2\`
(`t1_t2_results.json`, `t3_t4_results.json`, `t8_results.json`, per-test
packages and payloads).
