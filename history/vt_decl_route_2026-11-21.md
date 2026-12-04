# VT decl route: `.vmtr` parse, `mtrCheck`, `material+0x120`, `virtualmapping` order

Date: 2026-11-21. Build: `EvilWithin.exe` sha256 `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`,
39,395,328 B. Static (Ghidra 12.1.4) + shipped data only. No game run, no Frida.
All addresses are VAs (image base `0x140000000`). `O` = observed, `I` = inferred.

## Summary / chain (updated)

```
idMaterial decl: virtualmapping, usevirtualmapping, landdefinitionfile, buildgameissharedvmtr
  -> parsed into the material render-param block at material+0xa0
  -> bind FUN_1401cc530 (idMaterial vtable slot 17, 0x1415891b0)
       class index material+0x110  (1 shared, 2 land/map, 3 fallback; 2 vs 3 inferred)
       FUN_1402cd340: table = *(VT + class*0x438 + 0x208)
                      record = FUN_1402cd090(table, material)   [name hash + exact name]
       material+0x220 = .vmtr record
       record+0x48..0x58 = .vmtr x,y,w,h,flags
       record+0x68..0x74 = (w,h,x,y) / 245760
       param block +0xa0:
           virtualMapping (handle 0x5c0)       <- record+0x68..0x74     [.vmtr wins]
           virtualPageFileName (handle 0x5c8)  <- material+0x120, or "_vmtr" if no record
  -> FUN_1402db780 (preload path only) reads material+0x120 + material+0x128,
     matches a page-source name at pageSource+0x188, builds virtualtextures/<name>.pages
```

**Chain change vs the 2026-11-20 note:** `material+0x120` is not the live rect/UV source.
The live rect comes from the `.vmtr` record at `material+0x220`; `+0x120` is the
page-file-name cache used by the page-preload path, and only `FUN_1401cbab0` stamps it.

---

## Task 1: does the shipped runtime check `mtrCheck`?

**Answer: no.** `FUN_1402ccc70` parses `mtrCheck` into `.vmtr` record `+0x28`, and no
runtime consumer reads record `+0x28`. The `.vmtr` parse path itself **is** reachable in the
shipped runtime; the field is a build/cook artifact. Stop working on the hash.

Practical consequence: moving or adding a rect in a shipped `.vmtr` does **not** require
recomputing `mtrCheck` for the runtime. The binder keys on the material name (rolling hash
+ exact `strcmp`) and then reads the rect fields; `mtrCheck` is never consulted.

### Evidence

Parser: `FUN_1402ccc70` (VA `0x1402CCC70`), called from the VT init `FUN_1402d4c00`
(`0x1402D4C00`) and the map page load `FUN_140087220` (`0x140087220`).

```
0x1402ccd??  open path in table+8; read version
0x1402cce54  MOV [RBX+0x48], EAX   ; x
0x1402cce60  MOV [RBX+0x4c], EAX   ; y
0x1402cce6c  MOV [RBX+0x50], EAX   ; w
0x1402cce78  MOV [RBX+0x54], EAX   ; h
0x1402cce84  MOV [RBX+0x58], EAX   ; flags
0x1402cce90  MOV [RBX+0x2c], EAX   ; timeStamp  (6th number)
0x1402cce9c  MOV [RBX+0x28], EAX   ; mtrCheck   (7th number)   <-- stored, never read
0x1402ccec0  CALL 0x1402ccfb0       ; normalize rect + refresh material list
0x1402ccecf  CALL 0x1400f8670       ; append record to table+0x130
0x1402ccf0e  CALL 0x14004e3b0       ; insert rolling name hash into table+0x148
```

Record layout (allocated 0x80 at `0x1402ccdf4`, init `0x1402cce01..0x1402cce40`):

| offset | type | field |
|---:|---|---|
| `+0x00` | idStr | name (`+0x08` = char* data; inline buffer at `+0x14`) |
| `+0x28` | i32 | `mtrCheck` |
| `+0x2c` | i32 | `timeStamp` |
| `+0x30` | ptr | materials array |
| `+0x38` | i32 | material count |
| `+0x40` | i32 | `0x60000` |
| `+0x48..0x58` | 5 x i32 | x, y, w, h, flags |
| `+0x68..0x74` | 4 x f32 | `w/atlas, h/atlas, x/atlas, y/atlas` |

The atlas divisor is set in the page source by `FUN_1402ce230`:

```
0x1402ced76  MOV EDX, R13D        ; pageTableDim
0x1402ced79  SHL EDX, CL          ; << (mips-1)
0x1402ced9e  IMUL EDX, EDX, 0x78  ; * 120
0x1402ceda1  MOV [RSI+0x2d0], EDX ; page source atlas extent
0x1402cedb2  MOV EAX, [RSI+0x14]  ; pageTableDim (2048)
```

For the shipped 12-mip page tables: `2048 * 120 = 245760` (identical at `0x1402cef51`).

Every runtime consumer of the record was checked for `+0x28` reads:

| consumer | role | reads `+0x28`? |
|---|---|---|
| `FUN_1402ccc70` | parser | writes only (`0x1402cce9c`) |
| `FUN_1402ccfb0` | rect normalize + material-list refresh | no |
| `FUN_1402cd090` | material -> record binder (name hash + strcmp) | no |
| `FUN_1402cc970` | table clear | no |
| `FUN_1401cb690` / `FUN_1401cb9b0` | material width/height (record `+0x50`/`+0x54`) | no |
| `FUN_1401d18c0` | push record `+0x68..0x74` to params | no |
| `FUN_1401caa00` | idMaterial destructor (unlink from record `+0x30`) | no |

No `+0x28` read appears in any of them; the only `+0x28` instructions found were stack
locals or other structs. A build-only writer/checker was not searched (out of scope); it
does not affect the shipped runtime.

### Reachability gates

- `FUN_1402d4c00` parses the shared `.vmtr` when
  `(production < 3 || vt_allowDevelopmentPages || vt_loadDevlopmentVMTRPages) && DAT_1489f0ad8 == 0`.
- `FUN_140087220` parses the map `.vmtr` when `vt_loadDevlopmentVMTRPages != 0`.
- `DAT_149c9ee40` = `idLib::productionMode` (`0x149C9EE40`): retail is **3**
  (`FUN_140086060` writes 4 then 3; `engine/console.md`).
- `DAT_148ece548` = `vt_allowDevelopmentPages` (default 0).
- `DAT_148ece5e8` = `vt_loadDevlopmentVMTRPages` (**default 1**).
- Therefore the parse/bind path is **reachable in retail**, despite the "Development"
  name, because `vt_loadDevlopmentVMTRPages` defaults to 1.
- `DAT_1489F0AD8` is a not-yet-identified gate (`TEX-OI-19`). Even if it blocks the
  shared-`common_vmtr` parse in `FUN_1402d4c00`, the per-map parse in `FUN_140087220`
  (`0x140087404`) is gated only by `vt_loadDevlopmentVMTRPages` (default 1), so the
  `.vmtr` parse path is still reachable. It does not affect the `mtrCheck` conclusion.

**Checkpoint 1 - mtrCheck:** stored at record `+0x28`, zero readers in the runtime
consumers; runtime parses the `.vmtr` normally. Hash work stopped.

---

## Task 2: find the other `material+0x120` writer

**Answer: there is no other writer.** The only writes are the clear (`0`) and the preload
stamper (`FUN_1401cbab0`). The bind path only **reads** `+0x120`; it tolerates null because
`SetString` interns null to `""`. The "non-preload materials would otherwise get an empty
name and fail" premise does not hold: they get their rect from `+0x220`, and the only
caller path that reaches `FUN_1402db780` (the preload/spec list) returns early at the
`+0x120 == 0` gate; the `.pages` file is opened per class at level load.

### 2a. `FUN_1401d1550` in full - no block copy

`FUN_1401d1550(paramBlock, classRecord)` (`0x1401D1550`) does **not** copy a range of the
class record into the material and does not touch `+0x120`. It writes render params only:

```c
FUN_1402cdbd0(classRecord, local_18);                 // 4 floats
FUN_14024b3a0(paramBlock, singleton[0xea0], &local_18); // virtualTextureFeedbackFloat
FUN_14024b2c0(paramBlock, singleton[0xea8], classRecord+0x3b0);
FUN_14024b2c0(paramBlock, singleton[0xeb0], *(classRecord+0x3a0)+0xd0);
FUN_14024b2c0(paramBlock, singleton[0xec0], *(classRecord+0x3a0)+0xb0);
... 0xec8/0xed0/0xed8/0xee0/0xee8 ...
```

Source offsets: `classRecord+0x3b0`, `*(classRecord+0x3a0)+0xb0/0xb8/0xc0/0xd0`;
destination: the render-param block passed in `param_1` (the material's `+0xa0` block in
the bind path). No memcpy, no `rep movs`, no `+0x100..+0x128` range copy.

### 2b. Call order in `FUN_1401cc530`

Inside the bound branch (`material+0x220 != 0`), the order is:

1. `SetVec4(paramBlock, virtualMapping (0x5c0), record+0x68..0x74)` - `0x1401cfaba`
2. `SetString(paramBlock, virtualPageFileName (0x5c8), material+0x120)` - `0x1401cfb0d`
3. `material+0x240 = 4` - `0x1401cfba7`
4. later, at the tail, `FUN_1401d1550(paramBlock, classRecord)` -
   `0x1401d...` in the same function (class defaults)

So `FUN_1401d1550` runs **after** the `SetString` and cannot be the missing writer.

### 2c. Indirect / LEA / copy search

Full `.text` scan (`0x140001000..0x141470000`), masked patterns for qword/dword stores,
LEA with displacement `+0x120`, and SIB forms:

| pattern | total hits | hits inside `0x1401b0000..0x140240000` |
|---|---:|---|
| `48 89 ?? 20 01 00 00` (qword store) | 167 | `0x1401bcb1d` (singleton), `0x1401cbb33` (preload), `0x1401f82bd`, `0x140226ae6`, `0x1402390fe`, `0x14024000e` |
| `89 ?? 20 01 00 00` (dword/qword store) | 322 | above + `0x1401cb342` (clear), `0x1401ee300`, `0x140227567` |
| `8D ?? 20 01 00 00` (LEA) | 310 | `0x1401c02b6` (singleton render-param), `0x14020f8f7`, `0x1402102fd` (other classes) |

The non-idMaterial hits are constructors of other classes:
`wsRenderToolsGPUProfiler` (`FUN_140226a30`), `FUN_140239080`, `FUN_14023ffd0`, and a
bulk copy `FUN_140227460`. None of them uses the idMaterial fields (`+0x220`, `+0x110`,
`+0x128`) and none is reachable with an idMaterial pointer.

An LEA scan of `+0x100`, `+0x108`, `+0x110`, `+0x118`, `+0x120`, `+0x128` in the
idMaterial cluster found no idMaterial method that derives a pointer into that range; the
only relevant hit is the render-system singleton initializer `FUN_1401beaf0` (a different
object). A store through `material+0xa0 + 0x80` cannot alias `+0x120`: the `+0xa0`
render-param block is 0x38 bytes and the next block starts at `+0xd8` (ctor
`FUN_1401ca870`; clear `FUN_1401cb200`).

No copy constructor exists for idMaterial:
- factory `FUN_1403a7f70` allocates `0x278` bytes and calls the constructor
  `FUN_1401ca870`; no copy;
- destructor `FUN_1401caa00` unlinks the material from the record list and calls the clear
  `FUN_1401cb200` (which writes `+0x120 = 0`);
- reset path `FUN_1401cb3e0` also calls the clear.

The only direct writes to idMaterial `+0x120` are therefore:

| address | instruction | source |
|---|---|---|
| `0x1401cb342` | `MOV qword ptr [RBX+0x120], R14` | `0` (clear, called by ctor/destructor/reset) |
| `0x1401cbb33` | `MOV qword ptr [RAX+0x120], RCX` | `*(void**)0x148ecfcf0` (= `*(VT+0x7c0)` = class record[1]+0x188 name), preload stamp |

### 2d. What `FUN_1402db780` reads

`FUN_1402db780` (`0x1402DB780`) reads `material+0x120` **directly**, not `+0x220`:

```c
pcVar4 = *(char **)(param_2 + 0x120);
if (pcVar4 == NULL || *pcVar4 == '\0') return 0;
iVar3  = *(int *)(param_2 + 0x128);
...
if (pageSource+0x3a0 != 0 && FUN_1402cdc80(pageSource) == iVar3) return pageSource;
...
sprintf(local_128, "%s/%s.pages", DAT_148edda48, pcVar4);   // (or _v%03d.pages)
```

So `+0x120` is the page-file name used by the **preload** lookup. It is not the rect.

### 2e. Why a normal bound material needs no `+0x120`

- `FUN_1401cc530` resolves the material's `.vmtr` record via `+0x220` and writes the rect
  into the `virtualMapping` param; no name needed.
- It writes `virtualPageFileName` from `+0x120` only as a renderer hint; if `+0x120` is
  null, `SetString` (`0x14024B570`) interns null through `0x140D662C0`, which returns `""`
  for null/empty (`0x140d662c6 TEST RDX,RDX; JZ -> returns ""`). No crash, no failed open.
- The `"Couldn't open page file"` error lives in `FUN_1402db780`, which is only called from
  `FUN_1401cbab0` (preload stamper) and `FUN_1401d14e0` (page-preload list / spec complete).
  Both either stamp `+0x120` first or return early when it is null.
- The actual `.pages` open is at level init: `FUN_1402d4c00` (shared `common_vmtr`) and
  `FUN_140087220` (map `<chapter>_vmtr`), not per material.

**Checkpoint 2 - `+0x120`:** no second writer; premise resolved by structure, not by a
missing writer. `+0x120` is a preload/page-file-name cache only. Runtime confirmation is
optional (`TEX-OI-21`).

---

## Task 3: settle the `virtualmapping` component order

**Answer: `(w, h, x, y) / 245760`.** The static reading and the shipped-data join agree.

### Static proof (FUN_1402ccfb0, `0x1402CCFB0`)

```c
record[0x68/4] = (float)record->w / (float)atlas;   // 0x1402ccff0..0x1402cd00x
record[0x6c/4] = (float)record->h / (float)atlas;
record[0x70/4] = (float)record->x / (float)atlas;
record[0x74/4] = (float)record->y / (float)atlas;
atlas = *(int *)(*(table + 0x128) + 0x2d0);          // set by FUN_1402ce230
```

`FUN_1402ce230` sets `pageSource+0x2d0 = (1 << (mips-1)) * 120` (`0x1402ceda1`,
`0x1402cef51`), i.e. `pageTableDim * 120 = 2048 * 120 = 245760` for the shipped 12-mip
page tables.

### Data join

Script: `scripts/tex_vmtr_order_join.py`. Outputs:
`dump/tex_vmtr_order_join.csv`, `dump/tex_vmtr_order_summary.md`.

- 3,010 unique decl names with `usevirtualmapping 1` + a `virtualmapping` vector from
  14 chapter dumps (9,391 name/pair records; **1,460 names have more than one distinct
  vector** across the dumps).
  Count note: the 15,636 keyword occurrences quoted in the prompt come from all 26
  `materials_raw.json` files (14 chapter dumps + 12 `chapters_test`/`gltf_inputs`/
  `pkg_entities` dumps). `chapters/*/` alone has the 9,391 name/pair records above.
- 27 `.vmtr` files; 10,182 material/level joins (10,009 decisive, i.e. not `w==h` and `x==y`).
- 2,942 names have at least one `.vmtr` entry; 2,214 match at least one level; 728 match
  none; 68 have no `.vmtr` entry in any level.

| order | all joins | decisive joins |
|---|---:|---:|
| `whxy` = (w,h,x,y) | 2,240 | **2,187** |
| `hwyx` = (h,w,y,x) | 57 | 4 |
| `xywh` = (x,y,w,h) | 0 | 0 |
| `yxhw` = (y,x,h,w) | 0 | 0 |

Divisor `245760` residual failures among matched joins: **0**. The 4 `hwyx` decisive
matches are near-symmetric rects that also satisfy `whxy` within tolerance; `xywh`/`yxhw`
never match.

- Same-chapter joins (decl dumped from chapter X vs X's own `.vmtr`): **1,638 / 2,209**
  match.
- 1,735 names match some levels but not others; the full list is in the CSV column set
  (`matched_orders`, `best_order`, `level`). The first examples in the summary are
  `materials/alphafence/alphafence_ng` (hits Reunion, misses 19 levels) and
  `materials/atlas/kk_stem_atlas` (hits dlc2_chapter3 and the_craftsmans_tools).
- Worked example `ut_tire_00_ng`: decl `(0.00390625, 0.001953125, 0.234375, 0.056640625)`;
  matches `Remnants_vmtr` at (57600,13920,960,480) exactly; does **not** match
  `an_emergency_call_vmtr` (0,0,960,480). This is the stale-build case, not an order failure.

**Interpretation:** the decl vector is a build-time snapshot; the per-level `.vmtr` is the
authoritative placement. The order is settled by both the static write order and the
decisive data counts.

---

## Task 4: which source wins at runtime

**Answer: the `.vmtr` rect wins.** Proven statically, not inferred.

`FUN_1401cc530` sets `lVar16 = material+0xa0` (`0x1401cc85d`), then in the bound branch:

```
0x1401cfa84..0x1401cfaa7  load record+0x68/0x6c/0x70/0x74 (w,h,x,y normalized)
0x1401cfab0               MOV RDX, [singleton+0x5c0]   ; virtualMapping handle
0x1401cfaba               CALL 0x14024b3a0            ; SetVec4(material+0xa0, virtualMapping, record rect)
0x1401cfafc               MOV R8, [material+0x120]    ; name
0x1401cfb03               MOV RDX, [singleton+0x5c8]  ; virtualPageFileName handle
0x1401cfb0d               CALL 0x14024b570            ; SetString
```

No-record branch (`material+0x220 == 0`):

```
0x1401cfb77..0x1401cfb85  SetVec4(material+0xa0, virtualMapping, {1,1,1,1})
0x1401cfb91               R8 = "_vmtr"
0x1401cfba2               SetString(material+0xa0, virtualPageFileName, "_vmtr")
```

The decl parse may have put its own `virtualMapping` value into the same param block, but
the bind path overwrites it with the `.vmtr` record's normalized rect. The renderer's
`virtualMapping` param is therefore the `.vmtr` value.

Worked example `ut_tire_00_ng` in `an_emergency_call`:
- `.vmtr`: `(0, 0, 960, 480)` -> record `+0x68..0x74 = (0.00390625, 0.001953125, 0, 0)`.
- decl: `(0.00390625, 0.001953125, 0.234375, 0.056640625)` -> `(57600,13920)`, which is
  the `Remnants_vmtr` rect.
- Runtime writes the `.vmtr` `(0,0)` vector into the `virtualMapping` param, so
  `an_emergency_call` samples `(0,0)`, not `(57600,13920)`.

Minimal in-game check if the static proof is doubted (not run):
- Chapter `an_emergency_call`; object using `models/envobjects/ut_model/ut_tire_00_ng`
  (tire prop). Edit pages inside `(0,0,960,480)` with the B7 repack. If the tire changes,
  the `.vmtr` rect wins (expected). Editing `(57600,13920)` should not change it in this
  chapter (that is the `Remnants` placement).

---

## Registry updates

- `registries/_parts/tex__exe_addresses.csv`: 15 rows added
  (`0x1402CCC70`, `0x1402CCFB0`, `0x1402CD090`, `0x1402CD340`, `0x1401D1550`,
  `0x14024B570`, `0x140D662C0`, `0x1401CBB33`, `0x1401CB342`, `0x1402CEDA1`,
  `0x148ECE548`, `0x148ECE5E8`, `0x149C9EE40`, `0x1489F0AD8`, `0x1402D4C00`);
  the existing `0x140087220` row gained the page-load/.vmtr role note.
- `registries/_parts/tex__open_items.csv`: `TEX-OI-18` (mtrCheck closed),
  `TEX-OI-19` (DAT_1489F0AD8 open), `TEX-OI-20` (order/staleness closed),
  `TEX-OI-21` (`+0x120` runtime confirmation low), `TEX-OI-22` (mtrCheck level variance low).
- `formats/virtual_textures.md`: summary chain line updated.
- New files: `scripts/tex_vmtr_order_join.py`, `scripts/apply_vt_decl_route_2026_11_21.py`,
  `dump/tex_vmtr_order_join.csv`, `dump/tex_vmtr_order_summary.md`.

## Frida plan (proposed only, not run)

Hook `FUN_1401cc530` (`0x1401CC530`) and `FUN_1401cbab0` (`0x1401CBAB0`). For each call log:

| field | expression |
|---|---|
| material decl name | `readPtr(material + 8)` as char* (idDecl name) |
| `+0x110` | `readInt(material + 0x110)` (class index) |
| `+0x114` | `readByte(material + 0x114)` (shared flag) |
| `+0x120` | `readPtr(material + 0x120)` and the string if non-null |
| `+0x128` | `readInt(material + 0x128)` (version) |
| `+0x220` | `readPtr(material + 0x220)` (`.vmtr` record) |

Expected: preload materials (`FUN_1401cbab0`) have `+0x120` = class[1] name (non-null);
non-preload bound materials have `+0x120` null/empty; `+0x220` is non-null for both.
This only confirms `TEX-OI-21`; it is not needed for the static conclusions.

## Open items / priority

1. `TEX-OI-19` (med): identify `DAT_1489F0AD8` (6 reads; gates `.vmtr` parse and class
   defaults). Not blocking the current conclusions.
2. `TEX-OI-21` (low): confirm `+0x120` null for non-preload bound materials with the Frida
   log above.
3. `TEX-OI-22` (low): `mtrCheck` level variance; ignore unless a build tool needs it.
4. `TEX-OI-18`/`TEX-OI-20` closed (no runtime mtrCheck read; order `(w,h,x,y)/245760`).

> Location note (2026-11-22): the four files listed above were written to the KB root by mistake and moved to `<COMMAND_CONSOLE>\dump\texture_import\vt_decl_route_2026-11-21\`.
