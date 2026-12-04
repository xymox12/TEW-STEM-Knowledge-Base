# Rebuild test: map_03_meshes_and_glb (2026-11-25) — comparer report

Run: `<WORK_DIR>/rebuild_test\map_03_meshes_and_glb_2026-11-25\` (builder) — LMB and MD6
readers, vegetation instancing, glb writer, KB-only per `prompts/map_03_meshes_and_glb.md`.
Comparer: fresh reference export from the canonical tool, comparison by
`prompts/_comparer_brief.md`, KB gaps closed in place.

## Reference

```
python tew_map_export\scripts\export_chapter.py
    --game <OLD_GAME_ROOT> --chapter 8 --textures off --no-lights
    --out <WORK_DIR>/rebuild_test\map_03_meshes_and_glb_2026-11-25\reference
```
and the same with `--chapter 9`. Repo checked out on `release-docs` @ `67dbea9`;
`git diff main..release-docs -- scripts/` is empty, so the scripts are `main`
(`2bcb3fd`). Single-chapter `--out` confirmed: the exporter writes into the folder
itself (glb at `reference\gltf\<package>.glb`); the caution in the prompt is removed.
Environment: Python 3.13.17, numpy 2.5.5, Pillow 13.0.0 (same interpreter for the
comparison). Reference ch8: 2,619 nodes / 394 meshes / 783 primitives / 418
materials / 773,978 vertices / 556,628 triangles; ch9: 4,958 nodes / 729 meshes /
1,591 primitives / 764 materials / 6,367 accessors / 10,980 vegetation instances.
Both validate OK. No `dump\` output used.

## Comparison

Scripts: `compare\glb_cmp.py` (in the run folder), results `compare\results_ch8.json`
and `results_ch9.json`. Nodes paired by path (tuple of names from the scene root,
order-stable for duplicate paths); meshes paired through the paired mesh nodes
(mesh names are E-OI-16 tolerated, so they are not a key); primitives compared
positionally inside the mesh. Independent checks beyond the script: strip/list
counts re-derived with the canonical `lmb_parse` over the reference cache
(`skip_material` on the LMB submesh name and the MD6 `material` field, zero-triangle
and non-finite drops — ch8 595 strip / 188 list, ch9 1220 / 371); vertices and
triangles summed from the reference glb; glass roughness 0.05 on the 4 ch8 glass
materials inspected; accessors (6,367) and root `extras.foliage` equal; the
builder's `validate_glb.py` re-run on all four glbs (0 errors each; a stray
`validate_result.json` it writes to the process cwd was deleted).
The builder's CONFLICT investigation (`src\sign_rules.py`) was re-run by the
comparer and reproduces the recorded evidence numbers exactly (sum rule: 446,562
agree / 121 disagree over the 446,683 nonzero-dot triangles).

## Criteria (prompts/map_03_meshes_and_glb.md)

| area | criterion | result |
|---|---|---|
| node count, names, parent paths, child order (non-light nodes) | exact | **PASS** — 2,619 / 2,619 ch8 and 4,958 / 4,958 ch9 paired, 0 unmatched, 0 child-order diffs, 0 node-extras diffs |
| node local and world matrices | within 1e-5 | **PASS** — ch8 local/world max 4.95e-7, ch9 3.91e-7 |
| meshes, primitives, attribute sets and types, vertex and index counts | exact | **PASS** — ch8 394 meshes / 783 primitives, ch9 729 / 1,591; attribute key sets, componentTypes and types equal on every primitive; index componentType equal |
| POSITION, TEXCOORD_0 | exact | **PASS** — bitwise equal on every primitive, both chapters |
| NORMAL | within 1e-5 | **PASS** — ch8 max 5.96e-8, ch9 0.0 |
| index order (winding) | exact on all primitives | **PASS** — 0 index mismatches in 783 + 1,591 primitives (any parity difference is a FAIL; none) |
| material names and primitive assignment | exact | **PASS** — 418 / 764 materials, names equal, per-primitive assignment equal |
| metallic, doubleSided; roughness incl. 4 glass at 0.05 | exact on ch8 418 | **PASS** — 0 diffs; 4 glass materials roughness 0.05 and alphaMode BLEND in both (roughness and alphaMode graded: built) |
| vegetation: count, T, R, S, node names, extras | 10,980; within 1e-5; names and extras exact | **PASS** — 10,980 instances; T max 0, R max 5.96e-8, S max 1.19e-7 (reference scale range 1.7999990–1.8000011, f32); `foliage` and `foliage:bg0516.md6mesh` extras exact; ch8 TOLERATED (no vegetation) |
| extensionsUsed | reference minus unbuilt parts | **PASS** — ch8 `[]` both; ch9 `["EXT_mesh_gpu_instancing"]` both |
| mesh names, node index order, image URI prefix, extras key order | TOLERATED (E-OI-16) | **TOLERATED** — mesh names equal after hash/extension normalisation (0 diffs); no images either side |
| validate_glb | 0 errors | **PASS** — 0 errors on all four glbs |

Scaled-nodes criterion: the reference has 34 nodes with a non-unit matrix scale —
the 31 renderModelInfo scales (0.5–10, three sky domes at 10.0) plus exactly the 3
record-level sqrt(2)-axis placements (`kn_medicalposter_00c_3`, `kn_medicalposter_00d_3`,
`jn_instruments_02_5`) the builder's BUILD_LOG note describes; matrices match the
builder's within 3.91e-7 either way. The 595-strip, 773,978-vertex and 556,628-triangle
acceptance numbers were re-measured from the reference, not taken from the builder.

**Verdict: every pass criterion PASS (or TOLERATED as the prompt allows). No FAIL.**

## Gaps found and where each was filled

All from the builder's BUILD_LOG GUESS/CONFLICT list; none changed the verdict.

1. **Strip-evidence denominator (builder CONFLICT).** models.md s.4a and guide
   step 6 recorded "agrees on 446,562 of 446,683 triangles" of the 595 ch8 strip
   primitives, while the decode holds 447,085. The comparer reproduced the
   recorded numbers exactly with a sum-of-dots sign rule: 446,683 is the subset
   with at least one nonzero vertex-normal dot (446,562 agree / 121 disagree /
   402 all-zero-dot excluded). Fixed in place: `formats/models.md` s.4a
   (clarification added), `pipelines/map_export_rebuild.md` step 6 (same).
2. **u16/u32 index threshold (builder GUESS).** The KB said "uint16 when the mesh
   has at most 65,535 vertices"; the code tests the primitive's own vertex count
   (`len(P) <= 65535`, `tew_gltf_export.py` l.183). The builder's per-primitive
   reading was right. Fixed in place: `pipelines/map_export.md` s.11 (strike),
   guide step 12 (strike), `prompts/map_03_meshes_and_glb.md`.
3. **Images/textures/samplers without textures (builder GUESS).** Not stated in
   the KB; the code adds the sampler with the first texture and writes the three
   keys only when an image exists (`get_texture` l.333-334, `if images:` l.578),
   confirmed by the ch8/ch9 `--textures off` reference glbs (no samplers or
   images). Fixed: `pipelines/map_export.md` s.11, `formats/decl_material.md`
   s.8d, guide step 12, `prompts/map_03_meshes_and_glb.md`.
4. **Vegetation node order and root-extras gate (builder GUESS).** Not stated:
   the instancing stage runs after all placement mesh nodes, groups in ascending
   `lmb` string order, the `foliage` parent appended last, sheared fallback
   matrix nodes in the vegetation stage in placement order, top-level
   `extras.foliage` only when instanced nodes exist (code l.495-558; the
   comparison found 0 child-order differences). Fixed: `pipelines/map_export.md`
   s.4.5.
5. **`skip_material` case rule (builder NOTE "case-sensitive as written").** The
   KB was silent; the code lowercases the name first (`n = name.lower()`,
   `skip_material` l.88-96), so the test is case-insensitive and the builder's
   case-sensitive implementation was the wrong reading (no observable difference
   in ch8/ch9). Fixed at the rule's home `pipelines/map_export.md` s.5.1, plus
   the restatements in `formats/models.md` s.4a and `prompts/map_02` l.35,
   `prompts/map_03`, `prompts/map_05`.
6. **`surfacetype` source for placeholder factors (builder GUESS, ungraded
   here).** The code reads the top-level key of the s.8a decl parse
   (`params.get("surfacetype")`, `build_materials.py` l.188; a non-string value
   contributes nothing) — the builder's guess matched. Fixed:
   `formats/decl_material.md` s.8c.
7. **Single-chapter `--out` (prompt caution "not confirmed").** Confirmed: the
   exporter writes into the folder itself. Fixed: `prompts/map_03_meshes_and_glb.md`.

No tool bug was found; no new rows in `registries/open_items.csv`.

## Second cold build

Needed. The fixes above are rule clarifications the builder hit as guesses or a
wrong reading (skip_material case, per-primitive index type, sampler/images gate,
vegetation node order, surfacetype source) plus one corrected evidence sentence;
a builder must reproduce them from the KB alone before the fixes count as tested.
The strip-parity, cache_name, MD6 and vegetation-TRS rules are confirmed by this
run and need no retest.

## Files

- Run folder: the builder's outputs, `compare\glb_cmp.py`, `results_ch8.json`,
  `results_ch9.json`, `reference\` (ch8, ch9 and `reference\ch8\` re-run made
  after the ch9 run overwrote `reference\placements.json`).
- KB changed: `formats/models.md` s.4a, `formats/decl_material.md` s.8c and s.8d,
  `pipelines/map_export.md` s.4.5, s.5.1, s.11, `pipelines/map_export_rebuild.md`
  steps 6 and 12, `prompts/map_03_meshes_and_glb.md` (trap list, reference
  caution, history row), `prompts/map_02_placements.md`, `prompts/map_05_materials_textures.md`.
