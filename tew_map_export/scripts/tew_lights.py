#!/usr/bin/env python3
"""tew_lights.py -- convert decoded light records (lights.json) to KHR_lights_punctual.

Shared by tew_gltf_export.py (--lights) and add_lights_to_glb.py.  Stdlib + numpy only.
Run `python tew_lights.py --check FILE.glb` to verify the light indices of a .glb.

CONVERSION RULES (stage 8b)
--------------------------
Selection
  --layer SUBSTR   any of the light's layers contains SUBSTR (case-insensitive); repeatable
  --no-layer       also/only lights without layer
  --center x,y,z --radius r   distance between origin_local and centre <= r (local units)
  probe_area rows are never lights.  Lights with missing/non-finite origin, colour or
  radius are skipped and reported.  `startOff` lights are exported (off), not skipped.

Type
  LIGHT_POINT/point -> "point"; LIGHT_SPOT/spot -> "spot";
  LIGHT_PARALLEL/parallel -> "directional"; unknown -> "point".

Colour / intensity
  colour = rgb/max(rgb) (hue only); intensity = max(rgb) * light_scale.
  The game has no separate intensity: brightness is the lightColor magnitude (HDR,
  values > 1).  glTF point/spot intensity is candela and directional is lux; the
  absolute game scale is unknown, so `--light-scale` (default 20) is one global
  documented conversion.  A lightColor of 1-8 therefore gives 20-160 cd.

Falloff
  The glTF punctual extension has no decay; `extras.decay` carries the game's
  `falloffExp` clamped to [0.5, 4] and the viewers set `light.decay` from it.
  The engine's falloffExp is an inverse-distance exponent, so decay 1 spreads a
  light much further and peaks far lower near the source than the fixed decay 2
  three.js uses, which removes the hard bright patch a light 10 cm under a
  ceiling otherwise burns into it.  The raw value stays in `extras.falloffExp`.

Range
  point/spot: range = max(lightRadius) / 128 m * range_scale (largest ellipsoid axis,
  as requested).  Directional: no range.

Spot cone
  outerConeAngle = atan2(max(|right|,|up|), |target|), clamped to [2, 80] deg.
  penumbraAngle (degrees) is subtracted from the outer cone to get the inner cone;
  without penumbra, inner = outer * --spot-inner-frac (default 0.6).

Position / direction
  node translation = (origin_render + axis.T @ lightCenter) / 128, mapped to
  Y-up (x,y,z)->(x,z,-y).  lightCenter is the real centre of the light; the
  entity origin is often on the wall/ceiling fixture, so it is applied by
  default (--no-light-center keeps the old origin-only position).  A light with
  the centre applied that still ends up closer than a few cm to a surface is a
  hotspot risk and should be clamped in the viewer (see map_lights.js).
  spot/directional direction = lightOrientation rows -> entity axis as rows
  (world = M.T @ v, same as placements) -> Y-up; node rotation makes -Z point along it.

Node groups / parenting
  Ordinary lights go into a `lights` root group with `lights_on` and `lights_off`
  subgroups.  `idProp_MoveableLight` lights carry `parent` = prop entity name and are
  attached to that prop's mesh node (translation made relative to the prop matrix).

Ellipsoid volume (viewer side): glTF has one range, so range stays max(lightRadius); the
viewers (flythrough/map_lights.js createEllipseFalloff) measure the cutoff in the light's
ellipsoid using extras.lightRadius and extras.lightAxis (entity axes, row-major, game frame).
glbs exported before lightAxis existed carry no axis: the viewer then treats the axes as
world-aligned (game x,y,z -> three x,-z,y), which is right for the vertical axis of ~97% of
the lights (only a yaw about z differs) and swaps the x/z extents of yawed ones.

Node and light-def extras keep the raw values: lightColor, lightRadius, lightCenter,
falloffExp, noShadows, startOff, def, lightMaterial, plus type/class/parent/confidence.
"""
import argparse, json, math, os, struct, sys
import numpy as np

SCALE = 128.0
EXT = "KHR_lights_punctual"
DEFAULT_LIGHT_SCALE = 20.0
TYPE_MAP = {"LIGHT_POINT": "point", "point": "point", "LIGHT_SPOT": "spot", "spot": "spot",
            "LIGHT_PARALLEL": "directional", "parallel": "directional", "directional": "directional"}


def yup(v):
    return np.array([v[0], v[2], -v[1]], dtype=np.float64)


def quat_from_minus_z(d):
    """Quaternion (x,y,z,w) rotating (0,0,-1) onto unit vector d."""
    d = np.asarray(d, dtype=np.float64)
    a = np.array([0.0, 0.0, -1.0])
    c = float(np.dot(a, d))
    if c > 1 - 1e-9:
        return [0.0, 0.0, 0.0, 1.0]
    if c < -1 + 1e-9:
        return [1.0, 0.0, 0.0, 0.0]
    ax = np.cross(a, d)
    q = np.array([ax[0], ax[1], ax[2], 1.0 + c])
    q /= np.linalg.norm(q)
    return [float(x) for x in q]


def quat_from_matrix(R):
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2.0
        q = ((R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s,
             (R[1, 0] - R[0, 1]) / s, 0.25 * s)
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
        q = (0.25 * s, (R[0, 1] + R[1, 0]) / s,
             (R[0, 2] + R[2, 0]) / s, (R[2, 1] - R[1, 2]) / s)
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
        q = ((R[0, 1] + R[1, 0]) / s, 0.25 * s,
             (R[1, 2] + R[2, 1]) / s, (R[0, 2] - R[2, 0]) / s)
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
        q = ((R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s,
             0.25 * s, (R[1, 0] - R[0, 1]) / s)
    q = np.array(q, dtype=np.float64)
    return q / np.linalg.norm(q)


def _finite(v):
    return v is not None and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)


def select_lights(rows, layers=(), no_layer=False, center=None, radius=None, xy=False):
    lf = [s.lower() for s in layers]
    c = None if center is None else np.asarray(center, dtype=np.float64)
    if c is not None and radius is None:
        raise ValueError("center needs radius")
    out = []
    for r in rows:
        if r.get("type") == "probe_area" or r.get("class") == "idLightProbeArea":
            continue
        ly = r.get("layers") or []
        if lf or no_layer:
            ok = (no_layer and not ly) or any(f in l.lower() for f in lf for l in ly)
            if not ok:
                continue
        if c is not None:
            dv = np.asarray(r["origin_local"], dtype=np.float64) - c
            if xy:
                dv = dv[:2]
            if np.linalg.norm(dv) > radius:
                continue
        out.append(r)
    return out


def _decay_from_falloff(r):
    """game falloffExp -> three.js decay, clamped to a physically usable range."""
    fall = r.get("falloff_exp")
    if isinstance(fall, (int, float)) and math.isfinite(fall):
        return min(max(float(fall), 0.5), 4.0), float(fall)
    return 2.0, None


def _raw_extras(r, t, rgb, centre_applied=False, decay=2.0, falloff_raw=None):
    rad = r.get("radius_render")
    ctr = r.get("center_offset_render")
    raw_color = r.get("color_rgb")
    return {
        "lightColor": (list(raw_color) + [r.get("color_alpha")])
        if raw_color is not None else None,
        "lightRadius": rad,
        "lightRadius_local": ([v / SCALE for v in rad] if _finite(rad) else None),
        "lightRadius_raw": r.get("radius_render_raw"),
        # entity axes, row-major, game frame (rows = the light's own x,y,z; world = A.T @ v).
        # The viewer measures lightRadius along these (ellipsoid falloff); absent = world-aligned.
        "lightAxis": ([float(x) for x in r["axis"]]
                      if _finite(r.get("axis")) and len(r["axis"]) == 9 else None),
        "large_fill": bool(r.get("large_fill")),
        "off_reason": r.get("off_reason"),
        "targeted_by_changer": r.get("targeted_by_changer"),
        "changer": r.get("changer"),
        "lightCenter": ctr,
        "lightCenter_local": ([v / SCALE for v in ctr] if _finite(ctr) else None),
        "light_center_applied": bool(centre_applied),
        "falloffExp": r.get("falloff_exp"),
        "decay": decay,
        "decay_clamped": (falloff_raw is not None
                          and abs(decay - falloff_raw) > 1e-9),
        "penumbraAngle": r.get("penumbra_angle"),
        "noShadows": r.get("no_shadows"),
        "noSpecular": r.get("no_specular"),
        "startOff": r.get("start_off"),
        "off": bool(r.get("start_off")),
        "def": r.get("def") or r.get("entity_def"),
        "entity_class": r.get("class"),
        "lightMaterial": r.get("light_material"),
        "type": t,
        "game_type": r.get("type"),
        "parent": r.get("parent"),
        "inferred_from": r.get("inferred_from"),
        "light_node": r.get("light_node"),
        "maxVisibleRange": r.get("max_visible_range_render"),
        "confidence": list(r.get("confidence") or []),
    }


def convert_light(r, light_scale=DEFAULT_LIGHT_SCALE, range_scale=1.0,
                  use_center_offset=True, inner_frac=0.6):
    """Returns (light_def, node_dict, type) or (None, None, reason)."""
    t = TYPE_MAP.get(r.get("type"), "point")
    if not _finite(r.get("origin_local")) or not _finite(r.get("origin_render")):
        return None, None, "no origin"
    start_off = bool(r.get("start_off"))
    rgb = r.get("color_rgb")
    notes = []
    if not _finite(rgb) or len(rgb) < 3:
        if not start_off:
            return None, None, "colour unreadable"
        rgb = [1.0, 1.0, 1.0]
        mx = 0.0
        notes.append("startOff light has no readable colour; colour 1,1,1 and intensity 0")
    else:
        rgb = [float(x) for x in rgb[:3]]
        mx = max(rgb)
        if mx <= 0 or min(rgb) < 0 or mx > 1000.0:
            if not start_off:
                return None, None, "colour implausible"
            rgb = [1.0, 1.0, 1.0]
            mx = 0.0
            notes.append("startOff light has zero/invalid colour; colour 1,1,1 and intensity 0")
    rad = r.get("radius_render")
    rad_ok = (_finite(rad) and len(rad) == 3
              and all(1e-3 < x < 1e6 for x in rad))
    if t != "directional" and not rad_ok:
        raw = r.get("radius_render_raw")
        if (_finite(raw) and len(raw) == 3
                and all(1e-3 < x <= 200000 for x in raw)):
            rad = raw
            notes.append("radius > 8000 render accepted as a large fill light")
        elif not start_off:
            return None, None, "radius implausible"
        else:
            rad = [1.0, 1.0, 1.0]
            notes.append("startOff light has no readable radius; range 1/128 m")

    A = np.array(r["axis"], dtype=np.float64).reshape(3, 3)
    Lo = np.array(r.get("light_orientation") or np.eye(3).ravel(),
                  dtype=np.float64).reshape(3, 3)
    pos = np.array(r["origin_render"], dtype=np.float64) / SCALE
    ctr = r.get("center_offset_render")
    centre_applied = False
    if use_center_offset:
        if _finite(ctr):
            pos = pos + A.T @ np.array(ctr) / SCALE
            centre_applied = True
        else:
            notes.append("centre offset unreadable, origin used")

    ld = {"type": t, "name": r["name"],
          "color": ([round(c / mx, 6) for c in rgb] if mx > 0 else [1.0, 1.0, 1.0]),
          "intensity": round(mx * light_scale, 6)}
    decay, falloff_raw = _decay_from_falloff(r)
    if t != "directional":
        ld["range"] = round(float(max(rad)) / SCALE * range_scale, 6)
    node = {"name": r["name"], "translation": [round(float(x), 6) for x in yup(pos)]}
    if t in ("spot", "directional"):
        sp = r.get("spot") or {}
        tg = np.array(sp.get("target") or [1.0, 0.0, 0.0], dtype=np.float64)
        if not np.all(np.isfinite(tg)) or np.linalg.norm(tg) < 1e-6:
            tg = np.array([1.0, 0.0, 0.0])
            notes.append("spot target unreadable, +X assumed")
        dw = A.T @ (Lo.T @ (tg / np.linalg.norm(tg)))
        dy = yup(dw / np.linalg.norm(dw))
        node["rotation"] = [round(x, 7) for x in quat_from_minus_z(dy)]
        if t == "spot":
            tl = np.linalg.norm(tg)
            half = math.atan2(max(np.linalg.norm(sp.get("right", [0, 0, 0])),
                                  np.linalg.norm(sp.get("up", [0, 0, 0]))), tl)
            outer = min(max(half, math.radians(2)), math.radians(80))
            pen = r.get("penumbra_angle")
            if isinstance(pen, (int, float)) and math.isfinite(pen) and pen > 0:
                inner = max(0.0, outer - math.radians(pen))
            else:
                inner = outer * inner_frac
            inner = min(inner, outer - 1e-4)
            ld["spot"] = {"innerConeAngle": round(inner, 6),
                          "outerConeAngle": round(outer, 6)}
    raw = _raw_extras(r, t, rgb, centre_applied, decay, falloff_raw)
    if notes:
        raw["confidence"] = raw.get("confidence", []) + notes
    node["extras"] = raw
    ld["extras"] = raw
    return ld, node, t


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    T = np.eye(4)
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        T[:3, :3] = R
    if "translation" in n:
        T[:3, 3] = n["translation"]
    return T


def add_lights(gltf, rows, light_scale=DEFAULT_LIGHT_SCALE, range_scale=1.0,
               use_center_offset=False, inner_frac=0.6, split_by_layer=False):
    """Append lights for `rows` (already selected) to the gltf dict in place."""
    ext = gltf.setdefault("extensions", {}).setdefault(EXT, {"lights": []})
    lights = ext["lights"]
    nodes = gltf.setdefault("nodes", [])
    scene = gltf["scenes"][gltf.get("scene", 0)]
    roots = scene["nodes"]
    stats = {"selected": len(rows), "added": 0, "skipped": {}, "by_type": {},
             "node_indices": [], "on": 0, "off": 0, "moveable": 0,
             "moveable_unparented": 0}

    mesh_by_name = {}
    for i, n in enumerate(nodes):
        if "mesh" in n and n.get("name"):
            mesh_by_name.setdefault(n["name"], i)

    group_root = group_on = group_off = None
    if rows:
        group_root = len(nodes)
        group_on = group_root + 1
        group_off = group_root + 2
        nodes.append({"name": "lights", "children": [group_on, group_off],
                      "extras": {"group": "lights"}})
        nodes.append({"name": "lights_on", "children": [],
                      "extras": {"group": "lights", "state": "on"}})
        nodes.append({"name": "lights_off", "children": [],
                      "extras": {"group": "lights", "state": "off"}})
        roots.append(group_root)

    for r in rows:
        ld, node, info = convert_light(r, light_scale, range_scale,
                                       use_center_offset, inner_frac)
        if ld is None:
            stats["skipped"].setdefault(info, []).append(r.get("name"))
            continue
        lights.append(ld)
        node["extensions"] = {EXT: {"light": len(lights) - 1}}
        nodes.append(node)
        ni = len(nodes) - 1
        stats["node_indices"].append(ni)
        stats["added"] += 1
        stats["by_type"][info] = stats["by_type"].get(info, 0) + 1
        parent_name = r.get("parent")
        parent_i = mesh_by_name.get(parent_name) if parent_name else None
        if parent_i is not None:
            P = _node_matrix(nodes[parent_i])
            # node["translation"] already holds the light centre (origin + lightCenter)
            world = np.r_[np.array(node["translation"], dtype=np.float64), 1.0]
            rel = np.linalg.inv(P) @ world
            node["translation"] = [round(float(x), 6) for x in rel[:3]]
            if "rotation" in node:
                q = node["rotation"]
                x, y, z, w = q
                R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                              [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                              [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
                Rl = np.linalg.inv(P[:3, :3]) @ R
                node["rotation"] = [round(float(x), 7) for x in quat_from_matrix(Rl)]
            nodes[parent_i].setdefault("children", []).append(ni)
            node["extras"]["parent_prop"] = parent_name
            stats["moveable"] += 1
        else:
            if parent_name:
                stats["moveable_unparented"] += 1
            gi = group_off if r.get("start_off") else group_on
            nodes[gi]["children"].append(ni)
            key = "off" if r.get("start_off") else "on"
            stats[key] += 1
    used = gltf.setdefault("extensionsUsed", [])
    if stats["added"] and EXT not in used:
        used.append(EXT)
    if not lights:
        gltf["extensions"].pop(EXT)
        if not gltf["extensions"]:
            gltf.pop("extensions")
        # remove empty groups if nothing was added
        for _ in range(3):
            if len(nodes) and nodes[-1].get("name") in ("lights", "lights_on", "lights_off"):
                nodes.pop()
    return stats


def check_gltf_lights(j):
    """Returns list of problems (empty = OK)."""
    bad = []
    lights = (j.get("extensions") or {}).get(EXT, {}).get("lights", [])
    used = EXT in (j.get("extensionsUsed") or [])
    nn = len(j.get("nodes", []))
    seen = set()
    for i, n in enumerate(j.get("nodes", [])):
        e = (n.get("extensions") or {}).get(EXT)
        if e is None:
            continue
        k = e.get("light")
        if not isinstance(k, int) or not 0 <= k < len(lights):
            bad.append("node %d: light index %r out of range (%d lights)" % (i, k, len(lights)))
            continue
        seen.add(k)
        if "mesh" in n:
            bad.append("node %d has both mesh and light" % i)
        if "rotation" in n:
            q = n["rotation"]
            if abs(sum(x * x for x in q) - 1) > 1e-4:
                bad.append("node %d: rotation not unit" % i)
        for c in n.get("children", []):
            if not 0 <= c < nn:
                bad.append("node %d: child %d out of range" % (i, c))
        ex = n.get("extras") or {}
        for key in ("lightColor", "lightRadius", "falloffExp", "noShadows",
                    "startOff", "def", "lightMaterial"):
            if key not in ex:
                bad.append("node %d: extras missing %s" % (i, key))
    if lights and not used:
        bad.append("KHR_lights_punctual missing from extensionsUsed")
    if len(seen) != len(lights):
        bad.append("%d light defs are not referenced by any node" % (len(lights) - len(seen)))
    for k, l in enumerate(lights):
        t = l.get("type")
        if t not in ("point", "spot", "directional"):
            bad.append("light %d bad type %r" % (k, t))
        if not (isinstance(l.get("color"), list) and len(l["color"]) == 3
                and all(0 <= c <= 1 for c in l["color"])):
            bad.append("light %d bad colour" % k)
        if not (isinstance(l.get("intensity"), (int, float)) and l["intensity"] >= 0):
            bad.append("light %d bad intensity" % k)
        if "range" in l and (t == "directional" or l["range"] <= 0):
            bad.append("light %d bad range" % k)
        if t == "spot":
            s = l.get("spot", {})
            i_, o_ = s.get("innerConeAngle", 0), s.get("outerConeAngle", math.pi / 4)
            if not (0 <= i_ < o_ <= math.pi / 2):
                bad.append("light %d bad cone %r" % (k, s))
    for s in j.get("scenes", []):
        for c in s.get("nodes", []):
            if not 0 <= c < nn:
                bad.append("scene node %d out of range" % c)
    # group check: non-parented lights must be under lights_on/lights_off
    names = {n.get("name"): i for i, n in enumerate(j.get("nodes", []))}
    if "lights" in names and "lights_on" in names and "lights_off" in names:
        for g in ("lights_on", "lights_off"):
            for c in j["nodes"][names[g]].get("children", []):
                if not 0 <= c < nn:
                    bad.append("%s child %d out of range" % (g, c))
    return bad


# ------------------------------------------------------------------ GLB helpers
def read_glb(path):
    d = open(path, "rb").read()
    magic, ver, ln = struct.unpack_from("<4sII", d, 0)
    if magic != b"glTF" or ver != 2 or ln != len(d):
        raise ValueError("not a valid GLB 2.0: %s" % path)
    pos, chunks = 12, []
    while pos < len(d):
        cl, ct = struct.unpack_from("<I4s", d, pos)
        chunks.append((ct, d[pos + 8:pos + 8 + cl]))
        pos += 8 + cl
    if not chunks or chunks[0][0] != b"JSON":
        raise ValueError("first chunk is not JSON")
    return json.loads(chunks[0][1].decode("utf-8")), chunks[1:]


def write_glb(path, j, rest_chunks):
    js = json.dumps(j, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    total = 12 + 8 + len(js) + sum(8 + len(c) for _, c in rest_chunks)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON")); f.write(js)
        for ct, c in rest_chunks:
            f.write(struct.pack("<I4s", len(c), ct)); f.write(c)


def add_filter_args(ap):
    ap.add_argument("--layer", action="append", default=[])
    ap.add_argument("--no-layer", action="store_true")
    ap.add_argument("--center")
    ap.add_argument("--radius", type=float)
    ap.add_argument("--xy", action="store_true")
    ap.add_argument("--light-scale", type=float, default=DEFAULT_LIGHT_SCALE,
                    help="glTF intensity = max(rgb) * S (default %(default)s)")
    ap.add_argument("--range-scale", type=float, default=1.0,
                    help="range = max(radius)/128 * R (default 1)")
    ap.add_argument("--light-center-offset", dest="light_center_offset",
                    action="store_true", default=True, help=argparse.SUPPRESS)
    ap.add_argument("--no-light-center", dest="light_center_offset",
                    action="store_false",
                    help="place lights at the entity origin instead of the lightCenter")
    ap.add_argument("--spot-inner-frac", type=float, default=0.6)
    ap.add_argument("--split-by-layer", action="store_true")


def select_from_args(rows, a):
    c = [float(x) for x in a.center.split(",")] if a.center else None
    if c is not None and a.radius is None:
        raise SystemExit("--center needs --radius")
    return select_lights(rows, a.layer, a.no_layer, c, a.radius, a.xy)


def report(stats):
    print("lights selected: %d, added: %d %s (on %d, off %d, moveable %d, unparented %d)"
          % (stats["selected"], stats["added"], stats["by_type"], stats["on"],
             stats["off"], stats["moveable"], stats["moveable_unparented"]))
    for k, v in stats["skipped"].items():
        print("  skipped (%s): %s" % (k, ", ".join(map(str, v[:6]))))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", metavar="GLB", required=True)
    a = ap.parse_args()
    j, _ = read_glb(a.check)
    probs = check_gltf_lights(j)
    n = len((j.get("extensions") or {}).get(EXT, {}).get("lights", []))
    print("%s: %d lights, %s" % (a.check, n, "OK" if not probs else "PROBLEMS"))
    for p in probs:
        print("  ", p)
    sys.exit(1 if probs else 0)
