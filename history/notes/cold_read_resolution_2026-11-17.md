# Cold read resolution (2026-11-17)

Resolves the items in [cold_read_test_2026-11-17.md](cold_read_test_2026-11-17.md). That file is unchanged. Paths are KB-relative; "§" is the section of that file. Status: **closed** (answered in the file named), **partial** (answered in part, rest stated), **open** (reason given). Code paths are under `tew_map_export/scripts/` or `tew_character_export/scripts/` in `Command_console` unless stated. Code was read, not run.

## Blockers

| Item | Status | Resolution | Where |
|---|---|---|---|
| B1 JPEG-XR VT page decode | closed (by emulation) | The decoder is the game's own routine at `0x1402DD2C0`, run under Unicorn from `EvilWithin.exe`; no bitstream decoder is written. Needs the exe and `unicorn`, `pefile`. Copies in `reference_code/`. | virtual_textures.md s.9 step 4a; map guide step 8; reference_code/README.md |
| B2 lightType / startOff encodings | closed | Member walk in code order, enum32 last byte, bool u8, resptr flag. `lightType` 1 = spot is an assumption (code says "a guess"). | lights.md s.1b, s.1 rows |
| B3 HEADLESS list | closed | 13 names, given in full; present in three scripts, not two. | character_export.md s.17.5 |
| B4 viewer shader and light constants | closed | Copied `viewer/index.html` as `reference_code/character_viewer_index.html`; constants written out. | character_export.md s.17.9; reference_code/ |

## Map guesses (MG)

| Item | Status | Resolution | Where |
|---|---|---|---|
| MG1 entry table start | closed | First offset passing all record checks, scanning byte by byte. | map_export.md s.12; map guide step 1 |
| MG2 name pool c3+c4 table | closed | Pool at `24 + 2*(c3+c4)`; table skipped by offset. No second package. | map_export.md s.12; map guide step 2 |
| MG3 EXCLUDED_MODELS strings | closed | Exactly two keys (test rope, exp_liquid_00 `.lwo`); 18 excluded records. | map_export.md s.12 |
| MG4 renderModelInfo.scale | closed | Brace-matched `renderModelInfo` block, `scale` only. | map_export.md s.12 |
| MG5 MD6 /128 | partial | Code uses /128 as LMB; stated as code assumption. Calibration still open (MAPF-OI-16). | map_export.md s.12; guide step 6 |
| MG6 decl-follow branch | closed | Dead code: `_pick_entry` returns only LMB-magic entries. Guide step 7 corrected. (= K14) | map_export.md s.12; guide step 7 |
| MG7 md6def mesh line | closed | Regex `mesh\s+"..."`, basename, `.bmd6model` or `.md6mesh`. | map_export.md s.12 |
| MG8 name escape beyond ch6 | open | Two writers use different escaping (`safe_name` vs `replace`); only chapter 6 compared. | map_export.md s.12 |
| MG9 sRGB baseColor | open | Still tagged assumption; no code decision. | map_export.md s.12; decl_material s.8d |
| MG10 parked 208 or 215 | closed | 208: node count in 14 glbs; the 215 is retired. | lights.md s.5; map_export.md s.4.3 |
| MG11 falloffExp regimes | partial | Clamp [0.5, 4] is code; data counts recorded (257 in 100-2000, 115 below 0.5). Which is right: open. | lights.md s.1 row O+102, s.8 |
| MG12 large-fill threshold | closed | Two stages: 8,000 decode, 200,000 acceptance as large fill. | lights.md s.8 |
| MG13 spot vs point | partial | `lightType` decides; value 1 = spot is an assumption. | lights.md s.1b; guide step 9 |
| MG14 vegetation model field | closed | First `models` entry with an md6 base. | map_export.md s.12; guide step 10 |
| MG15 `_i` emission map | open | Coded (`emissive_tex.py` l.81); in-game check not done (MAPF-OI-11). | map_export.md s.12; guide step 11 |
| MG16 SCRIPT_INPUTS, STEP_VERSIONS | closed | `export_chapter.py` l.99-125. | map_export.md s.12; guide step 13 |
| MG17 validation checks | open | Check list inside `validate_glb.py` `validate()`, not enumerated here; cross-check value is not fixed in code. | map_export.md s.12; guide step 14 |

## Character guesses (CG)

| Item | Status | Resolution | Where |
|---|---|---|---|
| CG1 "actor class" | closed | Class name starts with the ACTOR prefix, or record names a model. | character_export.md s.17.3; GLOSSARY |
| CG2 md6def mesh-line grammar | closed | Same regex as MG7; `inherit` to depth 8. | character_export.md s.17.3; map_export.md s.12 |
| CG3 D scales rotation | closed by code | Code scales rows 0-2 (rotation too). The posed comparison is still untested. | character_rig.md s.13.5 |
| CG4 twist/swing normalisation | closed | `helper_rules.py` `twist_swing` l.243-254: sign handling written out. | character_rig.md s.13.9; guide step 6 |
| CG5 source package for pl0000.md6 / .bmn | partial | Extracted by name from the package inventory (`trace_helper_refs.py`); the package name is not in the code. | guide step 6 |
| CG6 bimage R8 / RGBA8 decode | partial | `decode_bimage.py` decodes BC1, BC2, BC3 only; R8 and RGBA8 are not decoded. | guide step 7 |
| CG7 coverage samples, hair percentile | closed | 7 barycentric points; hair uses 99.5th percentile. | guide step 7 |
| CG8 material_config.json, resize filter | partial | Written at `prepare_export_textures.py` l.434-436; resize filter not named. | guide step 7 |
| CG9 helper_role | closed | Defined in `export_character_rigged.py` l.119-127. | character_rig.md s.13.6; GLOSSARY |
| CG10 legacy hierarchy = generic path | open | The CP5 evidence is in `history/`, not checkable from the KB. | character_export_rebuild s.14 |
| CG11 3/4-bone weights | open | Still CHR-O01 (not byte-proven). | character_export_rebuild s.14 |
| CG12 socket order | partial | Order in `char_rig.py` `pick_attach_joint` l.210-219; render check still open (CHR-O07). | guide step 10 |
| CG13 Keeper grip (handle vs spiked head) | open | Code grips at the item chain root; the physical part is not decided. Kept as CHR-O07; DECISIONS and guide now say open. | DECISIONS 2026-11-16 note; guide steps 8, 10 |
| CG14 rig/hierarchy.json | closed | Loaded into `hier` and never read; a stub `{}` should satisfy it [assumption]. | character_export.md s.17.9; guide step 11 |
| CG15 TRIAL for forearm, shin, head | closed | `TRIAL` = 30 for jaw, forearm, shin, head (default); upper arm uses `deg`. | character_rig.md s.13.8 |
| CG16 manifest, report, characters.json schemas | open | Not read in this pass. | character_export_rebuild s.14 |

## Contradictions and numbers (K)

| Item | Status | Resolution | Where |
|---|---|---|---|
| K1 open items count | closed | 139 rows: 26 high, 93 med, 20 low. | STATUS.md; README |
| K2 bugs count | closed | 67 rows. | README |
| K3 lights by type | closed | 5,000 point, 742 spot, 16 directional (from glbs). | map_export.md s.4.3 |
| K4 5,758 vs 5,764 | closed | 5,764 idLight + 117 moveable - 123 dropped = 5,758. | lights.md s.5 |
| K5 parked 208 vs 215 | closed | 208. | lights.md s.5 |
| K6 large-fill 8,000 vs 200,000 | closed | Both are stages (decode and acceptance). | lights.md s.8 |
| K7 placeholders 170 vs 160 | partial | Total 160 from manifests. The cause split (sums to 170) is not re-derived: open. | map_export.md s.4.1; decl_material s.6 |
| K8 map timing total | partial | Current manifests sum to 1,489.5 s. The 1,812.5 s column is not reproduced. | map_export.md s.2 |
| K9 second transform 38 / 39 / 62 / 63 | open | Not re-counted. | entitysource.md s.4a, s.8 |
| K10 29 packages | closed | Full list of 29 in tangoresource.md s.5. | tangoresource.md s.5 |
| K11 IBM count | closed | `8t` entries; slots `>= n` are padding. | character_rig.md s.2 |
| K12 Keeper grip wording | closed as open | Guide says open; DECISIONS keeps the user's words with a note. | DECISIONS 2026-11-16; guide step 10 |
| K13 socket confirmation | closed as open | Parent arrays support attach_00 under r_hand; render check open (CHR-O07). | DECISIONS note |
| K14 decl-follow branch | closed | Dead code (= MG6). | map_export.md s.12; guide step 7 |
| K15 codec choice | closed | Guide corrected: codec from bytes per block; f21 agrees for BC1 and BC3. | guide step 8; bimage.md s.3 |
| K16 VMTR key | closed | Material name, lowercased, backslashes to slashes. | map_export.md s.12 |
| K17 cp / ch classification | open | Code treats cp and ch as characters; policy says no. CHR-O19 stays open. | map_export.md s.12 |
| K18 page-scan mip bound | closed | Filter is mip < 16; data is 0..11. | virtual_textures.md s.9 step 1 |
| K19 sandbox size | open | No code source in the KB; sizes not re-measured. | paths.md |
| K20 repo README light scale 0.5 | closed in KB | Code default is 20.0 (`tew_lights.py` l.74). The repo README still says 0.5 (repo docs are read-only here; STATUS MAPP-O19 stays open). | map_export.md s.4.3 |
| K21 helper rule count 12 vs 13 | partial | 13 = union of body table (12) and coat table (adds `sup_spine_00`), `helper_rules.py` `load_tables` l.142. Counts not re-run. | character_rig.md s.13.9 |

## Broken references and stale text (L)

| Item | Status | Resolution |
|---|---|---|
| L1 rebuild_gaps_character.md not indexed | closed | Added to README index. |
| L2 G27 and G31 | partial | G31 closed (emulator route). G27 is not in the KB; the guide says so. |
| L3 MAPR-01 not found | open | Not located in registries in this pass. |
| L4 step 5 "(step 13 check)" | closed | Text now says no such check exists in code. |
| L5 "when that guide is written" | closed | Text updated. |
| L6 models.md "section 2" for character additions | closed | Link now names the heading. |
| L7 cited repo docs not in the KB tree | open | Originals are in `$CC/tew_map_export/docs/` and `tew_character_export/docs/`, outside the KB. Not copied. |
| L8 console_session_1.md | closed | STATUS now cites `experiments/console_sessions.md`. `texture_import.md` line 147 still cites the old name (another agent's note). |
| L9 repo_docs_migration not indexed | closed | Added to README index. |
| L10 "(other agent)" wording | closed | Two places replaced. |

## Undefined terms (section 7 of the cold read)

| Term | Status | Where |
|---|---|---|
| helper_role | closed | character_rig.md s.13.6; GLOSSARY |
| TRIAL | closed | character_rig.md s.13.8; GLOSSARY |
| BARY | closed | GLOSSARY; guide step 7 |
| HEADLESS | closed | character_export.md s.17.5; GLOSSARY |
| "actor class" | closed | character_export.md s.17.3; GLOSSARY |
| "legacy" | closed | GLOSSARY |
| CP1, CP2, CP5, stage labels, Part 2/3 | closed (defined as labels) | GLOSSARY |
| "fileroom" | closed | GLOSSARY |
| SCRIPT_INPUTS, STEP_VERSIONS, file_sig | closed | GLOSSARY; map guide step 13 |
| cached() | partial | Cache rules in map guide step 13 and character guide step 12. |
| WRIST_LIMITS, GENERIC_HAIR, CONST_ROUGH | closed | GLOSSARY |
| pair, equal, h_only, nibble_swap, rigid2 | open | Falsified alternatives; not needed for a rebuild. |
| Keeper item names (sack, hammer, m_bag) | open | Tied to CHR-O07. |

## Files changed

- New: `reference_code/` (README.md, vt_extract.py, tew_page_emu.py, character_viewer_index.html), `GLOSSARY.md`, this file.
- Edited: `README.md`, `STATUS.md`, `DECISIONS.md`, `formats/virtual_textures.md`, `formats/lights.md`, `formats/tangoresource.md`, `formats/decl_material.md`, `formats/entitysource.md`, `formats/character_rig.md`, `pipelines/map_export.md`, `pipelines/map_export_rebuild.md`, `pipelines/character_export.md`, `pipelines/character_export_rebuild.md`.
- Not touched: `history/` (except this new file), `registries/`, anything under `Command_console`.
