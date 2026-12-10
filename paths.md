# Paths: installs, sandbox, saves, config, log, cache, registry, backups

Summary: (2026-11-25: `<sandbox copy>` no longer exists; the user removed it. Two installs remain on the author's machine: `<live install>` and `<stock install>`, which is now the only stock copy. `tew_texture_import` needs a sandbox only when `TEW_SANDBOX` is set, and it has no default. [data, checked 2026-11-25]) ~~there are three installs~~ → two installs remain, all the same build (`EvilWithin.exe`, 39,395,328 B, sha256 `6310988039db58fc…14db`). `<sandbox copy>` is a full copy of `<stock install>` without `Command_console`, verified 0 changed, 0 missing, 0 extra on 2026-11-17. Saves, config, the log, the file cache and the registry key live outside the install, under the user profile and `%LOCALAPPDATA%`, and the sandbox shares them with both installs. Back those up before any sandbox launch. That backup has not been run (CON-12).

## About the paths in this KB (2026-11-30, release; placeholders 2026-12-04)

**No absolute path is written anywhere in this KB outside `history/`.** Locations are named by role with these placeholders; substitute your own folders. `history/` keeps the author's original absolute paths verbatim (its never-edited rule), and they mean the same roles.

| placeholder | what it is | how the tools find it |
|---|---|---|
| `<stock install>` | an **unmodified** install of the supported build (`EvilWithin.exe` 39,395,328 B, sha256 `6310988039db…`). Every export, reference run and rebuild reads game data from here. | map: `--game`; character: `TEW_GAME_ROOT`; texture import: `config.GAME_ROOT` / `TEW_GAME_ROOT`. Default: the parent of `<Command_console>` |
| `<live install>` | the install you play and install mods into. Never used as an export source: it may hold texture mods (MAPF-OI-50). | `TEW_LIVE_ROOT` (texture import, no default; since `tew_texture_import` `d4f25de`, 2026-12-04, the installers refuse every write until it is set, and `--game-root` must name the same folder) |
| `<sandbox copy>` | a full copy of `<stock install>` for experiments (removed on the author's machine by 2026-11-25) | `TEW_SANDBOX` (texture import), no default |
| `<Command_console>` | the folder holding the three repos side by side (`tew_map_export`, `tew_character_export`, `tew_texture_import`) and their work folder `dump\`. On the author's machine it sits inside `<stock install>`, which is why the tools default the game root to its parent. | each repo's `config.py` takes it as the repo's parent folder |
| `<dump>` = `<Command_console>\dump` | default work and output folders: `chapters\`, `characters\`, `texture_import\`, `pages_index\` | `--out` (map), `TEW_WORK` (character, texture import) |
| `<TEW_STEM>` | the git repository the body-swap tool is pushed from; `<TEW_STEM>\tew_body_swap` is the **canonical copy** of `tew_body_swap` (user decision 2026-12-10). `<Command_console>\tew_body_swap` is a working copy for trying ideas and holds the live install's records (`state\`), see pipelines/body_swap.md s.6 | `bodyswap.py` runs from its own folder; `TEW_BODY_SWAP_STATE` or `--state-dir` names the install-records folder |
| `<KB>` | this knowledge base folder | — |
| `<rebuild_test>` | the scratch folder the rebuild prompts write to (`<rebuild_test>\<run name>\`); anywhere outside the KB and the repos | named in each prompt run |

Relative paths such as `Command_console\dump\texture_import\...` mean the same folder under your `<Command_console>`.

Not included in the release, and specific to the author's machine:

- **Locations named by placeholder** are where things were measured. They are kept as evidence of where a file was; the tools never need the author's layout.
- **`Command_console\dump\`** and its sub-folders (exports, logs, manifests, probes) are working output on the author's machine. A path into `dump\` cites where a measurement was saved; the file itself is not shipped.
- **`<rebuild_test>\<run>\`** folders are the rebuild-test run folders (builder output, reference exports, comparer scripts). The results are recorded in `history/notes/rebuild_test_*.md` and the prompts' History tables; the folders are not shipped.
- **The code repos** `tew_map_export`, `tew_character_export` and `tew_texture_import` are separate git repos, not part of this KB. File and line citations (`[code, file.py l.N]`) refer to them at the commits recorded in `pipelines/*.md`; `reference_code/` holds the few files a KB-only rebuild may use.
- **claude.ai links** (the "TEW release TODO" tracker, README convention 8, and the "Character and Map" project) are private to the owner. Copies of the project documents the KB cites are in `history/claude_project/` (its INDEX.md).
- **Windows user folders** (`%USERPROFILE%\Saved Games\...`, `%LOCALAPPDATA%\...`) are the game's own locations (s.2, s.3) and are the same on any machine.

## 1. Installs (the author's machine)

| folder | what | evidence |
|---|---|---|
| `<live install>` | live install. Has `base\`, `virtualtextures\`, `logs\` (dated engine logs `Thu Nov 05 18.40.42 2026.log`, `Wed Nov 11 11.50.34 2026.log`), and its own `Command_console\` (a git repo) | exe 39,395,328 B, mtime 2026-10-24. sha256 not re-checked here. Mounted and read |
| `<stock install>` | reference build and workspace root for our tools (`Command_console\`). Root has `debug.log` (66 B, from 2026-04-26) | exe 39,395,328 B, mtime 2025-02-25. Same fingerprint per sandbox.md §1 |
| ~~`<sandbox copy>`~~ (removed by 2026-11-25) | sandbox copy for tests. Game data only. Root has `EvilWithin.exe`, DLLs, `.egstore`, `_dll_backup`, `base\` (224 files), `virtualtextures\` (54 files), `chapter6_opening_map.html`, `debug.log` | sandbox.md §3. Robocopy log written 2026-11-17 10:02 |

Notes:
- `Command_console` exists in two places: `<Command_console>` (the path the docs use) and `<live install>\Command_console` (a git repo too). ~~Which one is canonical is open (CON-17).~~ → `<Command_console>` is canonical (user, 2026-11-17, CON-17 closed); the copy under `<live install>` is an early snapshot (2026-11-24, review). The registries cite the `<Command_console>` copy.
- The sandbox copy: robocopy `/E /XD Command_console /XF qconsole.log` gave 300 files, 58.349 GB, 0 failed, in 4 min 39 s (log `dump\texture_import\sandbox\robocopy_sandbox.log`). `debug.log` and `chapter6_opening_map.html` came along.
- Sandbox manifest: `Command_console\dump\texture_import\sandbox\TheEvilWithin_sandbox.manifest.json` (300 files, 62.65 GB, 2026-11-17 10:16). Verify baseline: `verify_baseline.log` at 10:30, changed 0, missing 0, extra 0.
- Sandbox launch: not tried (CON-08). The docs list fallbacks if EOS refuses a copied folder: sandbox.md §6.

## 2. Saved Games (saves, config, log)

Base folder: `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\`. The game asks Windows for the Saved Games known folder (`SHGetKnownFolderPath`, GUID `{4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4}`, code at `0x1415CAFF0`) and appends `TangoGameworks\The Evil Within`, with the `(Epic)` suffix on this build [static, sandbox.md §3a].

| what | path | evidence |
|---|---|---|
| saves | `…\base\savegame\` | sandbox.md §3a |
| config | `…\base\the evil withinConfig.cfg` (rewritten on exit) | sandbox.md §3a |
| log | `…\base\qconsole.log` | see the correction below. Only exists while the writer is linked: retail never registers the log writer, so the file is produced only after `ew_layer_log.py` links it at the main menu (2026-11-19, vt_wait_analysis.md s.1 [static]; every 2026-11-19 test log was made this way; CON-03 closed) |
| log archive | `…\logs\qconsole.log` (per layer_logging.md; unverified, CON-04) | layer_logging.md |

Correction: the log path is in Saved Games, not under the sandbox. ~~`<sandbox>\base\qconsole.log`~~ → `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log` (2026-11-17, checkpoint 2 addendum). Earlier sheets had the wrong path.

Contradiction, open: the early copy of the logger (`<live install>\Command_console\ew_layer_log.py`, 2026-11-05) gives the log as `<install>\base\qconsole.log` and the archive as `<install>\logs\qconsole.log`. The Saved Games path above is the later reading from `--check`. Both are kept until CON-04 is settled. [doc, early copy]

Shared: the paths are keyed by game name, not install path. The sandbox, `<live install>` and `<stock install>` all read and write the same saves, config and log. A sandbox test can overwrite a real save or config. That is why the backup comes first.

## 3. File cache and registry

| what | path | evidence |
|---|---|---|
| file cache | `%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin` (1 GiB) and `FileCacheHeader.bin` | sandbox.md §3a. Regenerated by the game. Stale-data risk is untested (CON-19) |
| registry | `HKCU\Software\TangoGameworks\The Evil Within\Epic` (holds an `Initialized` flag) | sandbox.md §3a |

## 4. Work folders (ours, not the game's)

- `Command_console\dump\texture_import\` holds `session\` (swap payloads, the TGA, backups), `sandbox\` (manifests, verify logs, robocopy log), `gate_scan.txt`, `bimage\`, `decoded\`, `index\`, `survey\`, `clothes\`, and similar. Not game data.
- `dump\texture_import\session\swap\` holds the four test `.bimage` donors (5,592,646 B each) and `swap_manifest.json` (built 2026-11-17 10:26). Donor checks are in `console_session_1.md` §1.
- Nothing in these folders is deleted by the docs. `sandbox.py clean` moves unexpected files to `_to_delete\<timestamp>\`.

## 4a. Texture-import work folders and backups (2026-11-19)

Root: `<Command_console>\dump\texture_import` (`<work>` in the repo docs). Not game data; outside git. [data; tew_texture_import docs]

| path | holds | source |
|---|---|---|
| `<work>\package_backup\` | the 21 original packages (8.10 GiB) written by `patch_packages.py install`, and `manifest.json` (~~all 21 `uninstalled` after B8e~~ → ~~2026-11-24: 21 entries `installed`, hair `payload` and beard `stacked: true` on `payload`, TEX-T54 (2026-11-24, review))~~ → all 21 `uninstalled` 2026-11-24 18:00 (user, command line; checked 2026-11-25) | package_patch.md s.6.1, s.7; test_register.md |
| `<live install>\virtualtextures\common_vmtr.pages.b7.bak` | the original atlas (3,547,940,032 B, sha256 `b24681fc...ee00`), kept **next to the game atlas** while a B7 patch is installed; removed by `uninstall`. A `.b7.tmp` exists only during an install. Standalone `patch_vt_pages.py` only: `install_mod.py` uses full or reverse-delta backups and `accessory_install\manifest.json` (below) (2026-11-24, review) | b7_status.md s.5; b7_real.md s.4-s.5 |
| `<work>\vt_patch\manifest.json` | B7 install manifest (original and patched sha256, backup path) | b7_encoder_e3.md s.6 |
| `<work>\logs\` | archived `qconsole_<YYYYmmdd-HHMMSS>_<variant>.log` (by `check_clothes_log.py`) and `diag_<variant>.json` (by `diag_batch.py`, UTF-16) of every 2026-11-19 run | package_test_sheet.md s.3; test_register.md |
| `<work>\vt_e3\` | tinted tiles `tiles\mip<m>_x<x>_y<y>.jxr` (1,350, 9,749,622 B, `tiles_manifest.json`), sandbox atlas copy `common_vmtr.pages` (sha256 `e40a6fae...7e7a`), manifest and logs | b7_encoder_e3.md |
| `<work>\vt_real\` | real (untinted) tiles `tiles\` (1,350, 11,585,613 B), sandbox atlas copy `common_vmtr.pages` (sha256 `a7b9d242...2f36`), manifest | b7_real.md |
| `<work>\vt_selftest\`, `<work>\vt_validate\` | repacker self-test copy; YCoCg geometry validation diffs | b7_status.md s.5; b7_plan.md s.5.2 |
| `<work>\bimage\bake\diffuse_baked.png`, `<work>\bimage\modded_src\sebastian_clothing.png` | baked 2048^2 source of the real tiles; the user's 1254^2 modded diffuse | b7_real.md s.1 |
| `<work>\package_selftest*\` | per-variant package self-test copies and `self_test.json` | package_patch.md s.6; b8f.md |
| `<work>\accessory_install\` | `install_mod.py` manifest (`manifest.json`, ~~created 2026-11-24T16:41:32, all four atlases `installed`~~ → removed by `uninstall` on 2026-11-24 evening, so it is absent while nothing is installed (checked 2026-11-25); backups: common full copy, ch1/modelviewer/ch5 reverse deltas), `metal_check\` and `metal_render\renders\compare_*.png` | texture_import.md s.0d-0f; TEX-T53 |
| `<work>\head_stage\` | head/face build: `head_regions.png`, `head_edit.json`, `head_alignment_report.md`, `head_coverage_mask.png`, edited sheets (`pl0000_head_edited_1920.png` etc.), `grime_check.png` | texture_import.md s.0f; STATUS.md; history/full_real_c6_2026-11-24.md |
| `<work>\raincoat\export\` | raincoat/head preview renders (`preview_heads_grey.png`, `head_compare_pl0000_vs_pl0020.png`) | history/raincoat_2026-11-23.md; virtual_textures.md s.1 |
| `<work>\stock_ref\` | stock reference restored from the C3 manifest backups; used as `--stock-dir stock_ref` when the live install is not stock | history/head_stage_2026-11-24.md |
| `<work>\damage\b7\tiles_C` | damage variant C tiles (one repack with the clothes rect) | texture_import.md s.0b |
| `<work>\_scratch\` | encoder prototypes and checks (`encode_flat.py`, `e2_final.py`, `recon.py`, `map_fields2.py`, `test_insert_repoint.py`) | b7_encoder_e1.md, e2; texture_reuse.md |

The work folder is not mounted in the KB session; listing not checked here.

## 5. Backup procedure (before the first sandbox launch)

The game's saves, config, log, cache and registry are shared, and `sandbox.py` covers only the game folder. So back the profile up by hand. These commands copy only (from sandbox.md §3a and console_session_1.md §0):

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$dst   = "<Command_console>\dump\texture_import\session\profile_backup_$stamp"
New-Item -ItemType Directory -Force $dst | Out-Null
robocopy "$env:USERPROFILE\Saved Games\TangoGameworks\The Evil Within (Epic)" "$dst\SavedGames" /E /R:1 /W:1
robocopy "$env:LOCALAPPDATA\TangoGameworks\The Evil Within_ng (Epic)" "$dst\LocalAppData" /E /R:1 /W:1
reg export "HKCU\Software\TangoGameworks\The Evil Within\Epic" "$dst\TangoGameworks.reg" /y
```

- Status: not run. No `profile_backup_*` folder is in `dump\texture_import\session\` (CON-12).
- Restore: not documented. The docs say to keep the backup as the restore point and to restore only when asked. A manual restore means copying the folders back with the game closed.
- For the game folder itself: `sandbox.py manifest`, `verify`, `restore` (copy changed or missing files back from the reference install, checked against the manifest) and `clean` (moves extras, never deletes). Manifest lives in the work folder, not the sandbox. Full table: sandbox.md §4.

## 6. Install-folder logs

- `<live install>\logs\` holds dated engine logs. Their first line is `log file 'qconsole.log' opened on <date>`. The `Wed Nov 11 11.50.34 2026.log` file has package load lines (`BeginBackgroundLoads`, `EndBackgroundLoads`). The writer was linked for this run (layer_logging.md). Not visible in `<stock install>` or the sandbox.
- Open: whether these come from a rename on close to the install's `logs\` or to Saved Games (CON-04).

## Python environment

- Python 3.9 or newer (each repo's `requirements.txt` header). Last full map re-export ran on Python 3.13.17 (2026-11-18, manifests); earlier exports on 3.10.12. [data, manifests]
- Use a virtual environment with the repo's packages installed: `python -m pip install -r requirements.txt` in each repo. `tew_map_export`: numpy, pillow, unicorn, pefile (unicorn/pefile only for textures; capstone optional). `tew_character_export`: see its `requirements.txt`. `tew_texture_import`: its own venv, never the global interpreter (its `requirements.txt`).
- Quick check before a long run: `python -c "import numpy, PIL, unicorn, pefile"`. On 2026-11-18 a full re-export failed at the textures step because the interpreter on PATH had none of these. [in-game run, 2026-11-18]
- Give commands with absolute script paths so they work from any folder.

## Sources

- `tew_texture_import/docs/sandbox.md` (§1, §3, §3a, §4, §6)
- `tew_texture_import/docs/package_patch.md`, `package_test_sheet.md`, `test_register.md`, `vt_wait_analysis.md` s.1, `b7_status.md`, `b7_encoder_e3.md`, `b7_real.md` (2026-11-19)
- `tew_texture_import/docs/console_session_1.md` (§0, §1)
- `tew_texture_import/docs/console_tools_check.md` (§3, §5)
- `layer_logging.md (not in this repo)`
- `dump/texture_import/sandbox/ (not in this repo)` (`TheEvilWithin_sandbox.manifest.json`, `verify_baseline.log`, `manifest.log`, `robocopy_sandbox.log`)
- `dump/texture_import/session/ (not in this repo)` (directory listing, `swap/swap_manifest.json`)
- `<live install>\logs\` (dated logs)
- `TEW_Knowledge/history/claude_project/texture_import_checkpoint2_addendum.md` (log path correction)
