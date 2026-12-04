# Cold-read resolution, map exporter rebuild guide (2026-11-25)

Resolver for `review_00_cold_read_map_2026-11-25` (reader report appended verbatim at the end). Ground truth: `/home/claude/code/tew_map_export/scripts/` (read only; no code changed, no game data available, so nothing was re-run).

## Summary

The reader (a smaller model) logged 53 items: 4 BLOCKER, 13 CONFLICT, 26 GUESS, 4 STALE, 6 INPUT. Verdicts: **41 VALID, 11 ALREADY-ANSWERED, 1 INVALID**. Every valid item was settled from the code and written to its home: the step in `pipelines/map_export_rebuild.md` for build rules, and the topic file section it links to for format facts. The most important answers: the class-header `base` offset is `class_off + 4 + clen` (the placement blocker); the entity-table test has no compression condition (the guide and `tangoresource.md` s.3 disagreed); the decl lookup is the chapter package only (the "then global" guess was wrong); the character-regex "conflict with DECISIONS" was a KB error (DECISIONS records the same regex); the vegetation shear fallback is per group, not per instance; the name-pool self-test and `validate()` checks are now enumerated; `validate_glb.py --crosscheck` has no expected value or threshold at all (tool gap, proposed open item). No tool bug was fixed. Items marked "not included" (reference dumps, compare scripts, reference glb, per-chapter light counts) are stated as such in the guide, with what a builder or the comparer does instead. One further KB defect found on the way: the guide's `[assumption]` that the 12 hex in mesh names is the `cache_name` hash is confirmed by code (`build_mesh` names the mesh with the cache file's basename).

Tag used for all edits: `(2026-11-25, cold-read resolver)`; evidence tags `[code, file:function l.N]`.

## Item table

Ids are mine: PRE = prerequisites and inputs/outputs, ACC = acceptance tables, S<n> = guide step n. "Reader location" is the report's file:line. Guide = `pipelines/map_export_rebuild.md`.

| id / kind / reader location | verdict | answer (code) and where it now lives |
|---|---|---|
| PRE-1 INPUT, guide l.12 `requirements.txt` | ALREADY-ANSWERED | Guide l.12: "no map-exporter pins are known"; the scripts folder has no requirements file either. Builder chooses versions (numpy, pillow, unicorn, pefile). No change. |
| PRE-2 GUESS, guide l.15 commands | VALID | Argparse forms added to the guide's Commands bullet [code, `export_chapter.py` l.1424-1500, 1514-1534]: `--chapter 8 --out <dir>` writes into `<dir>` itself; `--all --out <root>` writes `<root>\<package>`; `--chapter 8,9`; `--force`. |
| PRE-3 GUESS, guide l.21 outputs | VALID | Pointer and file list added to the guide "Output" bullet; layout stays in `map_export.md` s.1.2 (one home). |
| ACC-1 GUESS, guide l.45 derived node count | ALREADY-ANSWERED | Tagged `[derived, not checked]` in the guide; the checked number is 2,619 non-light nodes. A builder is held to the 2,619, not the derived sum. No change. |
| ACC-2 INPUT, guide l.51 ch9 reference and compare files | VALID | Stated in the guide: none of these files is in the KB; the comparer exports ch9 with the real tool (`prompts/_comparer_brief.md`) and applies the table's criteria. |
| S2-1 BLOCKER, guide l.95/97 name-pool self-test | VALID | `validate_tango_names.py`: `EXT_KIND` l.35-41, `KIND_BY_HEAD` l.42-47, `check_package` l.95-165, pass rule l.202-205. Full extension table, head magics, matdecl and entdecl definitions, `rate0` and pass rule written into `tangoresource.md` s.8 "Self-test checks as coded"; step 2 Read-with extended with s.4 and that block. |
| S2-2 GUESS, guide l.93 leftover bytes | VALID | `_parse_string_pool` raises `ValueError` (pool under 4 bytes, name without NUL, non-NUL leftover) l.81-106; the package does not load. Added to step 2 and `tangoresource.md` s.8. |
| S4-1 GUESS, guide l.108 `!` marker | VALID | Exporter has no tokenizer for entityDef scale: `render_scale_from_decl` (`build_placements.py` l.85-110) finds `renderModelInfo`, takes the first `{` after it, brace-matches, regex `_SCALE_RE` l.81-82. Added to step 4 and `entitysource.md` s.4b, with the generic-grammar equivalent. `!` followed by a non-`{` is unobserved [assumption]. |
| S5-1 BLOCKER, guide l.115 / entitysource s.8 `base` | VALID | `base = o + 4 + clen` [code, `pkg_entities.py` `_parse_header` l.114]. Written into `entitysource.md` s.8 "Class header". |
| S5-2 CONFLICT, guide l.114 entity-table size test | VALID | `find_entity_entry` l.92-100: skips `uncomp < 1024` or a payload past EOF; **no** `comp < uncomp` test. `s.8` was right; `tangoresource.md` s.3 struck in place and the guide line rewritten. |
| S5-3 GUESS, guide l.115 next-record 0x01 | VALID | `_find_prefix` l.192 and the resync loop l.300 test only `d[q] == 1`; flags 2..15 are accepted only for the first prefix at 0x08. Guide and `entitysource.md` s.8 now say "implement exactly". Whether any shipped record has another flag is not in the KB: proposed open item MAPF-OI-53. |
| S5-4 GUESS, guide l.115 resync omitted | VALID | Implement it: `decode_payload` l.291-310 (record in `undecoded`, `_resync` l.242-253, then a 0x10000-byte backward search for a `01` prefix with that `class_off`). Added to the step 5 rules and `entitysource.md` s.8; it did not fire in recorded chapters (ch6 zero undecoded). |
| S5-5 GUESS, guide l.117 sort direction | VALID | `sorted(..., key=E.model_rank)` ascending, stable (`build_placements.py` l.323-326; `model_rank` `export_save_area_obj.py` l.271-281, substring tests in order `_shadow` 9, `_l3`, `_l2`, `_l1`). Written into guide (b) and `entitysource.md` s.6a. |
| S5-6 CONFLICT, guide l.116 38 vs 39 | ALREADY-ANSWERED | Guide l.116 and `entitysource.md` s.8: implement the code's 1e-4 test; the table's 39 is not reproduced (K9). Added "a documentation count, not a rule". |
| S5-7 CONFLICT, guide l.122 characters vs DECISIONS | VALID | DECISIONS.md l.34 (2026-11-14) records the same regex `^(pl\|em\|np\|cp\|am\|ch)\d`; the code (`build_placements.py` l.78) follows it. The KB statements "against DECISIONS" were wrong and are struck in the guide, `entitysource.md` s.6, `map_export.md` s.12 K17. CHR-O19 stays open for a different reason (request below). |
| S6-1 CONFLICT, guide l.131 skips vs validity | VALID | The validity limits make `lmb_parse.parse` raise for the whole file (l.133-141); `build_mesh` counts `bad_lmb` and drops the placement (`tew_gltf_export.py` l.142-145). So "no submesh skipped" holds for files that pass. Written into `models.md` s.4a and the guide Done-when. Frequency in shipped data not recorded (MAPF-OI-54). |
| S6-2 GUESS, guide l.127 classification | VALID | `topology_of` `lmb_parse.py` l.86-94: any `0xFFFF` first (strip); flags 31 with count % 3 == 0 list; 543 strip; other flags list if count % 3 == 0 else strip. Added to `models.md` s.4a and the guide. |
| S6-3 GUESS, guide l.128 MD6 header | VALID | `names_off = BE_u32(d, 0x29) + 0x2D` (file offset), `p` = end of the names loop; `md6mesh_parse.py` l.77-85; limits l.106. Added to `models.md` s.4b and the guide. |
| S7-1 STALE, models.md s.2e l.140 | VALID | Struck in place with the pointer to the one-pool rule (`extract_md6`, `export_save_area_obj.py`). |
| S7-2 GUESS, guide l.135 tier b | ALREADY-ANSWERED | `entitysource.md` s.6 item 1a: variant basenames "compete in tier (b) as equals ... ties go to the lowest package entry index". Code: `_pick_entry` key `(exact, not generated, not magic)`, `wanted.index` only matters for exact paths (l.96-119). One clause added to guide step 7. |
| S8-1 GUESS, guide l.144/152 decl and bimage scope | VALID | Decl lookup: chapter package only (`by_name` from the one package, `build_placements.py` l.157-164, 398-414). Standalone bimage: `transmap_tex.find_entry` chapter package only; `emissive_tex` uses the global index (`pkg_textures.find_texture`, chapter package preferred, else first package by name). The "then global" guess is struck in guide step 8, `decl_material.md` s.8a and s.10. |
| S8-2 CONFLICT, guide l.154 name escaping | ALREADY-ANSWERED | Both statements are true of the code (`vt_extract.safe_name` l.146-156 vs `replace("/", "__")`); it is the tool inconsistency MAPF-OI-44 (open). Builder rule added to step 8: reproduce it; ch 6, 8, 9 compared without difference. Next step for MAPF-OI-44 in requests. |
| S8-3 GUESS, guide l.149 codec | VALID | `bimage.parse` l.76-107: unknown `f21` warns and uses the size rule; a known `f21` with a wrong size raises (`block_codec`, `decode_record` l.55-70). Added to `bimage.md` s.3 and guide step 8. |
| S8-4 CONFLICT, guide l.149 BC1 rounding | INVALID | Not a conflict: `np.round` (half to even, `bimage.py` l.133, 154) is round to nearest. Both texts say the same; the tie rule is now stated in `bimage.md` s.3 and s.11 and the guide. |
| S8-5 STALE, bimage.md s.11 l.184 | VALID | Arrow text described the 2026-11-17 exporter; marked superseded by `c81e2c0` / s.12 "Fixed 2026-11-18". |
| S8-6 STALE, decl_material.md s.3 l.51 link | VALID | `pages_decoder_api.md` is a repo doc, not in the KB; text now points to `virtual_textures.md` s.9 and s.2.5. |
| S8-7 INPUT, guide l.148 exe and decoder | ALREADY-ANSWERED | Guide l.148 ("Copies ... Needs `EvilWithin.exe`"), `reference_code/README.md` ("Not copied"), `_builder_brief.md` l.8 (reference_code allowed for the page decode). One clause added to the guide. |
| S9-1 CONFLICT, guide l.161 probe rows | VALID | `pkg_lights.py` l.86-87 slices every row with class starting `idLight` or equal `idLightProbeArea` (so also `idLightning`); `parse_lights` stubs probe areas and skips lightning; l.109-117 keeps only `idLight`. Never exported. Written into `lights.md` s.8, `map_export.md` s.4.3, guide step 9. |
| S9-2 CONFLICT, guide l.165 large-fill threshold | ALREADY-ANSWERED | `lights.md` s.8 "Large-fill threshold (MG12)": two stages (decode 8,000 nulls; acceptance 200,000). Missing precondition added: not `LIGHT_PARALLEL` and `radius_render` nulled by decode (`pkg_lights.py` l.154-155); the off-reason text names the decode threshold. |
| S9-3 CONFLICT, guide l.165 parked union | VALID | The union (a)+(b)+(c) is the code (`pkg_lights.py` l.143-161; `tew_lights.add_lights` l.368). In shipped data (c) adds none: 208 = 110 + 98 (`lights.md` s.5), decode comment "no decoded light has startOff=1". Stated in `lights.md` s.8 and the guide. VER-02 registry status: request. |
| S9-4 STALE, guide l.165 "215" | VALID | Struck in the guide (`lights.md` s.5 had retired it). |
| S9-5 GUESS, guide l.166 moveable parent | ALREADY-ANSWERED | `pkg_lights.py` l.206 `parent = r["name"]`; `tew_lights.add_lights` uses only `parent` (l.346-361); lightInfo `node` goes to `extras.light_node` only (`lights.md` s.8). Clause added to guide and `lights.md`. |
| S9-6 GUESS, guide l.169 MAPF-OI-17 | ALREADY-ANSWERED | `lights.md` s.7: code applies `Aᵀ · lightCenter`; "open" = unconfirmed in game. Clause added to the guide pitfalls line. |
| S9-7 GUESS, guide l.162-163 damaged fields | VALID | `Rd.resptr` l.98-122 and `Rd.b8` l.82-88 behaviour written into `lights.md` s.1b: damaged flag tries a two-string read else null (recorded in `assumed_null_resptr`); a bool above 1 gives null and the walk continues; `startOff` null means `on` true. |
| S9-8 INPUT, guide l.170-171 per-chapter counts | ALREADY-ANSWERED | Guide l.171 and `map_export.md` s.4.3: not tabulated. Clause added: comparer makes the reference; builder checks 5,798, 208, ch9 482. |
| S10-1 CONFLICT, guide l.175 vs l.137 `resolve_md6` | VALID | Naming confusion: `build_placements.resolve_md6` (l.192) is the function the loop calls for meshes and foliage (l.262, 336); it calls `extract_md6` first, only its fallback is legacy. Corrected in guide steps 7 and 10, `entitysource.md` s.6. |
| S10-2 GUESS, guide l.176 shear threshold | VALID | `np.allclose(Rn @ Rn.T, I, atol=1e-3)` (`tew_gltf_export.py` l.512-545, `sheared` l.521), and the first failure sends the **whole `lmb` group** to matrix nodes (not per instance). Guide step 10, `map_export.md` s.4.5. Ch9 has none (5,443 nodes = 4,956 + 482 + 3 + 2). |
| S10-3 GUESS, guide l.176 md6 group key | VALID | Key = placement `lmb` field = `os.path.basename(cache file)` (`build_placements.py` l.291); md6: `<entry basename>.md6mesh`. Guide step 10, `map_export.md` s.4.5. |
| S11-1 GUESS, guide l.185 emission value types | VALID | `emissive_tex.py` l.145-197, `tew_gltf_export.py` l.433-443: types and null rules written into `decl_material.md` s.8e and guide step 11 (`addprogram`, `materialmap`, `transmap` are decl strings or null; null for `screen`). |
| S11-2 GUESS, guide l.188 the 326 | VALID | Missing-texture materials get no `emission.json` `materials` entry (`stats.missing_texture`, `emissive_tex.py` l.171-173); they are outside the 326. Guide step 11 and `map_export.md` s.4.2. |
| S12-1 CONFLICT, guide l.192 hash input | VALID | `cache_name`: sha1 of the lowercased, `\`-to-`/` full resource (entry) name, UTF-8, first 12 hex (`lmb_parse.py` l.71-83); "package path" meant the same string. Fixed in `map_export.md` s.6 and guide step 12. |
| S12-2 GUESS, guide l.193 extras `model` | VALID | The placement's chosen model string (`build_placements.py` l.324-334; `tew_gltf_export.py` l.489). Foliage: first instance's. Guide step 12, `map_export.md` s.11. |
| S12-3 GUESS, guide l.192 md6 key | VALID | `meshidx[lmb]` keyed by the `lmb` field (`mesh_for` l.457-472): md6 by cache basename. Guide and `map_export.md` s.11. Mesh name = cache file basename (`build_mesh` l.195), confirming the 12-hex assumption. |
| S12-4 GUESS, guide l.192 material order | ALREADY-ANSWERED | `map_export.md` s.11 "Material order is first use"; `decl_material.md` s.8e index order. Precision added (per submesh with at least one triangle, `build_mesh` l.189). |
| S13-1 GUESS, guide l.202 output descriptor | VALID | `{path, kind, sig}`; file sig `{path,size,mtime_ns}` or null; tree sig `{path,exists,count,bytes,latest_ns}`; `tree_vmtr` PNG only without `*_e.png` (`output_descriptors` l.575-587). `map_export.md` s.1.3. |
| S13-2 CONFLICT, guide l.202 package key | VALID | Code = `package_signature` (`tango_extract.py` l.191-246, `tangoresource.md` s.8). The s.1.3 wording was a summary; rewritten. |
| S13-3 CONFLICT, guide l.202 SCRIPT_INPUTS range | VALID | Real range l.99-112 (`STEP_VERSIONS` l.117-128). Both earlier ranges struck in guide, `map_export.md` s.1.3 and s.12. |
| S13-4 INPUT, guide l.202 step versions | VALID | `STEP_VERSIONS`: entities 1, placements 4, materials 2, textures 4, emission 1, lights 2, gltf 5, validate 2, flythrough 2, collision 1; `{"step_version": n}` only when n > 1 (`script_inputs` l.172-180). Guide step 13 and `map_export.md` s.1.3. |
| S14-1 BLOCKER, guide l.208 validate() checks | VALID | Enumerated from `validate_glb.py` l.20-83 and `tew_lights.check_gltf_lights`: `map_export.md` s.12 MG17 (was open) and guide step 14. |
| S14-2 BLOCKER, guide l.208 expected cross-check value | VALID | None exists: the maximum is printed (`validate_glb.py` last line) and never compared; asserts: `cache_name` key, equal vertex shape. Stated in guide and MG17. Tool gap: proposed open item MAPF-OI-51. |
| S14-3 INPUT, guide l.210 reference glb | VALID | Not in the KB; stated in guide step 14: the comparer exports it. |
| S14-4 GUESS, guide l.210 node path | VALID | Defined as the chain of node names from the scene root to the node, per the 2026-11-17 compare ("names, parent paths, child order"); separator not recorded. Guide step 14. |
| S14-5 GUESS, `map_export.md` s.1.2 validate files | VALID | `validate.log` = captured stdout; `validation.json` = `{ok, max_abs_err, placements, log, seconds}` (`step_validate` l.1074-1098). `map_export.md` s.1.2 and guide. |

Counts: VALID 41, ALREADY-ANSWERED 11, INVALID 1 (total 53).

## Files changed

`pipelines/map_export_rebuild.md`, `pipelines/map_export.md`, `formats/tangoresource.md`, `formats/entitysource.md`, `formats/models.md`, `formats/lights.md`, `formats/decl_material.md`, `formats/bimage.md`. Not changed: `virtual_textures.md`, `probes_envareas.md` (nothing needed). All edits keep step numbering and "Read with:" lines (step 2 Read-with extended).

## Proposed open items (rows for `registries/open_items.csv`; tool code not changed)

| id | area | item | status | where_seen | next_step | source | priority |
|---|---|---|---|---|---|---|---|
| MAPF-OI-51 | validation | `validate_glb.py --crosscheck` prints "max abs err over 20 placements" but never compares it to a threshold, and no clean-run value is recorded in the KB; the step passes whenever its asserts hold | open | `validate_glb.py` last lines; `pipelines/map_export.md` s.12 MG17; `map_export_rebuild.md` step 14 | Record the printed value from a clean run of all 14 chapters; add a tolerance (e.g. fail above 1e-4) | mapf (cold read 2026-11-25) | med |
| MAPF-OI-52 | entitydef scale | `build_placements._SCALE_RE` needs `x`, `y`, `z` in order, so a partial scale table such as `{ z = 0.5; }` yields scale [1,1,1] for all axes, not just the missing ones (10 of 310 decls are partial; no chapter record uses one) | open | `build_placements.py` l.81-82, 109; `formats/entitysource.md` s.4b | Make the parser per-axis (missing axis = 1) if any shipped chapter record ever uses a partial table; otherwise leave | mapf | low |
| MAPF-OI-53 | entity parser | `pkg_entities._find_prefix` and `_resync` accept only prefix flag byte 0x01 while `_parse_prefix` accepts 1..15; the docstring says 0x02 occurs in chapter packages. Count of shipped records whose prefix flag is not 1 (after the first) is not recorded | open | `pkg_entities.py` l.141-197, 300; `formats/entitysource.md` s.8 | Scan the 14 entity tables for prefix bytes other than 1; if any, confirm none is skipped (compare record counts with and without the wider test) | mapf | med |
| MAPF-OI-54 | glb writer | Per-chapter `bad_lmb` and `no_primitives` counts (placements dropped because `lmb_parse.parse` raised, or no drawable primitive) are not recorded in the KB; the stage B split (1,235 + 106) suggests 0 bad files | open | `tew_gltf_export.py` l.142-145, 610; `formats/models.md` s.4a | Read the `placements used ... skipped` log line of all 14 chapters; record `bad_lmb` | mapf | low |
| MAPF-OI-55 | vegetation writer | One sheared instance sends the whole `lmb` group to ordinary matrix nodes (`sheared = True; break`); the comment says "these" rows. No shipped chapter is affected (ch9 has none); the other chapters have no vegetation | open | `tew_gltf_export.py` l.512-545; `pipelines/map_export.md` s.4.5 | Decide whether per-instance fallback is wanted; no action needed for the 14 chapters | mapf | low |

(MAPF-OI-44 next-step wording, VER-02, MAPF-OI-24 and CHR-O19 are existing rows; see below.)

## Requests for other files

- `registries/open_items.csv`: add the five rows above. **VER-02**: status can move to closed (or "closed - counted"): 208 = 110 zero-colour + 98 large fill in the glbs and in `lights_stats.json`; rule (c) adds none (lights.md s.5 and s.8, 2026-11-25). **MAPF-OI-24**: the moveable `lightInfo` decode is documented in `lights.md` s.8; close it. **MAPF-OI-44**: next step = "list material names with `<>:"|?*%`, trailing dot/space, or case clashes across the 14 chapters; none in ch 6, 8, 9". **CHR-O19**: reword item to "DECISIONS 2026-11-14 records the same regex as the code; the open point is only that the character table has no `ch` ids and `cp` is an attachment folder".
- `README.md` index: add `history/notes/cold_read_resolution_map_2026-11-25.md` under history; no other change.
- `STATUS.md`: no change needed; if it cites "VER-02 open - conflict" or "MG17 open", those are now settled.
- `DECISIONS.md`: none; row 2026-11-14 (l.34) already states the regex, the KB statements that contradicted it are struck.
- `prompts/map_*.md`: none required; the prompts cite the same Read-with lines (step 2 now also lists tangoresource.md s.4).

## Appendix: reader report (verbatim)

# Cold read: map exporter rebuild guide (run review_00_cold_read_map_2026-11-25)

Guide read: `/home/claude/kb/pipelines/map_export_rebuild.md` (301 lines). Planning read only: no code written, nothing run against game data.

## Reading log

- Read in full: `README.md`, `pipelines/map_export_rebuild.md`.
- Read as named on the guide's "Read with:" lines: `formats/tangoresource.md` s.1, s.2, s.3, s.5, s.8; `pipelines/map_export.md` s.1.2, s.1.3, s.2.3, s.3, s.4.1, s.4.2, s.4.3, s.4.5, s.5, s.5.1, s.6, s.11, s.12; `formats/decl_material.md` s.2, s.3, s.8a-s.8e, s.10; `formats/entitysource.md` s.4, s.4a, s.4b, s.6, s.6a, s.8; `formats/models.md` s.1c, s.2e, s.4a, s.4b, s.5; `formats/virtual_textures.md` s.1, s.9, s.10; `formats/bimage.md` s.1-s.3, s.11, s.12; `formats/lights.md` s.1, s.1b, s.5, s.8, s.9; `reference_code/README.md` (named by step 8).
- Read outside the reading set, by mistake, and not used for any item except where noted: `formats/lights.md` lines 99-131 (s.2-s.4; no step cites them), `formats/models.md` lines 58-63 (s.1d), `pipelines/map_export.md` lines 260-264 (s.4.4). No item below depends on them.
- Not read: `history/`, `checks/`, `kb_base*`, `prompts/`, the character guide, `DECISIONS.md` (cited by the guide at line 122 but not in the reading set), `formats/tangoresource.md` s.4 (not cited by any step). Topic-file links to history were not followed.
- Output path: the prompt gave `<WORK_DIR>/rebuild_test\...`; this run writes to the path the caller gave, `/home/claude/rebuild_test/review_00_cold_read_map_2026-11-25/`.

Kinds: BLOCKER (a fact needed and not found), GUESS (text allows two readings or is silent), CONFLICT (two statements disagree), STALE (superseded text without a marker, or a pointer to a rule that is no longer there), INPUT (an input the KB says is not included).

---

## Prerequisites (guide lines 9-16) and inputs and outputs (lines 18-21)

- INPUT, line 12: `tew_map_export/requirements.txt` is not in the KB, so no package pins exist for numpy, Pillow, unicorn or pefile. The guide says so. A builder chooses the versions.
- GUESS, line 15: the KB records no verbatim command line. The chapter and batch commands are assembled from the flag table (map_export.md s.3). The batch form cites map_export.md s.2, which is outside the reading set and was not checked.
- GUESS, line 21: the outputs paragraph gives no file names or folder layout. Those are only in map_export.md s.1.2, which steps 13 and 14 cite but this paragraph does not.

## Acceptance numbers (lines 23-47)

- GUESS, line 45: the ch8 "total node count with lights" is marked `[derived, not checked]` (2,619 + 291 + 3). A builder cannot be held to a number that was never measured.
- The rest of the table is consistent on the arithmetic I checked: 145,400 = 91,050 + 50,106 + 1,822 + 1,462 + 18 + 143 + 799; 78,729 + 1,341 = 80,070; 5,033 + 749 + 16 = 5,798; 203 + 5 = 208; 413 + 66 + 3 = 482; 472 + 10 = 482. The chapter 9 rows (lines 55-73) agree with the stage A and B counts in map_export.md s.2.3.

## Chapter 9 acceptance (lines 49-75)

- INPUT, line 51: the reference chapter 9 dump and the comparison files it names (`rebuild_test/e2e/map_ch9_pass2/compare/results_*.json`, `pass3/compare/`) are not in the KB. The pass 3 numbers cannot be re-measured from KB text alone.

---

## Step 1. Package reader (guide lines 79-88)

No items. The head walk, the directory scan bounds (line 83) and the pool offset (`24 + 2*(c3+c4)`, line 93) agree with tangoresource.md s.8 lines 211-225 and s.3 line 74.

## Step 2. Name pool (lines 90-97)

- BLOCKER, line 95 and line 97 (Done when): the self-test cannot be run from the cited text. Its first check is "extension against magic" (line 95; tangoresource.md s.8 line 236), and no extension-to-magic table is in any cited section. tangoresource.md s.4 holds the magic bytes but is not on this step's Read-with line. The other two checks have thresholds (matdecl 0.80, entdecl 0.10) but no definition of what a name must satisfy to pass ("material decl name", "entityDef stem").
- GUESS, line 93: "any byte left over must be NUL" has no stated failure behaviour (raise, stop, or skip the package).

## Step 3. Decompression and payload (lines 99-103)

No items. Stored-versus-deflate rule, length test and package signature (line 102) agree with tangoresource.md s.8 lines 223-231.

## Step 4. Decl parser (lines 105-110)

- GUESS, line 108: the `!` marker. decl_material.md s.8a (lines 170-174) defines a bare word as text and has no rule for `!`. The guide says the `{` block after `!` is the value. It does not say whether the tokenizer drops `!`, the parser skips it, or both, nor what happens when `!` is followed by a scalar. entitysource.md s.4b line 115 describes the same form and is silent on the tokenizer.

## Step 5. Entity source parser and placements (lines 112-123)

- BLOCKER, line 115 (read-with pointer to entitysource.md s.8): entitysource.md line 225-226 gives the class header as "origin = 3 BE f32 at `base`; axis = 9 BE f32 at `base+12`; LE u32 `nlen` at `base+48`; name at `base+52`", but `base` is never defined in s.8 (lines 214-247). Without it the origin and axis offsets cannot be placed. A plausible reading is `class_off + 4 + clen`, which is a guess, not a rule.
- CONFLICT, line 114: entity table test. tangoresource.md s.3 line 71 says the candidate is compressed (`compSize < uncompSize`); s.8 line 227 says `uncompSize >= 1024`. The guide says "both kept" (line 114, 2026-11-25 fold). A builder must still decide whether the entry must pass both.
- GUESS, line 115: next-record search. entitysource.md s.8 line 221 accepts prefix flags 1..15, but s.8 line 238 says the next-record search tests only `0x01`. The guide repeats "tests only 0x01 (G11)" without saying whether to match it. Records with flags 2-15 are then never found as "next", which changes the counts that the acceptance table fixes (21,142 and 145,400).
- GUESS, line 115 (the rule list omits it): resync. entitysource.md s.8 lines 241-242 describe `_resync` (search up to 0x10000 bytes for a header whose `size2` puts an end mark in place). The guide's rule list for step 5 does not mention it, and does not say whether to implement it. s.8 says chapter 6 expects zero undecoded entries.
- GUESS, line 117 (b): "sort LWO candidates by model_rank" gives no direction. map_export.md s.5.1 line 297 says "stable-sorted by model_rank" and entitysource.md s.6a line 184 says "uses the first". Only ascending picks `_ng` or base first, but neither text says "ascending".
- CONFLICT, line 116: second-transform count. The guide's own note says 38 records differ and the table in entitysource.md s.4a line 106 sums to 39; entitysource.md s.8 line 232 says "38 ... the s.4a table's 39 is not reproduced (K9 open)". Low impact, since placements use the first transform.
- CONFLICT, line 122: characters. The guide says the code's `^(pl|em|np|cp|am|ch)\d` treats `cp` and `ch` as characters while DECISIONS does not. map_export.md s.12 line 451 and entitysource.md s.6 line 169 agree with the code. A builder cannot tell which to implement. DECISIONS.md is not in my reading set.

Counts for step 5: BLOCKER 1, CONFLICT 3, GUESS 3.

## Step 6. LMB and MD6 readers (lines 125-131)

- CONFLICT, line 131 (Done when: "no LMB submesh is skipped except skip_material or non-finite") against models.md s.4a line 179: "Validity: counts below 10,000,000 / 50,000,000, and the submesh must end inside the file." Under that rule some submeshes are skipped for another reason. The guide does not say which governs.
- GUESS, line 127: the classification is by flags alone (31 list, 543 strip). models.md s.4a line 183 also treats any `0xFFFF` in the index buffer as a strip, and neither text says what to do with flags other than 31 and 543.
- GUESS, line 128: MD6 header. The joint-name start is written "`BE u32 @0x29 + 0x2D`" (models.md s.4b line 193). It reads as "the u32 at 0x29, plus 0x2D" but could also be an offset. The guide gives only `nJoints` at 0x30 and no other header offsets, and the bounds formula (`p + 424*tier - 4*nJoints`) needs `p`, the end of the names.

Counts for step 6: CONFLICT 1, GUESS 2.

## Step 7. Resolver (lines 133-140)

- STALE, models.md s.2e line 140 (not cited by the guide's rule lines, but in step 7's Read-with): "Resolver order for `.md6`: `.bmd6model`, `<stem>_ng`, then the `mesh` line ..." reads as a sequence with fallbacks. Line 141 of the same section and entitysource.md s.6 lines 162-163 say the `_ng` names are ordinary candidates in one pool, not a fallback. The guide follows the one-pool text (line 135). The superseded sentence has no marker.
- GUESS, line 135: tier (b) for static models. The guide says "tier b same basename in any folder, generated/models first, lowest index". entitysource.md s.6 line 153 says variant basenames (`_ng`, `_l1`) from other folders "compete in tier (b) as equals". So a base-named file in one folder and an `_ng` file in another tie on the key and the lowest entry index wins. The guide does not say whether variant order applies in tier (b).

Counts for step 7: STALE 1, GUESS 1.

## Step 8. Materials and textures, including VT (lines 142-156)

- GUESS, line 144 (decl lookup scope): decl_material.md s.10 line 238 and the guide's own text say the lookup order (chapter package first, then global) is "unverified for other chapters". A builder must choose. Line 152 has the same gap for standalone `.bimage` textures: "pkg_textures.py global index" gives no precedence.
- CONFLICT, line 154 (MAPF-OI-44) against virtual_textures.md s.9 lines 397-399: `vt_extract.safe_name` escapes `<>:"|?*%` and control characters as `%XX`, adds `~N` on a case clash, and writes the PNG names; map_export.md s.6 line 312 says the glTF, transmap and emission writers use `name.replace("/", "__")`. The PNG file names and the glTF URIs must agree. Only chapter 6 was compared (map_export.md s.12 line 448), so the two rules are not known to agree in other chapters.
- GUESS, line 149 (codec): the guide says the codec comes from `f21`, but gives no rule for values other than 3, 8, 10 and 11, or for a record whose size does not fit. bimage.md s.3 line 63 says `f21` 4 and 9 are accepted by the switch but unused. bimage.md s.11 line 183 says `decode_record` raises on mismatch. The guide does not say raise.
- CONFLICT, line 149 (BC1 colour rounding): the guide and bimage.md s.11 line 194 say interpolated colours are "rounded to nearest". bimage.md s.3 line 67 says each texel is "rounded once with `np.round` (half to even)". The two differ on ties by one level.
- STALE, bimage.md s.11 line 184: after the arrow, the text describes the 2026-11-17 state ("RGBA8 ... raises", "R8 ... decoded as BC3 with no error"). s.11 line 183 and s.12 line 226 supersede it (2026-11-18), but line 184 carries no marker. The guide follows s.12 (line 149 "R8 is written as grey RGBA, RGBA8 as w*h*4 bytes").
- STALE, decl_material.md s.3 line 51 links `pages_decoder_api.md`, which is not in the README index. Not followed; the step does not need it.
- INPUT, line 148: the VT page decode needs the retail `EvilWithin.exe` (not in the KB; reference_code/README.md line 18), plus unicorn and pefile. The KB text has no decoder, only the emulator copies in `reference_code/`. The step does not say whether a KB-only build may use those code copies; the builder brief allows reference code only where the prompt says so.

Counts for step 8: GUESS 2, CONFLICT 2, STALE 2, INPUT 1.

## Step 9. Lights (lines 158-171)

- CONFLICT, line 161: "Skipped classes: `idLightProbeArea` (457, probes)". The same line says "each `idLight` or `idLightProbeArea` row is cut ... to the next light row". lights.md s.8 lines 188-189 say each `idLight` or `idLightProbeArea` row "is sliced ... then decoded by `light_records.parse_lights`". map_export.md s.4.3 line 249 says skipped. Whether probe rows are decoded is not clear.
- CONFLICT, line 165, the large-fill threshold. Rule (b) says "raw radius in (1e-3, 200000]". The same line quotes the off reason text `"raw radius > 8000 render (large fill); parked off"`. lights.md s.8 line 228 has the same literal, and s.8 line 195 says 8,000 is the decode threshold and 200,000 the large-fill acceptance. map_export.md s.4.3 line 253 says "raw radius over 8,000". The condition and the literal text disagree; a builder must decide which the text describes.
- CONFLICT, line 165, parked union. The guide lists (a) colour max <= 0, (b) large fill, (c) `startOff` decoded true, and says the union is 208. lights.md s.5 line 146 says the 208 equals 110 + 98 "exactly" and "no separate category of 7 appears in this run". The rule as written does not say whether (c)-only lights would be added. Its VER-02 status (`open - conflict`) is noted in the guide itself.
- STALE, line 165: "215 would include the 7 real startOff lights". lights.md s.5 line 146 retires the 215 figure ("215 is retired") and the separate category of 7. The guide keeps the retired sentence without a marker.
- GUESS, line 166 (moveable parent): the guide says the light is "parented to the prop node of the same name". lights.md s.8 line 209 says "parent = the prop name" but line 229 says `light_node` = the lightInfo `node` key. The guide reads `node` nowhere. If `node` differs from the prop name, the parent is ambiguous.
- GUESS, line 169 (MAPF-OI-17) against lines 163-164 and lights.md s.8 line 212: the guide lists the frame of `lightRadius` and `lightCenter` as open, yet lines 163 and 164 and s.8 line 212 apply the `Aᵀ` rule to `lightCenter`. A builder applies a rule the guide calls open.
- GUESS, line 162-163 and lights.md s.1 line 51 and s.1b line 74: a `startOff` byte above 1 is "damage (null)" in s.1, and s.1b says a damaged ResourcePtr flag is "tolerated as in `Rd.resptr`" without defining the tolerance. The guide does not say how the walk continues after a damaged field, and so what `startOff` and the later fields become.
- INPUT, line 170-171: the post-fix per-chapter light counts are not in the KB (map_export.md s.4.3 line 257 says so; the guide line 171 says so). Only the total (5,798) and chapter 9 (482) can be checked.

Counts for step 9: CONFLICT 3, STALE 1, GUESS 3, INPUT 1.

## Step 10. Vegetation (lines 173-179)

- CONFLICT, line 175 against line 137 and entitysource.md s.6 line 166: map_export.md s.12 line 443 says the vegetation model "is resolved with `resolve_md6`". The guide's step 7 (line 137) and entitysource.md s.6 line 166 say `resolve_md6` is a legacy fallback that runs only when `extract_md6` returns nothing. Step 10 does not say which resolver the foliage path uses.
- GUESS, line 176: "not orthonormal (sheared)" has no threshold. The only tolerances in the KB are for statistics: entitysource.md s.8 lines 243-244 (row norm 0.99..1.01; `|cos|` above 1e-4), "used only for stats, not to drop rows". The writer's tolerance is in code the KB does not give. Line 179 says sheared rows "stay as ordinary matrix nodes", so the threshold decides which nodes become instances.
- GUESS, line 176 (map_export.md s.4.5 line 267): instances are "grouped per LMB basename", but the vegetation model is an md6 (`bg/bg0516.md6`). The key for md6 groups is not stated. The guide's cache key (line 192) is defined for LMB only.

Counts for step 10: CONFLICT 1, GUESS 2.

## Step 11. Emission (lines 181-188)

- GUESS, line 185: the values of `source`, `addprogram` and `materialmap` in the nine-key emission object are not given. Line 184 refers to `emission.json` with no schema anywhere in the step. decl_material.md s.8e line 226 names the keys, not their value types beyond `strength` (float, default 1.0).
- GUESS, line 188: "326 emissive materials". Line 184 says two materials "stay non-emissive". The step does not say whether those two are inside the 326. The acceptance row (line 37, "Emissive materials"; map_export.md s.4.2 line 238) depends on it.

Counts for step 11: GUESS 2.

## Step 12. glb writer (lines 190-198)

- CONFLICT, line 192 and line 139 against map_export.md s.6 line 311: the `cache_name` hash input is "the full resource path" in the guide (lines 139, 192) and map_export.md s.11 line 416, but "the full package path" in map_export.md s.6 line 311. A package path and a resource path are different strings. The dedupe key only needs to be consistent, but the step gives no rule for what the hashed string is.
- GUESS, line 193 (map_export.md s.11 line 417): node extras are `{layers, model, class}`. Which model string goes in `model` (the chosen LWO or md6, or the first listed) is not stated. The foliage extras (line 177) use the def model, a different rule.
- GUESS, line 192: md6 mesh key. `cache_name` is defined for LMB only. The md6 cache file is "basename without extension + `.md6mesh`" (line 135; models.md s.2e line 141). Whether md6 meshes are shared by `cache_name` or by basename is not said. map_export.md s.6 line 311 says the md6 key is collision-free in the 14 chapters.
- GUESS, line 192: material order. The glb writer's order is "first use" (map_export.md s.11 line 420; decl_material.md s.8e line 228 for texture indices). The guide does not state it, and texture indices depend on it.

Counts for step 12: CONFLICT 1, GUESS 3.

## Step 13. Chapter driver and cache (lines 200-204)

- GUESS, line 202 (map_export.md s.1.3 line 57): the skip test compares "stored inputs and output descriptors". The KB defines the input signature (file size and mtime, package content key) but not what an output descriptor contains.
- CONFLICT, line 202 against map_export.md s.1.3 line 55: the package key is "size plus sha256 of its header and entry table" in s.1.3, but tangoresource.md s.8 lines 229-231 hashes the head bytes, the directory bytes, `entry_off` and the entry count. Step 3 (line 102) uses the tangoresource version.
- CONFLICT, line 202 against map_export.md s.1.3 line 57: `SCRIPT_INPUTS` at "`export_chapter.py` l.99-125" (guide) and "(l.99-113)" (s.1.3). Only the range differs; low impact.
- INPUT, line 202: the materials and emission step versions are not given anywhere in the read set. The new versions (placements 4, gltf 5, textures 4, lights 2, validate 2) cite map_export.md s.2, which step 13 does not list on its Read-with line.

Counts for step 13: GUESS 1, CONFLICT 2, INPUT 1.

## Step 14. Validation (lines 206-211)

- BLOCKER, line 208 (map_export.md s.12 line 446, MG17 "open"): the structural checks in `validate_glb.py` `validate()` are not enumerated anywhere in the KB. The acceptance rows "Validation errors 0" (line 42) and "validator 0 errors" (chapter 9 row 19, line 73) and Done-when (line 211) cannot be implemented as written.
- BLOCKER, line 208 and acceptance line 43: the cross-check's expected value ("max abs error over 20 placements") is not recorded. The guide says to take it "from a clean run" (line 208), but no clean-run value is in the KB, so the check cannot pass or fail.
- INPUT, line 210: the reference glb used for node pairing and the compare results are not in the KB. The comparison cannot run from KB text alone.
- GUESS, line 210: "pair nodes by identity (path)". The node path is not defined in this step; names are defined in steps 10 and 12.
- GUESS, map_export.md s.1.2 line 45 (cited by step 14): the contents of `logs/validate.log` and `validation.json` are not defined.

Counts for step 14: BLOCKER 2, INPUT 1, GUESS 2.

---

## Counts per kind (all sections)

| Kind | Count | Where |
|---|---:|---|
| BLOCKER | 4 | step 2 (1), step 5 (1), step 14 (2) |
| CONFLICT | 13 | step 5 (3), step 6 (1), step 8 (2), step 9 (3), step 10 (1), step 12 (1), step 13 (2) |
| GUESS | 26 | step 2 (1), step 4 (1), step 5 (3), step 6 (2), step 7 (1), step 8 (2), step 9 (3), step 10 (2), step 11 (2), step 12 (3), step 13 (1), step 14 (2), prerequisites and acceptance (3) |
| STALE | 4 | step 7 (1), step 8 (2), step 9 (1) |
| INPUT | 6 | prerequisites (1), acceptance (1), step 8 (1), step 9 (1), step 13 (1), step 14 (1) |
| Total | 53 | |

Steps 1 and 3 have no items.

## The five items most likely to break a build

1. **Step 5, line 115 and entitysource.md s.8 lines 225-226.** The class header is given at `base`, which is never defined. Origin and axis offsets, and so every placement transform, cannot be fixed from the text.
2. **Step 5, line 115 and entitysource.md s.8 lines 221, 238, 241-242.** The next-record search tests only `0x01` although prefixes 1..15 are accepted, and resync is not in the guide's rule list. Both change the record counts the acceptance table fixes (21,142 in ch9; 145,400 in total).
3. **Step 8, line 154 against virtual_textures.md s.9 lines 397-399 and map_export.md s.6 line 312.** PNG names use `safe_name` escapes while glTF URIs use `replace("/", "__")`. Textures outside chapter 6 may not resolve.
4. **Step 9, lines 165-166 against lights.md s.8 lines 195, 209, 228 and map_export.md s.4.3 line 253.** The large-fill condition (200,000 or 8,000), the literal off-reason text, the parked union (208 or 215) and the moveable parent (prop name or `node` key) all disagree or are undefined. The 5,798 and 208 totals and the moveable parents depend on them.
5. **Step 2, lines 95-97 and tangoresource.md s.8 line 236.** The name-pool self-test is the gate for shift 0, but its "extension against magic" check and the pass rules for the other two checks are not in any cited section (tangoresource.md s.4 is not on the Read-with line).

Steps 14's two blockers mean a build cannot say whether it passed. They are listed under step 14 and not among the five, since they affect verification rather than the output.
