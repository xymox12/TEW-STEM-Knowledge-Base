# Magenta decl-binding probe

Date: 2026-11-20. State: **installed and read; no visual change.**  The clothes
do not sample the decl's maps.  The probe is uninstalled when the packages are
restored.

## 1. The question

B8c loads in game (ch4, ch5, a ch6 autosave) but Sebastian's clothes look
normal even though B8c's `diffusemap` points at `hand_p_ng`, which is a
light-grey hand power map.  Two explanations fit:

1. the non-virtual decl drives the render, and the substitution is less
   visible than expected; or
2. the material still samples the VT atlas, and `usevirtualmapping 0` only
   changes the load path and the shader permutation.

The probe makes the answer binary: replace the payload of `hand_p_ng` with
solid magenta.  If the clothes sample the decl's diffuse they turn magenta;
if the material still samples the atlas they stay normal.

## 2. Payload

`dump/texture_import/magenta_probe/hand_p_ng_magenta.bimage`

| field | value |
|---|---|
| resource | `generated/textures/characters/pl/pl0000/model/texture/hand_p_ng.bimage` |
| source | `inner_recesses` entry 7411, sha256 `656a5a4a...` |
| format | BC1, 2048^2, 10 mips, type 0, 1 face |
| size | 2,796,446 B uncompressed (same as the shipped payload) |
| sha256 | `fab08fa48f483260...` |
| pixels | solid magenta (255,0,255), alpha 255, all 10 mips |
| header | byte-identical to the shipped payload |
| record table | unchanged (same mip/face/size rows) |

The builder is `scripts/make_magenta_probe.py`.  It decodes the source, writes
one repeated magenta BC1 block per block of every mip, keeps the original
header and record table, and verifies all mips decode solid magenta.  It also
checks that all 21 packages hold the entry (4 distinct copies) with the same
record layout.  Previews: `hand_p_ng_original.png`, `hand_p_ng_magenta.png`.

`hand_p_ng` is also a hand power map, so the hands may change slightly; the
clothes are the signal.

## 3. Install (user-run)

B8c first, then the probe stacked on top.  `--stack` keeps B8c's original
backup, so one `uninstall` restores the pristine packages.

```text
cd tew_texture_import

.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --variant b8c

.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0000/model/texture/hand_p_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\magenta_probe\hand_p_ng_magenta.bimage" --stack
```

If B8c is already installed, skip the first command.  Uninstall:

```text
.venv\Scripts\python scripts\patch_packages.py uninstall --game-root <GAME_ROOT>
```

## 4. Reading the result

| what you see | conclusion |
|---|---|
| clothes turn bright magenta | the decl's `diffusemap` is bound; the decl route can drive the look |
| clothes unchanged | the material still samples the VT atlas; `usevirtualmapping 0` is a load-path switch only |
| hands change, clothes do not | the payload landed but the clothes material ignores the decl maps (same as above) |

Check ch5 or the model viewer, close enough to see the outfit.  Then uninstall;
the magenta is deliberately garish and also touches the hand power map.

## 5. Result (2026-11-20)

The probe was installed (B8c + the magenta `hand_p_ng` payload, verified in the packages:
decl has `usevirtualmapping 0`, image sha `fab08fa4...`). **Sebastian's clothes showed no
change** in ch5/gameplay. The load screen showed a brief glitch/flash on the first loads,
which it did not do before; that fits the decl changing the load path (the six ordinary
images are requested instead of the atlas pages) but not the sampled texture.

Conclusion: the decl's `diffusemap` is **not** bound to the rendered clothes. The material
still samples the VT atlas; the name-based `.vmtr` bind does not read `useVirtualMapping`
(`engine/resource_loading.md` s.6). `usevirtualmapping 0` is a load/streaming switch, not a
pixel route, so the decl route cannot produce a texture mod for this material. The atlas
route (B7) remains the pixel route.

## 6. Checks run (no install)

- Builder: header byte-identical, record table unchanged, all mips solid
  magenta; 21 packages, 4 distinct source copies, same layout.
- Payload self-test (copies of all 4 distinct packages): 8/8 --
  in-place comp 2,043,821-823 -> 4,204, file +0, and the forced-insert path
  comp -> 705,176-177, every other entry identical.
- `--stack` sandbox test (copy of `a_planted_seed_will_grow`): install B8c,
  refuse the payload without `--stack`, stack with it, both edits present,
  one uninstall restores the original bytes exactly; a repeat of the same
  payload is a no-op.
- Dry run on the retail install: 21 packages, comp 2,043,821-823 -> 4,204,
  file +0, nothing written.

## 7. Tool changes this needed

- `patch_packages.py --stack`: payload mode installs on top of an installed
  variant and keeps the variant's original backup.  Without `--stack`, a
  second patch on an installed package is refused with a message.
- `--pad-to-old` is now refused: the padded control froze the load (the
  padding is not a valid stream tail after the `Z_SYNC_FLUSH` end), and its
  self-test case could not decode.  Use the default in-place replacement.
- Payload self-test output now goes to `package_selftest_<image stem>` so it
  does not overwrite the hair results.
