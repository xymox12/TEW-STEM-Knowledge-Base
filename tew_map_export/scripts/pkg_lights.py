#!/usr/bin/env python3
"""pkg_lights.py -- decode every light in a chapter package, save-free.

The chapter package's entity table stores the same idLight member block as a
save snapshot (verified on chapter 6: 167/203 identical, the rest differ only
where the save had damaged bytes).  This script slices those records out and
decodes them with `light_records.py`, so no save file or game executable is
needed.

`idProp_MoveableLight` lamps have no idLight block; their parameters live in
`generated/decls/entitydef/<def>.decl` as `lightInfo { radius, color, ... }`.
They are emitted as point lights with `parent` = the prop entity name so the
glTF can attach them to the prop's node.

    python pkg_lights.py --pkg CHAPTER.tangoresource --entities entities.json \
        --out lights.json [--stats lights_stats.json]
"""
import argparse
import json
import os
import re
import struct
import sys
import tempfile
import collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import light_records  # noqa: E402
import tango_extract  # noqa: E402

SCALE = 128.0
LIGHT_INFO = re.compile(r"lightInfo\s*=\s*\{(.*?)\}\s*\}", re.S)
NUM = re.compile(r'([A-Za-z_]+)\s*=\s*([-+0-9.eE]+|"[^"]*"|\{[^}]*\})')


def find_payload(pkg):
    for i, (a, o, c, u) in enumerate(pkg.entries):
        d = pkg.payload(i)
        if d[:4] == struct.pack(">I", 5) and b"idWorldspawn" in d[:64]:
            return d
    raise ValueError("no entity table in package")


def _vec(s):
    return [float(x) for x in re.findall(r"[-+0-9.eE]+", s)[:3]]


def parse_light_info(text):
    m = LIGHT_INFO.search(text)
    if not m:
        return None
    kv = {k.lower(): v for k, v in NUM.findall(m.group(1))}
    col = kv.get("color") or ""
    rgb = _vec(col) if col else [1.0, 1.0, 1.0]
    try:
        radius = float(re.findall(r"[-+0-9.eE]+", kv.get("radius", "0"))[0])
    except (TypeError, IndexError, ValueError):
        radius = 0.0
    try:
        falloff = float(re.findall(r"[-+0-9.eE]+", kv.get("falloff", "1"))[0])
    except (TypeError, IndexError, ValueError):
        falloff = 1.0
    shadow = str(kv.get("shadow", "")).lower() == "true"
    return {"radius": radius, "color_rgb": rgb, "falloff": falloff,
            "shadow": shadow,
            "material": (kv.get("material") or "NULL").strip('"'),
            "node": (kv.get("node") or "").strip('"'),
            "set": kv.get("set")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pkg", required=True)
    ap.add_argument("--entities", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stats", default="")
    a = ap.parse_args(argv)

    rows = json.load(open(a.entities, encoding="utf-8"))
    pkg = tango_extract.Package(a.pkg)
    payload = find_payload(pkg)
    classes = collections.Counter(r["class"] for r in rows
                                  if "light" in r["class"].lower())

    light_rows = sorted([r for r in rows if r["class"].startswith("idLight")
                         or r["class"] == "idLightProbeArea"],
                        key=lambda r: r["offset"])
    blob = bytearray()
    sel = []
    for i, r in enumerate(light_rows):
        o = r["offset"]
        e = light_rows[i + 1]["offset"] if i + 1 < len(light_rows) else len(payload)
        e = min(e, o + 6000)
        sel.append({"kind": "light", "name": r["name"], "class": r["class"],
                    "entity_def": r.get("entity_def"), "layers": r["layers"],
                    "models": r.get("models") or [], "origin_render": r["origin_render"],
                    "axis": r["axis"], "offset_in_blob": len(blob), "length": e - o,
                    "save_offset": o})
        blob.extend(payload[o:e])
    with tempfile.TemporaryDirectory() as td:
        bp, jp = os.path.join(td, "b.bin"), os.path.join(td, "r.json")
        open(bp, "wb").write(blob)
        json.dump(sel, open(jp, "w"))
        # package records are not save snapshots: no filler-byte float test (MAPF-OI-48)
        decoded = light_records.parse_lights(bp, jp, damage_filter=False)
    by_name = {r["name"]: r for r in rows}
    lights = []
    for L in decoded:
        r = by_name.get(L["name"])
        if not r or r["class"] != "idLight":
            continue
        L["entity_class"] = "idLight"
        L["entity_def"] = r.get("entity_def")
        L["models"] = r.get("models") or []
        L["parent"] = None
        lights.append(L)

    # ---- zero-colour / oversized-radius lights
    #  * zero colour: export off rather than dropping.  Check whether any
    #    idTarget_LightParamChanger / idTarget_LightControl record names the
    #    light (the shipped table stores no target name, so this is usually
    #    false; the flag is kept in extras).
    #  * a radius > 8000 render units is nulled by light_records.  Large
    #    positive values (up to 200k render = 1562 m) are large fill lights;
    #    accept them but park them in lights_off.  Negative/tiny/huge values
    #    are damaged and stay dropped.
    zero_names = [L["name"] for L in lights
                  if L.get("color_rgb") and max(L["color_rgb"]) <= 0]
    rows_sorted = sorted(rows, key=lambda r: r["offset"])
    pos = {r["name"]: i for i, r in enumerate(rows_sorted)}
    changers = [r for r in rows_sorted
                if r["class"] in ("idTarget_LightParamChanger", "idTarget_LightControl")]
    targeted = {}
    for r in changers:
        i = pos[r["name"]]
        o = r["offset"]
        e = rows_sorted[i + 1]["offset"] if i + 1 < len(rows_sorted) else len(payload)
        blob = payload[o:min(e, o + 8000)]
        for n in zero_names:
            if n.encode() in blob:
                targeted[n] = r["name"]
    zero_off = large_off = 0
    for L in lights:
        rgb = L.get("color_rgb") or []
        if rgb and max(rgb) <= 0:
            L["start_off"] = True
            L["on"] = False
            L["off_reason"] = "zero colour; parked off"
            L["targeted_by_changer"] = L["name"] in targeted
            L["changer"] = targeted.get(L["name"])
            zero_off += 1
        raw = L.get("radius_render_raw")
        if (L.get("type") != "LIGHT_PARALLEL" and not L.get("radius_render")
                and raw and all(1e-3 < v <= 200000 for v in raw)):
            L["radius_render"] = raw
            L["radius_local"] = [v / SCALE for v in raw]
            L["large_fill"] = True
            L["start_off"] = True
            L["on"] = False
            L["off_reason"] = "raw radius > 8000 render (large fill); parked off"
            large_off += 1

    # ---- idProp_MoveableLight: parameters come from the entitydef's lightInfo
    decl_cache = {}
    def decl_text(def_name):
        key = "generated/decls/entitydef/" + def_name.lower() + ".decl"
        if key in decl_cache:
            return decl_cache[key]
        for i, (aa, oo, cc, uu) in enumerate(pkg.entries):
            n = pkg.name_of(aa).replace("\\", "/").lower()
            if n == key:
                decl_cache[key] = pkg.payload(i).decode("latin-1", "replace")
                return decl_cache[key]
        decl_cache[key] = None
        return None

    moveable = [r for r in rows if r["class"] == "idProp_MoveableLight"]
    inferred = 0
    no_lightinfo = []
    for r in moveable:
        txt = decl_text(r.get("entity_def") or "")
        info = parse_light_info(txt) if txt else None
        if not info:
            no_lightinfo.append(r["name"])
            continue
        radius = info["radius"]
        lights.append({
            "name": r["name"], "class": "idProp_MoveableLight",
            "entity_class": "idProp_MoveableLight", "def": r.get("entity_def"),
            "entity_def": r.get("entity_def"),
            "type": "LIGHT_POINT", "origin_render": r["origin_render"],
            "origin_local": [v / SCALE for v in r["origin_render"]],
            "axis": r["axis"], "layers": r["layers"], "models": r.get("models") or [],
            "color_rgb": info["color_rgb"], "color_alpha": 1.0,
            "radius_render": [radius, radius, radius],
            "radius_local": [radius / SCALE] * 3,
            "center_offset_render": [0.0, 0.0, 0.0],
            "center_offset_local": [0.0, 0.0, 0.0],
            "spot": None, "falloff_exp": info["falloff"], "penumbra_angle": None,
            "start_off": False, "on": True,
            "no_shadows": not info["shadow"], "no_specular": None,
            "light_material": (None if info["material"] in ("", "NULL")
                               else info["material"]),
            "max_visible_range_render": None,
            "light_type_raw": 0, "parent": r["name"],
            "inferred_from": "entitydef lightInfo",
            "light_node": info.get("node"), "light_set": info.get("set"),
            "confidence": ["inferred from the entitydef lightInfo block"],
            "damaged_fields": [],
        })
        inferred += 1

    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(lights, fh, indent=1)
    os.replace(tmp, a.out)

    skipped = {k: v for k, v in classes.items()
               if k not in ("idLight", "idProp_MoveableLight")}
    short = {"LIGHT_POINT": "point", "LIGHT_SPOT": "spot",
             "LIGHT_PARALLEL": "directional"}
    by_type = collections.Counter(short.get(L.get("type"), "point") for L in lights)
    stats = {
        "encoded": len(lights),
        "idlight": sum(1 for L in lights if L["class"] == "idLight"),
        "moveable": inferred,
        "moveable_without_lightinfo": len(no_lightinfo),
        "types": dict(by_type),
        "start_off": sum(1 for L in lights if L.get("start_off")),
        "zero_color_off": zero_off,
        "large_fill_off": large_off,
        "zero_color_targeted_by_changer": len(targeted),
        "skipped_classes": skipped,
        "skipped_total": sum(skipped.values()),
        "no_color": sum(1 for L in lights if not L.get("color_rgb")),
        "no_radius": sum(1 for L in lights if L.get("type") != "LIGHT_PARALLEL"
                         and not L.get("radius_render")),
    }
    if a.stats:
        with open(a.stats + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(stats, fh, indent=1)
        os.replace(a.stats + ".tmp", a.stats)
    print("lights: %d encoded (%d idLight, %d moveable) %s; startOff %d; skipped %s"
          % (len(lights), stats["idlight"], inferred, by_type, stats["start_off"],
             skipped))
    if no_lightinfo:
        print("  moveable without lightInfo: %s" % ", ".join(no_lightinfo[:6]))


if __name__ == "__main__":
    main()
