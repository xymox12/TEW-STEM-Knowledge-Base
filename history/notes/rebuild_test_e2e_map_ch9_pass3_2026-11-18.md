# E2E test pass 3, chapter 9 (the_cruelest_intentions), 2026-11-18

Phase A: cold build from the KB text at d106203 (after 456f6ac, the pass-2 corrections). Output `rebuild_test/e2e/map_ch9_pass3/`, log `BUILD_LOG.md`. Phase B: compared against `dump/chapters/the_cruelest_intentions/` (reference glb and textures) with the pass-2 scripts (paths moved to pass 3). Results: `map_ch9_pass3/compare/` (`results_struct.json`, `results_mat_light.json`, `results_mat_pbr.json`, `results_light_num.json`, `pix_merged.json`, `REPORT.md`).

Note: during the session the KB HEAD moved (f15217d, 62a9d7d, character pl0000 passes 3 and 4 and STATUS.md). They change no map rule.

## Phase A counts (rebuild)
nodes 5,443; meshes 729; primitives 1,591; triangles 851,962; materials 764; images 2,232 (all decode); normal slots 723; specular slots 723; emissive 30; placeholders 7; vegetation 10,980 instances; lights 482 (413 point, 66 spot, 3 directional; 10 parked: 8 zero colour, 2 large fill; 7 moveable, all parented). Stage A 5,030 mesh + 10,980 foliage; stage B used 4,956, skipped 74. validate.py: 0 errors.

## Phase B verdict
| category | verdict | numbers |
|---|---|---|
| counts | PASS | nodes 5,443; meshes 729; primitives 1,591; materials 764; images 2,232; textures 2,232; accessors 6,367; lights 482; vegetation 10,980 |
| node tree | FAIL (cosmetic) | paired 5,443; parent mismatch 0; scale mismatch 0; names equal 5,442; the instance node name differs (below) |
| matrices (<= 1e-5) | PASS | node world max 1.0e-6; instancing T 0, R 6.0e-8, S 1.2e-7 |
| mesh data | PASS | 729 pairs; POSITION 0; NORMAL 6.0e-8; TEXCOORD_0 0; index mismatches 0 |
| instancing | PASS | 1 group, 10,980 instances, one node name differs (below) |
| materials: PBR, textures, alpha, emissive factor, extensions | PASS | 764 names; 0 differences in base/normal/emissive image names, factors, alphaMode, cutoff, doubleSided, extensions |
| material extras | FAIL | 763 of 764 equal; 1 entry: `emission.texture_package` on the screen material `materials/video/binkvideo_blend` (reference `the_cruelest_intentions`, rebuild null) |
| images | PASS | 2,232 referenced; 2,186 pixel-identical (2,180 after alpha 255 is added to an RGB reference: tolerated); 46 differ by at most 1 LSB, minimum PSNR 66.39 dB (criterion 50); 0 truncated |
| lights: geometry, colour, intensity, range, cones, parents | PASS | 482 names; translation, rotation, matrix, parent, type, colour, intensity, range, spot cones all within 1e-5 |
| lights: extras | FAIL | 12 keys differ on 482 lights (list below); the other keys are equal |

Light extras that differ: `confidence` (482: reference notes, rebuild []); `game_type` (482: reference LIGHT_POINT/SPOT/PARALLEL, rebuild `idLight`); `targeted_by_changer` (8: reference false, rebuild null); `inferred_from` (7: reference `entitydef lightInfo`); `noShadows` (7 moveable: reference true, rebuild null); `lightRadius_raw` (7 moveable: reference null); `lightRadius` and `lightRadius_local` (2: LIGHT_PARALLEL `sun2`, `sd_boogeyman_light_light_point_2`, reference null); `lightCenter` and `lightCenter_local` (1: `sun2`, reference null).
Vegetation: the instance node is `foliage:bg0516.md6mesh` in the reference and `foliage_instances_bg0516.bmd6model` in the rebuild; the parent `foliage` extras differ (reference `{group, instances, extension}`).

## Tolerated differences
- RGB reference images stored as RGBA with alpha 255 in the rebuild (29 images; mode counts RGB 1,475 vs 1,446 and RGBA 34 vs 63). Pixel-identical after alpha is added (KB `E-OI-16`).
- Not checked in this pass: image URI prefix and extras key order (E-OI-16); the compare scripts do not report them.

## KB changes made in this phase (each from code, marked where a claim changed)
- `formats/lights.md` s.8: new bullet "Extras: pass 3 rules" (nulls for radius and centre, `targeted_by_changer` only for zero colour, `game_type` names, `inferred_from`, moveable `noShadows` and `lightRadius_raw`, `off_reason` for (a) and (b) only, `confidence` assembly and note texts with ch9 counts). `game_type` claim changed (~~raw record type~~).
- `formats/decl_material.md` s.8e: "emission value rules" (`texture`, `texture_package` for screen = chapter package, `strength`, decl colour split).
- `pipelines/map_export.md` s.4.5: vegetation node names and extras (`tew_gltf_export.py` l.536-555, l.589-591).
- `pipelines/map_export_rebuild.md`: "Pass 3 status" block.

## Phase A decisions that were wrong (GUESS or BLOCKER in BUILD_LOG.md)
- screen `texture_package` written null (rule: chapter package).
- moveable `noShadows` written null (rule: `not shadow`, true for 7 of 7).
- moveable `lightRadius_raw` written raw (rule: null).
- `game_type` written as the class name (rule: lightType name).
- `inferred_from` written as `lightInfo` (rule: `entitydef lightInfo`).
- `targeted_by_changer` and `changer` written null for all (rule: zero-colour only).
- `confidence` written []; `off_reason` text for startOff-only lights (rule: null).
- `lightRadius` and `lightCenter` written raw where the KB rule (s.8) says null. This is a misapplication of an existing rule, not a KB gap.
- foliage node name and extras (KB silent in phase A; now documented).

Confirmed guesses: decl colour split, moveable `lightColor` alpha 1.0, moveable `type`, normal and specular slot rule, transmap bimage path.

## Next
Another pass is needed for the rebuild side (not the KB): implement the 12 light-extras rules, the screen `texture_package`, and the vegetation names and extras. No further KB change is expected unless that pass finds a new difference.
