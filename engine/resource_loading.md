# Resource loading at runtime: packages, loose files, generated paths, cache

Summary: productionMode is always 3 at init, so the engine never tries a loose file before the package. A loose `.bimage` only helps as a fallback for an entry the package does not contain. Replacing a packaged texture by dropping a file in `base\` is therefore not expected to work, and this is still unproven in game (CON-08, CON-13) — **unless the loose-first gate is patched at runtime** (`dev_mode.py`, the CE patch A; memory only, production stays 3). ~~The static route that the reading supports is a package edit.~~ → 2026-11-26 (v2): patch A alone was never going to work — the loose attempt inside `FUN_140084d90` goes through `OpenFileRead`, which serves package data for packaged names (batch `GetFile` override; package-first search). The v2 patch set (`loose_mode.py`, patch B) routes the loose attempt to the direct loose opener `FUN_140d54240` (no productionMode gate); [loose_files_v2.md](loose_files_v2.md); not yet run in game (CON-21). Virtual-textured images (faces, the VT atlas) still need atlas edits and have no per-material override. Static analysis, C0 2026-11-17, with the 2026-11-16 checkpoints as background. 2026-11-19/20: the B1-B8f hangs were caused by our `Z_FINISH` package streams, not the material; `patch_packages.py` now uses `Z_SYNC_FLUSH`, and B8c **loads in game** (ch4, ch5, ch6 autosave; s.9). A magenta diffuse probe showed the decl's map names are **not** sampled: the material stays atlas-backed, so the decl route is load-only (TEX-T35). An atlas page edit works in game (s.6).

## 1. productionMode is 3 at init [static]

- `idLib::SetProduction` (`FUN_140086060`) selects the production branch (the virtual `*idLib+0x58` returns true in retail), logs `PROD_PRODUCTION`, writes 4 then 3 to `DAT_149c9ee40`. `com_production` and `com_forcePreproduction` are registered but never read (the only xrefs are the cvar table), and the console `set` path is gated. [static; dev_mode.py]

- Source: `0x149C9EE40` (RVA `0x9C9EE40`). Written only in the startup initializer, to 0 (dead branch), 4, then 3. Read by 194 sites. Full detail: `engine/console.md` section 4.
- Effects of value 3:
  - loose-first is off (the wrapper needs productionMode <= 2) [static, C0 §3];
  - the VT init picks `common_vmtr` only when productionMode > 1, and `vt_packPageFiles` is forced to 1 when `vt_allowDevelopmentPages` = 0 [static, C0 table];
  - `reloadNonVirtualMaterials` also needs `image_allowreloads` = 1, because the reload helper checks it when productionMode != 0 [static, C0 §2].
- Development branch: dead in this exe. If it were reachable, the VT init would look for `*_vmtr_ng_v29_<n>_C.vmtr/.pages`, which the install does not ship, and it would abort before a map loads [static, addendum].
- Runtime value 3: not yet read in game (CON-02, CE session 1 §1).

## 2. The loose-file wrapper [static, C0 §3; **reinterpreted 2026-11-26, [loose_files_v2.md](loose_files_v2.md)**]

`FUN_140084D90` (`0x140084D90`) is the file-open wrapper for resource paths. Logic, simplified:

```
if (loadLooseFiles == 0 || productionMode > 2)  loose_first = false
else { loose_first = true; f = fs->OpenFileRead(name); if (f) return f; }   // loose attempt
pkg = package_lookup(name)
if (!pkg && !loose_first) {
    f = fs->OpenFileRead(name);
    if (f) { print "Loose file missing from package: %s"; return f; } // fallback
}
if (resource_dumpfiles && pkg) { copy package payload OUT to the loose path }
return pkg
```

- With productionMode 3: the package wins whenever it has the entry. A loose file is used only if the package lacks it, and then the log prints `Loose file missing from package: <name>`.
- `resource_loadLooseFiles` (default 1, read at `0x140084D9F`; the cell `0x1428CD4D8` has exactly one reader) is tested in the same `if` as productionMode. The gate patch makes the branch run.
- **The "loose attempt" is not a loose open.** It calls the fs object's vtable slot +0x150 = `OpenFileRead` (`FUN_140d53dc0`), which is intercepted by the `GetFile` batch override (`fs+0x4cc`; package lumps for any name in the batch slice) and, outside a batch, searches packages before its own final direct loose open (`FUN_140d54240`). So patch A alone can never make a packaged name load loose — this explains TEX-T37 (2026-11-20: loose blue hair, no visible change): the "loose" open returned package data. The v2 fix (`loose_mode.py`, patch B) routes the loose attempt through the direct opener `FUN_140d54240`, which has no productionMode gate. Full mechanics and the patch: [loose_files_v2.md](loose_files_v2.md). [static, REA 2026-11-26]
- `resource_dumpfiles` (default 0) runs the other way: it dumps package payloads out to loose files.
- No extension filter. `.bimage`, `.decl`, `.bmodel` all go through the same path.
- The gate in the asm is `cmp [productionMode],3` / `jge` at `0x140084DB2` (`7D 74`). CE patch A changes it to `90 90` in memory only. `scripts/dev_mode.py` does the same through the process. **Test 2026-11-20:** loose blue hair showed no visible change (now understood, see above); the broader `--production 2` write crashed. ~~Loose route not usable as tested~~ → superseded 2026-11-26: the v2 patch set (`loose_mode.py`) makes the loose attempt real; not yet run in game (CON-21). [in-game, static]

## 3. Generated paths [static + data]

- Internal resource names are `generated/<type>/<path>` (for example `generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage`). The file system resolves them under the install's `base\`.
- Proof on shipped data: `base\generated\textures\constantcolor_1_1_1_1_.bimage` is byte-identical to the package entry `generated/textures/constantcolor_1_1_1_1_.bimage` (sha256 `e27afd3c…b00b3`, 74 B) [data, checkpoint 1; C0].
- So the loose root for a texture is `<install>\base\` + the internal name. Example: `base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage` (attempt 1 in console_session_1). The alternate root `base\textures\...` (attempt 2) has no evidence behind it and is only a test.
- Packages: the donor check (swap_manifest.json) lists `pl1010_hair_c_ng` and `pl9000_hair_c_ng` as entries in package `an_emergency_call` (entry 13112 and 3138). The same material decl is copied into 20 to 21 packages (checkpoint 1) [data].

## 4. Packages and load logging [in-game, observed in logs]

- Background loads are per package. Each one logs a begin and an end line with a file count, then read, decompress and total times:

```
--------- BeginBackgroundLoads() -------- package[Losing_Grip_on_Ourselves], numFiles[16]
--------- EndBackgroundLoads() ---------- package[Losing_Grip_on_Ourselves], numFiles[16/16]
Read       :     0msec(  0.0sec) sleep :     0msec(  0.0sec)
```

  Source: `<live install>\logs\Wed Nov 11 11.50.34 2026.log`. ~~This is the default output and does not need a cvar.~~ → printed by default, but written to a file only while `ew_layer_log.py` has linked the log writer (2026-11-19, `engine/console.md` s.6; CON-03).
- Per-file lines need cvars that are console-locked: `resourceLoader_verbose` (`ResourceLoader: call load [...]`), `resource_showLoads` 2 (`idResourceList::Load( <type> : <name> )`), `resource_showLoadFileFromPackage` (per-file package name), `fs_reportReads` (`Read( %s, %i )`). Each needs the launch-line path, which is unproven (CON-01).
- `resource_packageStaysResident` (default 1): keeps whole packages in memory. Restart between tests.

## 5. FileCache [static, sandbox.md §3a; untested]

- `%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin` (1 GiB) plus `FileCacheHeader.bin`. The docs say it is regenerated. Whether it can serve a stale or old copy after a loose or package edit is untested (CON-19).
- Procedure before any loose-file test: back it up (robocopy in `paths.md`), then remove it and check whether the test still reads the new file.

## 6. Virtual textures [static, C0 §4; checkpoints]

- The face diffuse, normal and spec are virtual-textured. They sit in the shared atlas `common_vmtr.pages` (348 records / 5.38 MB for the face rect; ~3.5 GB shared atlas). There is no `.bimage` for the face diffuse (checkpoint 1) [data].
- `vt_setSource <name>` switches the whole atlas. `vt_filePath` and `vt_filePathVmtrOverride` are outputs with no readers. So no console or cvar path overrides one material's pages.
- ~~A per-material face edit therefore means rewriting atlas records, or supplying a complete alternative atlas. That is a VT-stage question (checkpoint 2 addendum).~~ → A per-material edit is done by re-encoding the diffuse segment of the material's pages and repacking `common_vmtr.pages`; the game rebuilds its page table by scanning at load, so no index has to change. Proven in game on the clothes, 2026-11-19 (`formats/virtual_textures.md` s.2.4-2.5; `experiments/texture_import_tests.md` TEX-T31). [in-game]
- The VT bind is by material name through the `.vmtr` record, not by the decl: `FUN_1401d14e0` (called from `SpecificationComplete` `FUN_1402a4a50`) binds when the material's page-file string (`material+0x120`) is set and does not read `useVirtualMapping`; `VirtualTextureForMaterial` `FUN_1402db780` gates on the same string; `FUN_1401d18c0` copies the atlas rect into `material+0x228..0x234`. The shipped clothes decl has `virtualpagefilename ""` yet is VT-backed, so the string comes from the `.vmtr` association [static; inferred for the assignment site, vt_wait_analysis.md s.2.3]. ~~the bind is gated by `material+0x120`~~ → 2026-11-22: the rect is decided by `FUN_1401cc530` (record found: rect + `useVirtualMapping {1,1,1,1}`; none: nothing written); `material+0x120` is a preload-only page-file-name cache and `material+0x220` is the `.vmtr` record pointer (`formats/virtual_textures.md` s.0 chain; history/offatlas_2026-11-22.md).
- `FinishFeedback` (`FUN_1402d38f0`) at `SpecificationComplete` (`FUN_1402d6730`) is called with timeout 0: it polls every 16 ms until the page is resident or the VTS cancel flag is set. The bounded call (`com_spFinishFeedbackMaxTimeInSeconds`, default 5) is a different one (`FUN_14004bda0`). `resource_virtualTexturePreload` (`DAT_1428cd210`) is rewritten by the engine on every load and is not a switch. [static, vt_wait_analysis.md s.2.1-2.2]

## 7. What this means for loading modified assets

| route | status | basis |
|---|---|---|
| Drop a modified `.bimage` at `base\generated\...` | expected to **not** change a packaged texture | §2 at productionMode 3. Tested? No (CON-13) |
| Same, with the loose-first gate patched (`EvilWithin.exe+84DB2` 7D 74 -> 90 90) | ~~makes loose-first active, memory only~~ → 2026-11-26 (v2): the branch's loose attempt still returns package data for packaged names; the working patch set is `loose_mode.py` (patch A + stub, `engine/loose_files_v2.md`), not yet run in game (CON-21). ~~`dev_mode.py` built, not run~~ → run 2026-11-20 (TEX-T37): loose blue hair showed no visible change; the broader `--production 2` write crashed (CON-02 closed) | ce_session_1 s.2; tew_texture_import `docs/loose_mode.md`; `engine/loose_files_v2.md` |
| Loose file for an entry the package lacks | works as fallback, logs `Loose file missing from package` | §2 static |
| Edit the package entry (`patch_packages.py` in `tew_texture_import/scripts`) | ~~static route supported by the reading~~ → a changed decl payload is accepted; the B1-B8f hangs were caused by our `Z_FINISH` streams, not the material. The patcher now uses `Z_SYNC_FLUSH`; B8c loads in game (2026-11-20, s.9), but the decl maps are not sampled (TEX-T35), so this is a load-path route only. The hair `.bimage` payload replacement passed in game on 2026-11-20 (TEX-T33). (§9) | package_patch.md; test_register.md |
| Replace a payload with a larger one (insert-at-position) | offline-proven on a copy; not yet in game | `formats/tangoresource.md` s.9 |
| Face / VT-backed images | atlas page edit (B7): proven in game for the clothes diffuse | §6; `formats/virtual_textures.md` s.2.5 |
| Hot reload of changed images | needs `image_allowreloads` = 1 (console-locked, launch line unproven) | `engine/console.md` §5; CON-14 |

Log markers to check after any test: `Loose file missing from package`, `ResourceLoader: call load`, `idResourceList::Load(`, the Begin/EndBackgroundLoads package lines.

## 8. Background batch loading [static, in-game; 2026-11-19]

Exe addresses are VAs in the retail Epic build (`EvilWithin.exe`, 39,395,328 B, 2025-02-25); rows in [registries/exe_addresses.csv](../registries/exe_addresses.csv). Sources: tew_texture_import `docs/vt_wait_analysis.md` s.2.6, `diag_b8.md`, `diag_abort.md`, `test_register.md` s.3 (Ghidra 12.1.4, read-only; REA evidence ids in diag_abort.md).

- After `SetupPlayer` the player resources load as one background batch per package (`--------- BeginBackgroundLoads() -------- package[Inner_Recesses], numFiles[2931]` in chapter 5). `FUN_14008a7a0` prints Begin and resets the counters; `FUN_14008aa60` prints End (`[done/total]`) and releases staging memory. End is reached only when every file in the batch has been retired, so a log that stops at Begin means the batch never finished. [static, in-game]
- **`idBackgroundLoader::GetFile` slice rule.** For each resource load, `FUN_14008a9a0` installs `GetFile` (`FUN_14008ade0`, thunk `LAB_14008a790`) as the file-open override and `FUN_14008ad90` restores the previous one. `GetFile` is fatal outside a batch (`GetFile called ouside a background load`), searches only the **current resource's slice** of the batch file table (from the shared seek index to seek + that resource's file count), waits with `Sleep(10)` for a name the decompressor has not reached (foreground-sleep counter), and returns 0 for a name outside the slice. `idFileSystemLocal::OpenFileRead` (`FUN_140d53dc0`) then falls through to the package search and the loose path (`FUN_140d54240`). [static]
- **`LoadResource` waits without a timeout.** `idResourceList::LoadResource` (`FUN_140081060`) creates or reuses a resource, queues it while background loading is active, and loops `Sleep(1)` until the state is 6 (loaded) or 7 (failed). [static]
- Images: `FUN_1402375d0` fills the image options and calls `LoadResource`; `FUN_14022b830` loads the image from `generated/textures/<name>.bimage` (`FUN_14022c3c0` builds the path, `FUN_1401c6f20` opens it); on failure `FUN_14007ff40("Streamed file load failed")` sets flag `0x40` at `resource+0x44` and the resource ends in state 7. [static]
- **FileTable order.** `BeginBackgroundLoads` has the fatal `idBackgroundLoader::BeginBackgroundLoads: FileTable is out of order` when the package entry table is not sorted by offset (`formats/tangoresource.md` s.9). [static, string]
- **Abort flag is downstream.** The loader abort byte is `DAT_141d42158` (loader object `DAT_141d42110 + 0x48`). Its writers: static initialiser `FUN_14143e560` (writes 0); explicit termination `FUN_140089e20` (from `FUN_140041820` "calling gResourceLoader Terminate" and the shutdown path `FUN_140041ce0`); the decompressor `FUN_14008b290` on a size/check failure (`FUN_1403b9d00`); and state-3 file-info cleanup `FUN_1400837b0`, `FUN_140088f30` (26 call sites), `FUN_140088ff0`, `FUN_1400890a0`, `FUN_14008a050`. No material or image load path writes it. In the hung snapshots `decompressed == next_index`, which rules out the decompressor writer, so `abort == 1` is set after the stall, not its cause. Which writer ran first is not known (no call stack). [static; diag_abort.md s.1]

### 8a. The materialmap path [static]

- The material decl parser `FUN_1401cc530` compares the key `materialmap` (string at `0x14158a518`, compare at `0x1401cc60f`); `FUN_1401d0580` builds the materialmap structure at `material+0x218`; image parms are requested through `FUN_1401d0d20` / `FUN_1401d2c10` into `FUN_1402375d0`.
- A materialmap image carries role bit **`0x20`** in its resource flags. The failed materialmap images in B8-B8e had flags `0xE1 = 0x80 | 0x40 | 0x20 | 0x01`; baseline failures have `0x41`, `0x43`, `0xC1`, `0xC3`. `0x40` is the streamed-load error; `0x20` is the role bit, not a second error code. The meaning of `0x80` / `0x01` / `0x02` is not established. [static, diag]
- **`usematerialmap` is not parsed**: the string is not in the exe's string inventory; the material keys are `materialmap` and `usePowerFromMaterialMap`. A decl line `usematerialmap 0` has no effect (B8e). [static, in-game] ~~not a recognised switch~~ → 2026-11-22: `usematerialmap` is a shader constant (present in the clothes' albedo and depth-fill `.pd3d`); it does not gate the image request.

## 9. A material switched to `usevirtualmapping 0` hung the player batch [in-game, static; **superseded by the B8c re-test, 2026-11-20**]

- Observed 2026-11-19 in 10 runs (B1-B8f; `experiments/texture_import_tests.md` s.2b): with `pl00_clothes_c_ng.decl` changed from `usevirtualmapping 1` to `0` in all 21 packages, the chapter load stops in the player background batch (`BeginBackgroundLoads ... numFiles[2931]`, no End). The live diagnostic shows the batch's current resource is the clothes **material**, state 6, its one file consumed (`resource_start 183`, `next_index == decompressed == 184`), nothing pending, the loader thread idle, foreground sleep 0, `abort == 1`. The material is never retired, so the batch never advances. [in-game, diag]
- **Common factor: the package stream flush.** Every run used the old `deflate` helper, which emitted `Z_FINISH` streams. The shipped streams end with `Z_SYNC_FLUSH` (`...0000ffff`), and the background loader reuses one inflate state across files; a `Z_FINISH` stream returns `Z_STREAM_END` (status 1) and the next entry stalls. The patcher now uses `Z_SYNC_FLUSH`; **B8c with the same edits loads in game** (ch4, ch5, ch6 autosave, 2026-11-20). [in-game, data, `formats/tangoresource.md` s.3]
- ~~`useVirtualMapping` is a render parameter (`material+0x1df`, registered by `FUN_1401beaf0`) that selects the shader permutation; the VT bind ignores it (s.6).~~ → the `"useVirtualMapping"` handle is at render-param singleton `+0xef8` (`*(0x142901188)`; `0x1df` = `0xef8/8` is a slot index, not a material offset); the value lives in the material param block `+0xa0`. No CPU code reads it (4 writes only). It is a shader constant used by 17 of 2,711 compiled programs in `common`, not by the clothes' albedo or depth-fill programs (2026-11-22, history/offatlas_2026-11-22.md). [static]
- The only new failed resource is the materialmap image (`pl0000_clothes_i_ng`; in B8d also its BC1 substitute), while the six ordinary maps of the same decl load, even those later in the batch. Removing the materialmap request (B8f) did not remove the hang. These failed images are historical symptoms, not the established trigger. [in-game]
- Not the cause of the stall (tested, historical): unshipped map names (B8), a missing package entry (B8), `virtualpagefilename` (B8c), materialmap image identity or format (B8d), `usematerialmap` (B8e). The wait is before `SpecificationComplete`, so the `FinishFeedback` hypothesis (s.6) does not apply to these runs. [in-game]
- Resolved: the stream flush, above; B8c loads in game. **The visible texture is not driven by the decl:** with a solid-magenta `diffusemap` (`hand_p_ng`) stacked on B8c, the clothes stayed normal (TEX-T35). That is the name-based `.vmtr` bind above (it ignores `useVirtualMapping`). In a loaded ch5 save, `findImageInMaterial characters/pl/pl0000/model/texture/hand_p_ng` listed no materials (the command scans normal stages 1-3), so the decl image is not a normal material stage. The load path and shader permutation changed, the sampled texture did not. Shipped non-virtual materials are non-virtual from spawn. [in-game, static, 2026-11-20]
- ~~**Remaining candidate switch (built, not installed):**~~ → **run 2026-11-20 (test_register row 13, TEX-T36): odd atlas-like clothes; explained statically 2026-11-22.** A bound record writes `useVirtualMapping = {1,1,1,1}` over the decl value (`0x1401cfaf0`), which is why B8c changed nothing; renaming the record (`..._novt`) means no record binds, nothing is written, and the decl's stale `virtualmapping` rect (ch5: 23040,7680,3840^2 = pipes + pl5100/pl5110 heads, `common_vmtr` l.308-312; match to the screenshot inferred) is sampled by the VT-only clothes programs. The non-virtual decl route is **closed**: a separate B9 run is unnecessary (row 13 already combined the flag-0 decl + the hidden record; 2026-11-27 clarification). [static, in-game; 2026-11-22, history/offatlas_2026-11-22.md] Superseded wording: ~~ `FUN_1401d14e0` binds only when `material+0x120`, a page-source string, is set; `FUN_1402db780` opens `<name>.pages`. `useVirtualMapping` and `virtualPageFileName` are render parameters (`FUN_1401beaf0`, `material+0x1df` and `material+0xb9` pointer slots), not the bind string. The name -> rect association is the text index `common_vmtr.vmtr` (`FUN_1402ccc70`, table at `VTsystem+0x148`). Renaming the clothes record (line 448) with B8c + the magenta payload is TEX-T36; it tests whether the association is the last pin. [static, data]~~
- Consequence: the de-virtualising route is a **load-path fix only** unless TEX-T36 turns the decl maps live; the atlas page edit (s.6) is the proven pixel route.

## Sources

- `tew_texture_import/scripts/loose_mode.py` (v2 patch tool, 2026-11-26; static REA basis in `loose_files_v2.md`)
- `tew_texture_import/docs/vt_wait_analysis.md`, `diag_b8.md`, `diag_compare.md`, `diag_abort.md`, `nonvirtual_requests.md`, `test_register.md`, `b8b.md`..`b8f.md`, `b7_plan.md` (2026-11-19)
- `tew_texture_import/docs/console_tools_check.md` (C0 §1a, §1d, §2, §3, §4)
- `tew_texture_import/docs/console_session_1.md`, `ce_session_1.md`, `sandbox.md` (§3a)
- `dump/texture_import/gate_scan.txt (not in this repo)`
- `dump/texture_import/session/swap/swap_manifest.json (not in this repo)`
- `<live install>\logs\Wed Nov 11 11.50.34 2026.log` (read via mount)
- `TEW_Knowledge/history/claude_project/texture_import_checkpoint1.md`, `texture_import_checkpoint2.md`, `texture_import_checkpoint2_addendum.md`
- `TEW_Knowledge/engine/console.md`
