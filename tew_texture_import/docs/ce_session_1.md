# Cheat Engine session 1 - force the loose-file branch (one sitting, sandbox only)

> **2026-11-20:** this sheet was **never run**. It targets the sandbox, which
> does not launch (CON-08). `scripts/dev_mode.py` in `tew_texture_import` now
> implements the same patch A (`7D 74` -> `90 90`) on the running retail game;
> see that repo's `docs/loose_mode.md`. The values and patch below still apply.

This is the fallback the console cannot settle: the loose file is ignored
because `productionMode` is 3 and `FUN_140084D90` only tries the loose file
first when `productionMode < 3`. The engine has no cvar or command that changes
that value (exhaustive scan: `scripts/gate_scan.py`, 5,877,156 instructions,
exactly three writers, all in the startup initializer, none reachable at
runtime). A two-byte memory patch in the loose-file wrapper is the smallest
change that makes the donor load.

Nothing here writes a file. Quitting the game discards the patch.

| | |
|---|---|
| Process | the sandbox game only: `<SANDBOX>\EvilWithin.exe` |
| Module | `EvilWithin.exe` (module base + RVA; CE shows it as `EvilWithin.exe+…`) |
| Exe fingerprint | sha256 `6310988039db58fc…14db` (all addresses below assume it) |
| Patch | `EvilWithin.exe+84DB2`, 2 bytes, `7D 74` → `90 90` |
| Alternative | write 0 to `EvilWithin.exe+9C9EE40` (4 bytes) — wider side effects |

## 1. Confirm the build and the values first

1. Start the sandbox game, get to the main menu (do not load a save yet).
2. Open Cheat Engine, **Open Process → EvilWithin.exe**. Confirm the module list
   contains `EvilWithin.exe` and note its base address (usually `140000000`).
3. Add these addresses (Value Type = 4 Bytes unless noted) and read them:

| address | meaning | expected |
|---|---|---|
| `EvilWithin.exe+9C9EE40` | productionMode | **3** |
| `EvilWithin.exe+28CD4D8` | cached `resource_loadLooseFiles` | **1** |
| `EvilWithin.exe+294D518` | cached `image_allowreloads` | **0** |

If productionMode is not 3, stop and tell me the value; the rest of this sheet
assumes 3. If `resource_loadLooseFiles` is 0, the loose path is off at the cvar
level and no patch will help.

## 2. Patch A — the loose-file branch (recommended)

The gate in `FUN_140084D90` is:

```asm
140084D9F  cmp dword ptr [EvilWithin.exe+28CD4D8], 0   ; resource_loadLooseFiles == 0 ?
140084DA9  je  140084E28                               ; yes -> no loose
140084DAB  cmp dword ptr [EvilWithin.exe+9C9EE40], 3   ; productionMode >= 3 ?
140084DB2  jge 140084E28                               ; yes -> no loose   <-- patch this
```

1. Memory View → `Ctrl+G` → `EvilWithin.exe+84DB2` → OK.
2. Confirm the two bytes are `7D 74` and the disassembly says
   `jge 140084E28`.
3. Select those two bytes, right-click → **Change value** (or type over them) to
   `90 90`. The disassembly should become two `nop`s; the next line is
   `mov rcx,[EvilWithin.exe+1E0B91D]`.
4. Record this in the cheat table (description: `loose-first patch`) so it is
   easy to see it is active. Do **not** tick "Enable on startup"; it is for this
   session only.

Effect: when `resource_loadLooseFiles` is 1, the engine now always tries
`<game>\base\` + the resource path before the package. If the loose file is not
there it falls through to the package as before.

**Side effects:** none outside this one file-open wrapper. `productionMode`
itself is unchanged, so the cvar console gate, the VT/atlas choice (already
fixed at startup) and the save/config paths behave normally.

## 3. Swap and test (with the patch active)

1. With the game still at the main menu, copy
   `Command_console\dump\texture_import\session\swap\pl1010_hair_c_ng_donor.bimage`
   to
   `<sandbox>\base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage`.
2. Load the save where the hair is visible.
3. Screenshot the hair. Quit normally.
4. Send the screenshot + `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log`.

Expected: the hair is lighter/blonder (Kidman's sheet). If not, do §4 before
concluding anything.

## 4. Patch B — productionMode = 0 (only if A fails)

This changes the global the wrapper reads instead of patching the wrapper. It is
read by 194 places, so it is the wider change:

1. Add `EvilWithin.exe+9C9EE40`, 4 bytes, change `3` → `0`.
2. Repeat §3 (load the save with the loose file in place).

Notes:

* with productionMode 0 the reload helper also stops requiring
  `image_allowreloads` (see §5), so hot reload becomes available;
* the VT system already chose `common_vmtr` at startup, so no atlas switches;
* some debug/error branches test `productionMode == 3`, so expect different log
  noise and possibly a debug assert. If the game crashes, restart and use A.

## 5. Hot reload (only if §3 or §4 worked)

1. Make sure the loose file is in place and the game is running with A or B.
2. Set `EvilWithin.exe+294D518` (4 bytes, `image_allowreloads`) to **1**.
   (With patch B this is not strictly needed.)
3. Replace the loose file with `pl0010_hair_c_ng_magenta.bimage`.
4. In the console: `reloadNonVirtualMaterials`.
5. Screenshot before/after. Expected: hair turns magenta within a second or two.

## 6. Restore

* Quit the game — both patches are memory-only and vanish.
* If CE asks to save the table, save it under
  `Command_console\dump\texture_import\session\` (work folder, not the repo).
* If you changed `productionMode` and the game crashed, restarting is enough;
  nothing was written to disk.
* Then run `python scripts\sandbox.py clean` to list the loose file and
  `sandbox.py restore` for any manifest file.

## 7. What to write down

For the report:

1. the three values read in §1 (productionMode, loadLooseFiles, allowreloads);
2. whether the §2 disassembly matched `7D 74 / jge`;
3. the hair result with patch A (before/after screenshots);
4. the hair result with patch B, if used, and any crash/log difference;
5. whether hot reload worked and what `reloadNonVirtualMaterials` printed;
6. the `qconsole.log` from the successful run (it shows the package loads after
   the patch, and any `Loose file missing from package` line).

If patch A works, the loose-file route is real and stage 2 can be a loose-file
importer (with a note that retail needs this patch or a packed-package edit).
If neither A nor B works, the file open is not the route the engine uses for
this texture and stage 2 must patch the package.
