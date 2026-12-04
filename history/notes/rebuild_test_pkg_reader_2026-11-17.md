# Rebuild test: package reader, 2026-11-17

Scope: the package reader (container, directory, name pool, payload) rebuilt from the KB alone, then compared with the canonical code. Build log and output: `rebuild_test/` (`pkg_reader.py`, `BUILD_LOG.md`, `new/*.json`, `new/samples/`, `compare/REPORT.md`). This note is an audit record; the facts live in the topic files named below.

## 1. What was rebuilt

`pkg_reader.py` (one file, stdlib only) with `list`, `extract`, `sample` and `verify-all` subcommands. Built from `formats/tangoresource.md` s.1-s.8 and `pipelines/map_export.md` s.12. It did not read `Command_console` code, `.py` files or `history/` while building. Rules and their KB sources are in `BUILD_LOG.md` (D1-D11).

## 2. KB-only build result

- 29 of 29 packages (`base/**/*.tangoresource`) opened; 0 failed.
- 460,029 resources; each package's entries read equal `c0`.
- Name pool: strict count-prefixed parse passes for 29 of 29; 0 empty names; 0 leftover non-NUL bytes.
- Payloads: 0 of 460,029 failed to decompress; 0 tiling breaks.
- Kinds from the listings: bimage 27,018 (ext and magic agree); bmodel 40,951; bmd6model 17,713; decl 218,186; entitysource 26.
- Header spot checks against the KB worked examples (init, losing_grip_on_ourselves): all match.

## 3. Comparison verdict

MATCH. Against the canonical `tew_map_export/scripts/tango_extract.py` (the module `export_chapter.py` imports), all 29 packages match on every field: 460,029 resources, names (exact and in order), name_idx, offsets, stored and decompressed sizes, compressed flag, first 4 decompressed bytes, and header fields. 21 of 21 sample files match by sha256. Full table: `rebuild_test/compare/REPORT.md`.

The root-level `Command_console/tango_extract.py` is a different, older file (pre-fix pool split). It was not the comparison reference.

## 4. Gaps filled

| Gap (BUILD_LOG) | Answer | Where |
|---|---|---|
| G1 "shift 0" rule | Defined by `validate_tango_names.py` `best_shift`: the best of shifts -4..+4 must be 0. All 29 packages pass (2026-11-17 run). The entitysource-suffix proxy is not the test. | formats/tangoresource.md s.8; pipelines/map_export.md s.12 |
| G2 first record gap | No gap test for the first record (code l.140). | formats/tangoresource.md s.8 |
| G3 directory byte 0 | Byte 0 of the directory block, i.e. file offset `dataDirOffset`. | formats/tangoresource.md s.3; pipelines/map_export.md s.12 |
| G4 nameIdx < pool count | Not in code (code tests only `<= 0x400000`). Holds for all 460,029 records (max nameIdx 55,091). | formats/tangoresource.md s.8 |
| G5 bimage magic at +4 | Confirmed: `09 4D 49 42` at bytes 4-7 in all 27,018. Bytes 0-3 vary (17,066 start `54 5C`, 571 are zero). | formats/tangoresource.md s.4 |
| G6 decl "text" | First byte `7B` in all 218,186. The 64-byte printable rule is not tested. | formats/tangoresource.md s.4 |
| G7 end-of-stream check | None in code; only the length test. | formats/tangoresource.md s.3, s.8 |
| B1 entry-table fallback | Algorithm is in code (l.148-172): longest run with exact contiguity. Not used by any of the 29 packages. | formats/tangoresource.md s.3; pipelines/map_export.md s.12; pipelines/map_export_rebuild.md step 1 |
| B2 shift 0 definition | Same as G1. | as G1 |
| B4 "14 vs 29" wording | The 14 is the chapter export; the name-pool self-test covers all 29 packages. Acceptance rows reworded. | pipelines/map_export_rebuild.md acceptance table |
| B4 inner_recesses | One package, one `.entitysource`, one `.proc`, one `.areaprobe`. Chapters 4 and 5 share it, exported once. | formats/tangoresource.md s.5; pipelines/map_export.md s.12; pipelines/map_export_rebuild.md inputs |
| B5 magic table | Derived from counts over all 29 packages (38 extensions, 460,029 resources), with bytes 0-7 for each. Corrections below. | formats/tangoresource.md s.4 |
| B3 `(c3+c4)` u16 table | Not resolved. The pool is located by offset, so the rebuild does not need it. | still open, formats/tangoresource.md s.6 |

Corrections made in place (struck text kept, per README convention):
- `.areaprobe`: is `LPP\x04` (15 of 15), 112,664 B in losing_grip. The `SND\x09` 480,504 B payload is `losing_grip_on_ourselves.sbsp`. Fixed in formats/tangoresource.md s.4 and formats/probes_envareas.md (summary and s.1e).
- `_area1.bmodel`: is a 16-byte LMB stub, not an LPP blob. No `.bmodel` in the 29 packages starts with `LPP`.
- `.proc`: `mapProcFile` text in all 22; the LMB stub claim is dropped.
- `.mapfileinfo`: `00 00 00 05` in all 26 (the text claim is dropped). Its content is still open.
- `.dcm`: not a magic at byte 0. The Havok tagfile magic sits at offset 112 to 496 in 1,308 of 1,315 losing_grip `.dcm` payloads (7 later).

## 5. Still unexplained

- The `(c3+c4)` u16 table (B3).
- Purpose of `.bma` (53,714 payloads, all 8 zero bytes at the start), `.vtpi` (1,160, all zero at the start), `.clh`.
- Layout of `.vd3d`, `.pd3d` (a u32 BE value at bytes 4-7), `.lipsync`, `.tcd3d`, `.ted3d`.
- `.dcm` header fields before the Havok magic (a BE u32 of 1 to 4 and more). Only losing_grip was probed.
- The `.areaprobe` layout in probes_envareas.md s.1e was written for the `SND\x09` payload and must be re-checked against the 112,664 B `.areaprobe`.
- `.mapfileinfo` content (magic now settled).

## 6. Process notes

- `rebuild_test/compare/` holds the reference dump (`ref/`), the diff (`diff.json`), the sample hashes, the validator log and the head-8-byte counts. Scripts there are read-only with respect to `Command_console` (bytecode writes disabled).
- Long jobs were run in foreground chunks with per-package caches.
