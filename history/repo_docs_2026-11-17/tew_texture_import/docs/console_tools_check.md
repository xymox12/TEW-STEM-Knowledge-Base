# C0 — console tools check (REA, retail build `63109880…14db`)

Every row below was read from the shipped executable with REA/Ghidra (image base
`0x140000000`). The two questions the sheet needs answered are *is it live* and
*can it be set*. The answer for cvars turned out to be the important part: the
console `set`/`toggle` commands are gated, and none of the eight plan cvars
carries the flag that opens the gate.

## 1. How a cvar can be set (the gate)

Registration is `FUN_140d495c0(obj, name, default, flags, description, 0)` →
`FUN_140d4aab0`, which stores the flags at `obj+0x48` **after** this adjustment:

```c
if ((flags & 0x1c010) == 0)  flags |= 0x8;              // cheat
else                         flags = (flags & ~8) | 0x10; // init-only
```

The console `set` (`0x140D4D320`) and `toggle` (`0x140D4D4A0`) handlers then do:

```c
if (flags & 0x4000) { print "%s can only be set on the command line"; return; }
if (flags & 0x8000) { print "%s is read only"; return; }
if ((3 < productionMode) || ((flags & 0x10) != 0)) { ...set... }   // else silently return
```

`productionMode` is `DAT_149c9ee40`, set by `idLib::SetProduction`
(`FUN_140086060`): a development build stores **0**, a production build stores
**4 and then 3**. No other immediate store exists in the image. So:

* console `set` only works for cvars with **flag 0x10** (init/archived-system
  cvars such as `com_allowConsole`, `vt_filePath`, `vt_genMissingPages`);
* a cvar with only 0x1/0x2 gets runtime flags `0x9`/`0xA` and is **refused**
  from the console (silently);
* 0x4000 = command-line only, 0x8000 = read-only.

Flag bits decoded from the registration/consumer code:
`0x1` archive, `0x2` system, `0x4` renderer, `0x8` cheat (auto),
`0x10` init/settable, `0x4000` command-line-only, `0x8000` read-only,
`0x10000` archived-in-production (prints a warning when set in production).

Config files and the launch line: the engine's own `idCVarSystemLocal` setter
(`FUN_140d4c1a0`) calls `FUN_140d4bd00(cvar, value, force=1)`, which **bypasses
the gate**. The text `set` command does not. Treat “launch line / config” as the
only way to change a locked cvar, and confirm it from the log (the sheet does
this with `resourceLoader_verbose`).

## 1a. productionMode — can a launch option make it <= 2?

The only writer of `DAT_149c9ee40` is `FUN_140086060` (`idResourceManagerLocal`
init; its vtable is at `0x141565248`, this method is slot `0x08`):

```c
MOV RAX,[RDI] ; CALL [RAX+0x58] ; TEST AL,AL ; JNZ production
if (result == 0) { print "PROD_DEVELOPMENT"; DAT_149c9ee40 = 0; }
else             { print "PROD_PRODUCTION";  DAT_149c9ee40 = 4; ... = 3; }
```

The called slot (`0x141565248 + 0x58 = 0x1415652A0`) is `FUN_140087D60`. That
function has **no failure return**: the only `return` in it is `return 1`, and
its other exits are fatal `FUN_140d47c60` calls. So this exe always takes the
production branch → **productionMode = 3**; the development branch (0) is dead
code in this build.

Cross-check: the VT init picks `common_vmtr` only when `productionMode > 1`
(and `vt_packPageFiles != 0`); the retail install ships `common_vmtr.pages` and
no `*_vmtr_ng_v29_*` atlas, so production > 1 is required for the game to find
its pages at all.

Reads of the three candidate cvars:

| cvar | object | default | flags | reads |
|---|---|---:|---|---|
| `com_production` | `0x149c9d440` | `0` | `0x2` | **0** (cached value `0x149c9d468` has no xrefs; the name string is only used by its registration) |
| `com_forcePreproduction` | `0x1422588e0` | `0` | `0x4001` (command-line only) | **0** (cached `0x142258908` has no xrefs) |
| `com_productionTestBuild` | `0x142257340` | `0` | `0x1` | exactly one: `FUN_14003fde0` = `return cvar != 0`. That function is a slot in a different vtable (`0x141552478`), **not** the virtual called by `SetProduction` |

Conclusion: **no launch-line setting can make productionMode <= 2.** A
“preproduction” run does not exist for this build; `com_forcePreproduction` and
`com_production` are dead cvars, and `com_productionTestBuild` is not on the
`SetProduction` path. The console sheet has one run, not two.

For completeness, if the development branch *were* reachable it would also be
unusable on this install: with `productionMode < 2` the VT init does not force
`vt_packPageFiles = 1`, so it looks for the development atlas names
`*_vmtr_ng_v29_<n>_C.vmtr` / `.pages`; the install ships only `common_vmtr.*`
and the per-chapter atlases, and the init aborts with
`Couldn't open vmtr page file '%s'` before a map can load. No saves or
achievements would be touched — it simply would not start the 3D game.

## 1b. Does the launch line bypass the gate?

The public setter is the cvar system's vtable slot `0x28`
(`0x1417B3768 + 0x28 = FUN_140d4c1a0`):

```c
FUN_140d4c1a0(...) → FUN_140d4bd00(cvar, value, 1);   // force = 1
```

`FUN_140d4bd00` only applies the three gates when `param_3 == 0`; with force 1
it skips `0x4000`, `0x8000` and the `productionMode`/`0x10` check. The console
`set`/`toggle` handlers inline the **force = 0** path, and the bare
`name value` fallback (cvar-system vtable slot `0x68 = FUN_140d4a150`) is also
force = 0.

That `0x4000` cvars exist (`fs_basepath`, `fs_savepath`, `fs_installpath`,
`fs_generatedPath`; all refused by the console with “can only be set on the
command line”) proves the startup path must use the force setter. **However**,
I could not locate the command-line tokenizer itself in this exe (there is no
literal `+set` in `.text` and no direct call site to the setter), so for
ordinary cvars `+set` on the launch line is **unproven**. The sheet therefore
probes it (`resourceLoader_verbose 1` on the launch line, then looks for
`ResourceLoader: call load` in the log) instead of assuming it.

## 1c. Command dispatch is not gated

`FUN_140d5afb0(cmdArgs)` is the dispatcher: it walks the registered-command
list, compares the name case-insensitively, and calls the handler if present —
with **no production-mode or cheat-flag check**. Only when no command matches
does it fall through to the cvar-system `Command` (slot `0x68`, which is the
gated force = 0 setter) and then print `Unknown command '%s'`.

`listImages`, `findImageInMaterial`, `writeImage`, `testImage` and
`reloadNonVirtualMaterials` are registered with real handlers (verified in
`FUN_1402377C0`), so they run regardless of production mode. The “removed”
commands are also not gated at dispatch — they are registered with the shared
stub handler that prints the message.

## 1d. “Are there any leftover writers?” — exhaustive scan

`scripts/gate_scan.py` linearly disassembles every instruction in `.text`
(5,877,156 instructions, capstone with skip-data) and classifies each
RIP-relative access to the watched globals. It also searches for the address
materialised as a 64-bit immediate or as a 32-bit RVA (the only way to write
through a register). Result (`dump\texture_import\gate_scan.txt`):

| global | writers | readers |
|---|---:|---:|
| `productionMode` `0x149C9EE40` | **3** — `0x140086151` `=0`, `0x14008617A` `=4`, `0x140086195` `=3` (all in the startup initializer); **no address materialised anywhere** | 194 |
| cached `resource_loadLooseFiles` `0x1428CD4D8` | 0 (written only through the cvar object) | 1 — the wrapper |
| cached `resource_dumpfiles` `0x1428CD458` | 0 | 1 |
| cached `image_allowreloads` `0x14294D518` | 0 | 1 |
| cached `com_productionTestBuild` `0x142257368` | 0 | 1 (`0x14003FDE2`) |
| cached `com_production` `0x149C9D468` | 0 | **0** |
| cached `com_forcePreproduction` `0x142258908` | 0 | **0** |

So there is **no leftover function, command or cvar** that can lower
`productionMode`. The only options are memory patches:

* **recommended:** NOP the gate branch in the loose wrapper,
  `EvilWithin.exe+84DB2` (`7D 74` → `90 90`, the `jge` after
  `cmp [productionMode], 3`). This changes only the loose lookup; everything
  else keeps the production value.
* alternative: write 0 to `EvilWithin.exe+9C9EE40`. It makes loose-first active
  and also relaxes the `image_allowreloads` condition, but 194 read sites see
  the different value (debug/error branches, `== 3` checks), so it is the wider
  change.

Both are memory-only and vanish on exit. Step-by-step in
`docs/ce_session_1.md`.

## 2. The table| item | live? | what it does (read sites) | how it can be set | expected output |
|---|---|---|---|---|
| **`resource_loadLooseFiles`** | **live** | one read site `0x140084D9F`: enables the loose-first file open in the resource loader (§3). Default **1**. | runtime flags `0x9` (archive+cheat, no 0x10) → **not console-settable**; already 1, so nothing to set | (indirect) loose file wins before the package, only when `productionMode <= 2` |
| `resource_showLoads` | live | 8 read sites `0x1400806F1…0x140081CB3`: at value 2 prints `idResourceList::Load( <type> : <name> )`; the other sites gate load accounting/timing (`Read/Decompress/Total`, `BeginBackgroundLoads`) | flags `0x2`→`0xA` → **console-locked**; launch/config only | `idResourceList::Load( … )` lines in `qconsole.log` |
| `resource_showLoadFileFromPackage` | live | 2 sites `0x1400867A2`, `0x14008695A`: prints the per-file name loaded from a package | flags `0x1`→`0x9` → **console-locked** | file names in the log |
| `resourceLoader_verbose` | live | 2 sites `0x1400822FC`, `0x1400826F6`: gates `ResourceLoader: call load [%s]` / `delete [%s]` | flags `0x2`→`0xA` → **console-locked** | `ResourceLoader: call load [generated/…]` lines |
| `fs_debug` | live | 11 sites `0x140D53AA9…0x140D7D3EB`: filesystem debug prints | flags `0x2`→`0xA` → **console-locked** | filesystem chatter |
| `fs_reportReads` | live | 1 site `0x140D7CE8C`: gates `Read( %s, %i )` / `ReadFile error …` prints | flags `0x1`→`0x9` → **console-locked** | one line per file read |
| `image_allowreloads` | live | 1 site `0x14022CAE0` (`FUN_14022cac0`): when `productionMode != 0`, requires this cvar to be 1 before an image whose file time changed is reloaded. The helper has separate reload paths for names without `.bimage` (it uses `strstr`); whether a `.bimage` reloads through the resource path is what the hot-reload step tests | flags `0x1`→`0x9` → **console-locked**; launch/config only | image reloads on `reloadNonVirtualMaterials` |
| `resource_packageStaysResident` | live | 1 site `0x1400878B9`: keeps whole packages in memory after load | flags `0x1`→`0x9` → **console-locked** | (restart needed between tests) |
| `vt_filePath` | **dead for override** | **0 read sites**. The VT init (`FUN_1402D4C00`) *writes* it with force=1 to the resolved `<base>/virtualtextures` path | flag `0x10` → console-settable, but nothing reads it | prints the path only |
| `vt_filePathVmtrOverride` | **dead for override** | **0 read sites**; written by the same init with the same value | flag `0x10` → settable, no effect | — |
| `vt_loadDevlopmentVMTRPages` | live | 3 sites `0x140087404`, `0x1401CF94F`, `0x1402D57C2`: with production<3, or this cvar, the VT init parses the vmtr/page table and loads development pages. Default **1** | flags `0x1`→`0x9` → **console-locked** | vmtr page table loaded; “Couldn't open vmtr page file” if absent |
| `vt_allowDevelopmentPages` | live | 3 sites `0x1401CF949`, `0x1402D5598`, `0x1402D57B9`: in production, when 0 it forces `vt_packPageFiles=1` and `vt_uncompressedVmtr=1`; when 1 the engine keeps the development naming `*_vmtr_ng_v29_<n>_C` | flags `0x1`→`0x9` → **console-locked** | switches which atlas file names are opened |
| `vt_genMissingPages` | live | 7 sites `0x14007E106…0x14085B3DA`: generates/writes missing pages (`FUN_1402CE120` builds a page file with magic `0x77339904`, record magic `0xCABFED04`) | flags `0x12` (has 0x10) → **console-settable** | writes page files (do not use in the session) |
| `vt_setSource <name>` | **live command** | handler `FUN_1402D4C00`: builds `../virtualtextures/<name>_vmtr.pages` and calls `idVirtualTexture::SetSource`; fatal if missing | console command | loads that atlas; prints nothing on success |

`conDump`, `Reload`, `RenameResource`, `Print`, `List` are in the inventory's
“removed in retail” class: the registration block at `0x140068…` references the
single `CONSOLE COMMAND REMOVED IN SHIPPING RETAIL: %s %s` string
(`0x141550388`). They are dropped from the sheet; replacements:

| dropped | replacement |
|---|---|
| `conDump` | the engine log: `logFile` defaults to 1, `logFileName` = `qconsole.log`, and the two existing runs left `logs\<date>.log` files |
| `Reload` | `reloadNonVirtualMaterials` (live, `0x140238700`) |
| `Print` | `find <text>` (`0x140042600`) or `listImages files` |
| `List` | `dir` / `dirtree` (`0x140D4F4C0` / `0x140D4F280`) or `listImages` |
| `RenameResource` | none (not needed) |

Image commands, verified from the registration function `FUN_1402377C0`:

| command | handler | args / behaviour |
|---|---|---|
| `listImages` | `0x140237890` | modes: `unloaded scratch files cubes covers isolated block active sorted touched classify oversized`; prints image names |
| `findImageInMaterial` | `0x1402373B0` | exactly 1 arg (image name); prints `image '<name>' is used in the following materials:` and the material list, or `Image not found.` |
| `writeImage` | `0x140238CD0` | `writeImage <destFile> <imageProgram>`; the second argument is resolved as the **image name** (same identifier `listImages` prints), then a TGA is written: `Writing <w>x<h> image to <file>` |
| `testImage` | `0x140285440` | displays an image centred on screen (not needed) |
| `reloadNonVirtualMaterials` | `0x140238700` | no args; re-checks image file times via `FUN_14022cac0` and reloads changed ones (needs `image_allowreloads` when production != 0) |

## 3. The loose-file trace (special case)

`resource_loadLooseFiles` is read once, in `FUN_140084D90`, the file-open
wrapper used for resource paths:

```c
if (loadLooseFiles == 0 || productionMode > 2) {
    loose_first = false;
} else {
    loose_first = true;
    f = fs->Open(name);                 // name = internal resource path
    if (f) return f;                    // LOOSE WINS, package not consulted
}
pkg = package_lookup(name);
if (!pkg && !loose_first) {
    f = fs->Open(name);
    if (f) { Print("Loose file missing from package: %s", name); return f; }
}
if (resource_dumpfiles && pkg) {
    /* reverse direction: copy the package payload out to the loose path */
}
return pkg;
```

Consequences:

* **Path**: the open uses the internal resource name unchanged; the file system
  resolves it under `base/`. Proof from the shipped data:
  `base\generated\textures\constantcolor_1_1_1_1_.bimage` is byte-identical to
  the package entry `generated/textures/constantcolor_1_1_1_1_.bimage`
  (sha256 `e27afd3c…b00b3`, 74 B).
* **Order**: loose **first** only when `productionMode <= 2`. This build stores
  **3** (§1a), so the static reading is *package wins when the entry exists*;
  the loose file is then only a fallback for entries the package does not have.
  The swap test is the proof; the expectation is that the hair does not change.
* **No extension/type filter** in this function: `.bimage`, `.decl`, `.bmodel`
  all take the same path; `.bimage` is opened through this wrapper by the image
  loader.
* `resource_dumpfiles` (default 0) is the opposite direction (dump loaded
  package payloads to loose files), not an override switch.
* Exact swap path for the target:
  `<sandbox>\base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage`

## 4. VT override candidates — can a single material's pages be replaced?

Short answer: **not with these controls.** Everything found is atlas-wide.

* `vt_setSource <name>` (live, production-gated `2 < productionMode`) re-points
  the whole VT system at `../virtualtextures/<name>_vmtr.pages`. It is the
  command the engine itself uses at map load; it cannot address one rect.
* `vt_filePath` / `vt_filePathVmtrOverride` are **outputs** of the VT init (the
  engine writes the resolved directory into them with force=1). They have no
  readers and cannot override anything.
* `vt_loadDevlopmentVMTRPages` / `vt_allowDevelopmentPages` select between the
  packed atlas (`common_vmtr.pages`) and the development naming
  `<atlas>_vmtr_ng_v29_<n>_C.pages`, and enable the page-table parse. Switching
  to development pages is still whole-atlas, and would need every other
  material's pages present.
* `vt_genMissingPages` writes page files; it is a generation tool, not a
  per-material override.

So a per-material VT edit still means rewriting records inside
`common_vmtr.pages` (348 records / 5.38 MB for the face rect) or supplying a
complete alternative atlas. That stays a VT-stage question.

## 5. What the console session can rely on

* The **default** log already prints package loads and timings, so the load
  trace needs no cvar. `resourceLoader_verbose` / `fs_reportReads` would add
  per-file lines, but both are console-locked; they are tried on the launch line
  as a probe only (if the lines appear, launch-line sets bypass the gate).
* `listImages`, `findImageInMaterial`, `writeImage`,
  `reloadNonVirtualMaterials` and `vt_setSource` are command handlers, not
  gated at dispatch (§1c), and are live.
* `productionMode = 3` (§1a): the loose file does **not** win over an existing
  package entry. The swap test is expected to show no change; if it does show a
  change, the static reading is wrong and that is itself the important result.
* `conDump`, `Reload`, `Print`, `List`, `RenameResource` must not be used.
* The engine writes its own state outside the sandbox: saves and config under
  `%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\`, a 1 GiB
  file cache under `%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\`,
  and a registry key. Back these up before the first launch (sheet §0).
