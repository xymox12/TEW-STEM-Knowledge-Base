# Loose-file mode v3 — live debug and validation checkpoint (2026-11-26)

Target: `<GAME_ROOT>\EvilWithin.exe` (live install),
sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`.
Tooling: `tew_texture_import/scripts/loose_mode.py` + `Command_console/ew_layer_log.py`
process access; crash dumps via HKCU WER LocalDumps (`%LOCALAPPDATA%\CrashDumps`,
DumpType=2); the `minidump` pip package for dump analysis. All in-game runs by
the user (KB rule). Companion of
[loose_files_v2_static_2026-11-26.md](loose_files_v2_static_2026-11-26.md).

## Result

**The loose-file route works end-to-end in the retail build.** Final
validation (user run): hook enabled at the main menu, chapter 5 loaded,
Sebastian's hair was blue — the loose
`base/generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage`
(5,592,646 B, the R/B blue payload from the 2026-11-20 package test) was
opened from disk by the stub and accepted by the game. Status line evidence:
`last loose hit: generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage`,
attempts=12,216, direct-open successes=6 for one load session, correct
textures everywhere (doors/walls/enemies), stable full level load.

## Final design (v3)

- Patch A unchanged: NOP the `JGE` at `EvilWithin.exe+0x84DB2` (`7D 74` ->
  `90 90`) so the wrapper's loose-first branch runs.
- fs vtable clone: the full vtable (starting at vptr-8, RTTI locator
  included) is copied into the stub allocation at `stub+0x1000`
  (VT_CLONE_SIZE 0x800), slot +0x150 in the clone repointed to `stub+0x20`,
  and the fs object's vptr (writable .data, object at `fs ptr global
  0x141E906D8`) repointed to clone+8. The .rdata vtable itself is never
  written (an earlier attempt to write it in place failed with page
  protection).
- Stub (~578 B code, RWX allocation near the module base so rel32 calls stay
  in range; ASLR rebasing everywhere). Entry = mode dispatch only
  (`cmp byte [stub+0],0; jz retail`): **no return-address filter** — every
  caller of fs vtable slot +0x150 gets the loose-first attempt.
- Loose attempt (minimal, side-effect-free; the v2 design's
  `FUN_140d54240` call is GONE — that function's search machinery produced
  the wrong-texture side effects of the intermediate builds):
  1. save args to frame (`sub rsp,0x288`): rdx=name, rcx=fs, r8=fixCase,
     r9=arg4 (frame offsets 0x260/0x268/0x270/0x278);
  2. counters (`lock inc qword [stub+8]` attempts, later `[stub+0x10]` ok);
  3. name captured to stub+0x500 (96 B, diagnostics);
  4. ring entry at `stub+0x928 + (attempts & 31) * 48` (diagnostics);
  5. concat base dir (stub+0x560, written by enable as `<exe dir>/base/`)
     + name into stub+0x660 (512 B);
  6. `obj = operator_new(0x78)` (`FUN_1403D6108`);
  7. `idFile_Permanent` ctor `FUN_140d7b740(obj, name, path, 0, 0)` —
     opens with CreateFileA, converts `/`->`\` itself, mode 0 = read;
  8. success test `[obj+0x70] != -1`;
  9. success: lock inc ok, record ok name (stub+0x5E0), `mov rax,obj`,
     `add rsp,0x288`, `ret` — the caller receives the idFile;
  10. miss: destroy via `vtable[0](obj, 1)`, restore rcx/rdx/r8/r9 from the
      frame, `add rsp`, tail-jmp real `OpenFileRead` (`FUN_140d53dc0`) —
      retail flow untouched.
- Unwind data: registered ONCE at enable time via `CreateRemoteThread` into
  a stack-balanced thunk in the stub (`sub rsp,0x28 / call / add rsp,0x28 /
  ret`) that calls `RtlAddFunctionTable(RT_OFF, 1, stub_addr)`; the ntdll
  function address is taken from our own kernel32 (system DLLs share the
  same per-boot base in every process; `status` verifies ours == game's).
  In-stub self-registration was removed (see bug 3 below).
- Marker bytes stub+0x870..0x873: concat entered 0xAA, concat done 0xBB,
  open returned 0xCC, first byte of the frame's name pointer at copy-2
  entry (0x67 = 'g' when healthy).
- All state memory-only; nothing on disk changes; a restart resets
  everything (patch A bytes, fs vptr, slot all runtime-only).

## In-game evidence per run (all user-run, 2026-11-26)

1. First builds: game survived full level loads (attempts ~108-118) but
   successes=0. `name2byte` probe (0x67 expected) read 0x0.
2. After the frame-save fix (bug 4): name2byte=0x67, successes=1, textures
   CORRECT, but stock hair -> the hair's name provably never passed the two
   wrapper call sites (an existing loose file cannot fail to open).
3. After the ungate (filter dropped): attempts jumped from ~110 to 12,216
   per load; one intermediate run crashed at load start (bug 5); final run:
   blue hair, successes=6, correct textures, stable.

## Bug trail (each proven by a live probe or dump, all fixed)

1. **Copy-1 store mis-encoded `41 88 12`** = `mov [rdx], dl` (ModRM
   reg=010 rm=010): each base-dir byte written onto itself; the built path
   was the bare name -> CreateFile always failed. First "fix" to
   `41 88 d3` was WORSE: that is `mov r11b, dl` (mod=11, register operand),
   which never touched memory and instead mutated the destination pointer's
   low byte per character, scattering later copy-2 writes into neighbouring
   slots — this also explains the wrong textures on doors/walls/enemies of
   the intermediate builds (copy-2's real memory writes landed wherever the
   bouncing pointer pointed). Correct encoding `41 88 13` =
   `mov [r11], dl`. Copy-2's store (`41 88 03` = `mov [r11], al`) was
   always correct.
2. **Missing `movabs r11` init / wrong cap register** in the concat
   (destination and end-cap registers) — caught in static review before
   deployment.
3. **In-stub `RtlAddFunctionTable` self-registration clobbered the frame's
   saved args** — actually a MISDIAGNOSIS: the `name2byte=0x0` probe result
   that incriminated it was caused by bug 4 below. Self-registration was
   removed regardless and replaced by the remote one-shot registration
   (which is cleaner anyway); the shadow-space reasoning was sound but
   unprovable at the time.
4. **Frame save mis-encoded `48 89 a4 24 disp32` = `mov [rsp+0x260], rsp`**
   (ModRM reg field 100 = rsp) instead of `94` (rdx): the "saved name"
   slot held the stack pointer, so copy 2 read an "empty" name every time.
   One byte (`a4` -> `94`) fixed name2byte and produced successes=1.
5. **Ring index arithmetic `idx*96` instead of `idx*48`** (after the
   ungate): for indices >= 22 the diagnostic ring write landed inside the
   vtable clone region (stub+0x1000..0x17FF), corrupting function pointers
   -> crash as soon as the load started. Fixed `shl eax,6` -> `shl eax,4`;
   worst-case write now ends at stub+0xF28, audited below the clone.

## Diagnostics built into loose_mode.py (kept for future use)

`status` shows: gate bytes, fs object/vptr, hook state, stub mode
(0 off / 1 loose-first / 2 dry / 3 call-only), attempts, successes, exec
markers, name2byte, last requested name, **last loose hit name**, and the
ring of the last 32 requested names. `check` compares live bytes; `selftest`
assembles with a fake base and verifies every movabs/call/rip/label target;
`enable/disable/restore/paths` manage the hook. State file:
`config.WORK/loose_mode.json`.

## Open after validation

- ~~Reversibility (disable -> restart -> stock hair): pending user
  confirmation at write time (CON-23).~~ → **confirmed 2026-11-26
  (user-run): stock hair after disable + fresh game start.** The hook is
  fully reversible.
- T1 unique-name control and T4 loose `.decl` probe not run (CON-23).
- The other 5 successes of the validation run were not identified (only
  the last hit name is recorded); expected to be further loose files that
  happened to exist (e.g. swf/decl files present in `base\generated`).
- Robustness beyond one session/chapter: longer sessions, other chapters,
  save/config files opened through the same slot (they fall through to
  OpenFileRead unchanged unless a same-named loose file exists).
