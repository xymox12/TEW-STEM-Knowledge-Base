# Why `usevirtualmapping 0` hangs the map load

> **Superseded by the B8c re-test (2026-11-20).** The non-virtual route was not
> proven to hang by the material. Every B1-B8f test used the old `Z_FINISH`
> package streams; the shipped streams use `Z_SYNC_FLUSH`, and the background
> loader reuses one inflate state. The `183 -> 184` stall matched that. B8c
> (same edits, fixed streams) **loads in game** in ch4, ch5 and a ch6 autosave.
> The magenta probe then showed that the decl's map names do **not** drive the
> rendered texture: the material stays atlas-backed (`docs/magenta_probe.md`).
> The non-virtual route is load-only; the analysis below is historical.

Status: offline analysis. Nothing is installed. **B1, B2 and B8 were all tried
and all hang**; all are uninstalled and the 21 packages are back to their
original hashes. B8 redirected the six unshipped maps to shipped textures and
still hung at the same batch, so **`usevirtualmapping 0` is the common factor**,
not the map names. The B2 log (2026-11-19, chapter 5) shows the wait is **inside
the player's background resource load**, before `SpecificationComplete`, not in
`FinishFeedback`. The baseline log is below, every `.vmtr` has been scanned, and
the six clothes map names have been checked against the full package index. This
document explains the wait and the next steps (live diagnostic, then B7).

## 1. Logging: where the 2026-11-11 log came from

**There is no launch option that enables it.** The retail build constructs
`idCommonLocal`'s `idLogFileWriter` (`EvilWithin.exe+0x2258C68`, vtable
`0x141552188`) but never links it into the print-listener list:

* `RegisterPrintListener` is `0x140D47F00`; a direct-call scan finds exactly one
  caller, `idConsoleLocal::Init` at `0x140065C6D`, which registers only the
  console sink;
* `logFile` (default 1), `logFile_SystemRunning` (default 1) and
  `logFileName` (`qconsole.log`) are therefore inert;
* `+set logFile 2`, `-log`, `con_logfile` and `conDump` do nothing. `conDump`
  is one of the 296 commands removed from shipping retail.

The 2026-11-11 log was produced by the runtime tool
`Command_console\ew_layer_log.py` in the install. It does three things:
links the existing writer into the listener list, sets `logFile = 2` (write and
flush every line), and sets `g_debugLayers = 1`.

### Exact next-run sequence

1. Start the game and stop at the **main menu** (do not load the save yet).
2. From a normal command prompt:

```powershell
cd /d <GAME_ROOT>
python Command_console\ew_layer_log.py
```

   The output must say `linked  ... True` and `logFile  2`. `--check` only
   reads; `--undo` unlinks it.
3. Type anything in the in-game console (or just load the save). The first
   level-1 print creates the file.
4. Load the save. If it hangs, wait about a minute; the writer flushes every
   line, so the tail is already on disk.
5. Read:

```text
%USERPROFILE%\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log
```

The writer resolves to the **Saved Games base**, not `<install>\base`. On a
clean exit it is renamed to `...\Saved Games\...\logs\qconsole.log`; after a
hang it stays in `base\qconsole.log`.

The first line of the 2026-11-11 file is
`log file 'qconsole.log' opened on Wed Nov 11 11:07:51 2026`, and the
`]nextmap root/chapter/losing_grip_on_ourselves ...` echo follows. That is the
signature of the script being run at the menu and the jump typed afterwards,
not of a launch option.

**Diagnostic value for the hang:** the log will stop at the last print before
the wait. The two candidates are
`idVirtualTexturePreloader::BeginPreloading(): signaling background thread to start`
and `%3i pages locked in %s`. If it stops after the `pages locked` line and
never reaches `0.0 seconds for FinishFeedback()`, section 2 is confirmed.

## 2. What the map load waits on

### 2.1 The call graph

`FUN_140084170` (map load) runs:

```text
FUN_1402cfc60   idVirtualTexturePreloader::BeginPreloading
FUN_1402cf530       submit job type 1 (PRELOAD_ALL)
idGameLocal::Init   spawn entities, parse the decl, create materials
FUN_1402cfcd0   idVirtualTexturePreloader::EndPreloading
FUN_1402d0820       set stop flag, wait for the worker, clear jobs
FUN_1402cfd80   AddPreloadMaterials (an_emergency_call / title lists)
FUN_1402cfd10   poll the job-complete flag, Sleep(100) while false
```

The material itself is committed during
`FUN_1402a4a50` (`idRenderWorldLocal::SpecificationComplete`):

```text
---------- idRenderWorldLocal::SpecificationComplete ----------
  for each render entity / material:
      FUN_1401d14e0(material)          bind the virtual texture
  FUN_1402d7f00(...)
  FUN_1402d6730(renderWorld, ...)      lock pages, then FinishFeedback
```

`FUN_1402d6730` is the function that prints `%3i pages locked in %s` and then
calls:

```c
FUN_1402d38f0(param_1, 1, 0);          /* FinishFeedback(vt, all, timeout=0) */
```

`resource_virtualTexturePreload` is **not** a user switch. Its cvar object is
`DAT_1428cd210` (registered by `FUN_14143E4C0`, default 1); the only code
references are writers: `FUN_140347820` and `FUN_140987DA0` set it to 1,
`FUN_140988600` sets it to 0. Those are the `Cvar ... modified` lines in the
log. It tracks the preload phase and is rewritten on every load; it does not
gate `FinishFeedback`.

### 2.2 The wait is unbounded

`FUN_1402d38f0` (`FinishFeedback`) is a poll loop:

```c
do {
    if (cancel_flag_at_+0xc954) { "VTS: CANCEL TO TERMINATE!"; break; }
    if (param_3 > 0 && elapsed > param_3 seconds) {
        "FinishFeedback: Terminated due to maximum time allowed."; break;
    }
    if (FUN_1402d9240(vt, page_file, &n, 0, param_2) != 0) break;
    FUN_1402d8bd0(vt, page_file);
    Sleep(16);
} while (true);
```

At `SpecificationComplete` the timeout argument is **0**, so the only escapes
are the cancel flag and a completed poll. The
`com_spFinishFeedbackMaxTimeInSeconds` cvar (default 5) is used by a **different**
call, `FUN_14004bda0`:

```c
FUN_1402d38f0(&DAT_148ecf530, 0, cvar("com_spFinishFeedbackMaxTimeInSeconds"));
```

That is the bounded `0.2 seconds for FinishFeedback()` line seen after
`EndPreloading` in a normal log, not the map-load wait.

The poll returns 0 when a requested page is past the resident part of the page
file:

```c
if (pageFile->resident + 0x100000 <= pageOffset + 0x10) {
    ...; result = 0; break;
}
```

`FinishFeedback` then updates the page table (`FUN_1402d8bd0`), sleeps 16 ms,
and asks again. It never fails fast; it waits for the page to become resident.

### 2.3 Why the material is still virtual after `usevirtualmapping 0`

`useVirtualMapping` is a **render parameter**, not the C++ VT switch. The
material parser `FUN_1401beaf0` registers the decl keys as render params:

| decl key | render-param slot | default |
|---|---|---|
| `virtualmapping` | `param_1 + 0xb8` | `{ Vec 0 }` |
| `virtualpagefilename` | `param_1 + 0xb9` | `{ String }` |
| `virtualtexturefeedbackfloat` | `param_1 + 0x1d4` | `{ Vec 0 }` |
| `pagetablemap` | `param_1 + 0x1d5` | `_vmtrPageTable` |
| `physicalmappingsmap` | `param_1 + 0x1d6` | `_physicalMappingsMap` |
| `vmtrpagetablemap` | `param_1 + 0x1d7` | `_vmtrPageTable` |
| `physicalpagesmap0..2` | `+0x1d8..0x1da` | `_physicalPagesMapN` |
| `physicalvmtrpagesmap0..2` | `+0x1db..0x1dd` | `_physicalVmtrPagesN` |
| `usevirtualmapping` | `param_1 + 0x1df` | `{ Vec 0 }` |

The bind happens in `FUN_1401d14e0`, called from `SpecificationComplete` for
every render material:

```c
if (material->pageFileString /* +0x120 */ != 0) {
    vt = FUN_1402db780(&VTsystem, material);       /* VirtualTextureForMaterial */
    if (vt && vt->pageTable != 0) {
        material->... = vt->...;
        ... bind page table / page file render params ...
        FUN_1401cc2e0(material);
    }
}
```

It does **not** read `useVirtualMapping`. `FUN_1402db780` also gates only on
`material->pageFileString`:

```c
pcVar4 = material->pageFileString;                 /* +0x120 */
if (pcVar4 == 0 || *pcVar4 == '\0') return 0;     /* not virtual */
```

The `.vmtr` loader `FUN_1402ccc70` (called during map load, log:
`Read 1210 vmtrs from ../virtualtextures/Losing_Grip_on_Ourselves_vmtr.vmtr`)
builds the atlas records. For the clothes material the record is in
**`common_vmtr.vmtr`**, not the chapter atlas:

```text
26880 26880 3840 3840 0 0 -694609164 "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"
```

`FUN_1402ccfb0` normalises that rect into the record and `FUN_1401d18c0` copies
it into `material+0x228..0x234`, then sets the page-file/page-table render
params. So the runtime association is **by material name via the atlas**, not
by the decl's VT block.

The shipped decl has `virtualpagefilename ""` and the model material JSON has
`virtualpagefilename ""` too, yet the material is `storage: vt` at
`(26880,26880,3840,3840)` in the export. That contradiction is the proof that
the page-file string is supplied by the `.vmtr` association, not by the decl.
(The exact assignment site of `material+0x120` was not isolated; this is
**inferred** from the shipped data, and the log will show the result.)

### 2.4 The earlier hypothesis: the `FinishFeedback` wait (B1, chapter 6)

**This section was written before the B2 log existed. The B2 log puts the wait
much earlier, in the player background batch (section 2.6), so this is no longer
the first suspect for the chapter-5 hang. It is kept because B1's chapter-6 run
may still have ended here, and it is the right analysis if the load ever reaches
`SpecificationComplete`.**

With `usevirtualmapping 0`:

1. the shader stops sampling the page-table image, so it stops writing the VT
   feedback that advances page states;
2. `SpecificationComplete` still calls `FUN_1401d14e0`, still binds
   `common_vmtr` and still copies the atlas rect;
3. `FUN_1402d6730` still locks a page in `common_vmtr.pages`;
4. `FinishFeedback` waits for feedback that the non-VT shader never produces,
   with a 0 timeout, polling every 16 ms.

That matches the report: loading screen, disk 0, one thread at about one core,
and no crash. Unpatched, the shader writes feedback and the same page retires
immediately; the normal log shows `1 pages locked` then
`0.0 seconds for FinishFeedback()`.

Confidence: **high** for the call graph, the 0 timeout and the name-based bind;
**medium** for the exact poll condition that never retires (the feedback state
is runtime-only). The log from section 1 will confirm it.

### 2.5 Baseline log, 2026-11-19 (unpatched, chapter 5)

The attached log is healthy and is the reference signature:

```text
log file 'qconsole.log' opened on Thu Nov 19 10:50:14 2026
OpenCachedPagesFile: ..\virtualtextures\Inner_Recesses_vmtr.pages
Read 1324 vmtrs from ../virtualtextures/Inner_Recesses_vmtr.vmtr
idVirtualTexturePreloader::BeginPreloading(): signaling background thread to start
--------- Initializing Game ----------
mapName: root/chapter/Inner_Recesses
...
---------- idRenderWorldLocal::SpecificationComplete ----------
  1 pages locked in ..\virtualtextures\Inner_Recesses_vmtr.pages
 0.0 seconds for FinishFeedback()
 0.0 seconds to load and lock 0 pages
 4.4 total seconds for map load
idVirtualTexturePreloader::EndPreloading(): signaling background thread to stop
4.6 seconds to load root/chapter/Inner_Recesses
 0.2 seconds for FinishFeedback()
map loaded without GL_OUT_OF_MEMORY
```

* logger: working; the writer opened and the engine lines are present;
* 889 lines, no `Missing decl`, `couldn't read production file`, magic or
  VTS-cancel errors;
* normal VT: one page locked in the **chapter** atlas, feedback completes in
  0.0 s, map load 4.4 s, EndPreloading, post-feedback 0.2 s;
* the chapter is `Inner_Recesses`, so the clothes material's `common_vmtr`
  atlas is not in the chapter-atlas lock line. The patched log will show which
  page file (if any) the wait is actually on.

This is exactly the shape the B2 run is compared against. It got much further
than B2 ever did: the B2 log stops before `SpecificationComplete`, so the
chapter-5 wait is not the `FinishFeedback` poll.

### 2.6 The B2 run: the wait is in the player background batch

The B2 log (`qconsole.log`, opened `Thu Nov 19 11:18:59 2026`, 379 lines) is a
chapter-5 load with the tinted loose textures installed and `usevirtualmapping
0` + `virtualpagefilename "none"` on all 21 packages. It ends:

```text
SetupPlayer: 0
Unknown resource type 'wp0800.bmn'
...
Unknown resource type 'wp1600.bmn'
--------- BeginBackgroundLoads() -------- package[Inner_Recesses], numFiles[2931]
```

and the file stops there. There is no `EndBackgroundLoads()`, no
`SpecificationComplete`, no `FinishFeedback`, no `Couldn't open page file
'.../none.pages'` and no `Loose file missing from package`. Ten seconds elapsed
between the file opening and the last write; the tail is flushed, so the batch
really is still open.

The baseline was the same save and the same chapter. Its post-`SetupPlayer`
batch ended normally (`EndBackgroundLoads()` with the full `<n>/<n>` count and
the `Read`/`Decompress`/`Total` block) and the load reached
`SpecificationComplete` at 4.4 s. The baseline file at the Saved Games path was
overwritten by this run, so the exact baseline count and End line are not quoted
here; the earlier copy showed the batch completing, which is the part that
matters.

**What prints Begin and End.** `FUN_14008a7a0` prints
`--------- BeginBackgroundLoads() ...` and resets the per-batch counters.
`FUN_14008aa60` prints `--------- EndBackgroundLoads() ... [done/total]` and
releases the staging memory. `End` is only reached when the resource state
machine has retired every file in the batch, so a stop at `Begin` means the
batch never completed, not that the log line was lost.

**What opens files during the batch.** `FUN_14008a9a0` installs
`idBackgroundLoader::GetFile` (`FUN_14008ade0`, via the small thunk at
`LAB_14008a790`) as the file-open override for the duration of each resource
load, and `FUN_14008ad90` restores the previous override afterwards. That
override is **not** a general loose-file opener:

* it requires an active batch (`GetFile called ouside a background load` is a
  fatal if there is none);
* it only searches the **current resource's slice** of the batch file table,
  starting at the shared seek index and ending at `seek + current resource file
  count`;
* a name found at an index the decompressor has not reached yet is waited for
  with `Sleep(10)`, incrementing the foreground-sleep counter, until the
  decompressor catches up;
* a name outside the slice returns 0. `idFileSystemLocal::OpenFileRead`
  (`FUN_140d53dc0`) then falls through to the normal package search and the
  loose-file path (`FUN_140d54240`), which opens
  `<install>/base/generated/textures/...` without waiting.

So a loose file *can* be opened from the loader thread - through the fallback,
not through the background override. The override itself only knows the batch.

**The six map names are not in the batch or in any package.** The full index
(`dump\texture_import\index\names.json.gz`, 125,261 names from all 29 packages)
contains **none** of:

```text
characters/pl/pl0000/model/texture/pl0000_Clothes_C_NG
characters/pl/pl0000/model/texture/pl0000_Clothes_N_NG
characters/pl/pl0000/model/texture/pl0000_Clothes_S_NG
characters/pl/pl0000/model/texture/pl0000_Clothes_P_ng
characters/pl/pl0000/model/texture/pl00_Clothes_N2
characters/pl/pl0000/model/texture/pl00_Clothes_N3
```

The only copies are the six loose `.bimage` files under
`base\generated\textures\characters\pl\pl0000\model\texture\`. The image path
builder `FUN_14022c3c0` produces exactly
`generated/textures/<name>.bimage`, and `FUN_1401c6f20` opens that path.

**Where the six names are consumed.** The material render parameter table maps
`diffusemap`, `bumpmap`, `specularmap`, `powermap`, `diffusemap2` and
`bumpmap2` to image parms. When the material is non-virtual, the image manager
finds/allocates each map as an `idImage` resource:
`FUN_1402375d0` fills the image options and calls
`FUN_140081060(&DAT_14294cc60, name, ...)`. `FUN_140081060`
(`idResourceList::LoadResource`) creates or reuses the resource, pushes it to
the pending list when background loading is active, and then waits in a
`Sleep(1)` loop until the resource state is 6 (loaded) or 7 (failed). That wait
has no timeout.

The material decl itself is one of the 2,931 files in the player batch. Its
load runs with the background override installed. In B2 the six map images were
new resources that were not in the batch, so their load had to be serviced while
the batch was waiting for the decl - that was the working hypothesis for B2.

**B8 refuted the six-name part.** B8 points all six map parms at shipped
textures (four already used by this decl, two head maps) and the load still hung
at the same `BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]`.
So the trigger is not the unshipped names and not a missing package entry. The
common factor in B1, B2 and B8 is **`usevirtualmapping 0`**: the non-virtual
image path or the non-VT material/shader finish stalls inside the player batch.

The B8 live diagnostic narrows it further: comparing the failed-resource lists,
**only one resource is new** in B8 - the image
`characters/pl/pl0000/model/texture/pl0000_clothes_i_ng`, which is the
**materialmap** (1024x1024, BC3, 1 mip) reused as `diffusemap`. It loads as the
materialmap in the baseline; the diffuse request fails. No renderParm or
renderProg is new. This is the concrete suspect.  B8b (BC1 `hand_p_ng` diffuse,
`materialmap` unchanged) is implemented and dry-run/self-tested; see
`docs/b8b.md`.

**The VT bind is not in this batch.** The log never opens `common_vmtr.pages`;
it opens only `Inner_Recesses_vmtr.pages`. The clothes atlas is in `common`, so
the chapter-atlas lock line cannot be the thing that is blocking this run. That
is why B1's decl edit changed nothing here: the wait is before the VT feedback
path.

**Why shipped decls do not hit this.** Every shipped non-virtual material in
this build is already in the plain path at spawn. This decl is the unusual case:
a shipped decl is being switched from the VT path to the plain path while the
player resource batch is loading. The live diagnostic in
`scripts/diag_batch.py` is now the way to see which resource/state is stuck;
`docs/nonvirtual_requests.md` lists the requests and the permutation change.

Confidence: **high** that B8 hung and that the six names are not the trigger;
**medium** for the exact blocking call. We have not observed the runtime stack,
which is what the diagnostic is for.

## 3. Variant B and alternatives

No variant is installed. Predictions are offline; each one names the evidence
and the log line that would confirm or reject it.

### B1 - remove the whole VT block (the suggested variant)

Delete these lines from the decl:

```text
virtualmapping	{ ... }
usevirtualmapping	0.000000
virtualpagefilename	""
virtualtexturefeedbackfloat	{ ... }
pagetablemap	_vmtrpagetable
physicalmappingsmap	_physicalvmtrmappings0
vmtrpagetablemap	_vmtrpagetable
physicalpagesmap0	_physicalvmtrpages0
physicalpagesmap1	_physicalvmtrpages1
physicalpagesmap2	_physicalvmtrpages2
physicalvmtrpagesmap0	_physicalvmtrpages0
physicalvmtrpagesmap1	_physicalvmtrpages1
physicalvmtrpagesmap2	_physicalvmtrpages2
```

**Prediction: not sufficient.** The association is by material name in
`common_vmtr.vmtr`; `FUN_1401d14e0` ignores the decl keys. Removing them only
resets the render params to their defaults (which are the same page-table
defaults, and `useVirtualMapping` already defaults to 0). The material is still
bound and the wait remains.

### B2 - point `virtualpagefilename` at a missing page file

Keep the key and make it non-empty (the rest of the VT block may stay or go,
but `virtualpagefilename` must be present):

```text
virtualpagefilename	"none"
usevirtualmapping	0.000000
```

**Prediction: medium.** The shipped value is empty, yet the material is virtual,
so the engine must substitute the atlas name when this key is empty. A
non-empty wrong name should defeat that substitution: `VirtualTextureForMaterial`
tries `../virtualtextures/none.pages`, fails with
`Couldn't open page file '.../none.pages'`, returns 0, and `FUN_1401d14e0` does
not bind. No page lock, no feedback wait. If the `.vmtr` association overwrites
the string regardless, it has no effect.

This is the cheapest next test. The log is decisive: a `Couldn't open page
file` line means it took effect; no such line means the atlas won.

**Result (2026-11-19): rejected.** B2 was installed on all 21 packages and the
chapter-5 save hung at `BeginBackgroundLoads() package[Inner_Recesses],
numFiles[2931]` (section 2.6). It was then uninstalled and all 21 hashes were
restored. The expected `Couldn't open page file '.../none.pages'` line never
appeared, so the decl key did not even reach the VT page-file code before the
batch stalled.

`scripts/patch_packages.py --variant b2` implements the edit for all 21
packages. `self-test --variant b2` passes 6/6 payload variants (byte diff only
inside the two ranges), and the full dry run gives:

| | |
|---|---|
| packages | 21 |
| compressed | 724-728 B (old 796-800) |
| uncompressed | **2409 B** (old 2405) |
| backup | 8.10 GiB |
| installed? | **no** (installed for the test, then uninstalled) |

The 4-byte growth is written in place because the stream still fits the old
slot; both `compSize` and `uncompSize` are updated. The install/uninstall cycle
was exercised on a throwaway copy and restores the original sha256.

### B3 - point `virtualpagefilename` at an unrelated existing atlas

For example `title_vmtr`. **Prediction: medium-low.** The page file opens, but
the material name is not in that atlas; the record lookup is null, so
`FUN_1401d18c0` does nothing. However `FUN_1401d14e0` still binds the page file
and may still lock pages. Riskier than B2, and it wastes a page file.

### B4 - change `materialid`

**Prediction: low.** The atlas record is keyed by name/hash, not by
`materialid`; the ID is the shader page-table material index. Changing it is
more likely to corrupt the page table than to detach the material.

### B5 - atlas edit: rename the `pl00_clothes_c_ng` record

Change the name in `common_vmtr.vmtr` (and its signed name hash) to a name no
decl uses, for example `pl00_clothes_c_nx`. **Prediction: high.** The material
no longer matches an atlas record, so `FUN_1401d14e0` finds no page file/record
and does not bind. Keeping the record count and order leaves
`common_vmtr.pages` valid. This needs a `.vmtr` writer and the same rolling
hash the engine uses (`h = h*0x1f + byte`, 32-bit). It is not a decl edit.

### B6 - model/edit: rename the material itself

Give the decl a new name and update the model's material reference to the same
new name. **Prediction: high**, but it is a decl **and** model/package edit, and
it changes the decl resource path. Only worth it if B5 is unacceptable.

### B7 - keep the material virtual and replace the atlas pages

Do not de-virtualise: write the modded clothes maps into the pages that
`common_vmtr.vmtr` assigns to the clothes rect. The material stays virtual, the
shader keeps writing feedback, the wait never happens, and no unshipped name is
needed. **Prediction: high**, but it needs the VT page writer from stage 1, not
a decl edit.

### B8 - keep `usevirtualmapping 0` but redirect the six maps to shipped textures

This is the **next single test**. It does not try to show the modded clothes; it
isolates whether the hang is caused by the six unshipped names or by the
non-virtual material path itself.

Keep the B2 edits (`usevirtualmapping 0.000000`, `virtualpagefilename "none"`)
and replace the six unshipped names in the decl with six textures that are in
the packages and already used by the player, for example:

```text
diffusemap      characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
bumpmap         characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap     characters/pl/pl0000/model/texture/pl00_clothes_m
powermap        characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2     characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2        characters/pl/pl0000/model/texture/pl0000_head_s_ng
```

All six are in `names.json` for every chapter package. The first four are
already referenced by this decl (`materialmap`, `ssssscattermask`, `spare1map`,
`spare2map`), so their resources should already be in the player batch.

**Prediction: high.** The decl becomes non-virtual, but every map it asks for is
an existing package image. The image manager finds a loaded resource instead of
allocating a new one inside the decl load. The batch should then finish and the
load should reach `SpecificationComplete` in about the baseline 4-6 s.

**Prepared:** `scripts/patch_packages.py --variant b8` implements the B2 edits
plus the six name replacements for all 21 packages. `self-test --variant b8`
passes 6/6 payload variants (byte diff only inside the recorded ranges) and the
full dry run gives:

| | |
|---|---|
| packages | 21 |
| compressed | 707-710 B (old 796-800) |
| uncompressed | **2419 B** (old 2405) |
| backup | 8.10 GiB |
| installed? | **no** |

The text grows by 14 B but the recompressed stream is still ~90 B shorter than
the shipped one, so the in-place slot is enough; both `compSize` and
`uncompSize` are updated. The dry run log is `<work>/patch_b8_dryrun.log`.

**Result (2026-11-19): rejected.** B8 was installed on all 21 packages and the
chapter-5 save hung at the same
`BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]`. The log is
archived as `qconsole_20261119-132106_b8.log`; B8 was uninstalled and the 21
hashes were restored. The six unshipped names are therefore **not** the trigger.

**Next:** run the read-only `scripts/diag_batch.py` while the game is hung to
identify the waiting resource/state, or go to B7 if the goal is only the
modded look. See `docs/nonvirtual_requests.md` and `docs/b7_plan.md`.

**Expected log (positive):**

```text
--------- BeginBackgroundLoads() -------- package[Inner_Recesses], numFiles[2931]
--------- EndBackgroundLoads() ---------- package[Inner_Recesses], numFiles[2931/2931]
Foreground sleep in GetFile() : ...
Read ... Decompress ... Total ...
...
---------- idRenderWorldLocal::SpecificationComplete ----------
  1 pages locked in ..\virtualtextures\Inner_Recesses_vmtr.pages
 0.0 seconds for FinishFeedback()
 ...
 4.x total seconds for map load
map loaded without GL_OUT_OF_MEMORY
```

No `Couldn't open page file '.../none.pages'` and no `Loose file missing from
package` lines are expected: the names are in the packages. The clothes will
render with the substituted maps - wrong look, but it proves the decl took
effect and that the non-virtual path works.

**If it still stops at `Begin`**, the six names are not the trigger; the
non-virtual material path itself is. Then B7 (replace the atlas pages) is the
route, and the decl route is closed for this material.

### 3.6 Every `.vmtr`, and how the lookup works

Scanned all **27** `.vmtr` files in `virtualtextures/` (**20,911** records
total: common, every story chapter, DLC, title and the three modelviewers).

| result | value |
|---|---|
| exact `characters/pl/pl0000/model/texture/pl00_clothes_c_ng` | **only in `common_vmtr.vmtr`** |
| record | `x=26880 y=26880 w=3840 h=3840`, fields 5/6 = 0, field 7 = `-694609164` |
| other records with the same computed name hash | **none** |
| other records with the same rect | **none** |
| other `*_clothes_c_ng` materials | `pl0020`, `pl8100`, `pl9000`, `pl9002`, `pl9004`, `pl0200_yong`, `em5000`, `burn_clothes`, `pl8101_burn`; different names and rects, no alias |
| `virtualmaterial` aliases in the extracted model materials | 96 values, **none** points at `pl00_clothes_c_ng` |

**Lookup:** `FUN_1402ccc70` reads each record's name and computes the engine
rolling hash `h = h*0x1f + byte` (32-bit), then inserts the record into a hash
table at `VTsystem+0x148` with that hash (`FUN_14004e3b0`). The table is
resolved by bucket plus an exact name compare (the same pattern as the package
lookup in `FUN_140084f60`: compute the hash, walk the chain, `strcmp`). The
record's **stored field 7 is not that hash** - for the clothes and three other
records it does not equal the rolling hash, so it is a page/offset field, not
the lookup key. The material-to-page-file match in
`FUN_1402db780` is a separate **string compare** of the page-file name plus a
layout-version check.

Conclusion: the atlas lookup is **both** - computed name hash for the bucket,
exact name string for the match; the stored field 7 is not the key. B5's
rename therefore has to change the **name string** (and may leave field 7
alone), and there are no aliases to update.

## 4. Recommendation and next test

1. The baseline log (2026-11-19, unpatched, `Inner_Recesses`) is captured and
   healthy; it is the comparison point.
2. **B1, B2 and B8 are all rejected.** All hung in the same player background
   batch. B8 replaced the six unshipped names with shipped textures, so the
   names are not the trigger; `usevirtualmapping 0` is the common factor. Do not
   install another decl variant that repeats B8 unchanged.
3. **Next cheap test: B8b.** The B8 diagnostic shows exactly one new failed
   resource: `pl0000_clothes_i_ng` (R8 1024^2, one mip) used as `diffusemap`.
   `patch_packages.py --variant b8b` points `diffusemap` at the BC1 2048^2
   `hand_p_ng` and keeps `materialmap` on `pl0000_clothes_i_ng`; the other five
   B8 targets are unchanged.  All six substitutes are 2D BC1/BC3 with mips;
   five already loaded in B8 in these slots.  Dry run and self-test pass.
   If B8b loads, the non-virtual path is viable; if it still hangs, the failed
   image is a symptom.  See `docs/b8b.md`.
4. **Live diagnostic:** `scripts/diag_batch.py` is read-only and reports the
   stuck batch index/file, the current resource, the failed and in-flight
   resource names/states and the `GetFile` sleep counters.
5. **B7 status.** The clothes rect is **1,366** pages, the slot-1 YCoCg
   mapping is validated (PSNR ~54 dB) and the repack/installer/self-test is
   ready.  The **page-segment encoder is blocked**: stock jxrlib/imagecodecs
   output is rejected or decodes to noise.  The earlier "diffuse exact" result
   was a false positive (it replaced field +0x10, not the diffuse segment).
   See `docs/b7_status.md` and `docs/b7_plan.md` section 5.
6. `docs/nonvirtual_requests.md` lists exactly what the non-virtual path asks
   for and what changes in the render permutation. `docs/texture_reuse.md`
   reports which shipped entries are unique to this material or unused, and what
   an insert-at-position payload replacement can cover.
7. `scripts/check_clothes_log.py` archives every run as
   `<work>\logs\qconsole_<timestamp>_<variant>.log`, so a test cannot overwrite
   the previous baseline.
8. **Update after B8c/B8d/B8e (2026-11-19).**  The B8b result did not remove the
   materialmap: B8c (original `virtualpagefilename ""`) still failed only on
   `pl0000_clothes_i_ng`, the materialmap.  B8d redirected the materialmap to
   the valid BC1 `hand_sss_mask_ng`; both it and the original R8 image failed in
   the materialmap role, and the batch still stopped at the same material.  The
   six ordinary image keys were requested first and succeeded, including
   `hand_p_ng` (batch index 186) and the head maps later than the clothes decl
   (183), so a later batch index alone is not the cause.  B8e set
   `usematerialmap 0`; the failure remained, and `usematerialmap` is not
   present in the analyzed string inventory.  The failure is specific to the
   materialmap request (`FUN_1401d0580`, role bit `0x20`); the abort flag is
   downstream.  B8f removes both the `materialmap` and `usematerialmap` lines.
   See `docs/b8f.md`, `docs/diag_abort.md` and `docs/test_register.md`.

## 5. Addresses used

| symbol / string | address |
|---|---|
| map load | `FUN_140084170` |
| `idVirtualTexturePreloader::BeginPreloading` | `FUN_1402cfc60` |
| `EndPreloading` | `FUN_1402cfcd0` |
| `FinishFeedback` | `FUN_1402d38f0` |
| `SpecificationComplete` | `FUN_1402a4a50` |
| pages locked / lock call | `FUN_1402d6730` |
| feedback poll | `FUN_1402d9240` |
| page-table update | `FUN_1402d8bd0` |
| material VT bind | `FUN_1401d14e0` |
| `VirtualTextureForMaterial` | `FUN_1402db780` |
| material key registration | `FUN_1401beaf0` |
| `.vmtr` load | `FUN_1402ccc70` / `FUN_1402ccfb0` |
| atlas record -> material | `FUN_1401d18c0` |
| bounded feedback call | `FUN_14004bda0` |
| `common_vmtr.vmtr` clothes record | `26880 26880 3840 3840` |
| BeginBackgroundLoads print | `FUN_14008a7a0` |
| EndBackgroundLoads print / release | `FUN_14008aa60` |
| `idBackgroundLoader::GetFile` | `FUN_14008ade0` (thunk `LAB_14008a790`) |
| install / restore the batch file override | `FUN_14008a9a0` / `FUN_14008ad90` |
| `idResourceList::LoadResource` (state wait) | `FUN_140081060` |
| image find / allocate | `FUN_1402375d0` |
| image resource load | `FUN_14022b830` |
| `generated/textures/<name>.bimage` path builder | `FUN_14022c3c0` |
| `idFileSystemLocal::OpenFileRead` | `FUN_140d53dc0` |
| loose-file open path | `FUN_140d54240` |
