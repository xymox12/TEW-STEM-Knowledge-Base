# Early investigations (pre-map-pipeline)

Four one-off investigations from `Command_console` root and `hook/`, 2026-11-06 to 2026-11-11. Each entry gives question, method, result and conclusion. Later findings that supersede a claim are marked in place. The current map route is the **map pipeline** (`tew_map_export`): package entity table (`pkg_entities.py`) and save snapshot (`parse_save_entities.py`) to visual OBJ, plus `export_map_obj.py` for world collision.

Summary:
1. **Collision overlay** (Nov 6-7): draw the invisible collision in-game. Camera capture works. The offline `world` mesh is the wrong collision source. Parked; superseded for the visual map.
2. **Chapter 6 opening map** (Nov 11): where the chapter starts and its collision. Done for one area (258 faces). ~~The "placement blocker" estimate~~ → superseded by the package-entity finding (marked 2026-11-17, verification pass; the finding is in `pkg_entities_format.md`).
3. **Cabin drop-in** (Nov 9-10, chapter 6 `phase00`): which hole each dropping enemy uses. Not predictable from player position. Open which teleport each enemy uses.
4. **nextmap** (Nov 6): how to jump to a chapter section. Command guide; mechanics documented.

---

## 1. In-game collision overlay (overlay_notes.md, hook/)

**Question.** Can the invisible collision barriers be drawn over the game view so gaps and out-of-bounds routes show?

**Method.**
- Memory-scan route (Nov 6-7, `overlay_notes.md`): scan for a row-major perspective matrix with the 16:9 aspect, then a view matrix by differential scan (mouse yaw, diff by address). Temp probe scripts `cam_scan.py`, `cam_diff2.py`, `project_lamp.py`.
- D3D11 proxy route (Nov 7, `hook/`): data-only proxy captures constants each frame into shared memory. Synthetic test cube, then offline and live collision overlays. Minimap added.
- Offline decode of the `losing_grip` `world` resource (`tango_world_offline.py`): 2,089 verts / 1,304 faces.

**Result.**
- Scan route: projection found and unique, `sx 1.56969`, `sy 2.79043`. View matrix found, column-major. World origin **unresolved**; the view translation (about -932.9, -410.1, 481.0) was read as a shift. [in-game, scan]
- Proxy: camera, view and projection captured; test cube perfectly centred in-game. [in-game]
- Offline `world` mesh: world-brush / clip collision, sparse clusters plus a giant block-0 shell. Prefab room collision is absent. The player walks straight through it where the overlay shows walls. [in-game]
- Live `hkpBvCompressedMeshShape` dump at the spawn: 77 shapes, 7,034 verts / 4,769 faces. Visually aligned with one room capture (`drawn=400`). Not confirmed to block the player. [data / assumption]
- User verdict on the in-game overlay: "alignment is not working"; "shows walls where there are none". [in-game]

**Conclusion.** Camera and projection capture is correct. Scale is 128. The offline `world` mesh must not be used as room collision. The live Havok shapes are the candidate source, unconfirmed. Parked 2026-11-07.

**Superseded.**
- ~~Per-area world origin shift required (`render = world + origin`) before the view matrix and offline mesh can be combined.~~ → No shift needed; the proxy reads camera position directly and `p_render = p_local * 128` (2026-11-07, `hook/STATUS.md`, `hook/README.md`; newer than `overlay_notes.md` 15:45).
- The memory-scan route (`overlay_notes.md` steps 1-3) is superseded by the proxy; its header says so. Kept as negative background.
- Earlier tools list (`inject.py`, `tew_capture.dll`) superseded by the proxy. See `pipelines/live_tools.md`.

**Later status.** For the visual map, superseded by the map pipeline. The overlay remains parked, not deleted.

**Negative results (keep).**
- Offline `world` mesh cannot serve as room collision. [in-game]
- 3D overlay without depth test shows panels through props. [in-game]

---

## 2. Chapter 6 opening area (chapter6_opening_map_*.md, map_obj_export.md)

**Question.** Where does chapter 6 (`losing_grip_on_ourselves`) start, what collision is there, and can a one-area top-down map be made?

**Method.**
- Extract `maps/root/chapter/losing_grip_on_ourselves/world` from `base/losing_grip_on_ourselves.tangoresource` (`tango_extract.py`), decode offline (`tango_world_offline.py`).
- Isolate the chapter-start cluster (`export_map_obj.py --opening`): isolated component, 258 faces.
- Player spawn from the retail engine log (`logs\Thu Nov 05 18.40.42 2026.log`): `player_start` missing, fallback `lgo_pl_start`, Origin(2589.69 -439.26 -9.61) render.
- Live position from `ew_layer_log.py --where` after load.
- HTML plan (`make_start_map_html.py`), OBJ export.
- Dead-end probes: `bsp_slice.py`, `bsp_raster.py`, `lmb_parse.py`, `light_probes.py`, `tango_extract.py`, many `tmp_*.py`.

**Result.**
- Opening cluster: 258 faces, local bbox x -37.12..8.08, y -25.93..22.68, z -3.78..3.22. The next cluster is more than 100 units away. [data]
- Render = local x 128 (verified via map bounds 250224 / 248944 / 99832 render units = 1955 x 1945 x 780 local). [data]
- Cutscene start: top-left locker room, approx (-16, 17.5). [assumption: from the scripted room, not a coordinate dump]
- Live post-load position: central fileroom (-4.56, 7.14, -0.17). Locker row at x -6.5..-7.5, y 5.5..8.3. [in-game]
- Engine fallback `lgo_pl_start` (20.23, -3.43, -0.08) is **not** the visual start. Report: about 12 units from the nearest `world` triangle. [data]
- Room walls are in the `world` collision. The prefab interior (floor, lockers, props) is not in `world`. [data]

**Dead ends (do not retry).**
1. `*.mapfileinfo`: area/portal BSP (`mapProcFile005`, 2 areas, no interior solid leaves). No geometry. [data]
2. `world` as a whole: dominated by the +-2500 unit shell. [data]
3. `_area1.bmodel` (`LPP\x04`): probe grid around x -48,000, not placements. [data]
4. `.streamed`: audio entries only (2,814 strings). [data]
5. `archive_map_*.tga`: 762-byte material declarations, not images. [data]
6. `aas`: real AAS2 navmesh (magic `2SAA`, v3). Not decoded. Best open source for a walkable floorplan. [data]
7. `.areaprobe` (`SND\x09`): not decoded. Probably area partition data. [assumption]
8. Per-entity resources (e.g. `phase00_enemy_root_1`, 369 B): Havok boxes with no entity transform. [data]

**Conclusion (at the time).** One-area deliverable is `export_map_obj.py` (repeatable offline OBJ) plus the HTML plan. Start-room interior from a live collision dump (1-2 h). Total about 0.5 day.

**Superseded.**
- ~~Report section 14, placement blocker: offline placements not recoverable; game-wide visual pipeline 3-5 days, offline path 3-5 weeks, earlier estimate about 1.5 weeks.~~ → Estimate was over-scoped; the one-area map is about 0.5 day (`chapter6_opening_map_review.md`, 2026-11-11). Corrected in the report.
- ~~Report section 13.3: "baked world-space chunks"~~ → Not supported; LMB stage meshes are local space (review section 3, 2026-11-11).
- ~~Report section 14 and `map_manifest_findings.md` (root copy): entity source (`.entitysource`, `.sbsp`) named but not shipped, so placements need a save snapshot.~~ → **Wrong**: caused by a string-pool bug in `tango_extract.py` that shifted every resource name by 1-2 entries. The entity table is inline (chapter 6: 9,899,845 B), decoded by `pkg_entities.py`. `.sbsp` is inline but an `SND\x09` BSP, not an entity list. Fixed 2026-11-14 (`tew_map_export/docs/map_manifest_findings.md`, `resource_format.md`, `name_pool_fix.md`). **Map pipeline supersedes this.**
- `map_obj_export.md` root copy repeats the "not shipped" claim; the repo copy (2026-11-14) is corrected.
- `chapter6_opening_map_notes.md` is the short version; its conclusions match the corrected report.

**Open disagreement.** `nextmap.md` says `lgo_pl_start` "drops you in the void". The opening report says about 12 units from the nearest triangle. Both agree it is not the chapter start. See the open items registry (MISC-OI-03).

**Current route.** Package entity table (`pkg_entities.py`, `tew_map_export/docs/pkg_entities_format.md`) for placements, then `export_chapter.py` / `tew_gltf_export.py` for visuals. Save snapshot route (`save_entity_pipeline.md`) is the fallback.

---

## 3. Cabin drop-in, chapter 6 `phase00` (cabin_ambush_notes.md)

**Question.** Which hole does each enemy drop through in the cabin ambush, and is the hole chosen by the player's position or fixed?

**Encounter** (play observation): downstairs wave of 3 (composition not identified); phase 2 wave of 4, always 1 fat, 1 woman, 2 normal male. [in-game]

**Method.**
- Array-diff watcher on the `phase00` entities (0.25 s sampling; later a `JUMP` flag for moves over 100 units per tick).
- Entity inspection: `inspect_ambush.py` (reads idTarget and Volume entities, behaviour ids, `changeDamage`).
- idDeclEntityDef read through the live decl pointer (`idNpcEnemy + 0x18`, decl text at `+0x48`).
- Three full playthroughs, 2026-11-09/10, plus two more runs with player position logged.

**Result.**
- Six `Volume_EnemyWrap` volumes `phase00_enemy_root_1..3` and `phase00_enemy_warp_1..3` stayed `touch 0`, `viaEnemyList []` across all runs. No `activateFlag` ever went 1 on the cabin instruction entities. **Not the drop mechanism.** [in-game, watcher]
- The real event is `ip058a` (`phase00_ip058a_enemy_inst_1` class `idTarget_EnemyInstruction`, plus five `phase00_ip058a_enemy_warp_*` teleports). [data]
- Three holes are fixed geometry (`via_target_1..6` pairs). [data]
- Standing under a hole only makes the drop hesitate; it does not prevent it. The hesitation is the `Volume_EnemyWrap` gate: `targetCharacter = TARGET_PLAYER` with a non-empty `invalidAreaList` (`st12_gd_a01_gameplay_volume_vs_any_default_1`). [in-game, player experience]
- Same spawn gives different holes across runs. [in-game]
- Which hole an enemy uses is decided at runtime by the AI nav route (`defaultTarget = DETECT_TARGET_SELECT`). [assumption]

**Conclusion.** The encounter is not predictable from the player's position. The only player-position effect is the temporary hesitation. Open: which of the five `ip058a` teleports each wave and enemy uses, and whether wave 2 maps to fixed teleports.

**Superseded.**
- ~~"Map entities" table: six `Volume_EnemyWrap` volumes described as "the holes"; "Capture plan" testing the holes for a fixed mapping.~~ → Red herring, per the 2026-11-09/10 capture section in the same file. The entity table is kept for reference only.
- ~~Earlier "findings so far": selection is map/event driven through `activateFlag`.~~ → `activateFlag` never fired on the cabin instruction entities in the 2026-11-09/10 runs. The four house-combat runs only activated `phase00_house_2nd_combat_1/2`, a different branch.

**Negative results (keep).**
- Six `Volume_EnemyWrap` volumes are not the drop mechanism. [in-game]
- No fixed hole from the player's position. [in-game]

**Open.** MISC-OI-02.

---

## 4. nextmap (nextmap.md)

**Question.** How do you jump straight into a chapter section, or a checkpoint, without replaying the lead-up?

**Method.** Read the shipped handler (`nextMap`, `teleportCam` at `0x1408CDE30`) and test in play. Chapter spawn data from the shipped entity and save data (appendix of spawn spots per chapter).

**Result.**
- `nextmap` is a normal map transition: saves loadout, unloads, loads target, places at a named spawn. Inventory and weapons carry over. Script state, one-time triggers and enemy spawns are **not** restored. [in-game / static]
- Syntax: exactly four arguments, no shorthand: map, checkpoint, comma-separated layer list, and a fourth value (the chapter-start example uses `""` and `0`; the fourth argument is not explained in `nextmap.md`). Spaces do not split layers; a bad layer name crashes the retail build (`Memory corruption before block!`). [in-game]
- Map names keep the `root/chapter/...` prefix, no `.sbsp`. Only works when a map is running. [in-game]
- Chapter 6 streamed sections: 18 `dev/volume/layer_jump` entities. `p03asrmst_*` (1), `st12_gd_dev_dev_*` (7), `st21_gd_dev_dev_*` (10). [data]
- Chapter start: `player_start` with zero layers (`SLOT5\inventory.zwei`): `nextmap root/chapter/Losing_Grip_on_Ourselves player_start "" 0`. [data]
- `teleportCam` looks like a no-op: needs argc = 6 (5 values), and the local player is null unless `[localClient+0x57] & 0x40`. Then `SetOrigin` with no trace and no ground snap. [static]

**Early copy, marked in place** (`<live install>\Command_console\nextmap.md`, 2026-11-05; the later copy is `<Command_console>\nextmap.md`, 2026-11-06):
- ~~Argument 2 (`spawnspot`) is the targetname of an `idPlayerStart` entity, and the generic start is `player_start`~~ → argument 2 is the checkpoint name the save records, per the handler usage string `nextMap <mapname> <checkpointname> ...` (later copy). `player_start` is the chapter-start value only. [doc, early copy]
- ~~A section jump takes two commands: `nextmap ... player_start "<layers>" 0`, then `teleport <checkpoint>` once its layer is live~~ → one `nextmap` carrying the save's checkpoint name and layer list (later copy). The `teleport` check still holds: "entity not found" after the jump means the layer list is wrong. [doc, early copy]
- ~~The layer list is space-separated inside one quoted argument~~ → comma-separated. A space list is read as one invalid name and crashes the retail build with `Memory corruption before block!` (later copy, live). [in-game]
- Contradiction, open: early copy says a checkpoint name is never a valid `nextmap` spawn, and passing one drops you at the origin (black void). Later copy says checkpoint names are the right argument 2. Neither copy records a test of this case. [assumption]

**Conclusion.** `nextmap` is a sandbox for geometry and route practice, not a valid checkpoint run. Use a checkpoint name as argument 2.

**Superseded.** Nothing major. `nextmap.md` (2026-11-06) predates the opening-map work; on the `lgo_pl_start` point see section 2 and MISC-OI-03.

---

## Sources

- `overlay_notes.md (not in this repo)` (2026-11-07)
- `hook/README.md (not in this repo)`, `hook/STATUS.md` (2026-11-07)
- `chapter6_opening_map_notes.md (not in this repo)`, `chapter6_opening_map_report.md`, `chapter6_opening_map_review.md` (2026-11-11)
- `map_obj_export.md (not in this repo)`, `map_manifest_findings.md` (root copies, 2026-11-11), `tew_map_export/docs/map_obj_export.md`, `map_manifest_findings.md` (repo, corrected 2026-11-14)
- `cabin_ambush_notes.md (not in this repo)` (2026-11-10)
- `nextmap.md (not in this repo)` (2026-11-06)
- `inspect_ambush.py (not in this repo)`, `export_map_obj.py`, `tango_world_offline.py`, `ew_layer_log.py` (headers)
