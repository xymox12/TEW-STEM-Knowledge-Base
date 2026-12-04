# Cold-read resolution, character exporter rebuild guide (2026-11-25)

Run: `review_00_cold_read_char_2026-11-25`. Resolver pass over the cold read of `pipelines/character_export_rebuild.md` (56 items listed; the reader's totals say 55, but its list holds 18 GUESS, not 17). Ground truth: `tew_character_export` (branch release-fixes) and the map-side readers it imports. Verdicts: 49 VALID, 4 ALREADY-ANSWERED, 3 INVALID. Every VALID item was answered from code and written into `pipelines/character_export_rebuild.md`, `pipelines/character_export.md` or `formats/character_rig.md`, except the few marked "not fillable" (no code answer: the `main` form of `--out`, requirements pins, the ninth normal slot, the dance acceptance, the GUI source, the `pl0000` slot-order re-check). Most useful finds: the sibling-order key is ascending joint id (not slot order); the exporter reads `pl0000` roles from the legacy file (the vertex-count rule lives only in `rig_hierarchy.py`, which wrote that file; `bn_*` are not all unused); the `ACTOR` class prefixes; `bimage.py` uses `(r*255+15)//31` expansion, so `bimage.md` s.11's "bit replication" line is not what the exporter does; `rig_hinges.py` is fully specified, so `hinges_stored.json` is regenerable; `--allow-untextured` is silent in the validator. Evidence tag for every new line is [code, file:function] with line numbers of the code read; nothing was run against game data.

## Item table

| id | kind | location | verdict | answer (code cite) | KB home now |
|---|---|---|---|---|---|
| P1 | BLOCKER | guide L12 `--out` form on main | VALID (partly) | Code read is release-fixes: `--out` is resolved to absolute (`export_character.py` l.325, l.1359), writes `<out>/<id>/`, and is passed to step subprocesses as `TEW_WORK` (l.510-511). The form that worked on `main` cannot be recovered (no `main` code); run the reference on release-fixes. | rebuild guide, Prerequisites (Commands bullet) |
| P2 | INPUT | guide L12 full flag list | VALID | Full argparse list written out from `main` l.1313-1349, plus the legacy-flag hand-off to `build_character_glb.py` (l.1296-1306). The repo README text itself is still not in the KB. | rebuild guide, Prerequisites (Commands bullet) |
| P3 | INPUT | guide L10 requirements.txt | VALID (not fillable) | No requirements.txt in the code folder. Third-party imports listed from the code: numpy, PIL, unicorn, pefile, bpy (Blender script only). No pins exist in any code file; use current releases and compare content. | rebuild guide, Prerequisites (Python bullet) |
| P4 | INPUT | guide L13-16 three rig inputs | VALID | Schemas documented from code: `hierarchy_stored.json` (only `joints[name].parent/.role` read, `export_character_rigged.py` l.226-228, so a comparer can synthesise it); `package_inventory.json` minimal `{packages:{pkg:{entries:[{index,name}]}}}` and the advice to skip it (put the two decls into `helper_drivers/`); `hinges_stored.json` is regenerable from the KB (13.8 algorithm). | rebuild guide, Prerequisites (rig-input bullets) |
| P5 | INPUT | guide L18 viewer assets | VALID (partly fillable) | Names the files the viewer loads (`lib/three.module.js`, `lib/addons/...`, `env/saveroom_main_{px,nx,py,ny,pz,nz}.png`; `build_viewer.py` l.76-78). Three.js r160 is public; the cubemap cannot be rebuilt from this guide. | rebuild guide, Prerequisites (Viewer assets bullet) |
| P6 | CONFLICT | guide L21 Read-first sends a builder to history/ | VALID | Marked as owner/comparer only; a KB-only builder must not read `history/` (builder brief). | rebuild guide, Read-first line |
| 0-1 | GUESS | step 0 L29 work folder | VALID | Step 0 row now says the dump path is the original tool's default; a KB-only build uses its own run folder, the reference run sets `TEW_WORK` (`config.py` l.36-40). | rebuild guide step 0 table |
| 1-1 | GUESS | step 1 no Outputs line | VALID | Outputs line added: `Package.entries/name_of/payload`, decl dict, `md6mesh_parse.parse` pair, VT decoder, bimage reader (`tango_extract.py`, `pkgscan.py` l.260-330). | rebuild guide step 1 |
| 1-2 | CONFLICT | step 1 L60 name_of shifted vs tangoresource s.8 | VALID (stale) | Code follows tangoresource s.8: `_parse_string_pool` reads count + exactly count names (`tango_extract.py` l.81-107). Shift claim struck in step 1 and in character_export.md s.17.10. | rebuild guide step 1; character_export.md s.17.10 |
| 1-3 | INPUT | step 1 Read-with lacks map steps | VALID | Read-with extended with map_export_rebuild.md steps 1-4, 6, 8. | rebuild guide step 1 |
| 2-1 | BLOCKER | step 2 / 17.3 ACTOR prefix value | VALID | `ACTOR = (idNpc, idPartner, idPlayer, idActor, idEnemy, idCorpse, idVillage, idHuman)`, `startswith`, case-sensitive (`character_table.py` l.66-67, `_records` l.368-378). Written into 17.3. | character_export.md s.17.3 |
| 2-2a | CONFLICT | step 2 L70/L72/L74 pl9000 vs 14 main packages | VALID (ambiguity) | No conflict once read right: plain `pl9000.bmd6model` is DLC-presence-only and unread; `pl9000_ng/_m/_l` are table meshes, payload-read from main packages (code logic: only main packages create mesh records, `pkgscan.py` l.260-292, l.412-421; package listing not re-measured). Wording fixed. | rebuild guide step 2; character_rig.md s.13.11 |
| 2-2b | BLOCKER | step 13 acceptance Joseph pl9000 source | VALID | Answered by 2-2a: Joseph validates on `pl9000_ng` read from a main package. | rebuild guide step 2 |
| 2-3 | INPUT | step 2 characters.json schema | VALID | Top-level and entry/mesh keys documented from `character_table.py` (`build` l.542-570, `_build_characters` l.153-300). | character_export.md s.17.2 Schemas |
| 2-4 | GUESS | step 2 assembly names vs part folder regex | VALID | Part id = first `_(\d{4})(_/$)` in the part MESH name (`part_id` l.88-90); ids sorted as strings joined with `_`; the folder only gives base and slot. | character_export.md s.17.3 |
| 3-1 | INPUT | step 3 L87 id-to-name sources | VALID (low) | Source is the `md6skin.py` docstring l.21-23, check method stated (id -> permutation -> slot -> name); no other source exists. | rebuild guide step 3 |
| 4-1 | BLOCKER | step 4 L98 sibling order key `real_ids()` | VALID | Key = `(rank, name)`; rank = index of the name in the master mesh's real joint ids sorted ASCENDING by joint id (`Skin.real_ids` l.77-78, `export_character_rigged.py` l.263-265, `char_rig.tree_order` l.115-133); non-master names 10^6, then plain name order. The rebuild's own key at index 29 is not recorded, so the fix on `pl0000` is unconfirmed (CHR-O32). | rebuild guide step 4; character_rig.md s.13.4, s.13.12 |
| 4-2 | STALE | step 4 L100 222 nodes in both glbs, s.7 not in Read-with | VALID | Reworded: historical comparison of the exporter's two reference glbs; checked only at step 9. | rebuild guide step 4 |
| 5-1 | GUESS | step 5 `C4` undefined | VALID (low) | `C4` = `C` in a 4x4, identity translation (`export_character_rigged.py` l.67-68); `B` from the 12-float IBM as top 3 rows, last row (0,0,0,1) (`char_rig.bind_globals` l.136-148). | rebuild guide step 5 |
| 6-1 | CONFLICT | step 6 L123 `bn_*` helper:unused vs 13.6 | VALID | Code/13.6 follow the seven-name list: only `bn_r_shoulder` and `bn_vestbackflap` among bn_ are unused; other `bn_*` and all `sup_*` are `deform` on pl0000. Guide sentence struck. | rebuild guide step 6 |
| 6-2 | GUESS | step 6 'legacy' two meanings | VALID | Roles: legacy = `pl0000` default composition only (`export_character_rigged.py` l.213); pl0010/pl0020 use the name rule. Textures: `LEGACY_IDS` = pl0000, pl0010, pl0020 (`prepare_export_textures.py` l.54). Stated in step 6. NOTE: the vertex-count rule is in `rig_hierarchy.py` l.447-458 (it wrote the legacy table); the exporter only reads that file. | rebuild guide step 6 |
| 6-3 | BLOCKER | step 6 acceptance pose undefined | VALID | Poses from `check_helper_rules.py` l.383-398: wrist = +90 about unit(P(hand)-P(forearm)) in the hand frame; arms raised = -90 about the hinge axis; post-multiply local; value = rotation angle of `rot(L_new).rot(L_bind)^T`. | rebuild guide step 6 |
| 6-4 | BLOCKER | step 6 per-frame animation input | ALREADY-ANSWERED | Guide step 6 (Helper drivers bullet) and step 14 say the glb carries the static bind and drivers are a viewer/retarget concern. Output line reworded to remove the per-frame item. | rebuild guide step 6 |
| 6-5 | INPUT | step 6 dance p99 1.509 | VALID (not fillable) | Needs the BVH dance clip and `retarget_bvh.py`; stated as not a build criterion. | rebuild guide step 6 |
| 6-6 | GUESS | 13.9 `P_f`, `P_pf` frames | VALID | World BIND positions/rotations of the glb nodes (columns normalised, scale dropped; `check_helper_rules.py` `apply_new` l.151-171, `rot` l.68-70). | character_rig.md s.13.9 |
| 7-1 | GUESS | step 7 L138 which coverage gate | VALID | Two-stage gate (resolver `coverage` + `prepare` conditions) written out (`material_resolver.py` l.168-204, `prepare_export_textures.py` l.335-352). | character_export.md s.17.4; guide step 7 |
| 7-2 | GUESS | step 7 L148 `s` range and percentile | VALID | `s` = `_s.png` as `L` after LANCZOS fit, /255 (0..1); `numpy.percentile` default linear; `np.round` half-even for outputs (`write_rough` l.157-170, `write_hair_maps` l.172-199). | character_export.md s.17.4 |
| 7-3 | GUESS | step 7 CG7 texel addressing | VALID | `px = int((u%1)*w)%w`, `py = int((v%1)*h)%h`, V not flipped, mask at decode mip as `L` (`analyze_coverage_usage.py` l.44-58). | character_export.md s.17.4 |
| 7-4 | INPUT | step 7 material_table / material_config schema | VALID | Schemas of the five intermediate files written from `build_texture_jobs.py`, `analyze_coverage_usage.py`, `prepare_export_textures.py`, `build_character_glb.py` `make_material`. | character_export.md s.17.4 |
| 7-5 | GUESS | step 7 `envMapIntensity` destination | VALID | Viewer-only (`character_viewer_index.html` l.108 `henv` default 0.25, l.302); not written to the glb. | guide step 7; character_export.md s.17.4 |
| 7-6 | CONFLICT | step 7 '43 files byte-identical' vs s.9a | INVALID | Different comparisons: the 43-file line is a same-machine before/after-Fix-B regression (`character_export.md` s.9 Textures row); s.9a's content rule is for cross-environment/rebuild comparison. Clarified in the guide. | rebuild guide step 7 |
| 7-7 | INPUT | step 7 ninth normal slot | VALID (not fillable) | Not derivable from code: `prepare` writes a normal for every material with a `_n.png` (l.385-390). A builder takes the nine from the reference glb's `normalTexture` slots. | rebuild guide step 7 |
| 7-8 | CONFLICT | step 7 L146 half-even vs bimage.md s.11 bit replication | VALID | Code follows the guide: 565 expansion `(r*255+15)//31` etc. (not bit replication), float32 palette, one `np.round` (`bimage.py` l.110-157). The s.11 sentence describes the map rebuild; request filed for bimage.md. | guide step 7; character_export.md s.17.4 |
| 7-9 | GUESS | step 7 atlas preference for a character | VALID (low) | Fixed list `['Losing_Grip_on_Ourselves','common']`, others rank 2, first listed wins ties (`material_resolver.py` l.49-65); not chapter-relative. | character_export.md s.17.4 |
| 7-10 | GUESS | step 7 `<safe>` defined outside Read-with | VALID (low) | s.17.2 added to step 7 Read-with; definition already at 17.2. | rebuild guide step 7 |
| 7-11 | GUESS | step 7 cornea without image | ALREADY-ANSWERED | Guide already says code-only/not exercised; code confirms (`prepare_export_textures.py` l.279-300). One sentence added at 17.4. | guide step 7; character_export.md s.17.4 |
| 8-1 | INPUT | step 8 extras values and non-legacy notes | VALID (partly answered) | Notes strings for non-legacy ids were already in s.17.11 (quoted). Added: `source_material` = material path, `textured` = bool of base/occlusion/normal/roughness, fallback material (`build_character_glb.py` l.320-378). | rebuild guide step 8 |
| 8-2 | STALE | step 8 L173 'section 17 below' figure | VALID | Pointer fixed to character_export.md s.17.8 and s.9a. | rebuild guide step 8 |
| 9-1 | CONFLICT | step 9 L189 rule found vs not re-measured on pl0000 | VALID (not fillable) | Not a contradiction: verified on seven variants, pl0000 not re-measured. Reworded; code matches the rule (`decode` l.72-92, `quantize` l.95-100). Proposed CHR-O31. | rebuild guide step 9 |
| 9-2 | CONFLICT | step 9 L191 base no node vs base skin accessor | INVALID | Code writes an IBM accessor for every source mesh's skin, then drops unused skins (`export_character_rigged.py` l.451-455, l.571-577); the accessor stays orphaned. Explained in the step. | rebuild guide step 9 |
| 9-3 | GUESS | step 9 L186 'body role' | VALID | Body role = first piece of the list of any character; head role = pl0000 record 1 or assembly slot 0; others `<file>.md6mesh_mesh` (`export_character_rigged.py` l.172-179, l.109-116). | rebuild guide step 9 |
| 10-1 | GUESS | step 10 'weighted'/'heaviest' | VALID | Sum over vertices of the cheap 2/4-bone weight; any nonzero id counts (value may be 0); roots = weighted joints whose parent is not weighted; heaviest = max summed value (`char_rig.py` l.150-188, l.192-203). | rebuild guide step 10 |
| 10-2 | GUESS | step 10 external item node layout | VALID (low) | Own node `<file>.md6mesh_attachment`, skin `{origin,target}`, 65535 on target (`export_character_rigged.py` l.444-449, l.508-513); code only. | rebuild guide step 10 |
| 10-3 | INPUT | step 10 acceptance does not test socket | VALID (low) | Socket acceptance added: vertices on `attach_00`; cp0376 on `pelvis` (`pick_attach_joint` l.210-219). Whether the game uses attach_01 stays open (CHR-O07). | rebuild guide step 10 |
| 11-1 | CONFLICT | step 11 hinges not regenerable vs 13.8 full algorithm | VALID | 13.8 follows `rig_hinges.py` fully; the file is regenerable from the stored rigged glb. Guide claim struck in step 11 and prerequisites. | rebuild guide steps 11 and Prerequisites |
| 11-2 | GUESS | 13.8 field meaning of local/moved/source | VALID (low) | Field meaning written (`rig_hinges.py` `pick` l.98-113); joint set listed. | character_rig.md s.13.8 |
| 11-3 | INPUT | step 11 Three.js and env | VALID (partly fillable) | Same as P5. | rebuild guide Prerequisites |
| 11-4 | INPUT | step 11 viewer/GUI never built | ALREADY-ANSWERED | Guide says so (step 11 Folded, step 14); no code answer exists. Added that step 15's check has no recorded test. | rebuild guide step 11 |
| 12-1 | INPUT | step 12 schemas of manifest/report/characters.json | VALID | Documented from code (`export_character.py` l.282-308, l.346-396, l.1118-1175, l.1237-1256). | character_export.md s.17.2 Schemas |
| 12-2 | INPUT | step 12 export_gui.py not in KB | VALID (not fillable) | GUI is optional and uses only the CLI: `--list --json`, `--cancel-file` (`export_gui.py` l.675, l.935). Stated. | rebuild guide step 12 |
| 12-3 | CONFLICT | step 12 exit codes vs s.2 | VALID | Code: single id 0/2/3; batch `1 if failed else (3 if cancelled else 0)` (`export_character.py` l.1207-1233, l.1450). Guide corrected. | rebuild guide step 12 |
| 12-4 | INPUT | step 12 0.1 s Kidman figure | ALREADY-ANSWERED | Guide already attributes it to the docs; check restated as 'every step cached'. | rebuild guide step 12 |
| 13-1 | CONFLICT | step 13 '4 of 12' vs s.17.14 '4/11' | INVALID | One case, two denominators: 12 glb materials, 11 'expected' (`expected_textured` excludes placeholders, eye screen, damage, legacy cornea; `validate_character_glb.py` l.232-258). Explained. | rebuild guide step 13 |
| 13-2 | GUESS | step 13 `--allow-untextured` 'warning' | VALID | Code: validator silent and exit 0 with the flag (l.368-369); the warning is the orchestrator's (`step_validate` l.1023-1033). Guide wording was wrong; struck. | rebuild guide step 13 |
| 13-3 | INPUT | step 13 'exit 1 on any error' not in 17.6 | VALID (low) | `validate_character_glb.py` l.387; stated. | rebuild guide step 13 |
| 15-1 | STALE | step 15 'steps 1 to 13' | VALID (low) | Reworded to steps 0 to 14. | rebuild guide step 15 |

## Proposed open items (rows for `registries/open_items.csv`; header `id,area,item,status,where_seen,next_step,source,priority`)

| id | area | item | status | where_seen | next_step | source | priority |
|---|---|---|---|---|---|---|---|
| CHR-O31 | rigged glb | Weight slot order rule (CHR-O24) verified on seven variants only; `pl0000` (5,991 of 48,093 mismatches in passes 3-4) not re-measured | open | rebuild guide step 9 | Rebuild `pl0000` rigged with the rule and compare slot order per vertex | cold_read_resolution_char_2026-11-25.md (9-1) | med |
| CHR-O32 | skeleton | Sibling order: rule documented (ascending joint id of the master mesh, then name) but the 2026-11-17 rebuild's index-29 difference on `pl0000` (`jaw_tip` vs `mouth_d_r_middle`) is not tied to a key; fix unconfirmed | open | rebuild guide step 4 | Second cold build of step 4 on `pl0000` and compare the full order with the exporter | cold_read_resolution_char_2026-11-25.md (4-1) | med |
| CHR-O33 | validate | `expected_textured` expects a base map on every non-legacy cornea, but `prepare_export_textures.py` writes no base when the `_d.png` is absent (factor-only cornea); the check may fail a valid export | open (code reading, untested) | `validate_character_glb.py` l.232-258 vs `prepare_export_textures.py` l.279-300 | Run `validate --material-table` on a non-legacy id with an undecoded cornea | cold_read_resolution_char_2026-11-25.md (13-1) | low |
| CHR-O34 | validate | Standalone `validate_character_glb.py --allow-untextured` prints nothing about a zero-texture glb and exits 0; the warning exists only in the orchestrator manifest | open | `validate_character_glb.py` l.368-369; `export_character.py` l.1023-1033 | Print a WARN line when the flag suppresses the error | cold_read_resolution_char_2026-11-25.md (13-2) | low |
| CHR-O35 | viewer | `rig_hinges.py` reads `rig/hierarchy.json` (l.179) and never uses it: it aborts when the file is missing (links CG14) | open | `rig_hinges.py` l.179 | Drop the read or make it optional | cold_read_resolution_char_2026-11-25.md (11-1) | low |
| CHR-O36 | viewer | A `hinges_stored.json` regenerated from the KB (13.8) has not been compared with the original | open | rebuild guide step 11 | Regenerate from a rebuilt `pl0000` rigged glb and diff the `axis/sign` per joint | cold_read_resolution_char_2026-11-25.md (11-1) | low |
| CHR-O37 | attachments | `char_rig.weighted_joints` counts a joint with summed weight 0 (2-bone vertex with `h = 0`) as weighted, so the grip root can come from a zero-weight joint | open (code reading) | `char_rig.py` l.150-160, l.192-203 | Check whether any shipped item's root changes if zero-weight joints are ignored | cold_read_resolution_char_2026-11-25.md (10-1) | low |

## Requests for other files

- `formats/bimage.md` s.11 (BC1 565 expansion bullet): the sentence "The rebuild uses bit replication; which the GPU matches is not tested here" is the map rebuild's choice. Add that the exporter (map `bimage.py` `_rgb565` l.110-112, `decode_bc1`, `decode_bc3`; used by `decode_bimage.py`) expands with `(r*255+15)//31`, `(g*255+31)//63`, `(b*255+15)//31`, computes the palette in float32 and rounds once with `np.round`; and that the character guide (step 7) follows the exporter. Mark the bit-replication sentence as superseded for exporter parity.
- `registries/open_items.csv`: append CHR-O31 to CHR-O37 above; update the row count text in README.md and STATUS.md (not edited here).
- `pipelines/map_export_rebuild.md` / `map_export.md`: no change needed for the character guide; the character guide now points at map guide steps 1-4, 6 and 8, so those steps must keep their numbers.
- `formats/tangoresource.md` s.8: nothing to change; the character guide now cites it for the fixed name pool.

## Appendix: reader report (verbatim)

# Cold read: pipelines/character_export_rebuild.md (run review_00_cold_read_char_2026-11-25)

Planning read only. No code written, nothing run against game data.
Host path note: the prompt's `<WORK_DIR>/rebuild_test\...` is mapped to `/home/claude/rebuild_test/...` on this Linux host.

## Read set

- Instructions: `prompts/review_00_cold_read.md`, `prompts/_builder_brief.md`.
- `README.md`; `pipelines/character_export_rebuild.md` (all, lines 1-350).
- Topic sections named on the guide's "Read with:" lines, read as listed:
  - `pipelines/character_export.md`: s.1, s.2, s.3, s.4, s.5, s.6, s.9a, s.13, s.17.1-17.14.
  - `formats/character_rig.md`: s.1, s.4.1, s.4.4, s.4.6, s.5, s.6, s.8, s.9, s.10, s.13.1-13.12, s.14.
  - `formats/tangoresource.md`: s.1, s.2, s.3, s.8.
  - `formats/virtual_textures.md`: s.3, s.4, s.5, s.9, s.10.
  - `formats/bimage.md`: s.1, s.2, s.3, s.7, s.11.
  - `formats/decl_material.md`: s.4 and "Character-side additions". `formats/models.md`: "Character-side additions".
  - `reference_code/README.md`.
  - `registries/open_items.csv`: CHR rows only (step 14 status lines checked; consistent for CHR-O14, O23, O25, O27, O29, O30, O09, O13).
- Map-side pointers (step 1 uses map readers): `pipelines/map_export_rebuild.md` steps 1-8 (lines 79-157).
- Links followed: none beyond the above. Not followed: `history/notes/rebuild_gaps_character.md` (named in the guide, forbidden by the brief).
- Not opened: `reference_code/character_viewer_index.html` (step 11 Read-with; large file, so viewer constants are judged only as quoted in `character_export.md` 17.9); `character_export.md` s.7, s.8, s.10, s.12; `decl_material.md` s.8a. Steps 12 and 13 may therefore miss rules that live in those sections.

Kinds: BLOCKER (fact needed and not in the text), GUESS (text allows two readings or is silent), CONFLICT (two statements disagree), STALE (struck text without replacement, wrong pointer), INPUT (input the KB says is not included).

---

## Prerequisites (lines 7-19, 21)

- **P1 BLOCKER (reference run only).** Line 12: "the exact `--out` form that worked on `main` in the 2026-11-18 runs is not in the KB." A KB-only build is not affected.
- **P2 INPUT.** Line 12: "Full flag list: repo README s.4 and `docs/character_export.md` (repo docs, not in the KB)." The step-12 and step-13 flags are only partly listed.
- **P3 INPUT.** Line 10: "The `tew_character_export` `requirements.txt` is not in the KB, so no pins are known." PNG bytes depend on the Pillow build (same line, and `character_export.md` s.9a).
- **P4 INPUT.** Lines 13-16: three rig inputs are "NOT IN THE KB AND CANNOT BE REGENERATED FROM IT". Needed by the reference run (line 14), by step 11 (line 16). A KB-only build does not need them for the glb (line 14, last sentence).
- **P5 INPUT.** Line 18: "Viewer assets (Three.js r160 `lib/`, `env/`) ... are also not in the KB."
- **P6 CONFLICT.** Line 21: "Read first: ... [history/notes/rebuild_gaps_character.md](...) (gap audit)." The brief says "Do not read: `history\`". The guide sends a builder into history.

## Step 0: module map (lines 23-51)

- **0-1 GUESS.** Line 29: "`config.py` (repo root) | 0 | paths: game root, map scripts, work folder `Command_console/dump/characters`". The brief forbids writes to and reads of `Command_console`. Line 12 mentions `TEW_WORK` as an override, but step 0 never tells the builder to set it to the run folder.

## Step 1: map-side readers (lines 53-62)

- **1-1 GUESS.** Lines 55-62 have Read with, Inputs, Uses, Rules, Name pool trap, Pitfalls and Acceptance, but no "Outputs:" line. Steps 2-13 all have one. The step does not say what the reader API must return.
- **1-2 CONFLICT.** Line 60: "`tango_extract.Package.name_of` is shifted (53,150 strings for 53,147 names)". `formats/tangoresource.md` s.8: "Result on the canonical reader, 2026-11-17: all 29 packages best shift 0". The map guide (step 2, line 92) says the pool bug is resolved in `tango_extract.py`. `character_export.md` line 382 repeats the shift claim with the same date. The builder cannot tell whether the canonical reader is shifted.
- **1-3 INPUT.** Line 58 names `build_materials.parse_decl`, `md6mesh_parse`, the VT decode and the bimage reader as map-side uses. The Read-with line (line 55) lists no map-guide step. The decl parser, md6 reader and VT steps are only in `pipelines/map_export_rebuild.md` steps 4, 6 and 8, which step 0 line 51 points to but step 1 does not.

## Step 2: discovery and file resolution (lines 64-74)

- **2-1 BLOCKER.** Line 71: "spawn counts per folder and chapter come from the entity records of the package scan" and acceptance line 74: "97 ids spawned". The rule that keeps a record (`character_export.md` 17.3, line 318) says: "its class name starts with the `ACTOR` prefix [code ...; the prefix value is in that file]." The value is not in the KB. `GLOSSARY.md` line 58 repeats the claim without the value.
- **2-2a CONFLICT.** Line 70: "only the 14 main packages are read for payloads". Line 72: "`pl9000` has no bmd6model in the main packages (DLC presence packages only; the table has `pl9000_ng`, `_m`, `_l`)". Line 74 counts "pl 64" and "1,157 meshes", which `character_rig.md` 13.11 (line 455) derives from the 14 main packages. The pl 64 count includes pl9000, which the same section (line 458) says is not in those packages.
- **2-2b BLOCKER.** Acceptance in step 13, line 239, requires "Joseph `pl9000`" to validate. No rule says where pl9000's payload is read from. `character_rig.md` 13.11 line 453 calls the extras "presence-only". The reader test of 2026-11-17 (`character_rig.md` s.16 / step 16 line 272) ran on pl9000 meshes, so a source exists that the KB does not describe.
- **2-3 INPUT.** Line 69: "Outputs: `_inventory/characters.json` (table, key-matched cache)". No field schema. `character_export.md` s.17.3 and CG16 (line 249) say "schemas ... not in the KB".
- **2-4 GUESS.** Assembly names such as `np00xx__0053_0150_0250` (section 20, line 305) use four-digit part ids. The only part-folder rule (`character_export.md` 17.3, line 324) is the regex `^(.+?)_(\d)(\d|[a-z])xx$`, which needs folders ending in `xx`. The KB never says which folder holds part `0150`.

## Step 3: mesh reader (lines 76-87)

- **3-1 INPUT.** Line 87: "[data, md6skin.py docstring and this session's read]" is the only source for the id-to-name mappings (hair 72, eyes 82 and 83, beard 81, boots 44, 45, 49, 50). Those sources are not in the KB, so the acceptance cannot be checked from the text.

## Step 4: stored skeleton (lines 89-100)

- **4-1 BLOCKER.** Line 98: "in pl0000 the order first differs at index 29 (code `jaw_tip`, rebuild `mouth_d_r_middle`)". The text gives no resolution. `character_rig.md` 13.4 line 374 sorts children by "slot hint (position of the name in the master mesh's real-id order), ties by name". 13.12 line 473 uses `real_ids()`, which is not defined anywhere in the KB. "Real-id order" can mean ascending joint id or slot order. Node index (step 9, skin joint order, "node-index order") depends on this key.
- **4-2 STALE.** Line 100: "Named nodes resolved in both glbs: 222 ... (CP5, `character_export.md` section 7)". The 222-node glbs come from steps 8-9, and `character_export.md` s.7 is not in this step's Read-with. Step 4 cannot be checked at step 4.

## Step 5: bind pose (lines 102-112)

- **5-1 GUESS (low).** Line 107 and `character_rig.md` 13.5 line 384: "`BP_n = C4 . D . B_n`". `C4` is not defined. 13.1 line 330 gives the IBM as "row-major 3x4". Completing it to 4x4 is implied, not stated.

## Step 6: helper joints and drivers (lines 114-127)

- **6-1 CONFLICT.** Line 123: "The generic name rule does not give the legacy roles for `pl0000` (`bn_*` are `helper:unused` there)." `character_rig.md` 13.6 line 399 gives the `helper:unused` list for pl0000 as seven names, two of them bn_ (`bn_r_shoulder`, `bn_vestbackflap`), and says "So `sup_*` and the other `bn_*` joints are `deform`".
- **6-2 GUESS.** "Legacy" is used for two things: the legacy table `rig/hierarchy_stored.json` (line 122, `character_rig.md` 13.6 line 399), and the legacy ids `pl0000`, `pl0010`, `pl0020` (line 137). Line 122 says the vertex-count rule is used "for `pl0000`". Line 123 says every other id uses the name rule. The step does not say whether `pl0010` (the head, a source of pl0000) or `pl0020` (coat) take the vertex-count rule.
- **6-3 BLOCKER.** Acceptance line 126: "Static wrist 90 deg gives `sup_forearm_00` 36 deg and `_01` 63 deg; arms raised 90 gives `sup_upperarm_00` 44.998 deg". The text does not give the pose that produces these numbers: which joint, which axis, which sign or side. The viewer preset (`character_rig.md` 13.8 line 422, "`wrist` 90 on `*_hand` with `dynamicAxis: forearm`") is the only hint, and the test script `check_helper_rules.py` is not in the KB.
- **6-4 BLOCKER.** Inputs line 118 ("the posed local rotations of the driver joints") and output line 119 ("per-frame helper rotations for the bake or viewer") need an animation input. Line 245 says "Animation: `.bma` / `.bmd6anim` not decoded (CHR-O03)". The bake is out of scope (line 245: "Dance (`retarget_bvh.py`) is not part of the core rebuild").
- **6-5 INPUT.** Acceptance line 126: "Dance stretch with the data rule: p99 1.509". This needs the 40 sampled dance frames (`character_rig.md` 6.5) and the out-of-scope retarget. Not reproducible from the KB.
- **6-6 GUESS.** `character_rig.md` 13.9 line 432-434: "`C = R_h^T . R_pf`" and "`axis = unit(P_f - P_pf)` in the helper frame". `P_f` and `P_pf` are not said to be world or local positions, bind or posed.

## Step 7: materials and textures (lines 128-156)

- **7-1 GUESS.** Line 138: "when the gate is true the whole material is one MASK material". `character_export.md` 17.4 line 333 gates on "`covermap` counts only with `usematerialmap`", and line 334 adds a second condition: "only if the usage step found card triangles, the decoded mask has both values below and at/above 128, and the below-128 fraction is under 0.98". The step does not say which gate is meant.
- **7-2 GUESS.** Line 148: "Roughness `clip(1 - s, 0.10, 0.96)`" and "Hair `hi` = 99.5th percentile of `_s` after the fit (min 0.02), `n = clip((s/hi)^0.7)`". `s` is not tied to a map or channel, its range (0-1 or 0-255) is not given, and the percentile method (interpolation mode) is not given. Each changes pixels that the PSNR acceptance measures.
- **7-3 GUESS.** Line 152 (CG7) gives the seven barycentric points but not the texel addressing. `character_export.md` 17.4 line 338: "any sample of `BARY` ... falls below 128 after `uv % 1` texel lookup". Floor or round, V orientation and mip are not stated.
- **7-4 INPUT.** Line 132: "Inputs: `material_table.json` (storage, alpha, coverage, placeholder cause)". Line 151: "Defaults and `material_config.json` keys: 17.4." `character_export.md` 17.4 (lines 340-348) gives values but no key list. Neither file's schema is in the KB, and step 8 reads `material_config.json` (line 162).
- **7-5 GUESS.** Line 150: "Hair render constants (CHR-B16): `envMapIntensity` 0.25". glTF has no such field, and 17.4 never mentions it. `DECISIONS.md` (2026-11-12) and the viewer option `henv` (`character_export.md` 17.7 line 363) point to the viewer. The step does not say where the value goes.
- **7-6 CONFLICT.** Line 153: "43 `textures/char` files byte-identical to the pre-fix run for Sebastian." Line 173 (step 8) and `character_export.md` s.9a say: "compare the glTF JSON ... and decoded pixels, not the file hash". Prerequisite line 10 says "Compare content".
- **7-7 INPUT.** Line 154: "the other nine are the normal slots ... the ninth slot is not named in the KB". The acceptance needs all nine normal slots by name.
- **7-8 CONFLICT.** Line 146 cites `bimage.md` s.3 for "BC1 and BC3 palettes: float, rounded once with half-to-even (`np.round`)". `bimage.md` s.11 (line 194) says "interpolated colours are rounded to nearest. ... The rebuild uses bit replication; which the GPU matches is not tested here [assumption]." s.11 is in step 7's Read-with (line 130). s.3 gives `(r*255+15)//31`, s.11 gives the same formula but "bit replication" for the rebuild.
- **7-9 GUESS (low).** Line 130 / `character_export.md` 17.4 line 330: atlas preference "`Losing_Grip_on_Ourselves`, then `common`". The map rule (`map_export_rebuild.md` step 8, "chapter atlas first, then `common`") gives a chapter atlas, and the character side has no chapter. Which atlas a character uses is not stated for the character route.
- **7-10 GUESS (low).** Outputs (line 133) use `<safe>` for file names. `safe(name)` is defined only in `character_export.md` 17.2 line 311, which is not in step 7's Read-with.
- **7-11 GUESS (low).** Line 139: "cornea without an image `[0.80, 0.88, 1.0, 0.16]` ... (code only, not exercised)". No acceptance case covers it.

## Step 8: static textured glb (lines 158-173)

- **8-1 INPUT.** Line 169: "Material extras on every material: `source_material`, `role` (...), `render_order` (0, 2, 3), `textured`, `normal_convention`". The value of `source_material` and the type of `textured` are not in the KB. `notes` for eye-occlusion materials is given for legacy ids only (`character_export.md` 17.11 line 399); the text for non-legacy ids is missing, and Kidman (`pl1000`) is in the acceptance set.
- **8-2 STALE.** Line 173: "the fresh reference is 13,896,036 B (section 17 below; `character_export.md` section 9)". Guide section 17 (lines 285-289) has no such figure; the number is at `character_export.md` 17.8 line 367.

## Step 9: skinned glb (lines 175-195)

- **9-1 CONFLICT.** Line 189 says the rule was found ("rule found"), then in the same paragraph: "Not re-measured on `pl0000` after the rule was found: the 5,991-vertex figure ... not reconciled with the rule here. Re-check on `pl0000` in the next pass." The rule is verified on seven other variants only (`character_rig.md` 13.3 line 368), not on the reference character.
- **9-2 CONFLICT.** Line 191: "skins one per part that emits a primitive; the base emits no node" and, in the same line, "the base skin's inverse binds exist in the reference as one unused MAT4 accessor". A base with no skin cannot have a base skin's accessor. (`character_rig.md` 13.12 line 477 says the same.)
- **9-3 GUESS.** Line 186: "`body_mesh` (body role), `head_mesh` (head or assembly slot 0)". "Body role" is not defined for a generic character with one mesh (for example `pl1000` or `em8400`); the KB gives `body_mesh` only for em1100 and `head_mesh` only for an assembly slot 0.

## Step 10: attachments (lines 197-206)

- **10-1 GUESS.** Line 203 cites `character_rig.md` 13.7 line 407: "the topmost weighted joint (its parent is not weighted); if several, the heaviest." "Weighted" (a threshold or a sum over vertices) and "heaviest" (which measure) are not defined.
- **10-2 GUESS (low).** Line 202: "Outputs: moved submeshes and item meshes in the same glb, skinned 100% to the socket." Line 204 merges the em8400 weapon submeshes into the body node. The node layout for an external item (cp0376) is not given.
- **10-3 INPUT (low).** Line 205: "CHR-O07 (socket conflict: ... renders not checked; `open (conflict)`, high)". The acceptance (line 206) does not test the socket, so a wrong socket would pass.

## Step 11: viewer (lines 208-218)

- **11-1 CONFLICT.** Line 214: `rig/hinges_stored.json` "is a required input that is not included in the KB and cannot be regenerated from it". `character_rig.md` 13.8 (lines 415-420) gives the hinge algorithm in full: six signed axes, TRIAL 30 degrees, targets, score. The same step says `{}` is enough for `rig/hierarchy.json`, "[assumption]", and that CG14 is not closed (line 214; `character_export.md` 17.9 line 374).
- **11-2 GUESS (low).** `character_rig.md` 13.8 line 420: "`{source, trial_deg, joints: {name: {axis, sign, local, deg, moved}}}`". The meaning of `local`, `moved` and `source` is not given.
- **11-3 INPUT.** Line 212: "Three.js r160 and the flythrough `lib/`, `env/` folders." Not in the KB (P5).
- **11-4 INPUT (low).** Line 216: "the viewer and GUI were not built in any rebuild pass ... both stay open." Step 15 line 266 ("presets move the joints as in section 11") has no test.

## Step 12: GUI and batch (lines 220-229)

- **12-1 INPUT.** Line 225: "Outputs: per-id `manifest.json`, `report.md`, `logs/`, `renders/`; batch `_all_summary.md`." Line 227: "CG16 (schemas of `characters.json`, manifest and report) is not in the KB."
- **12-2 INPUT.** Line 224: "Inputs: ... `tew_map_export/scripts/export_gui.py`." The GUI script is not in the KB.
- **12-3 CONFLICT (low).** Line 229: "exit codes 0 ok, 2 failed, 3 cancelled." `character_export.md` line 33: "0 ok, 2 failed, 3 cancelled (1 for a batch with failures)."
- **12-4 INPUT (low).** Line 229: "a second run of an up-to-date id is cached (0.1 s for Kidman in the docs)". The figure comes from a repo doc that is not in the KB.

## Step 13: validation (lines 231-239)

- **13-1 CONFLICT.** Line 238: "`validate` reported OK for a glb whose VT materials came out untextured (`main`, `--textures full`: 4 of 12 materials textured)". `character_export.md` 17.14 line 466: "the broken `main` full export reports 4/11 and names seven materials (T6)". CHR-O30 in `open_items.csv` says "4 of 12".
- **13-2 GUESS.** Line 238: "a zero-texture export passes only with `--allow-untextured`, and it is a warning, not a pass (CHR-B15)." `character_export.md` 17.6 line 359 says only "No images: error unless `--allow-untextured`". The exit status with the flag is not in the KB.
- **13-3 INPUT (low).** Line 236: "exit 1 on any error." Not in the 17.6 check list, which is the cited source.
- Acceptance line 239 depends on 2-2b (Joseph payload). Counted once, under step 2.

## Step 14: out of scope and open items (lines 241-250)

- No build rule. Status lines checked against `registries/open_items.csv` (CHR-O14, O23, O25, O27, O29, O30, O09, O13): consistent.

## Step 15: build order (lines 252-268)

- **15-1 STALE (low).** Line 254: "this guide (steps 1 to 13)". The guide has steps 0 to 14, and the checklist omits step 0 (module map and config) and step 14.

## Acceptance records (sections 16-22, table in section 20)

- Section 20 table and byte figures match `character_export.md` 17.13 and 17.8 as read. No further item.

---

## Counts

| Kind | Count |
|---|---:|
| BLOCKER | 6 |
| CONFLICT | 11 |
| GUESS | 17 |
| INPUT | 18 |
| STALE | 3 |
| Total | 55 |

BLOCKER: P1 (reference run only), 2-1, 2-2b, 4-1, 6-3, 6-4.
CONFLICT: P6, 1-2, 2-2a, 6-1, 7-6, 7-8, 9-1, 9-2, 11-1, 12-3, 13-1.
STALE: 4-2, 8-2, 15-1.

## Five items most likely to break a build

1. **4-1 (BLOCKER), line 98 and `character_rig.md` 13.4 line 374 / 13.12 line 473.** The sibling sort key (`real_ids()`, "real-id order") is undefined, and the reader test already differs at node index 29 on pl0000. Node indices, skin joint order and the 222-node check all depend on it.
2. **2-2a and 2-2b (CONFLICT and BLOCKER), lines 70, 72, 74, 239.** Pl9000 is in the id table and the acceptance, but its payload is outside the scope the guide reads. The 209 / 1,157 counts and Joseph's validation cannot both hold as written.
3. **2-1 (BLOCKER), line 71 and `character_export.md` 17.3 line 318.** The "97 spawned" rule needs the `ACTOR` prefix, whose value the KB defers to code.
4. **6-1 and 6-2 (CONFLICT and GUESS), lines 122-123 and `character_rig.md` 13.6 line 399.** "Legacy" means two things, and the `bn_*` role claim contradicts the helper:unused list. Wrong helper roles change `tew_role` on the glb nodes.
5. **7-4 (INPUT), lines 132 and 151.** `material_table.json` and `material_config.json` have no schema, and step 8 reads the latter. Together with 7-2 (the undefined `s` range and percentile in lines 148), the material handoff cannot be built to the PSNR acceptance without guessing.
