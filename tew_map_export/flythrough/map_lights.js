// Shared viewer helpers for the chapter viewer (chapter.html) and the original
// fileroom fly-through (index.html):
//  * createMapLightController: shows the named KHR map lights; when the cap is below their count,
//    only the nearest N to the camera are shown (see refresh).
//  * createFanController: spins the exported ceiling fans and gives the few lights
//    next to them real shadow maps (the fan blades then throw moving shadows).
//
// `isOff` keeps lights_off / start-off / user-hidden lights permanently hidden.
//
// Two data-driven corrections are applied to the lights, because glTF punctual
// lights cannot express them:
//  * decay: three.js always uses 2; the game's falloffExp is in extras and is
//    much lower for fill/ambient lamps (1 or less).  Decay 2 is what burns a
//    hard disc into a ceiling from a light a few cm below it.
//  * near-surface clamp (toggle, default on): a point light whose centre ends up
//    a few cm from plaster gets a hotspot plateau (three floors the attenuation
//    denominator at 0.01, so the patch is flat and blown out).  Lights that will
//    actually be shown are pushed to a minimum clearance from STATIC ARCHITECTURE
//    only (room shells / func_static brushes / plaster, ceiling, tile, brick and
//    floor materials).  Lamp and fixture meshes, fans, furniture and the prop a
//    light is parented to are never tested.  Moves are counted (`clamped`) and the
//    largest one is reported in info.clampMax / the console.
import * as THREE from 'three';

const AXES = [
  new THREE.Vector3(1, 0, 0), new THREE.Vector3(-1, 0, 0),
  new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, -1, 0),
  new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 0, -1),
];
// Static architecture: a mesh qualifies by its node name (brush entities / room
// shells) or by an architectural material, unless the node is a lamp, fixture or fan.
const ARCH_NODE = /func_s[a-z]*tatic|roommain_static|(^|_)body(_|$)|levelstart_func|levelsiart/i;
const ARCH_MAT = /plaster|ceiling|brick|tile|concrete|paint|floor|wallpaper|wallpanel/i;
const NOT_ARCH = /lamp|light|bulb|fan|switch|desk|chair|cabinet|cart|bed\b/i;
const NOT_ARCH_MAT = /ceilingfan|lamp|light|bulb/i;

function isArchitecture(o) {
  if (NOT_ARCH.test(o.name || '')) return false;
  if (ARCH_NODE.test(o.name || '')) return true;
  const ms = Array.isArray(o.material) ? o.material : [o.material];
  return ms.some(m => m && ARCH_MAT.test(m.name || '') && !NOT_ARCH_MAT.test(m.name || ''));
}

export function createMapLightController({ scene, camera, cap = 16, enabled = true,
                                           isOff = () => false, onChange = () => {},
                                           nearClamp = 0.25, clamp = true }) {
  let all = [];            // every named light in the scene
  let visible = 0;
  let meshBoxes = [];
  const clamped = new Map();        // light -> original local position (only if it moved)
  const checked = new Set();
  let clampedCount = 0, clampMax = 0, clampMaxName = '';
  const state = { cap, enabled, clamp };
  const ray = new THREE.Raycaster();

  const candidates = () => all.filter(o => !isOff(o));

  function buildIndex() {
    meshBoxes = [];
    if (!(nearClamp > 0)) return;
    scene.traverse(o => {
      if (!o.isMesh || !o.visible || o.isInstancedMesh || o.isSkinnedMesh) return;
      if (!isArchitecture(o)) return;
      if (!o.geometry || !o.geometry.attributes.position) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      if (!o.geometry.boundingBox) return;
      meshBoxes.push({ o, box: o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld) });
    });
  }

  function ensureClamped(o) {
    if (!state.clamp || !(nearClamp > 0) || !o.isPointLight || checked.has(o)) return;
    checked.add(o);
    const p = o.getWorldPosition(new THREE.Vector3());
    const own = o.parent && o.parent.isMesh ? o.parent : null;   // the prop the light is mounted on
    const near = [];
    for (const e of meshBoxes) {
      if (own && e.o === own) continue;
      if (e.box.distanceToPoint(p) < nearClamp) near.push(e.o);
    }
    if (!near.length) return;
    let best = nearClamp, bestHit = null, bestDir = null;
    for (const dir of AXES) {
      ray.set(p, dir);
      ray.far = nearClamp;
      const hit = ray.intersectObjects(near, false)[0];
      if (hit && hit.distance > 0.01 && hit.distance < best) {
        best = hit.distance; bestHit = hit; bestDir = dir;
      }
    }
    if (!bestHit) return;
    const away = p.clone().sub(bestHit.point);
    if (away.lengthSq() < 1e-8) away.copy(bestDir).negate();
    away.normalize();
    const move = nearClamp - best;
    const target = p.clone().addScaledVector(away, move);
    clamped.set(o, o.position.clone());
    const parent = o.parent;
    if (parent && parent !== scene) {
      parent.updateWorldMatrix(true, false);
      o.position.copy(parent.worldToLocal(target.clone()));
    } else {
      o.position.copy(target);
    }
    o.updateMatrixWorld(true);
    o.userData.nearClamped = +move.toFixed(3);
    clampedCount += 1;
    if (move > clampMax) {
      clampMax = move; clampMaxName = o.name;
      console.info('[map_lights] clamp: largest move so far %s m-units, light %s (against %s)',
                   move.toFixed(3), o.name, bestHit.object.name || '(unnamed)');
    }
  }

  function restoreClamped() {
    for (const [o, pos] of clamped) { o.position.copy(pos); o.updateMatrixWorld(true); delete o.userData.nearClamped; }
    clamped.clear(); checked.clear();
    clampedCount = 0; clampMax = 0; clampMaxName = '';
  }

  const infoNow = () => ({ visible, total: candidates().length, off: all.length - candidates().length,
    clamped: clampedCount, clampMax: +clampMax.toFixed(3), clampMaxName, clampOn: state.clamp,
    cap: state.cap, enabled: state.enabled });

  function refresh() {
    const cand = candidates();
    // When every candidate fits under the cap the visible set never changes, so three's point/spot counts
    // (and its shader programs) stay fixed.  Only a cap below the light count makes the set move.
    let keep;
    if (!state.enabled) keep = new Set();
    else if (cand.length <= state.cap) keep = new Set(cand);
    else {
      const scored = cand.map(o => {
        const p = new THREE.Vector3();
        o.getWorldPosition(p);
        return { o, d: p.distanceTo(camera.position) };
      }).sort((a, b) => a.d - b.d);
      keep = new Set(scored.slice(0, state.cap).map(x => x.o));
    }
    for (const o of keep) ensureClamped(o);
    for (const o of all) o.visible = keep.has(o);
    visible = keep.size;
    onChange(infoNow());
  }

  function collect() {
    restoreClamped();
    all = [];
    scene.updateMatrixWorld(true);
    scene.traverse(o => {
      if (!o.isLight || !o.name) return;
      // glTF punctual lights have no decay; tew_lights.py puts the game's
      // falloffExp in extras.decay.  Three's fixed 2 is what burns a hard disc
      // into a ceiling from a light a few cm below it; the game's exponent
      // spreads the same light much further and peaks far lower.
      if (o.isPointLight || o.isSpotLight) {
        const ud = o.userData || {};
        const d = typeof ud.decay === 'number' ? ud.decay : ud.falloffExp;
        if (typeof d === 'number' && isFinite(d)) {
          o.decay = Math.min(Math.max(d, 0.5), 4);
          o.userData.decayApplied = o.decay;
        }
      }
      all.push(o);
    });
    buildIndex();
    refresh();
  }

  return {
    collect,
    refresh,
    setCap(n) {
      state.cap = Math.max(0, Math.min(256, n | 0));
      refresh();
      return state.cap;
    },
    setEnabled(on) {
      state.enabled = !!on;
      refresh();
      return state.enabled;
    },
    setClamp(on) {
      state.clamp = !!on;
      if (!state.clamp) restoreClamped();
      refresh();
      return state.clamp;
    },
    get info() { return infoNow(); },
  };
}

// ---------------------------------------------------------------------------
// Ceiling fans.  The exporter keeps the entity name (`fileroom_ceilingfan_00`,
// model hg_ceilingfan_00_ng).  The model is z-up with its origin at the ceiling
// mount, so the fan turns about the local axis that points most nearly up in the
// world (found at collect time, so a yawed fan works too).
//
// Fan shadows: a PointLight shadow is 6 depth passes, so only the lights that
// are physically next to a fan AND that the game lets cast shadows
// (glb light extras `noShadows === false`) get a map.  Positions in the glb
// include the light's centre offset, so the two omni lights that sit under the
// fan (fileroom_vr00_light_point_15 / _8, ~0.75 map units below the mount) are
// found by distance, not by origin.  maxDist is in map units (1 unit ~ 2.2 m).
//
// Round 2 (see dump/review_fileroom/fix_notes.md): the omni lights sit 0.26 below
// the blade plane and 0.19 off the fan axis, so the blade shadow on the ceiling is
// 2.7x the fan and shifted 0.3 units.  Each shadow light is therefore SPLIT:
//  * the original light keeps its place and its lighting, at (1 - strength) of the
//    intensity, and no longer casts;
//  * a shadow twin casts at `strength` of the intensity.  For omni lights the twin
//    sits on the fan axis, as low under the fan as allowed (blade plane - 0.9),
//    which cuts the magnification to ~1.5x and removes the sideways shift; spot
//    lights (at the ceiling, aimed at the floor) keep their position.
// Total light is the same at strength 0 and 1 (the sum is intensity); only the
// shadow's darkness changes.  `getGain` returns the page's Gain slider (applied
// to userData.baseIntensity by the page), so the split follows it.
const FAN_RE = /ceilingfan/i;
const NOT_CEILING = /fan|lamp|light|bulb/i;

export function createFanController({ scene, spin = true, shadows = true, rpm = 70,
                                      maxDist = 0.8, mapSize = 512, strength = 0.35,
                                      radius = 4, maxMag = 1.5, getGain = () => 1 }) {
  let fans = [];
  let shadowLights = [];
  const state = { spin, shadows, strength };
  let angle = 0;
  const omega = rpm * 2 * Math.PI / 60;       // rad/s

  // blade plane (mean world y of vertices more than 0.25 from the axis) and the first
  // surface above it, found with upward rays 0.3 off the axis (median hit)
  function fanGeometry(f) {
    let sum = 0, n = 0;
    const v = new THREE.Vector3();
    f.obj.traverse(c => {
      if (!c.isMesh || !c.geometry || !c.geometry.attributes.position) return;
      const pos = c.geometry.attributes.position;
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i).applyMatrix4(c.matrixWorld);
        if (Math.hypot(v.x - f.pos.x, v.z - f.pos.z) > 0.25) { sum += v.y; n++; }
      }
    });
    const bladeY = n ? sum / n : f.pos.y - 0.45;
    const ray = new THREE.Raycaster(), hits = [];
    for (let k = 0; k < 4; k++) {
      const a = k * Math.PI / 2;
      ray.set(new THREE.Vector3(f.pos.x + 0.3 * Math.cos(a), bladeY + 0.02, f.pos.z + 0.3 * Math.sin(a)), new THREE.Vector3(0, 1, 0));
      ray.far = 2;
      const h = ray.intersectObject(scene, true).find(h => h.object.isMesh && !NOT_CEILING.test(h.object.name || ''));
      if (h) hits.push(h.point.y);
    }
    hits.sort((a, b) => a - b);
    const ceilY = hits.length ? hits[hits.length >> 1] : f.pos.y;
    return { bladeY, ceilY };
  }

  function collect() {
    for (const s of shadowLights) { if (s.caster) { scene.remove(s.caster); if (s.caster.target) scene.remove(s.caster.target); } }
    fans = []; shadowLights = [];
    scene.updateMatrixWorld(true);
    const up = new THREE.Vector3(0, 1, 0), q = new THREE.Quaternion();
    scene.traverse(o => {
      if (o.isLight) return;
      if (!FAN_RE.test(o.name || '') && !FAN_RE.test((o.userData && o.userData.model) || '')) return;
      for (let a = o.parent; a; a = a.parent) if (fans.some(f => f.obj === a)) return;   // topmost node only
      let hasMesh = false; o.traverse(c => { if (c.isMesh) hasMesh = true; });
      if (!hasMesh) return;
      // local axis most nearly vertical in the world
      o.getWorldQuaternion(q);
      let best = null, bd = -1;
      for (const ax of [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1)]) {
        const d = Math.abs(ax.clone().applyQuaternion(q).dot(up));
        if (d > bd) { bd = d; best = ax; }
      }
      const f = { obj: o, axis: best, base: o.quaternion.clone(), pos: o.getWorldPosition(new THREE.Vector3()) };
      Object.assign(f, fanGeometry(f));
      fans.push(f);
    });
    const p = new THREE.Vector3(), tp = new THREE.Vector3();
    for (const l of lightsOf(scene)) {
      if (!(l.isPointLight || l.isSpotLight) || !l.name) continue;
      if (l.userData && (l.userData.noShadows !== false)) continue;      // only lights the game lets cast shadows
      l.getWorldPosition(p);
      const f = fans.find(f => f.pos.distanceTo(p) <= maxDist);
      if (!f) continue;
      // shadow twin
      let caster, origin = p.clone();
      const below = p.y < f.bladeY;                 // under the blades: its shadow lands on the ceiling
      if (l.isPointLight) {
        // on the fan axis, low enough that (ceiling - y)/(blades - y) <= ~maxMag, never more than 0.9 below the blades
        let y = (maxMag * f.bladeY - f.ceilY) / (maxMag - 1);
        y = Math.max(f.bladeY - 0.9, Math.min(f.bladeY - 0.1, y));
        origin.set(f.pos.x, below ? y : p.y, f.pos.z);
        if (!below) origin.copy(p);
        caster = new THREE.PointLight(l.color, 0, Math.max(l.distance || 0, (f.ceilY - origin.y) * 1.25), l.decay);
      } else {
        caster = new THREE.SpotLight(l.color, 0, l.distance, l.angle, l.penumbra, l.decay);
        l.target.getWorldPosition(tp);
        caster.target = new THREE.Object3D(); caster.target.position.copy(tp); scene.add(caster.target);
      }
      caster.position.copy(origin);
      caster.name = '';                                  // unnamed: not part of the map-light cap
      caster.userData = { fanShadowTwin: l.name };
      const sh = caster.shadow;
      sh.mapSize.set(mapSize, mapSize);
      sh.radius = radius; sh.bias = -0.0015; sh.normalBias = 0.015;
      sh.camera.near = 0.03; sh.camera.far = caster.distance > 0 ? caster.distance : 4;
      caster.castShadow = false; caster.visible = false;
      scene.add(caster);
      const magNow = below ? (f.ceilY - p.y) / (f.bladeY - p.y) : null;
      const magNew = below ? (f.ceilY - origin.y) / (f.bladeY - origin.y) : null;
      shadowLights.push({ light: l, caster, fan: f.obj.name, base: l.intensity,
        diag: { light: l.name, fan: f.obj.name, type: l.isPointLight ? 'point' : 'spot', pos: p.toArray().map(v => +v.toFixed(3)),
                bladeY: +f.bladeY.toFixed(3), ceilY: +f.ceilY.toFixed(3), offsetFromAxis: +Math.hypot(p.x - f.pos.x, p.z - f.pos.z).toFixed(3),
                lands: below ? 'ceiling' : 'floor', magnification: magNow && +magNow.toFixed(2),
                twinPos: origin.toArray().map(v => +v.toFixed(3)), twinMagnification: magNew && +magNew.toFixed(2) } });
    }
    // receivers: room meshes within reach of a shadow light (ceiling, walls, floor, props below the fan)
    if (shadowLights.length) {
      const box = new THREE.Box3();
      scene.traverse(o => {
        if (!o.isMesh || o.isInstancedMesh || o.isSkinnedMesh || !o.geometry || !o.geometry.attributes.position) return;
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        box.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
        for (const s of shadowLights) {
          const reach = s.caster.distance > 0 ? s.caster.distance : 4;
          if (box.distanceToPoint(s.caster.getWorldPosition(p)) < reach) { o.receiveShadow = true; break; }
        }
      });
    }
    apply();
    const rep = { fans: fans.map(f => f.obj.name), shadowLights: shadowLights.map(s => s.light.name + ' <- ' + s.fan),
                  diag: shadowLights.map(s => s.diag) };
    console.info('[fans] %d fan(s): %s; shadow lights: %s', fans.length, rep.fans.join(', ') || '-',
                 rep.shadowLights.join(', ') || '-');
    return rep;
  }
  function lightsOf(root) { const r = []; root.traverse(o => { if (o.isLight) r.push(o); }); return r; }

  // split the light's intensity between the original (no shadow) and its shadow twin; runs every frame so it
  // follows the map-light cap (visibility) and the page's Gain
  function sync() {
    const s = state.shadows ? state.strength : 0;
    const gain = getGain();
    for (const sl of shadowLights) {
      const base = (sl.light.userData && typeof sl.light.userData.baseIntensity === 'number') ? sl.light.userData.baseIntensity : sl.base;
      const total = base * gain;
      sl.light.intensity = total * (1 - s);
      sl.light.castShadow = false;
      const on = s > 0 && sl.light.visible;
      sl.caster.visible = on; sl.caster.castShadow = on; sl.caster.intensity = total * s;
    }
  }
  function apply() {
    for (const f of fans) f.obj.traverse(c => { if (c.isMesh) c.castShadow = state.shadows && state.strength > 0; });
    sync();
  }

  const q2 = new THREE.Quaternion();
  return {
    collect,
    // dt in seconds: frame-rate independent (the angle integrates real time)
    update(dt) {
      sync();
      if (!state.spin || !fans.length) return;
      angle = (angle + omega * Math.max(0, Math.min(dt, 0.25))) % (2 * Math.PI);
      for (const f of fans) {
        q2.setFromAxisAngle(f.axis, angle);
        f.obj.quaternion.copy(f.base).multiply(q2);
      }
    },
    setSpin(on) { state.spin = !!on; return state.spin; },
    setShadows(on) { state.shadows = !!on; apply(); return state.shadows; },
    setStrength(k) { state.strength = Math.max(0, Math.min(1, +k || 0)); apply(); return state.strength; },
    get diag() { return shadowLights.map(s => s.diag); },
    get info() { return { fans: fans.length, spin: state.spin, shadows: state.shadows, strength: state.strength,
                          shadowLights: shadowLights.map(s => s.light.name), rpm }; },
  };
}

// ---------------------------------------------------------------------------
// Ellipsoid light falloff (Round 3, see dump/review_fileroom/fix_notes.md).
//
// idTech light volumes are per-axis (lightRadius x,y,z in the light's own axes);
// glTF/three.js only have one range (= max radius, spherical).  A light with radius
// [0.77, 0.75, 0.40] therefore reaches 0.77 straight up in three.js, but only 0.40 in
// the game.  Here the cutoff distance is measured in ELLIPSOID space instead:
//     d_eff = | M * lVector |,   M = diag(maxR / r_i) * [axis_i]^T
// so the sphere of radius `distance` (= maxR) in ellipsoid space is exactly the game
// ellipsoid.  Direction / N.L are untouched.  By default d_eff drives the cutoff window
// only; the 1/d^decay term keeps the true distance (so near-field brightness and the
// tuned look are unchanged).  setDecayMix(1) uses d_eff for that term too.
//
// Orientation: the exporter wrote no orientation for point lights (their node has no
// rotation; a spot's node rotation is its aim, not its volume axes), so the volume axes
// are the entity axes: extras.lightAxis (9 floats, row-major, game frame, rows = the
// light's own x,y,z) when present, else world-aligned (identity), game z-up -> three y-up.
//
// Uniform order: three.js r160 collects lights in projectObject() (scene order, skipping
// invisible subtrees and, per light, layers the camera does not see), stable-sorts the
// whole list with shadowCastingAndTexturingLightsFirst (castShadow first, then spot
// maps), and WebGLLights.setup()/setupView() fill state.point / state.spot in that
// sorted order; the shader loops pointLights[i] / spotLights[i] over exactly that.  We
// reproduce the same walk + sort each frame (scene.onBeforeRender runs just before
// projectObject), so ellipseP[i] / ellipseS[i] belong to pointLights[i] / spotLights[i].
// NUM_POINT_LIGHTS / NUM_SPOT_LIGHTS change when the visible set changes its point/spot split (only when the cap is
// below the light count); three recompiles then, and the arrays are re-sized to the same counts.
const ELL_GAME_TO_Y = v => [v[0], v[2], -v[1]];           // game z-up -> three y-up (same as tew_lights.yup)

// three.js r160 WebGLLights.js shadowCastingAndTexturingLightsFirst
export function lightSortCompare(a, b) {
  return (b.castShadow ? 2 : 0) - (a.castShadow ? 2 : 0) + (b.map ? 1 : 0) - (a.map ? 1 : 0);
}

// the order in which r160 puts lights into state.point / state.spot (renderer-independent)
export function threeLightOrder(scene, camera) {
  const list = [];
  const walk = o => {
    if (o.visible === false) return;                        // projectObject: whole subtree skipped
    if (o.isLight && o.layers.test(camera.layers)) list.push(o);
    const ch = o.children;
    for (let i = 0, n = ch.length; i < n; i++) walk(ch[i]);
  };
  walk(scene);
  list.sort(lightSortCompare);                              // Array.prototype.sort is stable (ES2019)
  return { point: list.filter(l => l.isPointLight), spot: list.filter(l => l.isSpotLight), all: list };
}

// per-light ellipsoid from the glTF extras: world (three y-up) unit axes + scales maxR/r_i.
export function lightEllipsoid(ud, minRatio = 0.05) {
  const r = ud && ud.lightRadius;
  if (!Array.isArray(r) || r.length !== 3 || !r.every(v => typeof v === 'number' && isFinite(v) && v > 0)) return null;
  const mx = Math.max(r[0], r[1], r[2]);
  const ax = ud.lightAxis;
  const A = Array.isArray(ax) && ax.length === 9 && ax.every(isFinite) ? ax : [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const axes = [0, 1, 2].map(i => {
    const a = ELL_GAME_TO_Y([A[i * 3], A[i * 3 + 1], A[i * 3 + 2]]);
    const n = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / n, a[1] / n, a[2] / n];
  });
  const scales = r.map(v => mx / Math.max(v, mx * minRatio));
  const iso = scales.every(s => Math.abs(s - 1) < 1e-3);
  return { axes, scales, radii: r.slice(), maxR: mx, iso, hasAxis: A === ax };
}

const ELL_PATCHED = Symbol('ellipse');
const ELL_FRAG_PARS = `
#if NUM_POINT_LIGHTS > 0
uniform mat3 ellipseP[ NUM_POINT_LIGHTS ];
#endif
#if NUM_SPOT_LIGHTS > 0
uniform mat3 ellipseS[ NUM_SPOT_LIGHTS ];
#endif
uniform float ellipseMix;
float getDistanceAttenuationE( const in float d, const in float dEff, const in float cutoffDistance, const in float decayExponent ) {
  #if defined ( LEGACY_LIGHTS )
    if ( cutoffDistance > 0.0 && decayExponent > 0.0 ) {
      return pow( saturate( - dEff / cutoffDistance + 1.0 ), decayExponent );
    }
    return 1.0;
  #else
    float dd = mix( d, dEff, ellipseMix );
    float distanceFalloff = 1.0 / max( pow( dd, decayExponent ), 0.01 );
    if ( cutoffDistance > 0.0 ) {
      distanceFalloff *= pow2( saturate( 1.0 - pow4( dEff / cutoffDistance ) ) );
    }
    return distanceFalloff;
  #endif
}
#if NUM_POINT_LIGHTS > 0
void getPointLightInfoE( const in PointLight pointLight, const in vec3 geometryPosition, const in mat3 em, out IncidentLight light ) {
  vec3 lVector = pointLight.position - geometryPosition;
  light.direction = normalize( lVector );
  float lightDistance = length( lVector );
  light.color = pointLight.color;
  light.color *= getDistanceAttenuationE( lightDistance, length( em * lVector ), pointLight.distance, pointLight.decay );
  light.visible = ( light.color != vec3( 0.0 ) );
}
#endif
#if NUM_SPOT_LIGHTS > 0
void getSpotLightInfoE( const in SpotLight spotLight, const in vec3 geometryPosition, const in mat3 em, out IncidentLight light ) {
  vec3 lVector = spotLight.position - geometryPosition;
  light.direction = normalize( lVector );
  float angleCos = dot( light.direction, spotLight.direction );
  float spotAttenuation = getSpotAttenuation( spotLight.coneCos, spotLight.penumbraCos, angleCos );
  if ( spotAttenuation > 0.0 ) {
    float lightDistance = length( lVector );
    light.color = spotLight.color * spotAttenuation;
    light.color *= getDistanceAttenuationE( lightDistance, length( em * lVector ), spotLight.distance, spotLight.decay );
    light.visible = ( light.color != vec3( 0.0 ) );
  } else {
    light.color = vec3( 0.0 );
    light.visible = false;
  }
}
#endif
`;

export function createEllipseFalloff({ scene, enabled = true, decayMix = 0, minRatio = 0.05 }) {
  const state = { enabled, decayMix, minRatio };
  const U = { ellipseP: { value: new Float32Array(9) }, ellipseS: { value: new Float32Array(9) }, ellipseMix: { value: decayMix } };
  const data = new WeakMap();                  // light -> ellipsoid (null = none -> identity)
  const compiled = { numPointLights: -1, numSpotLights: -1, programs: 0 };
  const last = { point: [], spot: [], np: 0, ns: 0, mismatch: 0 };
  const failed = [];
  let patched = 0;

  const ellOf = l => {
    if (!data.has(l)) data.set(l, l.name ? lightEllipsoid(l.userData, state.minRatio) : null);
    return data.get(l);
  };

  // chunk text is resolved by three after onBeforeCompile, so the includes are swapped for patched chunk text
  function onBeforeCompile(shader) {
    compiled.numPointLights = shader.numPointLights; compiled.numSpotLights = shader.numSpotLights; compiled.programs++;
    const fs = shader.fragmentShader;
    if (!fs.includes('#include <lights_fragment_begin>') || !fs.includes('#include <lights_pars_begin>')) return;
    const SC = THREE.ShaderChunk;
    let begin = SC.lights_fragment_begin;
    const a = 'getPointLightInfo( pointLight, geometryPosition, directLight );';
    const b = 'getSpotLightInfo( spotLight, geometryPosition, directLight );';
    if (!begin.includes(a) || !begin.includes(b)) { failed.push(shader.shaderName || 'material'); return; }
    begin = begin.replace(a, 'getPointLightInfoE( pointLight, geometryPosition, ellipseP[ i ], directLight );')
                 .replace(b, 'getSpotLightInfoE( spotLight, geometryPosition, ellipseS[ i ], directLight );');
    shader.fragmentShader = fs
      .replace('#include <lights_pars_begin>', () => SC.lights_pars_begin + ELL_FRAG_PARS)
      .replace('#include <lights_fragment_begin>', () => begin);
    shader.uniforms.ellipseP = U.ellipseP; shader.uniforms.ellipseS = U.ellipseS; shader.uniforms.ellipseMix = U.ellipseMix;
  }
  const cacheKey = () => 'ellipse1';
  function patchMaterial(m) {
    if (!m || m[ELL_PATCHED] || !(m.isMeshStandardMaterial || m.isMeshLambertMaterial || m.isMeshPhongMaterial || m.isMeshToonMaterial)) return;
    if (m.onBeforeCompile !== THREE.Material.prototype.onBeforeCompile) {
      const prev = m.onBeforeCompile;                      // chain a foreign patch rather than replace it
      m.onBeforeCompile = function (s, r) { prev.call(this, s, r); onBeforeCompile(s); };
    } else m.onBeforeCompile = onBeforeCompile;
    const pk = m.customProgramCacheKey;
    m.customProgramCacheKey = function () { return pk.call(this) + cacheKey(); };
    m[ELL_PATCHED] = true; m.needsUpdate = true; patched++;
  }
  function patch(root) {
    root.traverse(o => {
      if (!o.isMesh && !o.isPoints && !o.isLine) return;
      for (const m of (Array.isArray(o.material) ? o.material : [o.material])) patchMaterial(m);
    });
    return patched;
  }

  const ID9 = [1, 0, 0, 0, 1, 0, 0, 0, 1];
  // M_view = M_world * Vrot^T written column-major (mat3 uniform layout)
  function writeM(out, k, e, ve) {
    const o = k * 9;
    if (!e || e.iso || !state.enabled) { for (let i = 0; i < 9; i++) out[o + i] = ID9[i]; return; }
    for (let row = 0; row < 3; row++) {
      const a = e.axes[row], s = e.scales[row];
      for (let col = 0; col < 3; col++) {
        // Vrot[col][j] = ve[j*4 + col]
        out[o + col * 3 + row] = s * (a[0] * ve[col] + a[1] * ve[4 + col] + a[2] * ve[8 + col]);
      }
    }
  }

  function update(camera) {
    const order = threeLightOrder(scene, camera);
    const np = order.point.length, ns = order.spot.length;
    if (U.ellipseP.value.length !== Math.max(np, 1) * 9) U.ellipseP.value = new Float32Array(Math.max(np, 1) * 9);
    if (U.ellipseS.value.length !== Math.max(ns, 1) * 9) U.ellipseS.value = new Float32Array(Math.max(ns, 1) * 9);
    const ve = camera.matrixWorldInverse.elements;
    order.point.forEach((l, i) => writeM(U.ellipseP.value, i, ellOf(l), ve));
    order.spot.forEach((l, i) => writeM(U.ellipseS.value, i, ellOf(l), ve));
    U.ellipseMix.value = state.decayMix;
    last.point = order.point; last.spot = order.spot; last.np = np; last.ns = ns;
    last.mismatch = (compiled.numPointLights >= 0 && (compiled.numPointLights !== np || compiled.numSpotLights !== ns)) ? last.mismatch + 1 : 0;
    if (last.mismatch === 3) console.warn('[ellipse] light counts differ from the compiled program (replicated %d/%d, program %d/%d); a recompile is pending or the order replica is off', np, ns, compiled.numPointLights, compiled.numSpotLights);
  }

  // hook the scene: three calls scene.onBeforeRender(renderer, scene, camera, target) after the matrices are
  // updated and before projectObject() collects the lights
  const prevHook = scene.onBeforeRender;
  scene.onBeforeRender = function (r, s, camera, t) { prevHook.call(this, r, s, camera, t); update(camera); };

  const axisWorld = (e, dir) => {                           // distance along unit world dir where d_eff = 1 (in maxR units)
    let q = 0;
    for (let i = 0; i < 3; i++) { const d = e.axes[i][0] * dir[0] + e.axes[i][1] * dir[1] + e.axes[i][2] * dir[2]; q += (e.scales[i] * d) ** 2; }
    return 1 / Math.sqrt(q);
  };
  function reach(name) {
    let L = null;
    scene.traverse(o => { if (!L && o.isLight && o.name === name) L = o; });
    if (!L) return null;
    const e = ellOf(L), R = L.distance || 0;
    const dirs = { up: [0, 1, 0], down: [0, -1, 0], x: [1, 0, 0], z: [0, 0, 1] };
    const out = { name, type: L.isSpotLight ? 'spot' : 'point', sphericalRange: R, radii_render: e ? e.radii : null, ellipsoid: !!e && !e.iso, hasAxis: !!(e && e.hasAxis) };
    for (const k in dirs) out['reach_' + k] = +(e ? R * axisWorld(e, dirs[k]) : R).toFixed(4);
    return out;
  }
  function summary() {
    const rows = [];
    scene.traverse(o => {
      if (!o.isLight || !(o.isPointLight || o.isSpotLight) || !o.name) return;
      const e = ellOf(o);
      const r = { name: o.name, type: o.isSpotLight ? 'spot' : 'point', range: o.distance, ellipsoid: false };
      if (e) { r.ellipsoid = !e.iso; r.maxOverMin = +(Math.max(...e.radii) / Math.min(...e.radii)).toFixed(2);
               r.scales = e.scales.map(v => +v.toFixed(3)); r.axes = e.axes.map(a => a.map(v => +v.toFixed(3))); r.hasAxis = e.hasAxis; }
      rows.push(r);
    });
    return rows;
  }
  return {
    patch, update, reach, summary,
    setEnabled(on) { state.enabled = !!on; return state.enabled; },
    setDecayMix(k) { state.decayMix = Math.max(0, Math.min(1, +k || 0)); return state.decayMix; },
    collect() { /* extras are read lazily; re-read after a reload */ },
    get info() { return { enabled: state.enabled, decayMix: state.decayMix, patchedMaterials: patched, failed: failed.slice(),
                          replicated: { point: last.np, spot: last.ns }, compiled: { point: compiled.numPointLights, spot: compiled.numSpotLights },
                          programsCompiled: compiled.programs, uniformVec4PerLight: 3, lights: summary().length }; },
    get order() { return last; },
    _uniforms: U,
  };
}
