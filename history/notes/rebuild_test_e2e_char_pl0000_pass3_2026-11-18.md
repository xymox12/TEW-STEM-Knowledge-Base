# E2E pass 3, pl0000 (Sebastian), 2026-11-18

Cold KB-only build (phase A), then comparison with the reference export (phase B). Build and outputs: `rebuild_test/e2e/char_pl0000_pass3/` (`BUILD_LOG.md`, `pl0000.glb`, `pl0000_rigged.glb`, `summary.json`, `validate.json`, `compare/`). KB read: current text at d106203 (character files unchanged since 90cb96f). Not read in phase A: `history/`, `compare/`, `ref/`, `Command_console`.

## Phase A (build from the KB)

Changes from pass 2 (rules from `character_export.md` 17.4, 17.11 and `character_rig.md` 13.6):
- Hair and eyelash: two images each (metal-rough RGB with R = B = 255, G = roughness; spec RGBA with A = spec), not one.
- Hair and eyelash spec source: R channel of the colour decode (spec mode), not luma.
- `specularColorFactor` [0.48, 0.43, 0.31] on hair, eyelash and beard.
- Helper roles by the vertex-count rule; `tew_role` and `skin_joint` on all 32 helper nodes.

Results: 219 joint nodes, 2 mesh nodes, skins 149 and 67, 21 primitives, 48,093 vertices, 55,094 triangles, 12 materials, 27 images, 18 storage entries (9 VT, 4 bimage, 3 card, 2 alias, 0 missing), validate ok. Helper roles 13 attach (origin included), 7 unused, 12 normalmap, 187 deform; `skin_joint` true on 20. Glb sizes 13,874,452 B and 14,524,596 B (KB 13,896,036 and 14,548,344; information only).

## Phase B (comparison)

| Category | Verdict | Basis |
|---|---|---|
| Geometry | PASS | positions, normals, uv and indices equal (max diff 0; rigged normals 6e-8) |
| Skins and joints | PASS | joint lists and order equal; IBM max diff 0; per-vertex joint sets equal; weights max diff 0. Slot order differs on 12.5% of vertices (cosmetic) |
| Node tree | PASS | 222 nodes, names, order and parents equal; matrices max diff 0 |
| Helper metadata | PASS | 32 nodes; `tew_role` and `skin_joint` equal by name; origin attach; attach_06 deform, no extras (as the reference) |
| Materials | FAIL, KB fixed | factors, alpha, roles and slot pixels pass. Failed: `normal_convention` string, `notes`, `texCoord` (KB silent) |
| Images | PASS | all 30 material slots at PSNR >= 51.55 dB (17 pixel-identical; max diff 4 on hair spec). Not byte-identical: normal maps renormalised, BC1 rounding |
| Storage | FAIL, KB fixed | texture entries 30 vs 27 (KB silent on dedupe); image count 27 equal; image bytes -20 KB (information only) |

Failures traced to code:
1. `normal_convention` and `notes` strings (`build_character_glb.py` l.351, l.375-376; `prepare_export_textures.py`).
2. Texture dedupe by content hash and `texCoord: 0` (`build_character_glb.py` l.301-316, l.336-361).
3. BC1 and BC3 palette rounding. The exporter builds the palette in float and rounds once (half to even). Integer midpoints gave 89 hair `_s` texels off by 1 (0 after the float rule, verified against the exporter's own decode, `compare/decode_probe/bc1_variant.py`). The hair spec error (max 4) and the eyelash normal error (max 3) come from this, and the hair maps need float32 (eyelash spec max 1 in float64).

## KB edits (in place, marked where they correct text)

- `formats/bimage.md`: palette rounding rule for BC1 and BC3 (new bullet after "Alpha").
- `pipelines/character_export.md` 17.4: hair and lash maps in float32; spec input must match the exporter's decode.
- `pipelines/character_export.md` 17.5: texture dedupe by sha256; `texCoord: 0`.
- `pipelines/character_export.md` 17.11: material extras, the exact strings and notes (correction marked).
- `pipelines/character_export_rebuild.md`: section 18 (pass 3 corrections).
- `STATUS.md`: pass 3 status line.

## Gaps and next step

- Another pass is needed (pass 4) to confirm the KB edits: the pass-3 build does not yet implement the dedupe, the strings, `texCoord` or the float BC1/BC3 rule.
- Normal maps: max diff 1 (eyelash 3) after renormalisation, PSNR 51.6 to 53.1 dB. The exact rounding is not identified; the PSNR criterion passes.
- Byte sizes: -0.16% (-20 KB of images). Encoder detail not identified; information only (rebuild guide section 8).
- Tool caveat: `compare_glb.py` matches images by name. Both glbs have unnamed images, so its image section compared one pair and reported it as identical. The per-slot check (`compare/scripts/image_psnr.py`) is the one to use.
- Not in scope: viewer, GUI, Blender run.
- Housekeeping: a stray copy `src/build_pass2_ref_unused.txt` in the pass-3 folder could not be deleted (deletion is not permitted there). It is not used.
