# E2E pass 4, pl0000 (Sebastian), 2026-11-18

Work folder: `rebuild_test/e2e/char_pl0000_pass4/` (build log `BUILD_LOG.md`, comparison `compare/REPORT.md`, numbers `compare/phaseB.json`). Phase A built from KB f15217d using the pass-3 code with exact-match patches (`src/make_build4.py`). Decode cache: the pass-2 work folder.

## Verdicts (phase B)

- PASS: geometry; node tree and matrices; skins and inverse binds; per-vertex joint sets and weights (values); helper metadata; materials, extras, notes and texCoord; texture table (27 = 27, unique sources 27); validate (0 errors, 0 warnings).
- FAIL: images by material slot, nine normal slots. 21 of 30 slots pixel-identical in RGB. The normal slots differ by one level: rounding gives RGB 50.30 to 51.82 dB, truncation gives identical pixels.
- Tolerated: weight slot order on 5,991 vertices (12.5%), values identical; the rule that picks the order for 3- and 4-joint vertices is not found.

## What changed from pass 3 (phase A)

- BC1 and BC3 palette midpoints: float, rounded once, half to even (hair `_s` 89 texels differ from the integer rule).
- Hair and lash maps in float32.
- One texture per image file, deduplicated by sha256 of the bytes: 27 textures (pass 3: 30).
- `texCoord` 0 on every texture reference.
- `normal_convention` string and `notes` on the cut-out, cornea and eye-occlusion materials.

## KB edits (phase B)

- `pipelines/character_export.md` 17.4: normal map truncation rule (exporter float32 steps); 17.12: RGBA PSNR figures marked, RGB figures added.
- `pipelines/character_export_rebuild.md` section 19: pass 4 corrections.
- `STATUS.md`: pass 4 line.

## Open

- Pass 5: change the normal rounding in the build to truncation, rebuild, confirm 30 of 30 slots pixel-identical in RGB.
- Weight slot order for 3- and 4-joint vertices: no rule in the KB yet.
