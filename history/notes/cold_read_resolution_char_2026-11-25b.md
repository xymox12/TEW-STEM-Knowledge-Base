# Cold-read resolution b, character exporter rebuild guide (2026-11-25)

Run: `review_00_cold_read_char_2026-11-25b`, second cold read of `pipelines/character_export_rebuild.md` after this morning's resolution (`cold_read_resolution_char_2026-11-25.md`). Ground truth: `tew_character_export` (branch release-fixes) and the map scripts it imports, read only. Nothing was run against game data. Every new line in the KB carries `(2026-11-25, cold-read resolution b; [code file:function, lines])`.

## Summary

- Items: 56 (round 1) -> 41 (round 2): BLOCKER 3 (round 1: 6), CONFLICT 8 (11), GUESS 17 (17-18), INPUT 11 (18), STALE 2 (3).
- Verdicts: 25 VALID, 4 KNOWN-OPEN (items 11 = CHR-O32, 27 = CHR-O31, 18 and 35 = CHR-O36), 7 ALREADY-ANSWERED, 5 INVALID.
- Origin of the 41 (by topic match with the round 1 table): 20 new, 9 repeats of round 1 topics that were already answered (items 3, 4, 6, 12, 13, 14, 25, 36, 41), 4 known-open (11, 18, 27, 35), 8 regressions (1, 2, 5, 15, 20, 28, 39, 40).
- Regressions: all eight are incomplete propagation of this morning's fixes: a correction was made in one place and its twin was left (heading of the rig-input bullet after "it can be regenerated"; step 9 and s.17.9 text after the same change; the decl-to-file sentence written with the `.md6`/`.bmn` names; step 6 Rules sentence after the Inputs line was rewritten; step 6 Inputs line after the Outputs line was reworded; step 9 "no id of the five reaches it" against Kidman's `cp0376`; step 14 CG16 after step 12 was updated; the fold log link after the Read-first line was marked). They are fixed. The three most useful finds of this round: (1) the vertex-count role rule counts vertices over ALL submeshes of BOTH meshes (`pl0000_ng` and `pl0010_ng`), skips id 0, so `origin` has 0 and `cloth_04`/`cloth_06` are `helper:unused` by vertex use (character_rig.md s.9 only says they can deform); (2) `GENERIC_HAIR` has the same numbers as `HAIR_SPEC` and is chosen by `lash`/`hair` token only when `_s.png` exists; (3) the guide's character steps did not list the entity-record, decl-grammar and `.vmtr` sections of the map-side files; pointers added to steps 2 and 7 (step 1 already had map steps 1-4, 6, 8).
- Files changed: `pipelines/character_export_rebuild.md`, `pipelines/character_export.md`, `formats/character_rig.md`. No `history/` file other than this note.

## Item table

Round 1 ref = topic of the first note's table, where there is one. Verdict kinds: VALID, KNOWN-OPEN, ALREADY-ANSWERED, INVALID. Regression = introduced or left inconsistent by this morning's resolution.

| # | kind | location | verdict | answer (code cite) | KB home now |
|---|---|---|---|---|---|
| 1 | STALE | guide Prerequisites, rig-input heading | VALID, regression | Heading said none of the three inputs can be regenerated; this morning's P4 edit struck that for `hinges_stored.json` only in the third bullet. Heading rewritten: hinges regenerable (13.8), `hierarchy_stored` has a stand-in, `package_inventory` skipped. | guide Prerequisites |
| 2 | CONFLICT | guide L16 vs step 9 "Required inputs" vs character_export.md s.17.9 | VALID, regression | `rig_hinges.py` `main` is fully specified in character_rig.md s.13.8, so "regenerable" wins; the step 9 paragraph and the s.17.9 bullet struck in place and reworded. | guide step 9; character_export.md s.17.9 |
| 3 | INPUT | guide L13-15 two inputs only for the reference run | ALREADY-ANSWERED | Prerequisites "Who needs which": `hierarchy_stored.json` only for the reference rigged `pl0000`, `package_inventory.json` only for the helper check; "A KB-only build does not read it". | guide Prerequisites |
| 4 | INPUT | guide L12 `--out` form of `main` | ALREADY-ANSWERED | Same line: the `main` form is not recorded and the code of `main` is not available; the reference recipe on `release-fixes` is given (`export_character.py` l.325, l.510-511). Round 1 P1. | guide Prerequisites, Commands bullet |
| 5 | GUESS | guide L15 decls into `.md6` / `.bmn` | VALID, regression | `load_tables` labels each table by the `mesh "..."` line inside the decl (`pl0000` gives body, `pl0020` gives coat), file names only fall back (`helper_rules.py` l.147-157). Convention stated: `--md6` body decl `pl0000.md6.decl`, `--bmn` coat decl `pl0020.md6.decl`. | guide Prerequisites (rig inputs), step 6 |
| 6 | INPUT | guide L18 Three.js and `env/` faces | ALREADY-ANSWERED | "Viewer assets" bullet: names the files, r160 public, cubemap not rebuildable, image-based light only. Round 1 P5. | guide Prerequisites |
| 7 | GUESS | guide step 0 module table | VALID | Added rows: `pkg_entities.py` (step 2; `pkgscan.py` l.51, l.329-330), `export_chapter.build_info` (step 12; `export_chapter.py` l.71-77, l.310-328; `export_character.py` l.277, l.631, l.1197), and the pointer for map `validate_glb.py` (map step 14). | guide step 0 |
| 8 | INPUT | guide step 1 exe, `.pages`, `.vmtr` are game data | INVALID | They are the stock install, an input of every rebuild by design (Prerequisites "Retail exe", `reference_code/README.md`); a builder is given the install, not its contents. | no change |
| 9 | GUESS | guide step 1 acceptance 254 / 610 scope | VALID (low) | The pair is a historical regression figure (character_rig.md s.5) with no recorded scope; by code logic only the 14 main packages create mesh records (`pkgscan.py` `_scan_package` l.260-292) [assumption]. Marked not a build criterion; step 2's 1,157 is the criterion. | guide step 1 |
| 10 | BLOCKER | guide step 2 Read-with lacks entity records | VALID | Added to step 2 Read-with: entitysource.md s.1-2, s.8, tangoresource.md s.8 "Entity table lookup", map step 5. States that the character step uses class, model names and layers only (`character_table._records` l.368-384) and that entityDef/md6def are read by regex, not the decl grammar (`pkgscan.py` l.220-254). | guide step 2; module table |
| 11 | GUESS | guide step 4 sibling order unconfirmed | KNOWN-OPEN, CHR-O32 | Step 4 now names CHR-O32 and says the step's own check cannot see sibling order (same node set); the first checks that can are step 9 node indices and skin joint order. Round 1 4-1. | guide step 4 |
| 12 | INPUT | guide step 4 acceptance 222 nodes from the exporter's two glbs | ALREADY-ANSWERED | Step 4 acceptance (reworded this morning): "historical comparison of the two reference files, so it is checked only at step 9". Round 1 4-2. | guide step 4 |
| 13 | GUESS | guide step 5 check cannot see scale or body-vs-head bind | ALREADY-ANSWERED | Step 5 "Which bind": "The rebuild's own bind check is tautological and does not see either choice"; Pitfalls CHR-B02 "the bind check cannot see it"; steps 8 and 9 vertex comparisons catch both. | guide step 5 |
| 14 | INPUT | guide step 5 Blender import | ALREADY-ANSWERED | Step 11 Folded note: the Blender import is a user GUI run (B4) and stays open; np00xx base bind figure is a comparer figure. | guide step 11, step 14 |
| 15 | CONFLICT | guide step 6 Rules "extracted by name from the package inventory" | VALID, regression | This morning's edit rewrote the Inputs line to exact decl paths but left the Rules sentence. Struck; `_ensure_sources` (`helper_rules.py` l.121-135) is only the repo tool's route and CHR-O23 makes inventory labels unreliable. | guide step 6 |
| 16 | GUESS | guide step 6 vertex-count rule: which vertices | VALID | Counts vertices over ALL submeshes of body `pl0000_ng` (31) and head `pl0010_ng` (9), no `HEADLESS` filter, no coat; one per vertex per distinct nonzero id among the 4 raw joint bytes, weights ignored; name via each mesh's own slot table; shared names summed; id 0 skipped so `origin` is always 0 (`rig_hierarchy.py` `skin_stats` l.408-422, `build` l.447-458; `md6mesh_parse.py` l.49, l.120). | guide step 6; character_rig.md 13.6 pointer |
| 17 | CONFLICT | guide step 6 `cloth_04`/`cloth_06` unused vs character_rig.md s.9 | VALID | Not a conflict once "capable" is not a role: s.9 lists names present in both skeletons that can deform; the role is vertex use alone, and the legacy table has `cloth_04`, `cloth_06` unused. Followed the code; s.9 and s.4.1 annotated in place; the exact meaning of the rigging report's list is [assumption]. Proposed CHR-O40. | character_rig.md s.9, s.4.1, 13.6; guide step 6 |
| 18 | INPUT | guide step 6 acceptance needs `hinges_stored.json` | KNOWN-OPEN, CHR-O36 | The file is regenerable from the step 9 glb (13.8); equality with the original is untested (CHR-O36). Step 6 acceptance now says so. | guide step 6, step 11 |
| 19 | GUESS | guide step 6 "~30 expected for a knee at 60" | INVALID | A diagnostic of an old wrong-order bug on the viewer preset (character_rig.md 6.3), not an acceptance value; the criteria are 36 / 63 / 44.998. Clarified in the step. | guide step 6 |
| 20 | GUESS | guide step 6 Inputs "posed local rotations" vs Outputs | VALID, regression | This morning's 6-4 fix changed the Outputs line only. Inputs now: no animation or pose is a build input; a pose is only the acceptance test input. | guide step 6 |
| 21 | BLOCKER | guide step 7 / character_export.md 17.4 `GENERIC_HAIR` | VALID | Values from `prepare_export_textures.py` l.78-86: hair 0.70 / 0.15 / 0.15..1.00 / aniso 0.75 / factor 1.0; lash 0.62 / 0.10 / 0.20..0.90 / 0.50 / 0.8, the same as `HAIR_SPEC`. Selection l.265-266, l.394-397: key = lower-cased last path component; `lash` first, else `hair`; only for non-legacy ids and only when `_s.png` exists. | guide step 7; character_export.md 17.4 |
| 22 | BLOCKER | guide step 7 Read-with lacks decl grammar and VMTR | VALID | Added decl_material.md s.8a-8b, virtual_textures.md s.1 and map steps 4 and 8 to step 7's Read-with (`material_resolver.py` parses decls with `build_materials.parse_decl`). | guide step 7 |
| 23 | CONFLICT | guide `textures/coverage/` vs character_export.md `_textures/coverage/<safe>_a.png` | VALID | Code writes `<id>/textures/coverage/<safe>_a.png` (`decode_vt_coverage.py` l.154-166; read at `prepare_export_textures.py` l.337, `analyze_coverage_usage.py` l.78); the shared cache holds `<sha1 key>.png` (l.50-60, l.103-111). The topic file row struck; module docstring (`char/`) is wrong (CHR-O39). | character_export.md 17.2 table |
| 24 | GUESS | guide step 7 "spec roughness 0.55 to 0.70" | VALID (low) | It is the output range of the hair roughness map (0.70 - 0.15 x n down to 0.55; eyelash 0.62 to 0.52), not a constant; keyed values given with the constants. | guide step 7 |
| 25 | INPUT | guide step 7 ninth normal slot | ALREADY-ANSWERED | Step 7 acceptance (this morning, 7-7): not derivable from code; a builder takes the nine from the reference glb's `normalTexture` slots. | guide step 7 |
| 26 | INPUT | guide step 8 acceptance needs the reference glb | INVALID | The reference glb is the comparer's artifact; the KB gives the numbers a builder is checked against (counts, sizes, tolerances). Same design as every step's acceptance. | no change |
| 27 | GUESS | guide step 9 slot order unverified on `pl0000` | KNOWN-OPEN, CHR-O31 | The step said "proposed open item CHR-O31"; the row now exists. Step 9 names CHR-O31 as KNOWN OPEN with its next step. Round 1 9-1. | guide step 9 |
| 28 | CONFLICT | guide step 9 "no id of the five reaches it" vs step 10 and Kidman `cp0376` | VALID, regression | Real conflict: `pl1000` has `cp0376`; with `--attachments` it would get `<mesh>_attachment` (`export_character_rigged.py` l.296-309, l.444-449). The five-id reference ran `--attachments` on `em8400` only. Wording fixed in steps 9 and 10 (this morning's step 10 text repeated the claim). | guide steps 9, 10 |
| 29 | CONFLICT | guide step 9 role `head` vs `head_prop` | VALID (low) | Two names for one mesh: `default_sources[].role` `head_prop` (table) and the rigged exporter's own role `head` by list position 1; `mesh_name` maps both to `head_mesh` (`export_character_rigged.py` l.112, l.178-179). "Record 1" = position 1 of `default_sources`. | guide step 9; character_export.md 17.2 |
| 30 | INPUT | guide step 9 acceptance needs the reference rigged glb | INVALID | As 26. | no change |
| 31 | GUESS | guide step 10 `cp0376` route | VALID | Route follows where the mesh comes from: an `AttachingItemList` mesh file (`attach_indices`) goes through `plan_external`, so `cp0376` is external (root `pelvis` exists in the base, target `pelvis`); `plan_weapons`' "body-weighted, left in place" applies to submeshes inside a base mesh (e.g. `pl5100` `wp0800`) (`export_character_rigged.py` l.296-309; `char_rig.py` l.221-297). Both routes end on `pelvis`, so the acceptance does not separate them. | guide step 10 |
| 32 | GUESS | guide step 10 `AttachingItemList` parsing | VALID (low) | Regex over the whole entityDef text `item\[\d+\]\s*=\s*"([^"]+\.md6)"`, `inherit` chain depth 12, filters in `_attachments` (`pkgscan.py` l.220-238; `character_table.py` l.122-131, l.501-531). | character_export.md 17.3; guide step 10 |
| 33 | CONFLICT | guide step 11 (b) glb name vs step 9 | VALID | `out/sebastian_rigged_stored.glb` is the legacy no-`--character` output name (`export_character_rigged.py` l.313-314; `build_viewer.py` l.83 message); the orchestrator writes `<id>/out/<id>_rigged.glb` (l.320-322); `rig_hinges.py` reads any path (l.61-62). Step 11 now says use the step 9 file. | guide step 11; character_rig.md 13.8 |
| 34 | GUESS | character_rig.md 13.8 names without side prefix | VALID (low) | Code builds `<s>_<name>` with `s` in `l`, `r`; `jaw`, `head`, `jaw_tip`, `nose_center` have none; palm normal negated for `s == "r"` (`rig_hinges.py` l.115-198). Also fixed the doc's wrong default glb name (code default `out/sebastian_rigged.glb`, l.61). | character_rig.md 13.8 |
| 35 | GUESS | guide step 11 hinges untested against original | KNOWN-OPEN, CHR-O36 | Step 11 now names CHR-O36 on the line. Round 1 11-1. | guide step 11 |
| 36 | GUESS | guide step 12 cache acceptance, key content | VALID (low) | Key parts given: `file_sig` (path, size, mtime_ns), `tree_sig` (count, bytes, newest mtime), `script_sig` (name + sha256), step version when above 1 (`export_character.py` l.111-175). A KB-only build keys on its own scripts; behaviour is the criterion. | character_export.md 17.2; guide step 12 |
| 37 | INPUT | guide step 13 map `validate_glb.py` | VALID | Step 13 Read-with now points to map step 14 and `map_export.md` s.12 MG17 (the check list). | guide step 13, step 0 |
| 38 | GUESS | guide step 13 six table characters validate | INVALID | The figures are recorded in s.8 as "not re-run"; the acceptance is run by the builder on the stock install, which is an input. Read-with now says so. | guide step 13 |
| 39 | STALE | guide step 14 "CG16 open" vs step 12 | VALID, regression | Step 12 was updated this morning; step 14 line struck and pointed to character_export.md s.17.2 "Schemas". | guide step 14 |
| 40 | CONFLICT | guide fold section links `history/` | VALID, regression | Read-first line was marked this morning; the fold log link was not. Marked owner/comparer only. | guide, "Folded 2026-11-25" |
| 41 | GUESS | guide step 15 check 11 "presets move the joints" | VALID (low) | Step 11 says there is no recorded test and the viewer was never built. Check 11 reworded to the offline hinge and curl numbers; the page check has no criterion. | guide step 15 |

Counts: VALID 25 (items 1, 2, 5, 7, 9, 10, 15, 16, 17, 20, 21, 22, 23, 24, 28, 29, 31, 32, 33, 34, 36, 37, 39, 40, 41); KNOWN-OPEN 4 (11, 18, 27, 35); ALREADY-ANSWERED 7 (3, 4, 6, 12, 13, 14, 25); INVALID 5 (8, 19, 26, 30, 38).

Not fillable from code: none new. Still stated as unknown: the `main` form of `--out` (item 4), the ninth normal slot (item 25), the `pl0000` slot-order and sibling-order re-checks (items 27, 11).

## Proposed open items (rows for `registries/open_items.csv`; header `id,area,item,status,where_seen,next_step,source,priority`)

| id | area | item | status | where_seen | next_step | source | priority |
|---|---|---|---|---|---|---|---|
| CHR-O38 | viewer | `rig_hinges.py` usage text (l.27) names `out/sebastian_rigged_stored.glb` as the input, but the code default is `out/sebastian_rigged.glb` (l.61); `build_viewer.py` l.83 names the stored file | open (doc bug) | `rig_hinges.py` l.27, l.61; `build_viewer.py` l.83 | Make the usage text and the default agree | cold_read_resolution_char_2026-11-25b.md (33) | low |
| CHR-O39 | coverage | `decode_vt_coverage.py` docstring (l.15) says masks are written to `char/<safe>_a.png`; the code writes `textures/coverage/<safe>_a.png` (l.154-166) | open (doc bug) | `decode_vt_coverage.py` l.15 vs l.154-166 | Fix the docstring | cold_read_resolution_char_2026-11-25b.md (23) | low |
| CHR-O40 | roles | That `cloth_04` and `cloth_06` have 0 vertices in `pl0000_ng` and `pl0010_ng` is inferred from the legacy role table and the vertex-count rule; the vertex counts themselves were not read | open (inference) | character_rig.md s.9, 13.6; `rig_hierarchy.py` l.447-458 | Print the per-joint vertex counts of both meshes and confirm `cloth_04`, `cloth_06` = 0 and `cloth_05` > 0 | cold_read_resolution_char_2026-11-25b.md (17) | low |
| CHR-O41 | hair | `GENERIC_HAIR` rows (non-legacy hair and lash maps) were not compared pixel by pixel with a reference; for Kidman only the presence of the three maps was checked | open | character_export.md s.17.12; `prepare_export_textures.py` l.78-86 | Build the Kidman (`pl1000`) hair and eyelash maps with the documented rows and compare with a reference export | cold_read_resolution_char_2026-11-25b.md (21) | low |
| CHR-O42 | viewer | The legacy no-`--character` rigged file (`out/sebastian_rigged_stored.glb`) and the orchestrator's `pl0000/out/pl0000_rigged.glb` come from the same code with different output names; equality of the two, and so of `rig_hinges.py` output from either, is not compared | open (assumption) | `export_character_rigged.py` l.313-322 | Diff the two glbs and the two hinge tables | cold_read_resolution_char_2026-11-25b.md (33) | low |

## Requests for other files

- `README.md` index (history/notes list): add this note, `history/notes/cold_read_resolution_char_2026-11-25b.md` (second character cold-read resolution).
- `registries/open_items.csv`: append CHR-O38 to CHR-O42 above; update the row count text in README.md (208 -> 213) and STATUS.md (not edited here).
- `formats/entitysource.md` s.8 (map resolver's file): add one line that the character table's `_records` reads only `name`, `class`, `entity_def`, `models` and `layers` of each record, so the character guide's new pointer to s.1-2 and s.8 has a stated scope. Check that `models` (the list `pkgscan.py` stores per record) is described there.
- `pipelines/map_export_rebuild.md` steps 4, 5, 8 and `formats/decl_material.md` s.8a-8b, `formats/virtual_textures.md` s.1: the character guide now points at them (steps 1, 2, 7, 13); keep their numbers and section letters stable. No content change needed.
- `formats/bimage.md` s.11: the request of round 1 (bit replication sentence) is unchanged and still open for the other resolver.

## Reader report (verbatim, `/home/claude/rebuild_test/review_00_cold_read_char_2026-11-25b/COLD_READ.md`)

# Cold read: character export rebuild guide (review_00_cold_read_char_2026-11-25b)

Guide read: `pipelines/character_export_rebuild.md` (352 lines, as folded 2026-11-25).
Reader rules: `README.md`, the guide, and the topic sections its "Read with:" lines name. Nothing under `history/`, `checks/`, `rebuild_test/`, `code/`, `kb_base*` was opened. No code was run and no game data was touched.

Sections read: `pipelines/character_export.md` s.1-s.10, s.13, s.17.1-s.17.14 (s.11, s.12, s.14-16 and Sources not read: no step points to them); `formats/character_rig.md` s.1-s.10, s.13.1-s.13.12, s.14; `formats/tangoresource.md` s.1-s.3, s.8; `formats/virtual_textures.md` s.3-s.6, s.9-s.10; `formats/bimage.md` s.1-s.3, s.7, s.11; `formats/decl_material.md` "Character-side additions" and s.4; `formats/models.md` "Character-side additions"; `reference_code/README.md`; `pipelines/map_export_rebuild.md` steps 1-8 (followed from character step 1 as the map-side readers).

Not read, and why: `formats/decl_material.md` s.8a-8e and `formats/virtual_textures.md` s.1 are named only inside map step 8's Read-with lines, not by any character step. Item 23 below depends on this.

Kinds: BLOCKER (a fact the step needs and cannot find), GUESS (the text allows two readings or is silent), CONFLICT (two statements disagree), STALE (superseded text with no replacement, or a claim the guide's own correction has overtaken), INPUT (an input the KB says is not included).

---

## Prerequisites and quick start (lines 7-19)

1. **STALE** line 13: heading "THREE RIG INPUTS ARE NOT IN THE KB AND CANNOT BE REGENERATED FROM IT" is not updated. Line 16 corrects the third input: "~~cannot be regenerated from the KB~~ → it can". The heading still says all three cannot.
2. **CONFLICT** line 16 ("it CAN be regenerated", from character_rig.md s.13.8) vs line 181 in step 9 ("not in the KB and not regenerable from it") vs `pipelines/character_export.md` line 389 ("cannot be regenerated from it"). character_rig.md s.13.8 (line 415-420) gives the algorithm, so line 389 is the one that disagrees with the rest.
3. **INPUT** lines 13-15: `rig/hierarchy_stored.json` and `hierarchy_search/package_inventory.json` are not in the KB and cannot be regenerated from it. They are needed only by the reference run (line 14-15), not by a KB-only build.
4. **INPUT** line 12: the `--out` form that worked on `main` is not in the KB. The reference run must use `release-fixes` or `damage-export`, as the line says, but the recipe to make the reference is not recorded.
5. **GUESS** line 15: "put the two decls of step 6 into `<work>/helper_drivers/pl0000.md6` and `pl0000.bmn`" does not say that the body decl goes to `.md6` and the coat decl to `.bmn`. The flags `helper_rules.py --md6 <file> --bmn <file>` appear nowhere else in the KB.
6. **INPUT** line 18: Three.js r160 `lib/` and the six `env/saveroom_main_*.png` faces are not in the KB. The faces cannot be rebuilt from the guide, so the viewer (step 11) cannot be completed from the KB.

## Step 0: module map (lines 23-51)

7. **GUESS** line 51 and the table at lines 27-50: the module table does not map three map-side modules that the character code uses. `pkg_entities` (entity table lookup, tangoresource s.8) has no step. `export_chapter.build_info` (game build, which sets `textures_available` and the build gate; character_export.md line 289 and line 313) has no step. Map `validate_glb.py` (step 13) is listed with no section.

## Step 1: package reader and map readers (lines 53-63)

8. **INPUT** lines 57-58: the VT decode needs `EvilWithin.exe` from the stock install. The KB says the exe is game data and not included (`reference_code/README.md`, "Not copied, and why"). The `.pages` and `.vmtr` files are game data too.
9. **GUESS** line 63: "`--family pl` mesh resources: 254 before the name-pool fix, 610 after". The scope is not stated: 29 packages or the 14 main packages. Line 73 and character_rig.md s.13.11 (line 457) say the scope changes the count, and this line does not say which one.

## Step 2: character discovery (lines 65-75)

10. **BLOCKER** lines 67 and 69, 72: the step needs entity records (spawn counts, entity class, model names, assembly rows). Its Read-with (line 67) names character_export.md s.4, s.17.3, s.17.11 and character_rig.md s.1, s.10, s.13.11. None of them gives the entity-record byte format. The KB has it in `formats/entitysource.md` s.8 and map step 5 (`pipelines/map_export_rebuild.md` lines 112-124), and in the "Entity table lookup" bullet of `formats/tangoresource.md` s.8. The character guide never points to any of them. A builder who follows the listed sections cannot write the reader.

## Step 3: mesh reader (lines 77-88)

No items. Read-with, layout, offsets (`0x1A9D`, `0x27CC`, `0x474C`) and counts are consistent across character_rig.md s.13.1, s.13.10 and the guide.

## Step 4: stored skeleton (lines 90-101)

11. **GUESS** line 99: the sibling-order rule `(rank, name)` is fully written. The same line says it is unconfirmed on pl0000 ("the fix is unconfirmed on `pl0000` [assumption]"). The rule decides node indices and the skin joint order (step 9 line 192, checked at line 197), so an error here would not show in the step 4 check.
12. **INPUT** line 101: the acceptance (222 nodes, 0 transform differences over 1e-6) is taken from "the exporter's reference glbs (the stored and the inferred rigged file)". The inferred rigged file is not in the KB, and `pipelines/character_export.md` line 161 says the current code does not generate it.

## Step 5: bind pose (lines 103-113)

13. **GUESS** lines 111-112 and 113: the step's own check (line 113, joint global times IBM = identity within 1e-4) cannot see the 1/128 scale error (line 112, CHR-B02) or the body-vs-head bind choice (line 111: "does not see either choice"). Only the step 8 and step 9 vertex comparisons can catch these.
14. **INPUT** line 113: "Blender import (user run): one armature `sebastian_rig`, 207 bones" is a GUI run that cannot be repeated from the KB. "np00xx assembly: base bind matches all 128 reference nodes with error 0" needs the reference glb.

## Step 6: helper joints and drivers (lines 115-128)

15. **CONFLICT** line 121: "The two source files are extracted by name from the package inventory (`trace_helper_refs.py`)". Line 15 and line 119 give the exact decl paths, and `pipelines/character_export.md` line 53 says the inventory labels are shifted (CHR-O23). Line 121 describes the route the guide says is unreliable.
16. **GUESS** line 123: the vertex-count rule (`helper:attach` if vertices = 0, `helper:unused` if vertices = 0) does not say which vertices are counted: body mesh only, head mesh only, or the merged tree. Shared joints make this matter. Also, character_rig.md line 347 and this guide's line 85 send vertices with an unresolved id to `origin`, so `origin`'s count may not be 0.
17. **CONFLICT** line 123 (`helper:unused` list includes `cloth_04` and `cloth_06`, 0 vertices) vs character_rig.md line 260 (s.9: "Deformer-capable shared joints in skins: ... cloth_04, cloth_05, cloth_06") and line 93 (s.4.1, shared names). If `cloth_04` and `cloth_06` have 0 vertices, they are not in any skin.
18. **INPUT** line 128 (upper-arm pose check): "about the hinge axis `local` of `rig/hinges_stored.json`". This file is an input the KB does not include and does not regenerate in a verified way (items 2 and 35). The check therefore cannot run from the KB.
19. **GUESS** line 128: "~30 is expected for a knee at 60 deg" is an approximate value with no exact pass criterion.
20. **GUESS** line 119: the Inputs line lists "the posed local rotations of the driver joints". Line 120 says per-frame helper rotations are out of scope for this build. The two statements do not agree on what the step consumes.

## Step 7: materials and textures (lines 130-158)

21. **BLOCKER** line 145 ("Constants: legacy `HAIR_SPEC` (17.4, 17.11)") and `pipelines/character_export.md` line 349 (`GENERIC_HAIR` "(same by token `hair` / `lash`)"). Non-legacy hair and lash constants have no values anywhere in the KB. Non-legacy ids with a hair `_s` map exist (character_export.md line 444 cites `pl1010_hair_c_ng`, Kidman). "Same" can be read as the `HAIR_SPEC` numbers, but the KB does not say so.
22. **BLOCKER** line 132 (Read-with) and line 134 ("decl (parsed decl params)"): decl parsing needs the brace grammar (`formats/decl_material.md` s.8a) and the VMTR rect lookup (s.8b), and the rect index needs `formats/virtual_textures.md` s.1. None of these is in this step's list. They are reached only through map step 8's Read-with (`pipelines/map_export_rebuild.md` line 142-146). A builder who follows the listed sections has no decl parser and no `.vmtr` reader.
23. **CONFLICT** line 135 (outputs: `textures/coverage/<safe>_a.png`) vs `pipelines/character_export.md` line 301 (`_textures/coverage/<safe>_a.png`, the shared cache, and `textures/coverage.json`) and line 356 (the gate reads `textures/coverage/<safe>_a.png`). The topic file contradicts itself, and the guide follows one of the two.
24. **GUESS** line 152: "spec roughness 0.55 to 0.70" gives a range without a key. The keyed values are in character_export.md s.17.4 (line 350: hair 0.70 base, eyelash 0.62, and so on).
25. **INPUT** lines 155-156: the per-slot PSNR acceptance needs the reference export images, which are not in the KB. Line 156 names eight normal slots and says the ninth "is not named in the KB"; the builder must take it from the reference glb's `normalTexture` slots.

## Step 8: static textured glb (lines 160-175)

26. **INPUT** line 175: "POSITION, NORMAL, TEXCOORD_0 and indices equal to the reference (max diff 1e-6); node matrices equal" needs the reference glb. The KB gives numbers (counts, byte sizes) but not the file.

## Step 9: skinned glb (lines 177-198)

27. **GUESS** line 191: the slot-order rule is verified on seven set variants, not on pl0000. The same line records that 5,991 of 48,093 pl0000 vertices (12.5%) still differed in passes 3 and 4, and that the two partial explanations are not reconciled. Line 197 tests joint sets and weights only, so a wrong slot order on pl0000 would pass the step's acceptance.
28. **CONFLICT** line 188: "no id of the five reaches it" (the `<mesh>_attachment` node). Step 10 line 204 says an external item such as `cp0376` gets that node, and character_export.md line 102 lists `pl1000` (Kidman) with `cp0376`. Kidman is one of the five ids (`pipelines/character_export_rebuild.md` line 307, step 20). It would reach the node with `--attachments`, which the five-id reference did not run.
29. **CONFLICT** line 188: the head role is named `head` ("`head` role: record 1 of `pl0000`"). `_inventory/characters.json` names the role `head_prop` (character_export.md line 317). "Record 1" is an index into a code list the KB does not describe.
30. **INPUT** line 197: acceptance (body 149 and head 67 joints in the reference order; per-vertex joint sets and weights for 48,093 vertices) needs the reference rigged glb. The KB gives the numbers only.

## Step 10: attachments (lines 199-208)

31. **GUESS** line 204: `cp0376` is called an external item (`plan_external`, its own node, skin `{origin, target}`). character_rig.md s.13.7 line 408 says a weapon submesh whose root is a body joint (holster or hip) "stays in its authored place" (`plan_weapons`). The KB does not settle which route `cp0376` takes, and the step's acceptance ("`cp0376` stays on `pelvis`") fits both.
32. **GUESS** line 203: "`AttachingItemList` items (`item[]` `.md6` lines in entityDefs)". The key path, the nesting and the `inherit` walk (`_parse_entitydef`, `ed_chain`, character_export.md line 330) are described only in code terms.

## Step 11: viewer (lines 210-220)

33. **CONFLICT** line 216 (b): `rig_hinges.py --glb out/sebastian_rigged_stored.glb`. Step 9 line 184 writes `<id>/out/<id>_rigged.glb`, and line 220 loads `?glb=<id>/out/<id>_rigged.glb`. The input name in (b) does not match the output name of step 9.
34. **GUESS** character_rig.md s.13.8 lines 418-419 (the target and palm-normal rules step 11 cites): `shoulder`, `index_00`, `pinky_00`, `middle_01` are written without the `l_`/`r_` side prefix, while the same KB uses prefixed names (`r_sup_upperarm_00`, character_rig.md s.6.2 line 182; `l_index_01`, character_export.md line 123). The side mapping for the forearm target and the palm normal is not stated.
35. **GUESS** line 216 (b): the regenerated `rig/hinges_stored.json` is "untested against the original [assumption]". Steps 6 and 11 both depend on it. A builder cannot tell whether a rebuilt table is right.

## Step 12: GUI and batch (lines 222-231)

36. **GUESS** line 231 (acceptance "every step reports `cached`/`skipped`"): character_export.md line 293 defines the cache inputs as "file/tree signatures + script sha256 + step version". A KB-only build has no scripts, and the guide does not give the substitute keys, so the acceptance cannot be checked as written.

## Step 13: validation (lines 233-241)

37. **INPUT** lines 238 and 241: "Map `validate_glb.py` also passes" is required, but its check list is not in step 13's Read-with (map step 14 is not listed). The tool is repo code.
38. **GUESS** line 241: "all six table characters ... validate". The only source is character_export.md line 135, marked "[doc, stage9_checkpoint2.md; not re-run]". The six exports need the full pipeline and the game install.

## Step 14: out of scope and open items (lines 243-252)

39. **STALE** line 250: "CG16 (manifest, report and characters.json schemas) is open: not read in this pass." Line 229 (step 12) says CG16 is now documented from the code (character_export.md s.17.2 "Schemas", line 316-320). Line 250 was not updated.
40. **CONFLICT** line 351 (section "Folded 2026-11-25"): links the fold log under `history/`. Line 21 says a KB-only builder must not read `history/`; line 351 gives the link with no restriction.

## Step 15: build order checklist (lines 254-270)

41. **GUESS** line 268: "Check: presets move the joints as in section 11". Line 218 says this check has no recorded test and the viewer was never built. No pass criterion is given.

## Acceptance (s.15 checklist, s.20 table, lines 258-270 and 305-323)

Covered by items 12, 14, 25, 26, 30 and 37-38 above. The s.20 table (lines 313-321) is recorded reference output from 2026-11-18 and cannot be reproduced from the KB; no separate item.

---

## Counts

| Kind | Count | Items |
|---|---:|---|
| BLOCKER | 3 | 10, 21, 22 |
| GUESS | 17 | 5, 7, 9, 11, 13, 16, 19, 20, 24, 27, 31, 32, 34, 35, 36, 38, 41 |
| CONFLICT | 8 | 2, 15, 17, 23, 28, 29, 33, 40 |
| STALE | 2 | 1, 39 |
| INPUT | 11 | 3, 4, 6, 8, 12, 14, 18, 25, 26, 30, 37 |
| **Total** | **41** | |

## Five items most likely to break a build

1. **Step 2, line 67-69 (BLOCKER, item 10):** entity records are needed for the spawn counts, the entity class and the assembly rows, but no listed section gives their byte format (formats/entitysource.md s.8 and map step 5 are never named).
2. **Step 7, line 145 and character_export.md line 349 (BLOCKER, item 21):** no constants for non-legacy hair and lash (`GENERIC_HAIR`); breaks every non-legacy id with a hair `_s` map, such as Kidman.
3. **Step 6, line 123 (GUESS item 16; CONFLICT item 17):** the vertex-count role rule does not say which mesh's vertices count, and `cloth_04` and `cloth_06` are both "unused" here and "deformers" in character_rig.md s.9. This decides the 13 / 7 / 12 role counts and the 32 `tew_role` nodes.
4. **Step 9, line 191 vs line 197 (GUESS item 27):** pl0000 slot order is unverified (5,991 vertices differed in earlier passes), and the acceptance does not test slot order, so the error would pass.
5. **Step 4, line 99 (GUESS item 11):** sibling order is unconfirmed on pl0000 and sets node indices and skin joint order.
