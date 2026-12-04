# Fly-through and chapter viewers (mapp)

Two browser viewers in `tew_map_export\flythrough\`, both Three.js r160 served from `lib/` (no downloads):
- **`index.html`**: the original fileroom page, which loads `fileroom.glb` (chapter 6 opening fileroom, 6 emissive materials, ~~30~~ → 31 KHR lights since the 2026-11-18 rebuild, MAPF-OI-38 (2026-11-24, review)). It has a guided tour, free fly and reference-view bookmarks. The character and radio code belongs to the character pipeline and is only mentioned here. The game-look grade was removed 2026-11-18.
- **`chapter.html`**: the chapter viewer. It loads any exported chapter glb through `?glb=` (required). It has orbit, top view and wireframe. The export GUI opens it.

Both share `map_lights.js` (light cap: the nearest N to the camera when the cap is below the light count, near-surface clamp, ellipsoid falloff, fan controller). The viewer only changes how the glb is shown; nothing exported is altered. [data, flythrough/README "Files"; export_chapter.md "Fly-through viewer"]

Viewer behaviour rules, set 2026-11-16 (`fileroom_review_2026-11-16.md`): do not hide exported entities to hide an anomaly; fix the exporter, or leave the entity visible and record it as an open item. Only the "Hide known anomalies" toggle hides anything, and it was off by default until 2026-11-18; it is on by default now (commit 6dcd778, user decision). [data]

## 1. Serving

- `file://` cannot load the glb (browser blocks it). Serve the folder over HTTP. [data, flythrough/README "Run"]
- **`serve.bat`** (commit `06e22e0`, 2026-11-17): port 8010, `--bind 127.0.0.1` (this PC only), opens http://localhost:8010/ after a 2 s delay; uses `py` if present, else `python`. [data, tew_map_export git]
- ~~Committed version used port 8000 and opened the browser at once; the user's working edit (8010, bind, delay) had `echo off` without `@` and a fallback `if errorlevel 9009` that never ran plain `python` (`where py` fails with errorlevel 1)~~ → fixed and committed in `06e22e0` (2026-11-17). `flythrough/README.md`, `README.md` §4 and the `index.html` file:// hint now all say 8010.
- **GUI** (`export_gui.py`): starts a `ThreadingHTTPServer` on `127.0.0.1` on an ephemeral port, root = `Command_console`, then opens `flythrough/chapter.html?glb=…`. It never binds 0.0.0.0. Output folders outside `Command_console` are refused, because one server must reach both the viewer and the glb. [data, export_gui.md]
- Chapter viewer glb choice: GUI prefers `flythrough.json` / `<package>_web.glb` (embedded, slim). If only the full glb exists it warns that URI textures are slower. [data, export_gui.md]

## 2. index.html controls and defaults

Defaults are the slider start values in the page code (`SL`, `DEF`, `MODES`, `VIEW`, `index.html`). The Game look was removed on 2026-11-18 (commit 6dcd778); the old Game values are struck through below. [data]

| control | range / type | default (2026-11-18; ~~old~~ struck) | default (Plain) | URL token | notes |
|---|---|---|---|---|---|
| Lighting | Game lights / Simple lamps / Both | Game lights | | `-lamps`, `-both` (`-game`) | Simple lamps: 5 added warm lights + camera headlight |
| Map lights | on/off | on | | | shows the KHR lights; the Cap limits them. Lights the game switched off are never enabled |
| Cap | 0–256 integer | 256 (all); ~~16~~ | | | nearest N to the camera only when N is below the light count. The fileroom's ~~30~~ → 31 lights (2026-11-18 rebuild, MAPF-OI-38) are all on at 256, so the set never changes (no shader recompiles). HUD shows visible/total, cap, clamp count |
| Bloom | on/off | off; ~~on (Game look)~~ | | | off = direct render; on = UnrealBloomPass through the composer (same tone mapping) |
| Bloom str | 0–1.5 quadratic | 0.25 | | `-b<v>` | pass constructed with 0.12 and overwritten by the slider at load |
| Bloom thr | 0.5–3.0 | 1.4 | | `-t<v>` | constructor 2.0; slider overrides |
| Glow | 0–2 | 0.75 | | `-w<v>` | multiplies lamp bulbs and emissive materials |
| Exposure | 0.125–2.0 log | 0.70 at start; ~~0.50 (Game)~~ | | `-x<v>` | ±2 stops around centre. The Lighting dropdown resets it to the mode's value (game 0.50) |
| Environment | Saveroom cubemap / Hemisphere | cubemap | | `-hemi` | cubemap = game's `saveroom_main` env, decoded |
| Env | 0–1.6 quadratic | 0.50 at start; ~~0.40 (Game)~~ | | `-e<v>` | cubemap intensity |
| Ambient | 0–2.4 quadratic | 0.60 | 0.60 | `-a<v>` | hemisphere fill; Simple lamps mode sets 1.15, Both 0.40 |
| Gain | 0.025–1.6 log | 0.35 at start; ~~0.20 (Game)~~ | | `-g<v>` | multiplies glTF light intensities |
| Look | removed 2026-11-18 | ~~Game~~ | ~~`-plain`~~ | | the Game grade (near-monochrome, green shadows, lifted blacks, vignette, grain, haze), its bloom default and its dropdown are gone. `#shot-N-look` and `#cam=...,look` no longer change anything |
| View | Tour, 1–6 | Tour | | `#shot-N`, ~~`#shot-N-plain`~~ | bookmarks at the in-game reference screenshots; switches to free fly |
| Speed | 0.2–2.5 | 1 | | | tour speed |
| Scrub / Play / Restart | | | | `#at-<n>` (n = 0–1000) | `#at-500` starts halfway, paused |
| Ellipsoid falloff | on/off | on | | `-noellipse` (hash) | section 4 |
| Clamp | on/off | on | | | 0.25 map units from static architecture |
| Fans | on/off | on | | | ~70 rpm, real elapsed time |
| Fan shadows | on/off | on | | | 512 px maps for four lights next to the fans |
| Shadow str | 0–1 | 0.35 | | `-s<v>` | split of each fan-shadow light into a shadow part and a plain twin |
| Hide known anomalies | on/off | on; ~~off~~ | | | section 4 |
| Sebastian | on/off | on | | `-noseb` | character, other pipeline |
| Dance | on/off | on | | `-nodance`, `-travel` | character, other pipeline |
| Shadows | on/off | on | | `-noshadow` | character, other pipeline |
| Radio | on/off | on | | `-noradio` | synthesised loop or `radio.ogg`/`.mp3` |

Free fly: click the view, WASD or arrows to move, mouse to look, Q/E down/up, Shift faster, Esc releases the mouse. Drag to look when pointer lock is unavailable. [data, flythrough/README "Controls"]

Camera FOV: 70 (`index.html`). Tour route: 1 unit = 1 map unit, Z-up converted to glTF Y-up as (x, z, −y). [data]

### URL tokens (index.html)
Combine freely after `#at-<n>` or `#shot-<n>`, e.g. `#shot-5-x1.4` (tokens are real values, clamped to the slider range):
`-game`, `-lamps`, `-both`, `-hemi`, ~~`-plain`~~ (removed), `-e<v>`, `-x<v>`, `-a<v>`, `-g<v>`, `-b<v>`, `-t<v>`, `-w<v>`, `-s<v>`, `-noellipse`, `-noseb`, `-nodance`, `-travel`, `-noradio`, `-noshadow`.
Other forms: `#cam=x,y,z,tx,ty,tz,fov` (game local units, Z-up); `?glb=<url>` to load another glb (default `./fileroom.glb`). [data, index.html ~line 893-925]

## 3. chapter.html controls and defaults

| control | range | default | notes |
|---|---|---|---|
| Reset view / Top view | | | ~~orbit, pan, zoom with mouse~~ superseded 2026-11-18, see the pointer-controls note below the table |
| map lights | on/off | ~~on~~ off (2026-11-18) | |
| cap | 0–256 | 16 | |
| fans / fan shadows | on/off | on | `createFanController`, strength 0.35 |
| shadow str | 0–1 | 0.35 | |
| ellipsoid falloff | on/off | on | `-noellipse` in hash or `?noellipse` |
| clamp | on/off | on | 0.25 units |
| bloom | on/off | on | |
| bloom str | 0–1.5 | 0.25 | constructed at 0.12, set to 0.25 at load |
| bloom thr | 0.5–3.0 | 1.4 | |
| glow | 0–2 | 1.00 | |
| exposure | none (no slider) | 1.05 | `window.__setExposure(v)` for tests |
| fill | on/off | on | viewer hemisphere/sun, separate from map lights |
| wireframe | on/off | off | |

Camera FOV 55. Shadow maps are enabled renderer-wide but only the lights beside fans cast. [data, chapter.html]

**Pointer controls (2026-11-18; commit 2bcb3fd in tew_map_export).** The old hint ~~"Drag to orbit · wheel to zoom · right-drag to pan"~~ is superseded by "Drag to orbit · wheel to zoom to cursor · double-click to focus · right-drag to pan". Left-drag orbits. Wheel dollies the camera and its orbit target toward the raycast hit under the cursor by the same factor, so the point under the cursor stays put; with no hit it flies along the view ray. Orbit radius is kept at or above 0.05 (the target is pushed forward at the minimum). Double-click on geometry glides the orbit target there over 0.4 s (ease in-out) to radius clamp(current, 1, 10); on empty space it does nothing. Right-drag pan scales with the radius. Reset frames the whole model; Top view looks down. Picks run only on wheel frames and double-clicks, never per frame. [code, flythrough/chapter.html]

## 4. Toggles that correct known anomalies (what they do)

All of these are viewer heuristics. The exporter keeps the data unchanged. [data, flythrough/README "Viewer-side adjustments"]

| item | what the viewer does | default | status |
|---|---|---|---|
| Hide known anomalies | hides `itembox_light` (key-locker gameplay light, blown-out disc), `sroomtrstn_light_point_6` (within 0.3 of west window glass), and untextured decal meshes (`materials/leaking/`, `materials/splatter/`, `bloodshader`) | ~~off~~ on (since 2026-11-18) | the list prints to console (`window.__anomalies`) and in the tooltip; the locker-room bar lights (`_jn_light_02b_1/_2`) are not on the list |
| Ellipsoid falloff | each point/spot light's cutoff is measured per axis (`abs(M · lVector)`, scales max/r_i); `extras.lightAxis` if present, else world-aligned axes | on | costs 3 vec4 fragment uniforms per visible light (48 at cap 16); `minRatio` 0.05; the reach test is `__ellipse.reach(name)` |
| Clamp | a visible point light closer than 0.25 units to static architecture (room shells, `func_static` brushes, plaster/ceiling/brick/tile/concrete/paint/floor) is pushed out along the surface normal | on | max move in fileroom 0.14; may catch doors and shelves (open item) |
| Fans | three `fileroom_ceilingfan_*` spin about the mount axis at ~70 rpm, real time | on | motion is not decoded in the game data (rest pose in glb) |
| Fan shadows | lights `_15`, `_8`, `_5`, `_34` (noShadows false, within 0.8 of a fan) cast a 512 px map; each is split into a shadow-casting part (strength s × intensity) and a plain twin ((1 − s) × intensity) | on, s = 0.35 | the twin sits on the fan axis about 0.9 below the blades; a viewer choice, not game data (`window.__fanDiag`) |
| Hanging-lamp spots | a downward spot above a hanging lamp is moved into the shade; reach made ≥ 1.6 × its height above the floor | always | heuristic, not decoded |
| Bulbs glow | lamp "add" materials drawn unlit and over-bright when a light is within 0.3 units; a lamp with no light there stays unlit | always | borrowing a light from a twin lamp is only a fallback for a glb with no KHR lights (`__bulbs.borrowing`) |
| West window | glass drawn as an unlit dark tint with a black panel behind | always | game shows black through the window |
| Foliage | `tex/ns_foliage00.png` on the fern, alpha test 0.5 | always | from `extract_foliage_tex.py` |
| Normal maps | GLTFLoader `normalScale.y = −1` kept (glb has no TANGENT) | always | resetting it made drawers look dented (bug 12) |

Not in the anomaly list, so always visible: the two locker-room bar lights (`fileroom_vr00_environment_st_light_jn_light_02b_1`, `_2`), whose game visibility is unconfirmed. [data, fileroom_review §4]

Stale line in `flythrough/README.md`: "Decals hidden" is listed under always-applied viewer adjustments. Code (index.html line 392, 773-774) hides decal meshes only when "Hide known anomalies" is on. [data, corrected]

## 5. Performance notes

Measured at 1200 × 800, cap 16, chapter 1 asylum hall (`__bench`, the stable figure; RAF is much lower in background tabs):
- 75 fps with bloom, 83 fps with bloom off, 92 fps with map lights off. Chapter 11 street view: 73 fps with bloom. [data, export_chapter.md "Fly-through viewer"]
- A chapter has ~~140–696~~ → 132–705 KHR lights before MAPF-OI-48 (per-chapter counts in map_export.md s.4.3; after `00e0e39` the total is 5,798 and ch9 is 482, other chapters not re-tabulated; the 140–696 range is not reproduced in the KB) (2026-11-24, review). three.js cannot compile a shader with all of them (scene renders black). The cap is what makes a chapter usable. [data]
- Cap cost (analysis 2026-11-18, `<rebuild_test>/viewer_cap/ANALYSIS.md`): three.js r160 puts the point/spot counts and shadow-light counts in each material's program cache key (`getProgramCacheKey`, `getProgram`). When the nearest-N set changes composition, each new count is a first-visit shader compile, which stalls the frame. A cap at or above the light count keeps the set fixed, so no recompiles. A fixed-slot pool was not built (gain, fan split, ellipsoid order and clamp all work per light object). Not measured in a browser. [data, code read; three.module.js ~L20870-21008, ~L21150, ~L29985]
- Chapter 8 in the GUI screenshot: 4,529 meshes, 417 materials, 4.1 M triangles. [data, export_gui.md]
- ~~Frame cap: 60 fps (`MAX_FPS`, 0 = uncapped)~~ → removed 2026-11-18 (commit 6dcd778): the page renders every display refresh. [data]
- Shadow cost: Sebastian's point-light shadow is six small renders of his mesh per frame (character side). Each fan shadow is a 512 px map. [data, flythrough/README]
- Vegetation is one `EXT_mesh_gpu_instancing` draw per mesh; the instanced glb costs 0.42 MB of buffers for 10,980 plants. [data, export_chapter.md]
- Use `__bench(n)` for timing (`gl.finish()`), not RAF. [data]

## 6. Debug hooks (window.*)

`__ready`, `__anomalies`, `__moved`, `__fanDiag`, `__fans`, `__mapLights`, `__ellipse` (`lights()`, `reach(name)`, `decayMix(k)`), `__dbg` (scene, camera, renderer, composer, THREE, gotoShot, applyViewDefaults…), `__snap(w,h,type,q)`, `__bench(n)`, `__sync()` (radio vs dance time), `__sebTime(t)`, `__lights` (`clamped`, `clampMax`, `clampMaxName`, `dropped`). chapter.html exposes `__setCap`, `__setMapLights`, `__setBloom`, `__setFill`, `__setExposure`, `__bench`, `__view`, `__snap`. [data, index.html, chapter.html, export_chapter.md]

These were used for headless checks and the `dump/stage7` and `dump/stage8b` renders. [data]

## 7. Viewer-only choices that are not game data

Everything below is a viewer decision. None of it comes from the game files, and none of it is in the glb unless marked.

| choice | value | where | why it is there |
|---|---|---|---|
| light cap | 256 in index.html (all for the fileroom), 16 in chapter.html | map_lights.js, both pages | three.js shader limit (scene black above it); changing the set costs recompiles (section 5) |
| near-surface clamp | 0.25 map units, static-architecture materials | map_lights.js | stops hot-spot plateaus on ceilings |
| fan spin | ~70 rpm | map_lights.js `rpm = 70` | visual speed; the game's keyframed motion is not decoded |
| fan shadow twin | 0.9 below the blades, on fan axis | map_lights.js | the real light 0.27 below blades gave a 2.5× offset shadow |
| fan shadow map | 512 px | map_lights.js | viewer cost |
| anomaly list | `itembox_light`, `sroomtrstn_light_point_6`, decal name regex | index.html | known bad-looking lights; hidden only by the toggle |
| lamp-bulb owner radius | 0.3 units | index.html | ownership of bulb glow |
| hanging-spot reach | ≥ 1.6 × height | index.html | heuristic |
| game-look grade (removed 2026-11-18) | was: near-monochrome, 12% saturation, green shadows, lifted blacks, vignette, grain, haze | was index.html `LOOKS`, `GradeShader` | removed; the fit notes stay in flythrough/README |
| view defaults | exp 0.70 / env 0.50 / gain 0.35 (the former Viewer look; the Game 0.50 / 0.40 / 0.20 removed) | index.html `VIEW` | chosen by eye |
| bloom defaults | 0.25 / 1.4 / glow 0.75 (index; bloom off by default since 2026-11-18, was on), 0.25 / 1.4 / 1.00 (chapter, on) | index.html, chapter.html | viewer look |
| bookmarks 1–6 | camera positions of reference screenshots | index.html `SHOTS` | match in-game views (chosen by hand) |
| ellipsoid min ratio | 0.05 | map_lights.js | avoids zero-length axes |
| FOV | 70 (fileroom), 55 (chapter) | index.html, chapter.html | viewer |
| chapter exposure | 1.05 fixed | chapter.html | viewer |
| frame cap | none (was 60 fps) | index.html | removed 2026-11-18 |
| Sebastian placement, dance clip, radio loop, shadows | constants `SEB`, `SHADOW`, `RADIO` | index.html | character-side, see the character pipeline |

## 8. Known limits of the viewers

- Light volumes: the viewer approximates per-axis falloff. The axis frame of `lightRadius` (vs entity axes or `light_orientation`) is unverified for 37 lights. Yawed lights (about 1,835) swap x and z extents until glbs are rebuilt with `extras.lightAxis`. [data, fileroom_review §6; light_format]
- glbs built before `extras.lightAxis` existed ~~(all but a rebuilt fileroom) use world-aligned axes. The fileroom glb must be rebuilt with the next export change.~~ → all 14 chapters were re-exported and `fileroom.glb` rebuilt on 2026-11-18 (every light has `extras.lightAxis`; MAPF-OI-38 closed) (2026-11-24, review). [data, fileroom_review "Remaining"]
- Fly-through route for chapters is not generated (room-scale planner only). ~~`_web.glb` for chapters 1 and 8 and the fileroom route were not regenerated after 11-16.~~ → ch1/ch8 `_web.glb` regenerated 2026-11-18 (MAPF-OI-49 closed); the chapter-scale route is still not generated (2026-11-24, review). [data, fileroom_review "Remaining"]
- `_web.glb` lights and emission: the web glb was built without `--lights` and `--emission` until e5d3ea8 (MAPF-OI-49), so the viewer showed no map lights for those chapters. Since e5d3ea8 the flythrough step passes the same flags as the chapter glb; ~~ch1 and ch8 need a `--flythrough` rebuild to pick this up~~ → ch1 and ch8 were rebuilt and verified 2026-11-18 (ch1 455 lights / 30 emissive materials, ch8 291 / 15; MAPF-OI-49 closed) (2026-11-24, review). [code, export_chapter.py gltf_optional_args]
- Pale-blue shards and green triangles in the chapter 9 render (stage 8 asked about them): no result recorded. [assumption: unresolved]
- Viewer look is not game-accurate. The fitted Game grade was removed 2026-11-18; view 3 was darker than the game even with it. [data, flythrough/README "Reference views"]

## Sources

- `tew_map_export/flythrough/README.md` (2026-11-16; defaults and Game look updated 2026-11-18, commit 6dcd778), `index.html` (1014 lines), `chapter.html` (386 lines), `map_lights.js` (612 lines), `serve.bat` (committed and working-tree versions via `git show`/`git diff`)
- `tew_map_export/flythrough/README.prev3.md`, `README.prev4.md`, `README.prev6.md` (history; not read in full)
- `tew_map_export/docs/export_chapter.md` ("Fly-through viewer", "Renders"), `docs/export_gui.md`
- `tew_map_export/README.md` §4 Step 7 (stale values noted in map_export.md §9)
- `$KB/history/claude_project/fileroom_review_2026-11-16.md`
- `git -C tew_map_export log` for commit attribution (`170f6a7` for the 60 fps cap)
