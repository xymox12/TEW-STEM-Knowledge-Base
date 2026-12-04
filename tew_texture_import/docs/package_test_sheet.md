# Test sheet: de-virtualised clothes decl in the retail install

Status: B1 (`usevirtualmapping 0`), B2 (`+ virtualpagefilename "none"`) and B8
(`+ six maps redirected to shipped textures`) were all installed on 2026-11-19
and all **hung**; all were uninstalled. The logs show the wait is in the player
background batch, before `SpecificationComplete`, and B8 proves the six
unshipped names are not the trigger: `usevirtualmapping 0` is the common factor.
The analysis is in `docs/vt_wait_analysis.md`; the next step is the read-only
`scripts/diag_batch.py` (or B7 if only the modded look is wanted). This sheet
keeps the manual steps and the B8 result. It changes only the 21 packages listed
in `docs/package_patch.md`.

B2's question was: *does the clothes material render from the six loose
`.bimage` files instead of the virtual texture?* It hung, so the question
changed.

**B8's question is narrower: does the player background batch finish when the
six unshipped names are replaced by shipped textures?** B8 deliberately does
**not** use the loose files; the clothes should look wrong. A completed load is
the result, not a correct outfit.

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

**At B2 install time all six installed files hashed exactly to the tinted set**
(the diffuse is `0dd3989c4b07...`), so B2's expected result was red clothes.
B8 does not read these files.

The six names exist in **no** package (verified in `index/bimages.json`), so a
decl that names them can only get them from loose files. That is why B2 hung
inside the background batch. B8 removes that dependency for the test.

## 1. Install the patch

**B2 result (2026-11-19): HANG.** B2 (`usevirtualmapping 0` plus
`virtualpagefilename "none"`) was installed on all 21 packages. The chapter-5
load hung at `BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]`
with no End line and no `Couldn't open page file '.../none.pages'`. It was
uninstalled and all 21 hashes were restored. See
`docs/vt_wait_analysis.md` section 2.6.

**B8 result (2026-11-19): HANG, same place.** B8 kept `usevirtualmapping 0` and
redirected the six unshipped map names to shipped textures. The chapter-5 load
still stopped at `BeginBackgroundLoads() package[Inner_Recesses],
numFiles[2931]`; the log is archived as
`qconsole_20261119-132106_b8.log`. It was uninstalled and all 21 hashes were
restored. **The six unshipped names are not the trigger; `usevirtualmapping 0`
is the common factor.**

The live diff against the baseline found **one new failed resource**:
`image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng`, the BC3
materialmap that B8 also used as `diffusemap`. No renderParm/renderProg is new.

**Next cheap test: B8b** - implemented as `patch_packages.py --variant b8b`.
It points `diffusemap` at the BC1 2048^2 `hand_p_ng`, keeps `materialmap` as
`pl0000_clothes_i_ng`, and keeps the other five B8 targets.  The six
substitutes are 2D BC1/BC3 with mip chains; five already loaded in B8 in these
slots, and `hand_p_ng` is the only new target.  Dry run and self-test pass;
nothing is installed.  See `docs/b8b.md`.  If B8b still hangs, run the
read-only `scripts/diag_batch.py`; if only the modded look is wanted, see
`docs/b7_plan.md`.

**B8b and B8c result (2026-11-19): both HANG at the same material.** B8b
(`qconsole_20261119-165411_b8b.log`) and B8c
(`qconsole_20261119-172041_b8c.log`, `virtualpagefilename ""`) both stopped at
`BeginBackgroundLoads() ... numFiles[2931]`.  B8c's diag has the same
`next == decompressed == 184`, `pending == 0`, `abort == 1` signature, and the
only new failed resource is still
`image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng`.  The live-image
totals differ by one failed image (baseline 1,305, B8c 1,306); loaded images
can retire, so the totals do not prove the baseline never created the
resource.  The baseline has no clothes_i failure; B8c does.
The header word labels it **R8**, not BC3, and it is the **materialmap**;
`"none"` is not the trigger.

**Next: B8d** - `patch_packages.py --variant b8d` points `materialmap` at the
BC1 2048^2 `hand_sss_mask_ng` and keeps the B8c redirects and
`virtualpagefilename ""`.  Dry run and self-test pass; nothing is installed.
See `docs/b8d.md`.

**B8d result (2026-11-19): HANG, same material.** It stopped at the same 2931
batch (`qconsole_20261119-175203_b8d.log`).  The failed diff is now +2 images:
the redirected `hand_sss_mask_ng` and the original `pl0000_clothes_i_ng`.  Both
an R8 and a BC1 image fail in the materialmap role, so the image name/format is
not the blocker.  The six ordinary image keys were requested first and
succeeded, including `hand_p_ng` (batch index 186) and the head maps later than
the clothes decl (183); a later batch index alone is not the cause.  The
failure is specific to the materialmap request path (`FUN_1401d0580`, role bit
`0x20`).  The source of the extra clothes_i request is not proven (the only
unpatched Inner_Recesses decl that names it is the virtual `pl0020` decl).  The
abort flag is downstream; see `docs/diag_abort.md`.

**B8e result (2026-11-19): HANG, same material.** `usematerialmap 0.000000`
did not suppress the materialmap request; the only new failure is still
`pl0000_clothes_i_ng` (`qconsole_20261119-182349_b8e.log`, `diag_b8e.json`).
The string `usematerialmap` is not present in the executable's analyzed string
inventory, so the edit did not toggle a recognized switch.

**B8f (built, not installed):** removes both the `materialmap` and
`usematerialmap` lines.  Self-test and dry run pass; the patched decl is 55
lines with balanced braces and no materialmap key.  Prediction: the batch
passes 183 and the chapter loads.  See `docs/b8f.md` and
`docs/test_register.md`.


The B8 install commands were:

```powershell
cd tew_texture_import
.venv\Scripts\python scripts\patch_packages.py install --dry-run --variant b8 --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py install           --variant b8 --game-root <GAME_ROOT>
.venv\Scripts\python scripts\patch_packages.py status                          --game-root <GAME_ROOT>
```

B8 changes the uncompresssed size from 2405 to 2419 B, so the entry's
`uncompSize` is updated as well; the deflate stream still fits the old slot and
the file size does not change.

**The clothes will not look modded in B8.** It points the six maps at shipped
textures on purpose. The question is only whether the load reaches
`SpecificationComplete`.

`install` prints one line per package, writes
`<work>\package_backup\<package>.tangoresource` and updates
`<work>\package_backup\manifest.json`. It refuses if the exe build, a backup
hash, the temp-file hash or the installed hash does not match.

To patch only one chapter for a quick test, add
`--package inner_recesses` (chapter 5) or `--package losing_grip_on_ourselves`
(chapter 6). All 21 is the default because it also defeats a decl cached from an
earlier chapter.

## 2. Launch and look

1. Start the game and stop at the **main menu**.
2. Enable the log (there is no launch option; the retail writer is dormant):

```powershell
cd /d <GAME_ROOT>
python Command_console\ew_layer_log.py
```

   The output must say `linked ... True` and `logFile 2`.
3. **Load the save from the main menu** (not from a game already running in
   another chapter), so the decl is parsed after the map package is mounted.
4. Look at Sebastian's clothes and take a screenshot.
5. If it hangs, wait about a minute; the writer flushes every line, so the tail
   is already on disk. The log is
   `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log`
   (not `<install>\base`).
6. **While it is still hung**, run the read-only live snapshot and send its
   output:

```powershell
cd tew_texture_import
.venv\Scripts\python scripts\diag_batch.py
```

   It reads the process only; it writes nothing. If it says access denied, run
   the same command from an elevated prompt.

Expected, choosing the matching row:

| what you see | meaning |
|---|---|
| **B8 observed: loading screen hangs at the same 2931 batch** | One new failed image: `pl0000_clothes_i_ng` (R8 materialmap) used as `diffusemap`. B8b is implemented with a BC1 `hand_p_ng` diffuse; see `docs/b8b.md`. |
| B8 hypothetical: load completes, clothes show wrong/shared maps | The non-virtual path would be fine; that did **not** happen. |
| B2 hypothetical: **red clothes** (tinted set) | The decl would have loaded with `usevirtualmapping 0`; it did not. B2 hung. |
| B2 hypothetical: modded antique-waistcoat diffuse, no red (normal set) | Same; B2 hung before this could be seen. |
| **Loading screen hangs** (disk 0, one thread busy) | Check the last line. If it is `BeginBackgroundLoads ... numFiles[2931]` with no End, the player background batch is stuck (B2's failure mode; see `vt_wait_analysis.md` 2.6). If it is `pages locked in ...` or `BeginPreloading`, it is the VT feedback wait (section 2.4). |
| **Exactly the original outfit, unchanged** | The patched copy was not the one used, or a decl cached from an earlier chapter was reused. Quit to the desktop, relaunch, load the save again. If still unchanged, run `status` and see section 4. |
| Broken shading: black, flat grey, pink/checker | The decl loaded (so the package patch worked) but the image set or shader path is wrong. Check the log lines in section 3 and the loose file names/sizes. |

## 3. Console checks (optional but useful)

Open the console (`~`) after the save has loaded:

```
listImages files
findImageInMaterial characters/pl/pl0000/model/texture/hand_p_ng
```

* `findImageInMaterial <imageName>` takes an **image name**, not a material
  name. It prints `image '<name>' is used in the following materials:` and the
  material list, or `Image not found.` To find the material's images, run it for
  each candidate image. `listImages files` prints the exact image names.
* If the clothes material appears under `hand_p_ng` (the B8c diffuse), the decl
  maps are bound to the material stages. The VT page tables (`_vmtrpagetable`,
  `_physicalvmtrpages*`) are material render parameters, not normal image
  stages, so `findImageInMaterial` will not list them.
* `listImages files` should list those shipped names once they are loaded.

Quit, then run the checker:

```powershell
.venv\Scripts\python scripts\check_clothes_log.py --variant b8
```

It always archives the log first as
`<work>\logs\qconsole_<YYYYmmdd-HHMMSS>_<variant>.log`, so a later run cannot
overwrite this baseline. It then prints the background-batch state, one count
per unshipped image name, any decl/reader errors, and a verdict.

For **B8** the verdict is `PASS (B8)` when the log reached
`SpecificationComplete`; the unshipped-name counts stay zero because the decl
no longer asks for them. For **B2/unpatched** the verdict is `PASS` only when
all six `Loose file missing from package` lines appear. The manual equivalent
for the batch check is:

```powershell
Select-String -Path "$env:USERPROFILE\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log" `
    -Pattern "BeginBackgroundLoads|EndBackgroundLoads|SpecificationComplete"
```

For **B2** the earlier prediction was a `Couldn't open page file
'.../none.pages'` line and no VT page lock for the clothes material. Neither
appeared: the load never reached the page-file code, so that signal cannot be
used. For **B8** no such line is expected at all; the six maps are shipped and
`usevirtualmapping 0` means there is no page file for this material.

If the log shows `couldn't read production file` or
`Missing decl ... pl00_clothes_c_ng`, the decl patch did not reach the copy
being loaded; send the log.

## 4. If the clothes stay unchanged

Run, in this order:

```powershell
.venv\Scripts\python scripts\patch_packages.py status --game-root <GAME_ROOT>
.venv\Scripts\python scripts\check_clothes_log.py  --variant b8 --game-root <GAME_ROOT>
```

* every row `patched`, checker `PASS (B8)` but the clothes still look like the
  original outfit -> the material is not the one being rendered (cached decl or
  the damage variant `pl00_clothes_damage_c_ng.decl`, which uses the same six
  names and is not patched).
* every row `patched`, checker `NO loose-file lines` on a B2/unpatched run ->
  the material never asked for the loose maps; the remaining causes are a cached
  decl, the damage variant, or a map whose package was not in the 21 (none is
  expected).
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
* the `check_clothes_log.py` output and the archived log path it prints
  (`<work>\logs\qconsole_<timestamp>_<variant>.log`);
* the `diag_batch.py` output taken while the game was hung;
* the `ew_layer_log.py` output;
* a before/after screenshot;
* `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log`;
* the `findImageInMaterial` and `listImages` output if the console was used;
* if it failed, the exact outcome row from section 2.

Do not patch the `_old` install, the sandbox, or the save/profile folders.
