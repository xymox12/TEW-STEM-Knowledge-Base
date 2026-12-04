# Console: dispatch, cvar setters, gates, and what we can use

Summary: command dispatch is not gated, so the registered commands run from the console in any production mode. The cvar `set` path is gated: only cvars with flag 0x10 can be set from the console, and productionMode is always 3 so there is no other way through. Launch-line `+set` for ordinary cvars is unproven and has not been run. 494 command names are known: 189 work (static only), 9 are no-op stubs, 296 are removed. Registries: `registries/_parts/con__console_commands.csv`, `con__cvars.csv`, `con__exe_addresses.csv`, `con__open_items.csv` (built by `history/notes/scripts/parse_con.py`). Evidence for everything here is static unless marked otherwise. No console command has been run in the game yet.

## 1. Command dispatch (not gated) [static, C0 §1c]

- Dispatcher `FUN_140d5afb0` (`0x140D5AFB0`) walks the registered command list, compares names case-insensitively (`idStr::Icmp`), and calls the handler. No production-mode check and no cheat-flag check.
- If no command matches, it falls through to the cvar system `Command` (vtable slot 0x68, the gated force=0 setter) and prints `Unknown command '%s'`.
- Removed commands are also not gated at dispatch. They are registered with a handler that prints `CONSOLE COMMAND REMOVED IN SHIPPING RETAIL: <name> <desc>` (format string `0x141550388`).
- Not yet tested in game (CON-18). Our image commands (section 5) are verified as registered in `FUN_1402377C0`.

## 2. Command inventory [static, console_cmds.md, C0]

Full command table with handler addresses and descriptions: [console_cmds.md in the public repo](https://github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars/blob/main/console_cmds.md). This section keeps the counts and the KB's corrections only; `registries/console_commands.csv` holds the per-command rows.

| status | count | meaning |
|---|---:|---|
| works | 189 | real handler present. 188 from console_cmds.md, plus `vt_setSource` (see below) |
| stub | 9 | handler is the empty `return` at `0x140A2B800` (prints nothing) |
| removed | 296 | prints the removal notice and does nothing |

- ~~`vt_setSource` is a no-op stub at `0x140A2B800` (console_cmds.md, 2026-11-06)~~ → live command, handler `FUN_1402D4C00`, which loads `../virtualtextures/<name>_vmtr.pages` (C0, 2026-11-17). Unresolved, see CON-05 and CON-06.
- Stubs: `activateConsole`, `changeBoogeymanGpuParticleParameter`, `clear`, `disasmScript`, `idStudio`, `listTangoRenderModelParticles`, `restartmaphere`, `script`, `swapThirdPerson`.
- Removed (examples, all print the notice): `conDump`, `Reload`, `Print`, `List`, `RenameResource`, `wsImageDiffer`, `yawToVector`. Replacements in section 5.
- Unverified: console_cmds.md has uncommitted edits (teleportCam; a note that the file logger is inert). The logger note conflicts with `layer_logging.md` (see section 6). CON-07.

## 3. Cvar setters and the gate [static, C0 §1, §1b]

The flag-bit decode and patch recipes are also in [cvar_flags_and_gates.md in the public repo](https://github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars/blob/main/cvar_flags_and_gates.md). The KB adds the counts per gate result and the in-game status.

Registration (`FUN_140d495c0` → `FUN_140d4aab0`) stores flags at `obj+0x48` after this adjustment:

```
if ((flags & 0x1C010) == 0)  flags |= 0x8;                 // cheat
else                         flags = (flags & ~8) | 0x10;  // init/settable
```

Set and toggle (`0x140D4D320`, `0x140D4D4A0`), in order:

```
if (flags & 0x4000) -> "%s can only be set on the command line"; return
if (flags & 0x8000) -> "%s is read only"; return
if ((3 < productionMode) || (flags & 0x10)) -> set
else                                         -> silent return
```

| bit | meaning |
|---|---|
| 0x1 | archive |
| 0x2 | system |
| 0x4 | renderer |
| 0x8 | cheat (auto-set when none of 0x1C010 is present) |
| 0x10 | init/settable: the only bit that lets the console set a value |
| 0x4000 | command line only |
| 0x8000 | read only |
| 0x10000 | archived in production (warning when set) |

Consequence: `productionMode` is 3 (section 4), so `3 < productionMode` is false and only 0x10 counts. Without 0x10 the console refuses silently.

Setter paths:

| path | handler | gate |
|---|---|---|
| console `set` | `0x140D4D320` | gated (force=0) |
| console `toggle` | `0x140D4D4A0` | gated (force=0) |
| bare `name value` | vtable slot 0x68, `FUN_140d4a150` | gated (force=0) |
| engine setter | vtable `0x1417B3768` slot 0x28, `FUN_140d4c1a0` → `FUN_140d4bd00(cvar, value, force=1)` | none: skips 0x4000, 0x8000 and the production check |

Counts for all 3,326 cvars, from cvars.md flags with the rule above [static, computed by `parse_con.py`; the rule was checked by C0 on about 8 cvars, the rest is [assumption]]:

| console result | count |
|---|---:|
| settable (0x10) | 608 |
| refused silently (no 0x10) | 2,654 |
| refused, command line only (0x4000) | 35 |
| refused, read only (0x8000) | 29 |

The 2,654 includes **77** cvars whose `cvars.md` flags cell is `—`. `parse_con.py` treats a blank flags cell as 0 (l.176-177, l.246), so these 77 fall into "refused silently" by default; their real flags were never read [assumption]. The 77 rows carry the note `cvars.md flags/refs cell blank (—); treated as 0` in `registries/cvars.csv`.

Cvars the console refuses that matter here (all in `con__cvars.csv`): `resource_loadLooseFiles`, `resource_showLoads`, `resource_showLoadFileFromPackage`, `resourceLoader_verbose`, `fs_debug`, `fs_reportReads`, `image_allowreloads`, `resource_packageStaysResident`, `vt_loadDevlopmentVMTRPages`, `vt_allowDevelopmentPages`, `logFile`. Command-line-only: `fs_basepath`, `fs_savepath`, `fs_installpath`, `fs_generatedPath`, `com_forcePreproduction`.

Settable but useless here: `vt_filePath` and `vt_filePathVmtrOverride` (0x10, no readers; the VT init writes them). `vt_genMissingPages` (0x12) is settable and writes page files, so do not use it.

Dead: `com_production` (no reads), `com_forcePreproduction` (no reads), `com_productionTestBuild` (only one read, not on the SetProduction path).

## 4. The production gate [static, C0 §1a, §1d]

- `productionMode` (`0x149C9EE40`, RVA `0x9C9EE40`) is written in exactly three places, all in the startup initializer: `0x140086151` = 0 (dead), `0x14008617A` = 4, `0x140086195` = 3. No address of the global is materialised anywhere else (gate_scan over 5,877,156 instructions; 194 readers).
- The only branch that could write 0 is the development branch of `FUN_140086060` (`idLib::SetProduction`). The virtual it calls (`FUN_140087D60`) has no failure return, so this exe always takes the production branch. Result: productionMode = 3 always.
- No launch option, cvar or command can lower productionMode to 2 or less. `com_production` and `com_forcePreproduction` are dead, and `com_productionTestBuild` is not on this path. A “preproduction” run does not exist in this build. 2026-11-20: the loose-first gate can be patched in memory instead (`tew_texture_import/scripts/dev_mode.py`, `7D 74` -> `90 90`), leaving production at 3; built, not run.
- The only memory-level changes are the CE patches in `ce_session_1.md` (section 7). Neither is applied.
- Runtime value 3 is still unverified in game (CON-02).
- `vt_setSource <name>` has its own source gate, `2 < productionMode` (`tew_texture_import/docs/console_tools_check.md`, vt_setSource section: "production-gated `2 < productionMode`"). At productionMode 3 it passes (3 > 2) [static, C0].

## 5. Useful commands for our work [static handlers, not run in game]

| command | handler | use | notes |
|---|---|---|---|
| `listImages [mode]` | `0x140237890` | list loaded image names. Modes: `unloaded scratch files cubes covers isolated block active sorted touched classify oversized` | use `files` for the material image names |
| `findImageInMaterial <image>` | `0x1402373B0` | which materials use an image | prints `Image not found.` if the name is wrong |
| `writeImage <dest.tga> <image name>` | `0x140238CD0` | write a loaded image as TGA (ground truth for the decoder) | second argument is the **image name** from `listImages`, despite the usage text saying `<imageProgram>` |
| `testImage <image>` | `0x140285440` | show an image on screen | not needed for our work |
| `reloadNonVirtualMaterials` | `0x140238700` | re-check image file times and reload changed images | needs `image_allowreloads` = 1 while productionMode != 0. That cvar defaults to 0 and is console-locked (CON-14) |
| `find <text>` | `0x140042600` | list console entries containing text | replaces removed `Print` |
| `dir` / `dirtree` | `0x140D4F4C0` / `0x140D4F280` | list files | replace removed `List` |
| `vt_setSource <name>` | `0x1402D4C00` (static) | switch the whole VT atlas to `<name>_vmtr.pages` | whole atlas only; fatal if missing (CON-05) |
| `teleport <entity>` | see console_cmds.md | move the player | prefer over raw coordinates; see `nextmap.md` |

- `conDump` (removed): the engine log is the replacement. Its state is in section 6.
- `Reload` (removed): use `reloadNonVirtualMaterials`.
- `RenameResource` (removed): no replacement needed.

## 6. Logging: where qconsole.log comes from [static + observed, layer_logging.md; CON-03, CON-04]

- The engine's `idLogFileWriter` (`EvilWithin.exe+0x2258C68`) is never registered as a print listener (only `idConsoleLocal::Init` at `0x140065C6D` registers the console sink; `RegisterPrintListener` is `0x140D47F00`). So `logFile`, `logFile_SystemRunning` and `logFileName` are set correctly and do nothing.
- Observed: `layer_logging.md` says `qconsole.log` is never created. The patched writer, linked at runtime with `ew_layer_log.py`, does produce it. Dated logs in `<live install>\logs\` (Thu Nov 05 and Wed Nov 11 2026) contain the header `log file 'qconsole.log' opened on Wed Nov 11 11:07:51 2026`, so the patched writer ran in those sessions.
- ~~The engine already writes `base\qconsole.log` by default (logFile=1)~~ → not supported by layer_logging.md (default: never created). C0 wrote the default-logging line statically; console_session_1 §0 relies on it. ~~Open: CON-03.~~ → settled 2026-11-19: a direct-call scan finds exactly one caller of `RegisterPrintListener` (`idConsoleLocal::Init`, console sink only), so `logFile`, `logFile_SystemRunning` and `logFileName` are inert; `+set logFile 2`, `-log`, `con_logfile` and `conDump` do nothing; `qconsole.log` exists only after `ew_layer_log.py` links the writer (run at the main menu; it also sets `logFile 2` and `g_debugLayers 1`). All 2026-11-19 test logs were made that way. [static, vt_wait_analysis.md s.1; procedure in package_test_sheet.md s.2] An unpatched launch that checks for the file is still not recorded; CON-03 closed on the static reading.
- Path: `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log` (see paths.md). ~~The earlier `<sandbox>\base\qconsole.log`~~ → not the log location; the path above is correct (2026-11-17, `paths.md` correction, checkpoint 2 addendum).
- On clean exit, layer_logging.md says the writer renames the file to `Saved Games\...\logs\qconsole.log`. The dated files are in the install folder's `logs\` instead. Open: CON-04.
- ~~Early copy (`<live install>\Command_console\ew_layer_log.py` docstring and `layer_logging.md`, 2026-11-05): the log is `<install>\base\qconsole.log` while the game runs and is renamed to `<install>\logs\qconsole.log` on clean exit~~ → the path the writer reports from `--check` is the Saved Games `base\` path (later copy, 2026-11-17). The early rename target does fit the install-folder `logs\` files, so CON-04 stays open. [doc, early copy, patched-writer era]
- Early copy (2026-11-05) also says statically that retail never creates the file because the writer is not linked. ~~It records no unpatched launch, so CON-03 stays open.~~ → agrees with the 2026-11-19 reading above (CON-03 closed). [static, early copy]
- After a hang the file stays in Saved Games `base\qconsole.log` (the 2026-11-19 hang logs were read there); vt_wait_analysis.md s.1 states that a clean exit renames it to Saved Games `...\logs\qconsole.log`. That rename target is not checked against a listing (CON-04 open). [in-game for the hang case; doc for the rename]
- Logging is needed for every test in console_session_1/2, so this has to be settled before those run.

## 7. The +set launch line [unproven]

- The engine setter is force=1 and skips the gate (section 3). The 0x4000 cvars are refused from the console and must be set through the force path at startup, so a startup path that uses force exists.
- The command-line tokenizer was not found in the exe (no literal `+set`, no direct call site to the setter). So `+set <cvar> <value>` for ordinary cvars is unproven (CON-01).
- Probe defined (not run): launch `EvilWithin.exe +set resourceLoader_verbose 1`, load a save, then search qconsole.log for `ResourceLoader: call load`. Lines present means launch-line sets work. No lines means they are gated too, and every launch-line cvar step is skipped.
- CE patch A and B (section 4) are the only other way to change the loose-file gate. They are memory-only and not applied.

## 8. Live cvar poking: set_cvar_live.py [static reading; never run]

- Technique: find the cvar name string in the exe image; find writable qwords that point to it; the idCVar object is that qword minus `0x30`. Name pointer at `obj+0x30`, cached int value at `obj+0x28`, flags at `obj+0x48`.
- It writes the value at `obj+0x28` directly with `WriteProcessMemory`, so it bypasses the console gate. Without `--apply` it only reads. It needs an admin `OpenProcess` on a running `EvilWithin.exe`, and imports `ew_layer_log` for the process lookup.
- Open: C0 says the cached globals (e.g. `0x1428CD4D8` for `resource_loadLooseFiles`) are written only through the cvar object. Whether `obj+0x28` is the cell all readers use is untested (CON-15). Do a read-back on a harmless cvar before relying on it.
- No run is recorded anywhere in the docs.

## Sources

- Public repo, [console_cmds.md](https://github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars/blob/main/console_cmds.md) and [notes/cvars.md](https://github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars/blob/main/notes/cvars.md) (the linked `Command_console` folder is the same repo; it had uncommitted stub-count and `vt_setSource` corrections on 2026-12-04, not yet committed)
- [cvar_flags_and_gates.md](https://github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars/blob/main/cvar_flags_and_gates.md)
- `set_cvar_live.py (not in this repo)` (docstring and body)
- `layer_logging.md (not in this repo)`
- `tew_texture_import/docs/console_tools_check.md` (C0, 2026-11-17)
- `tew_texture_import/docs/console_session_1.md`, `console_session_2.md`, `ce_session_1.md`, `sandbox.md`
- `dump/texture_import/gate_scan.txt (not in this repo)`
- `TEW_Knowledge/history/claude_project/texture_import_checkpoint1.md`, `texture_import_checkpoint2.md`, `texture_import_checkpoint2_addendum.md`
- `<live install>\logs\` (dated logs, read via mount)
- `history/notes/scripts/parse_con.py` (registry parts)
