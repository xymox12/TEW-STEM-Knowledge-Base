# KB to-do: leather boots and belt ship route (2026-12-01)

Carry these into <WORK_DIR>/TEW_Knowledge once the work completes. Each item lists its source.
Status key: DONE = verified by a test or by reading the data; OPEN = not yet verified.

## 1. Boots and belt test route (TEX-OI-54)
- DONE: `scripts\boots_route.py` patches the draw lists of `pl0000_ng.bmd6model` in `inner_recesses`
  (surfaces: boots, holster, buttons) to a new decl name `pl0000_shoes_c_ng`. It also swaps the common
  shader to `lppalbedocharacterwithspec_onlyvmtrs` and writes loose decl and loose sheet files.
  Source: `scripts\boots_route.py`, `scripts\boots_probe.py`, `docs\boots_probe.md`, `docs\shoes_findings.md`.
- DONE (per the owner, 2026-12-01): `stem test <look> --parts boots` and `stem uninstall` work and return to stock.
- OPEN: the lit route (boots_lit_single.hlsl sheet) is not yet tested in game.
- Doc conflict: `docs\stem.md` line 51 says the boots test uses the same sheet for holster and buttons by default.
  `docs\boots_probe.md` says only the boots change. Check which is right.

## 2. Loose files and loose_mode
- OPEN: the loose decl was served without `loose_mode enable` once. Not explained. Check reliability before
  relying on loose files for anything shipped. Source: `docs\boots_probe.md` results log; coordinator note.

## 3. Ghidra: decl and package lookup (EvilWithin.exe, read-only)
- DONE (decompile): decl lookup `FUN_1403ac660` (by name, idDeclManagerLocal). Material caller `FUN_1401cbab0`
  (string "Couldn't find material: %s"). Path builder `FUN_14039bc50` with "generated/decls/%s/%s.decl".
- DONE: package scan `FUN_1400866d0` searches ALL loaded packages, newest first (array index count-1 down to 0).
- DONE: base slots from `FUN_140087d60`: 0 init, 1 and 2 common.streamed, 5 common, 7 p1 (patch file).
  Map slots from `FUN_140087220`: 6 map.tangoresource, 3 and 4 map.streamed. Search order 7,6,5,4,3,2,1,0.
  Source: Ghidra session 2026-12-01; `docs\package_patch.md` section 2.
- DONE: `p1.tangoresource` is searched first, so a decl placed there wins in every chapter.

## 4. Ghidra: .tangoresource directory layout (verified on init, p1, the_cruelest_intentions and inner_recesses)
- DONE: directory parser `FUN_140087f80`. Header is 5 BE u32 (c0 file entries, c1 object records, c2 group
  records, c3 = c0, c4 = sum of group member counts), then one more u32 (c5 = 1).
- DONE: u16 A[c3] is an identity map (0..c3-1) from object run to file index.
  u16 B[c4] holds group member -> object record indices.
- DONE: u32 pool count, then NUL-terminated names.
- DONE: 16-byte file entries {nameIdx, offset, compSize, uncompSize}; 12-byte object records
  {nameIdx, typeIdx, u16 count, u16 first}; 10-byte group records {nameIdx, u16 count, u16 flags, u16 first}.
- DONE (copy checks): the directory ends exactly at end of file. Group bucket hash: 0x400 buckets, mask +0x10c,
  chain mask +0x110 = 0xFFFFFFFF, hash h*31+byte, keyed by group name only.
- OPEN: whether the file-name hash (+0xa8, 32-bit) is built at load time or stored on disk. Name records in the
  header store a 32-bit hash of the second (non-_ng) name. Needed before adding a file to the file-name lookup.
- NOTE: the Ghidra report's header description says "24-byte header"; that is 5 u32 + 4 bytes (the first two u16 values). Use the layout above.

## 5. p1 rebuild (copy only)
- DONE: `scripts\add_p1_entry.py` rebuilds the directory of `p1.tangoresource` byte-for-byte (round trip identical),
  and it can append stored entries and object records. Test insert on a copy: 204 entries, 192 objects, layout reads back.
- OPEN: in-game result. Needs the real decl and sheet entries and a game test with no loose files and loose_mode off.

## 6. B7 sharing list for the tools sheet (pl0000_tools_c_ng)
- DONE (usage scan, `scripts\usage_scan.py --all`): 96 entries mention `pl0000_tools_c_ng`. Shared with pl0004, pl0005,
  pl0006, pl0017, pl0020, pl0220 (dlc1/dlc2), pl0301, em5002, plus pl0000 (Sebastian) and the ye_sebastian and
  jnye_sebastian props.
- DONE (docs, `docs\accessories_survey.md`): boot region shared at 97 to 100% with pl0004, pl0005, pl0006, pl0009,
  pl0017, pl0018, pl0020, pl0220, pl0301. pl0006 is documented as NOT Sebastian (leg rope `m_leg_rope_rp`).
- DONE: B7 (repainting the shared atlas rect) would change other characters, so it is not a safe ship route.
- Decl names checked: `pl0000_tools_metal_c_ng` (143 model entries), `pl0000_teethtongue_c_ng` (47), and
  ghost names (`pl0000_tools_ghost_c_ng`, `pl0000_tools_metal_ghost_c_ng`, `pl0000_head_ghost_c_ng`) are all
  used by other characters. `pl0000_lwo_ng` is only used by `jnye_sebastian_00_dlc2.bmodel` (dlc2_chapter4).

## 7. Scripts added (tew_texture_import\scripts)
- `scan_entries.py` (read-only), `dump_dir.py` (read-only), `usage_scan.py` (read-only, `--all` for every entry),
  `add_p1_entry.py` (writes a NEW file only; never the game file).

## 8. Results and fixes (added 2026-12-01 afternoon)
- DONE (in game, the owner): the leather boots now show with the proper textures and the belt_test look.
  Route: package patches only (`boots_route.py apply --no-loose`: model in inner_recesses, shader in common),
  plus `p1.tangoresource` rebuilt with the shoes decl and sheet as new entries in `_PATCH_COMMON_`
  (`TEW_WORK\dir_probe\p1_K_opaque.tangoresource`, built by `scripts\add_p1_entry_v2.py --group _PATCH_COMMON_ --deflate`).
- DONE: the first sheet was transparent (RGBA, alpha 0 in places). Dropping alpha to RGB fixed it (BC1, 2.8 MB).
- DONE (root cause of the launch failures): the string-pool size word (u32 before the pool count) was not
  updated whenever name bytes changed. Stock p1 has 7,702 name bytes (232 names). The v1 rebuilder
  (`add_p1_entry.py`) never recomputed it, so the directory was parsed 136 bytes early. v2 reads the layout
  from byte 20 (five u32 counts, then A and B), recomputes the pool size on every write, and rebuilds stock byte for byte.
- DONE: crash evidence (the owner, 15:29): access violation at EvilWithin.exe+0x8847f in FUN_140087f80 (PackedResourceFile
  directory reader), a worker thread, exception 0xc0000005. WER dump at C:\Users\<user>\AppData\Local\CrashDumps\.
- DONE: relocation and recompression of an existing entry (test C) passes. Renaming entries and adding entries
  without a size fix fail; the names are the trigger.
- DONE (Ghidra): hierarchy.dcf is a decl type/name index (not a manifest). Missing material names are a
  skipped lookup, not a fatal. Images are not in it.
- DONE (Ghidra): renaming one language member does not break its group; the group is looked up by name.
- DONE (Ghidra): the engine log path is %USERPROFILE%\Saved Games\TangoGameworks\The Evil Within\base\qconsole.log,
  but nothing registers the log writer in retail, so a stock run does not create it.
- OPEN: the boots use the lit route (boots_lit_single.hlsl), so the normal and specular maps from the stock
  shader are dropped. Judge the leather look against the stock look.
- OPEN: ship route. STEM's ship command has to write the same package set (p1 entries, model patch, shader
  patch) without loose files. Currently a manual sequence.
- OPEN: belts, holsters and vest buttons (--surfaces) and other characters' sharing (pl0004/5/6/9, em5002) are not changed by this route
  because only Sebastian's draw lists are patched; the shared sheet is not repainted.

## 9. Ship route wiring (2026-12-01, after the p1 apply)

- DONE: `boots_ship.py apply` succeeded on the belt_test boots.png (sheet BC1 2,796,446 bytes; p1 8102594d1fb2). Chapter 5 load test: OPEN, waiting on the owner.
- DONE: `stem.py` `cmd_ship` now installs boots via `boots_ship.py apply` (after the "ship" confirmation, before the hair/beard package patches).
- DONE: `cmd_uninstall` calls `boots_ship.py uninstall` (restores p1 with hash check, and clears the boots test route). The old `boots_route.py uninstall` line was removed to avoid a second, failing call.
- OPEN: the boots preflight in `stem.py` only checks `boots_ship.py status` returns 0. Check whether `status` returns nonzero when not applied; if it does, the preflight is wrong.
- OPEN: boots and hair/beard together in one ship. Boots go first, and patch_packages then edits p1 too. Not tested.
- OPEN: running `boots_ship.py apply` a second time while already applied. Not tested.
- OPEN: uninstall of the ship route (the owner to run; expected p1 hash 8D2B8F96).

## 10. Raincoat model in chapter 1 (open, not started)

- OPEN: Sebastian's raincoat model in chapter 1 still needs the look applied. It is a separate outfit model, so the boots route (inner_recesses and the shared shader) does not cover it.
- Next step when we pick it up: find which model entries the raincoat uses (usage_scan.py on the raincoat decl name) and check whether it shares the pl0000_tools_c_ng sheet before changing anything.

## 11. Boots missing in chapter 6 (fixed in code, needs test)

- FOUND: pl0000_ng.bmd6model is in 15 packages (each chapter and mission, plus modelviewer). The boots route only patched inner_recesses, so chapter 6 reverted to the stock boots and belt. Clothes survived because they live in common.
- DONE: boots_route.py plan() now patches the model in every package that has it (SR.packages_with). repoint() checks the expected strings at each offset before any write, so a copy that differs stops the apply with nothing written.
- OPEN: the apply does nothing if the boots route is already recorded, so uninstall first, then ship again.
- OPEN: test chapters 1, 5 and 6 after the ship.
