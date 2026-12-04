# Rebuild test: character reader from the KB alone, and comparison with the existing exporter (2026-11-17)

Scope: the character reader (package read, discovery, `.bmd6model` reader, stored hierarchy, bind pose, skins, minimal glb without textures) was rebuilt from the KB only, for pl0000 (Sebastian), pl9000 (Joseph), em1000 (Laura) and np00xx (Haunted). Not in scope: materials, textures, attachments, hinges, viewer.

Artifacts (outside the KB): `rebuild_test/chr/` (rebuild code, per-character JSON, glb, BUILD_LOG.md) and `rebuild_test/chr_compare/` (reference driver, comparison, REPORT.md). Nothing under `Command_console` was written.

## What was rebuilt

- Package read (`pkg_reader.py`, 29 of 29 packages).
- Discovery: 14 main packages, folder scan of `generated/nextgen/characters/<prefix>/<id>/model/`. Result: 176 ids, 332 meshes (the exporter's rule gives 209 and 1,157; see gaps).
- Reader (`bmd6.py`): header offsets, submesh records, vertices, weights, stored parent arrays.
- Stored tree, bind pose (`C4 . D . inverse(IBM)`), skin joint lists, minimal glb (`export_chr.py`, `glb_check.py`).

## KB-only result

Sebastian body mesh 1,804,406 B, 161 joints; stored tree 219 nodes (161 + 79 - 21 shared); body skin 149 joints, head skin 67; posing check max deviation 0.0 (the 1/128 rule does not change skinned results).

## Comparison with the existing exporter

Method: the existing exporter's own code was imported (`char_rig`, `md6skin`, `export_character_rigged.decode`, `pkgscan`, `character_table`) and run on the same four characters. The exporter's work folder was redirected with TEW_WORK. Fields compared: joint count and names, parents, bind matrices, per-mesh counts, submesh and material names, bboxes, position and index sha256, weight histograms and sums.

Verdict: every compared numeric field is equal for all four characters. The differences are representation only (sibling order in pl0000, key names of the merge-conflict record, zero-weight entries counted in the influence histogram). Details and per-character table: `rebuild_test/chr_compare/REPORT.md`.

Also run: the existing exporter's glb for pl0000 (`--no-textures`): 219 joint nodes, mesh nodes 219-220, armature root node 221, 2 skins (149, 67), 21 primitives, 48,093 vertices, 55,094 triangles, 12 materials.

## Gaps from the BUILD_LOG and where they are filled

| Item | Result | Where |
|---|---|---|
| B1 helper source (`pl/pl0000.md6`) | It is `generated/decls/md6def/pl/pl0000.md6.decl` (1,246,436 B), present in the 14 main packages; coat table is `generated/decls/md6def/pl/pl0020.md6.decl` (2,055 B). The `morpheme/.../pl0000.bmn` (4,812,868 B) is a different, binary file | formats/character_rig.md s.1, s.13.9; pipelines/character_export_rebuild.md s.6 |
| B1 helper rules | Body 12 rules, coat 12, union 13 (coat adds `sup_spine_00` / `spine_00`, 0.5, 0.5) | formats/character_rig.md s.13.9 |
| B2 209 ids, 1,157 meshes | Exporter scan of the 14 main packages: 10,180 matching entries, 1,157 unique names, 209 unique (prefix, id). The rebuild's regex `[a-z0-9]+` drops underscore folder ids (np 29, em 4) = 176 ids. The 332 figure counts plain-id names across all 29 packages (237 in main-14 only) | formats/character_rig.md s.13.11; pipelines/character_export_rebuild.md s.2 |
| B3 48,093 vertices | Runtime composition: 13 body submeshes (helper list) + 8 head submeshes (`pl0010_ng` minus `m_eye_screen`) = 21 primitives, 48,093 vertices, 55,094 triangles. Rebuild's 45,199 is all body submeshes; 75,901 = body + head full | formats/character_rig.md s.13.10; pipelines/character_export.md s.17.10 |
| G1 weight id order | Positional `js0/js1` and first-appearance agree unless `js0 == js1`; no vertex of the four characters has `js0 == js1` with a nonzero weight byte. The code's d == 2 branch returns unfiltered, unaccumulated pairs (KB text said accumulate) | formats/character_rig.md s.13.3 |
| G2 1/128 on rotation rows | Origin node matrix carries the scale (rotation column norms 1/128, det 4.77e-7). Child locals are unit rotations (within 1.3e-4 from 6-decimal rounding); child translations are in render units. The exporter writes node `matrix` (not TRS), so nothing decomposes the scale | formats/character_rig.md s.13.5, s.13.6 |
| G3 helper rules not applied | Rule parse now possible (B1); application still not rebuilt | open (rebuild guide s.6) |
| G4 zero or unmapped ids | Both readers send them to `origin`. Counts equal (np00xx zero-id refs match) | formats/character_rig.md s.13.3 |
| G5 coat merged into skeleton? | No. Sebastian's skeleton is body + head (219 = 161 + 79 - 21). Coat `pl0020` is only a material source | formats/character_rig.md s.13.6; pipelines/character_export.md s.17.10 |
| G6 index winding | `(a, c, b)` in the exporter (`T[:, [0, 2, 1]]`) | formats/character_rig.md s.13.2 (unchanged) |
| B4 materials, textures, attachments, viewer | Not attempted (out of scope) | open |
| B5 Blender 207-bone check | Not run (no Blender in the session) | open |

Additional findings:
- Shared-bind conflicts: 14 of 20 shared names (plus origin) differ between body and head bind by more than 1e-4 in render units. Largest: normal-map helpers (up to 0.93, dropped from the skin); `jaw` 0.026; `head`, `cloth_04..06` about 0.013. The exporter uses the body (master) bind for all shared names. The rebuild never checked this (its bind check is tautological).
- The rebuild's pl0000 mesh list (9 meshes) comes from a hard-coded `SEB_FAMILY` list. Six of those meshes belong to other ids in the exporter table.
- Reproducibility warning: `helper_rules._ensure_sources` extracts `morpheme/.../pl0000.bmn`, which is the 4.8 MB binary, not the 2,055-byte coat decl stored in `dump/characters/helper_drivers/pl0000.bmn`. A fresh run therefore does not reproduce the dumped coat table.

## Still open

- Per-vertex weight arrays are not hashed in either reader (only histograms and sums compared).
- Blender check (207 bones) and Step 7 onward (materials, textures, attachments, viewer).
