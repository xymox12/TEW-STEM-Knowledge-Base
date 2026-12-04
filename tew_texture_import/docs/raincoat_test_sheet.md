# Raincoat pl0020 tint test sheet (one page)

Profile: `profiles\raincoat_tint.example.json` (combined red dry + green wet) or
`profiles\raincoat_tint_dry.example.json` (dry only, wet layer stock).
Work folder: `Command_console\dump\texture_import\raincoat\`.

## 1. Before you start

- Close **The Evil Within** completely (the installer refuses while it holds an atlas).
- Current install state: `python scripts\install_mod.py status` (run from
  `Command_console\tew_texture_import` with `.venv\Scripts\python.exe`).
  The live atlases must be stock; if the previous tint is installed, uninstall it first.
- Record the live stock shas (work-folder copies only; no game write):

```
.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\raincoat_tint.example.json --game-root <GAME_ROOT>
```

## 2. Install

```
.venv\Scripts\python scripts\install_mod.py install --profile profiles\raincoat_tint.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py status
```

Expected after install (combined profile):

| atlas | sha256 | size |
|---|---|---|
| common | `08040d918116…` | 3,564,149,696 |
| an_emergency_call | `c40ef30b6a5a…` | 198,998,016 |
| Inner_Recesses | `5a79bee3ac0a…` | 2,629,591,168 |

The dry-only profile has different shas (see `docs\raincoat_import.md`).

## 3. Where to look

`pl0020` is the long coat. Static evidence: it is a **prop of the player scene**
`pl/pl0000.md6` (`prop "pl/pl0020.md6" { tag "coat" }`), and chapter 1's cutscenes
`cs1000`/`cs1001` animate `pl0020`. It is not placed in any map (no spawn).

- **Wet scene: chapter 1, `an_emergency_call`.** The courtyard has rain emitters
  `i_rain_1…5` (`environment/emitter/p00b/rain/courtyard_raina`). Load a chapter-1
  save and stand in the rain outside.
- **Dry scene: chapter 5, `Inner_Recesses`.** No rain entities; indoor. Load a
  chapter-5 save.
- If the coat is not on screen in normal play, load the chapter-1 opening
  cutscenes (`cs1000`/`cs1001`) where `pl0020` actors are animated.

Optional console probe (not proven in game): `changeWetness 1 0` forces full
wetness, `changeWetness 0 0` dry. The engine resets wetness to 0 on shutdown.

## 4. What each colour means

| what you see | meaning |
|---|---|
| coat **red** in ch5 (dry) | dry albedo (segment 0 / slot 1) is sampled from the atlas; the edit works |
| coat **green** in ch1 rain | wet/second albedo (segment 4 / decoder slot 3) is sampled and our re-encode works |
| coat **yellow/brown** | both layers blended by the global `clothingwetness` value (expected mid-rain) |
| coat **red in ch1 rain** | the wet layer is not driving the blend, or the coat is dry in that spot |
| coat **green in ch5** | wetness is not zero indoors (unexpected) |
| coat **unchanged** in both | the coat's colour is not coming from the atlas rect (check the outfit is actually `pl0020`), or the detail map dominates |
| **blue** buttons (dry) | the button island in the dry albedo |
| **magenta** trousers | `pl0020_clothes_c_ng` (per-chapter rect) |
| **cyan** head | `pl0020_head_c_ng` (shared common rect) |
| a thin colour fringe at island edges | normal: the block codec laps 1-2 texels across a hard tint edge |
| waistcoat/trousers under the coat | **not** the B7 mod: in pl0020 the waistcoat is on `pl0020_clothes_c_ng` (`m_pants`), so the B7 `pl00_clothes_c_ng` art does not show under the coat; see `raincoat_clothes_test_sheet.md` |
| belt/boots/holster unchanged | expected: the accessories real-art sources are the unedited exports (stock look) |

## 5. Screenshots to take

1. Chapter 5, dry: full body, coat red, trousers magenta, head cyan.
2. Chapter 5: close-up of the coat buttons (blue) and the hem/collar.
3. Chapter 1, in the rain: full body, coat green (or yellow/brown while wetness rises).
4. Chapter 1: the same spot after standing still / under cover, to see the blend change.
5. One shot showing the existing mods (clothes B7 and/or damage C) if visible.
6. Any mismatch: note the chapter, the exact spot and the colour.

## 6. Uninstall and check

```
.venv\Scripts\python scripts\install_mod.py uninstall
.venv\Scripts\python scripts\install_mod.py status
```

`status` must report every atlas back to its original sha256:
`common b24681fc…`, `an_emergency_call 0a5a3117…`, `Inner_Recesses 54289fd4…`
(check against the preflight output from step 1; the values above are the reference
install's).
