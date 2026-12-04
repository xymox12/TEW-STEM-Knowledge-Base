# Cold-read resolution, map exporter rebuild guide, second read (2026-11-25b)

Resolver for `review_00_cold_read_map_2026-11-25b` (reader report appended verbatim at the end). Ground truth: `/home/claude/code/tew_map_export/scripts/` (read only; no code changed, no game data, nothing re-run). First round: [cold_read_resolution_map_2026-11-25.md](cold_read_resolution_map_2026-11-25.md). Tag on edits: `(2026-11-25, cold-read resolver, second pass)`.

## Summary

The count fell from 53 items (4 BLOCKER) to 33 (2 BLOCKER, 17 GUESS, 8 CONFLICT, 2 STALE, 4 INPUT). Of the 33: **26 VALID, 2 KNOWN-OPEN, 5 ALREADY-ANSWERED, 0 INVALID.** By origin: **18 new** (steps 1, 3, 6, 7.2, 8.1, 8.2, 9.1, 9.2, 12, 13, 14.4, front matter F5/F6 and others the first read did not reach) and **15 repeats** of a round-1 topic that the first fix did not fully close (F1, F2, F3, F7, 4.1, 4.2, 5.1, 5.2, 7.1, 8.3, 8.4, 10.1, 14.1, 14.2, 14.3). The 2 known-open items (5.2 = MAPF-OI-52, 14.1 = MAPF-OI-51) are both repeats; their ids were proposed this morning and are now rows of the registry, but the guide did not carry them everywhere (now it does).

**Regressions from this morning's edits: 5** (F3, F7, 4.2, 5.1, 5.2). Each is incomplete propagation: a rule was corrected in one place and a conflicting statement was left or created next to it (L20 "searches globally" against the new step 8 "chapter package only"; L302 "conflict kept" after the entity-table test was settled; step 4's text search beside step 5's "read the path"; "decompress" beside "a stored entry qualifies"; "a missing axis is 1" beside the regex limit and MAPF-OI-52). **Seven more stale statements the reader did not report** were found while checking (registry closures of VER-02 and MAPF-OI-24 and the MG17 and K17 corrections had not been carried into the guide, `map_export.md` s.12 and `lights.md` s.8): guide L165, L169, L170, L233, L236 (MG17 and K17), L302 (MAPF-OI-24), `map_export.md` s.12 MG10 bullet, `lights.md` s.8 "VER-02" line. All struck in place.

The most important answers: the three `extras` keys `type`, `def` and `entity_class` (the only blocker that needed new code reading; now in `lights.md` s.8 and step 9); the entity-table peek reads a stored entry as is; the decl-grammar parser does not handle the `!` marker (`parse_block` would drop the `{` block); the decl s.3a "Decoded as" column is a historical guess, not a rule; the glTF texture lookup ignores the `~N` suffix of `unique_names`.

## Item table

Ids are the reader's. Guide = `pipelines/map_export_rebuild.md`. R = regression of this morning's edits.

| id / kind / location | verdict | answer (code) and where it now lives |
|---|---|---|
| F1 INPUT, L14 and L148 exe, unicorn, pefile | ALREADY-ANSWERED | Guide L14 ("Retail exe ... Epic `EvilWithin.exe`"), L148 ("Needs `EvilWithin.exe` ... not in the KB"), `reference_code/README.md` "Not copied". The reader says the text is clear. No change. |
| F2 INPUT, L11-12 "capstone optional", no pins | VALID | `tew_page_emu.py` l.56, 82-85: capstone is imported lazily and used only to print fault diagnostics. Added to guide L12. Pins: already stated as unknown (round 1, PRE-1). |
| F3 CONFLICT, L20 "searches globally" | VALID, **R** | Round 1 settled step 8 (decl and transmap: chapter package only; emission: global index) and left L20. Struck in place; L20 now points to step 8. |
| F4 CONFLICT, acceptance L55 5,030 vs `map_export.md` s.2 row 9 "5,027" | ALREADY-ANSWERED | `map_export.md` l.102: the old table is "Superseded 2026-11-17 by s.2.3 (its 'placed (mesh)' column predates the ceiling-fan rule, 3 per chapter...)"; 5,027 + 3 = 5,030. No change. |
| F5 GUESS, row 8 triangle count 851,962 | VALID | Not a criterion (the reference count is not recorded; row 7's index comparison covers it). Row 8 rewritten. |
| F6 GUESS, row 12 "within 1 LSB (PSNR at least 50 dB)" | VALID | The criterion is PSNR at least 50 dB (pass 3 note l.20: "criterion 50"; guide step 8 E-OI-10); "1 LSB" described the 46 observed differences. Row 12 rewritten. |
| F7 STALE, L302 conflict "kept, not resolved" | VALID, **R** | The entity-table size test is settled (no compression test, step 5); the fold-log bullet is struck, MAPF-OI-24 marked closed. |
| 1.1 GUESS, L83 which "offset" is scanned | VALID | `tango_extract.py` `_find_entries` l.112-147: the candidate `off` is the entry-table start inside the directory block; `b` (the record's offset field) is a file offset. Guide L83 and `tangoresource.md` s.8. |
| 1.2 GUESS, L81 `dir_end` undefined | VALID | `Package.__init__` l.53-72: `dir_end` = position after the last head record (LE len, bytes, LE len, bytes, LE hash); the BE `dir_off`, `dir_size` sit there. Guide L81, `tangoresource.md` s.8. |
| 3.1 GUESS, L102 "BE `entry_off`" absolute or relative | VALID | `package_signature` l.236: `entry_off` is what `_find_entries` returns, an offset inside the directory block. Guide L102, `tangoresource.md` s.8. |
| 4.1 GUESS, L108 `!` in generic grammar | VALID | `build_materials.py` `TOK_RE` l.34 makes `!` a bare-word token; `parse_block` l.109-134 takes it as the value and skips the `{` as an anonymous block. The exporter never parses entityDef decls with it; both routes give the same scale. Guide step 4, `decl_material.md` s.8a. |
| 4.2 CONFLICT, L108 text search vs L121 path read | VALID, **R** | Code: first `renderModelInfo` in the text, its first `{` block (`render_scale_from_decl` l.85-110); equal to the path read when the word occurs once; a second occurrence in the 881 defs is unchecked (proposed MAPF-OI-57). Guide step 5 and `entitysource.md` s.4b say "implement the text search". |
| 5.1 CONFLICT, L114 "decompress" vs stored | VALID, **R** | `pkg_entities._peek` l.77-84: `comp == uncomp` returns `raw[:n]`; else raw inflate of the first 8,192 bytes, zlib error gives no match; no match raises. A stored table qualifies. Rewritten in guide step 5 and `tangoresource.md` s.3, s.8. Whether any shipped table is stored: proposed MAPF-OI-56. |
| 5.2 CONFLICT, L121 partial scale "missing axis is 1" | KNOWN-OPEN MAPF-OI-52 (guide fixed) | Code `_SCALE_RE` l.81-82 needs x, y, z in order; a partial table gives `[1,1,1]`. Guide L121 struck and now cites MAPF-OI-52; `entitysource.md` s.4b first sentence struck (**R**: round 1 added the code limit without striking the rule). |
| 5.3 STALE, L123 "L4" | VALID | `L4` was a gap id of `history/notes/rebuild_gaps_map.md`; sentence struck and replaced: the exporter asserts none of these counts. |
| 6.1 GUESS, L131 "flags counts match" | VALID | No comparison exists; replaced by "every submesh classed by the order of tests above" plus the checkable ch8 783 and 595. |
| 7.1 GUESS, L137 implement the md6 legacy fallback? | VALID | Described from `build_placements.py` `resolve_md6` l.192-221 (decl by basename, `mesh "..."`, `\x1a6MM`, cache name); a KB-only build may omit it for the 14 packages (not instrumented, so not proven unneeded). Guide L137. |
| 7.2 INPUT, L140 "listed in `build_placements.py`" | VALID | The reasons are in `map_export.md` s.5.1: `non_render_class`, `other`, `excluded`, `no_model`, `duplicate`, `unresolved_model`. Pointer added in guide L140. |
| 8.1 CONFLICT, `decl_material.md` s.3a "Decoded as" column vs `f21` | VALID | `bimage.py` `parse` takes the codec from `f21`; the table column keyed by `numLevels` is a 2026-11-11 reading. Header struck and marked "not a rule". Not a regression (older text). |
| 8.2 CONFLICT, `virtual_textures.md` 61,440 vs 245,760 | VALID | The `.vmtr` rect is in 61,440-wide mip-0 texels (used by the exporter); 245,760 is the engine's bind-time divisor (`(w,h,x,y)/245760`, header [static]), 4 x 61,440 by arithmetic; the exporter never uses it. Note added in s.1. |
| 8.3 GUESS, L154 does the lookup apply `~N`? | VALID (new facet of known-open MAPF-OI-44) | `vt_extract.unique_names` l.158-171 adds `~N`; `tew_gltf_export.find_tex` l.320-327 matches `name + suffix` case-insensitively and does not. No clash in ch 6, 8, 9. Guide L154 (already cites MAPF-OI-44); request to extend the row. |
| 8.4 GUESS, L148 permission to use `reference_code` | ALREADY-ANSWERED | `prompts/map_05_materials_textures.md` Inputs and `map_06_full_exporter.md` Inputs both say the two files may be used for the page decode only; `_builder_brief.md` l.8 defers to the prompt. Guide L148 now names both prompts. |
| 9.1 BLOCKER, `type`, `def`, `entity_class` values | VALID | `tew_lights.py` `TYPE_MAP` l.75-76, `_raw_extras` l.186-189; `pkg_lights.py` l.113, 190; `light_records.py` l.251, 269: `type` = point/spot/directional (other, `unknown` give point); `def` = regex-matched def string (idLight) or the entity's `entity_def` (moveable); `entity_class` = `idLight` / `idProp_MoveableLight`. `lights.md` s.8 and guide step 9. |
| 9.2 GUESS, L161 origin of the 90 bytes and "entityDef end" | VALID | `light_records.py` `_name_end` l.136-140, `_def_end` l.143-146: the window starts at the end of the record's own name string; "entityDef end" = end of the regex match. Guide step 9. |
| 10.1 CONFLICT, L175 "model from the entity def" vs record's models list | VALID | `build_placements.py` l.253-262 uses `r["models"]` (the record's scanned strings); the decl is read only for scale (the code comment says "entity def", which misleads). Guide L175, L177 and `map_export.md` s.4.5 extras text corrected. |
| 10.2 GUESS, L179 "4,954 nodes" | VALID | Arithmetic only: 15,932 = 4,952 + 10,980 and 4,954 = 4,952 + 2 foliage nodes, lights excluded, 4 below today's 4,956; marked [derived, not checked], a size comparison. Guide L179 and `map_export.md` s.3. |
| 12.1 GUESS, L193 `layers` form | VALID | `tew_gltf_export.py` l.489-493: `p.get("layers") or []`, a JSON list of strings in stored order (`pkg_entities.py` l.156-166). Guide step 12. |
| 12.2 GUESS, `decl_material.md` s.8d "A = L8" | VALID | `tew_gltf_export.py` l.329-340: `Image.open(_s.png).convert("L")`, RGB 255, A = L, named `_a.png`. s.8d cell rewritten. |
| 13.1 GUESS, L204 `png_check` | VALID | No such function or summary field exists in the exporter (`map_export.md` s.1.2, s.1.3; grep of the scripts). `png_check` was the E2E rebuild's own check. Guide L204 rewritten as optional. |
| 14.1 BLOCKER, cross-check has no expected value | KNOWN-OPEN MAPF-OI-51 | Already stated (guide L208, `map_export.md` MG17). Guide L208 and acceptance row 43 now cite the id and say the check passes when its asserts hold. |
| 14.2 GUESS, L210 node-path separator | ALREADY-ANSWERED | Guide L210 says it is not recorded; it is internal to the compare. Clause added: any consistent choice, or a tuple of names. |
| 14.3 INPUT, L51 reference glb and scripts not in KB | ALREADY-ANSWERED | Guide L51 and L210: "the comparer exports chapter 9 to make them". No change. |
| 14.4 GUESS, L212 "all chapters" vs ch 8 and 9 tables | VALID | `map_export.md` s.1 status: 14 of 14 validate with 0 errors; `step_validate` runs per chapter. Guide L212: every chapter the build exports. |

Counts: VALID 26, KNOWN-OPEN 2, ALREADY-ANSWERED 5, INVALID 0 (total 33).

## Files changed

`pipelines/map_export_rebuild.md` (29 edits), `pipelines/map_export.md` (s.3 flag row, s.4.5 extras text, s.12 MG10 bullet), `formats/tangoresource.md` (s.3, s.8: entity-table peek, `dir_end`, `entry_off`), `formats/decl_material.md` (s.3a header, s.8a tokenizer, s.8d spec-ext), `formats/entitysource.md` (s.4b partial scale and path wording), `formats/lights.md` (s.8 `type`/`def`/`entity_class`, VER-02 line), `formats/virtual_textures.md` (s.1 units). Not changed: `bimage.md`, `models.md`, `probes_envareas.md`.

## Proposed open items (rows for `registries/open_items.csv`; tool code not changed)

| id | area | item | status | where_seen | next_step | source | priority |
|---|---|---|---|---|---|---|---|
| MAPF-OI-56 | entity table | `pkg_entities.find_entity_entry` accepts a stored (`compSize == uncompSize`) entity table via `_peek`; whether any of the 14 chapter packages stores its table uncompressed is not recorded | open | `pkg_entities.py` l.77-100; `formats/tangoresource.md` s.3, s.8 | List `compSize`, `uncompSize` of the entity-table entry in each of the 14 packages and record whether any is stored | mapf (cold read 2026-11-25b) | low |
| MAPF-OI-57 | entitydef scale | `render_scale_from_decl` takes the first `renderModelInfo` in the decl text; the KB rule reads the path `edit.renderModelInfo.scale`. They differ only if a decl has `renderModelInfo` twice; not checked against the 881 entity defs | open | `build_placements.py` l.85-110; `formats/entitysource.md` s.4b | Count `renderModelInfo` occurrences in every entityDef decl of the 14 packages; if all are 1, close | mapf | low |

(Considered and not proposed as new rows: the `~N` lookup gap belongs to MAPF-OI-44, see below.)

## Requests for other files

- `registries/open_items.csv`: add MAPF-OI-56 and MAPF-OI-57. **MAPF-OI-44**: extend the description and next step with the `~N` facet: `unique_names` suffixes the second of two case-clashing names with `~N` and the glTF, transmap and emission lookups (`replace("/", "__")` + suffix, case-insensitive) never apply it, so that material would take the first one's PNG; next step also lists clashing names across the 14 chapters. **MAPF-OI-51**, **MAPF-OI-52**, **MAPF-OI-53**: ids confirmed as rows; no change.
- `README.md` index: add `history/notes/cold_read_resolution_map_2026-11-25b.md`.
- `prompts/review_00_cold_read.md` History table: add a row "2026-11-25 (second read) | map | 33 items (2 blockers); 26 valid, 2 known-open, 5 already answered; 5 regressions of the first resolution | `history/notes/cold_read_resolution_map_2026-11-25b.md`".
- `STATUS.md` / `DECISIONS.md`: none.

## Appendix: reader report (verbatim)

# Cold read: map rebuild guide (run review_00_cold_read_map_2026-11-25b)

Guide read: `pipelines/map_export_rebuild.md` (303 lines). Line numbers without a file name refer to that guide.

## Reading scope

- Read: `prompts/review_00_cold_read.md`, `prompts/_builder_brief.md`, `README.md`, the guide.
- Topic files, as named in the guide's "Read with:" lines: `formats/tangoresource.md`, `formats/entitysource.md`, `formats/models.md`, `formats/decl_material.md`, `formats/virtual_textures.md`, `formats/bimage.md`, `formats/lights.md`, `pipelines/map_export.md`, `reference_code/README.md`.
- Those topic files were read whole, not only the listed sections, because the pointers cover most of each file. No other KB file was opened. Not read: `history/`, `checks/`, `rebuild_test/`, `code/`, `kb_base*`, the character guide, and any game data.
- Bash was used only to create this folder and to list headings of the KB topic files.

## Counts

| Kind | Count |
|---|---:|
| BLOCKER | 2 |
| GUESS | 17 |
| CONFLICT | 8 |
| STALE | 2 |
| INPUT | 4 |
| Total | 33 |

Steps 2 and 11 have no items.

## Front matter: header, inputs, outputs, acceptance

- **F1 INPUT.** L14 and L148. `EvilWithin.exe` (not in the KB; sha256 prefix `6310988039db`) and the Python packages `unicorn` and `pefile` are needed by every VT texture in step 8. The text is clear; the builder must provision them.
- **F2 INPUT.** L11-12. "capstone optional" has no source in the sections read. `requirements.txt` is not in the KB, so no library pins are known. The builder chooses versions.
- **F3 CONFLICT.** L20: "the other packages, which the texture lookup searches globally (see step 8)". Step 8 L144 says the decl lookup is "the chapter package only, no global lookup", and L152 says the global index is "used by the emission step only".
- **F4 CONFLICT.** Acceptance L55 gives chapter 9 stage A mesh as 5,030. `pipelines/map_export.md` s.2 table row 9 (line 113) gives "5,027 + 10,980 foliage". s.2.3 (line 155) agrees with 5,030. Low impact; s.2 is marked superseded at its line 102, but step 5 cites only s.2.3.
- **F5 GUESS.** Acceptance L69, row 8: "(the rebuild's triangle count is 851,962)" sits inside the criteria cell. It is unclear whether this is a pass criterion.
- **F6 GUESS.** Acceptance L66, row 12: "within 1 LSB (PSNR at least 50 dB)". Two tests are joined by "or" and a parenthesis. The builder cannot tell whether an image within 1 LSB but under 50 dB passes, or whether 50 dB without 1 LSB passes.
- **F7 STALE.** L302: "Conflicts found while folding (kept, not resolved): the entity-table size test (`compSize < uncompSize` ...)". The conflict is resolved: L114 strikes that test and `formats/tangoresource.md` s.3 line 71 records that the code has no compression test. Remove it from the open list.

Checked and consistent (not reported): the record split 145,400 = 91,050 + 50,106 + 1,822 + 1,462 + 18 + 143 + 799 (L31); 5,798 = 5,033 + 749 + 16 (L34); 326 = 295 + 23 + 8 (L37); 418 = 406 + 8 + 4 and 22 = 4 + 1 + 17 (L40); 482 = 413 + 66 + 3 and 472 + 10 = 482 (rows 15-16); 5,443 = 4,956 + 482 + 3 + 2 (row 3, L45).

## Step 1: Package reader

- **1.1 GUESS.** L83: "the first offset, scanned from byte 0 of the directory block ... where all `n` (= `c0`) records pass". The scanned value is the entry-table start (`formats/tangoresource.md` s.8 line 220: "A candidate start passes only if every record meets..."). The same sentence also uses "offset" for the payload field in its checks ("every offset inside [dir_end+8, dir_off)"). The guide never names the candidate. Implement: the candidate is the entry-table start, and the name pool ends there (step 2).
- **1.2 GUESS.** L81: "the head is walked only to find `dir_end`". `dir_end` is not defined in the guide. `formats/tangoresource.md` s.1 line 23 ("-> dirEnd") and s.8 line 211 give the head end.

## Step 2: Name pool

No items.

## Step 3: Decompression and payload

- **3.1 GUESS.** L102: "BE `entry_off`" does not say whether this is an absolute file offset or relative to the directory (`formats/tangoresource.md` s.8 lines 231-232 use the same words). It only affects the cache key, not the output.

## Step 4: Decl parser

- **4.1 GUESS.** L108: "With the generic grammar, treat `!` as a bare word and, when it is a key's value and a `{` follows, the block is the value." `formats/decl_material.md` s.8a lines 170-174 define values as `{` blocks, numbers, quoted strings or bare words. They say nothing about `!`, nor whether the tokenizer emits it (TOK_RE, cited to `build_materials.py` l.33-68). Two readings are possible: the text rule in L108 (copy `render_scale_from_decl`), or the generic grammar alone. Only the first is stated. Affects the three sky domes (scale 10).
- **4.2 CONFLICT.** L108 says the exporter "finds `renderModelInfo`, takes the first `{` after it". `formats/entitysource.md` s.4b line 115 says the same. L121 says to "read the path `edit.renderModelInfo.scale`" and that "a top-level read misses it". `formats/entitysource.md` s.4b line 114 says the same path rule, and adds that a top-level `renderModelInfo` location "is not checked against all 881 entity defs". A text search and a path read differ when `renderModelInfo` appears more than once, and the KB does not say whether that happens.

## Step 5: Placements (entity table, filters, scale)

- **5.1 CONFLICT.** L114: "an entry with `uncompSize >= 1024` ... whose first 64 bytes decompress to `00 00 00 05`". `formats/tangoresource.md` s.3 line 71 says "a stored entry qualifies" (the code has no compression test), and line 73 says the code peeks with `zlib.decompressobj(-15)`. s.8 lines 228-229 say "decompress to". A stored payload (`compSize == uncompSize`) cannot be read by inflating it. The KB does not say whether any of the 14 entity tables is stored. If one is, the chapter has no entity table.
- **5.2 CONFLICT.** L121: "A named-axis scale may be partial (`{ z = 0.5; }`); a missing axis is 1." `formats/entitysource.md` s.4b line 123 says the exporter's regex needs `x`, `y` and `z` all present, so a partial table gives `[1,1,1]`. Both say no chapter record uses a partial table. The builder must pick one for decls the packages hold but no record uses.
- **5.3 STALE.** L123: "No step 13 count check exists in code (L4 closed by this line)." "L4" is a gap ID from `history/notes/rebuild_gaps_map.md`, which is not in the topic files. Remove it or define it.

## Step 6: LMB and MD6 readers

- **6.1 GUESS.** L131: "Done when: ... flags counts match." No comparison is defined (which counts, against what). The checks that exist are the ch8 numbers in step 12 L44 and the 595 strip count in step 6 L131.

## Step 7: Resolver

- **7.1 GUESS.** L137: "the fallback was not instrumented and no record of the 14 packages needed it." `formats/entitysource.md` s.6 line 166 says the legacy branch runs only when `extract_md6` returns nothing. The guide does not say whether a KB-only build implements it. It does not change the 14-package result if no placement reaches it.
- **7.2 INPUT.** L140: "or to an excluded reason listed in `build_placements.py`". That file is not in the KB. The reason list is in `pipelines/map_export.md` s.5.1, steps 1-8 (`non_render_class`, `other`, `excluded`, `no_model`, `duplicate`, `unresolved_model`). The guide should point there.

## Step 8: Materials and textures (VT, bimage, slots, extras)

- **8.1 CONFLICT.** `formats/decl_material.md` s.3a table, lines 73-81, is headed "`numLevels` (0x1C, mip count; not a format)", yet its "Decoded as" column assigns codecs to each value: line 78 "| 10 | character hair/beard colour ... | BC3 (alpha = cut-out mask) |" and line 76 "| 11 | ... | BC1 |". `formats/bimage.md` s.3 lines 60-61 say `f21` 10 = BC1 and `f21` 11 = BC3, and the guide L149 uses `f21`. Step 8's Read-with includes decl s.3, so a builder reads both. Following the decl table gives BC3 for BC1 textures and decodes the R8 `_i` maps as BC3 noise, which is the MAPF-OI-46 failure.
- **8.2 CONFLICT.** `formats/virtual_textures.md` s.1 line 27: the `x y w h` rect is "in the 61440 x 61440 atlas, mip 0 pixels". Line 37: "`virtualmapping` scale 0.015625 = 3840/245760" (s.0 line 5 also uses /245760). The export needs mip-0 texels (s.9 step 3), which agree with 61,440. Low impact, but the two units should be named as different things.
- **8.3 GUESS.** L154: the glTF writer looks up `name.replace("/", "__")`, and the PNG names come from `safe_name`/`unique_names`. `formats/virtual_textures.md` s.9 step 9 (lines 397-398) says `unique_names` "adds `~N` on a case-insensitive clash". The guide does not say whether the lookup must apply `~N`. Chapter 6 has no clash, so the guide's check does not test it.
- **8.4 GUESS.** L148: "a KB-only build may use the two copied files for the page decode only, as the map_05 prompt and _builder_brief.md allow." `prompts/_builder_brief.md` line 8 says `reference_code` may be used "where your prompt says so". This guide is not a prompt, so the permission is unclear.

## Step 9: Lights

- **9.1 BLOCKER.** `formats/lights.md` s.8 line 227 lists `type`, `def` and `entity_class` among the 30 extras keys. Line 241 says they "matched the reference in pass 3". No value rule for `type`, `def` or `entity_class` appears in s.8 or elsewhere in the sections read. Acceptance row 18 (L72) requires the same values on 482 lights, so the builder cannot produce these keys from the KB.
- **9.2 GUESS.** L161: "the regex ... within 90 bytes" with no origin given. `formats/lights.md` s.8 line 190 says "name end". "O = entityDef end + 424": `formats/lights.md` s.1 line 14 defines E as "the end of the `entityDef` name string (e.g. after `light/point`)". The guide's "entityDef end" can be read as the end of the key.

## Step 10: Vegetation

- **10.1 CONFLICT.** L175, one line: "tngVegetationEntity is a separate branch: model from the entity def" and, later in the same line, "MG14 resolved: the model is the first `models` entry with an md6 base". `pipelines/map_export.md` s.12 line 445 and s.5.1 step 1 (line 294) say the record's models list. A builder who reads "entity def" will look in the decl.
- **10.2 GUESS.** L179 cites `--no-instancing` as "ch9: 15,932 nodes ... against 4,954 nodes" (`map_export.md` s.3 line 182). Acceptance row 3 (L57) gives 5,443 = 4,956 used + 482 lights + 3 groups + 2 foliage nodes. The 4,954 figure matches no stated set, and the KB does not say whether lights and groups were in those runs. It cannot be used as a check until that is recorded.

## Step 11: Emission

No items.

## Step 12: glb writer

- **12.1 GUESS.** L193: "`extras` = `{layers, model, class}`". The value form of `layers` (list, joined string, or one string) is not stated here or in `map_export.md` s.11 line 419.
- **12.2 GUESS.** `formats/decl_material.md` s.8d line 204: `--spec-ext` writes "RGBA copy, A = L8". "L8" is not defined. It matters only with the optional flag, which L192 and L195 list.

## Step 13: Chapter driver and cache

- **13.1 GUESS.** L204: "A build should verify its own PNGs (`png_check`, step 8) and write the result to its summary." Neither `png_check` nor a summary field exists in `map_export.md` s.1.2 or s.1.3. The builder must invent both.

## Step 14: Validation

- **14.1 BLOCKER.** Acceptance L43: "Cross-check | max abs error over 20 placements (random.seed(5))" gives no value. L208: "There is no expected error in code or in the KB: the maximum is printed and never compared." The row has no pass number, so it cannot be judged. A builder would have to invent a threshold.
- **14.2 GUESS.** L210: "node path = the chain of node names ... (separator not recorded)". Pairing by path needs a separator for the keys; the guide says none is recorded, so the builder picks one.
- **14.3 INPUT.** L51: the reference glb and compare scripts "are not in the KB"; the comparer makes them. Rows 1-19 of the chapter 9 table (L53-73) cannot be checked by a builder alone.
- **14.4 GUESS.** L212: "Done when: 0 errors on all chapters", but the acceptance table covers chapters 8 and 9 only. The builder does not know whether the done test means all 14 chapters.

## Five items most likely to break a build

1. **8.1** The decl s.3a codec table (lines 73-81) assigns codecs from `numLevels`, contradicting `f21` in `bimage.md` s.3. Textures decode with the wrong codec, including R8 `_i` maps as BC3 noise.
2. **4.1, 4.2, 5.2** The scale rule. The `!` marker has no grammar rule; the guide gives a text search (L108) and a path read (L121) that disagree; partial scale is handled two ways. Sky domes (scale 10) and partial decls can come out at 1.0, which fails acceptance rows 4-5.
3. **5.1** The entity table lookup says "decompress". A stored table cannot be inflated, so a stored entity table would be missed and the whole chapter would fail.
4. **F3** The lookup scope. L20 says textures are searched globally; L144 says decls are chapter-only. A global decl search would pick other packages' materials.
5. **14.1** The cross-check has no expected value. The gate cannot pass or fail on its own, so a builder would invent a threshold and the "done" judgement would not be reproducible.
