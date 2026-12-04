# Loose-file mode v2: the gate, why patch A alone failed, and the patch B design

Summary: the loose-first gate (`FUN_140084d90`, patch A `7D 74 -> 90 90` at
`0x140084DB2`) is real and unique — `resource_loadLooseFiles` (cached cell
`0x1428CD4D8`) has exactly one read site (`0x140084d9f`). But the loose-first
branch does not open the loose file itself: it calls `fs->OpenFileRead`
(vtable slot +0x150, `FUN_140d53dc0`), which (a) is intercepted during a
background batch by the `GetFile` override (`fs+0x4cc`), which serves
package lumps for any name in the batch slice, and (b) outside a batch
searches the packages before its own final direct loose open
(`FUN_140d54240`). So with patch A alone the "loose" attempt always resolved
to package data — the most likely explanation of the failed TEX-T37 test
(2026-11-20, loose blue hair, no visible change). ~~The v2 fix (`loose_mode.py`,
patch B) replaces the wrapper's loose branch with a stub that calls the
direct loose opener first~~ → **The v3 fix (`loose_mode.py`, 2026-11-26
evening) hooks fs vtable slot +0x150 with a minimal, side-effect-free loose
open (direct CreateFile-level open, no search machinery) for EVERY caller,
and is validated in game: a loose `.bimage` wins over the package — blue
hair, 12,216 hook attempts per load, correct textures, stable loads**
(TEX-T56; [history/notes/loose_files_v2_live_debug_2026-11-26.md]
(../history/notes/loose_files_v2_live_debug_2026-11-26.md)). All
static REA evidence, build `631098...` (Epic retail `EvilWithin.exe`,
39,395,328 B). 2026-11-26.

## 1. The wrapper (`FUN_140084d90`), byte-exact

Prologue (from `0x140084d90`):

```
cmp [0x1428cd4d8], 0        ; resource_loadLooseFiles
jz  pkg_path                ; 0x140084da9
cmp [0x149c9ee40], 3        ; productionMode
jge pkg_path                ; 0x140084db2  <- patch A site (7D 74)
; ---- loose-first branch 0x140084DB4..0x140084E14 ----
mov dil, 1                  ; loose_first
call [fs_vtbl+0x58] (0)     ; fs+0x2658 override := 0
call [fs_vtbl+0x30] (0)     ; fs+0x2648 override := 0   (setter gated prod>1)
call [fs_vtbl+0x150]        ; fs->OpenFileRead(name, fixCase=1, 0, 0)
call [fs_vtbl+0x30]         ; fs+0x2648 override := wrapper itself
test rsi, rsi ; jz 0x140084e2b
mov rax, rsi ... ret        ; 0x140084E15 epilogue, unchanged by v2
pkg_path:                   ; 0x140084E28/0x2B
lea rcx, [0x1428cd310]      ; package table
call 0x1400866d0            ; package_lookup
... fallback open, prints "Loose file missing from package: %s" (0x140084eb5)
```

- The fs object pointer lives at `0x141E906D8`; its vtable base is
  `0x1417B48A8`; slot +0x150 (`0x1417B49F8`) = `0x140D53DC0`
  (`idFileSystemLocal::OpenFileRead`) [static, REA read of the vtable bytes].
- Override setter +0x30 = `FUN_140d56f90` writes `fs+0x2648` but only when
  `productionMode > 1`; +0x58 = `FUN_140d56f60` writes `fs+0x2658` [static].
- 16 references to the wrapper: image (`FUN_140184d30`), decl
  (`FUN_1401db4d0`) and material/VT (`FUN_1402c4480`) code install it as the
  fs+0x2648 override, so it is the resource-open funnel for the types we
  care about [static; xrefs 0x140185288, 0x1401db537, 0x1402c3260,
  0x1402c4a11 ...].

## 2. `OpenFileRead` (`FUN_140d53dc0`) is package-first, and batch-intercepted

- First branch: if `fs+0x4cc` (the `GetFile` batch override, installed by
  `FUN_14008a9a0` per resource load) is set, call it and return its result;
  on a null result it falls through. `GetFile` (`FUN_14008ade0`) searches
  only the current resource's slice of the batch file table and returns a
  `wsFile_PackageFileLump` for a match — package data, never a loose file.
- The search-path loop (`FUN_140d4e970` build path, `FUN_140d55390` open
  from the search path entry) finds packages for packaged names.
- The direct loose open `FUN_140d54240` runs only at the very end
  (`call` at `0x140d540c9`), after packages have had their chance [static].
- Consequently patch A alone cannot make a packaged name load loose — batch
  or no batch [static; in-game corroboration TEX-T37].

## 3. The direct loose opener `FUN_140d54240`

- Signature: `(fs, idStr* outPath, const char* name, char fixCase, 0, 0)`
  [static; prologue at `0x140d54240`: rcx=fs, rdx=outPath, r8=name, r9b=fixCase,
  +shadow args 5/6].
- **Gate: `if (DAT_149c9fd18 == 0) return 0;`** (`0x140d5428f`). The same
  global gates the zip package-table builder `FUN_140d53590`
  (`unzGetCurrentFileInfo64`; reader at `0x140d535c1`). Readers: only these
  two; **no static writer and no data pointer to `0x149c9fd18` exists in the
  whole image** (byte-searched), so the cell is runtime-set — most likely an
  fs-initialised flag (it cannot be `fs_debug`: the package table builder is
  behind the same gate and packages obviously load). If it reads 0 at
  runtime, the direct loose open is dead; `loose_mode.py status` reports it
  and `enable --force-fs-gate` can write 1 (CON-20). [static]
- Behaviour when enabled: builds a lowercased copy of the name, checks the
  fs directory-node list (`fs+0x2638`, nodes +0x468 next), then walks the
  search paths and opens OS files directly (`FUN_140d7b740` CreateFile
  wrapper); appends the found path to `outPath` [static].
- The `outPath` idStr layout (from `OpenFileRead`'s frame at `RBP+0x170`):
  `+0x00` len (dword), `+0x08` data ptr, `+0x10` alloc (dword; negative
  sentinel `0x80000200` while inline), `+0x14` inline 20 B, `+0x28` main
  buffer 520 B; cleanup frees `data` via `FUN_140d48cd0` (allocator) +
  `FUN_140d48430(alloc, data, 0x10)` when `alloc >= 0` [static].

## 4. Related production gates found on this pass

- `FUN_140d51610` (`GetTimestamp`): `if (productionMode < 4 || force)` does
  the real lookup, else fakes the answer — independent corroboration of the
  "dev = production > 3" convention found in the sadist fps investigation
  (2026-11-26; that thread is separate). [static]
- FileCache: `FileCache000.bin`/`FileCacheHeader.bin` belong to
  `idStreamFileCache` (`StreamFileCache.cpp`; strings `0x141569bd8/0x141569bf0`,
  `idStreamFileCache::ReadCachedData: ofs = %lld for %s`). It caches reads,
  not opens — it sits below the package-vs-loose decision, so the v2 direct
  loose open bypasses it by construction; clearing it before tests is
  belt-and-braces. CON-19 answered statically. [static]

## 5. Patch B design (implemented: `tew_texture_import/scripts/loose_mode.py`)

> **Superseded 2026-11-26 (evening) by §7 (v3):** the design in this section
> (stub calls `FUN_140d54240` for the wrapper's two call sites,
> return-address filter) was built and run but never delivered a file —
> the hair's caller sits outside the two sites, and intermediate encoding
> bugs caused the wrong-texture artefact. Kept as design history; the
> working design and the validation are in §7.

> **Design history (2026-11-26, same day).** The first live patch B replaced
> the wrapper's loose branch (`0x140084DB4..0x140084E14`, 97 bytes) with a
> `JMP` into an RWX stub. That **crashed the game at the menu before any
> test could run**: replacing multi-byte code in place is not thread-safe,
> and the menu's background-load threads execute the wrapper constantly (a
> thread mid-block during the write, or resuming into the `0xCC` fill,
> faults). The 2-byte gate patch A is position-safe, which is why
> `dev_mode.py` never crashed. Patch B was redesigned as below; no test
> result exists yet either way.
>
> **ASLR note (found on the first live run):** the runtime module base
> differs from the preferred image base `0x140000000`; every preferred VA in
> this file is a *file/preferred* address. All runtime patching must rebase
> (`mod_base + (VA - 0x140000000)`) — both for reads/writes and for every
> target the stub encodes. `loose_mode.py` does this and allocates the stub
> with a hint right after the image so rel32 stays within ±2 GB. A
> `ReadProcessMemory` errno 299 on a preferred-base VA in the live process
> is the symptom of forgetting this.

**Current design (vtable hook, position-safe).** The wrapper's code is never
modified. Only two bytes (patch A) and one aligned qword change:

- Patch A (unchanged): NOP the `JGE` at `0x140084DB2` so the loose-first
  branch runs.
- Patch B: write the fs object's `OpenFileRead` vtable slot
  (`0x1417B49F8`; retail value `mod+0xD53DC0`) with a stub address — one
  8-byte atomic write, no code bytes replaced.
- The stub (317 bytes, selftest-verified) has the exact `OpenFileRead` ABI
  and dispatches on its **return address**:
  - return address == `mod+0x84DF8` or `mod+0x84E8E` (the wrapper's two
    `CALL [vtbl+0x150]` sites) and flag == 1: build an empty idStr on its
    own stack, call `FUN_140d54240(fs, &out, name, 1, 0, 0)` first; on
    success return the loose file; on miss `add rsp` and tail-jump to the
    real `OpenFileRead` (package flow as retail);
  - any other caller (configs, saves, batch `GetFile` flow): straight
    tail-jump to `OpenFileRead` — byte-identical behaviour.
  This is *more* faithful than the block replace: at flag 0 the hook is a
  pure pass-through, and the wrapper's block (override dance, epilogue)
  stays original retail code.
- `enable` = patch A + stub + vtable hook + flag 1 (+ `resource_loadLooseFiles`
  1 if 0; optional `--force-fs-gate`); `disable` = flag 0 (pure pass-through);
  `restore` = slot + gate back to retail (+`--free` releases the
  allocation). State: `config.WORK/loose_mode.json`. Selftest assembles with
  a fake base and verifies every movabs/call/rip target and the flag read;
  `check` compares live bytes.

- Replace `0x140084DB4..0x140084E14` (97 bytes, ends with `TEST RSI,RSI` +
  `JZ +0x16`) with `JMP rel32` into a stub in freshly allocated RWX memory;
  the rest of the block is filled with `0xCC`. The 0x140084E15 epilogue and
  the `0x140084E2B` package path stay untouched.
- Stub (~357 bytes; flag byte at base+0):
  - flag 0: replays the original branch byte-for-byte (the 95 bytes of
    ORIG with the five rip-relative disp32 fields recomputed; JZ goes to a
    local fail stub that jumps to `0x140084E2B`; fallthrough jumps to the
    in-place `0x140084E15` epilogue) — retail behaviour.
  - flag 1: `SUB RSP,0x260`, builds an empty idStr at `RSP+0x30` (len 0,
    data = +0x28, alloc = `0x80000200`, buffers zeroed), calls
    `FUN_140d54240(fs, &out, name, 1, 0, 0)`, frees the idStr via the
    allocator pattern if it grew, and on success jumps into the epilogue
    with the file in RSI; on miss jumps to `0x140084E2B` (package lookup,
    `loose_first` still set). Stack stays 16-byte aligned (entry RSP %16==0,
    `0x260` is a multiple of 16); only volatile registers are clobbered
    except RDI, which the function owns.
- `enable` = patch A (gate NOP) + stub + flag 1 (+ `resource_loadLooseFiles`
  1 if 0; optional `--force-fs-gate`); `disable` = flag 0; `restore` =
  original bytes (+`--free` releases the allocation). State:
  `config.WORK/loose_mode.json`. Self-verifying: `selftest` assembles with a
  fake base and checks every rip target, the direct call, and byte equality
  outside the disp fields; `check` compares live bytes against both.
- Because the stub bypasses the `GetFile` override and the package search,
  a loose file wins even mid-background-batch — the case patch A could
  never cover. No production global is written anywhere.

## 6. Why this stayed impossible for v1 — and what is still open

- The 2026-11-17 loose decl test (TEX-T16) ran with no patch at all
  (package wins, as documented). The 2026-11-20 gate test (TEX-T37) ran
  patch A only; the loose attempt was satisfied by package data via the
  mechanism in s.2. No loose-first attempt has ever reached
  `FUN_140d54240` from the wrapper. [static; reinterpretation of TEX-T16/T37]
- Open (CON-20): the identity/runtime value of `DAT_149c9fd18` — **runtime
  value read in game 2026-11-26 (first live `status` run): 1**, so the
  direct loose open is alive by default and no forcing is needed. Only the
  cell's identity (which cvar or init flag feeds it) remains unknown; it no
  longer blocks the tests.
- Open (CON-21): ~~the in-game validation protocol (T1 unique-name control,
  T2 loose `.bimage` hair swap, T3 flag-off control, T4 loose `.decl`
  probe) — user-run, per the KB rules.~~ → **closed 2026-11-26 (evening):
  T2-equivalent PASS — blue hair via the loose `.bimage` with the v3 hook**
  (TEX-T56). T1/T4 and the disable-restart control moved to CON-23.
  [in-game, user-run]
- Open (CON-22, research idea, low): fast VT iteration without the atlas
  repack, by feeding the still-present dev-page machinery synthesized
  `*_vmtr_ng_v29_<n>_C.vmtr/.pages` dev files (the page codec is documented
  and proven by B7). Not started; read the dev-page load path first.
- ASLR (found on the first live `status` run, 2026-11-26): the runtime
  module base differs from the preferred base `0x140000000`; a
  preferred-base VA read fails with `ReadProcessMemory` errno 299. All KB
  VA addresses are preferred-base (correct for Ghidra/file offsets);
  runtime patching must rebase. `loose_mode.py` rebases every read/write
  and encodes all stub targets as `mod_base + rva`, and allocates the
  stub with a near-module hint so the rel32 calls stay in range. Fixed
  same day.
- ~~Not touched: the vtable slot itself (`0x1417B49F8`) — a slot redirect
  would make loose-first global for every `OpenFileRead` caller (configs,
  saves, shader lookups); the wrapper-scoped stub keeps dev-mode
  semantics.~~ → superseded 2026-11-26 (evening): v3 DOES redirect the slot
  (via a full vtable clone, .rdata untouched) and loose-first is global for
  every caller — validated safe in game (TEX-T56). Non-resource callers
  fall through to the real `OpenFileRead` unless a same-named loose file
  exists. [in-game]

## 7. v3: the working hook — validated in game (2026-11-26 evening)

The v2 design (call `FUN_140d54240` from the stub for the wrapper's two
call sites) reached the game but never delivered a file, and intermediate
builds showed wrong textures on doors/walls/enemies. The live debugging
session (full trail in
[history/notes/loose_files_v2_live_debug_2026-11-26.md]
(../history/notes/loose_files_v2_live_debug_2026-11-26.md); five
byte-level bugs fixed, each proven by a live probe or crash dump) ended in
this design:

**Hook (unchanged from v2 in placement, different in reach):**
- Patch A as before. The fs object's vptr is repointed to a **clone** of the
  whole vtable (vptr-8, RTTI included) inside the stub's RWX allocation at
  `stub+0x1000` (clone size 0x800; the .rdata original is never written).
  Slot +0x150 in the clone -> `stub+0x20`.
- **No return-address filter**: the stub's entry is a mode dispatch only
  (`mode 0` -> tail-jmp `OpenFileRead`, else loose-first). The filter was
  dropped after the gated build proved the loose open side-effect-free
  (correct textures, stable loads) AND proved the hair's name arrives
  through a caller OUTSIDE the wrapper's two sites (with the filter,
  successes stayed at 1 and the hair stayed stock; an existing loose file
  cannot fail to open).
- `mode` bytes: 0 off (pure retail pass-through), 1 loose-first, 2 dry
  (count only), 3 call-only (attempt, result discarded).

**Loose attempt (minimal, side-effect-free; `FUN_140d54240` is NOT used):**
base dir (`<exe dir>/base/`, written by enable into the stub) + name are
concatenated into a static 512 B buffer, `operator_new(0x78)`
(`FUN_1403D6108`) allocates, the `idFile_Permanent` constructor
`FUN_140d7b740(obj, name, path, 0, 0)` opens (CreateFileA, converts
`/`->`\` itself), success test `[obj+0x70] != -1`; on success the stub
returns the idFile in RAX; on miss it destroys the object via
`vtable[0](obj, 1)`, restores rcx/rdx/r8/r9 from its frame and tail-jumps
the real `FUN_140d53dc0` (retail flow). Unwind data is registered once at
enable time via `CreateRemoteThread` into a stack-balanced thunk calling
`RtlAddFunctionTable` (the stub's table lives at `stub+0x900/0x920`;
system-DLL bases are shared per boot, verified by `status`).

**Validation (TEX-T56, user-run):** enable at the main menu, load chapter 5
-> **blue hair** (the loose R/B payload `pl0010_hair_c_ng.bimage`),
`last loose hit` = the hair's name, attempts 12,216 / successes 6 per load
session, correct textures, stable. The route is memory-only: nothing on
disk changes, a restart resets everything.

Remaining: T1 unique-name control and T4 loose `.decl` probe (CON-23).
Reversibility confirmed 2026-11-26: `disable` -> game restart -> stock hair.

## Sources

- REA (Ghidra 12.1.4) on `EvilWithin.exe` sha256 `631098...`, 2026-11-26:
  `batch_decompile` `0x140084d90`, `0x140d53dc0`, `0x140d54240`,
  `0x140d55390`, `0x140d53590`, `0x140d51610`, `0x140d52fc0`, `0x140d56f60`,
  `0x140d56f90`, `0x14008ade0`; `read_bytes` vtable `0x1417B48A8..+0x60`,
  block `0x140084DB4..+0x100`; `xrefs` `0x1428CD4D8`, `0x149C9FD18`,
  `0x140084d90`, `0x140d53dc0`, `0x140d54240`; `search_bytes`
  (`0x140D53DC0` and `0x149C9FD18` pointer scans, both empty);
  `search_strings` "FileCache". Checkpoint:
  [history/notes/loose_files_v2_static_2026-11-26.md](../history/notes/loose_files_v2_static_2026-11-26.md);
  live debug + validation:
  [history/notes/loose_files_v2_live_debug_2026-11-26.md](../history/notes/loose_files_v2_live_debug_2026-11-26.md)
- `tew_texture_import/scripts/loose_mode.py` (selftest-verified stub).
- [engine/resource_loading.md](resource_loading.md) s.2/s.8 (earlier reading);
  [experiments/texture_import_tests.md](../experiments/texture_import_tests.md)
  TEX-T16/TEX-T37.
