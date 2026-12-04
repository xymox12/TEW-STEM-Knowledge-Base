#!/usr/bin/env python3
"""emissive_tex.py -- write `<material>_e.png` emissive textures for a chapter.

TEW material decls have no `emissive*` key.  A surface glows through an
additive pass (`addprogram basicadd`) whose glow texture is `transmap`
(usually `*_add`), or through an illumination `materialmap` (`*_i`) on a
fixture/sign.  Both are standalone `.bimage` files, often shipped in another
package; `pkg_textures.py` resolves them globally.

Rules (stage 8b):
  * `addprogram basicadd`                 -> emissive (source "add")
  * `materialmap *_i/_i_ng` on a fixture  -> emissive (source "i-map")
  * `blendprogram lppbinkpassblend*`      -> screen, diffuse * small factor
  * `environmentadd` / `basicfilter`      -> NOT emission (env/reflection or
                                             multiplicative filter)
  * `stageprogram lppsky`, probe areas    -> excluded

Writes <out>/<safe>_e.png, <out>/emission.json and removes `_e.png` files that
a previous run wrote for materials that are no longer emissive.

    python emissive_tex.py --game GAME --pkg CHAPTER.tangoresource \
        --materials materials.json --out textures --mip 1 \
        --index dump/textures/_index/global_bimages.json [--screen-factor 0.35]
"""
import argparse
import json
import os
import re
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bimage  # noqa: E402
import pkg_textures  # noqa: E402
import tango_extract  # noqa: E402
import transmap_tex  # noqa: E402

EMISSIVE_NAME = re.compile(
    r"bulb|lamp|neon|light_|_light|sconce|chandelier|hanglight|lantern|"
    r"sign|billboard|warninglight|searchlight|torch|shopsign|glow", re.I)


def getp(params, key):
    if not isinstance(params, dict):
        return None
    if key in params:
        return params[key]
    low = key.lower()
    for k, v in params.items():
        if str(k).lower() == low:
            return v
    return None


def color_rgb(params):
    v = getp(params, "color")
    if isinstance(v, list) and len(v) >= 3:
        return [max(0.0, float(x)) for x in v[:3]], (float(v[3]) if len(v) > 3 else None)
    return None, None


def classify(name, m):
    p = m.get("params") or {}
    add = str(getp(p, "addprogram") or "").strip('"').lower()
    stage = str(getp(p, "stageprogram") or "").strip('"').lower()
    blend = str(getp(p, "blendprogram") or "").strip('"').lower()
    mm = str(getp(p, "materialmap") or "").strip('"').lower()
    n = name.lower()
    if "probearea" in n or n.startswith("textures/common/"):
        return "probe/common", None
    if "lppsky" in stage or "/sky/" in n or n.startswith("materials/sky/"):
        return "sky", None
    if add.startswith("basicadd"):
        return "add", getp(p, "transmap") or getp(p, "transmissionmap")
    if blend.startswith("lppbinkpassblend"):
        return "screen", None
    if mm.endswith("_i_ng") or mm.endswith("_i"):
        if n.startswith("characters/") or not EMISSIVE_NAME.search(n):
            return "i-map (non-fixture)", None
        return "i-map", mm
    if add.startswith("basicfilter"):
        return "basicfilter (multiplicative)", None
    if "environmentadd" in stage:
        return "environmentadd", None
    return None, None


def decode_to_png(pkg, entry, path, mip):
    with tempfile.NamedTemporaryFile(suffix=".bimage", delete=False) as fh:
        fh.write(pkg.payload(entry))
        tmp = fh.name
    try:
        rgba = transmap_tex.decode(open(tmp, "rb").read(), mip)
    finally:
        os.unlink(tmp)
    rgb = rgba[..., :3]
    if int(rgb.max()) == 0:
        return None, "black texture"
    Image.fromarray(rgb, "RGB").save(path, optimize=True)
    return [int(x) for x in rgb.shape[1::-1]], None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", required=True)
    ap.add_argument("--pkg", required=True)
    ap.add_argument("--materials", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mip", type=int, default=1)
    ap.add_argument("--index", required=True)
    ap.add_argument("--screen-factor", type=float, default=0.35)
    a = ap.parse_args(argv)

    chapter_pkg = os.path.basename(a.pkg)
    if chapter_pkg.lower().endswith(".tangoresource"):
        chapter_pkg = chapter_pkg[:-len(".tangoresource")]
    mats = json.load(open(a.materials, encoding="utf-8")).get("materials", {})
    index = pkg_textures.load_index(a.game, a.index, verbose=True)
    os.makedirs(a.out, exist_ok=True)

    prev = {}
    prev_path = os.path.join(a.out, "emission.json")
    if os.path.isfile(prev_path):
        try:
            prev = json.load(open(prev_path, encoding="utf-8")).get("materials", {})
        except (OSError, ValueError):
            prev = {}

    entries = {}
    stats = {"candidates": 0, "emissive": 0, "by_source": {}, "screens": 0,
             "missing_texture": [], "black_texture": [], "skipped": {},
             "borrowed": [], "same_package": 0}
    for name, m in sorted(mats.items()):
        source, tex = classify(name, m)
        if source is None:
            continue
        if source.startswith(("probe", "sky", "basicfilter", "environmentadd",
                              "i-map (non-fixture)")):
            stats["skipped"][source] = stats["skipped"].get(source, 0) + 1
            continue
        stats["candidates"] += 1
        params = m.get("params") or {}
        safe = name.replace("/", "__")
        rgb, alpha = color_rgb(params)
        if source == "screen":
            if a.screen_factor <= 0:
                stats["skipped"]["screen (--screen-emissive 0)"] = (
                    stats["skipped"].get("screen (--screen-emissive 0)", 0) + 1)
                continue
            factor = [a.screen_factor] * 3
            strength = 1.0
            entries[name] = {
                "source": "screen", "texture": None,
                "texture_file": None, "texture_package": chapter_pkg,
                "cross_package": False, "factor": factor, "strength": strength,
                "color_rgb": rgb, "color_alpha": alpha,
                "blendprogram": getp(params, "blendprogram"),
                "reuse_base_texture": True,
                "note": "diffuse x screen factor; no static screen texture",
            }
            stats["emissive"] += 1
            stats["screens"] += 1
            stats["by_source"]["screen"] = stats["by_source"].get("screen", 0) + 1
            continue
        hit = pkg_textures.find_texture(index, tex, prefer_package=chapter_pkg)
        if not hit:
            stats["missing_texture"].append({"material": name, "texture": tex,
                                             "source": source})
            continue
        src_pkg_path = os.path.join(a.game, "base", hit["package"] + ".tangoresource")
        if hit["package"] == chapter_pkg:
            src_pkg = tango_extract.Package(a.pkg)
            stats["same_package"] += 1
            cross = False
        else:
            src_pkg = tango_extract.Package(src_pkg_path)
            stats["borrowed"].append({"material": name, "texture": tex,
                                      "package": hit["package"],
                                      "package_path": src_pkg_path})
            cross = True
        target = os.path.join(a.out, safe + "_e.png")
        size, err = decode_to_png(src_pkg, hit["entry"], target, a.mip)
        if err:
            stats["black_texture"].append({"material": name, "texture": tex,
                                           "source": source, "reason": err})
            continue
        factor = rgb or [1.0, 1.0, 1.0]
        strength = max(factor) if max(factor) > 1.0 else 1.0
        if strength > 1.0:
            factor = [c / strength for c in factor]
        entries[name] = {
            "source": source, "texture": tex, "texture_file": os.path.basename(target),
            "texture_package": hit["package"], "texture_entry": hit["entry"],
            "texture_name": hit["name"], "cross_package": cross,
            "factor": [round(float(c), 6) for c in factor],
            "strength": round(float(strength), 6),
            "color_rgb": rgb, "color_alpha": alpha,
            "addprogram": getp(params, "addprogram"),
            "stageprogram": getp(params, "stageprogram"),
            "materialmap": getp(params, "materialmap"),
            "transmap": getp(params, "transmap") or getp(params, "transmissionmap"),
            "size": size,
        }
        stats["emissive"] += 1
        stats["by_source"][source] = stats["by_source"].get(source, 0) + 1

    # remove stale `_e.png` from the previous run (only exact files we wrote)
    keep = {e["texture_file"] for e in entries.values() if e.get("texture_file")}
    removed = []
    for old in prev.values():
        fn = old.get("texture_file")
        if fn and fn not in keep:
            p = os.path.join(a.out, fn)
            if os.path.isfile(p) and fn.endswith("_e.png"):
                os.unlink(p)
                removed.append(fn)

    out = {"package": chapter_pkg, "mip": a.mip,
           "screen_factor": a.screen_factor,
           "materials": entries, "stats": stats,
           "stale_removed": sorted(removed)}
    tmp = prev_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, prev_path)
    print("emissive: %d material(s) %s; screens %d; borrowed %d; missing %d; stale removed %d"
          % (stats["emissive"], stats["by_source"], stats["screens"],
             len(stats["borrowed"]), len(stats["missing_texture"]), len(removed)))
    for m in stats["missing_texture"][:8]:
        print("  [emissive] missing texture: %s (%s)" % (m["material"], m["texture"]))
    for b in stats["borrowed"][:8]:
        print("  [emissive] borrowed from %s: %s" % (b["package"], b["texture"]))


if __name__ == "__main__":
    main()
