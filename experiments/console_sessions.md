# Console and Cheat Engine sessions: planned, run, result

Summary: so far, only static analysis (REA/Ghidra and a script over the exe), the sandbox copy and its manifest, the swap donor files, and the layer-logging patch have run. No console command has been typed in the game, the sandbox has never been launched, no profile backup exists, and no CE session has run. The one in-game success is the patched log writer (dated logs on 2026-11-05 and 2026-11-11). One earlier attempt failed (REA would not start). Status is the best reading of the files on disk; "unknown" means the output does not settle it.

## 1. Session table

| # | session / step | planned in | run? | result | failures and notes |
|---|---|---|---|---|---|
| 1 | REA read of the exe (first try) | checkpoint 1 | **failed** | no output | REA returned "do not repeat this startup" and was not on PATH. Superseded by #2 |
| 2 | C0 console tools check (REA/Ghidra) | console_tools_check.md (2026-11-17) | yes (static) | set/toggle gate, flag bits, productionMode = 3 (static), dispatch ungated, five image commands registered, the eight plan cvars all console-locked | none against this set. Contradictions logged in `engine/console.md` and CON-03 to CON-06 |
| 3 | gate_scan.py over `.text` | C0 §1d | yes | 5,877,156 instructions in 68.2 s; productionMode has exactly 3 writers (0, 4, 3), all in the startup initializer; 194 readers | output in `dump\texture_import\gate_scan.txt` |
| 4 | production-branch check (FUN_140086060, FUN_140087D60) | addendum | yes (static) | no launch option can lower productionMode | the vtable-residual assumption is noted in the addendum |
| 5 | sandbox copy (robocopy, `<stock install>` → `_sandbox`) | sandbox.md §3 | yes | 300 files, 58.349 GB, 0 failed, 4 min 39 s | `qconsole.log` excluded by the copy |
| 6 | `sandbox.py manifest` | sandbox.md §4 | yes | 300 files, 62.65 GB (2026-11-17 10:16) | manifest in `dump\texture_import\sandbox\` |
| 7 | `sandbox.py verify` (baseline) | sandbox.md §3 | yes | changed 0, missing 0, extra 0 (10:30) | `verify_baseline.log` is UTF-16 |
| 8 | `sandbox.py` self-test on a synthetic 3-file mini-sandbox | sandbox.md §4 | yes (per doc) | manifest, change, verify, clean and restore all behaved | test folder is in `%TEMP%`, not visible here |
| 9 | swap donor build (`make_test_textures.py`) | checkpoint 2 | yes | four 5,592,646 B `.bimage` files; magenta pixel (0,0) = 255,0,255,255 | `dump\texture_import\session\swap\` (2026-11-17 10:26) |
| 10 | layer-logging writer patch (`ew_layer_log.py`) | layer_logging.md | **yes (in game)** | `qconsole.log` opened and logged in the 2026-11-11 run, after the patch | the 2026-11-05 log has the same header (opened 18:29:03). Default behaviour without the patch is unproven (CON-03) |
| 11 | profile backup (Saved Games, LocalAppData, reg export) | sandbox.md §3a; console_session_1 §0 | **not run** | no `profile_backup_*` folder found | must run before any sandbox launch (CON-12) |
| 12 | sandbox launch (`EvilWithin.exe` direct) | sandbox.md §3, §6 | **not run** | no evidence of a launch | fallbacks in sandbox.md §6 (CON-08) |
| 13 | console session 1 §1: baseline run | console_session_1 §1 | **not run** | no `baseline.log`, no screenshot | (CON-09) |
| 14 | console session 1 §2: launch-line probe `+set resourceLoader_verbose 1` | console_session_1 §2 | **not run** | none | launch-line `+set` is unproven (CON-01) |
| 15 | console session 1 §3: `listImages files`, `findImageInMaterial`, `writeImage` | console_session_1 §3 | **unknown** | `dump\texture_import\session\pl0010_hair_c_ng.tga` exists (2048×2048, 32 bpp, 2026-11-17 13:20) | the file fits the `writeImage` format, but the log, the `listImages` output and the `texture_dump\` folder are missing, so the source is not recorded (CON-09) |
| 16 | console session 1 §4: donor swap attempt 1 (loose `base\generated\...`) | console_session_1 §4 | **not run** | none | expected: hair unchanged (package wins). Depends on #12 and #11 |
| 17 | console session 1 §5: magenta swap attempt 2 (`base\textures\...`) | console_session_1 §5 | **not run** | none | run only if #16 shows no change |
| 18 | console session 1 §6: hot reload with `image_allowreloads` | console_session_1 §6 | **not run** | none | needs #14 to pass or CE patch B (CON-14) |
| 19 | console session 2: clothes image names, `writeImage` ground truth | console_session_2.md | **not run** | none | needs #12 first (CON-10) |
| 20 | CE session 1 §1: read productionMode, loadLooseFiles, image_allowreloads | ce_session_1 §1 | **not run** | none | expected 3, 1, 0 (CON-02) |
| 21 | CE session 1 §2: patch A (`EvilWithin.exe+84DB2` → `90 90`) | ce_session_1 §2 | **not run** | none | memory only; no side effects expected |
| 22 | CE session 1 §4: patch B (productionMode 3 → 0) | ce_session_1 §4 | **not run** | none | wider change (194 readers); use only if A fails |
| 23 | CE session 1 §5: hot reload with patch A or B | ce_session_1 §5 | **not run** | none | depends on #21 |
| 24 | `set_cvar_live.py` (live cvar write at obj+0x28) | docstring | **not run** | none | untested whether the write reaches the cell readers use (CON-15) |
| 25 | `set` on a 0x10 cvar from the console (for example `com_allowConsole`) | cvars.md | **not run** | none | expected to work (0x10) |

**2026-11-20:** #21 (loose-first gate patch A) is implemented for the running retail game by `tew_texture_import/scripts/dev_mode.py` (`EvilWithin.exe+84DB2`, `7D 74` -> `90 90`, memory only). Still **not run**. The cvar route (`com_production`, `com_forcePreproduction`) is dead; #22/#23 remain not run.

## 2. Failed attempts and dead ends

- REA could not start in an earlier session ("do not repeat this startup", `rea` not on PATH). It was replaced by the C0 Ghidra run (#2). [Failure, resolved]
- The console gate cannot be opened from the console, and no cvar or command lowers productionMode. [Negative result, static, #2 and #4]
- `conDump`, `Print`, `List`, `Reload` and `RenameResource` print the removal notice and are not usable. [Negative result, static]
- Loose-file override of a packaged texture is expected to fail at productionMode 3. [Expected negative, static; not yet tested (#16)]
- Per-material VT override is not available from any cvar or command. [Negative result, static, C0 §4]

## 3. What to run next, in order

1. Profile backup (#11), then sandbox launch (#12). Nothing else should run before these.
2. ~~Settle the log question (CON-03, CON-04): one unpatched launch, then check for `qconsole.log`.~~ → CON-03 closed 2026-11-19 on the static reading (the writer is never registered; logs come only from `ew_layer_log.py`, which every 2026-11-19 texture run used; `engine/console.md` s.6). CON-04 (rename target) stays open.

Note 2026-11-19: the texture-import runs of that day (`experiments/texture_import_tests.md` s.2b) were all in the real install, run by the user; none of the steps in this list (#11 profile backup, #12 sandbox launch, #14, #16 donor swap) is recorded as run.
3. Launch-line probe (#14).
4. Console session 1 §1 and §3 (baseline and image commands), then the donor swap (#16).
5. CE session 1 §1 (read the three values) before any patch.

## Sources

- `tew_texture_import/docs/console_tools_check.md`, `console_session_1.md`, `console_session_2.md`, `ce_session_1.md`, `sandbox.md`
- `layer_logging.md (not in this repo)`, `set_cvar_live.py (not in this repo)`
- `dump/texture_import/gate_scan.txt (not in this repo)`, `dump/texture_import/sandbox/` (manifest, `verify_baseline.log`, `manifest.log`, `robocopy_sandbox.log`), `dump/texture_import/session/` (`pl0010_hair_c_ng.tga`, `swap/`)
- `<live install>\logs\` (dated logs)
- `TEW_Knowledge/history/claude_project/texture_import_checkpoint1.md`, `texture_import_checkpoint2.md`, `texture_import_checkpoint2_addendum.md`
