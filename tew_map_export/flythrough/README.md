# Chapter 6 fileroom fly-through

Three.js viewer for the opening fileroom (`fileroom.glb`, textures at half
resolution, embedded, with 6 emissive materials and 30 `KHR_lights_punctual`
lights). Works offline: Three.js r160 is in `lib/`.  `fileroom.prev2.glb` is
the previous light-free/emissive-free scene, kept for comparison.

## Run

Browsers will not load the `.glb` from a page opened as `file://`, so serve the
folder:

- double-click `serve.bat` (serves on 127.0.0.1:8010 and opens http://localhost:8010), or
- in a PyCharm terminal: `cd ...\Command_console\dump\flythrough` then
  `python -m http.server 8010 --bind 127.0.0.1`, and open http://localhost:8010

## Controls

- Chapter viewer (`chapter.html`): left-drag orbits; right-drag pans, at a speed that scales
  with the orbit radius, so it stays usable after zooming. Wheel zooms toward the point under
  the cursor: the camera and its orbit target dolly toward that point by the same factor (a
  hit keeps the point under the cursor). Where nothing is hit, it flies along the view ray.
  Double-click on geometry glides the orbit target to that point over 0.4 s (ease in-out) to
  a radius of clamp(current, 1, 10); double-click on empty space does nothing. Reset frames
  the whole model; Top view looks down. Picks run only on wheel frames and double-clicks.
- Guided tour: Pause/Play, Restart (also starts the dance and the radio over,
  in time with each other), scrub bar, speed. The camera follows a route
  through the archive, main hall and key-locker room and turns towards points
  of interest. At the end of the route it cuts back to the start and loops;
  the dance and the music keep going.
- Free fly: click the view, then WASD / arrows to move, mouse to look, Q/E
  down/up, Shift faster, Esc to release the mouse. Drag to look if pointer
  lock is unavailable.
- Lighting: Game lights (the decoded idLights, default) / Simple lamps (5
  added warm lights plus a camera headlight) / Both. **Map lights** (default
  on) shows the KHR lights. The **Cap** box (default **256** = all) limits them
  to the nearest N to the camera (0-256). Lights the game switched off are never
  enabled. With the default cap all 30 fileroom lights are on and the set never
  changes, so three.js does not recompile its shaders. A cap below the light
  count moves the set as the camera moves; each new point/spot count is then a
  shader compile, which is why chapters were slow. The HUD shows visible / total
  lights, the cap and the clamp count.
- **Bloom** adds the `UnrealBloomPass` to the viewer render (default **off**: the
  plain render has no bloom; on, the frame goes through a composer with the same
  tone mapping; radius 0.4, threshold 2.0 so only true HDR highlights bloom).  **Bloom str** is a quadratic
  slider, strength 0 to 1.5 (default 0.12, fine steps near 0).  **Glow** (0 to 2,
  default 0.75) multiplies the lamp-bulb meshes and the emissive materials together.
- Slider scales (the number next to each slider is the real value; the middle of
  each slider is the default): **Exposure** logarithmic 0.125-2.0 (default 0.50),
  **Env** quadratic 0-1.6 (0.40), **Ambient** quadratic 0-2.4 (0.60), **Gain**
  logarithmic 0.025-1.6 (0.20).  Starting values after load: Exposure 0.70, Env 0.50, Gain 0.35 (the former Viewer look; the Game look was removed 2026-11-18).
  (Before: Exposure 0.2-4 linear default 0.80, Env 0-3 default 0.80, Gain 0.1-4
  default 0.20, Ambient 0-2 default 0.60.)
- Lights use the game's own placement (`lightCenter`) and falloff
  (`falloffExp` → three.js `decay`, clamped 0.5-4).  A visible point light
  that is still within 0.25 units of static architecture (room shells,
  `func_static` brushes, plaster / ceiling / tile / brick / floor materials) is
  pushed out along the surface normal by `map_lights.js` (toggle **Clamp**,
  default on).  Lamp and fixture meshes, fans, furniture and the light's own
  prop are never used.  `__lights.clamped` counts the moves, `__lights.clampMax`
  / `clampMaxName` give the largest, and the console logs each new maximum; no
  light helpers or markers are drawn.
- **Ellipsoid falloff** (toggle, default on; URL token `-noellipse`, also
  `?noellipse` in `chapter.html`).  The game's light volumes are per-axis
  (`lightRadius` x,y,z) but the glb range is one sphere (max radius), which lit
  surfaces the game light never touches (round patches on ceilings).  Lit
  materials are patched (`onBeforeCompile`) so each point/spot light's cutoff
  window uses `|M * lVector|`, M = per-axis scale max/r_i along the light's axes
  (`extras.lightAxis`, else world-aligned), uploaded per frame as a mat3 array in
  three's own light order; the 1/d^decay term keeps the true distance
  (`__ellipse.decayMix(1)` changes that).  `__ellipse.lights()` lists every
  light's scales; `__ellipse.reach('fileroom_vr00_light_point_12')` gives the reach
  up / down / x / z (0.40 up, was 0.77).  Costs 3 vec4 of fragment uniforms per
  visible light (48 at cap 16).
- **Fans** (default on) spins the three ceiling fans (`fileroom_ceilingfan_*`)
  about their vertical mount axis at about 70 rpm, using real elapsed time so
  the speed does not depend on the frame rate.  **Fan shadows** (default on)
  gives the game's shadow-casting lights next to a fan (glb extra
  `noShadows = false`, within 0.8 units of the fan: `fileroom_vr00_light_point_5`,
  `_15`, `_34`, `_8`) a 512 px shadow map; the fan blades cast and the room
  meshes in reach of those lights receive, so the blades throw moving shadows.
  **Shadow str** (0-1, default 0.35) splits each of those lights into a
  shadow-casting part (strength x intensity) and a non-shadow twin
  ((1 - strength) x intensity), so total light is unchanged.  The omni lights
  `_15` / `_8` hang 0.26 below the blades and off the fan axis, which made the
  ceiling shadow 2.5-2.7x the fan; their shadow twin sits on the fan axis lower
  down (about 1.5x).  `window.__fanDiag` lists the numbers.  Lights flagged `noShadows = true` never cast.  Sebastian's desk-lamp shadow
  (**Shadows**) is separate and unchanged.  Both fan toggles also exist in
  `chapter.html` (shared code in `map_lights.js`, `createFanController`).
- **Hide known anomalies** (default **on** since 2026-11-18; was off) hides two real exported lights that
  look wrong here: `itembox_light` (key-locker gameplay light, blown-out disc)
  and `sroomtrstn_light_point_6` (within 0.3 units of the west window glass),
  plus any untextured decal meshes (materials `leaking/`, `splatter/`,
  `bloodshader`; none in fileroom.glb, but they are listed if present).
  Switch it off to show everything exported.  The list is printed to the
  console on load (`window.__anomalies`) and in the toggle's tooltip.  The
  locker-room ceiling bar lights (`..._jn_light_02b_1/_2`) are not in this list.
- Frame rate: no cap. The page renders every display refresh (the former 60 fps
  cap, `MAX_FPS`, was removed 2026-11-18). Movement speed does not depend on the frame rate.
- Environment: Saveroom cubemap (the game's env map, decoded) or Hemisphere
  fill; Env sets the cubemap strength, Ambient the hemisphere.
- View: Tour, or 1–6 to jump to the spots of the in-game reference
  screenshots (switches to free fly).
- Sebastian: shows/hides the player character by the CRT desk in the main
  hall (URL token `-noseb` hides him).
- Dance: he dances (when `sebastian_dance.glb` is present); off = standing,
  arms down. URL tokens `-nodance` (start standing) and `-travel` (the clip
  with the actor's root travel instead of dancing on the spot).
- Shadows: Sebastian's soft contact shadow and his cast shadow from the desk
  lamp (URL token `-noshadow` starts with them off).
- Radio: an invisible, positional music source beside him (the status next
  to it says loading / click to start / playing). URL token `-noradio`
  starts with it off.
- Start screen: browsers may hold sound back until a click or key press.
  Only when that is the case (and the radio is on) the page opens with a
  Start button over the first frame and the tour waits behind it; one click
  or key press starts the tour and the radio together. It does not appear
  when the browser already allows sound for the page (Firefox: padlock >
  Autoplay > Allow Audio and Video; Edge: `edge://settings/content/mediaAutoplay`
  > Allow; Chrome only via the `--autoplay-policy=no-user-gesture-required`
  launch flag), or with `-noradio`.
- URL: `#at-500` starts the tour halfway, paused; `#shot-4`;
  extra tokens `-lamps`, `-both`, `-hemi`, `-e0.4` (env), `-x0.5`
  (exposure), `-a0.6` (ambient), `-g0.2` (gain), `-b0.12` (bloom strength),
  `-w0.75` (glow), `-s0.35` (fan shadow strength).  Tokens are real values, not
  slider positions, and are clamped to the new slider ranges; `#cam=x,y,z,tx,ty,tz,fov`.

## How it was made

- `fileroom.glb`: `tew_gltf_export.py --center=-4.5,7.1,0 --radius=12
  --texture-mode embed --emission textures/emission.json --lights lights.json`
  (axis rows, mip-1 textures), then `slim_glb.py 960 512`
  (diffuse JPEG <= 960 px, normal/emissive PNG <= 512 px).  `fileroom.prev2.glb`
  is the previous 49.15 MB scene with no lights/emissive.
- Route: geometry sliced at body height into a 5 cm floor grid, A* between
  waypoints with >= 0.15 unit clearance, decimated to 0.3 units, spline
  smoothed in the page. Coordinates in the page are the game's local map
  units (Z-up) converted to glTF Y-up as (x, z, -y).

## Reference views (the Game look was removed 2026-11-18)

- The former **Look → Game** grade (a fit to in-game screenshots) and its `#shot-N-plain` / `-plain` tokens were removed on 2026-11-18. The fit notes below are kept as history.
- The fit compared luminance percentiles (5/25/50/75/95, HUD and character masked out) between the game screenshots and the same views here.
  - Views 4 (desk and CRT) and 5 (reception) match the game's median within 0.01.
  - View 6 is slightly bright.
  - View 2 was too bright because a light lit the window bars; that light is now off and the window is black (not re-measured since).
  - View 1 was too dark with the old light-free glb; stage 8b's decoded lights
    now light the table and hanging lamp (the before/after screenshots use it).
  - View 3 is still darker than the game, which lights the key-locker room more
    evenly than the decoded lights do.
- **View 1–6** puts the camera at the spot of each reference screenshot. It switches to free fly, so you can look around from there.
- URL shortcuts:
  - `#shot-4` jumps to view 4. It combines with `-x0.5` (exposure), `-e0.4`
    (env) and `-g0.2` (gain).
  - `#cam=x,y,z,tx,ty,tz,fov` places the camera freely, in game local units (Z-up).

## Viewer-side adjustments

The page applies these at load time.  The glb now carries the decoded lights
and emissive materials; the page applies the light cap (default 256 = all) and the clearance
clamp; the known anomalies are hidden by default (**Hide known anomalies**, on; switch it off to show them).  Each was checked against the in-game screenshots.

- **Decals hidden**: `materials/leaking/*`, `materials/splatter/*`,
  `*bloodshader*` have no readable texture and rendered as solid grey/red
  sheets over the walls and floor.
- **Normal maps**: GLTFLoader's `normalScale` (y = -1, needed because the
  glb has no tangents) is kept. Resetting it made the cabinet drawers look dented.
- **Known anomalies** (hidden by default; the toggle shows them):
  `itembox_light` (key lockers, a gameplay light) and any light within 0.3
  units of the west window glass (`sroomtrstn_light_point_6`).
- **Hanging lamps**: a downward spot whose origin sits above a hanging lamp is
  moved into the shade, and its reach is made ≥ 1.6 × its height above the floor.
- **Window**: the west window glass is an unlit dark tint with a black panel
  behind it (the void outside); other glass is less reflective.
- **Bulbs glow**: the lamps' "add" materials are drawn unlit and over-bright
  when a light is within 0.3 units. Borrowing a light from an identical lamp
  model is now only a fallback for a glb with no KHR lights (`__bulbs.borrowing`);
  with the lights in the glb, `__bulbs.borrowed` is empty and a lamp without a
  light inside 0.3 units stays unlit.
- **Foliage**: `tex/ns_foliage00.png` (colour + cut-out mask, made by
  `extract_foliage_tex.py`) is applied to the fern with alpha test 0.5.

## Files

- `index.html`: the viewer.
- `map_lights.js`: shared KHR-light cap (nearest N to the camera when the cap is
  below the light count; also used by `chapter.html`).
- `chapter.html`: the chapter viewer. Map lights are off by default (the cap, when
  turned on, is 16).
- `fileroom.glb`: the scene (lights + emissive); `fileroom.prev2.glb` is the
  previous light-free scene.
- `env/`: the saveroom cubemap faces.
- `tex/`: the foliage texture.
- `sebastian_dance.glb`: the rigged character with baked dance clips (copy
  of `tew_character_export`'s `dump\characters\out\sebastian_dance.glb`, made
  by its `scripts\retarget_bvh.py`). Optional; loaded first.
- `helper_rules.json`: the game's limb-helper rules (copy of
  `dump\characters\rig\helper_rules.json`, made by `tew_character_export`).
  Optional, git-ignored; used for the standing pose.
- `sebastian.glb`: the rigged character without animation (copy of
  `dump\characters\out\sebastian_rigged.glb`). Optional: used when there is
  no `sebastian_dance.glb`; with neither, the page runs as before and the
  checkboxes are disabled.
- `radio.ogg` / `radio.mp3`: optional music of your own for the radio
  (git-ignored). Without one the page synthesises a loop.
- `lib/`: Three.js r160 plus the addons it uses: loaders, controls, and postprocessing for the Bloom option.

## Sebastian

The player character from the separate `tew_character_export` repo is placed in
the main hall at map position (-4.06, 4.36), on the floor, facing south (towards
the camera route), 0.61 units off the route with 0.64 clearance from furniture
(moved from (-4.3, 4.2), which had 0.38, to give the dance room: the in-place
clip reaches about 0.3 from his centre).
Same units as the map (1 glTF unit = 1 map unit), so no scaling. He's posed with
the rig's own hinge axes (`rig/hinges.json`): both upper arms rotated 43° to
bring the arms down from the bind A-pose. Skinned meshes have frustum culling
off, because their bind-space bounds would otherwise cull them wrongly. Change
position, facing or pose in the `SEB` constant in `index.html`.

### Dance

Standing pose on the game's stored skeleton: the weighted limb helpers
(`sup_upperarm_00/01`, `sup_elbow`, `sup_forearm_00/01`, `sup_knee`) are moved
by the game with rules from Sebastian's `pl0000.md6` `expressions` table (each
takes a share of a reference joint's twist and swing). The page applies them
from `helper_rules.json`, the table parsed by `tew_character_export`
(`scripts/helper_rules.py`), with the same code as that repo's viewer. Without
the file it falls back to `SEB_FOLLOW` (helpers rigidly follow their limb).
The baked dance already contains the helper motion.

`sebastian_dance.glb` carries two clips baked from a BVH mocap clip (the Bandai
Namco Research motion dataset, `dataset-1_dance-short_normal_001.bvh`, 63 s,
non-commercial licence; see the character repo's README "Dance"):
`dance_inplace` (default) and `dance` (with the actor's root travel, a path
about 1.0 x 0.4 map units centred on his spot; it can clip the desk, so it is
opt-in with `-travel`). Three.js `AnimationMixer` plays the clip in a loop; it
advances only while he is visible. Unticking Dance stops the clip and restores
the standing pose (bind pose + arms down). `window.__sebTime(t)` jumps the clip
to `t` seconds (used for headless checks).

### Shadows

Only Sebastian has shadows; the room still casts none, so its look is
unchanged. Two parts:

- Contact shadow: soft radial patches on the floor under his pelvis and each
  foot (oriented heel to toe). They fade and spread as a foot lifts, and the
  pelvis patch darkens as he crouches. They are drawn without lighting, so
  they show in every lighting mode.
- Cast shadow: at load the page picks the visible game light that lights him
  most (in game lighting, the CRT desk lamp `fileroom_vr00_light_point_38`,
  0.43 away) and turns its shadow map on (PCF, 512 px, radius 4). Sebastian
  casts, every room mesh receives, nothing else casts, so a point light costs
  six small renders of just his mesh per frame. His silhouette falls across the
  floor and up the shelves behind him; it is subtle (about 12% darker at most)
  because other lights still reach that area. In the Lamps-only lighting mode
  that light is off, so only the contact shadow remains.

Tune in the `SHADOW` constant. Toggling the checkbox recompiles the room's
shaders once, so it may hitch briefly.

### Radio

`THREE.PositionalAudio` placed at map position (-4.5, 4.5), 0.3 above the
floor, about 0.45 west of Sebastian. Nothing is drawn there. The
`AudioListener` rides on the camera, so the music pans (HRTF) and fades
(inverse distance, reference 0.6 units, roll-off 1.4) as you fly around.
Change position, distances or volume in the `RADIO` constant.

Music: `radio.ogg`, then `radio.mp3` from this folder if present; it loops
but is not tempo-locked to the dance. Otherwise the page synthesises a loop
with Web Audio (`OfflineAudioContext`; no audio file is shipped or
downloaded). The radio is set up as soon as the page opens, so the loop is
built while the room and Sebastian load. To keep that quick, the 34 bars are
built from their 13 distinct bar types (the 8-bar main cycle, intro, break,
outro), each rendered once in parallel and overlap-added into the loop; the
radio chain then runs once over the whole loop, warmed with the loop's own
last second so the seam is continuous (about 1 s in total on the slow test
machine, against about 40 s for rendering every note). It is a minor-key house groove (kick, clap, hats, bass, chord
stabs; Am-F-G-Em) through a small-speaker band-pass with a little hiss. It is
built to fit the dance: the actor's hip bob in the BVH measures about 129 BPM,
and 34 bars at 128.77 BPM last exactly the clip's 63.37 s, with the beats
0.15 s into the clip where his hips drop. While that loop plays, the audio
clock (less the output latency) sets the dance time every frame, so the two
cannot drift. Turning the radio off hands the dance back to its own clock;
turning it on again resumes the music from the dance's current time.
`window.__sync()` returns both times (used for headless checks).
