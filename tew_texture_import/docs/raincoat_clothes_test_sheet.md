# Raincoat pl0020 clothes: test sheet (C3, user painted sheet)

Profile: `profiles\raincoat_clothes_real.example.json`.
The clothes now come from the user's painted sheet (1254->1920 Lanczos,
composited inside the whole clothes mask, four painted gold button discs
inpainted with paisley, 8 px edge dilation, shoe pieces stock). The combined
coat + clothes profile is `raincoat_real.example.json`; see
`docs\raincoat_real_test_sheet.md`.

## 1. Before

- Close **The Evil Within**.
- `status`: the four atlases must be stock. If an earlier build is installed, uninstall it.
- Record the live shas:
  `.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\raincoat_clothes_real.example.json --game-root <GAME_ROOT>`

## 2. Install

```
.venv\Scripts\python scripts\install_mod.py install --profile profiles\raincoat_clothes_real.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py status
```

Expected:

| atlas | sha256 | size |
|---|---|---|
| common | `1eecd11b108cbaebd3b629f34c0440a47bce36b14b6be77686733b94c7bb9c53` | 3,563,880,448 |
| an_emergency_call | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` | 199,809,088 |
| modelviewer | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` | 1,026,929,024 |
| Inner_Recesses | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` | 2,629,156,096 |

Common is unchanged from the earlier clothes-only build; only ch1 and modelviewer
carry the new clothes.

## 3. Where to look

- **Chapter 1, `an_emergency_call`**: load a chapter-1 save. Look at the front
  opening, the hem and the trousers below the coat: painted teal paisley vest,
  grey trousers, beige shirt, red tie. Only the 3D button domes show.
- **Model viewer**: select the long-coat outfit; the same clothes.
- The **coat itself is stock** here (the combined profile paints it), the head
  is stock, and the shoe pieces stay stock black.

Readings:

| what you see | meaning |
|---|---|
| painted vest/trousers/shirt/tie | sheet mapping and install work |
| painted gold discs still on the vest | wrong build; use the C3 shas |
| one row of dark 3D buttons | inpainting works; their UVs carry the user art |
| waistcoat/trousers unchanged | the outfit is not `pl0020` at that spot, or the atlas is not ch1/modelviewer |
| vest back paisley in a coat-hidden view | expected: no back panel; the inner faces share the front UVs |

Screenshots: ch1 front + 3/4 (clothes), chest close-up (buttons), model viewer.

## 4. Uninstall

```
.venv\Scripts\python scripts\install_mod.py uninstall
.venv\Scripts\python scripts\install_mod.py status
```

`status` must show every atlas back to its original sha256 (`common b24681fc…`,
`an_emergency_call 0a5a3117…`, `modelviewer 5aed28a0…`, `Inner_Recesses 54289fd4…`
— compare with the preflight output).
