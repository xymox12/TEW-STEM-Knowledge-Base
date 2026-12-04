# E2E C: five-id character set, KB-only cold build, pass 1 (2026-11-18)

Ids and variants: em1100 (Sadist, cut-out), em8400 (Keeper, default and `--attachments`), np00xx (default and assembly `np00xx__0053_0150_0250`), pl1000 (Kidman, cornea and hair), am0100. Each built unrigged and rigged. Reference: the existing `export_character.py` with the same options, `--no-render`, half textures, into `char_set/compare/ref/`. Build: `char_set/` (KB only; `BUILD_LOG.md`). Report and raw numbers: `char_set/compare/REPORT.md`, `compare/rows.json`, `compare/cmp/`.

## Verdicts per category (reference comparison)

| id (variant) | geometry | mesh name | nodes | skins/IBM | weights | helpers | materials | images | storage |
|---|---|---|---|---|---|---|---|---|---|
| em1100 | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | FAIL | PASS |
| em1100 (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | PASS |
| em8400 | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | FAIL | FAIL |
| em8400 (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | FAIL |
| em8400 | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | FAIL | FAIL |
| em8400 (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | FAIL |
| np00xx | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | PASS | PASS |
| np00xx (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | FAIL | PASS | PASS |
| np00xx__0053_0150_0250 | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | FAIL | FAIL |
| np00xx__0053_0150_0250 (rigged) | PASS | FAIL | FAIL | FAIL | PASS | FAIL | FAIL | FAIL | FAIL |
| pl1000 | PASS | FAIL | PASS | PASS | PASS | PASS | FAIL | FAIL | FAIL |
| pl1000 (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | FAIL | FAIL | FAIL |
| am0100 | PASS | FAIL | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| am0100 (rigged) | PASS | FAIL | FAIL | PASS | PASS | FAIL | PASS | PASS | PASS |

Weights: per-vertex joint sets and values identical on every id. The raw slot order differs on about 12.5 % of rigged vertices (open, CHR-O24). Storage: all five ids match the reference storage table except the default em8400 table (`wp8401_c_ng` missing; CHR-O26). Attachment placement (em8400 `--attachments`): node matrices match in both files; the mesh node name differs like every other id. Assembly piece selection (np00xx): meshes, primitive counts (2 / 14 / 1) and skin joint counts match; materials and rigged bind order do not.

## Failures and their rules (KB fixed in place)

- Mesh name: `<mesh>.md6mesh` (`formats/character_rig.md` s.1, s.13.6). Build used `.bmd6model`.
- Cut-out: material level, no split (`pipelines/character_export.md` s.5, corrected; s.17.13).
- `doubleSided` true on every material (`pipelines/character_export.md` s.17.13).
- Bimage decode at mip 0; `--textures half` applies to VT and coverage only (`character_export.md` s.17.4, corrected; CHR-O25 for the help text).
- Hair maps of bimage materials from the sibling resources (`character_export.md` s.17.4 `hair_maps`, restated in s.17.13).
- Helper roles on the generic path: name rule only; vertex-count rule is legacy-only (`character_rig.md` s.13.6, clarified).
- Rigged node order (mesh nodes, then root) and mesh node names; scene name (`character_rig.md` s.13.6, clarified).

## GUESS and BLOCKER items

Resolved by the reference or code: G1 (no split), G3 (rough R = 255, confirmed on pixels), G5 (normal PNG, confirmed), G6 (name rule), G7 (doubleSided), B1 (drivers do not change glb matrices), B2 (hair sibling maps), B5 (attachment node matrices match). Code only: G2 (cornea factor without image). Not exercised: G4 (transmap cut-off), B3 (card and alias), B4 (visual check not done).

## Gaps filled in the KB

- `pipelines/character_export.md` s.5 (cut-out rule), s.17.4 (bimage mip), s.17.13 (this pass: mesh name, doubleSided, helper roles, node layout, normal and rough checks, drivers, slot order, storage table).
- `formats/character_rig.md` s.13.6 (node order, mesh names, generic helper path, legacy-only vertex rule).
- `pipelines/character_export_rebuild.md` s.20: corrections and the acceptance table for the five ids (glb materials, cut-out materials and primitives, primitives, images, joints, storage).
- `registries/open_items.csv`: CHR-O24 (raw weight slot order), CHR-O25 (`--textures` help text), CHR-O26 (default em8400 storage table), CHR-O27 (mesh node names for other forms, [code] only), CHR-O28 (assembly rigged shared-bind and tree order).

## Second pass

Needed. Build fixes for: material split and doubleSided, bimage mip, hair sibling maps, helper roles, rigged node order and names, mesh name. Then re-run the five ids against the same reference (reference kept in `char_set/compare/ref/`). CHR-O28 needs a look at the part order in `export_character_rigged.py` before the next build. CHR-O24 is open and will stay a tolerated difference until a rule is found.

## Process notes

Background runs in the sandbox were killed when the tool call ended, so the reference exports ran in foreground chunks of at most 170 s (the exporter resumes from its step manifest). The device relay dropped once during the run; the reference rerun then started from the cached steps.
