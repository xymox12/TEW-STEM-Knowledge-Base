# E2E test A: KB-only cold build of chapter 9 (the_cruelest_intentions), 2026-11-18

## What
A cold build of the chapter 9 map glb from the KB only (`pipelines/map_export_rebuild.md` steps 1-14), compared against the reference dump re-exported 2026-11-18 (`Command_console/dump/chapters/the_cruelest_intentions/gltf/the_cruelest_intentions.glb`). Working folder: `rebuild_test/e2e/map_ch9/` (glb, textures/, summary.json, BUILD_LOG.md, src/, compare/). Full comparison: `compare/REPORT.md`.

## KB-only result
Build ran (74.6 s glb writer, 0 validator errors, 1,592 primitives, 482 lights, 10,980 vegetation instances). Stage A and B counts, light counts and kinds, vegetation translation and rotation, mesh geometry and VT decode match the reference. Six groups do not match: material decl keys for MD6 (placeholders 35 vs 7, heuristic 69 vs 41), render scale (31 mesh nodes and all 10,980 vegetation instances), light cones and ranges and moveable parents, glb texture references (793 of 2,232 images absent), extras schema, and one splatter submesh the writer does not skip.

## Verdict
**FAIL.** Structure and counts match on placement, lights and vegetation. Materials, scale, lights, images and extras do not match. Pixels of the 1,439 images the rebuild writes match (1,383 identical, 45 at most 1 LSB, PSNR >= 66.4 dB).

## Gaps filled in the KB
- MD6 submesh material key: the decl key is the submesh `material` field; the LWO surface name is not a decl (formats/decl_material.md s.10; formats/models.md s.5). The "72 no-decl names" of BUILD_LOG B1 are MD6 surface names. The LMB material table is not needed for ch9 (LMB names are paths).
- Heuristic = used glb material with `extras.vmtr` null, placeholders included (pipelines/map_export.md, stage-8 note). Ch9: 41 = 34 transmap + 7 placeholders.
- Placeholder count for ch9 is 7 (reference matches the KB); the rebuild's 35 is the MD6 key bug.
- renderModelInfo sits under `edit` in the entityDef decl (formats/entitysource.md s.4b).
- Spot outer angle uses Euclidean norms (formats/lights.md s.2 and s.9; pipelines/map_export.md).
- Zero-colour parked lights keep `max(radius)/128` range (formats/lights.md, parked rule).
- Moveable light parent: reference is the prop node of the same name; cause in the rebuild not found (open).
- Skip per submesh applies to MD6 submeshes too (pipelines/map_export.md s.5.1 stage B).

## Open (not closed here)
Specular image embedding, extras schema, mesh and foliage node names, moveable parent cause (E-OI-6). Full list E-OI-1 to E-OI-10 in pipelines/map_export_rebuild.md.

## Second cold build
**Needed, for these parts only:**
1. Stage 3 and glb writer material keys for MD6 (E-OI-1), then VT decode for the rects of the 27 materials that were never decoded (their rects are in the chapter atlas; the first run decoded 696 rects, none for these). Expect 27 materials, few rects.
2. Render scale read from `edit.renderModelInfo.scale` (E-OI-3): placements step 8 and vegetation step 10.
3. Writer skip for MD6 submeshes (E-OI-2).
4. Lights step 9: cone norms (E-OI-4), zero-colour range (E-OI-5), moveable parent (E-OI-6).
5. glb writer: specular images and extras schema (E-OI-7, E-OI-8), extensionsUsed (E-OI-9).

**Not needed:** package reader, name pool, entity records, placement stage A and B counts, mesh geometry, vegetation translation and rotation, the 696 VT decodes already done, the 1,383 identical textures.
