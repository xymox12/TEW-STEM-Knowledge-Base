# .tangoresource package container (TEW1 / idTech 5 "Tango")

Summary. Every map, character, decl, texture and collision payload of The Evil Within lives in a
`.tangoresource` package under the game's `base\` folder. The container is a name table followed by a
directory of 16-byte entries; each payload is either stored verbatim or as a raw RFC1951 deflate stream.
The string pool bug (README bug #20, fixed 2026-11-14) mis-labelled every resource name by 1-3 entries and
caused the "manifest-only" finding; see section 2. Map-side consumers: `entitysource.md`, `models.md`,
`decl_material.md`, `probes_envareas.md`, `save_zwei.md`.

Sources of truth: `tew_map_export/docs/resource_format.md` (2026-11-14, newer; the root copy dated 2025-11-07
is superseded, see section 7) and `tew_map_export/scripts/tango_extract.py` (`Package(path)`, `.entries`,
`.name_of(a)`, `.payload(i)`). Validation: `validate_tango_names.py` (must report shift 0 on all 29 packages).

## 1. Container layout

```
u32  magic        ~~0xCDAB9423 (bytes on disk 23 94 AB CD, big-endian)~~ → on-disk bytes `23 94 AB CD`, tested as a raw 4-byte sequence; the constant `0xCDAB9423` is those bytes read **little-endian** (a big-endian decode would be `0x2394ABCD`) (2026-11-25, rebuild test map_01, [data, all 29 packages; code, `tango_extract.py` `Package.__init__` l.53])     [data, resource_format 1]
u32  nameCount    big-endian
nameCount x {
    u32 lenA ; char nameA[lenA]     little-endian lengths
    u32 lenB ; char nameB[lenB]
    u32 hash        little-endian
}                                   -> dirEnd
u32  dataDirOffset  big-endian, absolute file offset
u32  dataDirSize    big-endian
...  payload region: dirEnd+8 .. dataDirOffset
```

At `dataDirOffset` (data directory):

```
u32 c0..c4        big-endian (a 6th u32 follows, usually 1)
u16 ...           "(c3 + c4) entries" offset tables (layout not fully pinned down)  [assumption]
string pool:
    u32  count                 big-endian
    count x NUL-terminated resource names
c0 x entry (16 bytes, big-endian):
    u32 nameIdx       index into the string pool above
    u32 offset        absolute file offset of payload
    u32 compSize
    u32 uncompSize
```

The `nameA/nameB` pairs at the file head and the data-directory string pool describe the same package index,
but they are separate tables (resource_format 1, note).

Worked examples [data, resource_format 1]:

| package | nameCount | dirEnd | dataDirOffset / size | c0..c5 | entries |
|---|---:|---|---|---|---:|
| init | 11,565 | 0x1902E8 | 0x217811 / 2,830 | 30, 19, 2, 30, 19, 1 | 30 |
| losing_grip_on_ourselves | 15,800 | 0x217C14 | 0x1D392279 / 6,424,188 | 27530, 27214, 15933, 27530, 940845, 1 | 27,530 |

## 2. String pool and the count-prefix bug (fixed 2026-11-14)

- The pool starts with a u32 BE **count**, then exactly `count` NUL-terminated names.
- Old reader (`tango_extract.py` until 2026-11-14): split the pool from byte 0. The count's zero bytes became
  phantom empty names, so every `name_of()` was shifted by 1-3 entries (depending on the package: +1, +2 or +3).
  ~~Pool split from byte 0 (names read as-is)~~ → read the u32 count, then exactly `count` names (2026-11-14,
  resource_format 1 and map_manifest_findings).
- Symptoms of the bug, all now known to be artefacts (see `tew_map_export/docs/map_manifest_findings.md`):
  - the `.entitysource` was reported under a neighbouring name (`loadAnimation`, `goresetting/default.decl`, ...);
  - the `.sbsp`, `.areaprobe` and `.mapfileinfo` payloads were attributed to the wrong names;
  - ~~the "retail build does not ship entity source / sbsp" conclusion (2026-11-11)~~ → superseded: those payloads were misnamed by the pool bug (2026-11-14, count-prefix fix; `tew_map_export/docs/map_manifest_findings.md`);
  - the "there are no `.lwo` resources" statement (2026-11-14) is correct: `.lwo` strings are model paths, not
    resources. Paths like `models/A/B.lwo` resolve to `generated/models/A/B.bmodel` (see `entitysource.md` 5).
- Bug ID: README bug #20. Registry row in `registries/_parts/mapf__bugs_fixed.csv`.

## 3. Entry location and decompression

- Find the entity table by content, not by name: a candidate entry has `uncompSize >= 1024` (~~it is compressed, `compSize < uncompSize`~~ → the code has no compression test, so a stored entry qualifies; 2026-11-25, cold-read resolver, [code, `pkg_entities.py` `find_entity_entry` l.92-100]),
  its first 64 payload bytes begin with `00 00 00 05` and contain `idWorldspawn`.
  `pkg_entities.find_entity_entry()` peeks 64 bytes: a stored entry (`compSize == uncompSize`) is read as is, otherwise `zlib.decompressobj(-15)` inflates at most the first 8,192 compressed bytes and a zlib error means no match (`_peek` l.77-84), so a stored table would qualify; no match raises `ValueError`. Whether any of the 14 tables is stored is not recorded (proposed MAPF-OI-56) (2026-11-25, cold-read resolver, second pass). **Builder GUESS (2026-11-27) resolved:** the 8,192 is a cap on the *compressed input* (`raw[:8192]`); the output cap is `n = 64` (`decompress(raw[:8192], n)` in `_peek` l.82-89). Setting `max_length=8192` buffers the stream and returns no bytes on the ch9 entity table; a rebuild must keep the 64-byte output cap and drop the 8,192 output cap. The 26 entity tables were then found by content (builder BUILD_LOG; fresh reference: 21,142 records, 0 undecoded). [code, `pkg_entities.py` l.82-100]
- Payloads tile the payload region: `offset[i+1] == offset[i] + compSize[i]`. ~~The entry table is found by scanning the directory block for the longest 16-byte record chain with that invariant (one-byte steps).~~ → The entry table starts at the first offset (one-byte steps from byte 0 of the **directory block**, that is file offset `dataDirOffset`, not file byte 0 [G3 resolved 2026-11-17, code l.129]) where all c0 records pass the checks in section 8. Fallback (B1 resolved 2026-11-17, code l.148-172): if no offset passes, the code keeps the longest run of records that pass the per-record checks with exact contiguity (`offset == previous end`, no gap); the run may hold fewer than c0 records. It never ran for the 29 packages: every package returns exactly c0 records from the primary scan, and the rebuilt reader, which has no fallback, parsed all 29 without error [data, <rebuild_test>/compare/diff_listings.py and verify_all.json, 2026-11-17]. The invariant is looser than tiling: each offset is at or after the previous end, with a gap of at most 0x1000 bytes (2026-11-17, [code, tango_extract.py `_find_entries` l.112-172]).
- `compSize == uncompSize` -> stored verbatim.
- Otherwise -> bare raw deflate, `windowBits = -15` (no zlib/gzip header, no dictionary). Searching for `78 9C`
  finds nothing for that reason [static, resource_format 2].
- **Compressor flush rule (2026-11-20).** The shipped streams end with `00 00 00 ff ff`, a
  **`Z_SYNC_FLUSH`** empty stored block, not `Z_FINISH`. The background loader reuses one inflate
  state across files; a `Z_FINISH` stream returns `Z_STREAM_END` and the next entry stalls.
  Recompress with `zlib.compressobj(9, zlib.DEFLATED, -15)` + `flush(zlib.Z_SYNC_FLUSH)`;
  `patch_packages.py` now matches this. The loader's `inflate(..., Z_FINISH)` below is the
  **decompressor** flush parameter, not the compressor flush. [static+in-game, 2026-11-20;
  `engine/resource_loading.md` s.9, `experiments/texture_import_tests.md` TEX-T33]
- Loader: `0x8689C` (`inflateInit2_(&strm, -15, "1.2.3", 0x58)`, `inflate(Z_FINISH)` — the decompressor
  flush parameter); async wrapper `BGL_DecompressThread` at `0x8B508` (thread made at `0x8B4C0`,
  256 MB scratch buffer). [static, resource_format 2]
- All 29 packages now return their full `counts[0]` entries and a strictly parsed name pool. The older note
  ~~"17 of 28 verify exactly, 11 use a second directory variant"~~ → all 29 verify (2026-11-14, resource_format 1); the partial tables came from the shifted
  pool (resource_format 1, 2026-11-14).

## 4. Resource kinds and magic bytes

Derived from data on 2026-11-17 (B5 closed). All 29 packages, 460,029 resources, read with the canonical `tango_extract.py`
(the rebuilt reader's listings match it field for field). Kind = extension of the resource name. Bytes are the first 8
decompressed bytes. Evidence: `<rebuild_test>/compare/magic_counts.json` (bytes 0-3, all packages) and
`<rebuild_test>/compare/magic_bytes_0_8.json` (bytes 0-7). "stamp" = a 4-byte field that starts `54 5C` in most payloads; it is not decoded here.

| Extension | Count | Bytes 0-3 | Bytes 4-7 and notes |
|---|---:|---|---|
| `.decl` | 218,186 | first byte `7B` (`{`) in all 218,186; 48 distinct first-4 values | text. Materials at `generated/decls/material/`, md6 defs at `generated/decls/md6def/` |
| `.bma` | 53,714 | `00 00 00 00` in all | all 53,714 are 8 zero bytes; decompressed size 384 B to 1.73 MB; purpose not identified |
| `.bsnd` | 49,738 | `62 73 6E 66` (`bsnf`) | u32 BE 1 (42,905), 6 (6,831), 5 (2) |
| `.bmodel` | 40,951 | `18 4C 4D 42` (`\x18LMB`) in all | bytes 4-5 `54 5C` in 21,961; `00 00 00 00` in 6,884 (16-byte stubs, 6,374 with decompressed size 16); other values in 12,106. Static mesh, see models.md |
| `.bimage` | 27,018 | bytes 0-1 `54 5C` in 17,066; `00 00 00 00` in 571 (e.g. `generated/swf/load_screen/load_screen_en_xb1`); other values in 9,381 | `09 4D 49 42` (`\x09MIB`) at bytes 4-7 in all 27,018 |
| `.dcm` | 20,981 | u32 BE `1` (17,395), `2` (3,185), `3` (316), `4` (49), others | not a magic. Havok tagfile magic `1E 0D B0 CA` at offset 112 to 496 in 1,308 of 1,315 `.dcm` in losing_grip (7 later) [data, one package] |
| `.bmd6model` | 17,713 | `1A 36 4D 4D` (`\x1a6MM`) in all | bytes 4-5 `54 5C` in 12,553; other values in the rest |
| `.lipsync` | 14,808 | `4C 49 50 5A` (`LIPZ`) in all | bytes 4-7 a u32 BE value (2,485 distinct); layout not decoded |
| `.bmd6anim` | 7,127 | `17 36 41 4D` in all | bytes 4-5 `54 5C` in 4,799 |
| `.shaderbin2` | 1,992 | `B6 88 6A 97` in all | bytes 4-7 vary (1,348 distinct) |
| `.vd3d` | 1,374 | no fixed value (375 distinct) | bytes 4-7 a u32 BE value; layout not decoded |
| `.pd3d` | 1,349 | no fixed value (879 distinct) | bytes 4-7 a u32 BE value; layout not decoded |
| `.vtpi` | 1,160 | `00 00 00 00` in all | 8 zero bytes in all |
| `.bmn` | 915 | `01 00 00 00` in all | bytes 4-7 `0A 00 00 00` in all |
| `.bswf` | 571 | `42 53 57 11` (`BSW\x11`) in all | bytes 4-5 `54 5C` in 350 |
| `.clh` | 517 | no fixed value (37 distinct) | 118 start with 8 zero bytes |
| `.swf` | 508 | `43 57 53 09` (`CWS\x09`) in all | Flash signature; bytes 4-7 vary (57 distinct) |
| `.dmodel` | 391 | `08 4C 4D 44` (`\x08LMD`) in all | bytes 4-5 `54 5C` in 279 |
| `.db` | 323 | text (UTF-8 BOM `EF BB BF` in 125 and 54 others) | text |
| `.lang` | 322 | `EF BB BF 2F 2F 20 46` in all | text, BOM then `// F` |
| `.bgt` | 26 | `4C 69 67 68` (`Ligh`) in all | text `Light_Prepas...`, global light table |
| `.entitysource` | 26 | `00 00 00 05` in all | entity table, `idWorldspawn` in first 64 B (entitysource.md) |
| `.mapfileinfo` | 26 | `00 00 00 05` in all | same magic as the entity table (see corrections) |
| `.sbsp` | 23 | `53 4E 44 09` (`SND\x09`) in all | sound/static BSP |
| `.proc` | 22 | `6D 61 70 50` (`mapP`) in all; text `mapProcFile...` | 18 are 16 bytes; 4 are about 2 MB |
| `.areaprobe` | 15 | `4C 50 50 04` (`LPP\x04`) in all | light-probe batches and probe-area planes (probes_envareas.md) |
| `.baas_monster48`, `.baas_monster96` | 20, 5 | `32 53 41 41` (`2SAA`) in all | AAS2 navmesh |
| `.vfxmat` | 19 | `0A` then text `materia...` | text |
| `.wmodel` | 16 | `07 4C 4D 57` (`\x07LMW`) in all | |
| `.png` | 71 | `89 50 4E 47` in all | PNG |
| `.tcd3d`, `.ted3d` | 37, 37 | no fixed value (14 and 18 distinct) | not decoded |
| `.dat` | 13 | `69 64 66 2A` (`idf*`) in all | |
| `.cfg`, `.inc`, `.dcf`, `.bin` | 9, 2, 2, 2 | text with BOM or `//`; `.dcf` starts `03 00 00 00` | not decoded |

Corrections to the earlier table (2026-11-17, from the counts above):
- ~~`maps/.../<map>.areaprobe`: `53 4E 44 09` (`SND\x09`), 480,504 B in chapter 6~~ → `.areaprobe` is `4C 50 50 04` (`LPP\x04`) in all 15; `losing_grip_on_ourselves.areaprobe` is 112,664 B. The 480,504 B `SND\x09` payload is `losing_grip_on_ourselves.sbsp` (2026-11-17, listings).
- ~~`maps/.../<map>/_area1.bmodel`: `4C 50 50 04` (`LPP\x04`), 112,664 B in chapter 6~~ → `_area1.bmodel` is an LMB stub (`18 4C 4D 42`, 16 bytes in losing_grip, 971 B in inner_recesses and the_cruelest_intentions). No `.bmodel` in the 29 packages starts with `LPP` (2026-11-17).
- ~~`maps/.../<map>/<map>.proc`: `mapProcFile005` text, or 16-byte `\x18LMB` stub~~ → `.proc` is `mapProcFile` text in all 22; there is no LMB stub (2026-11-17).
- ~~`.mapfileinfo`: `00 00 00 05` (per map_manifest) or text `mapProcFile005` (per resource_format 3)~~ → `00 00 00 05` in all 26 (2026-11-17). Its content is still open (s.6).
- ~~`generated/**/*.dcm`: Havok~~ → the first four bytes are a BE u32 (1 to 4 and others). The Havok tagfile magic is inside the payload at offset 112 to 496 (2026-11-17, losing_grip).
- `generated/decls/**/*.decl`: text, now confirmed: `7B` in all 218,186 (G6 resolved 2026-11-17). The 64-byte printable rule the rebuild guide used is not tested here.

## 5. Package list

Map packages (`base\<package>.tangoresource`). Chapter numbers from `nextmap.md (not in this repo)` and the stage 5
results table; records from `pkg_entities_format.md` 10.

| Chapter | Package | Map ID (game.details) | Entity records |
|---:|---|---:|---:|
| 1 | an_emergency_call | 1 | 12,243 |
| 2 | remnants | 2 | 8,138 |
| 3 | claws_of_the_horde | 3 | 5,431 |
| 4 and 5 | inner_recesses (one package, two chapters) | 4 / 5 | 13,908 |
| 6 | losing_grip_on_ourselves | 6 | 12,479 |
| 7 | the_keeper | 7 | 8,127 |
| 8 | a_planted_seed_will_grow | 8 | 5,186 |
| 9 | the_cruelest_intentions | 9 | 21,142 |
| 10 | the_craftsmans_tools | not recorded | 8,578 |
| 11 | reunion | 11 | 11,024 |
| 12 | the_ride | 12 | 6,584 |
| 13 | casualties | not recorded | 10,434 |
| 14 | ulterior_motives | 14 | 8,878 |
| 15 | an_evil_within | 15 | 13,248 |

inner_recesses has one `.entitysource` (`generated/maps/root/chapter/inner_recesses.entitysource`), one `.proc` and one `.areaprobe`. Chapters 4 and 5 both read these, so the package is exported once (`tew_map_export/README.md` l.210-211). Data 2026-11-17, listing of the package; a rebuild must not expect a second entity table here (B4 entity wording).

Map root path: `root/chapter/<Map_Name>` (e.g. `root/chapter/Losing_Grip_on_Ourselves`). Case differs between sources;
`nextmap` accepts the path as written in `nextmap.md`. The map ID is the number a save stores in `game.details` [data, nextmap].

DLC and other packages (not part of the map export): `root_dlc1/ch1/dlc1_chapter1`, `root_dlc1/ch2/dlc1_chapter2`,
`root_dlc2/ch3/dlc2_chapter3`, `root_dlc2/ch4/dlc2_chapter4`, `root_dlc_box_2/stage0/dlc_box_stage_0_main`;
title/modelviewer packages `root/title/title`, `root/title/modelviewer`, `root_dlc2/title/modelviewer_dlc2`,
`root_dlc_box_2/title/title_dlc3`. Total 29 packages in the install [data, resource_format 1]. Full list (2026-11-17, `ls base/*.tangoresource`): 14 chapter packages (a_planted_seed_will_grow, an_emergency_call, an_evil_within, casualties, claws_of_the_horde, inner_recesses, losing_grip_on_ourselves, remnants, reunion, the_craftsmans_tools, the_cruelest_intentions, the_keeper, the_ride, ulterior_motives); 5 DLC (dlc1_chapter1, dlc1_chapter2, dlc2_chapter3, dlc2_chapter4, dlc_box_stage_0_main); 4 title (title, title_dlc1, title_dlc2, title_dlc3); 3 modelviewer (modelviewer, modelviewer_dlc1, modelviewer_dlc2); 3 others (common, init, p1). The list above names 23, so 6 were missing from it (K10, 2026-11-17).

## 6. Open items (this file)

- `.mapfileinfo` and `.proc` contents, and `_area1.bmodel` vs `.areaprobe` kinds, are stated differently in
  `resource_format.md` 3 and `map_manifest_findings.md` (both 2026-11-14). The probe decoder works on the
  `_area1.bmodel` (LPP) payload, which favours resource_format 3. Re-run `inspect_map_manifest.py` after the fix
  before trusting either table. See `registries/_parts/mapf__open_items.csv`.
- Entry numbering differs between docs: "entry 31" (entitysource, map_manifest and pkg_entities) vs "entry 9646"
  (resource_format 3 table, the mapfileinfo). Content-based search is the reliable method [assumption about
  numbering base].
- Map ID for casualties and the_craftsmans_tools is not recorded in the sources.
- The 2-byte `(c3+c4) entries` table in the data directory is not fully described.

## 7. Superseded text (kept for reference)

- ~~"17 of 28 packages verify exactly; 11 use a second directory variant ... only yield a partial table"~~ →
  all 29 packages verify (2026-11-14, resource_format 1). The root copy (`resource_format.md (not in this repo)`,
  2025-11-07) still has this text and the old pool description; the docs copy is newer and is the one to use.
- ~~`tango_extract.py` splits the pool from byte 0~~ → strict count-prefixed read (2026-11-14). The root copy of
  `tango_extract.py` (mtime 2025-11-12) predates the fix and should be treated as superseded
  [code, diffed 2026-11-17: `tango_extract.py (not in this repo)` (206 lines, sha256 98749b60...) has `pool.split(b"\0")` at l.80, the pre-fix split, and no strict parse; the exporter uses `tew_map_export/scripts/tango_extract.py` (sha256 0ccf8185...)].

## Sources

- `tew_map_export/docs/resource_format.md` (docs copy 2026-11-14; root copy 2025-11-07 diffed, superseded)
- `tew_map_export/docs/pkg_entities_format.md` (2026-11-14; root has no copy)
- `tew_map_export/docs/map_manifest_findings.md` (docs 2026-11-14 corrected; root 2026-11-11 superseded, diffed)
- `tew_map_export/docs/probe_format.md`, `tew_map_export/docs/md6mesh_format.md`, `tew_map_export/docs/material_notes.md` (identical in both copies)
- `nextmap.md (not in this repo)` (map names, IDs), `save_entity_pipeline.md (not in this repo)` (package table, sizes)
- `history/claude_project/save_free_entities_finding.md` (package layout table, 2026-11-14/16)
- `history/claude_project/stage5_agent_prompt.md`, `stage7_agent_prompt.md` (package list, chapter/record counts)

## 8. Reader rules the exporter uses (2026-11-17)

Source of truth for the rebuild: `tew_map_export/scripts/tango_extract.py` (`Package`, `package_signature`).
[code, tango_extract.py] unless marked otherwise.

- **Head** (file offset 0): magic `23 94 AB CD`; BE `nameCount` at +4; then `nameCount` records of
  `LE len, bytes, LE len, bytes, LE hash`. The reader walks these only to find `dir_end` (the file offset right after the last head record, where BE `dataDirOffset` and `dataDirSize` sit) (2026-11-25, cold-read resolver, second pass). The head name pairs are
  **not used**; resource names come from the directory pool (section 2). `[code, Package.__init__ l.53-70]`
- **Directory header** at BE `dataDirOffset` (BE `dataDirSize` at `dir_end+4`). Directory bytes, in order:
  six BE u32 `c0..c5` (24 bytes); `(c3+c4)` BE u16 values (skipped, meaning still unknown); the string pool
  (BE u32 count, then `count` NUL-terminated names, decoded **latin-1**, no other rule); then the entry table.
  The pool is `dir[24 + 2*(c3+c4) : entry_off]`. `[code, l.75-79, _parse_string_pool l.81-106]`
  Strict failure (2026-11-25, cold-read resolver): `_parse_string_pool` raises `ValueError` when the pool is under 4 bytes, when a name has no NUL before the pool ends, or when a byte other than NUL is left after the `count` names; the package then does not load (no skip, no partial pool). [code, `tango_extract.py` l.81-106]
- **nameIdx** is a 0-based index into that pool list. `[code, name_of l.174-177]`
- **Entry table**: `c0` records of BE `nameIdx, offset, compSize, uncompSize`. A candidate start passes only if every
  record meets all of: `compSize != 0`; `compSize <= uncompSize`; `uncompSize <= 0x40000000`; `nameIdx <= 0x400000`;
  `dir_end+8 <= offset < dir_off`; `offset+compSize <= dir_off+0x1000`; and each `offset >= previous end` with a gap
  of at most `0x1000`. The first record has no gap test (code l.140 runs only when a previous end exists) [G2 resolved 2026-11-17]. `[code, _find_entries l.129-147; fallback l.148-172]`
- **Payload**: read `compSize` bytes at `offset`. If `compSize == uncompSize`, return them verbatim. Otherwise
  `zlib.decompressobj(-15)` (raw deflate, no header) and the output length must equal `uncompSize`, or the read fails. The code does not check that the deflate stream ended (no end-of-stream test; the length test is the only one) [G7 resolved 2026-11-17].
  `[code, payload l.179-188]`
- **Entry order**: the table is sorted by payload offset and the engine rejects an unsorted table; see s.9 for replacing a payload (2026-11-19).
- **Entity table lookup** (not by name): an entry with `uncompSize >= 1024` (and `offset + compSize` inside the file) whose first 64 payload bytes (a stored entry as is, a compressed one inflated, s.3) begin with
  `00 00 00 05` and contain `idWorldspawn` (2026-11-25, cold-read resolver, second pass). `[code, pkg_entities.py find_entity_entry l.92-100]`
- **Package content key** (`package_signature`, used for "copied install is up to date"): SHA-256 over, in order:
  file size as 8-byte BE; the head bytes `[0:dir_end]`; `dir_off` and `dir_size` as BE u32 pairs; the directory bytes;
  BE `entry_off` (the entry-table start inside the directory block, as `_find_entries` returns it, not a file offset) (2026-11-25, cold-read resolver, second pass); BE entry count. Payloads are not hashed. `[code, tango_extract.py l.191-246]`
- **Mmap note for the rebuild**: the reader loads the whole file (`open().read()`). Packages are up to 577 MB
  (`an_evil_within.tangoresource`). Memory-map it and read only the head and directory. The directory block is a few
  MB. A check that does this for all 14 chapter packages finished in one call on the install, 2026-11-17.

- **Shift 0 (G1, B2 resolved 2026-11-17).** Defined by `tew_map_export/scripts/validate_tango_names.py` `best_shift`: for each shift s in -4..+4, count the resources whose name at `nameIdx + s` passes a check (extension vs magic; material decl name; entityDef stem). The shift with the highest score wins, ties going to the smaller |s|. The reader is correct only if shift 0 wins, with thresholds ext 0.95, matdecl 0.80, entdecl 0.10. Result on the canonical reader, 2026-11-17: all 29 packages best shift 0; the ext check ~~passes 1.000~~ → prints 1.000 (`%.3f`) at shift 0 in every package; the exact rate is 0.9999 in packages containing a `.proc` (2026-11-25, rebuild test map_01, see below). Output: `<rebuild_test>/compare/validate_tango_names.log`. The "entitysource suffix" test used by the rebuild build log is a weaker proxy and is not the test.
- **Self-test checks as coded (2026-11-25, cold-read resolver)** [code, `validate_tango_names.py` `EXT_KIND` l.35-41, `KIND_BY_HEAD` l.42-47, `check_package` l.95-165, pass rule l.202-205]. (1) *ext*: for each entry whose name extension is in this table, the payload head kind must be one of the listed kinds. Extension to kinds: `.bmodel` LMB; `.bmd6model` md6mesh; `.dcm` and `.bma` havok; `.decl` text; `.entitysource` and `.mapfileinfo` table5; `.proc` proc or LMB; `.areaprobe` areaprobe; `.sbsp` sbsp; `.bgt` bgt; `.bsnd` bsnf; `.lipsync` lipsync; `.bmd6anim` bmd6anim; `.swf` swf; `.bswf` bswf; `.dmodel` dmodel; `.aas`, `.aas_monster48` and `.baas_monster48` aas. Other extensions are not counted. Head kind = the first match in this order on the first 8 payload bytes (a compressed entry is inflated from its first 8,192 compressed bytes): `18 'LMB'` LMB; `1A '6MM'` md6mesh; `00 00 00 05` table5; `{` text; `54 5C` bimage; `'bsnf'` bsnf; `4C 49 50 5A` lipsync; `17 36 41 4D` bmd6anim; ~~`'mapProcFile'` proc~~ → unreachable: the 11-byte pattern cannot match the 8-byte head, so `.proc` entries classify as `other` and fail the ext check (2026-11-25, builder review; [code, `validate_tango_names.py` `payload_head` l.51-57, `head_kind` l.65-71]); `'SND' 09` sbsp; `'LPP' 04` areaprobe; `'2SAA'` aas; `'Light_'` bgt; `'CWS'` or `'FWS'` swf; `'BSW' 11` bswf; `08 'LMD'` dmodel; any other head that starts `00 00 00` havok; else other. **Ext-check caveat (2026-11-25, builder review; [code, `validate_tango_names.py` `check_package` l.100-107, `best_shift` l.79-92]):** the ext predicate is `(a, lambda j, w=want, g=got: g in w)` — `j`, the shifted name index, is unused, so every shift gets the same predicate result (in `a_planted_seed_will_grow` all nine shifts score 13,761 hits over 13,762 checks) and `best_shift` returns 0 solely through its `|s|` tie-break. The ext arm therefore tests only `rate0 >= 0.95`, not a shifted-name fit. Open item MAPF-OI-60 (validator, med): make the ext predicate use the name at `nameIdx + s`. **Head-length caveat (2026-11-25, builder review; [code, `validate_tango_names.py` `payload_head` l.51-57, `head_kind` l.65-71]):** `payload_head(pkg, i, n=8)` reads at most 8 bytes, so the 11-byte `'mapProcFile'` pattern above can never match; all `.proc` entries are `other` and fail the ext check at every shift (exact ext `rate0` is 0.9999 in packages with a `.proc`, printed as 1.000 by `%.3f`). (2) *matdecl*: entries named `*.decl` with `/decls/material/` in the name, payload starting `{`, and the regex `diffusemap\s+"(models/[^"]+)"` matching in the first 4,000 bytes; the check passes when the name at `nameIdx + s`, lowercased, equals `generated/decls/material/<that diffusemap>.decl`. (3) *entdecl*: `.decl` entries with `/decls/entitydef/` in the name, `200 <= uncompSize <= 4000`, payload starting `{`, and the regex `renderModelInfo\s*=\s*\{\s*model\s*=\s*"([^"]+)"`; the stem is the model's last path part, lowercased, with a trailing `.lwo` or `.md6` removed; the check passes when the name at `nameIdx + s`, lowercased, ends with `/<stem>.decl` or equals `<stem>.decl`. A shift is skipped for a resource when `nameIdx + s` is outside the pool. `rate0` = passes at shift 0 / checks at shift 0. A package passes when each of the three best shifts is 0 and ext `rate0 >= 0.95`, matdecl `rate0 >= 0.80` (when it has any check), entdecl `rate0 >= 0.10` (when it has at least 10 checks); a pool exception is a failure.
- **Validator command (2026-11-25, rebuild test map_01).** `python tew_map_export\scripts\validate_tango_names.py --dir <stock install>\base --json <out.json>`. Flags from `main` l.183-229: `--dir` (default `base`) is the folder holding the `.tangoresource` files; `--json` (default empty) writes the per-package report when set. Exit 0 when every package passes at shift 0, 1 otherwise; a strict pool exception is printed as ERROR and counted as a failure. [code, `validate_tango_names.py` `main` l.183-229]
- **Best-shift tie rule (2026-11-25, rebuild test map_01).** "Ties going to the smaller `|s|`" is incomplete: `best_shift` = `max(scores, key=lambda s: (scores[s], -abs(s)))` over a `Counter` filled in shift order -4..+4. On an exact `|s|` tie (e.g. -1 vs +1) the more negative shift wins, because Python `max` keeps the first equal key. Shift 0 cannot lose such a tie. [code, `validate_tango_names.py` `best_shift` l.79-92]
- **Head-kind read length and over-read (2026-11-25, rebuild test map_01).** `payload_head(pkg, i, n=8)` returns up to 8 bytes: for a compressed entry it inflates at most the first 8,192 compressed bytes with `max_length=8`; for a stored entry it slices `pkg.data[o:o+n]` **without clamping to `compSize`**, so a stored payload shorter than 8 bytes leaks bytes of the following payload (233 such entries in 24 of 29 packages). `head_kind` applies `startswith` to those bytes, so the 11-byte `mapProcFile` pattern can never match; the 22 `.proc` entries score `other` and are ext mismatches at shift 0. The exact ext `rate0` is therefore 0.9999 in packages that contain a `.proc` (the `%.3f` table prints 1.000). A rebuild that reads 32 bytes can classify them as `proc` without changing any best shift. When comparing *first 4 decompressed bytes*, clamp the head to the entry: `pkg.data[o:o+min(comp,4)]` for a stored entry. [code, `validate_tango_names.py` `payload_head` l.51-57, `head_kind` l.65-71; data, all 29 packages]
- **Extension used by the self-test (2026-11-25, rebuild test map_01).** `ext_of(name)` = the text after the final `/` in the name, lowercased, prefixed with `.` when that part contains a `.`; a part without `.` gives `''`. Backslash is not a separator in the code (all observed names use `/`) and there is no case folding beyond `lower()`. [code, `validate_tango_names.py` `ext_of` l.74-76]
- **nameIdx range.** Every `nameIdx` in all 29 packages (460,029 records) is below the strict pool count (max 55,091) [data, <rebuild_test>/compare/ref]. The code itself only tests `nameIdx <= 0x400000` (G4: the stricter test is data-only).
- **Entry table fallback.** See s.3. The `_find_entries` code and the `Package` docstring say "a few packages (title/modelviewer/...) use a different directory variant"; the data does not support that for the current packages (no fallback run was needed).

## 9. Entry order and replacing a payload (2026-11-19)

Sources: tew_texture_import `docs/texture_reuse.md` s.5, `docs/b8b.md` ("If B8b loads"), `docs/package_patch.md` s.5-s.7; `_scratch/test_insert_repoint.py` in the texture work folder (not read in the KB session).

- **The entry table is sorted by payload offset**, and the directory is the last block: `dir_off + dir_size == file_size` in all 29 packages. [data, packages.json via texture_reuse.md s.5]
- **Out-of-order tables are fatal.** `BeginBackgroundLoads` stops with `idBackgroundLoader::BeginBackgroundLoads: FileTable is out of order` when the entries are not in offset order (`engine/resource_loading.md` s.8). So a payload must **not** be appended at EOF and repointed. [static, string]
- **In-place overwrite** (used by `patch_packages.py`): the new deflate stream fits the old slot; only `compSize`, `uncompSize` and the stream bytes change, the file size does not. With the `Z_SYNC_FLUSH` compressor (2026-11-20) the hair colour payload was installed in place in all 21 packages and loaded in game (TEX-T33); B8c also loads in game (TEX-T34), and the solid-magenta `hand_p_ng` probe (TEX-T35) uses the same in-place path. The earlier B1-B8f runs used `Z_FINISH` streams and stalled the shared background inflater; they are not evidence about the decl content. [in-game, 2026-11-20]
- **Insert-at-position** (for a payload larger than its slot): write the new stream at the entry's current offset, shift every later byte by `delta = new_comp - old_comp`, add `delta` to every later entry offset, set the entry's `compSize`/`uncompSize`, move the directory to the new end and update `dir_off` in the head (`dir_size` unchanged). The table stays monotonic. **Offline-proven** on a throwaway copy of `modelviewer_dlc2.tangoresource`: `pl00_clothes_m` replaced by a 1,390,658 B stream, file +1,388,881 B, directory moved, offsets ordered, the replaced and an unrelated entry read back byte-for-byte. **Not yet tested in game** (a moved directory has never been loaded). [data; texture_reuse.md s.5]
- No whole-file checksum or trailer; the reader uses only the counts, entry table and string pool (s.8; `pipelines/texture_import.md` s.7). [static]
- **New entries** (new names) also need the name pool and the `(c3+c4)` u16 area (s.6 open item) extended; not attempted. [assumption: the engine lookup may miss names not entered there]
- Cost for a 2.8 MB BC1 2048^2 `.bimage`: about 1.1-1.9 MB per deflated payload; all 21 packages for five payloads: about 110-135 MB. [data; texture_reuse.md s.4, b8b.md]
- Use: hair and beard maps are ordinary `.bimage` entries (`pipelines/texture_import.md` s.1.3). The hair colour map (`pl0010_hair_c_ng.bimage`) was replaced in place in all 21 packages with the R/B blue payload and loaded in game on 2026-11-20 (TEX-T33); alpha and the green/flow channel are preserved. Insert-at-position remains the fallback for a payload larger than its slot.
- **Second payload on already-patched packages needs `--stack` (2026-11-24).** `patch_packages.py install` refuses a payload when the same entry is already installed with a different sha ("already installed; use --stack ... or run uninstall first"). With `--stack` it installs on top of the previous variant and keeps that install's original backup, so one `uninstall` restores the pristine packages; the manifest records `stacked: true` and `stacked_on_variant`. Used for the grey beard `7358d9ff...` on the grey hair `b86166a1...` in all 21 packages; PASS in game (TEX-T54). [in-game, data; `package_backup/manifest.json`]
