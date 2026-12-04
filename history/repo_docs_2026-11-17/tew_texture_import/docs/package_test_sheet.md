# Test sheet: de-virtualised clothes decl in the retail install

Status: checkpoint 1 (not installed yet). Run this after checkpoint 1 is
approved. It changes only the 21 packages listed in `docs/package_patch.md`.

The test is one question: **does the clothes material now render from the six
loose `.bimage` files instead of the virtual texture?**

## 0. Before touching anything

1. Quit the game and the Epic launcher.
2. Back up the profile folders (Saves and config); see
   `docs/sandbox.md` section 3a. This sheet does not touch them, but the
   launch does.
3. Confirm which loose set is installed:

```powershell
$t = "<GAME_ROOT>\base\generated\textures\characters\pl\pl0000\model\texture"
Get-ChildItem $t | Select-Object Name,Length
Get-FileHash "$t\pl0000_Clothes_C_NG.bimage" -Algorithm SHA256
```

Compare the diffuse hash with `<work>\clothes\manifest.json`:

* `tinted` set -> **red clothes** when the decl loads;
* `normal` set -> the modded antique-waistcoat diffuse (dark grey/brown), not
  the original outfit. Take a "before" screenshot in this case so the change is
  still visible.

**At checkpoint 1 all six installed files hash exactly to the tinted set**
(the diffuse is `0dd3989c4b07...`), so the expected result is red clothes.

The six names exist in **no** package (verified in `index/bimages.json`), so
they must come from the loose files. That is why the decl has to stop using the
virtual texture.

## 1. Install the patch

```powershell
cd tew_texture_import
.venv\Scripts\python scripts\patch_packages.py install --dry-run --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py install           --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py status            --game-root <GAME_ROOT>
```

`install` prints one line per package, writes
`<work>\package_backup\<package>.tangoresource` and updates
`<work>\package_backup\manifest.json`. It refuses if the exe build, a backup
hash, the temp-file hash or the installed hash does not match.

To patch only one chapter for a quick test, add
`--package losing_grip_on_ourselves` (chapter 6). All 21 is the default because
it also defeats a decl cached from an earlier chapter.

## 2. Launch and look

1. Start the game normally (Epic launcher or `EvilWithin.exe`).
2. **Load the save from the main menu** (not from a game already running in
   another chapter), so the decl is parsed after the map package is mounted.
3. Look at Sebastian's clothes and take a screenshot.

Expected, choosing the matching row:

| what you see | meaning |
|---|---|
| **Red clothes** (tinted set) | The decl loaded with `usevirtualmapping 0`; the loose diffuse/normal/spec/power are being used. Success. |
| Modded antique-waistcoat diffuse, no red (normal set) | Same success, non-tinted set. Compare with the before screenshot. |
| **Exactly the original outfit, unchanged** | The patched copy was not the one used, or a decl cached from an earlier chapter was reused. Quit to the desktop, relaunch, load the save again. If still unchanged, run `status` and see section 4. |
| Broken shading: black, flat grey, pink/checker | The decl loaded (so the package patch worked) but the image set or shader path is wrong. Check the log lines in section 3 and the loose file names/sizes. |

## 3. Console checks (optional but useful)

Open the console (`~`) after the save has loaded:

```
findImageInMaterial characters/pl/pl0000/model/texture/pl00_clothes_c_ng
listImages files
```

* `findImageInMaterial` should list the clothes materials that now point at the
  plain image, or print `Image not found.` if the image registry has not seen
  it yet.
* `listImages files` should list the six `pl0000_Clothes_*` / `pl00_Clothes_*`
  names once they are loaded.

Quit, then search the log:

```powershell
Select-String -Path "<GAME_ROOT>\base\qconsole.log" `
    -Pattern "Loose file missing from package","pl0000_Clothes","pl00_Clothes"
```

Because the six names are unshipped, the loader should print
`Loose file missing from package: characters/pl/pl0000/model/texture/pl0000_Clothes_C_NG`
(and the other five). That line is the positive proof that the fallback path
was taken; without the decl patch the material never asks for those names.

If the log shows `couldn't read production file` or
`Missing decl ... pl00_clothes_c_ng`, the decl patch did not reach the copy
being loaded; send the log.

## 4. If the clothes stay unchanged

Run, in this order:

```powershell
.venv\Scripts\python scripts\patch_packages.py status --game-root <GAME_ROOT>
```

* every row `patched` -> the bytes are in place; the remaining causes are a
  cached decl, a different material decl (the damage variant
  `pl00_clothes_damage_c_ng.decl` uses the same six image names), or the save
  being in a map whose package was not in the 21 (none is expected).
* a row `original` or `UNKNOWN` -> that package was restored or changed; re-run
  `install` (it skips already-patched packages and refuses foreign hashes).

Then quit to the desktop and relaunch; a full process restart is the reliable
way to clear a cached decl.

## 5. Uninstall

```powershell
.venv\Scripts\python scripts\patch_packages.py uninstall --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py status    --game-root <GAME_ROOT>
```

`uninstall` refuses unless the installed file still hashes to what `install`
wrote, restores each backup, and checks the restored file against the original
sha256. `status` should then print `original` for every row. The backup files
and the manifest are kept.

## 6. What to send back

* the `install`/`status` console output and `manifest.json`;
* a before/after screenshot;
* `base\qconsole.log`;
* the `findImageInMaterial` and `listImages` output if the console was used;
* if it failed, the exact outcome row from section 2.

Do not patch the `_old` install, the sandbox, or the save/profile folders.
