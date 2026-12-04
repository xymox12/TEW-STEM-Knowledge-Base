C0 addendum — results
1. productionMode cannot be lowered by any launch option
The only writer of DAT_149c9ee40 is FUN_140086060 (an idResourceManagerLocal method; its vtable is 0x141565248, this method slot 0x08):

MOV RAX,[RDI] ; CALL [RAX+0x58] ; TEST AL,AL ; JNZ production
; result 0 -> print "PROD_DEVELOPMENT", productionMode = 0
; result 1 -> print "PROD_PRODUCTION",  productionMode = 4, then = 3
The called slot (0x141565248 + 0x58 = 0x1415652A0) is FUN_140087D60, and that function has no failure return: its only return is return 1, the other exits are fatal calls. So this exe always takes the production branch → productionMode = 3; the development branch is dead code here. (Residual assumption: the object’s primary vtable is the one that contains this method, as the RTTI at 0x141565240 → .?AVidResourceManagerLocal@@ indicates.)

Reads of the three candidates:

cvar	object	default	flags	reads
com_production	0x149c9d440	0	0x2	0 — cached value 0x149c9d468 has no xrefs, the name string is only its registration
com_forcePreproduction	0x1422588e0	0	0x4001	0 — cached 0x142258908 has no xrefs
com_productionTestBuild	0x142257340	0	0x1	one: FUN_14003fde0 (return cvar != 0), a slot in a different vtable (0x141552478), not the virtual SetProduction calls
Cross-check that production > 1 is real: the VT init only forces vt_packPageFiles = 1 (the common_vmtr naming) when productionMode > 1; the install ships no *_vmtr_ng_v29_* atlas, and the init would abort with Couldn't open vmtr page file before a map loads. So a reachable dev branch would not even start the 3D game — no saves/achievements would be touched, it would fail earlier.

No launch line can enable Run B. The sheet keeps one production run.

2. Launch line vs the gate — force setter exists, +set unproven
Public setter: cvar-system vtable 0x1417B3768, slot 0x28 = FUN_140d4c1a0 → FUN_140d4bd00(cvar, value, **1**). The inner function only applies 0x4000 / 0x8000 / production-gate checks when param_3 == 0; force=1 skips all of them.
Console set/toggle inline the force = 0 path; bare name value (cvar slot 0x68 = FUN_140d4a150) is force = 0 as well. Hence all plan cvars are refused.
0x4000 cvars (fs_basepath, fs_savepath, fs_installpath, fs_generatedPath) exist and are refused from the console (“can only be set on the command line”), which proves the startup path must use the force setter — but I could not find the command-line tokenizer itself (no +set literal in .text, no direct call site), so +set for ordinary cvars is labelled unproven. console_session_1.md now probes it (+set resourceLoader_verbose 1, look for ResourceLoader: call load) and does not rely on it.

3. Dispatch is not gated
FUN_140d5afb0(cmdArgs) walks the registered command list, compares names case-insensitively and calls the handler immediately — no production/cheat check. Only if no command matches does it fall through to the cvar system (slot 0x68, the gated setter) and print Unknown command '%s'. listImages, findImageInMaterial, writeImage, testImage, reloadNonVirtualMaterials all have real handlers, so they run in any mode. The “removed” commands are not gated either; their registered handler is the stub.

4. Save / config locations — and a correction to my earlier sheet
The game does not keep these in the install. It asks Windows for the Saved Games known folder (SHGetKnownFolderPath, GUID {4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4} at 0x1415caff0) and appends \TangoGameworks\The Evil Within + (Epic):

what	path
saves	%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\savegame\
config	…\base\the evil withinConfig.cfg
log	…\base\qconsole.log (not <sandbox>\base\qconsole.log — my earlier sheet was wrong)
cache	%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin (1 GiB) + FileCacheHeader.bin
registry	HKCU\Software\TangoGameworks\The Evil Within\Epic
They are shared by the sandbox and both installs. console_session_1.md §0 now has the backup step (Saved Games + LocalAppData + reg export into dump\texture_import\session\profile_backup_<stamp>), and docs/sandbox.md has a new §3a documenting the paths and why sandbox.py cannot cover them.

5. Sheet changes
One run only (production): backup → baseline → launch-line probe → console images/writeImage → donor swap at base\generated\textures\… → magenta at the alternate root → hot reload only if the probe worked.
It no longer assumes any cvar is settable; the only launch-line use is the probe and the optional hot-reload attempt.
The expectation is stated plainly: the hair should stay unchanged; if it changes, the static reading is wrong and that is the more important result.
Updated files: docs/console_tools_check.md (new §1a/§1b/§1c, revised §3/§5), docs/console_session_1.md (rewritten), docs/sandbox.md (§3a). Commit 1f2e02f.

Ready for your backup + launch test. Leftovers unchanged (sandbox test folder in %TEMP%, _scratch decls, logs under dump\texture_import\).
