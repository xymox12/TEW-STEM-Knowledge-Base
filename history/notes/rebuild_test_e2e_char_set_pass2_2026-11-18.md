# E2E rebuild test, character set (five ids), pass 2 (2026-11-18)

Phase A: KB-only cold build of em1100, em8400 (default and `--attachments`), np00xx (default and assembly `np00xx__0053_0150_0250`), pl1000 (Kidman) and am0100, textured and skinned glb each, from the current KB text (pipelines/character_export_rebuild.md s.20 and s.21; character_export.md 17.4, 17.5, 17.11, 17.13; character_rig.md 13.3 to 13.7, 13.12). The build met the s.20 acceptance table on all seven variants. Log: `rebuild_test/e2e/char_set_pass2/BUILD_LOG.md`.

Phase B: each glb compared with the reference export of the same ids and variants. Report: `rebuild_test/e2e/char_set_pass2/compare/REPORT.md`; raw: `compare/cmp/`.

## Verdicts

| id / variant | glb | nodes | meshes | geometry | skins | weights_set | weights_slot_order | helpers | materials | images | extensionsUsed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| em1100/default | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| em1100/default | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| em8400/default | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| em8400/default | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| em8400/attach | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| em8400/attach | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| np00xx/default | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| np00xx/default | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| np00xx/assembly | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| np00xx/assembly | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| pl1000/default | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| pl1000/default | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| am0100/default | unrigged | PASS | PASS | PASS | n/a | n/a | n/a | n/a | PASS | PASS | PASS |
| am0100/default | rigged | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
Storage tables equal to the reference for all seven variants (by material path and kind). Every image slot pixel-identical in RGBA.

## Corrections to the KB (in place, marked in the topic files)

- character_export.md 17.4: no-`_s` hair and lash constants: roughness 0.6 default, specularFactor 0.5 for hair and lash (beard 0.25), anisotropy 0.5. Source: `prepare_export_textures.py` l.417-424. Found on pl1000 `pl1010_eye_lash_ng`.
- character_export.md 17.5: unrigged scene name `TEW character` (`build_character_glb.py` l.455).
- character_export.md 17.13: storage table of an assembly is the default source's only (np00xx: 3 rows).
- character_rig.md 13.3: weight slot order (CHR-O24) verified on every rigged vertex of all seven variants.
- character_rig.md 13.12: tolerated unused MAT4 accessor (125 entries) in the reference np00xx assembly rigged glb.
- character_export_rebuild.md s.22: phase B summary; the s.20 cut-out column counts every MASK material (alpha rule as well as coverage gate).

## Phase A results (before phase B fixes)

The phase A build had the two rules above missing, so the pl1000 lash material and every unrigged scene name differed; all other categories already matched. The phase A numbers in BUILD_LOG.md are from that build; the files in `out/` are from after the phase B fixes.

## Tolerated (content equal)

Generator string; rigged `children: []` on leaf nodes and the body skin name `body` (reference only); image and bufferView order in np00xx (reference differs, pixels equal); unused accessor (reference only); byte sizes (information only; the structure of the other rigged files was not diffed).

## Open

- Helper drivers (`expressions`) not applied (B1, viewer and retarget).
- Blender run and render check not done (B4); Keeper socket (CHR-O07) matches the reference by geometry and node only.
- Another pass is needed: a KB-only pass 3 to show the corrected KB reproduces the outputs without reading code (the two code-only rules came from the exporter, not from the KB text).
