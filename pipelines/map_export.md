# Map export pipeline (mapp)

Offline Python pipeline that turns one retail chapter package of *The Evil Within* into a glTF scene (`.glb`), PNG textures and a fly-through input. No save game is needed (package-shipped entity table, commit `fb6c0b3`, 2026-11-14). The single entry point is `scripts/export_chapter.py`; `scripts/export_gui.py` wraps it.

- Repo: `Command_console\tew_map_export` (git, ~~32 commits, 2026-11-12 to 2026-11-16~~ → ~~40 commits on `main`, 2026-11-12 to 2026-11-18, head `2bcb3fd`; git count 2026-11-24~~ → 41 commits on `main`, head `67dbea9` (`release-docs` fast-forwarded 2026-11-30; git), see s.8). Canonical scripts are in `scripts\`; the older `Command_console\*.py` copies are superseded. [data, tew_map_export/README §3a, §8.1]
- Status 2026-11-16: all 14 packages (15 chapters; `inner_recesses` serves chapters 4 and 5) exported at half-resolution textures; every glb validates with 0 errors. Totals: ~~80,034~~ ~~78,729 mesh placements~~ → 80,070 mesh placements at stage A (manifest), of which 78,729 are used in the glb (stage B; 1,341 skipped), plus 10,980 vegetation instances (sum of the 14 manifests, 2026-11-17; s.2.1, s.2.3; the old label mixed the two stages (2026-11-24, review)), ~~5,758~~ → 5,798 map lights (MAPF-OI-48, `00e0e39`; s.4.3 (2026-11-24, review)), 326 emissive materials, 160 placeholder materials left. [data, README §3a table; export_chapter.md; save_free_entities_finding.md]
- Textures use an emulated copy of the game's page decoder. It only runs on the known retail build (`EvilWithin.exe` sha256 `6310988039db58fc…`, 39,395,328 B). Other builds still export geometry, materials and glTF, with textures skipped. [data, export_chapter.md "Build check"]
- The game is never run. Only the optional live tools in `scripts/extras/` attach to it, and they are not needed for a map. [static, README §0]

## 1. Architecture

### 1.1 Data flow

Format details live in the formats folder; this section covers only how the tools chain together.

```
chapter .tangoresource
  ├─ entity table (.entitysource, signature-found)  ─► pkg_entities.py ─► entities.json
  │                                                    └► build_placements.py ─► placements.json, materials_raw.json, cache/ (LMB .bmodel, md6mesh)
  ├─ idLight + moveable lightInfo                    ─► pkg_lights.py + light_records.py ─► lights.json
  ├─ material decls (generated/decls/material)       ─► build_materials.py (+ chapter/common .vmtr) ─► materials.json
  ├─ .pages (virtual texture, emulated decoder)      ─► vt_extract.py + tew_page_emu.py ─► textures/<mat>_d/_n/_s.png
  ├─ transmap / _i / add .bimage                     ─► transmap_tex.py, emissive_tex.py, pkg_textures.py ─► <mat>_d.png, <mat>_e.png, emission.json
  └─ light probes / env areas / cubemaps (optional)  ─► light_probes.py, build_envareas.py, export_cubemaps.py
                    all of the above ─► tew_gltf_export.py (+ tew_lights.py) ─► gltf/<package>.glb ─► validate_glb.py
                                       optional: slim_glb.py ─► *_web.glb ; route_planner.py ─► route
```

Format references: [tangoresource](../formats/tangoresource.md), [entitysource](../formats/entitysource.md), [models](../formats/models.md), [decl_material](../formats/decl_material.md), [lights](../formats/lights.md), [probes_envareas](../formats/probes_envareas.md).

### 1.2 The one-command run (`export_chapter.py`)

`export_chapter.py` runs nine steps per chapter (`[n/9]` in the log). Two optional steps follow them.

| # | step | reads | writes |
|---|---|---|---|
| 1 | `entities` | package | `entities.json`, `entity_stats.json` |
| 2 | `placements` | package, entities | `placements.json`, `materials_raw.json`, `cache/` |
| 3 | `mesh_cache` | placements, cache | `cache/manifest.json` |
| 4 | `materials` | materials_raw, chapter + common VMTR | `materials.json` |
| 5 | `textures` | materials, `.pages`, exe | `textures/*.png`, `textures/manifest.jsonl` (incl. transmap) |
| 6 | `emission` | materials, package, global `.bimage` index | `textures/<mat>_e.png`, `textures/emission.json` |
| 7 | `lights` | package, entities | `lights.json`, `lights_stats.json` |
| 8 | `gltf` | placements, cache, materials, textures, emission, lights | `gltf/<package>.glb` (URI textures) |
| 9 | `validate` | glb, placements, cache | `logs/validate.log`, `validation.json` |
| opt | `flythrough` | glb, materials, textures, emission, lights | `gltf/<package>_web.glb`, `flythrough.json` (needs route inputs). Since e5d3ea8 (MAPF-OI-49) the web glb gets the same emission, KHR lights (`--light-scale`) and instancing flags as the chapter glb, via one shared helper; slim_glb.py keeps lights, extras and emissive materials. ~~Ch1/ch8 web glbs built before that have no lights or emission until rebuilt~~ → ch1/ch8 `_web.glb` rebuilt and verified 2026-11-18 (MAPF-OI-49 closed; ch1 455 lights / 30 emissive materials, ch8 291 / 15) (2026-11-24, review) |
| opt | `collision` | package | `collision/<package>_world.obj` |

[data, docs/export_chapter.md "Steps"; STEP_VERSIONS in export_chapter.py]

`logs/validate.log` is the captured stdout of `validate_glb.py` (first line `$ <command>`, then `<glb> OK <n> accessors <n> views [instanced nodes N] [emissive N] [lights N]`, one `  err <value> <max coordinate>` line per sampled placement, and last `max abs err over 20 placements <value>`); `validation.json` is `{ok: true, max_abs_err, placements: 20, log, seconds}` parsed from that last line (`export_chapter.py` `step_validate` l.1074-1098) (2026-11-25, cold-read resolver). A failed assert exits non-zero and the step fails.

Output folder per chapter: `Command_console\dump\chapters\<package>\` (with `--out DIR`: a single chapter writes into `DIR` itself, a batch into `DIR\<package>`; `export_chapter.py` l.482-483 and l.1534) with `manifest.json`, `report.md`, the intermediate JSON, `cache/`, `textures/`, `gltf/`, `logs/`, `validation.json` (optional `collision/`). [data, export_chapter.md "Output and report"]

### 1.3 Cache and failure behaviour

- Each step records inputs (size and mtime of JSON/VMTR/exe/script; package = content key `package_signature`, a sha256 over the file size, head bytes, directory header pair, directory bytes, entry-table offset and entry count (the exact list is formats/tangoresource.md s.8; the shorter wording "size plus sha256 of its header and entry table" was a summary of it, 2026-11-25, cold-read resolver, [code, `tango_extract.py` l.191-246]), so a copied install is "up to date") and outputs. A matching step is skipped. A cached re-run takes about 2 s. [data, export_chapter.md "Cache"; README §3a]
- `STEP_VERSIONS` adds a per-step version to the key (version 1 is omitted). `TOOL_VERSION` only changes the status text. [data, export_chapter.md]
- Input signature (2026-11-17, `export_chapter.py` l.144-206): a file is `{path, size, mtime_ns}` (`file_sig`); a tree is count, bytes and latest mtime; the package is `package_signature` (`formats/tangoresource.md` s.8, content-based). `SCRIPT_INPUTS` (`export_chapter.py` l.99-112; ~~l.99-113~~ → l.99-112, and ~~l.99-125~~ in the rebuild guide and s.12 was also off, 2026-11-25, cold-read resolver) lists the scripts each step hashes. `code_signature()` hashes all of them with the step versions. Output JSON is written atomically (`atomic_json`). A step's input list is its file or tree signatures plus `script_inputs(step)` (one `file_sig` per script in `SCRIPT_INPUTS[step]`, plus `{"step_version": n}` when `n > 1`, `export_chapter.py` l.172-180). An output descriptor is `{path, kind, sig}` with `kind` `file` (`sig` = `{path, size, mtime_ns}`, or null when the file is missing) or `tree` (`sig` = `{path, exists, count, bytes, latest_ns}`; the `tree_vmtr` kind counts only `.png` files and leaves out `*_e.png`) (`output_descriptors` l.575-587) (2026-11-25, cold-read resolver). **`path` is the real output path** (the exporter stores absolute paths, including the hand-off JSON under `cache/`); a builder that resolves every file descriptor against the run root records `sig: null` for `cache/entities.json` etc., so deleting or changing that intermediate file never invalidates the step. A produced output must have a non-null `sig` (2026-11-28 comparer; the builder's `cache/state.json` records null signatures for 5 of the 8 steps' JSON outputs). Step versions (`STEP_VERSIONS` l.117-128, 2026-11-25, cold-read resolver): entities 1, placements 4, materials 2, textures 4, emission 1, lights 2, gltf 5, validate 2, flythrough 2, collision 1. A step is skipped only when the stored inputs and output descriptors are equal, and the `placements` step also checks that every referenced cache file exists (`_placements_check`). [code]
- JSON hand-offs (`placements.json`, `materials_raw.json`, `materials.json`, `placement_stats.json`) are rewritten only when their content changes, so a placements re-run that changes nothing leaves materials and textures cached. [data, export_chapter.md]
- Changing only `--textures` re-runs textures, glTF and validate. Verified on chapter 8 (half, off, half: 2.4 s and 4.2 s). [data, export_chapter.md "Material quality"]
- A failing step marks the chapter failed, writes manifest and report with the log tail, and exits 2. Earlier outputs stay usable. Cancel (GUI or `--cancel-file`) stops after the current step and exits 3. [data, export_chapter.md "Failure behaviour"; export_gui.md]

### 1.4 Scripts (`tew_map_export\scripts\`)

| script | role | step |
|---|---|---|
| `export_chapter.py` | one-command driver, discovery (`CHAPTERS`), build check, cache, manifest/report, batch | all |
| `export_gui.py` | Tkinter front end, stdlib only | all |
| `pkg_entities.py` | decode the package entity table (save-free) | 1 |
| `tango_extract.py` | `.tangoresource` reader (`Package`, `name_of`, `payload`) | all |
| `validate_tango_names.py` | self-test: name-pool alignment on all 29 packages | test |
| `build_placements.py` | entities + package → placements, mesh cache, raw material list; vegetation, entitydef scale, ceiling fans | 2 |
| `lmb_parse.py`, `md6mesh_parse.py` | static mesh and animated-prop mesh parsers | 2-3 |
| `build_materials.py` | decls + `.vmtr` atlas rects → `materials.json` | 4 |
| `pkg_lights.py`, `light_records.py` | `idLight` and moveable `lightInfo` from the package | 7 |
| `tew_lights.py` | lights → `KHR_lights_punctual` (also `add_lights_to_glb.py` for existing glbs) | 8 |
| `vt_extract.py`, `tew_page_emu.py`, `pages_index.py` | page decode (emulated), `.pages` index | 5 |
| `transmap_tex.py` | glass / leak / blood `transmap` `.bimage` → base colour | 5 |
| `emissive_tex.py`, `pkg_textures.py` | additive emission maps; global `.bimage` index | 6 |
| `light_probes.py` | `LPP` probe batches → `probes.json` (not in the glTF) | opt |
| `build_envareas.py`, `envarea_records.py`, `export_cubemaps.py`, `make_three_cube.py`, `bimage.py` | env areas, cubemaps, three.js cube faces | opt |
| `tew_gltf_export.py` | instanced glb writer (materials, emission, lights, vegetation) | 8 |
| `validate_glb.py` | structural and geometric checks, `--crosscheck` | 9 |
| `slim_glb.py`, `route_planner.py` | small web glb; room-scale A* route | flythrough |
| `extract_foliage_tex.py` | foliage `transmap` → RGBA PNG (colour + cut-out mask) | viewer |
| `check_scale_lookup.py` | prints before/after entitydef-scale counts per chapter | diagnostic |
| `compare_entity_sources.py` | package route vs save route comparison | diagnostic |
| `parse_save_entities.py`, `build_lights.py`, `export_save_area_obj.py` | save fallback route (entity rows, lights, OBJ) | fallback |
| `export_map_obj.py`, `tango_world_offline.py` | Havok `world` collision → OBJ | opt |
| `inspect_map_manifest.py`, `lmb_preview.py` | manifest inspector; LMB preview | diagnostic |
| `extras/*` | live-game collision and memory-hook tools | not needed for a map |

Sources: README §1 (table), export_chapter.md, repo `scripts/` listing. [data]

Superseded copies in `Command_console\` (`build_placements.py`, `build_materials.py`, `export_map_obj.py`, `tew_gltf_export.py` and others, plus `.bak_*` files) are kept for history only. [data, README §3 "Single source of truth"]

## 2. Chapter results

**Status 2026-11-18:** full re-export of all 14 packages (manifests written 16:23-16:37 UTC; exe sha256 6310988039db...; step versions placements 4, gltf 5, textures 4, lights 2, validate 2). 14 of 14 ok, 0 failed steps, 0 warnings. Totals match s.2.3: 78,729 used, 1,341 skipped, 10,980 foliage, 5,798 glTF lights (5,033 point, 749 spot, 16 directional; 208 parked), 326 emissive, 160 placeholder. Report: <rebuild_test>/reexport_check/REPORT.md. ~~Not rebuilt: `fileroom.glb` and the ch1/ch8 `_web.glb` (MAPF-OI-38).~~ → rebuilt 2026-11-18 (`fileroom.glb` with 31 lights; ch1/ch8 `_web.glb`; MAPF-OI-38 and MAPF-OI-49 closed, open_items.csv) (2026-11-24, review).

~~Current table:~~ Superseded 2026-11-17 by s.2.3 (its "placed (mesh)" column predates the ceiling-fan rule, 3 per chapter in 12 chapters, and its total cell is the glTF-stage count). Old table: README §3a "Proven with this command", batch of 2026-11-15, after the stage-8 and fileroom fixes (README dated 2026-11-16). Run: `--all --skip-uptodate --textures half`, 10 new packages in 1,609 s, 0 failed. Mip 1 textures. [data] 2026-11-17: the 14 current `manifest.json` `seconds` sum to 1,489.5 s (some chapters cached). The chapter time column that summed to 1,812.5 s is not reproduced (K8).

| ch | package | records | placed (mesh) | unresolved / excluded | heuristic / placeholder | glTF | folder | time (s) |
|---:|---|---:|---:|---|---|---:|---:|---:|
| 1 | `an_emergency_call` | 12,243 | 9,976 (81.5%) | 0 / 7 | 72 / 14 | 87.5 MB | 1.84 GB | 22.9 |
| 2 | `remnants` | 8,138 | 5,427 (66.7%) | 0 / 0 | 53 / 24 | 47.0 MB | 1.23 GB | 152.2 |
| 3 | `claws_of_the_horde` | 5,431 | 2,619 (48.2%) | 0 / 1 | 51 / 24 | 42.5 MB | 1.18 GB | 168.4 |
| 4/5 | `inner_recesses` | 13,908 | 7,485 (53.8%) | 0 / 8 | 51 / 17 | 68.0 MB | 1.64 GB | 234.4 |
| 6 | `losing_grip_on_ourselves` | 12,479 | 6,287 (50.4%) | 0 / 0 | 51 / 14 | 77.6 MB | 1.72 GB | 22.3 |
| 7 | `the_keeper` | 8,127 | 4,101 (50.5%) | 0 / 0 | 10 / 1 | 54.4 MB | 0.96 GB | 133.1 |
| 8 | `a_planted_seed_will_grow` | 5,186 | 2,661 (51.3%) | 0 / 0 | 12 / 4 | 30.7 MB | 1.00 GB | 9.0 |
| 9 | `the_cruelest_intentions` | 21,142 | 5,027 + 10,980 foliage (75.7%) | 0 / 0 | 41 / 7 | 49.4 MB | 1.40 GB | 184.2 |
| 10 | `the_craftsmans_tools` | 8,578 | 4,627 (53.9%) | 0 / 2 | 26 / 5 | 52.0 MB | 1.10 GB | 151.6 |
| 11 | `reunion` | 11,024 | 6,025 (54.7%) | 0 / 0 | 30 / 12 | 51.1 MB | 1.13 GB | 159.8 |
| 12 | `the_ride` | 6,584 | 5,074 (77.1%) | 0 / 0 | 24 / 11 | 40.6 MB | 0.80 GB | 120.9 |
| 13 | `casualties` | 10,434 | 7,221 (69.2%) | 0 / 0 | 25 / 9 | 52.5 MB | 0.83 GB | 127.9 |
| 14 | `ulterior_motives` | 8,878 | 5,170 (58.2%) | 0 / 0 | 19 / 9 | 40.1 MB | 0.95 GB | 136.1 |
| 15 | `an_evil_within` | 13,248 | 8,334 (62.9%) | 0 / 0 | 50 / 9 | 81.1 MB | 1.47 GB | 189.7 |
| all | | 145,400 | ~~80,034~~ ~~78,729~~ → 80,070 (stage A; 78,729 used in the glb, stage B) + 10,980 foliage (2026-11-17 manifests; s.2.3) | 0 / 18 | 515 / 160 | ~774 MB | ~17.2 GB | 1,609 (new 10) |

Notes on the table:
- Every chapter validates with 0 errors. The only warning is chapter 1's "no route requested" note from an earlier `--flythrough` run. [data, README §3a]
- "Excluded" = 18 deliberate exclusions (physics test rope 12, collision-only `exp_liquid_00` 4, enemies `em1001`/`em1002` 2). Excluded records get the reason `excluded`, not `unresolved`. [data, export_chapter.md "Unresolved and excluded models"]
- Heuristic = materials with no VMTR rect (515 before transmap decoding, the same 515 after). Placeholder = used material with no `baseColorTexture`; 515 → 160 after stage 8 (transmap decode, commit `6c354dc`, then `89dfd23`). [data, export_chapter.md "Placeholder materials"]
- **Heuristic, exact (2026-11-18, E2E test A):** a used glTF material whose `extras.vmtr` is null. It includes placeholders. Chapter 9 reference: 41 = 34 textured from a transmap + 7 placeholders (4 glass with transmap, 30 non-glass with transmap, 6 non-glass and 1 glass without base colour). The rebuild gives 69 because of the MD6 decl bug (formats/decl_material.md s.10).
- The per-chapter "heuristic / placeholder" split above is the post-stage-8 state. The stage-7 column in `export_chapter.md` ("72 / 72", etc.) is the pre-transmap state. [derived]
- Chapter 9's low rate before stage 8 (23.8%) was the vegetation records (10,980 of 21,142 `tngVegetationEntity`). They are now exported as one instanced node group. [data, export_chapter.md "Outlier"]
- Chapter 1 and chapter 8 folders are larger than their glTF because they also hold a fly-through `_web.glb` (+50 to 100 s). [data, README §3a]

### 2.1 Reconciling the two result tables

`export_chapter.md` ("Validated runs", 2026-11-15) has a second table. It sums to 80,007 placements, which matches its own total. The README table above sums to 80,034 but its total line still says 80,007. The README rows are the newer values:

- The README rows add the resolver fix (`b334953`, 27 records now place: ch1 +4, ch2 +2, ch4/5 +14, ch9 +1, ch11 +4, ch13 +2) ~~and the ceiling fans (`f62a7ce`)~~ → not the ceiling fans: the README rows predate them (+3 per chapter in 12 chapters = +36, s.2.3) (2026-11-24, review). The "unresolved (paths)" column of the older table (45 records over 15 paths) is the pre-fix state. [derived, both tables; README §8 "Unresolved models"]
- ~~Total 80,007 mesh placements (README §3a total line)~~ → 80,034 from the rows (README, 2026-11-16); later ~~80,034~~ → 78,729 `placements_used` (stage B, used in the glb) summed over the 14 current manifests (2026-11-17); ~~78,729 as the mesh-placement total~~ → the stage A mesh total is 80,070 (s.2.3), because 80,034 was never a stage B figure (2026-11-24, review). Identity: 91,050 manifest placements = 78,729 used + 10,980 vegetation + 1,341 skipped (1,235 skip_material + 106 no_vertices [derived, ent2 build log G8]) [data]; glTF total 760.3 MB (export_chapter.md) → 774.5 MB (README). [derived]

### 2.2 Why conversion rates differ (2026-11-15 run)

Most skipped records are `non_render_class` (lights, sounds, triggers, targets, particles, volumes, NPCs). Chapter 9 has 15,882 such skips, of which 10,980 are vegetation. Full per-chapter reason table: `docs/export_chapter.md` "Why the conversion rates differ". [data]

### 2.3 Current per-chapter placements (2026-11-17, from the 14 manifests)

Stage A = manifest `placements` (placement filter, s.5.1). Stage B = manifest `placements_used` and `placements_skipped` (glTF `skip_material`, s.5.1, `tew_gltf_export.py`). Per row, stage A mesh = `placements` minus foliage, and used + skipped = stage A mesh. Both checks hold for all 14 chapters. The same numbers come from a fresh run of the placement code (`ent_compare/REPORT.md`, 2026-11-17). Foliage = `tngVegetationEntity` instances (chapter 9 only, not counted in `placements_used`).

| ch | package | records | placed mesh (A) | foliage (A) | used in glTF (B) | skipped by skip_material (B) | skipped before placement (A) | excluded / unresolved | ceiling fans placed |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | an_emergency_call | 12,243 | 9,976 | 0 | 9,926 | 50 | 219 | 7 / 0 | 0 |
| 2 | remnants | 8,138 | 5,430 | 0 | 5,296 | 134 | 178 | 0 / 0 | 3 |
| 3 | claws_of_the_horde | 5,431 | 2,622 | 0 | 2,551 | 71 | 259 | 1 / 0 | 3 |
| 4/5 | inner_recesses | 13,908 | 7,488 | 0 | 7,030 | 458 | 465 | 8 / 0 | 3 |
| 6 | losing_grip_on_ourselves | 12,479 | 6,290 | 0 | 6,228 | 62 | 700 | 0 / 0 | 3 |
| 7 | the_keeper | 8,127 | 4,104 | 0 | 4,070 | 34 | 200 | 0 / 0 | 3 |
| 8 | a_planted_seed_will_grow | 5,186 | 2,664 | 0 | 2,619 | 45 | 171 | 0 / 0 | 3 |
| 9 | the_cruelest_intentions | 21,142 | 5,030 | 10,980 | 4,956 | 74 | 233 | 0 / 0 | 3 |
| 10 | the_craftsmans_tools | 8,578 | 4,630 | 0 | 4,573 | 57 | 204 | 2 / 0 | 3 |
| 11 | reunion | 11,024 | 6,028 | 0 | 5,994 | 34 | 277 | 0 / 0 | 3 |
| 12 | the_ride | 6,584 | 5,074 | 0 | 5,074 | 0 | 308 | 0 / 0 | 0 |
| 13 | casualties | 10,434 | 7,224 | 0 | 7,103 | 121 | 363 | 0 / 0 | 3 |
| 14 | ulterior_motives | 8,878 | 5,173 | 0 | 5,123 | 50 | 315 | 0 / 0 | 3 |
| 15 | an_evil_within | 13,248 | 8,337 | 0 | 8,186 | 151 | 352 | 0 / 0 | 3 |
| all | 14 packages | 145,400 | 80,070 | 10,980 | 78,729 | 1,341 (1,235 skip_material + 106 no_vertices) | 4,244 | 18 / 0 | 36 |

- Totals: 91,050 stage A placements = 80,070 mesh + 10,980 foliage. Stage B: 78,729 used + 1,341 skipped (1,235 skip_material, 106 no_vertices) = 80,070. Stage A skips before placement: 4,244. Records: 145,400 = 91,050 + 50,106 non-render + 4,244 skips.
- Difference from the superseded table: +3 mesh in each of the 12 chapters that place ceiling fans (36 fans in total; none in ch1 or ch12). The superseded total 78,729 was a stage B number placed in a stage A column.
- Excluded: 18 = 16 model exclusions (s.5) + 2 `em1001`/`em1002` character records (ch10).

## 3. Export flags

Flags that exist in code (`export_chapter.py` argparse; `tew_gltf_export.py`; `tew_lights.py`). Defaults from code.

| flag | where | default | meaning |
|---|---|---|---|
| `--game DIR` | export_chapter | none | game root (the folder with `base\`, `virtualtextures\`, `EvilWithin.exe`) |
| `--list` | export_chapter | | print 14 packages, chapter numbers, titles, status; `--json FILE` writes discovery |
| `--chapter N\|package` | export_chapter | | repeatable or comma list; 4 and 5 resolve to `inner_recesses` |
| `--all` | export_chapter | | every present package in chapter order |
| `--skip-uptodate` | export_chapter | off | in a batch, skip finished chapters |
| `--out DIR` | export_chapter | `dump\chapters\<package>` | in a batch, root folder |
| `--textures off\|half\|full` | export_chapter | half | mip 1 / mip 0 / no textures |
| `--split-by-layer` | export_chapter, tew_gltf_export | off | one group node per layer; toggle states |
| `--no-instancing` | export_chapter, tew_gltf_export | off | vegetation as plain matrix nodes (ch9: 15,932 nodes, 51.8 MB vs 4,954 nodes, 47.4 MB; older run, lights excluded: 15,932 = 4,952 + 10,980 and 4,954 = 4,952 + 2 foliage nodes [derived, not checked]; a size comparison, not a node-count check (2026-11-25, cold-read resolver, second pass)) |
| `--no-lights` | export_chapter | off | skip `KHR_lights_punctual` |
| `--light-scale S` | export_chapter, tew_lights | 20 | intensity = max(lightColor) × S (cache-keyed) |
| `--screen-emissive X` | export_chapter | 0.35 | emissive factor for bink screen materials |
| `--flythrough` | export_chapter | off | also write `_web.glb` (route flags needed) |
| `--route-waypoints`, `--route-bounds`, `--route-floor-z`, `--route-res` | export_chapter | none | route inputs; defaults in route_planner are the chapter-6 fileroom |
| `--collision` | export_chapter | off | `world.dcm` → OBJ |
| `--force` | export_chapter | off | ignore cache |
| `--cancel-file PATH` | export_chapter | none | cancel marker (GUI writes `_cancel.request`) |
| `--layer SUBSTR` (repeatable), `--no-layer` | tew_gltf_export | none | layer filters |
| `--exclude-model`, `--only-model` | tew_gltf_export | none | model-name filters (e.g. `fort_sea`) |
| `--center x,y,z --radius r [--xy]` | tew_gltf_export | none | room selection (use this rather than `--layer`) |
| `--texture-mode uri\|embed` | tew_gltf_export | uri | external PNGs vs embedded |
| `--emission FILE`, `--lights FILE` | tew_gltf_export | none | add emission / lights |
| `--range-scale R` | tew_gltf_export, tew_lights | 1 | range = max(radius)/128 × R |
| `--no-light-center` | tew_gltf_export | off | place lights at entity origin, not `lightCenter` |
| `--spot-inner-frac F` | tew_gltf_export | 0.6 | inner cone = F × outer |
| `--spec-ext` | tew_gltf_export | off | also write `KHR_materials_specular` from `_s` |
| `--normal-dx` | per README §7.7 (script not checked) | off | keep DirectX normals |
| `--opaque-glass` | tew_gltf_export | off | glass alpha-blended and tinted by default |

Correction: README §4 Step 6 says `intensity = max × --light-scale 0.5`. Code default is 20 in `tew_lights.DEFAULT_LIGHT_SCALE` and in `export_chapter.py`. ~~0.5~~ → 20 (scripts, 2026-11-16). [data]

## 4. Materials, textures, emission, lights, vegetation

### 4.1 Materials and textures
- Decl keys (`diffusemap`, `bumpmap`, `specularmap`, `wrap`, `transmap`, `addprogram`) are read from `generated/decls/material/<material>.decl`; formats in `decl_material`. [data, README §4 step 4]
- VMTR rect: the material's atlas rect in the chapter or common `.vmtr` text file (61,440² atlas). A material with a rect gets `_d/_n/_s` PNGs from the page decode. [data]
- Normal maps are written in glTF (OpenGL) convention: green inverted from the DirectX source. Viewers keep `normalScale.y = -1` for glbs without TANGENT. [data, README §5]
- `_s` (red = detail, probably specular) is unconfirmed and not wired into PBR by default. [assumption, README §8 "Specular"]
- UVs are raw (u, v) with no V flip. Verified against wainscot correlation. [data, README §5]
- **Transmap** (stage 8, `6c354dc`, `89dfd23`): `transmap_tex.py` decodes `transmap`/`transmissionmap` `.bimage` to `<mat>_d.png`. Used only when the material has no VMTR rect and no `diffusemap`. Glass gets `alphaMode: BLEND` with its own alpha; blood and leak cards get `MASK` (cutoff 0.5). [data, export_chapter.md "Placeholder materials"]
- **Per-chapter placeholder causes** (before stage 8, 515 total): glass/transmap 379, decl texture missing 84, decal 34, sky/dome 18. After stage 8 (160 total): 84 decl-texture-missing, 34 decal blends, 18 sky/dome, 24 glass with no usable source (`kk_glass_1_ng` has no decl; `jf_neon_00_*` declare a diffuse map), 10 neon signs (diffusemap without VMTR rect). [data, export_chapter.md; save_free_entities_finding.md] ~~These five causes add to 170, not 160~~ (K7, 2026-11-17): the per-package `placeholder_materials` counts in the 14 current manifests sum to 160 [data]; the cause split is not re-derived (the manifests keep no cause field), so the split is [open].
- 16 all-black base colours (`shadowonly_ng`, `mo_blackroom00_ng`, `ye_black_00_ng`) are authored black. Kept on purpose. [data, export_chapter.md]
- Glass: `*glass*` names are alpha-blended and tinted unless `--opaque-glass`. `sd_glass_00_ng` has no decl or texture. [data, README §7.10]
- Heat-haze (`materials/etc/heathaze_ng`) is skipped (screen-space distortion). Decals with no readable texture (`materials/leaking/*`, `materials/splatter/*`, `*bloodshader*`) are skipped in the glb. Textured decals are exported opaque and may show as rectangles. [data, README §7.9, 7.11, §8]
- Foliage: decls use `transmap` (colour plus a `_s` green cut-out mask). `extract_foliage_tex.py` decodes one for the viewer's fern; it is not wired into the glb builder. [data, README §8, §7.17]
- 33 materials without virtual textures (mostly foliage and water) keep placeholder colours. Water was not examined. [data, README §8]

- **Exact material factors (writer `matidx` in `tew_gltf_export.py`; checked 2026-11-17 against the ch8 glb) [code, data].**
  - Base colour: a `_d.png` gives `baseColorTexture` and factor `[1,1,1,1]`. Without one, the factor is `placeholder_rgb` from `materials.json` with alpha 1, or `[0.6,0.6,0.6]` when the key is missing. ch8: 414 textured materials, 4 untextured.
  - `placeholder_rgb` is the first rule in `PLACEHOLDER_RULES` (`build_materials.py` l.41-54) whose keyword matches the tokens of `name + " " + surfacetype` (tokens split on non-letters; keywords of 3 letters or fewer must equal a token, longer ones prefix a token). Otherwise `DEFAULT_RGB` `(0.6,0.6,0.6)`. Rules in order: glass `(0.6,0.75,0.8)`; metal, iron, steel, pipe, rust `(0.45,0.42,0.40)`; wood, plank, board `(0.45,0.32,0.2)`; brick `(0.55,0.3,0.25)`; plaster, wall, concrete, stone, rock, cliff, terrain, ground, floor, tile `(0.62,0.6,0.56)`; plant, grass, leaf, foliage, ivy, bush, tree `(0.3,0.45,0.22)`; water, sea, lake `(0.2,0.35,0.45)`; blood `(0.4,0.05,0.05)`; paper, newsp, map `(0.85,0.82,0.72)`; fabric, cloth, curtain `(0.5,0.45,0.4)`.
  - Every material: metallic 0, roughness 0.9, doubleSided true, unless a rule below changes it.
  - Glass (name contains `glass` and not `frame`, unless `--opaque-glass`): untextured tint `[0.78,0.86,0.9]` with alpha 0.22; textured tint `[1,1,1]` with alpha 0.45; roughness 0.05; metallic 0; `alphaMode` BLEND; `extras.transparent`. Glass with a transmap and a base texture: BLEND, factor `[1,1,1,1]`, roughness 0.05 — **this override applies only when `extras.transmap` is set and a base texture exists** (`tew_gltf_export.py` l.403-411), so a VT-textured pane such as `kt_glassdirt_00_ng` keeps the textured-glass factor `[1,1,1,0.45]`; a 2026-11-27b rebuild wrote `[1,1,1,1]` on all 3 ch9 glassdirt materials [code + data, ch9 reference glb]. A glass material can also be a placeholder (no readable texture): the glb still takes the **glass tint** `[0.78,0.86,0.9,0.22]` while `materials.json` keeps `placeholder_rgb [0.6,0.75,0.8]` (`kk_glass_1_ng`, 2026-11-27 comparer; [data, fresh ch9 reference; decl_material.md s.8c]).
  - Non-glass with a transmap (no VMTR rect) and a base texture: `alphaMode` MASK, `alphaCutoff` 0.5, `extras.alpha`.
  - Emission (`emission.json`): `emissiveFactor` is the decl colour clamped to [0,1]; `emissiveTexture` comes from `_e.png`, or from the base texture when `reuse_base_texture` is set. Strength above 1 adds `KHR_materials_emissive_strength`. `extras.emission` keeps the raw values; its nine keys are in formats/decl_material.md s.8e.
  - Material extras come from `materials.json`: `diffusemap`, `specularmap`, `bumpmap`, `wrap`, `vmtr`, `has_decl`, and `transmap` when there is no `vmtr`. The runtime keys above are added on top. Exact key rules, `wrap`, `transparent` strings and the `emission` shape: formats/decl_material.md s.8e (2026-11-18).
  - ch8 totals (rebuild check): 414 textured, 4 glass with roughness 0.05, 11 non-OPAQUE (7 MASK, 4 BLEND), 15 emissive, 1 `KHR_materials_emissive_strength`.

### 4.2 Emission (stage 8b, `287e024`)
TEW decls have no `emissive*` key. Emission is an additive pass, so `emission` writes `<mat>_e.png` and the glTF gets `emissiveTexture` and `emissiveFactor`. [data, export_chapter.md "Emissive materials"]

| source | rule | count |
|---|---|---:|
| `addprogram basicadd` | texture is `transmap` (`*_add`, standalone `.bimage`) | 295 |
| `materialmap *_i_ng` on light/sign names | the `_i` `.bimage` | 23 |
| `blendprogram lppbinkpassblend*` (video screens) | diffuse × 0.35 (`--screen-emissive`) | 8 |

Total 326 emissive materials. Not emission: `environmentadd` (reflection/lamp glass), `basicfilter` (multiplicative), `lppsky` and probe areas. Two textures are absent from the install (`or_searchlight_00_i_ng`, `sd_light_06_add_ng`); those materials stay non-emissive and are listed in `emission.json` under `stats.missing_texture` only (no `materials` entry), so they are outside the 326 (`emissive_tex.py` l.171-173 and l.188, 2026-11-25, cold-read resolver). [data]

Emissive factor = decl colour; values above 1 use `KHR_materials_emissive_strength`. Raw values stay in `material.extras.emission`. [data]

Code details (2026-11-17, `emissive_tex.py`):
- `classify` (l.66-82) order: **`"probearea" in` the lowercase material name** or `textures/common/` prefix (skip) - the test is the exact substring `probearea`, not any `probe`; `lppsky` stage or `/sky/` (skip); `basicadd` (source `add`, texture from `transmap` or `transmissionmap`); `lppbinkpassblend*` (screen); `materialmap` ending `_i` or `_i_ng` on a name that matches `EMISSIVE_NAME` (`bulb|lamp|neon|light_|_light|sconce|chandelier|hanglight|lantern|sign|billboard|warninglight|searchlight|torch|shopsign|glow`, l.42-44) and not under `characters/` (source `i-map`); ~~on a name~~ → the name tested is the **lowercase material name** (`n = name.lower()`), not the `materialmap` path (`emissive_tex.py` l.72, l.82; 2026-11-27 comparer); `basicfilter` and `environmentadd` are not emission.
- The texture is found through the **global** `.bimage` index (`pkg_textures.py`, cache `dump/textures/_index/global_bimages.json`). The chapter's own package is preferred, then the first package in name order. Candidates are the exact `generated/textures/<name>.bimage`, then the `_ng` pair **in both directions** (strip `_ng` when the name ends in it, otherwise append `_ng`; `_candidates` l.81-90), then any entry whose basename is `<base>.bimage` or `<base>_ng.bimage` in sorted key order (l.106-112). The same pair rule is in `transmap_tex.find_entry` l.35-39 (2026-11-28 builder GUESS: both directions matched; the KB gave no direction). About 1 in 5 emissive textures comes from another package (`emission.json` `borrowed`). The index is rebuilt when any `base/*.tangoresource` size or mtime changes.
- Decode with `transmap_tex.decode` (same mip rule as section 4.1), keep RGB only, reject an all-zero texture. `factor = decl colour RGB`; `strength = max(factor)` when above 1, and the factor is divided by it (`emissive_tex.py` l.191-194).
- `classify` reads **two** decl program keys: `stageprogram` (l.69) for the `lppsky` and `environmentadd` skips, and `blendprogram` (l.70) for the screen test (l.79). The screen marker `lppbinkpassblend*` is in **`blendprogram`**, not `stageprogram`: ~~only `stageprogram` is read~~ → both are read, with the screen test on `blendprogram` (2026-11-27 comparer; [code, `emissive_tex.py` l.69-70, l.79; data, ch9 `materials/video/binkvideo_blend` has `blendprogram lppbinkpassblend`]). [code]
- Screens (`lppbinkpassblend*` in `blendprogram`): no texture written; `factor = [screen_factor]*3` (0.35), `reuse_base_texture: true`, so the glb uses the diffuse texture. [code]

### 4.3 Lights (stage 8b, `287e024`; placement `a785cd1`; falloff `d16fb27`)
- Source: package `idLight` (5,764) and `idProp_MoveableLight` (117, from entitydef `lightInfo`, parented to the prop node). Skipped: `idLightProbeArea` (457, used by probes; the rows are still sliced and decoded as stubs, then dropped, formats/lights.md s.8 package decode), `idLightning` (17; sliced as slice delimiters, never decoded), `idTarget_LightParamChanger` (288), `idTarget_LightControl` (1). [data, export_chapter.md "Map lights"]
- Conversion: colour = rgb / max; intensity = max(lightColor) × 20; range = max(lightRadius) / 128; spot outer = atan2(max(‖right‖,‖up‖), ‖target‖) with Euclidean norms (2026-11-18, E2E test A; see formats/lights.md s.9) clamped to 2–80°; inner = outer − penumbraAngle when penumbraAngle > 0, else outer × 0.6 (`tew_lights.py` l.41-42, 200, 272). [code]
- Placement at `lightCenter`, not the entity origin (`a785cd1`). Example: `fileroom_vr00_light_point_8` moves from y 2.10 (above the ceiling) to y 0.73. [data]
- Decay: `falloffExp` clamped to 0.5–4 and stored in `extras.decay`; three.js `decay` is set from it in the viewers. [data, export_chapter.md]
- Parked off (`lights_off`): 110 zero-colour, 98 large fill (raw radius over 8,000 render units, 69–933 m). Viewers never enable them. [data]
- Invalid (dropped): ~~123 (96 radius implausible, 12 colour implausible, 15 colour unreadable)~~ → 83 (71 radius implausible, 12 colour implausible) after MAPF-OI-48 (`00e0e39`, 2026-11-18; the 25 radius and 15 colour floats the `_dmg` filter had nulled are decoded again) (2026-11-24, review). [data]
- Totals: ~~5,758 added~~ → 5,798 added (5,033 point, 749 spot, 16 directional) after MAPF-OI-48 (2026-11-18, commit 00e0e39; pre-fix 5,758 = 5,000 point, 742 spot, 16 directional, counted from the 14 chapter glbs, 2026-11-17). The lights step is version 2; re-exported 2026-11-18 (glb light nodes 5,798). 208 parked off (203 point, 5 spot). [data, README §8.1 and export_chapter.md]
- Save-free decode matches the save decode on 167 of 203 chapter-6 records. The other 36 differ only where save bytes are damaged. [data, export_chapter.md]
- Per-chapter lights exported (off) in `save_free_entities_finding.md`: ch1 455 (6), ch2 161 (21), ch3 225 (10), ch4/5 656 (8), ch6 326 (11), ch7 705 (11), ch8 288 (8), ch9 475 (10), ch10 567 (10), ch11 462 (56), ch12 132 (0), ch13 378 (12), ch14 550 (33), ch15 378 (12). ~~Sum 5,758 and 208 off, consistent with the totals.~~ → these are the pre-MAPF-OI-48 counts (sum 5,758); after `00e0e39` the total is 5,798 and ch9 is 482 (STATUS ch9 pass 3). ~~The other post-fix per-chapter counts are not tabulated in the KB (2026-11-24, review).~~ → post-fix counts, chapter → package → exported (parked off) (2026-11-27, comparer) [data, reused 14-chapter `--textures off` reference at head `67dbea9`; `<rebuild_test>\map_04_lights_2026-11-27\comparer\report.json` `counts.rows`]:

| ch | package | exported (off) | skipped (radius / colour) |
|---:|---|---:|---:|
| 1 | `an_emergency_call` | 455 (6) | 0 (0 / 0) |
| 2 | `remnants` | 162 (21) | 2 (2 / 0) |
| 3 | `claws_of_the_horde` | 228 (10) | 10 (10 / 0) |
| 4/5 | `inner_recesses` | 660 (8) | 34 (34 / 0) |
| 6 | `losing_grip_on_ourselves` | 328 (11) | 0 (0 / 0) |
| 7 | `the_keeper` | 709 (11) | 4 (4 / 0) |
| 8 | `a_planted_seed_will_grow` | 291 (8) | 0 (0 / 0) |
| 9 | `the_cruelest_intentions` | 482 (10) | 17 (5 / 12) |
| 10 | `the_craftsmans_tools` | 571 (10) | 1 (1 / 0) |
| 11 | `reunion` | 464 (56) | 0 (0 / 0) |
| 12 | `the_ride` | 133 (0) | 0 (0 / 0) |
| 13 | `casualties` | 381 (12) | 4 (4 / 0) |
| 14 | `ulterior_motives` | 552 (33) | 2 (2 / 0) |
| 15 | `an_evil_within` | 382 (12) | 9 (9 / 0) |

Sum 5,798 exported and 208 off; the +40 over the pre-fix table is the `_dmg` false positives (MAPF-OI-48). **Negative result (2026-11-27b builder BLOCKER):** a KB-only build using the coded lightType rule split the 14 packages 5,032 point / 750 spot / 16 directional against this reference's 5,033 / 749 / 16 — one light's type byte was read differently; chapter 9 itself was exact (482 = 413 / 66 / 3). The offending row was not identified, so no rule change is made; treat it as an unexplained builder-side decode difference. [data, `<rebuild_test>\map_06_full_exporter_2026-11-27b\acceptance.json`] ~~The per-package skip counts are 0/2/10/34/0/4/0/17/1/0/0/4/2/9 in the chapter order above.~~ → they are now in the labelled `skipped` column above (83 total = 71 radius + 12 colour); the bare unlabelled sequence could be misaligned against the chapter rows (2026-11-27b comparer; CONFLICT closed) [data, reused reference at head `67dbea9`; `<rebuild_test>\map_04_lights_2026-11-27b\comparer\report.json` `counts.rows`].
- Known: the glTF range is a sphere, so the true light volume is an ellipsoid. The viewers measure it; Blender sees the sphere. [data, README §8]

### 4.4 Light probes, env areas, cubemaps (not used in the glb)
- `light_probes.py`: LPP v4 batches → `probes.json`. Chapter 6: 23 batches, 1,853 probes. Probe labels corrected (16 labels, `6c354dc`). Probes are not written into the glTF (no SH extension). [data, README §4c, §10]
- Only six chapters ship an LPP file, and no batch covers the saveroom. The fileroom uses hemisphere ambient. [data, README §4c]
- Env cubemap: `env/ng_env_maps/saveroom/saveroom_main` is used as IBL for the fileroom. The choice is inferred (about 65%). [assumption, README §4d]

### 4.5 Vegetation and entitydef scale (`5068410`, `f62a7ce`)
- `tngVegetationEntity` (10,980 records, chapter 9 only): model `bg/bg0516.md6` (sunflower, 276 vertices, 237 triangles), inline transforms, def scale 1.8. Written as one `EXT_mesh_gpu_instancing` group under a `foliage` node, unskinned (POSITION, NORMAL, TEXCOORD_0 only). [data, export_chapter.md "Vegetation"]
  Writer (2026-11-17, `tew_gltf_export.py` l.499-555): instances are grouped per **`lmb` field** of the placement, which is the cache file name (`os.path.basename(path)` at `build_placements.py` l.291 (vegetation) and l.383 (mesh); for the md6 sunflower that is `bg0516.md6mesh`, `<entry basename without extension>.md6mesh`) (2026-11-25, cold-read resolver). Per instance, `M = YUP @ [axisᵀ | origin/128]`, `R = M[:3,:3]`, scale = column norms of `R`, rotation = quaternion of `R / scale`. An instance whose normalised `R` is not orthonormal (sheared) is written as an ordinary matrix node instead; ~~that is decided per instance~~ → it is decided per group: the test is `np.allclose(Rn @ Rn.T, I, atol=1e-3)` (numpy's default `rtol` 1e-5 also applies) and the first failing instance sends **every** instance of that `lmb` group to ordinary matrix nodes (`tew_gltf_export.py` l.512-545, `sheared = True; break` at l.521; 2026-11-25, cold-read resolver). Ch9 has none. The group is one node with `TRANSLATION` (VEC3), `ROTATION` (VEC4, xyzw) and `SCALE` (VEC3) accessors, under a `foliage` parent with `extras.instances`. The instance `TRANSLATION` is `M[:3,3]` of the already YUP-mapped matrix (the YUP-mapped `origin/128`); **do not apply YUP a second time** (2026-11-28 builder GUESS; all 10,980 instances matched). The entitydef scale is already in the axis, so it is not applied again. [code] **The four quaternion floats are in glTF order `[x,y,z,w]`, not `[w,x,y,z]`**: a 2026-11-27b rebuild cyclically shifted every instance's components (e.g. reference `[-0.508672,-0.487449,-0.484975,0.518118]` → rebuild `[0.518118,-0.508672,-0.487449,-0.484975]`), giving dR 1.346 over 10,980 instances while translations and scales stayed exact [data, `<rebuild_test>\map_06_full_exporter_2026-11-27b\comparer\report.json`].
- **Vegetation node names and extras (2026-11-18, E2E test pass 3; `tew_gltf_export.py` l.536-555, l.589-591).** Each instanced group is a node named `"foliage:" + <lmb>` (ch9: `foliage:bg0516.md6mesh`) with extras `{group: "vegetation", instances: n, model: <the chosen model string from the record's `models` list, not read from the decl>, class: <record class>}` (ch9: `bg/bg0516.md6`, `tngVegetationEntity`). The parent is named `foliage` with extras `{group: "vegetation", instances: n_total, extension: "EXT_mesh_gpu_instancing"}`. The top-level `extras.foliage` is `{instances, groups, extension}`. Node order and root-extras gate (2026-11-25, map_03 rebuild comparison; code `tew_gltf_export.py` l.495-558): the instancing stage runs **after** all placement mesh nodes; groups are built in ascending `lmb` order (plain string sort of the cache file name); the `foliage` parent node is appended after all group nodes; a sheared group's fallback matrix nodes are written in the vegetation stage, in placement order; top-level `extras.foliage` exists only when instanced nodes exist (a chapter without vegetation has none). Before this line the KB gave only the parent name `foliage` (E-OI-8, open). Pass 3 (2026-11-18) reference check: the rebuild named the instance node `foliage_instances_bg0516.bmd6model` with extras `{count}`, and the parent `foliage` with `{group: "foliage"}`. This is the only node name that differs in ch9.
- Entitydef scale is baked into the axis for every placement. Only `renderModelInfo.scale` is read. The physics `inertiaScale` was matched by mistake (`f62a7ce`) and gave IV stands 2× and haystacks 5× (both are now 1×). Genuine scales: sunflowers 1.8×, sky domes 10×, pickup notes 2×, upgrade items 0.7–1.5×, trap parts 1.25×, bus cars 2×, break cars 1.2×, some key items 0.5×. [data, export_chapter.md; fileroom_review_2026-11-16.md §1]
- Ceiling fans: `tngFuncKeyframed` records whose name or model matches `ceilingfan` are placed (3 per chapter in 12 chapters; none in ch1 or ch12). Motion is not decoded; the viewer spins them at about 70 rpm. [data, export_chapter.md; fileroom_review §2]

## 5. Exclusions and placeholders

Map export drops, on purpose:
- Characters and NPCs (`pl`, `em`, `np`, `cp`, `am`, `ch` prefixes, and `_l1/_l2/_l3.md6`, matched by basename). Characters belong to the character pipeline, `tew_character_export`. [data, save_free_entities_finding.md; README §8]
- Non-render classes: `idInfo`, `idLight` (handled in the light step), `idSound`, triggers, targets, particles, volumes, NPCs. [data, export_chapter.md "Diagnostics"]
- `sroomitm` and `common` props, faveroom variants. [data]
- Shadow, `col_*` and clip models: not placed as meshes. Rule (2026-11-17): an LWO candidate must pass `is_visual_model` (name contains `clip`, `collisionmodel`, `col_`, `occluder`, `playerclip`, `cameraclip`, `monsterclip`, `vehicleclip` or `shadow`, case-insensitive). A record whose only models fail this is skipped as "non-visual model only" (1,462 records). ~~`*_shadow`, `col_*`, clip models~~ → the rebuild test (2026-11-17) placed 1,464 of these; see s.5.1. [code `build_placements.py`, `export_save_area_obj.py` `is_visual_model`]
- The 18 model exclusions above. Also heat-haze and untextured decal overlays. [data]
- `bg/test_phys_rope.md6` (test asset), `exp_liquid_00.lwo` (collision proxy only, no visual mesh). [data, export_chapter.md]
- Clip, shadow and occluder models; `.dcm` (Havok collision is never used as a visual). [data, README §4 step 2]

Filter rules as coded (2026-11-17, `build_placements.py`): a class is kept when it starts with one of `idStaticEntity, idInstanceEntity, idProp, idStatic, idMoveable, idDoor, idGimmick, idDamageable, idFunc, idTrap, idLadder, idVillage` and does not start with `idNpc, idPartner, idPlayer, idTarget, idInfo, idTrigger, idEnvArea, idReferenceMap, idLight, idVolume, TargetSpawn` (`KEEP_CLASS` l.52-53, exclusion tuple next to it). `tngFuncKeyframed` is kept only when its name or a model matches `ceilingfan` (l.59-60). `tngVegetationEntity` is handled as the instanced branch (starts l.254), which skips the name, layer and class checks. Names starting with `common_game_prop, sroomitm, game_prop, item_, archive_` and any name, layer or model containing `faveroom` are dropped (l.77, 307-314). `EXCLUDED_MODELS` (l.69-74) is checked before resolution. Duplicates: same LMB basename, origin rounded to 0.1 render units, and axis rounded to 0.001 (pre-scale axis), l.373-374. The scale is baked into the axis per row: `axis[i] *= scale[i // 3]` (`bake_scale` l.236). Placement reasons are split in `placement_stats.json`: `placed`, `non_render_class`, `no_model`, `unresolved_model`, `duplicate` (same mesh, position and rotation), `other`, plus `excluded_models`. [data, export_chapter.md "Diagnostics"]

Placeholders (materials used with no base-colour texture; the exporter writes `placeholder_rgb`): 160 after stage 8, listed in section 4.1. [data]

### 5.1 Complete placement filter and skip accounting (stage A and stage B, 2026-11-17)

Source: `build_placements.py` `main()` (record loop, rules in this order), `export_save_area_obj.py` (`is_visual_model`, `model_rank`, `resolve_entry`, `extract_md6`), `tew_gltf_export.py` (`skip_material`). Counts are from the 14 packages (145,400 records) and reproduce the manifests. Record-level check: `ent_compare/REPORT.md`. **Negative result (2026-11-27b builder BLOCKER):** a KB-only build using the duplicate key exactly as written (s.5, l.373-374) still placed 7,486 mesh in `inner_recesses` against the reference's 7,488 (two extra `duplicate` skips), so total stage A mesh was 80,068 against 80,070 and stage B used 78,727 against 78,729. Every other chapter and all chapter-9 counts matched, and the rule that distinguishes those two rows was not derived; treat them as unexplained builder-side model-choice records, not a KB rule change. [data, `<rebuild_test>\map_06_full_exporter_2026-11-27b\acceptance.json`]

Stage A, per record, in order:
1. **Foliage branch.** Class starts with `tngVegetationEntity`. Model = first model whose md6 base resolves. No class, name, layer or model-exclusion checks. Duplicate test applies (same key as step 9; 0 duplicates). Result: 10,980 placed (chapter 9), 0 unresolved.
2. **Class.** `tngFuncKeyframed` passes only when its name or a model contains `ceilingfan` (36 placed). Any other record passes only if its class starts with one of `idStaticEntity, idInstanceEntity, idProp, idStatic, idMoveable, idDoor, idGimmick, idDamageable, idFunc, idTrap, idLadder, idVillage` and does not start with `idNpc, idPartner, idPlayer, idTarget, idInfo, idTrigger, idEnvArea, idReferenceMap, idLight, idVolume, TargetSpawn`. Fails: `non_render_class` = 50,106.
3. **Name.** Lowercase name starts with `common_game_prop, sroomitm, game_prop, item_, archive_`, or contains `faveroom`. Fails: `other` (drop name) = 1,822 (the reference reports them under the first token `common`).
4. **Layer.** Any layer contains `faveroom`. Fails: `other`. Count = 0. Models are not checked for faveroom.
5. **Excluded models.** Any model equal (lowercase) to `bg/test_phys_rope.md6` or `models/zwei/characters/exp_liquid/exp_liquid_00.lwo`. Fails: `excluded` = 16.
6. **LWO candidates.** Models containing `.lwo` that pass `is_visual_model`, stable-sorted by `model_rank` (`_shadow` 9, `_l3` 3, `_l2` 2, `_l1` 1, otherwise 0). The first that resolves to an LMB entry is the mesh (resolver: entitysource.md s.6, s.6a).
7. **md6 candidates** (only if step 6 fails). Models with a `.md6` base that does not match `^(pl|em|np|cp|am|ch)\d` and does not end `_l1.md6`, `_l2.md6`, `_l3.md6`. The first that resolves is the mesh.
8. **Failure buckets** (only if steps 6 and 7 fail). No model = `no_model` = 143. Only non-visual models (no passing LWO and no md6-family string) = `other` "non-visual model only" = 1,462. Otherwise the first visual model is excluded or every visual model is a character md6 (`em1001`, `em1002`, chapter 10) = `excluded` (2 characters); anything else = `unresolved_model` = 0.
9. **Duplicate.** Key = (resolved mesh basename, lowercase; origin rounded to 0.1; pre-scale axis rounded to 0.001). Second and later records with the same key = `duplicate` = 799. Foliage shares this key set.
10. **Placed.** Axis baked per row: `axis[i] *= scale[i // 3]`, scale from `renderModelInfo` of the entityDef (s.4b). Stage A placed = 80,070 mesh + 10,980 foliage = 91,050.

Stage A totals: 91,050 + 50,106 + 1,822 + 1,462 + 18 + 143 + 799 = 145,400. The 18 `excluded` = 16 model exclusions + 2 characters.

Stage B (glTF export, not a placement rule): `skip_material(name)` on each submesh material name is true when the name starts with `textures/common/`, contains `clip`, `occluder` or `heathaze`, starts with `materials/leaking/` or `materials/splatter/`, or contains `bloodshader`. The test runs on the **lowercased** name (`n = name.lower()`, so it is case-insensitive; `skip_material` l.88-96; 2026-11-25, map_03 rebuild comparison — the KB had not stated the case rule, a rebuild implemented it case-sensitively and found no observable difference in ch8/ch9). **Which field is tested (2026-11-25, rebuild test):** for an LMB submesh it is the submesh `name` (a material path); for an MD6 submesh it is the submesh `material` field (a material path) — an MD6 `name` is an LWO surface name with no decl and is never tested ([code, `tew_gltf_export.py` `build_mesh` l.137-153; `formats/models.md` s.5]; E-OI-1). Submeshes are dropped in this order: `skip_material`, empty `verts`, a non-finite vertex (counter `nonfinite_sub`), then no triangles ([code, `tew_gltf_export.py` l.152-161]). A mesh placement is skipped when no submesh survives; the manifests expose only the placement-level `placements_used`/`placements_skipped` totals, not a per-reason split (2026-11-25, rebuild test). Verified on all 14 packages: 1,341 skipped, 78,729 used (manifests `placements_skipped`, `placements_used`). Foliage is not in this count. The 1,341 split by label: `skip_material` 1,235 (every submesh skipped by name) and `no_vertices` 106 (no submesh has vertices, or there are none) [derived; ent2 build log G8, 2026-11-17]. The earlier label "skip_material" for all 1,341 is ~~incorrect~~ → corrected in this line (2026-11-17).

Independent stage-B split check (2026-11-25, map_02 rebuild comparison): applying the unmodified `lmb_parse`/`md6mesh_parse` and `tew_gltf_export.skip_material` plus the submesh drops to every non-foliage placement in the reference cache files gives 78,729 used and 1,341 skipped = 1,235 `skip_material` + 106 empty `verts` on all 14 chapters, per chapter equal to the builder and the manifests. Zero placements are skipped solely for a non-finite vertex, no triangles or an unparseable mesh file, so for these chapters the 106 really are empty-vertex placements and the prompt's "not in KB" question about non-finite vertices has no effect. The code still counts non-finite submeshes in a separate `nonfinite_sub` counter ([code, `tew_gltf_export.py` `build_mesh` l.124-161]; data, `reference/stage_b_check.json`).

Reference `placements.json` row schema (2026-11-25, rebuild test): each row of the top-level `placements` list carries `name`, `class`, `layers`, `model` (the model string as stored), `lmb` (the chosen mesh's `cache_name`, s.6), `origin_render`, `axis` (scale already baked in) and `lmb_resource` (the resolved package resource path, null for md6); the file also has `source`, `map`, `pkg`, `entities`, `scale_render_to_local` (128) and `axis_mode` (`rows`). The builder's extra row fields (`scale`, `cache_name`, `resource`, `entity_def`, `offset`, `kind`, `stage_b_used`/`stage_b_reason`, `spawn_*`) come from the rebuild prompt, not the exporter. [code, `build_placements.py` l.382-385, 427-436; data, reference `placements.json`]

Comparison with the KB and the rebuild (2026-11-17): the rebuild test placed 81,535 mesh. It lacks steps 6 (`is_visual_model`) and step 6's `model_rank` order, and it does not run stage B. Its extra 1,465 are the non-visual group plus 7 shadow proxies; the 1,389 model choices differ on matched records. Details: `ent_compare/REPORT.md`.

## 6. Known limits

- ~~**Open bug: LMB cache keyed by basename (MAPF-OI-41).**~~ fixed in ab6c20a (2026-11-17); verified in the 2026-11-18 re-export of all 14 chapters. Pre-fix description (historical; superseded by the fix note at the end of this item): `extract_lmb` writes `cache/<basename>` and `tew_gltf_export.mesh_for` keys its meshes by the same basename (`export_save_area_obj.py` l.233-239; `tew_gltf_export.py` l.460-473). Four basenames in the package have two different LMB entries (`ye_iron_plate_01_ng`, `kk_bed_00_ng`, `kn_mirror_00_ng`, `ye_tile_column_00`), and the dumps place both variants in the same chapter. The first variant cached is drawn for every placement of the other. Wrong-mesh placements in the 2026-11-16 dumps: an_emergency_call 1 (`mwiechec` drawn as `st13`), inner_recesses 1 (`furniture/kk_bed` drawn as `gtmodel/furniture`), losing_grip_on_ourselves 4 (`kanouchi/mansion/kn_mirror` drawn as `fort`), an_evil_within 6 (`stage/st42/ye_tile_column` drawn as `st40`). Total 12 of 80,034 placements. `validate_glb --crosscheck` does not catch it, because it reads the same cached file. ~~Fix: key the cache by the full package path (or a hash of it).~~ → fixed in ab6c20a: cache and glb mesh key = `lmb_parse.cache_name(full package path)` = LMB basename + first 12 hex of the sha1 of the full resource path (the package entry's name, `\` read as `/` and lowercased, UTF-8; the "full package path" of the line above means this string, not a file-system path; `lmb_parse.cache_name` l.71-83, 2026-11-25, cold-read resolver); the exact string is `<stem>__<12 hex><ext>` — the basename stem, a literal `__`, the first 12 hex digits of that sha1 and the original extension, e.g. `kk_box_08_ng__32409ede23d8.bmodel` ([code, `lmb_parse.cache_name` l.71-83; the `lmb` field of reference `placements.json`], 2026-11-25, rebuild test). The md6 cache name has no hash: `<entry basename without extension>.md6mesh` ([code, `build_placements.py` l.382-385, `extract_md6`]; 2026-11-25, rebuild test). `lmb_resource` is recorded per placement; `--crosscheck` asserts the key; step versions placements 4, gltf 5 (MAPF-OI-41; registries/bugs_fixed.csv) (2026-11-24, review). ~~Registry row MAPR-01.~~ (no registry row `MAPR-01`; see registries/bugs_fixed.csv and open_items.csv `MAPF-OI-41`, "verified in output 2026-11-18"). [data, dump placements.json and cache sizes; code]
- **Latent name mismatch**: `vt_extract.py` writes names with `safe_name`/`unique_names`, while `tew_gltf_export.find_tex`, `transmap_tex.py` and `emissive_tex.py` use `name.replace("/", "__")`. No effect on chapter 6 (902 materials, no special characters, no case clash). Check the other 13 chapters before relying on textures there. [code]
- Textures only on the known retail build (sha256 above). Viewer-side behaviour is not the exporter's job. [data]
- Save is a fallback only. A save is a runtime snapshot: in chapter 6 it lacks 2,826 of 12,479 records. The save parser drops `tng*`, `Volume_*`, `EnemySta_*` and scaled entities, and attaches the wrong layers. Kept only for fallback; `parse_save_entities.py` was not patched (bug MAPP-19). [data, README §7.19, §8]
- Layers include alternative states. A room is best selected with `--center/--radius`, not `--layer`. [data, README §8]
- Collision: `world.dcm` is world-brush collision only (not the rendered level). Room collision lives in per-prefab Havok shapes (live-only so far). [data, README §8; map_obj_export.md]
- AAS navmesh (`aas_monster48`) is shipped but unused. [data, export_chapter.md "World collision and AAS"]
- Ceiling fan motion not decoded. [data]
- Light probes not in the glTF. [data]
- Dynamic light brightness is a tuned scale (20), not a measured one. [assumption, README §8]
- Light volumes are ellipsoids; the glb range is a sphere. Viewer-side fix only. [data]
- Reception is missing a grandfather clock, notice boards, pendant lamp and a gated arch (edge of the export radius or entitydef-model entities). [data, README §8]
- Key-locker room is darker than in game; `itembox_light` is off in the game. [data, README §8]
- Two locker-room ceiling bar lights (`fileroom_vr00_environment_st_light_jn_light_02b_1`, `_2`) are exported visible. Their in-game visibility is unconfirmed. [data, fileroom_review §4]
- Chapter-scale fly-through route is not built; `route_planner.py` is room-scale and its defaults are the chapter-6 fileroom. [data, README §10.7]
- Blender and other glTF viewers see the sphere light range. [data]

## 7. Optional extras (not scheduled)
From `save_free_entities_finding.md` and README §10 (unless marked otherwise):
- Neon signs: decode their `diffusemap` `.bimage` directly, if shipped. `or_searchlight_00` glow missing due to a decl typo; `sd_light_06_add_ng` not shipped. [data]
- Sky domes could use the cubemap export. Decal blends need a two-texture blend. [data]
- Large fill lights are parked off; try them in outdoor chapters (11, 14). [data]
- Foliage transmap into the glb builder (the fern is textured in the viewer only). [data, README §8]
- Chapter-scale route from the AAS navmesh (`export_chapter.md`). [data]
- Collision export needs shape coverage, transforms, walkable vs blocking filter bits, and glTF grouping. [data, export_chapter.md]
- AAS navmesh export needs an AAS parser (header 0x3e6e unknown). [data, save_free_entities_finding.md]

## 8. Commit timeline (`tew_map_export`, oldest first)

| hash | date | what |
|---|---|---|
| 7a2b71e | 11-12 | initial repo: pipeline, docs, fly-through (contains the README bugs 1-17, see registry) |
| 3acdcff | 11-12 | package reader: entry table at odd offsets (bug 18); pl4200 note |
| ee5961e | 11-12 | bimage: BC1/BC3 chosen by record size, not format code |
| 741126e | 11-12 | fly-through: place Sebastian in the main hall |
| 4d8b0ff | 11-12 | fly-through: Sebastian dances by the CRT desk |
| 0917719 | 11-12 | fly-through: positional radio |
| 59326b7 | 11-12 | fly-through: contact and cast shadows |
| 616d4b5 | 11-12 | fly-through: faster radio start, start-screen fallback |
| 2418c6b | 11-13 | fly-through: Restart also restarts dance and radio |
| 2a1a257 | 11-13 | fly-through: guided tour loops |
| bd652ff | 11-13 | fly-through: defaults exposure 0.95, env 0.66, gain 1.00 (superseded 11-16) |
| 170f6a7 | 11-13 | fly-through: frame rate cap 60 fps |
| d42ddbb | 11-13 | fly-through: arm helpers on the limb (stored skeleton) |
| 7429c5e | 11-13 | fly-through: standing pose uses the game's helper rules |
| 3bfca4c | 11-13 | merge: dance (no diff) |
| fb6c0b3 | 11-14 | save-free entity table: `pkg_entities.py`, `compare_entity_sources.py`; bug 19 route replaced |
| f4689d0 | 11-14 | fly-through: stand Sebastian on the measured floor height |
| aab5aae | 11-14 | resource-name pool fix (bug 20), non-LMB chapters rendered, `validate_tango_names.py` |
| 4000b97 | 11-15 | one-command export `export_chapter.py` |
| 3b10449 | 11-15 | chapter export GUI, diagnostics, `chapter.html` |
| eaeaad5 | 11-15 | all 14 packages, batch mode, stage 7 fixes, `.gitignore` |
| 5068410 | 11-15 | vegetation instancing and entitydef scale (chapter 9 75.7%) |
| b334953 | 11-15 | resolve or exclude remaining model paths (0 unresolved) |
| 6c354dc | 11-15 | transmap decode (`transmap_tex.py`), probe labels, collision/AAS docs |
| 89dfd23 | 11-15 | transmap used only as base colour when no diffuse/VMTR |
| 287e024 | 11-15 | emissive materials, map lights, bloom fly-through (stage 8b) |
| 8a07d41 | 11-15 | original fileroom fly-through brought up to date |
| a785cd1 | 11-16 | lights at `lightCenter`, game falloff as decay |
| f62a7ce | 11-16 | entitydef scale fix (inertiaScale), ceiling fans, fly-through lighting rework, decl-scale check |
| d16fb27 | 11-16 | ellipsoid light falloff (`map_lights.js`), `lightAxis` extras |
| a05913a | 11-16 | GUI: Characters tab |
| 82a4fde | 11-16 | GUI: dark theme |
| 06e22e0 | 11-17 | serve.bat: port 8010, bind to 127.0.0.1, fix python fallback |
| ab6c20a | 11-17 | Key LMB cache and glTF mesh lookup by full package path (MAPF-OI-41); steps placements 4, gltf 5 |
| c81e2c0 | 11-18 | bimage: codec from f21, not record size (MAPF-OI-46); textures step v4 |
| 00e0e39 | 11-18 | Apply _dmg float filter to save decoding only (MAPF-OI-48) |
| e5d3ea8 | 11-18 | Give fly-through web glbs the same lights and emission as the chapter glb (MAPF-OI-49) |
| 04bfafd | 11-18 | Move knowledge docs to <KB> |
| 6dcd778 | 11-18 | Fly-through viewers: no fps cap, lights uncapped/off by default, drop Game look, hide anomalies by default |
| 2bcb3fd | 11-18 | Chapter viewer: zoom toward cursor, double-click to focus (~~`main` head~~) |
| 67dbea9 | 11-24 | Point README examples at the stock install (MAPF-OI-50); branch `release-docs`, fast-forwarded into `main` 2026-11-30 (`main` head) |

~~33 commits.~~ → ~~40 commits on `main` (git, 2026-11-24)~~ → 41 commits on `main` (git, 2026-11-30, after the `release-docs` merge); the table lists all 41 (rows added 2026-11-24, review: 06e22e0, ab6c20a, 00e0e39, e5d3ea8, 04bfafd, 6dcd778, 2bcb3fd; subjects and dates from git log; the order within 11-18 is not recorded). ~~Uncommitted in the working tree: `flythrough/serve.bat` (user's edit, not ours to change), and `*.prev*` backup files.~~ → `serve.bat` is committed in `06e22e0` (viewers.md s.1); the `*.prev*` backup files were uncommitted when last checked (2026-11-17). [data, git log and git status]

## 9. Corrections and stale statements in repo docs

Recorded here, not edited in the repo. Newer statement wins.
- README §4 Step 6 `--light-scale 0.5` → 20 (tew_lights.py, 11-16).
- README §4 Step 7: Game look "Env 0.80 / Exposure 0.90 / Gain 0.35" → Env 0.40 / Exposure 0.50 / Gain 0.20 (index.html, flythrough README, 11-16) → ~~the Game look~~ removed 2026-11-18 (6dcd778); defaults now exp 0.70 / env 0.50 / gain 0.35 (viewers.md s.2) (2026-11-24, review).
- README §3a total 80,007 → 80,034 from its own rows (see 2.1) → 80,070 stage A once the ceiling fans are added (s.2.3; 78,729 is the stage B used count) (2026-11-24, review).
- README §7 bug 13, 15, 16 (viewer behaviour) → the "Hide known anomalies" toggle hides them, ~~default off~~ → default on since 2026-11-18 (6dcd778, viewers.md s.4) (2026-11-24, review); borrowing only for glbs without lights (f62a7ce, d16fb27). Policy from the 11-16 review: fix exporter causes, do not hide.
- README §8 "Layerless shells" → `fileroom_body_ng` is on `saveroom_base` (f62a7ce).
- `docs/map_obj_export.md` says the entity source is "named but not shipped" → corrected in the same doc: `.entitysource` is inline and decoded by `pkg_entities.py`. Its later paragraph still recommends a save-based OBJ route. ~~not shipped~~ → shipped (2026-11, string-pool fix aab5aae).
- `TEW_MAP_PIPELINE_INDEX.md` (2026-11-11) says the working route is the save snapshot. Superseded by README §0-3 (fb6c0b3). [data]
- `docs/export_chapter.md` light viewer defaults (bloom 0.55 / 0.45 / 0.85) → chapter.html 0.25 / 0.45 / 1.4 (slider defaults, chapter.html line 147). [data]

- **Stale root copy of `tew_lights.py` (VER-01 — resolved 2026-11-17: the stale root copy was deleted).** `tew_lights.py` (mtime 2025-11-11) differs from `tew_map_export/scripts/tew_lights.py` (mtime 2026-11-16), confirmed by `diff` on 2026-11-17: `DEFAULT_LIGHT_SCALE` 0.5 (root l.44) vs 20.0 (repo l.74); range `mean(radius)/128` (root l.129) vs `max(lightRadius)/128`; no `extras.lightAxis` (repo l.168 only). The root `add_lights_to_glb.py` imports the root copy. Rebuild lights only with the repo copy.

- Basename-keyed caches checked on 2026-11-17 (after ab6c20a): the md6 mesh cache (`extract_md6`, export_save_area_obj.py:198) is collision-free in the 14 chapters: 0 colliding keys, 0 placements on a wrong mesh across 12,893 md6 placements (315 models); no md6 basename has two payloads in any package. Texture, VT, material and decl caches are keyed by full path. ~~Open: the `pkg_textures.find_texture` basename fallback (pkg_textures.py:105-110) has latent `.bimage` basename collisions (25-28 per package); impact not counted.~~ → Checked 2026-11-17, safe for the 14 chapters: `find_texture` is called only from `emissive_tex.py`. Over the 14 `materials.json` files, 323 lookups; 318 resolve by full path; 5 reach the basename fallback and all 5 miss (none resolve, so no texture is chosen from the fallback); 0 fallback hits have more than one payload. The 25-28 basename groups per package therefore do not change any output here. Script and report: `<rebuild_test>\tex_fallback_check\` (count_fallback.py, report.json). Re-run if a caller of `find_texture` is added or a new chapter is exported. Report: <rebuild_test>/md6_cache_check/REPORT.md.

## Sources
- `tew_map_export/README.md` (2026-11-16, §0-§10); `README.prev3.md` and `README.prev6.md` (diff only, history)
- `tew_map_export/docs/export_chapter.md` (and `export_chapter.prev3.md`, diff only); `docs/export_gui.md`; `docs/map_obj_export.md`
- `tew_map_export/flythrough/README.md`, `index.html`, `chapter.html`, `map_lights.js` (for viewer defaults)
- `TEW_MAP_PIPELINE_INDEX.md` (untracked, 2026-11-11)
- `git -C tew_map_export log --stat` (~~32 commits~~ → 40 commits on `main`, 2026-11-24) and `git log -S` attribution checks
- `$KB/history/claude_project/save_free_entities_finding.md`, `fileroom_review_2026-11-16.md`, `stage5_agent_prompt.md`, `stage7_agent_prompt.md`, `stage8_agent_prompt.md`, `stage8b_lights_emissive_prompt.md`
- scripts/ argparse listing (export_chapter.py, tew_gltf_export.py, tew_lights.py)

(There is no section 10: the Sources block sits between s.9 and s.11; 2026-11-24, review.)

## 11. glb writer rules (`tew_gltf_export.py`, 2026-11-17)

- **Node matrix**: `M = YUP @ T`, `T = [axisᵀ | origin_render/128]` (rows mode, `placements.json` `axis_mode`), with `YUP = [[1,0,0],[0,0,1],[0,-1,0]]` (Z-up to Y-up: `(x,y,z) -> (x,z,-y)`). Written column-major: `matrix = M.T.reshape(-1)` (`YUP @ T` at l.480). [code]
- **Non-unit scale**: the axis is written unnormalised in the matrix, and mesh normals are not corrected for it (`transform()`). This is the rule for G5 in the rebuild BUILD_LOG (2026-11-17).
- **Mesh data** is shared across placements with the same ~~LMB basename~~ → cache key `cache_name` = LMB basename + first 12 hex of the sha1 of the full resource path (ab6c20a, MAPF-OI-41; `lmb_parse.cache_name`) (2026-11-24, review), and is stored in mesh-local Z-up units (`vertex/128`, no axis, no origin) (`build_mesh` l.124-195, `mesh_for` l.460-473, pre-ab6c20a line numbers). ~~This is the basename cache from section 6.~~ → the pre-fix basename cache of section 6 is superseded. [code]
- **Node names and extras**: node `name` = the entity name; `extras` = `{layers, model, class}`, where `model` is the placement's chosen model string (the `.lwo` or `.md6` string that resolved, stored case; `build_placements.py` l.324-334; for an instanced group the first instance's, step 10) (2026-11-25, cold-read resolver). Vegetation group and lights group extras are in sections 4.5 and 5 (lights). [code]
- **Light group** (`tew_lights.py` l.323-330): a root node `lights` (extras `group: lights`) with children `lights_on` and `lights_off`; each child carries **both** `group: "lights"` and `state: "on"`/`"off"` (reference node extras `{group: "lights", state: "on"}` / `{group: "lights", state: "off"}`; a 2026-11-28 build wrote `state` only and had 3 `group` extras against 5; 2026-11-28 comparer). KHR light nodes sit under those two [code].
- **Split by layer** (`--split-by-layer`): each layer's first name is a group node with children. Off by default. [code l.493]
- **Materials**: section 8d of `formats/decl_material.md`. Material order is first use (`matidx`): `matidx(name)` is called while a mesh is built, for each submesh that keeps at least one triangle, in submesh order, meshes being built in placement order on first reference (`tew_gltf_export.py` `build_mesh` l.189, `mesh_for` l.457-472) (2026-11-25, cold-read resolver). Meshes are shared by the placement's `lmb` field for LMB and md6 alike (`meshidx[lmb]`, l.457-472): md6 meshes by their cache basename. [code]
- **Winding**: list triangles are written `(a,c,b)`. Strip triangles are written as `lmb_parse.triangles` yields them, which is `(a,c,b)` at even `i` (corrected in `models.md` s.4a, 2026-11-17). Mirrored axes (`det < 0`) are not handled: the writer does not flip winding. The rebuild found 0 mirrored placements in ch8 [code; data].
- **Primitives**: mode 4 (TRIANGLES). Indices `uint16` when ~~the mesh~~ → **the primitive** has at most 65,535 vertices (`len(P) <= 65535` inside the primitive loop, `tew_gltf_export.py` l.183; 2026-11-25, map_03 rebuild comparison: the KB said "mesh", a builder read it per primitive and matched the reference), else `uint32`. Attributes: POSITION (VEC3 float, min/max), NORMAL (VEC3, renormalised; `(0,0,1)` for zero length), TEXCOORD_0 (VEC2, raw `(u,v)`). No TANGENT, no skin. [code l.184-186 for index type]
- **Accessors and views**: one binary buffer. Each `add` pads to 4 bytes. Views carry no `target` for the vegetation accessors (they use the instancing extension). [code `Builder.add` l.103]
- **Container**: GLB 2.0 (`glTF` magic, version 2, total length), JSON chunk padded with spaces to 4 bytes, BIN chunk padded with zeros. [code l.600]
- **Empty meshes**: if no mesh is built, `meshes`, `accessors`, `bufferViews` and `buffers` are removed. [code, not line-checked]
- **`extensionsUsed`**: `KHR_materials_specular` (with `--spec-ext`), `KHR_materials_emissive_strength`, `EXT_mesh_gpu_instancing` (when instances exist), `KHR_lights_punctual` (when a light is added). [code]
- **Texture URIs** are relative to the output folder and URL-quoted; images are PNG; with `--texture-mode embed` they go into the BIN chunk instead. With no textures (`--textures off`, or every lookup missing) there are no `images`, `textures` or `samplers` keys: the one REPEAT sampler is added with the first texture and the three keys are written only when at least one image exists (`get_texture` l.333-334, `if images:` l.578; 2026-11-25, map_03 rebuild comparison: the ch8/ch9 no-texture reference glbs carry none). [code]
- **Texture index order** is the order in which each PNG is first registered, material by material: base, normal, specular, emissive (guide step 8; `get_texture` l.333-334). A 2026-11-27b rebuild registered emissive before specular: on 28 ch9 materials `emissiveTexture.index` was one lower and `extras.specularTexture.index` one higher than the reference, but both slots still resolved to the same PNG basenames, so this is a representation-only difference (TOLERATED, `map_06` rows 9/14), not a wrong slot. [data, ch9 reference and builder glbs]
- **Glass and transmap** rules: section 8d of `decl_material.md`. [code]

## 12. Code answers for the rebuild (2026-11-17)

Answers to the open rebuild questions (IDs from `history/notes/cold_read_test_2026-11-17.md`). Each one names the code that settles it. Tags as in README.

- **Package entry table (MG1).** The first offset, scanning from byte 0 of the directory block (file offset `dataDirOffset`; G3 resolved 2026-11-17) in single-byte steps, where all `n` records pass: `compSize` nonzero and `<= uncompSize`, `uncompSize <= 0x40000000`, `nameIdx <= 0x400000`, every offset inside `[dir_end + 8, dir_off)`, and no gap above `0x1000` between records. If no offset passes, a fallback keeps the longest run with exact contiguity (l.148-172; B1 resolved 2026-11-17; not used by the 29 packages). [code, `tango_extract.py` `Package._find_entries` l.112-172]
- **Name pool (MG2).** `pool = dir[24 + 2*(c3+c4) : entry_off]`. A BE32 count, then exactly `count` NUL-terminated latin-1 names; any byte left over must be NUL. The u16 table is skipped by offset, not decoded. No second package is needed. [code, `tango_extract.py` `_parse_string_pool` l.81-106, `u16_end` l.109]
- **Shift 0 (G1, B2, 2026-11-17).** The test is `validate_tango_names.py` `best_shift`: the shift that scores best must be 0. All 29 packages pass. Details: formats/tangoresource.md s.8. [code; data]
- **inner_recesses (B4, 2026-11-17).** The package has one `.entitysource` (`generated/maps/root/chapter/inner_recesses.entitysource`), so chapters 4 and 5 read one entity table and the export runs once. [data; `tew_map_export/README.md` l.210-211]
- **Placements: excluded models (MG3).** `EXCLUDED_MODELS` has exactly two keys: `bg/test_phys_rope.md6` (test asset) and `models/zwei/characters/exp_liquid/exp_liquid_00.lwo` (collision-only). Count of excluded records in the 14 manifests: 18 [code `build_placements.py` l.69-72; data `placement_stats`]. Other filters: `KEEP_CLASS` l.52-55, `DROP_NAME` l.77 (`common_game_prop`, `sroomitm`, `game_prop`, `item_`, `archive_`), `faveroom` substring.
- **Render scale (MG4).** The `scale` inside the `renderModelInfo { ... }` block only: find `renderModelInfo`, match braces from the first `{` after it, read `scale`. This avoids `inertiaScale`. [code `build_placements.py` `render_scale_from_decl` l.84-100; pitfall MAPF-BF-09]
- **MD6 units (MG5) [assumption].** Vertices are divided by 128 as for LMB. The reader's docstring says the units are the same "render units" as LMB (128 = 1 map unit). [code `md6mesh_parse.py` l.13]. This is the code's assumption; MAPF-OI-16 stays open because no in-game calibration exists. A rebuild check on 2026-11-17 reproduced the exporter's md6 positions exactly in ch8, which confirms the code path, not the unit.
- **Decl-follow branch (MG6, K14).** Dead code. `resolve_entry` (with a package) returns only entries whose payload starts with the LMB magic (`_pick_entry` l.96-121), so the `data[:4] != LMB` branch in `extract_lmb` cannot run. The guide's step 7 was wrong; entitysource s.6 is right. [code `export_save_area_obj.py` `_pick_entry` l.96-121, `extract_lmb` l.~222-229]
- **md6def mesh line (MG7).** Regex `mesh\s+"([^"]+)"` on the md6def decl at `generated/decls/md6def/<stem lowercase>.md6.decl`. Take the basename, drop `.md6mesh`, look for `<base>.bmd6model` or `<base>.md6mesh` in the index. Used only when the stem and `_ng` variants find nothing. [code `export_save_area_obj.py` `extract_md6` l.~180-192]
- **Vegetation model (MG14).** Not a named field in the topic files: the model is the first entry of the record's `models` list that has an md6 base. The path is resolved with `resolve_md6`. Transform: inline in the record; scale from `renderModelInfo.scale` of the entityDef. [code `build_placements.py` l.253-262, l.286-296]
- **Light count and parked count (MG10, VER-02; ~~registry VER-02 is still `open - conflict`, open_items.csv (2026-11-24, review)~~ → VER-02 closed in the registry 2026-11-25 (2026-11-25, cold-read resolver, second pass)).** ~~5,758~~ → 5,798 glTF lights after MAPF-OI-48 (pre-fix 5,758); 208 parked (203 point and 5 spot nodes with `startOff`). Composition: 5,764 idLight records + 117 moveable lights - 83 dropped = 5,798 (pre-fix: - 123 = 5,758). [data, 14 chapter glbs (pre-fix) and `<rebuild_test>/fix_48`; `lights_stats.json`]. Details: `formats/lights.md` s.5 and s.8.
- **Export steps and caches (MG16).** `SCRIPT_INPUTS` (l.99-112) and `STEP_VERSIONS` (l.117-128) are in `export_chapter.py` (~~l.99-125~~ → corrected 2026-11-25, cold-read resolver; values in s.1.3). Those are the only inputs of the cache signature (the cache-only detail, no effect on output). [code]
- **Validation (MG17) [code, `validate_glb.py` l.20-83, enumerated 2026-11-25, cold-read resolver].** `validate(p)` asserts, in order: GLB 2.0 header and total length; a JSON chunk (length multiple of 4) then a `BIN\0` chunk (length multiple of 4); `buffers[0].byteLength` equals the BIN length; for every primitive: POSITION finite and its accessor `min`/`max` equal to the data (`allclose`), every attribute accessor has the same count as POSITION, NORMAL lengths within 1e-4 of 1, indices all below the vertex count, count a nonzero multiple of 3, `material` a valid index, no `JOINTS_0` or `WEIGHTS_0`; no `skins`; accessor byte ranges aligned to 4 and inside the BIN chunk and `count * components * size` equal to the view length; for every material: `emissiveFactor` three values in [0,1], `emissiveTexture.index` a valid texture, `emissiveStrength` above 0, and `KHR_materials_emissive_strength` / `KHR_materials_specular` in `extensionsUsed` when used; `tew_lights.check_gltf_lights` returns no problems (light index in range, no node with mesh and light, unit rotation within 1e-4, children in range, the extras keys `lightColor, lightRadius, falloffExp, noShadows, startOff, def, lightMaterial` present, `KHR_lights_punctual` in `extensionsUsed`, every light referenced, colour in [0,1], intensity at least 0, range positive and absent on directional, spot cone `0 <= inner < outer <= pi/2`, scene and group children in range); every mesh node has a valid `mesh` and either a 16-value `matrix` or `EXT_mesh_gpu_instancing` attributes that are non-empty, finite, equal in count, with unit ROTATION (1e-4). It prints one `OK` line. The cross-check (`--crosscheck PLACEMENTS.json CACHE_DIR`) uses `random.seed(5)` and `random.sample` of 20 matrix mesh nodes; per node it asserts `cache_name(lmb_resource) == lmb` (when `lmb_resource` is set) and that the rebuilt vertex array has the same shape as the glb's, prints `err <max abs difference>` and finally `max abs err over 20 placements <max>`. **No threshold or expected value exists in code**: the maximum is printed, never compared, so the step passes whenever the asserts hold. A KB value from a clean run is not recorded (proposed open item).
- **Emission `_i` maps (MG15).** Coded: `materialmap` ending `_i` or `_i_ng` (`emissive_tex.py` l.81). Still not confirmed in game (MAPF-OI-11).
- **Name escaping (MG8) [open].** `vt_extract.safe_name` escapes `<>:"|?*%` and control characters as `%XX` (l.146-156). The glTF and transmap writers use `replace("/", "__")` (cold read). Only chapter 6 was compared. Not re-checked in this pass.
- **sRGB handling of baseColor (MG9) [assumption].** Unchanged; decl s.8d tags it as an assumption. Not decided by code in this pass.
- **Spot vs point (MG13) [assumption].** Field `lightType` decides it: 1 = spot is an assumption (`light_records.py` LIGHT_TYPES comment says "1 is a guess"). See `formats/lights.md` s.1.
- **Character classifier (K17, 2026-11-17).** `build_placements.py` `CHAR_MD6` (l.78) is `^(pl|em|np|cp|am|ch)\d`, so `cp` and `ch` are treated as characters and excluded from the map. ~~DECISIONS 2026-11-14 says `cp` and `ch` are not characters. The code does not follow that policy;~~ → DECISIONS 2026-11-14 records this same regex, so the code follows DECISIONS (2026-11-25, cold-read resolver; DECISIONS.md line 34). CHR-O19 stays open for a different reason: the character table has no `ch` ids and `cp` is the attachment-item folder. Effect: a placement whose model matches the pattern is excluded as a character (`build_placements.py` l.335 and l.357).
- **VMTR key (K16, 2026-11-17).** The rect key is the material name, lowercased, with `\` replaced by `/` (`build_materials.py` l.168 for the `.vmtr` line, l.233 for the decl name). The decl's `diffusemap` value is not used as the key.
- **Decl-follow and `.bmodel` index (K14 support).** The index holds only `.bmodel` and `.lwo` names (`export_save_area_obj.py` l.67-68). See MG6 above.
- **Placement stages (2026-11-17).** Stage A (`placements` in manifests) and stage B (`placements_used` / `placements_skipped`) are different counts. 78,729 is stage B. Full filter and counts: s.5.1. The former identity line in s.2.1 is correct; it names stage B only. [code, manifests, `tew_gltf_export.py` `skip_material`; verified 14/14]
- **Rebuild gaps found by the 2026-11-17 comparison.** (a) `is_visual_model` on LWO candidates (s.5.1 step 6); (b) `model_rank` ordering of LWO candidates (entitysource s.6a); (c) `skip_material` (s.5.1 stage B). Not a KB error: the rule was in the KB and missing from the rebuild.

## Materials and textures (rebuild test, 2026-11-17)

- KB-only materials and textures for `a_planted_seed_will_grow` (418 materials) compared with this exporter's glb. Factors, alpha modes, slot assignment and 1,219 of 1,241 PNG match. [data; <rebuild_test>/tex_compare/REPORT.md]
- ~~The exporter's emission texture `or_light_02_ng_e.png` is wrong:~~ fixed 2026-11-18 (c81e2c0), codec read from f21: its `_i` source is R8, which the size-only codec choice decodes as BC3 (MAPF-OI-46, high; `formats/bimage.md` s.12). The same defect is in 3,657 R8 textures across the 14 chapter packages.
- ~~BC3 colour sub-block uses the BC1 rule (MAPF-OI-47, med, untested in ch8).~~ → closed 2026-11-18: not a bug, no affected data (9,702,474 BC3 colour blocks with c0 <= c1 in the 14 packages, none uses index 2 or 3; 0 RGB pixels change; open_items.csv MAPF-OI-47) (2026-11-24, review).
- Rules for placeholder RGB, glass name test, emission factor default and the normal-map slot are now in `formats/decl_material.md` s.2 and s.8c-8d.

