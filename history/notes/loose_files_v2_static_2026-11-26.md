# Loose-file mode v2 — static REA checkpoint (2026-11-26)

Target: `<OLD_GAME_ROOT>\EvilWithin.exe`
sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`
(Epic retail, 39,395,328 B — same build as all prior KB rows).
Tool: REA / Ghidra 12.1.4 (MCP), all facts static. User asked for a fresh
re-examination of the loose-file route ("ignore the outcomes" of the
previous passes; the KB was used for orientation only).

## Question list

1. Is the loose-first gate unique? — YES.
2. Why did patch A + loose hair fail (TEX-T37, 2026-11-20)? — ANSWERED
   (hypothesis, strong): the loose attempt never opened the loose file.
3. Can the direct loose open be reached and is it gated? — YES / one
   runtime-value gate.
4. Can FileCache shadow a loose file? — NO (read-layer, not open-layer).
5. Patch design that fixes it? — DONE (loose_mode.py, patch B).

## 1. The gate is unique

- `xrefs(0x1428CD4D8)` (cached `resource_loadLooseFiles`): exactly one
  reader, `0x140084d9f`, inside `FUN_140084d90` (`cmp [mem],0`).
- `FUN_140084d90` prologue (instructions read):
  `cmp [0x1428cd4d8],0 / jz 0x140084e28 / cmp [0x149c9ee40],3 /
  jge 0x140084e28` — patch A site `0x140084DB2` (`7D 74`) unchanged.

## 2. The wrapper's loose branch does NOT open the loose file

Instructions `0x140084DB4..0x140084E27` (read via read_function_instructions):

- `mov dil,1`; clears `fs+0x2658` (vtable+0x58, arg 0) and `fs+0x2648`
  (vtable+0x30, arg 0); calls vtable+0x150 = `OpenFileRead(fs, name, 1, 0, 0)`;
  restores `fs+0x2648 = wrapper`; success -> `0x140084E15` epilogue, miss ->
  `0x140084E2B` package lookup (`FUN_1400866d0`, table `0x1428cd310`).
- `OpenFileRead` (`FUN_140d53dc0`) decompiled: FIRST branch calls the
  `fs+0x4cc` override if set (during a background batch that is `GetFile`,
  `FUN_14008ade0`, which returns a `wsFile_PackageFileLump` for any name in
  the batch slice — package data); then the search-path loop
  (`FUN_140d4e970` + `FUN_140d55390`, prints `... found in '%s'` when
  `DAT_149c9f918` (fs-debug cell) is set); the direct loose open
  `FUN_140d54240` is called only at `0x140d540c9`, LAST.
- Therefore with patch A the loose attempt resolves to package data
  whenever the name is packaged (always, for the names we want to override)
  — consistent with TEX-T37 (no visible change) regardless of preload
  timing. The override dance in the branch (clear both override slots) does
  NOT help: `OpenFileRead`'s package search is inside, not behind, those
  slots.

## 3. The direct loose opener

- `FUN_140d54240(rcx=fs, rdx=idStr* outPath, r8=name, r9b=fixCase,
  [rsp+0x20]=p5, [rsp+0x28]=p6)` — prologue confirms.
- Gate: `cmp [0x149c9fd18], r15d(0) / jz fail` at `0x140d5428f`. When
  enabled: lowercases the name, walks the fs directory-node list
  (`fs+0x2638`; nodes +0x468 next, compare `FUN_140823210`), then search
  paths and direct OS opens (`operator_new(0x78)` + `FUN_140d7b740` +
  `FUN_140d7caa0` is-dir check + `FUN_140d53590`/`FUN_140d55a80`).
- `FUN_140d53590` (reader `0x140d535c1`) is the ZIP package-table builder
  (`unzGetCurrentFileInfo64` etc.) behind the SAME gate.
- `xrefs(0x149c9fd18)`: readers `0x140d535c1`, `0x140d5428f` only. No
  writer, no pointer: `search_bytes` for the LE qword `18fdc94901` (and
  variants) over all 168,317,268 mapped bytes: 0 matches; control search
  `606fd54001000000` (vtable+0x58 fn ptr) matched `0x1417b4900`, so the
  method is sound. The cell is runtime-written (cvar cache or init flag);
  `search_strings("fs_")` + cvars.csv rule out `fs_debug` (the package
  builder behind the same gate proves it is not a debug-only switch).
  CON-20.
- `.data` cells read statically (all zero as expected for runtime cells):
  `0x149c9fd18`, `0x149c9f918`, `0x149c9ed80`, `0x1428cd4d8`,
  `0x1428cd458`, `0x149c9ee40`.
- `outPath` idStr (from `OpenFileRead`'s frame): len `+0x00`, data `+0x08`,
  alloc `+0x10` (sentinel `0x80000200`), inline `+0x14` (20 B), buffer
  `+0x28` (520 B); frees when `alloc >= 0` via `0x140d48cd0` +
  `0x140d48430(alloc, data, 0x10)`.

## 4. Vtable

- fs object pointer global: `0x141E906D8`.
- vtable base `0x1417B48A8` (slot +0x150 at `0x1417B49F8` = `0x140D53DC0`,
  read from the image). Slots read (+0x00..+0xF8) recorded in the tool
  output; +0x18 = `FUN_140d52fc0` (`return search-path count > 0` — the
  "initialization" check), +0x58 = `FUN_140d56f60` (`fs+0x2658 := arg`),
  +0x30 = `FUN_140d56f90` (`fs+0x2648 := arg` gated `production > 1`).

## 5. Other gates seen

- `FUN_140d51610` (GetTimestamp): `cmp [0x149c9ee40],4 / jl real_path` —
  production >= 4 skips real timestamp lookups (dev shortcut). Matches the
  user's sadist-work finding "dev = production > 3" (separate thread).
- FileCache: strings `FileCache%03d.bin` `0x141569bf0`,
  `FileCacheHeader.bin` `0x141569bd8`, `idStreamFileCache::ReadCachedData:
  ofs = %lld for %s` — a read cache under `engine/framework/
  StreamFileCache.cpp`; not consulted by the open decision. CON-19 closed
  statically.

## 6. Wrapper funnel coverage (loose mode reaches these)

References to `FUN_140084d90`: `0x14004b5c9`, `0x140084e02`, `0x140084e98`,
`0x140086571`, `0x14008660c`, `0x1400875de`, `0x140089a87` (background
loader region), `0x140185288` (image code), `0x1401db537` (decl load),
`0x1402c3260`, `0x1402c4a11` (material/VT), `0x14037a87f`, `0x14039b57a`,
`0x1408374c7`, `0x14099ed91`, data `0x149d4b538` (vtable slot). Spot
decompiles show `FUN_140184d30`, `FUN_1401db4d0`, `FUN_1402c4480` install
the wrapper as the fs+0x2648 override around their opens.

## 7. Patch B implementation

- `tew_texture_import/scripts/loose_mode.py` (new). Replaces
  `0x140084DB4..0x140084E14` (97 bytes; ORIG hex embedded and verified
  against the image) with `JMP rel32` + `0xCC` fill; stub in RWX memory
  (VirtualAllocEx; 357 bytes; flag at base+0):
  - flag 0: byte-for-byte replay of the branch (5 rip-relative disp32
    recomputed; JZ -> local `fail_cont` -> `JMP 0x140084E2B`; fallthrough
    `JMP 0x140084E15`).
  - flag 1: builds an empty idStr (`SUB RSP,0x260`; scratch at `RSP+0x30`)
    and calls `FUN_140d54240(fs, &out, name, 1, 0, 0)`; frees the idStr if
    it grew; success -> RSI = file, `JMP 0x140084E15`; miss ->
    `JMP 0x140084E2B`.
- Selftest verified (fake base `0x142000000`): entry CMP decodes to the
  flag byte; all five replica rip targets decode to `0x141E906D8` /
  `0x140084D90`; non-disp bytes equal ORIG; the loose path's fs load and
  the `E8` call decode to `0x140d54240`. Byte-audit during development
  caught and fixed: (a) the 4th `MOV RCX,[fs]` (ORIG offset 0x44) had been
  missed; (b) the CMP's imm8 trailing byte had shifted the rip by one.
- Commands: `status`, `check`, `enable [--force-fs-gate]`, `disable`,
  `restore [--free]`, `selftest`; state `config.WORK/loose_mode.json`.
- NOT run against a live game (KB rule: in-game runs are user-run).

## Unknowns

- `DAT_149c9fd18` runtime value/identity (CON-20) — read it first.
- Whether `FUN_140d54240` succeeds for names under `base\generated\...`
  with the shipped search-path set (it is the same path `GetTimestamp`
  uses, so probably yes) — T1/T2 answer it in game (CON-21).
- Whether any resource type the user cares about opens OUTSIDE the wrapper
  funnel (none found: images, decls, materials, VT all route through it;
  the only opens that bypass it are non-resource fs calls).
- Crash at the menu (2026-11-26, first live enable of the block-replace design): the game died before a level could load. Cause identified as the design, not the stub logic: replacing the 97-byte branch in place is not thread-safe against the menu's background-load threads (mid-instruction bytes or the 0xCC fill executed). Patch B redesigned as a vtable-slot hook with a return-address check (no code bytes replaced); documented in engine/loose_files_v2.md s.5. No loose-file test result exists yet (CON-21 still open).
- External review of the stub (2026-11-26, user-side code read) found three bugs: (1) mode 1 released the stack frame twice on a miss (add rsp before the jz into the restore block) - the level-load crash, fixed by moving the add onto the success path only; (2) rsi/rdi clobbered without saving (rep stosq and the idStr data pointer) - fixed by clearing with an r10/rcx loop and re-reading the data pointer from the frame after the allocator get; (3) the registration's temporary sub rsp,0x20 recorded as a second unwind allocation - already fixed in the same session by moving the registration call onto the frame's own shadow space (single ALLOC_LARGE). Also fixed: the ntdll-base diagnostic sign-extended a 32-bit truncated handle (GetModuleHandleW restype) - the bases actually match, so the RtlAddFunctionTable address is valid in the game. The dry-load crash is expected to be explained by (3) as it stood in the build the reviewer read.
- ROOT CAUSE FOUND via WER LocalDumps crash dumps (2026-11-26): the clone's +0x150 slot was written with the stub ALLOCATION BASE, but the entry code sits at base+0x20 (the data header grew to 0x20 bytes when the selfreg byte was added) - every hooked resource open began executing the stub's data header (mode/flags/counter bytes) as machine code; harmless for some byte sequences (00 00 = add [rax],al), fatal for others - matching the stutter-then-crash pattern. Three of five dumps show RIP=stub+0xa (data area); the latest shows a data-dependent derailment to an anonymous page. Fix: the slot patch now writes stub+0x20 (the entry); check verifies the slot points at the entry. Crash dumps enabled via HKCU WER LocalDumps; five dumps analysed with the minidump package (x64 CONTEXT offsets: Rax@0x78, Rsp@0x98, Rip@0xf8 - anchored by ContextFlags@0x30/SegCs@0x38=0x33).
