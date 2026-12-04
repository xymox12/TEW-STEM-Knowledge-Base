# Task B — sandbox build check and proposal

## 1. Build check (both installs)

The texture page decoder is the game's own code at fixed RVAs, so the build must
match the fingerprint the export projects already use.

| install | `EvilWithin.exe` size | sha256 | verdict |
|---|---:|---|---|
| `TheEvilWithin_old` (workspace root) | 39,395,328 B | `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db` | known retail build |
| `<GAME_ROOT>` | 39,395,328 B | `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db` | same build |

Both match the fingerprint in `tew_map_export/README.md` §Build check
(`6310988039db58fc…14db`, 39,395,328 B).

## 2. Size of the sandbox

Game data only (no `Command_console`, which is our tooling and is not needed by
the game):

| path | size | files |
|---|---:|---:|
| `base\` | 19.64 GB | 224 |
| `virtualtextures\` | 38.65 GB | 54 |
| root (`EvilWithin.exe`, DLLs, `.egstore`) | 0.06 GB | 11 |
| **total** | **58.34 GB** | **289** |

Free space on `D:` is 387 GB, on `C:` 1,623 GB. **Proposed location:
`<SANDBOX>`** (same drive as the reference install, so
the copy is a local file copy).

A full folder copy including `Command_console` would be ~94 GB; that is not
needed. The sandbox must contain `EvilWithin.exe` and the folders above.

## 3. The copy (done — approved)

```powershell
robocopy "<OLD_GAME_ROOT>" "<SANDBOX>" `
    /E /XD "<COMMAND_CONSOLE>" /XF qconsole.log /R:1 /W:1
```

Result: **300 files, 58.349 GB, 4 min 39 s, 0 failed, 0 mismatched**. The copy
contains `.egstore`, `_dll_backup`, `base`, `virtualtextures`, the exe and the
DLLs; `Command_console` is excluded. `debug.log` and
`chapter6_opening_map.html` came along because they sit in the game root
(66 B and 53 KB).

`sandbox.py manifest` ran immediately afterwards:
`<work>\sandbox\TheEvilWithin_sandbox.manifest.json`, **300 files, 62.65 GB**
(sum of file sizes; the copy figure is robocopy's own total). A full
`sandbox.py verify` right after the copy reports **changed 0 / missing 0 /
extra 0**; the manifest's `EvilWithin.exe` entry is the known sha256
`6310988039db58fc…14db`, and no `Command_console/` path is in it.

## 3a. Shared user-profile state (back this up before the first launch)

The game does **not** keep saves or config inside the install. It asks Windows
for the Saved Games known folder (`SHGetKnownFolderPath` with
`{4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4}`, confirmed at `0x1415caff0`) and
appends `\TangoGameworks\The Evil Within`, with an `(Epic)` SKU suffix on this
build. The file cache uses `%LOCALAPPDATA%`, and one registry key holds an
`Initialized` flag.

| what | path |
|---|---|
| saves | `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\savegame\` |
| config | `…\The Evil Within (Epic)\base\the evil withinConfig.cfg` |
| log | `…\The Evil Within (Epic)\base\qconsole.log` |
| file cache | `%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin` (1 GiB) + `FileCacheHeader.bin` |
| registry | `HKCU\Software\TangoGameworks\The Evil Within\Epic` |

Because the paths are keyed by game name, **the sandbox and both installs share
them**. `sandbox.py` only covers the game folder, so back the profile up by hand
before the first sandbox launch:

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$dst   = "<work>\session\profile_backup_$stamp"
robocopy "$env:USERPROFILE\Saved Games\TangoGameworks\The Evil Within (Epic)" "$dst\SavedGames" /E /R:1 /W:1
robocopy "$env:LOCALAPPDATA\TangoGameworks\The Evil Within_ng (Epic)" "$dst\LocalAppData" /E /R:1 /W:1
reg export "HKCU\Software\TangoGameworks\The Evil Within\Epic" "$dst\TangoGameworks.reg" /y
```

The config file is rewritten by the game on exit, and the 1 GiB cache is
regenerated; the backup is the restore point, not something the pipeline
restores automatically.

## 4. `scripts/sandbox.py`

| command | what it does |
|---|---|
| `manifest` | sha256 every file under the sandbox → `<work>/sandbox/<name>.manifest.json` |
| `verify` | re-hash and print `changed` / `missing` / `extra`; exit 1 on any |
| `restore` | copy the changed/missing files back from the reference install and check each restored file against the manifest |
| `clean` | list every file not in the manifest; with `--yes` move them to `<sandbox>\_to_delete\<timestamp>\` |
| `info` | path, file count, size, free space |

Safety: `--sandbox`/`TEW_SANDBOX` is required (no guessed default); the target
must contain `EvilWithin.exe`; it must not be, contain, or sit inside
`TEW_GAME_ROOT`; drive roots are refused; `clean` moves, never deletes;
`restore` writes only manifest paths under the sandbox. The manifest itself is
kept in the work folder, not in the sandbox, so a stray manifest can never be
mistaken for game data.

Tested on a synthetic 3-file mini-sandbox in the system temp folder: manifest →
edit one file + add one file → `verify` reports `changed 1 / extra 1` →
`clean --yes` moves the extra → `restore` copies the edited file back (and
refuses when the reference install has no such file). The test sandbox is still
there (`%TEMP%\sandbox_test`); it contains no game data.

## 5. Disk/time estimate

| step | estimate |
|---|---|
| copy 58.34 GB | 5–15 min on the current disk |
| `sandbox.py manifest` (58 GB read) | 5–12 min |
| `verify` (58 GB read) | 5–12 min |
| `restore` (one 3 MB file) | < 1 s |

## 6. If the sandbox copy does not launch

Not worked around by this project. Options to report after the user tries:

1. **Launch the exe directly** (`<sandbox>\EvilWithin.exe`) instead of through
   the Epic launcher. The build has `EOSSDK-Win64-Shipping.dll` but the retail
   Epic wrapper is not required to start the game.
2. **Epic entitlement tied to the install path.** If EOS refuses a copied
   folder, the alternatives are (a) move the real install with Epic's own
   "move install" feature and sandbox the old path, or (b) use a second Windows
   user where the same library path is free. Both are user actions.
3. **File-system redirection** (junctions/symlinks) would defeat the purpose
   (writes would reach the real install), so it is not proposed.
4. Last resort: run the swap test in the real install with a pre-made
   `manifest` of the single file and a verified `restore`. That breaks the
   "sandbox only" rule, so it needs explicit approval.
