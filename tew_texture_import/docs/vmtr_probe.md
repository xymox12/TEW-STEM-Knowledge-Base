# `.vmtr` name probe: is the VT bind the thing pinning the clothes?

Date: 2026-11-20. State: **installed and tested: odd atlas-like clothes, not
magenta.** The head stayed fine. This either means the bind remained with a
lost rect, or the decl substitutes are visible with a different base slot.
Follow-up: `findImageInMaterial` with the probe installed, or a six-slot colour
probe.

## 1. Why

B8c (`usevirtualmapping 0`, six shipped substitutes) loads in game but the
clothes still look atlas-backed; the solid-magenta `hand_p_ng` payload left them
unchanged. The static reading says the bind is not driven by the decl flag:

- `FUN_1401d14e0(material)` binds only when `material+0x120` (a page-source
  string) is non-null. It never reads `useVirtualMapping`.
- `FUN_1402db780` (`VirtualTextureForMaterial`) uses that string to open
  `virtualtextures\<name>.pages`.
- `useVirtualMapping` and `virtualPageFileName` are registered as **render
  parameters** by `FUN_1401beaf0` (`material+0x1df` and `material+0xb9`
  pointer slots), not as the bind string.
- The name -> rect association is the text index
  `virtualtextures\common_vmtr.vmtr`; `FUN_1402ccc70` parses it into the table at
  `VTsystem+0x148`, keyed by the material-name hash plus an exact name compare.

So the remaining candidate for "why is the material still virtual" is the
name -> page-source association, not the decl.

## 2. The record

```text
29          // file format version
1143        // num vmtrs
//   x      y width  hght flags  timeStamp    mtrCheck
...
26880 26880 3840 3840     0          0  -694609164 "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"
```

- The clean clothes record is `common_vmtr.vmtr` line 448.
- It is the only `.vmtr` record with that name (the damaged decl uses a
  different rect/record).
- The atlas pages are not touched; only the material-name association changes.

## 3. The probe

`scripts/patch_vmtr.py` renames the quoted name to
`characters/pl/pl0000/model/texture/pl00_clothes_c_ng_novt`:

- one line changes, inside the quotes; the version, count, all other records and
  the record count stay identical;
- the 122,728-byte file becomes 122,733 bytes;
- a backup `common_vmtr.vmtr.novt.bak` is written next to it;
- the installed file is written to a temp name and verified before the atomic
  swap; `uninstall` restores the backup and checks the hash.

Suggested run (with the magenta probe so the result is unmistakable):

```text
cd tew_texture_import

.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --variant b8c

.venv\Scripts\python scripts\patch_packages.py install --game-root <GAME_ROOT> --replace-bimage generated/textures/characters/pl/pl0000/model/texture/hand_p_ng.bimage --payload "<COMMAND_CONSOLE>\dump\texture_import\magenta_probe\hand_p_ng_magenta.bimage" --stack

.venv\Scripts\python scripts\patch_vmtr.py install --game-root <GAME_ROOT>
```

Load ch5. Then uninstall:

```text
.venv\Scripts\python scripts\patch_vmtr.py uninstall --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py uninstall --game-root <GAME_ROOT>
```

## 4. Reading the result

| result | conclusion |
|---|---|
| clothes turn magenta | the `.vmtr` name association is what forced the VT bind; with it gone, the non-VT permutation samples the decl maps. The decl route is live. |
| clothes unchanged | `material+0x120` is still set by another path (most likely the hardcoded preload list in `FUN_1401cbab0`, which sets it for a small name list), or the render permutation still samples the atlas. Next: read `material+0x120` at runtime. |
| clothes black/untextured | the bind was removed but the non-VT permutation has no usable base; check the decl slots and the shader key. |

## 5. Result (2026-11-20)

The three installs were verified by timestamp (B8c + magenta at 16:18, the
`.vmtr` rename at 16:19, all restored at 16:21). In game the head was fine, the
jacket showed a wall/turquoise atlas-like texture, and the legs showed skin with
what looked like one eye on each leg. The magenta diffuse never appeared.

That is not the atlas at rect 0 (a cursor/UI), and it is also not the expected
look of the six substitutes (all grey masks/maps). So the `.vmtr` rename changed
the sampled source but did not make the decl diffuse live. Two readings remain:

1. The bind still happened and the record removal lost the rect; the samples
   come from the atlas at a stale/wrong rect (wall and face regions).
2. The bind was removed and the decl substitutes are sampled, but the visible
   base is not `diffusemap` - the head power/spec maps and the detail map are
   plausible sources of the wall/skin look.

The quick discriminator is the console command with the probe installed.
`findImageInMaterial` takes an **image name** and prints the materials that use
it (it is not a "list the material's images" command):

```text
listImages files
findImageInMaterial characters/pl/pl0000/model/texture/hand_p_ng
```

In game (chapter 5, player loaded) `findImageInMaterial
characters/pl/pl0000/model/texture/hand_p_ng` printed the header and **no
materials**, despite the B8c decl naming it as `diffusemap`. The command only
scans normal stage types 1-3, so a VT-bound stage can be invisible to it; the
empty result is consistent with the decl image not being a normal stage. It is
not by itself proof (the stage may be a VT type the command skips), but together
with the magenta result it points the same way: the material's normal stages
are not the decl images. `_vmtrpagetable` / `_physicalvmtrpages*` are render
parameters, not stages; `findImageInMaterial` never lists them.

## 6. Checks run (no install)

- Self-test on a copy: exactly one line changes, version/count unchanged, record
  count 1143, old name absent, new name once, bytes identical outside the name.
- Dry run on the retail file: line 448, 1143 records, 122,728 -> 122,733 bytes,
  nothing written.
- `status`: `original`, no backup, no manifest.

## 7. Caveat

`FUN_1401cbab0` sets `material+0x120` to the common page source for a small
material list at startup. If the clothes material is in that list, renaming the
`.vmtr` record will not clear the field, and the probe will show no change. The
list is populated at runtime (the table is zero in the file), so the test is the
fastest way to find out.
