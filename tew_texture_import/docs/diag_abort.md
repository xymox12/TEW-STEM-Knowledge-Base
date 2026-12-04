# Loader abort flag and materialmap failure: static analysis

Date: 2026-11-19. Target: retail `EvilWithin.exe`, SHA-256
`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`.
Provider: Ghidra 12.1.4, read-only. No executable was run and no memory was
changed. This analysis explains the B8c/B8d/B8e diagnostics; it does not
observe the runtime directly.

> **Superseded by the B8c re-test (2026-11-20).** Every B1-B8f decl patch
> used the old package `deflate` helper, which emitted `Z_FINISH` streams. The
> shipped package streams end with `Z_SYNC_FLUSH` (`...0000ffff`); the
> background loader reuses one inflate state across files, and the hangs stop
> at index `183 -> 184` before the next entry. The package patcher now uses
> `Z_SYNC_FLUSH`, and B8c (same edits, fixed streams) **loads in game** (ch4,
> ch5, ch6 autosave). The materialmap analysis below is retained as
> historical; the materialmap is not the cause.

## 1. The abort flag and every writer

The diagnostic reads the abort byte at `DAT_141d42158` (loader object
`DAT_141d42110 + 0x48`; RVA `0x1d42158`). Cross-references to that data address
are in evidence `ev_fdb46c54be8ea03a724e5ebc7baa68ee71b858213bb477906717b3dee5e7aab9`.

Writers found:

| writer | condition | kind |
|---|---|---|
| `FUN_14143e560` | static/atexit initializer: writes 0 | reset, not a runtime cause |
| `FUN_140089e20` | unconditional: writes 1, then polls `FUN_14008b240` until the loader thread stops, then calls `FUN_14008aa60` | explicit loader termination |
| `FUN_14008b290` | `idBackgroundLoader::DecompressThread`: writes 1 when the decompression check `FUN_1403b9d00` returns nonzero and the produced size differs from the file-info size | decompressor failure |
| `FUN_1400837b0` | iterates a file-info list; when an entry's state at `+4` is 3, writes 1, `Sleep(0)`, polls, clears the current-resource pointer | cleanup of a cancelled entry |
| `FUN_140088f30` | same state-3 cleanup for one entry; 26 call sites across resource-type cleanup code | cleanup of a cancelled entry |
| `FUN_140088ff0` | same state-3 cleanup for a selected index | cleanup of a cancelled entry |
| `FUN_1400890a0` | same state-3 cleanup for the first three entries | cleanup of a cancelled entry |
| `FUN_14008a050` | batch/list processing; state-3 entries write 1; state-4 entries are promoted to state 2 | cleanup/queue transition |

`FUN_140089e20` is called from `FUN_140041820` (prints
`calling gResourceLoader Terminate\n`) and `FUN_140041ce0` (the other shutdown
path). Evidence for `FUN_140089e20`:
`ev_feb5ab9d783660ce0bb673c9fc36c4ad5f8e76e98c9af787b862a1528f8dda97`.
Evidence for the state-3 cleanup helper:
`ev_68c5608f2dd150384c33513a04625c564de03fac899e314e93565fbcc1ed4d19`.
Evidence for the decompressor writer and its read of the flag:
`ev_23a2d7da91f83f64bc331fb64a522d1e0250ae764dd84b557f299fbc0777e8b7`.
Evidence for the initializer:
`ev_db3ff1cf9950a93adcae4995016dcac527ca47e069ec3cb04e27e864f0844da3`.

Conclusion (observed for the writers, inferred for the ordering): no material
or image load function writes the abort flag. The flag is set by termination,
decompressor failure, or cleanup of an entry already in state 3. In the hung
snapshots `decompressIndex == nextIndex == 184`, so the decompressor did not
stop on a failed file; the loader is caught up. The state-3 cleanup and the
explicit `Terminate` are the plausible writers for `abort=1` after the stall.
The abort flag is therefore a **downstream symptom**, not the cause of the
materialmap image failure.

Limitation: the static writers do not prove which one ran first at runtime.
The diag has no call stack or ordering record.

## 2. Decl parse to image request to the stall

Observed call chain:

1. The material decl parser `FUN_1401cc530` handles the `materialmap` key.
   The string `materialmap` at `0x14158a518` is compared at `0x1401cc60f`
   inside this function (evidence
   `ev_c31bcc61344673042c56a745b3a6615abf4eeeb8dba42b1daef4aad2e1d6cb87`);
   the function is evidence
   `ev_006e54ebc714e0b35f3391d2b16f0205a3443bd729ce061a4a08b1a45c5abd4f`.
2. The materialmap parser `FUN_1401d0580` builds a materialmap structure at
   `material+0x218` (evidence
   `ev_6750bc2eb911b845047b87ff66152a17c33d57aa57ebd65c28cac1e87df2d1ec`).
3. Image parms are requested through `FUN_1401d0d20` / `FUN_1401d2c10`, which
   call the image manager `FUN_1402375d0` (evidence
   `ev_b65a9281e032007dae657bd3f9a7bfca1b7e6bf964394770447af3f3390575fd`
   and `ev_909dbd3cc18c728304e42ea1a198a040aec8d412722ec367621fd40b1da50746`).
4. The image resource load `FUN_14022b830` builds
   `generated/textures/<name>.bimage` via `FUN_14022c3c0`, opens it through
   `FUN_1401c6f20`, and on failure calls
   `FUN_14007ff40("Streamed file load failed")` (evidence
   `ev_280aa064ab299b4dcf99c3ebfa72ba45a4cc12c6497f443b5155b17fad7cf0be`
   and `ev_0b6a57075286c8bd583be3d436afb0edefdec58904f8e92f4fad3e835d62a70e`).
5. `FUN_14007ff40` sets bit `0x40` in the resource flags at `+0x44`; the
   resource ends state 7. The material resource itself is state 6 and is not
   retired.

The material resource is the current resource at batch index 184. The image
request is issued during that resource's load.  A later batch index alone does
not explain the failure: the same decl's six ordinary image requests were
issued first and succeeded, including `hand_p_ng` (batch index 186) and
`pl0000_head_p_ng` / `pl0000_head_s_ng`, which are later in the batch than the
clothes decl at 183.  The failure is specific to the materialmap request, the
one that goes through `FUN_1401d0580` and creates an image with role bit
`0x20`.  The exact internal reason that role fails is not identified by static
analysis.

The `virtualpagefilename` value is irrelevant to this path; B8c proves that.
The material bind / `SpecificationComplete` path
(`FUN_1401d14e0` -> `FUN_1401cc2e0`) is downstream and is never reached.

## 3. Why the failed image has flags 0xE1

`0xE1 = 0x80 | 0x40 | 0x20 | 0x01`.

* `0x40` is the observed error bit set by `FUN_14007ff40` on a streamed-file
  load failure. Every failed image in both the baseline and the patched runs
  carries it.
* `0x20` is the extra bit on the materialmap failure. It is absent from the
  baseline failures (`0x41`, `0x43`, `0xC1`, `0xC3`) and appears when the
  materialmap image resource is created. It is image-role-specific, not a
  second failure mode.
* `0x80` and `0x01` (and `0x02` in `0x43`/`0xC3`) are shared with other failed
  images. Their exact semantics are not established here.

The value `0xE1` is therefore consistent with one failure: the materialmap
image was created with its role bit (`0x20`) and the streamed file load failed
(`0x40`). It is not evidence of a different error path.

## 4. Where did B8d's `pl0000_clothes_i_ng` request come from?

A complete scan of all package entries found only these decls naming
`pl0000_clothes_i_ng`:

* `pl00_clothes_c_ng.decl` (all 21 patched packages; B8d changes its
  materialmap to `hand_sss_mask_ng`);
* `pl0020_clothes_c_ng.decl` (15 chapter packages, not the DLC1/DLC2/box
  packages);
* `pl0000_lwo_ng.decl` (only `dlc2_chapter4`, not the Inner_Recesses run).

The scan covered all `.decl` entries, 432,970 small non-bimage entries and the
large model/JSON candidates; no other package resource contains the string.
`pl0020` is virtual: `usevirtualmapping 1`, `virtualpagefilename ""`,
`usematerialmap 1`, `materialmap .../pl0000_clothes_i_ng`. Its
`Inner_Recesses` entry is 7404. The batch sample at index 184 is 7401, 7402,
7411, 7412, 7413, 7415, 7417, 7418; 7404 is outside that sample. The diag does
not list loaded material names, so **whether pl0020 is loaded in the baseline
or B8d is unknown**. The statement that B8d's clothes_i came from pl0020 is an
inference, not an observation. The only unpatched Inner_Recesses decl that
names it is pl0020, so it is the only decl candidate if the request came from a
decl, but the snapshot cannot prove it.

B8e narrows this: with `materialmap` still `pl0000_clothes_i_ng` and
`usematerialmap 0`, the clothes_i failure remains. The string `usematerialmap`
is not present in the executable's analyzed string inventory; the material keys
are `materialmap` and `usePowerFromMaterialMap`. The edit therefore did not toggle a recognized
materialmap switch, and the request is driven by the materialmap entry itself,
not by `usematerialmap`.

## 5. Consequence: B8f removes the request

The failure is specific to the materialmap request path, not to image
availability or batch order.  B8d tested a different valid image and B8e
tested `usematerialmap`; neither removed the request.  The remaining decl edit
is to remove the `materialmap` key itself, together with the ignored
`usematerialmap` line.  That is B8f:

```text
usematerialmap	1.000000
materialmap	characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

B8f is built, self-tested and dry-run; not installed.  Prediction: the
materialmap image request disappears, the batch passes index 183, and the
chapter loads.  If it still hangs, the materialmap request is not the trigger
and the remaining path is B7 or a job/thread-level fix.

The abort flag remains downstream; it is set later by termination/cleanup, not
by the material finish.

Unknowns: the exact writer of `abort=1` in these runs (no call stack), whether
pl0020 is loaded, and the full semantics of flag bits `0x80`/`0x20`/`0x01`.
