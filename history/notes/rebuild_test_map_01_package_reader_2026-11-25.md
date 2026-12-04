# Rebuild test: map package reader, 2026-11-25

Scope: the package reader (container, directory, name pool, decompression) rebuilt from the KB alone and checked against the canonical tools. Builder: `<WORK_DIR>/rebuild_test\map_01_package_reader_2026-11-25\` (`build_reader.py`, `BUILD_LOG.md`, `listing\`, `samples\`, `counts.json`). Comparer reference: `reference\` in the same run folder (`dump_reference.py`, `compare.py`, `first4_true.py` and their outputs). This note is an audit record; the facts live in the topic files named below.

## 1. What was built

`build_reader.py` (phases `meta`, `payload`, `samples`, `aggregate`), reading only the KB sections named in `prompts/map_01_package_reader.md` and no tool code, older rebuilds or `history\`. It memory-maps each package, scans the directory byte by byte for the entry table, strictly parses the count-prefixed latin-1 pool, decompresses payloads with raw deflate, computes `package_signature`, and runs a `best_shift` self-test. The stock install was verified (EvilWithin.exe 39,395,328 B, sha256 `6310988039db…`). No BLOCKER was logged; numpy was installed for the vectorised scan only.

## 2. Reference method

Canonical `tew_map_export/scripts/tango_extract.py` (`Package`, `name_of`, `payload`, `package_signature`), driven by `reference/dump_reference.py` over all 29 packages into `reference\listing\`, `reference\first8\`, `reference\signatures.json`, `reference\kinds.json` and `reference\samples_sha256.json`. Pool check: `validate_tango_names.py --dir <base> --json <out.json>` (flags read from its argparse, file not modified), output `reference\validate.json`; exit 0, all 29 packages best shift 0. `reference/compare.py` compares every field and writes `reference/REPORT.md` and `reference/comparison.json`.

The first pass of the first-4-byte check FAILed on short *stored* entries: `validate_tango_names.payload_head(pkg, i, 8)` slices `pkg.data[o:o+8]` without clamping to `compSize`, so it leaked bytes of the next payload (e.g. a 2-byte `area_1.decl` reported head `7b7dec55` instead of `7b7d`). This was a reference-side artifact, not a builder error. `reference/first4_true.py` recomputes the head clamped to the canonical entry boundary; the check then passed on all 460,029 payloads. The quirk is recorded as MAPF-OI-59.

## 3. Pass criteria

| Area | Criterion | Result |
|---|---|---|
| Packages and resource counts | exact, 29 of 29, 460,029 | **PASS** — 29/29 opened, 0 failed, 460,029 resources in the reference and the builder |
| Per-resource fields | name (in order), nameIdx, offset, compSize, uncompSize, compressed flag | **PASS** — 460,029 records × 6 fields, 0 mismatches |
| First 4 decompressed bytes | exact on all | **PASS** — 460,029 payloads, 0 mismatches (entry-clamped reference head) |
| Sample payloads | sha256 equal on all 21 | **PASS** — 21/21, equal in the builder manifest, on disk and against the canonical payload |
| Pool self-test | shift 0 on 29 of 29 | **PASS** — canonical validator exit 0; builder `shift0_packages` 29; all three per-package best shifts agree |
| `package_signature` | equal on all 29 | **PASS** — 29/29 sha256 equal |
| Kinds and magic counts | equal to the acceptance table | **PASS** — bimage 27,018; bmodel 40,951; bmd6model 17,713; decl 218,186; entitysource 26; bimage magic 27,018/27,018; decl first byte `7B` 218,186/218,186 |
| Acceptance counts (`counts.json`) | 11 numbers | **PASS** — 11/11, including max nameIdx 55,091 and 0 payload failures |

Verdict: **MATCH**. No FAIL among the pass criteria.

## 4. Gaps found and where they were filled

Every GUESS, BLOCKER and CONFLICT in the builder's `BUILD_LOG.md` was treated as a gap even though the outputs passed.

| Builder log item | Resolution | Where |
|---|---|---|
| CONFLICT: magic `0xCDAB9423` vs bytes `23 94 AB CD` "big-endian" | Valid gap. The bytes are the little-endian encoding of `0xCDAB9423`; big-endian decoding gives `0x2394ABCD`. Corrected in place, struck text kept; the reader tests raw bytes. The canonical tool docstring repeats the old wording, logged as MAPF-OI-58 (tool not modified). | `formats/tangoresource.md` s.1; `registries/open_items.csv` MAPF-OI-58 |
| GUESS: head-kind detection reads 32 bytes, not the KB's "first 8" | Valid ambiguity. The 11-byte `mapProcFile` pattern cannot match the canonical 8-byte head; `.proc` entries score `other` and exact ext `rate0` is 0.9999 in packages containing one. A 32-byte read gives `proc` and does not change any shift. TOLERATED (no criterion changes); rule and over-read documented. | `formats/tangoresource.md` s.8 "Head-kind read length and over-read"; MAPF-OI-59 |
| GUESS: `best_shift` tie at equal `\|s\|` | Valid gap. Canonical `max(scores, key=(score, -abs(s)))` over a Counter filled -4..+4 picks the more negative shift on an exact tie. Documented. | `formats/tangoresource.md` s.8 "Best-shift tie rule" |
| GUESS: extension case/separator | Valid gap. `ext_of` = part after final `/`, lowercased; no backslash rule in code. Documented. | `formats/tangoresource.md` s.8 "Extension used by the self-test" |
| GUESS: which resources the ext check counts | Already answered by the KB ("for each entry whose name extension is in this table"); no change needed. | `formats/tangoresource.md` s.8 "Self-test checks as coded" |
| GUESS: choice of the 21 samples | Builder option in the prompt, not a KB gap; 21/21 matched. | prompt "Outputs"; `samples/manifest.json` |
| CONFLICT: superseded s.3/s.7 claims (even-offset scan, "17 of 28", pool from byte 0) | Already struck in place in the KB; the builder followed the corrections. No change needed. | `formats/tangoresource.md` s.3, s.7 |
| BLOCKER: none | numpy install is environmental, not a KB fact. | — |
| Not in KB: `validate_tango_names.py` CLI flags (prompt Reference line) | Closed: `--dir` (default `base`), `--json` (default empty), exit codes. The prompt line is now marked superseded. | `formats/tangoresource.md` s.8 "Validator command"; `prompts/map_01_package_reader.md` |

Tool quirks, recorded, not fixed: MAPF-OI-58 (docstring endianness), MAPF-OI-59 (`payload_head` over-read and unreachable 11-byte `mapProcFile` pattern), MAPF-OI-60 (ext predicate ignores the shifted name — see the addendum). MAPF-OI-04, the meaning of the `(c3+c4)` u16 table, stays open: the pool is located by offset and no new evidence about the table was produced.

## 5. Index and second build

This note was added to the README index; the prompt History table, `prompts/README.md` last-result cell and STATUS.md (package-reader verdict and open-item count) were updated. A second cold build **is needed**: the builder guessed at the magic endianness, the head length, the tie rule and the extension rule, and those answers are now explicit in the KB. The next builder should log no such guess.

## 6. Addendum — builder review (2026-11-25)

Three findings from the review of this run, all resolved against the code:

1. **Magic endianness (already fixed above).** `formats/tangoresource.md` s.1 l.17 was corrected in place during the comparison: `0xCDAB9423` is the **little-endian** decoding of on-disk `23 94 AB CD` ([code, `tango_extract.py` `Package.__init__` l.53 tests the raw byte sequence]; MAPF-OI-58 records the same wrong wording in the tool docstring, l.9).
2. **Unreachable `mapProcFile` head kind.** `validate_tango_names.py` `payload_head` l.51-57 is called with `n=8` from `check_package` l.106 and `head_kind` l.65-71 uses `startswith`; the 11-byte `mapProcFile` pattern cannot match, so all 22 `.proc` entries classify as `other` and fail the ext check at every shift. Now struck in place in the s.8 self-test line, with the exact ext `rate0` of 0.9999 noted (MAPF-OI-59).
3. **Ext predicate ignores the shifted name.** In `check_package` l.100-107 the check is `(a, lambda j, w=want, g=got: g in w)`: `j` is unused and both `want` and `got` come from shift-0 data. Measured on `a_planted_seed_will_grow`: all nine shifts score the same 13,761 hits over 13,762 checks, so `best_shift` (l.79-92, key `(score, -abs(s))`) returns 0 only by its tie-break. The ext arm tests `rate0 >= 0.95` but is not a shifted-name fit; the matdecl and entdecl arms do use `j`. Stated in the s.8 self-test line and added as MAPF-OI-60 (validator, med): change the predicate to derive `want` from `pkg.strings[j]` and re-run all 29 packages.

No pass criterion changes: these are validator-tool findings, not builder-output errors.
