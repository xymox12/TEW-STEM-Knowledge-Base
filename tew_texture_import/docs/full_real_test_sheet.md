# Full real C6: coat + user clothes + user-painted face + grey hair/beard — test sheet

Profile: `profiles\full_real.example.json`.
One combined install: the raincoat (coat dry segment 0 + wet segment 4, user-painted
pl0020 clothes), the user's painted 2026-11-20 face on every Sebastian face
record, clothes B7/damage C/accessories. The hair and beard are separate package
payloads.

**State 2026-11-24 16:41: installed and PASSED in game (user).** The user's face
and scar show on pl0000, pl0020 and pl0011; the game's grime is on pl0000 only;
the grey hair/beard show. The raincoat C3 (coat dry/wet, user clothes) passes; the real-art accessories pass too (leather on `pl0000_tools_c_ng`; metal fittings on `pl0000_tools_metal_c_ng` in ch5; TEX-T55).

C6 replaces the C5 hair/beard-only delta: the user's face is the face now, not
only its hair/beard. `pl0000_head_c_ng` gets the face plus the game's grime
(`pl0000 stock - pl0020 stock` as a per-channel multiplicative ratio);
`pl0020_head_c_ng` and `pl0011_face_c_ng` get the face clean. The stock teeth
and tongue blocks stay stock on all three (the source has a 3-row teeth layout,
the stock has 4 rows). See `docs\raincoat_import.md` s.11.

## 1. Live state

| atlas | sha256 | size |
|---|---|---|
| common | `d19957845a36fe3e1c1ac8246573d3354cc333a88792d9c323239818a20c0691` | 3,573,768,192 |
| an_emergency_call | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` | 199,809,088 |
| modelviewer | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` | 1,026,929,024 |
| Inner_Recesses | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` | 2,629,156,096 |

Only common changes from C5; ch1/modelviewer/ch5 are byte-identical. The three
face records verify 47.75-47.89 dB / max 26 inside the 3,141,237 px mask,
outside band 43.74 / 26, rest 55.30 / 13; neighbour own-art common 29, ch1 16,
modelviewer 11, ch5 13. The install manifest (`accessory_install\manifest.json`)
was created 2026-11-24T16:41:32 and records all four atlases `installed`.

Packages: hair `b86166a1…` (`hair_pristine_colour`) and beard `7358d9ff…`
(`beard_new`) in all 21 packages. The beard was installed on the hair with
`--stack`, so one `patch_packages.py uninstall` restores both.

## 2. Reinstall (if needed)

- Close **The Evil Within**. Uninstall the current atlas so the installer starts
  from stock:
  ```
  .venv\Scripts\python scripts\install_mod.py uninstall
  .venv\Scripts\python scripts\install_mod.py status
  ```
  `status` must show the stock shas (`common b24681fc…`, `an_emergency_call
  0a5a3117…`, `modelviewer 5aed28a0…`, `Inner_Recesses 54289fd4…`).
- Preflight, install, status:
  ```
  .venv\Scripts\python scripts\install_mod.py preflight --profile profiles\full_real.example.json --game-root <GAME_ROOT>
  .venv\Scripts\python scripts\install_mod.py install --profile profiles\full_real.example.json --game-root <GAME_ROOT>
  .venv\Scripts\python scripts\install_mod.py status
  ```

## 3. Hair and beard packages

Installed from stock (the hair first, then the beard):

```
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\hair_pristine_colour\pl0010_hair_c_ng_new.bimage"
.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_beard_c_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\beard_new\pl0010_beard_c_ng_new.bimage" --stack
```

**Rule: a second `patch_packages.py install` on already-patched packages needs
`--stack`.** Without it the tool refuses (the hair is already installed); with
it the beard installs on the hair and keeps the hair install's original backup,
so one `uninstall` restores the pristine packages. Hair `b86166a1…`, beard
`7358d9ff…`.

## 4. What to check (recorded PASS)

- **Default outfit (pl0000)**: the user's face and scar, plus the game's grime;
  grey hair/beard. The teeth and tongue are stock.
- **Long coat (pl0020)**: the user's face and scar, clean; grey hair/beard.
- **pl0011** (chapter 1 cutscenes 1000/1001 and chapter 15 cutscene 1025): its
  own `pl0011_face_c_ng` record shows the user's face, clean.
- **Coat/clothes** (ch1): dry coat, wet coat in the rain, user-painted
  waistcoat/trousers, no painted button discs (only the dark 3D buttons).
- **Chapter 5**: dry coat/clothes and the metal accessories; the coat is not
  worn in ch5 by story.
- Model viewer: the long-coat outfit.

Readings:

| what you see | meaning |
|---|---|
| user's face + scar on pl0000, pl0020 and pl0011 | all three face records edited |
| grime on pl0000 only | the grime ratio is on the default sheet only |
| pl0011 face still stock | wrong build; common must be `d19957845a36…` |
| teeth block 3-row / mouth changed | wrong build; teeth/tongue must be stock |
| hair grey but beard still brown | beard payload not installed |
| one row of dark 3D buttons | expected |
| coat/clothes look wrong | the atlas is not full_real; check the shas |

## 5. Face-record audit

The `.vmtr` record bound by the material name wins (TEX-T44), not the decl's
`diffusemap`. The head/face materials used by the Sebastian ids:

| material | used by | record | edited |
|---|---|---|---|
| `pl0000_head_c_ng` | pl0000, pl0001, pl0018, pl0020 | common 28800,24960 | **yes** (user's face + grime) |
| `pl0020_head_c_ng` | pl0017, pl0020 | common 26880,19200 | **yes** (user's face, clean) |
| `pl0011_face_c_ng` | pl0011 | common 26880,17280 | **yes** (user's face, clean) |
| `pl0010_face_c_ng` | pl0010 | **no .vmtr record**; decl diffuse `pl0000_Head_dirt_C_NG` | no (a dirt material, not a face record) |

No other `*head*`/`*face*` record is used by these ids.

## 6. Uninstall both parts

```
.venv\Scripts\python scripts\patch_packages.py uninstall --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py uninstall
```

The package uninstall restores both hair and beard (the beard was stacked on the
hair, one backup); the atlas uninstall restores the four atlases. Order is
independent.
