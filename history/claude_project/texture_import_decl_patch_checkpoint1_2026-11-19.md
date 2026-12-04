Checkpoint 1 — A and B complete, nothing installed (stage 3, decl package patch)
Committed as 23c0be7 (Stage 3: patch the clothes decl inside the packages). The retail install <GAME_ROOT> is untouched: all 21 candidate packages still hash identically to the reference install, no temp files exist, and no backup folder was created.

A. Which package holds the decl, and which copy wins
21 packages contain generated/decls/material/characters/pl/pl0000/model/texture/pl00_clothes_c_ng.decl, all deflate-compressed, 2405 B raw. They reduce to 6 distinct texts (differences: the per-chapter virtualmapping rect and materialid).
Lookup (FUN_1400866D0) scans the fixed 8-slot package array from 7 down to 0 and stops at the first hit; order p1 → map package → common → streamed → init. The map package wins. Decl bodies load on demand after the map package is mounted. Patching all 21 copies works in every chapter/DLC.

B. Package format and patch method
Layout: magic + name table + dir offset/size, then the directory (6 counts, (c3+c4) u16 values, string pool, 16-byte entry records {nameIdx, offset, compSize, uncompSize}). Payloads tile the region exactly and are unaligned. The entry table is sorted by offset; BeginBackgroundLoads has a fatal "FileTable is out of order" check, so payloads can't simply be appended at EOF. Insert-at-position preserves order; proven offline, not yet in game. The u16 name-hash area (counts[3]/counts[4]) is not fully documented.
Validated on load: magic only, plus decompressed length = uncompSize. No checksum, no hash check, no signature.

Backup: 21 packages, 8.10 GiB, stored in <COMMAND_CONSOLE>\dump\texture_import\package_backup\ (copies of the real install's packages; the _old install itself is only the reference and the tools' home and is never modified).
Tools: scripts/patch_packages.py install | status | uninstall | self-test [--dry-run] [--variant b1|b2|b8|b8b|b8c|b8d|b8e|b8f]; scripts/check_clothes_log.py; scripts/diag_batch.py; scripts/patch_vt_pages.py (B7 atlas repack); scripts/tew_page_encoder.py (B7 page encoder).
Full record: this note; the agent's docs/test_register.md (authoritative per-test record), docs/diag_abort.md, b8b–b8f.md, vt_wait_analysis.md, b7_*.md; archived logs and diag JSONs in dump\texture_import\logs\.

## Test register (real install, uninstalled after each)
| # | date | variant | decl change | textures in decl | loose | ch | result | evidence |
|---|---|---|---|---|---|---|---|---|
| 0 | 11-17 | loose decl | usevirtualmapping 0 (loose file) | 6 unshipped pl0000_Clothes_* | tinted | 6 | unchanged (packaged decl wins) | — |
| 1 | 11-19 | B1 | usevirtualmapping 0 | 6 unshipped | tinted | 6 | **hang** | no log |
| 2 | 11-19 | none | — | — | tinted | 6 | loads | — |
| 3 | 11-19 | B1 | usevirtualmapping 0 | 6 unshipped | none | 6 | **hang** | no log |
| 4 | 11-19 | B2 | + virtualpagefilename "none" | 6 unshipped | tinted | 5 | **hang** (2931-file player batch) | qconsole_20261119-111909_b2-uninstalled.log |
| 5 | 11-19 | B8 | B2 | i_ng (diffuse), sss_mask, m, detail_dt, head_p, head_s | — | 5 | **hang** | diag_b8.json |
| 6 | 11-19 | baseline | — | — | — | 5 | loads | diag_baseline.json |
| 7 | 11-19 | B8b | B2 | hand_p (diffuse), sss_mask, m, detail_dt, head_p, head_s | — | 5 | **hang** | no diag |
| 8 | 11-19 | B8c | usevirtualmapping 0 only | as B8b | — | 5 | **hang** | diag_b8c.json — new failure: materialmap i_ng |
| 9 | 11-19 | B8d | B8c + materialmap → hand_sss_mask_ng | as B8b | — | 5 | **hang** | diag_b8d.json — hand_sss_mask_ng and i_ng failed |
| 10 | 11-19 | B8e | B8c + usematerialmap 0 | as B8b | — | 5 | **hang** | diag_b8e.json — i_ng failed (flags 0xE1) |
| 11 | 11-19 | B8f | B8c with materialmap + usematerialmap lines **deleted** | as B8b | — | 5 | **hang** | diag_b8f.json — i_ng still failed (flags 0x61), although the clothes decl no longer names it |

Every hang: current resource = material pl00_clothes_c_ng (state 6), batch index 183, next_index = decompressed = 184, pending empty, loader idle, abort = 1.

## Conclusion after B8f (2026-11-19)
- The B8f prediction (materialmap key is the trigger) was wrong. Image failures look like symptoms of the stall. Decl variants stopped; the non-virtual route is closed unless the real blocking point is observed directly (optional: a Task Manager "Create dump file" of the hung process, read offline to get each thread's stack).

## Route forward: B7 (atlas route)
Commits d05c839, b9c09da, f97ed0f, 1b03935, f37d6a4; docs/b7_status.md, b7_plan.md, b7_encoder.md, b7_encoder_e1.md, b7_encoder_e2.md.
- common_vmtr.pages: header + contiguous 0xCABFED04 records, 0x40-aligned; no persisted directory; runtime page table rebuilt at load by scanning. Each non-leaf record stores its four child records' offsets (/0x40, +0x08..+0x14) and sizes (/0x40, +0x18..+0x1e); a repack rewrites every link/size plus the file size at header +0x18.
- `scripts/patch_vt_pages.py` repacks the whole atlas with all links recomputed, backup, temp swap, full rescan of 242,414 records, byte-exact restore. Self-test on a 3.55 GB copy: PASS.
- Geometry: 1,366 pages (mips 0–6), 128×128 slot, 120×120 core, 4-texel border; 16 pages have no diffuse segment.
- The user's mod changes only the diffuse, so a diffuse-only B7 delivers the whole mod and keeps the material virtual.

### Encoder E1 — PASSED (commit 1b03935)
Solid-red diffuse page decodes exactly in tew_page_emu. Format is JPEG-like: raw block data at record+0x68, MSB-first; 16×16 macroblocks = 4 Y + 1 U + 1 V 8×8 blocks; persistent per-component DC predictors; Huffman tables from the exe (DAT_1415b7fd0/…fe8, …8020/…8050, …7ff8/…8010, …8038/…8100).

### Encoder E2 — PASSED (commit f37d6a4, scripts/tew_page_encoder.py, docs/b7_encoder_e2.md)
- AC path: DC differential, AC run/size symbols, 0xF0 zero-run escape, EOB; scan order from DAT_1415b7b60.
- Forward transform: inverse of the measured 64×64 integer core of FUN_1402e4df0 (cq = round(2048·pinv(M)·p)).
- Quantisation from QP, reproducing the decoder's tables byte-for-byte (FUN_1402e1f60): scale = (100−QP)·2 for 50 ≤ QP < 101, factor = ((scale·0x8f5d)>>16) + 2·scale, dq[i] = clamp((base[i]·factor)>>16, 1, 255). QP 90 → scale 20, factor 51. **Correction:** the diffuse QP comes from header bytes 0 and 1 (not +0x02); all four leading QP bytes are 0x5a = 90.
- Record patch replaces segment 0 only, updates +0x0a; everything else copied byte-for-byte.
- Validation on 6 pages (mips 0/1/2/4/6 + rect edge): (a) re-encode of the original diffuse 55–77 dB vs the original decode, ≤0.007 dB from the original's own PSNR vs the target; (b) tinted vs YCoCg target 37.9–52.5 dB; (c) slots 0, 2–5 byte-identical on every page. Encode 10–21 ms/page, decode 24–70 ms. Records change size modestly (e.g. 26,944 → 26,240 B).
- **Format limit:** the diffuse is 4:2:0 at QP 90 (the 12-block branch is dead code; FUN_1402e1f00 hardcodes format 1). The ~54 dB "full-resolution" target in b7_plan.md is unreachable; the realistic ceiling is ~38–47 dB, which is exactly what the game's own pages have. The mod will look as good as the game's original encoding allows.
- Optional quality lever (review note): the decoder builds its tables from the per-record QP bytes 0/1, so a higher QP (e.g. 95–100) for patched pages would remove most of the quantisation loss, leaving only the 4:2:0 ceiling, at the cost of larger records (the atlas is repacked anyway). Check that bytes 0/1 affect only the diffuse.

### E3 (next)
Encode all 1,366 clothes pages from the tinted diffuse (borders filled from neighbouring page content so there are no seams), repack a copy of the atlas offline with patch_vt_pages.py, decode-verify every patched page and the untouched planes, report totals; then the first in-game test (tinted), then the real mod. The damage material's rect (23040, 19200, 3840²) can get the same treatment afterwards.
