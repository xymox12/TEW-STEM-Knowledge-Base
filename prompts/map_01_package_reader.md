# Rebuild prompt: map package reader (container, directory, name pool, decompression)
Depends on: none   Run name: map_01_package_reader_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order (guide = pipelines/map_export_rebuild.md; every "Read with:" line is copied from the guide step):
1. Guide step 1. Read with: formats/tangoresource.md s.1, s.3, s.5, s.8; pipelines/map_export.md s.12 "Package entry table (MG1)" and "inner_recesses (B4)".
2. Guide step 2. Read with: formats/tangoresource.md s.2, s.8; pipelines/map_export.md s.12 "Name pool (MG2)" and "Shift 0 (G1, B2)".
3. Guide step 3. Read with: formats/tangoresource.md s.8 (payload, package content key), s.3.
4. Guide "Acceptance numbers", the rows "Package reader" and "Name pool self-test".

Inputs: every `<stock install>\base\**\*.tangoresource` (29 packages; the 2026-11-17 test globbed `base/**/*.tangoresource`, the guide says `base/`). No earlier prompt output. No reference_code.
Build:
- A reader that opens a package (memory-map, read only head and directory), finds the directory, the string pool and the entry table, and returns for each resource: name, nameIdx, offset, compSize, uncompSize, compressed flag.
- A payload function (stored or raw deflate -15, length check).
- The `package_signature` hash (step 3).
- A name-pool self-test equivalent to `best_shift` (shifts -4..+4, thresholds ext 0.95, matdecl 0.80, entdecl 0.10).
- Subcommands `list`, `extract`, `verify-all` are the shape the 2026-11-17 build used (not required).
Outputs (run folder): `listing\<package>.json` (one record per resource, in table order); `samples\` (decompressed payloads of 21 resources the comparer names, or any 21 you choose and list in BUILD_LOG); `counts.json` with keys `packages_opened`, `packages_failed`, `resources_total`, `entries_equal_c0_packages`, `pool_strict_ok_packages`, `empty_names`, `payload_failures`, `shift0_packages`, `max_nameidx`, `kind_counts` (by extension: bimage, bmodel, bmd6model, decl, entitysource), `bimage_magic_ok` (of bimage entries, bytes 4-7 = `09 4D 49 42`), `decl_first_byte_7B` (of decl entries); BUILD_LOG.md.
Known traps (each is a rule an earlier build got wrong; guide step in brackets):
- The entry table is found by a validity scan from byte 0 of the directory block in ONE-byte steps; an even-offset scan lost most resources in 12 of 29 packages (MAPP-18) [step 1].
- A candidate start passes only if all `c0` records meet every check: compSize != 0; compSize <= uncompSize; uncompSize <= 0x40000000; nameIdx <= 0x400000; dir_end+8 <= offset < dir_off; offset+compSize <= dir_off+0x1000; each offset >= previous end with a gap <= 0x1000. The FIRST record has no gap test [step 1].
- The head name pairs (nameA, nameB, hash) are not used; walk them only to find `dir_end`. Resource names come from the directory string pool [step 1].
- Pool = directory bytes from `24 + 2*(c3+c4)` to the entry table: a BE u32 count, then exactly `count` NUL-terminated latin-1 names; leftover bytes must be NUL. Splitting from byte 0 makes the count bytes phantom names and shifts every name by 1 to 3 (CHR-B01) [step 2].
- `nameIdx` is 0-based into that list [step 2].
- Payload: stored if compSize == uncompSize, else raw deflate (windowBits -15, no 78 9C header); output length must equal uncompSize; there is no end-of-stream test [step 3].
- "Shift 0" is the `best_shift` test over all 29 packages; the "entitysource suffix" check is a weaker proxy, not the test [step 2].
- `package_signature` = SHA-256 over: file size (8-byte BE), head bytes [0:dir_end], dir_off and dir_size (BE u32 pairs), directory bytes, BE entry_off, BE entry count; payloads are not hashed [step 3].
- ~~Not in KB: the CLI flags of `validate_tango_names.py` (a builder needs only its rule; a comparer needs the command, see Reference).~~ → the command is now in `formats/tangoresource.md` s.8 "Validator command" (2026-11-25, map_01 comparer).
Acceptance (counts.json against):
| number / criterion | expected |
|---|---|
| packages opened / failed | 29 / 0 |
| resources_total | 460,029 |
| entries equal `c0` | 29 of 29 |
| name pool strict parse | 29 of 29; 0 empty names; 0 leftover non-NUL bytes |
| shift 0 | 29 of 29 |
| payload failures | 0 of 460,029 |
| max nameIdx | 55,091 (below each pool count) |
| kind_counts | bimage 27,018; bmodel 40,951; bmd6model 17,713; decl 218,186; entitysource 26 |
| bimage_magic_ok / decl_first_byte_7B | 27,018 of 27,018 / 218,186 of 218,186 |
| worked examples | `init` (nameCount 11,565, dirEnd 0x1902E8, dataDirOffset 0x217811, size 2,830, c0..c5 = 30, 19, 2, 30, 19, 1, 30 entries) and `losing_grip_on_ourselves` (nameCount 15,800, dirEnd 0x217C14, dataDirOffset 0x1D392279, size 6,424,188, c0 27,530, 27,530 entries) match formats/tangoresource.md s.1 |

## Comparer
Follow prompts/_comparer_brief.md.
Reference: the canonical `tew_map_export\scripts\tango_extract.py` (`Package`, `name_of`, `payload`; the module `export_chapter.py` imports; NOT the older `Command_console\tango_extract.py` at the root), driven by a short script you write that dumps the same listing fields for all 29 packages into `reference\`. Pool check: `tew_map_export\scripts\validate_tango_names.py` (flags not in KB: read its argparse, do not modify it). Game root `--game <stock install>` where a tool takes one. The map exporter itself (`export_chapter.py ... --list`) prints the 14 chapter packages only; it is not the reference for the 29.
Pass criteria:
| area | criterion |
|---|---|
| packages and resource counts | exact, 29 of 29, 460,029 |
| per resource: name (in order), nameIdx, offset, compSize, uncompSize, compressed flag | exact on all 460,029 |
| first 4 decompressed bytes | exact on all |
| sample payloads | sha256 equal on all 21 (or all the builder lists) |
| pool self-test | shift 0 on 29 of 29 |
| `package_signature` | equal on all 29 |
| kinds and magic counts | equal to the acceptance table |
Open KB facts you may close: the meaning of the `(c3+c4)` u16 table (MAPF-OI-04) stays open unless you decode it; do not mark it closed because the pool is found by offset.

## History
| date | verdict | note |
|---|---|---|
| 2026-11-17 | MATCH: 29 of 29 packages, 460,029 resources, 21 of 21 sample sha256; gaps G1-G7, B1-B5 filled (shift 0 definition, no first-record gap test, nameIdx range, bimage magic, decl first byte, kinds table corrections) | history/notes/rebuild_test_pkg_reader_2026-11-17.md |
| 2026-11-25 | MATCH: all pass criteria PASS (29/29 packages, 460,029 resources, 460,029 listing fields and first-4 bytes, 21/21 sample sha256, shift 0, 29/29 signatures); CLI flags, magic endianness and self-test tie/head/extension rules closed in tangoresource.md s.1/s.8; MAPF-OI-58/59 | history/notes/rebuild_test_map_01_package_reader_2026-11-25.md |
