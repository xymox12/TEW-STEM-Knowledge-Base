# Layers, map state, hide controllers, variant entities, and the layer logging tool

Summary. Layers are the engine's section and state selector. A package record only exists in the running game while
one of its layers is active (`entitysource.md` 5). Active layers change through `dev/volume/layer_jump` volumes and
script. Entities can be hidden by `idTarget_HideController`, which targets a numeric id (entity index + 3503). State
variants (`_break`, `_open`, `_closed`) are separate entities. A save's layer list is the active set **at the moment
of saving** and is not the live set later. The layer logging tool (`ew_layer_log.py`) patches the running game to print
layer transitions and to dump layers, entities and the player position.

Evidence tags: [data], [static] (exe), [in-game], [assumption], [open].

## 1. Layers as the section selector

- Each entity record carries its layer names (prefix block, `entitysource.md` 2). Layers are path-like:
  `mapcontrol/fort/field_b`, `mapcontrol/saveroom_control/saveroom_base`, `stage/st01e/gamedesign05_02` [data].
- Chapter 6 has 94 layers in its entity table and 18 `dev/volume/layer_jump` entities (sections). Prefixes: `p03asrmst_...` (1),
  `st12_gd_dev_dev_...` (7), `st21_gd_dev_dev_...` (10) [data, nextmap; layer_logging].
- Layer-jump volume output (exe string `"%s changing layers:"`, then `activated` and `deactivated` lines) gives the **change**
  made by that volume, not the full active set. Layers the volume does not mention are left alone [static, layer_logging].
- In-game registry: `gameLocal+0x318`, entry stride `0xA8`, name pointer at `+0x08`. It **accumulates** names as layers
  activate; it is not a manifest of the whole chapter. At chapter 6 start it showed only six layers
  (`mapcontrol/saveroom_control/...`, `mapcontrol/fort/...`) [in-game, layer_logging].

## 2. Chapter-start layers and the save record

- Chapter start: `nextmap root/chapter/Losing_Grip_on_Ourselves player_start "" 0`. The chapter-start record in
  `SLOT5\inventory.zwei` has **zero** layers. The start layers are therefore set by the map's own start logic, not by the
  save [data, nextmap; in-game].
- The engine's layer list at start (registry, section 1) has six entries. The save record has none. The two readings
  are not reconciled [open].
- A save in a given area records the layers of that area (`inventory.zwei`, `save_zwei.md` 1). That list is the
  authoritative set for that moment [data, layer_logging].

## 3. Variant entities (state as separate entities)

- Some states are separate entities with their own names: `..._break`, `..._open`, `..._closed`. Example:
  `fort_prop_pre_gondola_1_gondra_break` (`idTarget_Count`, 8 `gondra*` names) [data, pkg_entities_format 5].
- Chapter 6 counts in the package: 63 `_break`, 84 `_open`, 1 `_closed`. Only 29, 44 and 1 of them are in the mid-chapter save
  [data].
- Which variant is live is decided by the layers and by script. The rule is not fully traced [assumption].
- The second transform (`entitysource.md` 4a) is the spawn or open/closed pose of a door or gate; its exact role is [open].

## 4. HideController

- `idTarget_HideController`: script-driven hiding of other entities. 76 records in chapter 6 [data, pkg_entities_format 5].
- Target ids: **HideController target id = entity index + 3503**. Example: `srmbxmn_hide_controller_boxmanset` hides the 11
  `fort/transition` boxman records [data, fileroom_review 2026-11-16]. The index base (which table order) is not documented in
  the sources [open].
- Policy (user, 2026-11-16): do not hide exported entities in viewers to mask anomalies; fix causes in the exporter, and keep
  unexplained entities visible and recorded as open items [data, fileroom_review].

## 5. The save's layer list is not the live set

- The `inventory.zwei` list is what was active when the save was made. Later transitions change it and it is not updated [data].
- Absence from a save does not mean absence in game. Example: `fileroom_body_ng` carries `saveroom_base`; it is not layerless
  (correction, fileroom review). In chapter 6, 1,462 of the 1,579 package-only placements were in layers not active at save
  time [data, pkg_entities_format 8].
- `--dump-layers` lists every layer a section has touched since load; it cannot list a section you have never visited [in-game, layer_logging].
- Placement and light exports do not filter by layer unless `--layer` / `--split-by-layer` is given [data, fileroom_review].

## 6. nextmap and layer arguments (engine behaviour)

Full guide: `nextmap.md (not in this repo)`. Key engine facts [in-game]:

| Rule | Effect |
|---|---|
| `nextmap <map> <checkpoint> <layers> <worldIndex>`; all four arguments required | fewer arguments print the syntax line and do nothing |
| layers are comma-separated, one quoted argument | a space-separated list becomes one invalid name; the retail build crashes with `Memory corruption before block!` |
| `0` as the layers argument | a layer literally named `0`; the map loads with no geometry (void) |
| `""` (empty) | normal starting layers for maps that use them; chapter 6 start uses `""` |
| `nextmap` restores geometry and layers, not state | scripted enemies, one-time triggers and puzzle flags are not restored |
| `nextmap` needs a running map | at title it prints `nextMap only works if a map is running!` |
| `teleportCam x y z yaw pitch` | exe handler `0x1408CDE30` needs 5 argument tokens; resolves the local player with `0x140916030`, which returns null unless `[localClient+0x57] & 0x40`; then silent no-op. No ground snap [static, in-game] |
| `teleport <name>` | jumps to a live entity by targetname; "entity not found" means its layer is not active |

Early copy usage (`<live install>\Command_console\nextmap.md`, 2026-11-05) disagrees on the layer separator, the second argument and a two-step jump. Those claims are kept, marked, in [experiments/early_investigations.md](../experiments/early_investigations.md) section 4; the rows above are the ones to use.

## 7. Layer logging tool: `ew_layer_log.py (not in this repo)`

Why it is needed: the retail build prints layer transitions only to the on-screen console. `idCommonLocal` owns an
`idLogFileWriter` (at `EvilWithin.exe+0x2258C68`); its constructor zeroes the enabled byte, and **nothing registers it** as
a print listener (`RegisterPrintListener` at `0x140D47F00` has one caller, the console sink in `idConsoleLocal::Init`).
So `logFile`, `logFile_SystemRunning` and `logFileName` are set but produce no file [static].

Modes:

| Command | Effect |
|---|---|
| `python ew_layer_log.py` | patches the running game (writer into the listener list; `logFile = 2`; `g_debugLayers = 1`) |
| `--check` | reports what it sees, including the `log file` path (read it, do not guess) |
| `--undo` | removes the patch (optional; the patch also disappears when the process exits) |
| `--dump-layers [--prefix X]` | layer names from the registry, plus a quoted list for `nextmap` |
| `--dump-entities [--prefix X]` | entities that exist now (`gameLocal+0x68`, name at `entity+0x08`); the list grows as the map streams |
| `--where` | player physics origin (feet), from entity slot 0, `[entity+0x2B8] -> physics`, `[physics+0x58] -> state`, `+0x18`; this is what `teleportCam` consumes, not the eye position |
| `--save-info [--slot SLOTn]` | parses `inventory.zwei` without the game; prints map, spawn, active layers and a ready-to-run `nextmap` line |

Patch writes (RVA; ASLR on, base looked up each run) [static]:

| Address | Value | Role |
|---|---|---|
| `0x09C9D2A8` | `writer` | listener list head |
| `0x02258C70` | old head | writer `next` (written before head) |
| `0x02258C78` | 1 | writer enabled |
| `0x02258C7C` | 1 | writer threshold |
| `0x0226BF78` | 2 | `logFile` (write and flush each line) |
| `0x0226BFF8` | 1 | `logFile_SystemRunning` |
| `0x09C5BD18` | 1 | `g_debugLayers` (cvar value at `+0x28`) |

Why the direct write: console `set` is gated in retail. `Cvar_SetValue` returns when `production < 4` and the cvar lacks flag
`0x10`; `g_debugLayers` has flag `0x2`, production is 3. `set g_debugLayers 1` echoes but changes nothing [static, in-game].
Do not raise `production` (writing 4 to `+0x9C9EE40` unlocks `set` but destabilises the game) [in-game]. Registry note (2026-11-24, review): CON-02 is closed (2026-11-20), and its record says the separate write of `production = 2` also crashed (TEX-T37); the two writes are different, both unsafe in game.

Messages (the three format strings):

| Call site | Format | Register |
|---|---|---|
| `0x140974ADF` | `"%d: layer '%s' activated\n"` | r9 = layer name |
| `0x14097612C` | `"%d: layer '%s' deactivated\n"` | r9 = layer name |
| `0x140C7AEE5` | `"%d: '%s' changing layers:\n"` | r9 = volume name |

The layer prints are guarded by the cvar: `level = (g_debugLayers >= 1) ? 1 : 0`; `idLib::Printf(level)` returns at level 0 [static].

Output location: `Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log` on this install (take the path from `--check`).
The file appears after the first level-1 print. ~~On clean exit `Close` renames it under `..\logs\qconsole.log` [in-game].~~ → the rename target is unsettled: CON-04 is `open - contradiction` in open_items.csv (install `logs\` versus Saved Games `logs\`; live_tools.md, console.md s.6) [open] (2026-11-24, review).

Caveats: run from an elevated prompt if the game is elevated; pass `--pid` if several `EvilWithin.exe` run; the tool uses
`ReadProcessMemory` / `WriteProcessMemory` and some endpoint security flags that pattern; no code injection [in-game].

Dead end: `layer_forceAllMapLayersToLoad` is registered as a cvar with one reference (its own registration). Nothing reads it,
so setting it does nothing, even by direct write [static]. Negative result.

Build note: the RVAs are from the build the tool was written against. The build is not stated in the source; the KB
convention names the Epic build (39,395,328 B, 2025-02-25) [assumption]. Recorded in `registries/_parts/mapf__exe_addresses.csv`. The tool itself is in use in game (`--where` gave the chapter 6 live position, [in-game], live_tools.md), so its addresses hold on the user's install; only the build identification stays [assumption] (2026-11-24, review).

## 8. Open items

- Start-layer discrepancy: save record zero layers vs registry six layers (section 2).
- Variant selection rule (section 3); second transform role.
- HideController index base (section 4).
- Whether `inventory.zwei` layers always match the live set at save time.
- Whether `ew_layer_log.py` addresses match the Epic build (section 7). ~~open~~ → works in game on the user's install (live_tools.md); the build is still not stated in the source (2026-11-24, review).

## 9. Layers in the placement filter (as coded, 2026-11-17)

- The map exporter's placement code reads layers for one thing: a record is dropped when any of its layers contains `faveroom` (`build_placements.py`). It does not check layer state, does not hide records by layer, and does not use the save's layer list.
- Measured: 0 records dropped by the layer rule in the 14 packages (`ent_compare/REPORT.md`, stage A).
- The package layer list is authored per record (entitysource.md s.5). Layer activity at runtime (sections 1-5 above) is not reproduced by the exporter; it places every record that passes the filter in map_export.md s.5.1.

## Sources

- `layer_logging.md (not in this repo)` (2026-11-06; registry, patch, messages, caveats)
- `nextmap.md (not in this repo)` (2026-11-06; arguments, layers, teleportCam, chapter 6 volumes)
- `ew_layer_log.py (not in this repo)` (tool, modes)
- `tew_map_export/docs/pkg_entities_format.md` (variant entities, HideController, layers, 2026-11-14)
- `tew_map_export/docs/light_format.md` (no layer content; checked only)
- `history/claude_project/fileroom_review_2026-11-16.md` (HideController index, policy, layer correction)
- `history/claude_project/save_free_entities_finding.md`, `stage5_agent_prompt.md` (save layer and chapter-6 notes)
