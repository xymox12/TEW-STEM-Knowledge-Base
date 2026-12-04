# Rebuild prompt: map meshes and glb (LMB and MD6 readers, vegetation instancing, glb writer)
Depends on: map_01_package_reader, map_02_placements (the placements and resolver rules; its `placements\<package>.json` for chapters 8 and 9 may be read as data; code is re-written)   Run name: map_03_meshes_and_glb_<date>

## Builder
Follow prompts/_builder_brief.md.
Read, in order (guide = pipelines/map_export_rebuild.md):
1. Guide step 6. Read with: formats/models.md s.4a, s.4b, s.1c, s.5.
2. Guide step 10. Read with: pipelines/map_export.md s.4.5, s.5.1 step 1, s.12 (MG14); formats/entitysource.md s.4b; formats/models.md s.4b.
3. Guide step 12. Read with: pipelines/map_export.md s.11, s.4.1 "Exact material factors", s.4.5; formats/models.md s.4a "Exporter", s.1c; formats/entitysource.md s.4, s.4b; formats/lights.md s.8 "Groups" (only the node layout; lights are map_04); formats/decl_material.md s.8d, s.8e.
4. Guide "Acceptance numbers" rows "glb structure vs current exporter, ch8" and "glb ch8 detail"; "Chapter 9 acceptance" rows 2, 3 to 7 and the node, primitive and accessor parts of row 8 (vegetation and mesh rows 3 to 7).

Inputs: chapter 8 (`a_planted_seed_will_grow`) and chapter 9 (`the_cruelest_intentions`) packages; the placement rules and, if you choose, the data from map_02 (its `placements\<package>.json` for chapters 8 and 9 may be read as data; code is re-written). Chapter 8 has no vegetation, so step 10 is checked on chapter 9.
Build:
- LMB reader and MD6 reader (positions, normals, UV, indices, submesh name and material path, bind pose only).
- Strip and list triangle decoding with the exporter's winding.
- Mesh cache keyed by `cache_name`; one glTF mesh per key in local units (vertex/128).
- Node tree: one node per used placement (matrix `YUP @ [axisᵀ | origin/128]`, column-major), name = entity name, extras `{layers, model, class}`; `skip_material` per submesh for every kind.
- Vegetation: one `EXT_mesh_gpu_instancing` group per LMB basename under a `foliage` node (chapter 9).
- GLB 2.0 writer; materials limited to names, primitive assignment, metallic 0, roughness 0.9, doubleSided true, glass roughness 0.05 and the base-colour factors of step 8 where you implement them (their full check is map_05 and map_06). No textures, no lights, no TANGENT, no skin.
Outputs (run folder): `a_planted_seed_will_grow.glb` and `the_cruelest_intentions.glb` (no textures, no lights); `counts.json` with keys `ch8_nodes`, `ch8_meshes`, `ch8_primitives`, `ch8_materials`, `ch8_vertices`, `ch8_triangles`, `ch8_strip_primitives`, `ch8_placements_used`, `ch9_primitives`, `ch9_meshes`, `ch9_vegetation_instances`, `ch9_scale_nodes`, `ch9_nodes_without_lights`; a one-file `validate` result (0 errors); BUILD_LOG.md.
Known traps (guide step in brackets):
- Strip winding parity: within a run (restart at 0xFFFF), the i-th triangle is `(a,c,b)` when i is even and `(a,b,c)` when i is odd; i counts from 0 at the run start and DROPPED triangles still count. The opposite parity reverses 595 of 783 ch8 primitives. List triangles (flags 31) are written `(a,c,b)` [steps 6, 12].
- flags 31 is a triangle list, not a strip (18,507 bogus triangles when misread); flags 543 or any 0xFFFF is a strip. A list's index count is 3 x triangles, unrelated to the vertex count [step 6].
- LMB layout: BE numSubmeshes at offset 8, first submesh at 12; per submesh LE name, then BE marker (not checked; `FFFFFFFF` or 1), vcount, icount, flags, then 40 bytes metadata, vertices (32 B), BE u16 indices, 32-byte footer. A 72-byte meta shifts every vertex by one byte (MAPF-BF-02). Skip a submesh with a non-finite vertex (MAPF-BF-05) [step 6].
- Normals: bytes 20-22 **of each 32-byte vertex** (`off + 32*i + 20`), `(b-128)/127`, renormalised, `(0,0,1)` for zero length — a contiguous `3*n`-byte read from `off+20` mixes tangent/colour bytes and later vertices (all 1,591 ch9 NORMAL accessors differed in the 2026-11-27b build; formats/models.md s.4a). UV raw (u,v), no V flip. Positions vertex/128 [steps 6, 12].
- MD6: parse must end at file_size-4; nJoints at 0x30; the submesh name is a LWO surface name and the `material` path is the material (and glTF material name); IBMs read but not applied; JOINTS_0 and WEIGHTS_0 dropped; list winding `(a,c,b)`; positions /128 (assumption, MAPF-OI-16 open) [step 6].
- Mesh key is `cache_name` (basename + 12 hex of sha1 of the full resource path), not the basename; the glb mesh table and the cache use the same key (MAPF-OI-41) [steps 7, 12].
- Matrix rows convention: M = YUP @ [axisᵀ | origin/128]; applying the axis as columns mirrors props (MAPF-BF-06). The scale stays in the matrix unnormalised; normals are not corrected for it; mirrored axes (det < 0) are not flipped (0 in ch8) [step 12].
- Indices uint16 when the primitive has at most 65,535 vertices, else uint32; one binary buffer, each accessor padded to 4 bytes; one REPEAT sampler (9729 / 9987 / 10497), only when a texture is written (a `--textures off` glb has no images, textures or samplers) [step 12].
- `skip_material` applies to MD6 submeshes too; skipping only LMB wrote an extra splatter primitive in ch9 (E-OI-2) [step 12].
- `extensionsUsed` lists only extensions in use (E-OI-9) [step 12].
- Vegetation: scale 1.8 comes from `edit.renderModelInfo.scale` and is already in the axis; instance conversion: scale = column norms of R = M[:3,:3], rotation = quaternion (xyzw) of R/scale; a sheared instance becomes a plain matrix node; instances are grouped per LMB basename; node `"foliage:" + <lmb>` (ch9 `foliage:bg0516.md6mesh`) with extras `{group: "vegetation", instances, model, class}` under a `foliage` parent with `{group, instances, extension}` [step 10].
- Heat haze (`heathaze_ng`) and clip, occluder, `textures/common/`, leaking, splatter, bloodshader submeshes are skipped (MAPP-09, step 12; the test runs on the lowercased name — case-insensitive, map_export.md s.5.1). Ceiling fans (`tngFuncKeyframed` + `ceilingfan`) are placed (MAPF-BF-10) [steps 5, 12].
- Mesh names: the reference uses `<name>__<12 hex>.bmodel` and `<name>.md6mesh`; a different name is tolerated (E-OI-16) [step 12].
Acceptance (counts.json against):
| number / criterion | expected |
|---|---|
| ch8 nodes (no lights) | 2,619 |
| ch8 meshes / primitives / materials | 394 / 783 / 418 |
| ch8 vertices / triangles | 773,978 / 556,628 |
| ch8 strip primitives with the exporter's index order | 595 of 783 (188 identical in index order) |
| ch8 node matrices | within 1e-5 (observed max 4.95e-7) |
| ch8 POSITION, TEXCOORD_0 / NORMAL | identical / within 1e-5 (observed 1.19e-7) |
| ch9 primitives / meshes | 1,591 / 729; 0 index mismatches |
| ch9 vegetation | 10,980 instances at scale 1.8; T, R, S within 1e-5 (observed T 0, R 6.0e-8, S 1.2e-7) |
| ch9 nodes without lights | [derived from the guide, not recorded] 4,958 = 4,956 used + `foliage` parent + instance node (5,443 total minus 482 lights and 3 light group nodes) |
| ch9 scaled nodes | 31 (28 mesh at 0.5 to 10, three sky domes at 10.0) plus the instances |
| validator | 0 errors |
Not in KB: the ch8 total node count with lights (derived 2,913 in the guide's acceptance table, unchecked); post-MAPF-OI-48 ch8 light count of the chapter glb (the `_web.glb` has 291).

## Comparer
Follow prompts/_comparer_brief.md.
Reference: `python <Command_console>\tew_map_export\scripts\export_chapter.py --game <stock install> --chapter 8 --textures off --no-lights --out <rebuild_test>\<run>\reference` and the same with `--chapter 9` (flags: pipelines/map_export.md s.3; single-chapter `--out` writes into the folder itself, confirmed 2026-11-25). Take the glb from `gltf\<package>.glb`. Compare with a reader that pairs nodes by path/identity, as the 2026-11-18 scripts did (`glbr.py`, `struct_cmp.py`; not in KB, write your own).
Pass criteria:
| area | criterion |
|---|---|
| node count, names, parent paths, child order (non-light nodes) | exact |
| node local and world matrices | within 1e-5 |
| meshes, primitives, attribute sets and types, vertex and index counts | exact (ch8 783; ch9 729 meshes, 1,591 primitives) |
| POSITION, TEXCOORD_0 | exact |
| NORMAL | within 1e-5 |
| index order (winding) | exact on all primitives; any parity difference is a FAIL |
| material names and primitive assignment | exact |
| metallic, doubleSided; roughness incl. 4 glass at 0.05 | exact on ch8 418 (roughness and alphaMode only if built) |
| vegetation: count, T, R, S, node names, extras | 10,980; within 1e-5; names and extras exact (pass 3 rule) |
| extensionsUsed | equal to the reference minus extensions of unbuilt parts |
| mesh names, node index order, image URI prefix, extras key order | TOLERATED (E-OI-16) |
| validate_glb | 0 errors |
Textures, lights, emission and material extras are out of scope here (TOLERATED as not built); they are graded in map_04 to map_06.

## History
| date | verdict | note |
|---|---|---|
| 2026-11-17 | ch8 glb not a match: structure equal (2,619 nodes, 783 primitives), 595 strip primitives with wrong parity, material rules missing; the parity fix `(a, c, b) if i % 2 == 0 else (a, b, c)` was not re-run | history/notes/rebuild_test_glb_writer_2026-11-17.md |
| 2026-11-18 | E2E chapter 9: meshes 1,591 primitives and POSITION exact from pass 1; scale (E-OI-3), MD6 skip (E-OI-2), extensionsUsed (E-OI-9) fixed in pass 2; vegetation names (E-OI-8) in pass 3 | history/notes/rebuild_test_e2e_map_ch9_2026-11-18.md, ..._pass2_..., ..._pass3_... |
| 2026-11-25 | all criteria PASS (or E-OI-16 tolerated) against a fresh `--textures off --no-lights` reference of both chapters; KB gaps closed: strip-evidence denominator, per-primitive u16/u32, samplers/images only with textures, vegetation node order, `skip_material` case-insensitive, `surfacetype` source, single-chapter `--out` | history/notes/rebuild_test_map_03_meshes_and_glb_2026-11-25.md |
