# Test register: clothes material de-virtualisation

Date: 2026-11-19. Target: retail `EvilWithin.exe`
(`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`).
All patched runs target the same 21 packages and the same decl
`generated/decls/material/characters/pl/pl0000/model/texture/pl00_clothes_c_ng.decl`.
Only one patch was installed at a time.  The B8e patch was installed for its
run and has since been uninstalled; the manifest now shows all 21 packages
`uninstalled`.

Stall signature for every patched run with a diagnostic: the player
`Inner_Recesses` background batch is active with 2,931 files,
`next_index == decompressed == 184`, `resource_start == 183`,
`pending == 0`, loader thread idle, `abort == 1`, current resource
`pl00_clothes_c_ng` (material, state 6).

## 1. Register

| # | Test | Decl changes | Build | In-game result | Evidence | Failed resources vs baseline | Note |
|---:|---|---|---|---|---|---|---|
| 0 | baseline | none | unpatched | normal chapter-5 load | `logs/diag_baseline.json` | 47 failed (11 image); 1,305 live images (1,294 loaded / 11 failed) | reference |
| 1 | B1 | `usevirtualmapping 0.000000` | `patch_packages.py --variant b1` | **HANG** | no archived log/diag in this work folder | not captured | early chapter-6 run; later B2/B8 moved the diagnosis to the 2,931 batch |
| 2 | B2 | B1 + `virtualpagefilename "none"` | `--variant b2` | **HANG** at `BeginBackgroundLoads ... numFiles[2931]` | `qconsole_20261119-111909_b2-uninstalled.log` | not captured | first confirmed chapter-5 batch stall |
| 3 | B8 | B2 + six unshipped maps redirected to shipped textures | `--variant b8` | **HANG**, same signature | `qconsole_20261119-132106_b8.log`, `qconsole_20261119-141417_b8.log`, `logs/diag_b8.json` | **48**; +`image pl0000_clothes_i_ng` | six names not the trigger |
| 4 | B8b | B8, diffuse = BC1 `hand_p_ng`; `materialmap` unchanged | `--variant b8b` | **HANG**, same place | `qconsole_20261119-165411_b8b.log` | no diagnostic captured | diffuse change did not remove the materialmap request |
| 5 | B8c | B8b, `virtualpagefilename` left `""` (only B1 edit + six redirects) | `--variant b8c` | **HANG**, same signature | `qconsole_20261119-172041_b8c.log`, `logs/diag_b8c.json` | **48**; +`image pl0000_clothes_i_ng` | `"none"` is not the trigger |
| 6 | B8d | B8c + `materialmap` = BC1 `hand_sss_mask_ng` | `--variant b8d` | **HANG**, same signature | `qconsole_20261119-175203_b8d.log`, `logs/diag_b8d.json` | **49**; +`image hand_sss_mask_ng`, +`image pl0000_clothes_i_ng` | image identity is not the blocker; see section 3 |
| 7 | B8e | B8c + `usematerialmap 0.000000` | `--variant b8e` | **HANG**, same signature | `qconsole_20261119-182349_b8e.log`, `logs/diag_b8e.json` | **48**; +`image pl0000_clothes_i_ng` | `usematerialmap` did not gate the request; see section 3 |
| 8 | B8f | B8c + `materialmap` and `usematerialmap` lines removed | `--variant b8f` | **built, self-test + dry run; not installed** | `package_selftest_b8f/self_test.json` | not run; prediction: six ordinary maps only, no materialmap request | prediction: batch passes 183 and the chapter loads |
| 9 | B7 (tinted) | keep material virtual; replace the VT page payloads | `patch_vt_pages.py` + E3 tiles | **IN-GAME PASS**: chapter-5 load normal, Sebastian's clothes red with the modded paisley pattern; uninstalled afterwards | this sheet; `docs/b7_encoder_e3.md`; atlas sha256 `b24681fc...ee00` | n/a | segment encoder solved (E1-E3); atlas restored |

B3-B6 (existing atlas, `materialid`, atlas-record rename, material rename)
were prediction-only in `docs/vt_wait_analysis.md`; none was installed or run.

## 2. Per-test detail

### Baseline

Unpatched, normal chapter-5 load. `diag_baseline.json` has `active=false`,
47 failed resources, 1,305 live image resources (1,294 state 6, 11 state 7),
1,149 live materials (1,147 state 6, 2 state 7). The 47 failures are the normal
missing fire/blink parms, tables, SSS masks/test images, one sample and one AAS
file. It is the comparison point for every patched run.

### B1

`usevirtualmapping 0.000000` only. The early chapter-6 run hung. No diagnostic
or archived qconsole from that run is in `logs/`; the later B2/B8 logs and the
live diagnostic are what place the chapter-5 failure in the 2,931-file player
background batch. Do not treat B1 as a failed-resource comparison.

### B2

B1 plus `virtualpagefilename "none"`. Installed on all 21 packages and hung at
`BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]` with no End
line. The log is `qconsole_20261119-111909_b2-uninstalled.log`. It was
uninstalled. No diag snapshot was taken.

### B8

B2 plus the six unshipped map names redirected to shipped textures. Hung at the
same `BeginBackgroundLoads ... 2931`. `diag_b8.json` is active, 48 failed, with
the same current material and batch indices. The only new `(type, name)` was
`image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng`. Live images:
1,297 (1,285 state 6 / 12 state 7). Superseded by B8b/B8c for the diffuse
question, but still the first evidence that the six names are not the trigger.

### B8b

B8 with `diffusemap = hand_p_ng` (BC1 2048^2) and `materialmap` left at the R8
`pl0000_clothes_i_ng`. It hung at the same batch. Only the qconsole log was
archived; no diag snapshot exists, so its failed-resource diff is unknown. The
diffuse change did not remove the materialmap.

### B8c

B8b with `virtualpagefilename` left at the shipped `""`; only B1's
`usevirtualmapping` edit plus the six redirects. Hung at the same material.
`diag_b8c.json`: 48 failed, live images 1,306 (1,294 state 6 / 12 state 7).
The only new failure was `pl0000_clothes_i_ng`. This rules out
`virtualpagefilename "none"` as the trigger.

The baseline and B8c live-image totals differ by one failed image, but loaded
image resources can retire, so the totals do **not** prove the baseline never
created `pl0000_clothes_i_ng`. The baseline has no clothes_i *failure*; that is
all the snapshot establishes.

### B8d

B8c with `materialmap = hand_sss_mask_ng` (BC1 2048^2, 10 mips, present in all
21 packages, not otherwise referenced by this decl). Hung at the same material.
`diag_b8d.json`: 49 failed, live images 1,299 (1,286 state 6 / 13 state 7). New
failures:

```text
image characters/pl/pl0000/model/texture/hand_sss_mask_ng
image characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

`hand_sss_mask_ng` is a valid BC1 image, yet it fails in the materialmap role.
The six ordinary image keys in the same decl were requested first and did not
fail, including `hand_p_ng` (batch index 186) and `pl0000_head_p_ng` /
`pl0000_head_s_ng`, which are later in the batch than the clothes decl (183).
A later batch index therefore does not by itself cause a failure. The failure
is specific to the materialmap request path (`FUN_1401d0580`, image role bit
`0x20`), not to image availability; see section 3.

The extra `pl0000_clothes_i_ng` request is **not proven** to come from
`pl0020_clothes_c_ng.decl`. That decl is virtual (`usevirtualmapping 1`,
`virtualpagefilename ""`, `usematerialmap 1`) and its Inner_Recesses entry is
7404; the next-eight batch sample at index 184 is 7401, 7402, 7411, 7412, 7413,
7415, 7417, 7418, so 7404 is outside that sample. The diag does not record
loaded material names, so whether pl0020 is loaded in the baseline or B8d is
unknown. The only unpatched Inner_Recesses decl that names clothes_i is pl0020
(the only other decls anywhere are the patched pl00 and `pl0000_lwo_ng` in
`dlc2_chapter4`, which is not this chapter). Do not state pl0020 as the source
as a fact.

### B8e

B8c with `usematerialmap 0.000000` and the materialmap line left at
`pl0000_clothes_i_ng`. Hung at the same material. `diag_b8e.json`: 48 failed,
live images 1,298 (1,286 state 6 / 12 state 7), only new failure
`pl0000_clothes_i_ng`. The materialmap request was not suppressed. The string
`usematerialmap` is not present in the executable's analyzed string inventory;
the material keys are `materialmap` and `usePowerFromMaterialMap`. The edit
therefore did not test a recognized materialmap switch.

### B8f

B8c with the `materialmap` and `usematerialmap` lines removed from the decl.
Built as `patch_packages.py --variant b8f`; self-test and dry run passed.  It
is **not installed** and has no in-game result yet.

The two complete LF-terminated lines are deleted, not blanked:

```text
usematerialmap	1.000000
materialmap	characters/pl/pl0000/model/texture/pl0000_clothes_i_ng
```

Self-test: six distinct payloads, changed 691-700 bytes, all changes inside the
patched ranges, every other entry identical.  Dry run: 21 packages, compressed
decl **699-703 B** (old 796-800 B), uncompressed **2,314 B**, all fit the old
payload slot; nothing written.

Structural parse check on the patched decl (the engine parser was not run):
57 -> 55 lines, brace counts unchanged at 11/11, no line starts with
`materialmap` or `usematerialmap`, the `usepowerfrommaterialmap` line is a
different key and remains, all six redirects are present,
`usevirtualmapping 0.000000` and `virtualpagefilename ""` are unchanged, and no
other line changed.

Prediction: the materialmap image request disappears, the batch passes index
183, and the chapter loads.  If it still hangs, the materialmap request is not
the trigger and the remaining problem is the material completion path itself.

### B7

Not a decl variant: keep the material virtual and replace the VT page payloads
instead. The segment encoder was solved in stages E1-E3 (`docs/b7_encoder_e1.md`,
`docs/b7_encoder_e2.md`, `docs/b7_encoder_e3.md`). The **tinted** B7 tiles were
installed on 2026-11-19: chapter 5 loaded normally and Sebastian's clothes
rendered red with the modded paisley pattern. It was then uninstalled; the atlas
is the original (`b24681fc...ee00`). The real untinted tiles are built in
`dump/texture_import/vt_real/tiles` for the next run.

## 3. Static analysis summary

The full analysis, with function addresses and REA evidence IDs, is in
`docs/diag_abort.md`. The conclusions relevant to the register:

* Every writer of the loader abort flag (`DAT_141d42158`) is either explicit
  loader termination (`FUN_140089e20`, called from `gResourceLoader Terminate`
  and the shutdown path), a decompressor size/check failure
  (`FUN_14008b290`), or file-info cleanup when an entry is already in state 3
  (`FUN_1400837b0`, `FUN_140088f30`, `FUN_140088ff0`, `FUN_1400890a0`,
  `FUN_14008a050`). No material/image load path writes it. The diag's
  `decompressIndex == nextIndex` rules out the decompressor path, so `abort=1`
  is downstream of the stall, not its cause.
* The material decl parser handles the `materialmap` key in
  `FUN_1401cc530` and builds the materialmap structure in `FUN_1401d0580`.
  Image parms are requested through `FUN_1402375d0`; the image resource loads
  in `FUN_14022b830`, which on failure calls `FUN_14007ff40("Streamed file load
  failed")` and sets flag `0x40` at `resource+0x44`. The resource ends state 7;
  the material stays state 6 and is never retired.
* `0xE1 = 0x80 | 0x40 | 0x20 | 0x01`. `0x40` is the observed streamed-load
  error flag. `0x20` is the materialmap/image-specific bit; it is absent from
  the baseline failures (`0x41`, `0x43`, `0xC1`, `0xC3`). The exact meaning of
  `0x20` is not established, but it is not a second failure code.
* The six ordinary image requests in the same decl (including `hand_p_ng` at
  batch index 186 and the head maps later than the decl) loaded successfully.
  A later batch index alone does not cause failure. Only the materialmap
  request fails, and it is the one that goes through `FUN_1401d0580` and
  creates an image with role bit `0x20`. The exact internal reason for that
  role's failure is not identified by static analysis.
* B8f is the remaining decl variant: it removes both the `materialmap` and
  `usematerialmap` lines, so the materialmap request should not exist. It is
  built, self-tested and dry-run; not installed. Prediction: the batch passes
  index 183 and the chapter loads. If it fails, no decl-only route remains;
  the next options are B7 or a job/thread-level fix.
