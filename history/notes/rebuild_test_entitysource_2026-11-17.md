# Rebuild test: entity placements from the KB alone (2026-11-17)

Scope: the entitysource parser, the decl render-scale reader and the placement resolver, rebuilt from the KB only (`formats/entitysource.md`, `formats/models.md`, `pipelines/map_export.md`) and compared with the existing pipeline. Files: `rebuild_test/ent/` (rebuild, `BUILD_LOG.md`), `rebuild_test/ent_compare/` (comparison: `REPORT.md`, `drv/`, `ref/`, `diff/`). Code of the existing pipeline was read and run, never edited.

## What was rebuilt

- Entity table parser (`ent_parse.py`, `decl_parse.py`), filters and resolver (`build_ent.py`), summary (`summarize.py`). 14 packages, 145,400 records, 0 undecoded.
- Stage A (placement): 92,515 placed (81,535 mesh + 10,980 foliage); 2,779 skipped after the class filter; 0 unresolved.

## Comparison with the existing code (unchanged, run per package)

- Reference stage A: 91,050 placed (80,070 mesh + 10,980 foliage); 4,244 skipped after the class filter; 50,106 non-render on both sides.
- Reference stage B (glTF `skip_material`, applied to the placed meshes): 1,341 skipped, 78,729 used. This matches the 14 manifests exactly (`placements_skipped`, `placements_used`).

## Verdict: not a pass

- Every reference placement is reproduced: 80,070 of 80,070 mesh and 10,980 of 10,980 foliage match on name, class, origin (0.01) and baked axis (2e-3). 0 reference-only records.
- The rebuild adds 1,465 placements the reference rejects: 1,458 non-visual-only records (the reference drops LWO candidates that fail `is_visual_model`) and 7 shadow-proxy records (the reference dedupes against the visible sibling). 1,464 of the 1,465 have a chosen model that fails `is_visual_model`.
- The rebuild picks a different LWO on 1,389 matched records (the reference sorts by `model_rank`; 1,381 are LOD vs base, 8 unexplained).
- The rebuild does not implement stage B (`skip_material`).

## Headline numbers, reconciled

- +2,806 (rebuild 81,535 vs KB 78,729) = 1,465 (rebuild vs reference, stage A) + 1,341 (the KB's 78,729 is stage B; the 1,341 are `skip_material` drops). The earlier comparison mixed stages.
- 2,779 vs 1,341: different stages. Stage A skip: 2,779 (rebuild), 4,244 (reference). The 1,341 is stage B.
- 95,294 vs 91,050: 91,050 is the stage A placed total; 95,294 = 91,050 + 4,244 on the reference side (92,515 + 2,779 on the rebuild side). The KB identity 91,050 = 78,729 + 10,980 + 1,341 is correct as a stage B split and omits the 4,244 stage A skips.
- Chapter table: the KB per-row "placed" column is 3 short in each of the 12 chapters that place ceiling fans (36 fans in all). The KB total cell was a stage B number.

## Gaps filled (KB file and section)

| Item | Resolution | Where |
|---|---|---|
| B1 placement total | Stage split; the is_visual rule and model_rank order; 78,729 is stage B | map_export.md s.5.1, s.2.3, entitysource.md s.6a |
| B2 skip accounting | Stage A reasons with counts (sum 145,400); stage B reasons | map_export.md s.5.1 |
| B3 per-chapter table | Refreshed from manifests (placed, used, skipped, after-class, fans) | map_export.md s.2.3 (old table marked superseded) |
| B4 ch9 non-render 4,899 vs 4,902 | 4,899 is the reference count; the 3 are ceiling fans in the older table | map_export.md s.2.3 |
| G1 second-transform tolerance | 1e-4 absolute, max element; 38 records in ch6 (bit equality would store 205 more) | entitysource.md s.4a, s.8 |
| G2 multi-model choice | `model_rank` order, then first resolving LWO; md6 only after LWO | entitysource.md s.6a |
| G3 basename fallback | Tier (b) of the resolver: same basename, any folder; generated/models first; lowest index | entitysource.md s.6 item 1a |
| G4 md6 folder rule | None derived; basename pool incl. `_ng`; exact full path only ranks | entitysource.md s.6 animated, models.md s.2e |
| G5 md6def lookup | Exact folder path first, then basename index; legacy branch not instrumented | entitysource.md s.6 animated |
| G6 cp / ch | Code includes them (K17 stays open); no record affected in 14 packages | entitysource.md s.6 exclusions |
| G7 `_l1/_l2/_l3.md6` | Applies to md6 candidates only, after LWO fails | entitysource.md s.6; map_export.md s.5.1 step 7 |
| G8 ceiling fans | `tngFuncKeyframed` with `ceilingfan` in name or model; 36 placed | map_export.md s.5.1 step 2 |
| G9 faveroom | Name or layer only; models not checked; 0 hits | map_export.md s.5.1 step 4; layers_state.md s.9 |
| G10 entityDef decl | Exact lowercase path only; missing = scale 1 | map_export.md s.12 (MG4) |
| G11 prefix flag | Accept 1..15; next-prefix search tests 0x01 only | entitysource.md s.8 |
| G12 model case | Kept as stored; matching lowercase | entitysource.md s.8 |
| G13 foliage dedupe | Same duplicate key set; 0 duplicates in 10,980 | map_export.md s.5.1 steps 1, 9 |
| B5 materials | Not in scope; not run | open |

## Still open (not explained)

- 8 matched records where the coded model has a higher `model_rank` than the rebuild's pick (rule not identified).
- 1 record with a visible chosen model that the reference does not consider (not an LWO or md6 candidate).
- K9: second-transform count 38 (code) vs 39 (s.4a table).
- Legacy md6def branch in `build_placements.resolve_md6`: not instrumented.
- K17 (cp/ch as characters) and MAPF-OI-41 (mesh cache keyed by basename) remain open; the comparison did not test the cache.

## Rebuild fixes needed before its output can be used

1. Apply `is_visual_model` to LWO candidates before resolution (map_export.md s.5.1 step 6).
2. Sort LWO candidates by `model_rank` (entitysource.md s.6a).
3. Apply `skip_material` at the glTF stage (map_export.md s.5.1 stage B).
4. Change the md6 and md6def rules to the coded order (entitysource.md s.6 animated).
