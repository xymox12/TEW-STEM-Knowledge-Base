# Rebuild guide fold logs (2026-11-25)

These are the fold logs of 2026-11-25: what was merged, conflicts kept and items not in the KB, for the map and character rebuild guides.

## Map guide

# Fold of pipelines/map_export_rebuild.md, 2026-11-25

Files written: `kb/pipelines/map_export_rebuild.md` (rewritten), `kb/prompts/map_01_package_reader.md` to `map_06_full_exporter.md`. Nothing else in the KB was edited. The original guide is saved at `/tmp/orig/map_export_rebuild.md` (not kept in the KB). A numeric-token and id check of old against new found only file-path tokens missing (and `720`, re-added).

## What moved where

| From (old later sections) | To |
|---|---|
| Pass 2 and pass 3 status blocks, E-OI-1..16 bullets | steps 4, 5, 8, 9, 10, 11, 12, 13, 14; a short per-pass table and an E-OI id table (status and step) in "Test history" |
| E-OI-15 (marker `!`) | step 4 (parser), step 5 (scale), acceptance row 4 |
| E-OI-3 (scale under `edit`) | step 5, step 10 |
| E-OI-1 (MD6 decl key), E-OI-7, E-OI-10, E-OI-11, E-OI-12, E-OI-13 (extras) | step 8; emission object in step 11 |
| E-OI-4, E-OI-5, E-OI-6, E-OI-14 and the 12 pass 3 light-extras keys | step 9 |
| E-OI-2, E-OI-9, E-OI-8 (mesh names) | step 12 |
| E-OI-8 (foliage names), E-OI-3 for vegetation | step 10 |
| E-OI-16 tolerated differences | "Chapter 9 acceptance", used by step 14 |
| Chapter 9 acceptance (pass 1 table) and content acceptance (pass 2 table) | merged into one table (19 rows, with step column and pass 3 result); per-pass numbers kept in Test history |
| 2026-11-17 single-function test notes (pkg_reader, entitysource, glb_writer, lights, textures) | one row each in Test history; their rules and numbers in steps 1-3, 5-9, 12 and new rows of the acceptance table |
| Added to the acceptance table | package reader, stage A skip accounting, light composition, ch8 materials and textures, bimage scan, ch8 glb detail (all with their sources) |

Every step has a "Read with:" line. Step numbers 1-14 are unchanged. The 2026-11-24 quick start block and all acceptance numbers are kept.

## Conflicts and stale statements found (kept, marked in the guide)

1. Entity table lookup: tangoresource.md s.3 says `compSize < uncompSize`; s.8 says `uncompSize >= 1024`. Both kept in step 5.
2. E-OI-7 was "partly resolved (pass 2)" in the guide; the pass 3 note shows material extras equal on 763 of 764 (specularTexture matches) and STATUS counts 11 closed after pass 3. Marked `~~partly resolved~~ -> resolved pass 3 (2026-11-25, fold)`.
3. Registry rows that look stale against the KB: MAPF-OI-24 `open` (decode documented in lights.md s.8), MAPF-OI-43 `open` (code reads `f21` since c81e2c0). Not edited (registry is outside my scope).
4. registries/bugs_fixed.csv MAPF-BF-03 still says "index count == vertex count"; models.md s.1c corrected it 2026-11-17.
5. Pass 3 note: "2,186 pixel-identical (2,180 after alpha 255 is added to an RGB reference: tolerated)" is unclear; the guide uses 2,186 identical + 46 within 1 LSB = 2,232.
6. 29 packages: the test globbed `base/**/*.tangoresource`, the guide says `base/`. Count agrees.
7. MAPF-OI-04 (the u16 table): the guide's older strike said "resolved". The pool is found by offset, the table's meaning is still unknown; registry stays `open`. Marked.
8. Mesh-name rule (`<name>__<12 hex>.bmodel`) exists only in guide step 12, tagged [assumption] (the 12 hex = `cache_name` hash unchecked).
9. pipelines/map_export.md s.2 still has the older per-chapter table (placed mesh 5,027 for ch9) against s.2.3 (5,030): s.2.3 is current; not touched.

## "Not in KB" (also written inside the prompts)

- Verbatim exporter command line; whether `--out` works for a single `--chapter` run (flag table says "in a batch, root folder"); CLI flags of `validate_tango_names.py`; module entry points of `bimage.py`.
- Whether the 106 `no_vertices` stage B skips include non-finite-vertex submeshes.
- `placements.json` row schema (only entitysource.md s.8 rows and the `placement_stats.json` keys).
- Chapter 8 node total with lights, and post-MAPF-OI-48 light counts for chapters other than ch9 (482), ch1 (455) and ch8 (291, `_web.glb`); the ch8 total 2,913 in the guide is derived, unchecked.
- Structural check list of `validate_glb.py` (MG17); requirements.txt pins; the G27 colour-space reference.
- Comparison scripts of the E2E passes (`glbr.py`, `struct_cmp.py`, `mat_light_cmp.py`, `pix_cmp.py`) are not in the KB.
- Which prompt dependency is data-level: the brief forbids reusing code, so "Depends on" in prompts 02-06 means "that function passed first; rules re-implemented".

## Character guide

# Fold check: character rebuild guide and prompts (2026-11-25)

Files written: `kb/pipelines/character_export_rebuild.md` (rewritten; pre-fold copy kept at `checks/char_rebuild_before_fold.md`), `kb/prompts/char_01_reader.md`, `char_02_sebastian_full.md`, `char_03_textures_set.md`. No other KB file edited. `checks/check_links.py`: 0 broken links or anchors outside history/. Token check: 133 distinct backticked names, numbers and CHR/CG ids of old s.16-22 were searched in the new file; the only miss (the external path `rebuild_test/e2e/char_pl0000/compare/REPORT.md`) was added to s.17.

## What moved where (old section -> step)

| Old | Rule | Now in |
|---|---|---|
| s.16 | expressions source decls; coat decl | step 6 (inputs, pitfalls), also step 1 name-pool trap |
| s.16 | discovery 209 / 1,157, underscore ids, scopes 332 / 237 | step 2 |
| s.16 | 48,093 composition; 45,199 / 75,901 | step 3 (totals), step 8 (composition) |
| s.16 | weight id order (d == 2 unfiltered; slot order superseded) | step 3 (decode), step 9 (slot order) |
| s.16 | 1/128 on origin only, child locals unit | step 5 |
| s.16 | coat not merged; sibling order; shared bind body vs head | step 4, step 5 |
| s.16 | helper parse 12 / 12 / 13 | step 6 |
| s.17 | 18 entries, damage dropped; CUTOUTS; cornea; eye occlusion; beard and hair sources; KHR specular, anisotropy; normal renormalise; fit-then-value order; JPEG q91 | step 7 |
| s.17 | helper roles (legacy table struck) | step 6, step 9 |
| s.17 | positions two spaces; skin membership | steps 5, 8, 9 |
| s.17 | arm raised 44.998; open gaps B4, B5, CG16, three inputs | step 6; steps 11, 14; prerequisites |
| s.18 | dedupe by sha256, `texCoord: 0`, `normal_convention`, `notes` | step 8 |
| s.18 | BC1/BC3 palette rounding, float32 hair maps, spec from R channel, per-slot PSNR | step 7 |
| s.19 | normal truncation, RGB acceptance, 21 of 30, 27 textures | step 7, step 8 |
| s.19 | weight slot order "KB cannot describe it" (struck, superseded by CHR-O24) | step 9 |
| s.20 | mesh name `.md6mesh` | steps 3, 8, 9 |
| s.20 | one MASK material, `doubleSided`, mip 0, hair sibling maps | step 7 |
| s.20 | generic helper roles; node layout, mesh names, scene name | step 6; step 9 |
| s.20 | acceptance table, unrigged bytes | stays in s.20 (record) and is copied into prompt char_03 |
| s.21 | base mesh master; `bind_of`; weights; storage rows; node names; skin order | steps 4, 5, 9, 7 |
| s.22 | cut-out column; no-`_s` constants; scene name; assembly table; tolerated byte differences | step 7, step 8, step 9, s.20 note |

Also added: "Read with:" line on steps 0-15; "Final rules" blocks in steps 7, 8, 9; a prominent rig-input paragraph in the prerequisites and in step 9; open-item status lines in step 14 (from `registries/open_items.csv`: CHR-O22, O24, O26, O28 closed; O27 open narrowed; O25 open; O29 and O30 fixed on `release-fixes`, pending merge); s.16-22 reduced to records; "Folded 2026-11-25" note.

## Conflicts found (newer source wins unless noted)

1. Byte identity of Sebastian: the guide banner and steps 8, 9 said "unresolved"; `character_export.md` s.9a was resolved 2026-11-24. Marked in place. The Windows confirmation records only the unrigged 13,871,336 B; the rigged 14,523,644 B in that environment is not recorded.
2. Weight slot order: s.19 (pass 4) says no rule; CHR-O24 (closed 2026-11-18, character_rig.md s.13.3) gives one, verified on the seven set variants but not on `pl0000`. The pass 3/4 numbers (5,991 vertices; first-appearance explains 1- and 2-joint and 6,407 / 3,503 of the 3- and 4-joint; descending weight 2,963 / 4,104) cannot be reconciled with the rule from the KB alone. Kept both, marked in step 9 and the Sebastian prompt. `STATUS.md` (pass 4 line and the end-to-end Sebastian line) still says "no rule found yet": stale, not my file.
3. CG8 resize filter: step 7 said "not named (open)"; 17.4 says LANCZOS (pass 2). Struck in place.
4. Reader "second build": `STATUS.md` says all acceptance numbers matched in a second build (209, 1,157, 219, 48,093, helpers 12/12/13); the only history note (`rebuild_test_character_reader_2026-11-17.md`) records the first build (176 ids, 332 meshes, 45,199 vertices, helper rules not rebuilt). The numbers in the char_01 prompt are the guide's acceptance numbers; the second-build report is not in the KB. "Helpers 12/12/13" is body / coat / union parsed rows; the guide's "13 parsed, 12 applied" is the union against the rig: consistent, both stated.
5. Rig inputs: the brief says the rigged step needs the three files. The KB says: `hierarchy_stored.json` stops the exporter's rigged step for `pl0000`; `package_inventory.json` only feeds `check_helper_rules.py`; `hinges_stored.json` only the viewer; a KB-only build reads none of them (passes 2 to 4). Written that way in the prerequisites, step 9 and the prompts (needed by the comparer's reference run of `pl0000` only).
6. `--out`: the recorded recipe passes `--out <scratch>`, but the `3f46f48` commit message says an absolute `--out` doubled the path on `main` (CHR-B24). Not reconciled; caveat added, exact working form unknown.
7. `character_export.md` s.17.4 cornea line reads `~~[0.92, 0.96, 1.0, 0.22]~~ → [0.92, 0.96, 1.0, 0.22]` (strike and replacement are the same value; the real change is for pl0000, 0.80/0.88/1.0/0.16). Not my file; owner may want to tidy.
8. `README.md` index and `character_export.md` s.13 still say CHR-O01 to CHR-O28; the registry has CHR-O29, O30 (not my files).
9. Old banner listed "mesh name `.bmd6model` of step 3" and a "step 3 table row 'Weight id order'": step 3 had neither (the row was in s.16). Folded as plain rules.

## Not in KB (written as such in the prompts or guide)

- Report or run folder of the second reader build (char_01 history).
- Exact locations of `hierarchy_stored.json`, `hinges_stored.json`, `package_inventory.json` in the original work folder (only the default work folder `Command_console/dump/characters` is known).
- The `--out` form that worked on `main` for the 2026-11-18 references; exact command lines of the five-id reference runs (only "same options, `--no-render`, half textures, rigged"); the CLI form `--textures off --rigged --no-render` for the char_01 reference is derived from the flag list, not recorded as run.
- The ninth `pl0000` normal slot (17.4 names eight).
- A pass-5 build of `pl0000` (normal truncation, CHR-O24 on `pl0000`) and a KB-only pass 3 of the five-id set.
- Rigged glb bytes of the set references (`char_set/compare/summary`, outside the KB); rigged `pl0000` bytes on Windows.
- Whether `doubleSided` is true on `pl0000` (the code says true everywhere; the pass reports do not name it).
- `characters.json`, manifest and report schemas (CG16): char_01 compares values, not schema.
- `requirements.txt` pins; the pinned PNG encoder requirement (only PIL 12.3.0 / numpy 2.2.6 and the Windows Pillow 13.0 result are recorded).
- Acceptance for viewer, GUI and CLI (steps 11, 12): no pass built them.

## Judgement calls to confirm

- char_03 scope: the prompt names steps 7-8, 10 and the s.20 table, but the 2026-11-18 passes compared rigged and unrigged glbs (14), so the Read list also includes steps 2-5 and 9.
- char_02 skips steps 11-12 (no acceptance exists).
- char_01 Depends on `map_01_package_reader` (exists in prompts/).
