# Verification report

Checker: independent verification pass, 2026-11-17. Scope: topic files in `formats/`, `engine/`, `pipelines/`, `experiments/`, `paths.md`, plus history copies. Not checked, per instruction: `registries/*.csv`, `STATUS.md`, `DECISIONS.md`, `README.md`. Nothing in the KB was edited. Helper scripts are in `$HOME/verify_scripts/` (outside the KB).

Sources were read under `Command_console` (CC). Git commits were checked with `git cat-file` in each sub-repo (`tew_texture_import`, `tew_map_export`, `tew_character_export`). Note: the CC root repo has one commit (`e514c98`); the working commits live in the sub-repos.

## Summary

| Check | Result |
|---|---|
| 1. Relative markdown links | 6 links in 22 files, **0 broken**. 62 backtick file references resolve; 16 do not (bare names, see 1b) |
| 2. Fact spot-check | 66 facts: **62 OK**, 1 NOT FOUND, 1 WRONG (tag), 1 CONFLICT, 1 OPEN |
| 3. Coverage | Good for the history addendum and the bimage census. Gaps listed in 3 |
| 4. Conventions | 1 file without `## Sources`; about 4 unmarked corrections; many untagged numeric lines |
| 5. History fidelity | **Not done.** No Projects tool is available in this session |

## 1. Link check

### 1a. Markdown links
- Script: `$HOME/verify_scripts/links.py`. Scanned 22 files (formats, engine, pipelines, experiments, paths.md).
- Relative `[text](target)` links: 6. Broken: 0.

### 1b. Backtick file references
- Script: `$HOME/verify_scripts/refs.py`. 62 resolve; 16 do not:
  - `character_rig.md` l.14, 100, 106: `rig/helper_rules.json`, `rig/hierarchy_stored.json`, `rig/hierarchy.json` are work-folder paths, not KB files (acceptable, but unlabelled).
  - `character_rig.md` l.253, `character_export.md` l.47: `rig_hinges.py`, `rig_pose_check.py`, `rig_pose_sweep.py`, `rig_tiebreak.py`, `rig_hierarchy.py`. All exist in `tew_character_export/scripts/`. Bare names only.
  - `virtual_textures.md` l.178, 220, 224: `README_vt_extract.md`. Exists at `tew_map_export/docs/`.
  - `map_export.md` l.316, `viewers.md` l.156: `README.prev3.md`, `README.prev6.md`. Exist in the repo root or `flythrough/`.
- Fix: write repo-relative paths (for example `tew_map_export/docs/README_vt_extract.md`).

## 2. Fact spot-check

Result key: OK, NOT FOUND (no support in the cited source), WRONG, CONFLICT (sources disagree), OPEN (the KB already flags it).

### formats/bimage.md (12 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| B1 | 27,018 entries; f21 counts 151 / 5,266 / 11,027 / 10,574 | bimage_format.md s.1, s.3 | OK (sums to 27,018) |
| B2 | 0x1c = numLevels; codec word at 0x21 | bimage_format.md s.1 | OK |
| B3 | Magic 0x094D4942 | bimage_format.md s.6 (`headerMagic == 0x094D4942`) | OK |
| B4 | Header 46 bytes; record 20 bytes; offsets 0x21, 0x25, 0x29 | bimage_format.md s.2 | OK |
| B5 | sourceFileTime range 2014-08-06 to 2015-02-27 | bimage_format.md s.2; sample values converted with Python | OK |
| B6 | Commit 7b4a397 = Stage 2 in tew_texture_import | `git cat-file` and `git show --stat` | OK |
| B7 | PSNR mean 55.04, min 28.18 on pl0010_face_m mip 3, cube 45.31 | bimage_assets.md s.validation | OK |
| B8 | Writer default: 1920 chains to 60^2 (6 levels), 3840 to 60^2 (7) | bimage_format.md s.5; bimage_writer.py `auto` mode | OK |
| B9 | Mip-filter PSNR table (5 rows) | bimage_format.md s.5 | OK (all values match) |
| B10 | Round-trip row says "stamp copied" | bimage_format.md s.9 says only "20/20 byte-identical"; writer default stamp=0 (bimage_writer.py:367) | NOT FOUND. Same claim in experiments/texture_import_tests.md TEX-T02 |
| B11 | Writer stamp=0 behaviour tagged [static] | Behaviour is in Python code, not in the exe | WRONG tag (minor). Should be [data] or code |
| B12 | Ghidra addresses are VAs, source says RVAs (TEX-OI-07) | bimage_format.md s.6 says RVA | OPEN (the KB flags it, which is correct) |

### engine/console.md (10 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| C1 | 494 names: 189 works, 9 stubs, 296 removed | console_cmds.md: 188 / 10 / 296 | OK. KB moves vt_setSource from stub to works, and says so |
| C2 | Dispatcher FUN_140d5afb0; no production check at dispatch | console_tools_check.md s.1c | OK |
| C3 | Gate: flags 0x4000, 0x8000, `3 < productionMode` or 0x10 | console_tools_check.md s.1 (lines 22-24) | OK |
| C4 | productionMode 0x149C9EE40; writes 0x140086151, 0x14008617A, 0x140086195; 194 readers; 5,877,156 instructions | console_tools_check.md s.1d | OK |
| C5 | Cvar settable 608, command-line 35, read-only 29 | Recomputed from cvars.md Full list (flags, after the registration rule) | OK |
| C6 | Silently refused 2,654 | Recomputed: 2,577 with flags, plus 77 rows whose flags column is "—" | OK by sum, but the 77 are not disclosed. Add a note |
| C7 | vt_setSource handler FUN_1402D4C00 | console_tools_check.md s.2, s.4 | OK for the handler. **Omitted:** the source gate `2 < productionMode` (console_tools_check.md l.249) |
| C8 | writeImage at 0x140238CD0; second argument is an image name | console_tools_check.md s.2 | OK |
| C9 | logFile default 1; dated log "log file 'qconsole.log' opened on Wed Nov 11 11:07:51 2026" | cvars.md l.1363; the log in `Epic/TheEvilWithin/logs/` | OK (the line is in `Wed Nov 11 11.50.34 2026.log`) |
| C10 | Stub handler at 0x140A2B800 | console_cmds.md "Registered no-op stubs" | OK |

### engine/resource_loading.md (5 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| R1 | Gate at 0x140084DB2, bytes 7D 74 to 90 90; cvar read at 0x140084D9F | ce_session_1.md s.2 | OK |
| R2 | Donors pl1010_hair_c_ng and pl9000_hair_c_ng; entries 13112 and 3138 in an_emergency_call | dump/texture_import/session/swap/swap_manifest.json | OK |
| R3 | Begin/EndBackgroundLoads for Losing_Grip, numFiles 16; "Read : 0msec" | `logs/Wed Nov 11 11.50.34 2026.log` lines 3, 4, 6 | OK |
| R4 | 348 records, 5.38 MB, 3.5 GB atlas | target_survey.md (5,376,448 B; 3.5 GB) | OK |
| R5 | constantcolor_1_1_1_1_ is 74 B, sha256 e27afd3c | target_survey.md l.202-203 | OK |

### pipelines/texture_import.md (10 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| T1 | Backup 8,693,751,706 B (8.10 GiB) | package_patch.md l.164; TEX-T10 | OK |
| T2 | Decl in 21 packages, 6 payloads | package_patch.md s.1; TEX-T09 "6 variants" | OK |
| T3 | Material 13: 18,108 of 18,953 mask pixels (95.54%) | bimage_assets.md l.42-43 | OK |
| T4 | Material 14 222,018 px; material 15 35,091 px | bimage_assets.md l.39-40 | OK |
| T5 | Hair donor means 63/44/30 and 24/23/22 | target_survey.md l.319-320 | OK |
| T6 | Face rect common (28800, 24960), 1920^2 | target_survey.md l.114 | OK |
| T7 | Commits 482124d, 3da46e0, f02baef, 1f2e02f, 7b4a397, 23c0be7 | `git cat-file` (all six exist) | OK |
| T8 | Lookup runs from the top slot down; map package is slot 6 | package_patch.md l.86-92, l.123 | OK |
| T9 | Sandbox 58.349 GB, 300 files | sandbox.md l.42 | OK |
| T10 | In-game 2026-11-17: clothes unchanged | Only in history/claude_project/texture_import_decl_package_patch_prompt.md. The texture docs do not record this result | OK against the history file, but the texture docs do not support it |

### formats/entitysource.md (8 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| E1 | Chapter 6 = entry 31, 9,899,845 B | pkg_entities_format.md l.34 | OK |
| E2 | header_count 0x3E6E = 15,982 | pkg_entities_format.md l.52-53, l.319 | OK |
| E3 | entityDef 13,213, sound 3,549, particleTNG 1,450 | pkg_entities_format.md l.136 | OK |
| E4 | Per-chapter table (4 rows sampled: an_emergency_call 12,243 / 129 / 33 / 1,993; losing_grip 5,201 no-model) | pkg_entities_format.md l.315-322 | OK |
| E5 | 6,287 placements; 975 meshes; 4,612 of 4,712 (97.88%) | pkg_entities_format.md | OK |
| E6 | Remnants 4,414 of 4,456 (99.06%) | pkg_entities_format.md | OK |
| E7 | Full export commit 287e024 | `git cat-file` in tew_map_export | OK |
| E8 | Tag 2 on 12,416 of 12,479 records | pkg_entities_format.md l.165 (12,416 of 12,479) | OK |

### formats/lights.md (8 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| L1 | Anchor O = E+424; lightColor O-52; lightRadius O-36 | light_format.md table | OK |
| L2 | Identity 188/188; noShadows 114/89; noSpecular 21 | light_format.md | OK |
| L3 | lightType: 192 point (33 unreadable), 16 spot, 1 parallel | light_format.md l.98 says so; l.61 says "155" for point | OK with a source inconsistency (155 vs 192, which does not add up with 33 unreadable) |
| L4 | intensity = max(rgb) * 20 (`--light-scale` default 20) | tew_map_export/scripts/tew_lights.py l.74; export_chapter.py l.1429 | OK for the repo copy. See hazard H1 |
| L5 | range = max(lightRadius) / 128 | tew_map_export/scripts/tew_lights.py l.36, l.256 | OK for the repo copy. See hazard H1 |
| L6 | 4,521 of 5,764 ratio > 1.3; ~1,835 yawed; light_point_12 0.77 to 0.40 | commit d16fb27 message; fileroom_review_2026-11-16.md | OK |
| L7 | lights_off = 7 startOff + 110 zero + 98 fill | save_free_entities_finding.md l.69 gives this. export_chapter.md l.271 says "208 off (110 zero + 98 large fill)" | CONFLICT. 7 + 110 + 98 = 215 vs 208. KB adopts one list without saying the other exists |
| L8 | tew_lights.py writes extras.lightAxis (d16fb27) | tew_map_export/scripts/tew_lights.py l.168 | OK |

Hazard H1: a second, older copy of tew_lights.py sits at `tew_lights.py` (root). It has DEFAULT_LIGHT_SCALE = 0.5 (l.44), range = mean(radius) / 128 (l.129), and no lightAxis. `add_lights_to_glb.py` in the root imports this copy. The KB does not mention it. A rebuild with the root copy would give different intensities and ranges.

### pipelines/map_export.md (5 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| M1 | 32 commits in tew_map_export | `git log` (32) | OK |
| M2 | Commits fb6c0b3, 6c354dc, 89dfd23, b334953 | `git cat-file` (all four exist) | OK |
| M3 | Rows sum to 80,034 placements and 145,400 records | README s.3a rows (arithmetic checked). README total line says 80,007 | OK by arithmetic. s.0 of the KB states 80,034 without the caveat that s.2.1 gives |
| M4 | --no-instancing: 15,932 vs 4,954 nodes | export_chapter.md l.323 | OK |
| M5 | Total glTF 774.5 MB; 17.2 GB | README s.3a total | OK |

### formats/character_rig.md (8 facts)
| # | Fact | Source | Result |
|---|---|---|---|
| K1 | Parent array offsets 6813 (0x1A9D) and 3293 (0x0CDD) | Arithmetic from 0x5D + 40 * 8 * ceil(n/8); rigging_report.md | OK |
| K2 | Weight classes body 18,154 / 15,559 / 5,106 / 6,380; head 10,470 / 5,458 / 7,470 / 7,304 | rigging_report.md l.113-116, l.470-473, l.620 | OK |
| K3 | Beard correlation -0.83 | rigging_report.md, character_notes.md | OK |
| K4 | nibble falsified: 6,380 dead-id vertices; 2,484 clamped | rigging_report.md l.486 | OK. Wording differs: source says "j0 clamps to 0 for 2,484 more" |
| K5 | Joints 161 / 79 / union 219; 21 shared; 58 head-only | hierarchy_stored.md, rigging_report.md | OK |
| K6 | 1,077 full body clips | helper_drivers.md s.1 | OK |
| K7 | BMA 4,812,868 B; i32 at 0x31D0 | rigging_report.md, hierarchy_search_encodings.md | OK |
| K8 | 222 named nodes; 48,093 vertices, deviation 0 | hierarchy_stored_export_verification.md; rigging_report.md s.11.1 | OK |

Tally: 66 facts. OK 62. NOT FOUND 1 (B10). WRONG tag 1 (B11). CONFLICT 1 (L7). OPEN 1 (B12).

## 3. Coverage (source facts in no KB file)

Method: `$HOME/verify_scripts/coverage.py` pulled hex addresses, backticked identifiers and large numbers from each source, and searched all KB topic files and registries. Hits were reviewed by hand. Items below are the substantive gaps.

| Source | Facts with no KB home |
|---|---|
| tew_texture_import/docs/bimage_format.md | s.5 Doom 3 BFG `bimageFile_t` comparison (32-byte packed header, `colorFormat` field, the stamp hypothesis). Not in formats/bimage.md. Also the `_ng` count 17,424 |
| tew_texture_import/docs/console_tools_check.md | vt_setSource production gate `2 < productionMode` (l.249). `vt_uncompressedVmtr` forced to 1 when `vt_allowDevelopmentPages` = 0 (l.175). The message "Couldn't open vmtr page file". Two addresses 0x142257368 and 0x14003FDE2 with no stated role |
| tew_texture_import/docs/package_patch.md | s.4 load validation (resourceFileMagic check, compSize <= uncompSize, compSize != 0, stored < raw). s.2.3 evidence that the decl body is read after the map package is mounted (not in init, common or p1). The `.streamed` sibling is a different container (not patched). Install writes via os.replace |
| tew_map_export/docs/resource_format.md | 27-class tagfile schema count and the object-framing addresses (0x590BA0, 0x590190). Only partly in formats/tangoresource.md. Collision node count 49,948 and area count 2 |
| tew_map_export/docs/pkg_entities_format.md | Class names tngTalkAgent, tngParticleSystemEntity, randomEntitySpawn, projectileImpactEffect, npcVoice, damagePartsInfo. The check `no_entity_def = 0`. The `layersActive` key |
| tew_character_export/docs/helper_drivers.md | s.2.1 expressions block (116 event records, 7 prop records in pl0000.md6). s.3 what the `scale` pair most likely means. The `r_forearm`/`l_shin` tag and parent examples |
| history/claude_project/texture_import_checkpoint2_addendum.md | One token only: 0x141565240 (the KB has 0x141565248). Otherwise fully covered |
| history/claude_project/fileroom_review_2026-11-16.md | Viewer CLI flags (`-noellipse`, `--center=-4.5,7.1,0 --radius=12`), the fan lamp "has no light" note. Low value |

## 4. Convention check

- Missing `## Sources`: `pipelines/viewers.md`. The other 21 topic files have one.
- Unmarked superseded or corrected claims (no strikethrough, no date or commit):
  - `engine/console.md` s.6: "The earlier `<sandbox>\base\qconsole.log` was wrong." Should be `~~...~~ → ... (date, commit)`.
  - `formats/tangoresource.md`: "the 'retail build does not ship entity source / sbsp' conclusion (2026-11-11) was wrong;". Should be struck through with the date of the correction.
  - `formats/bimage.md` s.1: "The earlier note that `0x21` ... is resolved". Acceptable, but could be marked.
  - `experiments/early_investigations.md`: "Collision overlay ... superseded for the visual map" and similar. Historical log, so acceptable.
  - `formats/entitysource.md` s.4: the correction "→ rows (2026-11-11, ...)" carries the original date, not the correction date. Cannot tell when the change was made.
- Facts without an evidence tag or cite (untagged lines with numbers, excluding tables): entitysource 55, probes_envareas 49, lights 20, character_rig 11, decl_material 15, tangoresource 37, viewers 5, console 26. Samples: entitysource s.1 "0 undecoded records in all 14 packages"; probes_envareas summary "112,664 B ... 1,853 probes" (checked, correct in probe_format.md); decl_material "160 placeholder materials". Spot-checked numbers are correct, but these lines carry no tag.
- 16 bare-name references (see 1b).
- Evidence tags are used consistently in bimage.md, lights.md and texture_import.md.

## 5. History fidelity

Not done. The Projects tool is not available in this session. ToolSearch "select:Projects" returned no match, and the session notes say no project-reading tool is present. No diff was attempted. The four requested files (texture_import_checkpoint2_addendum.md, fileroom_review_2026-11-16.md, texture_import_bimage_checkpoint2.md, save_free_entities_finding.md) remain unverified against the claude.ai project. Two checks are still possible: `history/claude_project/INDEX.md` says the copies are verbatim, and the history files that cite commits or line numbers can be checked against the source (done in part above).

## Prioritised fix list

1. **lights.md s.5 (L7):** reconcile the lights_off counts. Either 208 off (110 + 98) per export_chapter.md l.271, or 215 with the 7 startOff per save_free_entities_finding.md l.69. State which run each number comes from.
2. **Hazard H1:** the root `tew_lights.py` (0.5 scale, mean radius, no lightAxis) diverges from `tew_map_export/scripts/tew_lights.py`. Add a note to lights.md and pipelines/map_export.md naming the canonical copy, and flag the root copy as stale.
3. **bimage.md s.9 and TEX-T02 (B10):** "stamp copied" is not in the cited source. Reword to "byte-identical headers" or add the evidence.
4. **bimage.md s.8 (B11):** change the [static] tag on the writer's stamp behaviour to [data] or code.
5. **engine/console.md (C7):** add the vt_setSource production gate `2 < productionMode`. At productionMode 3 it works (3 > 2). Mention it in resource_loading.md s.6 too.
6. **engine/console.md (C6):** note that 77 of the 2,654 "silently refused" rows have no flag value.
7. **Unmarked corrections:** convert "was wrong" in console.md s.6 and tangoresource.md to the ~~ → form, with date and commit. Fix the date on the entitysource.md s.4 correction.
8. **pipelines/viewers.md:** add a `## Sources` section.
9. **pipelines/texture_import.md:** add the package_patch.md s.4 load checks and the s.2.3 evidence that the decl is read after the map package mounts. Both are in the source and both support the strategy.
10. **formats/bimage.md:** add a short note on the Doom 3 BFG comparison (s.5 of the source) as a hypothesis, or record that it was deliberately dropped.
11. **map_export.md s.0 (M3):** say that the README total line reads 80,007 and that 80,034 is the row sum.
12. **Bare file references (1b):** replace with repo-relative paths.
13. **Coverage gaps (section 3):** the resource_format.md tagfile schema and object-framing addresses, the pkg_entities class names, and helper_drivers.md s.2.1 record counts are worth a short entry each.
14. **Untagged facts (section 4):** add tags to entitysource.md, probes_envareas.md, tangoresource.md and console.md, or cite the source in the same line.
15. **History fidelity (check 5):** run the four-file diff when the Projects tool is available.

## Fixes applied

Applied 2026-11-17 by the fix pass. Source checks are in the sections above. Edits are in place; no other history file was touched.

1. **Lights count (L7, VER-02).** `formats/lights.md` s.5: the 208 in `export_chapter.md` l.271 and `README.md` l.370 is the 110 zero-colour + 98 large-fill sum. `pkg_lights.py` (l.146-158) and `tew_lights.py` (l.368-370) show the 7 real startOff lights are not in that sum, so the group is 215 unless they overlap. Stated as 215, provisional; open item VER-02.
2. **Stale root `tew_lights.py` (H1, VER-01).** Diff confirmed: scale 0.5 vs 20.0, mean-radius range, no `lightAxis`. Note added to `pipelines/map_export.md` s.9; open item VER-01 (high) added.
3. **"Stamp copied" (B10).** Correction to the check above: the phrase is in source. `tew_texture_import/docs/bimage_assets.md` l.134 reads "The stamp was copied for this test", and `scripts/validate_bimage.py` l.6 says the same. Kept in `formats/bimage.md` s.9 and TEX-T02 with that citation, and the byte-identical wording now follows the source.
4. **console.md.** Added the vt_setSource gate `2 < productionMode` (console_tools_check.md, "production-gated `2 < productionMode`"). Disclosed the 77 blank-flag cvars counted as refused: `parse_con.py` l.176-177 and l.246 treat blank flags as 0; the 77 rows have that note in `cvars.csv`.
5. **Unmarked corrections.** Marked in place in `engine/console.md` s.6, `formats/tangoresource.md` s.2 and s.3, and `experiments/early_investigations.md` l.7. The console, tangoresource and early_investigations items were unmarked; the grep found no other "was wrong" phrasing in the topic files.
6. **viewers.md.** Renamed `## 9. Sources` to `## Sources`. The list already has flythrough/*, the README and the fileroom review.
7. **Coverage.** Added load-validation rules to `pipelines/texture_import.md` s.7, helper-driver record counts to `formats/character_rig.md` s.12 (with a scope note on the 4 vs 7 prop count), and a one-line Doom 3 BFG note to `formats/bimage.md` s.8 (tagged [assumption]).
8. **History fidelity: not done.** No Projects tool is available in this session (not in the deferred tool list, and the Claude_Docs tools cannot read project files). Nothing was fetched, `$HOME/hist_check` was not created, and no history file was overwritten.

Open items added: VER-01 (high), VER-02 (med).
