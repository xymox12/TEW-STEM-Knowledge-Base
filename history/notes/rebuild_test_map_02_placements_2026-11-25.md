# Rebuild test: map placements (decl, entitysource, resolver, filter), 2026-11-25

Scope: the second KB-only rebuild of `map_02_placements`, checked against a fresh run of the real exporter. Builder: `<WORK_DIR>/rebuild_test\map_02_placements_2026-11-25\` (`reader.py`, `decl.py`, `entities.py`, `resolver.py`, `meshinfo.py`, `build.py`, `verify.py`; `BUILD_LOG.md`, `placements\`, `stats\`, `counts.json`). Comparer reference: `reference\` in the same run folder (`export_chapter.py --all --textures off --no-lights`, `compare.py`, `stage_b_check.py`, `REPORT.md`, `comparison.json`, `stage_b_check.json`). This note is an audit record; the facts live in the topic files named in section 4.

## 1. What was built

All code was written in the run from the KB sections named in `prompts/map_02_placements.md` (guide steps 4-7 and the acceptance numbers, plus the cited sections of `decl_material.md`, `entitysource.md`, `tangoresource.md`, `models.md` and `map_export.md`); no tool code, `history\`, older rebuild folders or reference code were read. The stock install was checked first (EvilWithin.exe 39,395,328 B, sha256 `6310988039db58fc…14db`; `common_vmtr.pages` 3,547,940,032 B). The build covers the decl parser with the `!` marker form, the entity-record parser and second transform, the static/animated model resolver, the stage-A filter with all skip reasons and duplicate key, and stage B (`skip_material`) over LMB and MD6 submeshes. `counts.json` matches the acceptance table in the prompt.

## 2. Reference method

`python tew_map_export\scripts\export_chapter.py --game <OLD_GAME_ROOT> --all --textures off --no-lights --out ...\reference` ran 14/14 chapters, 0 failed, in 266.7 s (stock install, Python 3.13.17 / numpy 2.5.5 / Pillow 13.0.0, same interpreter used for the comparison). No `dump\` output was used. `reference/compare.py` pairs builder and reference placements by name and compares names, classes, order, origin, baked axis, `cache_name` against the reference `lmb`, and LMB `resource` against `lmb_resource`; it also checks `entities.json`, `placement_stats.json` and the manifests. `reference/stage_b_check.py` independently re-applies the unmodified `lmb_parse`, `md6mesh_parse` and `tew_gltf_export.skip_material` to every non-foliage placement in the reference cache files to verify the stage-B split.

The comparison initially reported three FAILs that were artifacts of the first comparison script, not builder errors: (a) `lmb_resource` is null by design for md6 placements (12,893 rows), while the builder records the `.bmd6model` path — the prompt asks for the resolved resource, so only LMB resources are compared exactly and `cache_name` is exact on all 91,050 placements; (b) 11,011 is the **chapter-9** scale count, not the 14-chapter total (11,400 on both sides); (c) the second transform is stored in `entities.json`, not `placements.json`. The script was corrected and re-run; all criteria then PASS.

## 3. Pass criteria

| Area | Criterion | Result |
|---|---|---|
| Records and undecoded | 145,400 / 0 per package and total | **PASS** — 145,400 / 0 on both sides, 14/14 |
| Placement name / class | 0 reference-only, 0 builder-only | **PASS** — 0 / 0; 0 class mismatches; identical order in all 14 |
| Origin | within 0.01 | **PASS** — max 5.0e-5 render units |
| Baked axis | within 2e-3 | **PASS** — max 5.88e-7 |
| Chosen mesh | exact `cache_name` and resolved resource | **PASS** — 0 cache mismatches, 0 LMB resource mismatches over 91,050 placements; the eight-plus-one unexplained records of the 2026-11-17 test did not reappear. md6 `lmb_resource` is null in the reference (12,893 rows) — TOLERATED, a schema difference, not a different mesh |
| Stage A reasons | exact | **PASS** — non_render 50,106; drop name 1,822 + non-visual 1,462 = other 3,284; excluded 18; no_model 143; duplicate 799; unresolved 0 |
| Stage B | exact per chapter and total | **PASS** — 78,729 used / 1,341 skipped on both sides, 14/14; independent cache check splits 1,235 `skip_material` + 106 empty-vertex, with 0 non-finite, 0 no-triangle and 0 bad-file placements |
| Second transform (ch6) | 38 records, 1e-4 max element | **PASS** — 38 rows in builder entities and reference `entities.json`, same keys, 0 value mismatches; tag2 12,417 |
| Scale | 11,011 scaled in ch9, sky domes 10.0 | **PASS** — ch9 builder/reference 11,011 (10,980 at 1.8, 31 mesh 0.5-10 incl. 3 domes at 10.0); all 14 packages agree; 11,400 total on both sides |
| Duplicate key set | equal | **PASS** — duplicate count 799 on both sides; placement set and file order identical |

Verdict: **MATCH**. No FAIL among the pass criteria; no TOLERATED difference beyond the documented md6 `lmb_resource` null schema.

## 4. Gaps found and where they were filled

Every GUESS, BLOCKER and CONFLICT in the builder's `BUILD_LOG.md` was treated as a KB gap even though the outputs passed. The comparison supplies code/data evidence for several that were previously guesses.

| Builder log item | Resolution | Where |
|---|---|---|
| GUESS: `cache_name` string form | Valid silence. The exact form is `<stem>__<12 hex><ext>` (sha1 of lowercased `\`-to-`/` resource path, UTF-8), md6 `<stem>.md6mesh` with no hash; 0 cache mismatches over all placements confirm it. | `pipelines/map_export.md` s.6 MAPF-OI-41 fix note |
| GUESS: MD6 stage B tests the submesh `material` path | Valid silence. `build_mesh` uses `s.name` for LMB and `s.material` for MD6; the MD6 `name` is an LWO surface name and is never tested. | `pipelines/map_export.md` s.5.1 stage B |
| GUESS: non-finite vertices in the `no_vertices` bucket | Valid silence in the prompt. The code has a separate `nonfinite_sub` counter; an independent check of all reference caches finds 0 such placements (and 0 no-triangle / 0 bad-file), so the 106 are all empty-vertex placements. | `pipelines/map_export.md` s.5.1 (stage-B split check) |
| GUESS: scale number regex `N` | Valid silence. `N = [-+0-9.eE]+` in `_SCALE_RE`; no shipped decl uses a sign or exponent, so the counts do not distinguish them. | `formats/entitysource.md` s.4b |
| GUESS: "printable" byte range | Valid silence. `_printable` is `all(32 <= c < 127 for c in raw)` (ASCII 0x20-0x7e). | `formats/entitysource.md` s.8 |
| GUESS: whole-file LMB/MD6 failure bucket | No shipped file fails; no bucket is exposed by the manifests. Documented as a no-op for the 14 chapters, with the code's `bad_lmb` path named. | `pipelines/map_export.md` s.5.1 (stage-B split check) |
| CONFLICT: 39 vs 38 second-transform differences (K9) | Already answered in the KB (follow the 1e-4 code test, 38); reconfirmed when both the builder decoder and a fresh reference `entities.json` give 38 identical rows. | `formats/entitysource.md` s.4a |
| CONFLICT: partial scale tables (MAPF-OI-52) | Already answered (regex needs x, y, z in order; partial gives `[1,1,1]`). No chapter record uses one; no change needed. | `formats/entitysource.md` s.4b |
| CONFLICT: entity table compression | Already corrected in the KB (no compression test; a stored table qualifies). No change needed. | `formats/tangoresource.md` s.3/s.8, guide step 5 |
| CONFLICT: `cache_name` hash input | Already corrected (resource path, not the file-system path); the exact string form is now recorded at the same home. | `pipelines/map_export.md` s.6 |
| CONFLICT: stage-count identity | Already answered (91,050/80,070 stage A, 78,729 stage B; identity omits 4,244 stage-A skips). No change needed. | `pipelines/map_export.md` s.5.1, guide step 5 |
| Not in KB: reference `placements.json` row schema | Closed from the reference file and `build_placements.py`: `name`, `class`, `layers`, `model`, `lmb`, `origin_render`, `axis`, `lmb_resource` plus file-level keys; the builder's extra fields are prompt-defined. | `pipelines/map_export.md` s.5.1 |

No tool bug was found, so no row was added to `registries/open_items.csv`. K9 and MAPF-OI-52 remain open as documentation-only discrepancies.

## 5. Index and second build

This note was added to the README index, the `map_02_placements` prompt History table and last-result cell, and STATUS.md "Rebuild readiness". A second cold build **is needed**: the builder guessed at the `cache_name` string form, the MD6 stage-B field, the non-finite bucket, the scale regex, the printable range and the bad-file bucket, and those answers are now explicit in the KB. The next builder should log no such guess.
