# Console session 1 — load trace, image names, ground truth, hair swap test

One sitting, sandbox only. Everything below uses only handlers C0 found live.
`conDump`, `Reload`, `Print`, `List` and `RenameResource` are removed in this
build and are **not** used; the engine log replaces `conDump`.

| | |
|---|---|
| Sandbox | `<SANDBOX>` |
| Log | `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log` (the sandbox writes there, not into the game folder) |
| Saves / config | `…\Saved Games\TangoGameworks\The Evil Within (Epic)\base\savegame\` and `…\base\the evil withinConfig.cfg` |
| Cache | `%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin` (1 GiB) |
| Registry | `HKCU\Software\TangoGameworks\The Evil Within\Epic` |
| Target | `characters/pl/pl0010/model/texture/pl0010_hair_c_ng` (hair colour sheet, 2048², 10 mips, BC3) |
| Loose destination (attempt 1) | `<sandbox>\base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage` |
| Loose destination (attempt 2) | `<sandbox>\base\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage` |
| Payloads | `Command_console\dump\texture_import\session\swap\` (already built) |

Payloads:

| file | what | visual |
|---|---|---|
| `pl1010_hair_c_ng_donor.bimage` | Kidman's hair colour, original bytes | clearly lighter (mean RGB 63/44/30 vs Sebastian's 24/20/18) |
| `pl9000_hair_c_ng_donor.bimage` | Joseph's hair colour, original bytes | greyish, close in brightness |
| `pl0010_hair_c_ng_magenta.bimage` | hand-built solid magenta, same header and mip chain | unmistakable |
| `pl9000_head_s_ng_donor.bimage` | backup test for the face spec map (`pl0000_head_s_ng`) | shine only; use only if asked |

All four are 5,592,646 B and exactly match the target's geometry and codec
(2048×2048, 10 mips, BC3, format code 10). `sandbox.py manifest` has already
run on this copy, so any file you add is visible to `sandbox.py clean`.

**What C0 predicts.** `productionMode` is 3 in this build (the only writer takes
its production branch unconditionally), and the loose-file lookup
(`FUN_140084D90`) tries the loose file before the package only when
`productionMode <= 2`. So the static expectation is **the hair stays unchanged**
in §4; the session is the confirmation. If it *does* change, that contradicts
the static reading and is the more important result.

## 0. Before the first launch — back up the shared user state

The sandbox shares the user-profile folders with the real install (the paths are
keyed by game name, not by install path). Back them up **before** launching.
Nothing here deletes anything; it copies.

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$dst   = "<COMMAND_CONSOLE>\dump\texture_import\session\profile_backup_$stamp"
New-Item -ItemType Directory -Force $dst | Out-Null

# saves + config + qconsole.log
robocopy "$env:USERPROFILE\Saved Games\TangoGameworks\The Evil Within (Epic)" "$dst\SavedGames" /E /R:1 /W:1

# file cache (1 GiB; regenerable, but copied so a failed run can be rolled back)
robocopy "$env:LOCALAPPDATA\TangoGameworks\The Evil Within_ng (Epic)" "$dst\LocalAppData" /E /R:1 /W:1

# registry key
reg export "HKCU\Software\TangoGameworks\The Evil Within\Epic" "$dst\TangoGameworks.reg" /y
```

Keep the folder; it is the restore point if a test run corrupts config or a
save. Do not restore it unless asked.

## 1. Baseline run (no swap)

1. Launch `<sandbox>\EvilWithin.exe` directly.
2. Load the save where Sebastian is visible and the hair is on screen.
3. Note the hair colour, take a screenshot. Quit the game normally.
4. Copy `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log`
   to `Command_console\dump\texture_import\session\baseline.log`.

What I look for in it: `BeginBackgroundLoads`/`EndBackgroundLoads` per package,
the package names, and whether any per-file lines appear (baseline usually has
none). Also tell me whether the launch worked from the copy at all.

## 2. Launch-line probe (optional, but do it once)

The eight plan cvars are **console-locked**; only the launch line *might* set
them, and that path is not proven. Test it before relying on it:

```
"<sandbox>\EvilWithin.exe" +set resourceLoader_verbose 1
```

Load the same save, quit, and search `qconsole.log` for
`ResourceLoader: call load`. If the lines are there, launch-line sets work; if
not, they are gated too and every launch-line cvar step below is skipped.

## 3. Console: image inventory and ground truth

Start the game again, load the same save, open the console (`com_allowConsole`
is 1 in `default.cfg`; the usual key is `~`). Type, one at a time:

```
listImages files
```

*Expected:* a list of loaded image names. Find the three hair entries; note the
**exact spelling** the game prints (likely
`characters/pl/pl0010/model/texture/pl0010_hair_c_ng`, `_n_`, `_s_`).

```
findImageInMaterial <paste the hair colour name here>
```

*Expected:* `image '<name>' is used in the following materials:` followed by
`characters/pl/pl0010/model/texture/pl0010_hair_c_ng` (and possibly the beard or
another material that shares it). If it prints `Image not found.`, the name from
`listImages` was not exact.

```
writeImage texture_dump\pl0010_hair_c_ng.tga <same image name>
```

*Expected:* `Writing 2048x2048 image to texture_dump\pl0010_hair_c_ng.tga`.
(If the directory does not exist, create `<sandbox>\texture_dump` first.) Repeat
with the `_n_` image if `listImages` shows it:

```
writeImage texture_dump\pl0010_hair_n_ng.tga <normal map name>
```

Quit. Send me `texture_dump\*.tga` plus the log. I will compare these TGAs with
the offline decoder output — that is the `writeImage` ground-truth check.

Note: the second argument really is the **image name** (the handler resolves it
with the same lookup as `findImageInMaterial`), despite the usage text calling
it `<imageProgram>`.

## 4. Swap test — attempt 1 (donor at the primary loose path)

1. With the game closed, copy
   `Command_console\dump\texture_import\session\swap\pl1010_hair_c_ng_donor.bimage`
   to
   `<sandbox>\base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage`
   (create the folders; keep the file name exactly `pl0010_hair_c_ng.bimage`).
2. Launch, load the same save, look at the hair, screenshot. Quit.
3. Send the screenshot and the new `qconsole.log`.
4. Then run `python scripts\sandbox.py verify` (it will report exactly one
   `extra` file — the one just added) and keep the output.

*Interpretation.* Kidman's hair sheet is used **unchanged**, so:
* hair visibly lighter/blonder → the loose file wins over the package (the
  static reading is wrong; loose-first is active);
* hair unchanged → the package entry wins, as C0 predicts.

## 5. Swap test — attempt 2 (magenta, alternate root)

Only if attempt 1 showed no change. This separates “too subtle” from “not read”:

1. Remove the file from attempt 1 (`sandbox.py clean --yes` moves it to
   `_to_delete\`; do not delete it).
2. Copy `pl0010_hair_c_ng_magenta.bimage` to the **second** root:
   `<sandbox>\base\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage`
   (no `generated\`).
3. Launch, load the save, screenshot, quit, send the log.
4. Stop after this attempt.

### If both attempts fail — the Cheat Engine option

The engine has no cvar or command that can change the gate (C0 §1d: exactly
three writers, all in the startup initializer). The fallback is a two-byte
memory patch of the loose-file branch, which makes the donor load without
touching any file:

* `docs\ce_session_1.md`, §2: NOP `EvilWithin.exe+84DB2` (`7D 74` → `90 90`),
  then repeat §4 above.

Do not patch the exe on disk; the CE patch is memory-only and needs no manifest
entry.

## 6. Hot reload (only if attempt 1 or 2 changed the hair)

`image_allowreloads` is console-locked (flags 0x1) and the launch-line path is
unproven (§2). Only if §2 showed launch-line sets work:

1. Launch with `<sandbox>\EvilWithin.exe +set image_allowreloads 1` and load the
   save.
2. While the game runs, replace the loose file with
   `pl0010_hair_c_ng_magenta.bimage`.
3. In the console, type `reloadNonVirtualMaterials`.
4. Screenshot before/after. *Expected if hot reload works:* hair turns magenta
   within a second or two. If it does not, quit and report; do not retry.

## 7. After the session

1. Run `python scripts\sandbox.py clean` (lists the loose file) and
   `python scripts\sandbox.py restore` (puts any changed manifest file back).
2. Send me:
   * `baseline.log` and the post-swap `qconsole.log`;
   * `texture_dump\*.tga`;
   * screenshots (baseline, donor swap, magenta if used, hot reload);
   * the exact `listImages` / `findImageInMaterial` / `writeImage` output text
     (copy from the console or the log);
   * the `sandbox.py verify` output after each swap attempt;
   * whether the §2 probe printed `ResourceLoader: call load`.

## What each result means for stage 2

| result | reading |
|---|---|
| donor changes the hair | loose-first is active despite production 3; stage 2 can be a loose-file importer with a plain `.bimage` encoder |
| only magenta changes it | loose works but the donor was too close in colour; still a loose route |
| neither changes it | package wins (expected); stage 2 needs the package patcher, or VT research for the face |
| `writeImage` writes a TGA but `findImageInMaterial` cannot find the name | image naming differs from the material naming; the TGA still gives ground truth |
| the §2 probe prints nothing | launch-line cvars are gated too; hot reload is unavailable and every cvar stays at its shipped default |
| the game refuses to launch from the copy | stop and report; `docs/sandbox.md` §6 lists the options |
