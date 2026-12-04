# Raincoat real art: combined test sheet (checkpoint C3)

Profile: `profiles\raincoat_real.example.json`.
Coat: your dry (segment 0) and wet (segment 4) charcoal/teal art.
Waistcoat/trousers: **your painted pl0020 clothes sheet**, upscaled to 1920,
composited inside the whole clothes mask, four painted gold button discs
inpainted with paisley, 8 px edge dilation; the two shoe pieces keep stock.
Common still carries the clothes B7 tiles, damage C and the real-art accessories.
Previews: `raincoat\export\preview_ingame_coat.png`,
`preview_fullbody_nocoat.png`, `preview_buttons_zoom.png`.

## 1. Before

- Close **The Evil Within**.
- `status`: all four atlases stock. Uninstall any earlier build.
- Record the live shas:
  `.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\raincoat_real.example.json --game-root <GAME_ROOT>`

## 2. Install

```
.venv\Scripts\python scripts\install_mod.py install --profile profiles\raincoat_real.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py status
```

Expected:

| atlas | sha256 | size |
|---|---|---|
| common | `64558d322112197ff80e1859b2c05132f49a192e68b623ce9f453ac66b981cca` | 3,566,832,512 |
| an_emergency_call | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` | 199,809,088 |
| modelviewer | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` | 1,026,929,024 |
| Inner_Recesses | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` | 2,629,156,096 |

## 3. What to check

**Chapter 1, `an_emergency_call`** (coat prop on the player; rain courtyard):

- Coat **dry**: your charcoal/teal dry art (segment 0).
- Stand in the rain: the coat should move to your **wet/second art** (segment 4);
  yellow/brown blending between them is the global wetness blend, not an error.
- **Waistcoat/trousers under the coat**: your painted teal paisley waistcoat,
  grey trousers, beige shirt, red tie and leather tabs. The coat covers much of
  the waistcoat; use the open front, the hem and the trousers below it.
- **Buttons**: only the 3D button domes should show (the painted gold discs were
  inpainted); they read dark metal because their UV islands carry your art.
- **Collar/lapels**: your beige shirt, no black jagged patches or specks.
- **Trousers**: the painted grey cloth, no streaks or stair-steps.

**Model viewer** (`modelviewer` atlas): the same coat + user clothes.

**Chapter 5, `Inner_Recesses`** (dry, no rain): coat dry art and the metal
accessories from the real-art profile. The coat is not worn in this chapter by
story; if the outfit is not `pl0020` there, only the accessories change.

Readings:

| what you see | meaning |
|---|---|
| dry coat art, then wet art in rain | segments 0 and 4 both work |
| coat stock in both | wrong outfit or atlas; check ch1/model viewer |
| user clothes on the waistcoat/trousers | install and sheet mapping work |
| painted gold discs still there | wrong build; use the C3 shas |
| one row of 3D buttons, no painted discs | inpainting works |
| dark metal 3D buttons | expected; their UV islands carry the user art |
| shirt/collar beige, tie red, pouches painted | expected |
| thin colour fringe at an island edge | normal block-code lapping |
| waistcoat back (coat hidden only) shows the front art | expected: the pl0020 vest has no back panel and the coat covers it |

Screenshots: ch1 dry coat, ch1 in rain (wet coat), ch1 waistcoat/buttons,
model viewer, trousers, and any mismatch.

## 4. Uninstall

```
.venv\Scripts\python scripts\install_mod.py uninstall
.venv\Scripts\python scripts\install_mod.py status
```

`status` must show every atlas back to its original sha256 (`common b24681fc…`,
`an_emergency_call 0a5a3117…`, `modelviewer 5aed28a0…`, `Inner_Recesses
54289fd4…`; compare with preflight).
