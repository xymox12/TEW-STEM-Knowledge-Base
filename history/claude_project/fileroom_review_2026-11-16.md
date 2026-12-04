# Fileroom review vs in-game screenshots (2026-11-16)

Scope: chapter 6 opening saveroom (file room, fan room, key-locker room), `flythrough/fileroom.glb` (`--center=-4.5,7.1,0 --radius=12`, no layer filter). Working files: `Command_console/dump/review_fileroom/` (inventory_*.csv, layers_report.md, scale_report.md, fans_report.md, verify_report.md, fix_notes.md, ellipse_order_test.mjs, scripts).

**Status:** committed as `a785cd1`, `f62a7ce` and `d16fb27` (author `tew_map_export`):
- `a785cd1`: lightCenter placement and falloff decay
- `f62a7ce`: scale fix, ceiling fans, fly-through lighting rework
- `d16fb27`: ellipsoid light falloff

All 14 chapters were rebuilt and validated, and `fileroom.glb` was rebuilt. Generated files are gitignored. Not committed: the user's own `flythrough/serve.bat` edits, and the untracked backups `*.prev3`–`*.prev6`. The user looked at the result and judged it "looking pretty good".

**Policy (user, 2026-11-16): don't hide exported entities in the viewers to mask anomalies.** Fix causes in the exporter. Where the cause is unknown, leave the entity visible and record it as an open item. Known anomalies are hidden only by the "Hide known anomalies" toggle (default OFF): `itembox_light`, `sroomtrstn_light_point_6`, and the leaking/splatter/bloodshader decals.

## 1. Scale bug: fixed
- `build_placements.py` matched `scale = {...}` anywhere in the decl, including `inertiaScale`. Now `render_scale_from_decl` reads only the scale in `renderModelInfo`.
- 66 IV stands (bg0130) and 50 haystacks (bg0530) are now 1×. Sunflowers (1.8×) and sky domes (10×) are unchanged.
- Genuine render scales that the old regex hid now apply:

| Records | Scale | Resulting size |
|---|---|---|
| notes (137) | 2× | ~21×14 cm |
| upgrade items (160) | 0.7–1.5× | — |
| trap parts (58) | 1.25× | — |
| bus cars (14) | 2× | ~8.4 m; to eyeball |
| break cars (26) | 1.2× | — |
| test key items (6) | 0.5× | — |

- The user confirmed the IV stand is right.

## 2. Ceiling fans: fixed
- `tngFuncKeyframed` records are kept when their name or model matches `ceilingfan`. That gives 3 per chapter in the 12 saveroom packages.
- They spin (about 70 rpm), with a toggle. The user confirmed this.
- **Fan shadows:** only non-`noShadows` lights cast them (`_15` and `_8` omni for the ceiling, `_5` and `_34` spots for the floor).
  - Viewer workaround: each light is split into an unshadowed original (1−s) and a shadow twin on the fan axis, 0.9 below the blades. The real light, 0.27 below the blades, gave a 2.5× offset shadow.
  - "Shadow str" sets s (default 0.35). The twin's position is a viewer choice, not game data.
- The window/fern-room fan (`_1`) has no lamp, and its only light `_12` is `noShadows`, so it gets no shadow. This matches the game.
- The fan is about 2.2 m in diameter at scale 1. Still to eyeball.

## 3. Borrowed lights: removed
- Borrowing now runs only for a glb with no KHR lights. 6 bulbs, including the file-room desk lamp, no longer glow.

## 4. Locker-room ceiling bar lights (open; keep visible)
- `fileroom_vr00_environment_st_light_jn_light_02b_1/_2` are on `saveroom_fileroom`, in QUICKSAVE and at ceiling height, but not visible in game.
- Only `fileroom_vr00_change_color` references them.
- In-game test: `ew_layer_log.py --dump-entities --prefix fileroom_vr00_environment_st_light`.

## 5. Viewer lighting controls

| Control | Range | Default |
|---|---|---|
| Exposure | 0.125–2, log | 0.5 |
| Env | 0–1.6 | 0.4 |
| Gain | 0.025–1.6, log | 0.2 |
| Ambient | 0–2.4 | 0.6 |
| Bloom str | 0–1.5 | 0.25 |
| Bloom thr | 0.5–3.0 | 1.4 |
| Glow | 0–2 | 0.75 |

- URL tokens: `-x -e -g -a -b -t -w -s -noellipse`.
- File-room camera: 70° vertical FOV (`index.html` lines 176 and 419). The chapter viewer uses 55°.

## 6. Ellipsoid light falloff (`d16fb27`)
- idTech light volumes are per-axis (`lightRadius` x,y,z). The glTF range is a sphere of the max radius, so lights left round patches on ceilings. Example: `light_point_12` in the window room had a vertical reach of 0.77, which is now 0.40.
- 4,521 of 5,764 lights have a max/min radius ratio above 1.3.
- `createEllipseFalloff` (`map_lights.js`) patches lit materials so the cutoff is measured in each light's own ellipsoid. The uniform order replicates three r160 WebGLLights, and this was tested in node at caps 16, 8 and 0 with the shadow twins.
- Toggle "Ellipsoid falloff" is on by default.
- `tew_lights.py` now writes `extras.lightAxis`, but current glbs lack it until rebuilt. Until then the viewer assumes world-aligned axes: the vertical extent is exact, but the x/z extents of yawed lights (about 1,835) are swapped.
- Unverified: whether `lightRadius` is in the entity axes or the axes combined with `light_orientation` (37 lights differ).

## Remaining
- Rebuild the chapters and `fileroom.glb` to pick up `extras.lightAxis`. Do it with the next export change.
- The bar-light test in game.
- Eyeball the 2× bus and the fan size.
- The clamp's architecture test could catch doors and shelves (max move 0.14; it has a toggle).
- `*_web.glb` for chapters 1 and 8, and the fly-through route, were not regenerated.
- Next stage: characters (`claude/stage9_character_agent_prompt.md`).

## Layers / state, general
- Neither placement nor light export filters by layer unless `--layer` is passed.
- The save's `world` layer list is not the live set. Absence from the save doesn't mean absence in game.
- `srmbxmn_hide_controller_boxmanset` hides the 11 `fort/transition` boxman records. HideController target ids = entity index + 3503.
- Correction: `fileroom_body_ng` carries `saveroom_base`; it is not layerless.
