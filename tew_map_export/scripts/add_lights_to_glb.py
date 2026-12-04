#!/usr/bin/env python3
"""add_lights_to_glb.py -- add KHR_lights_punctual lights from lights.json to an EXISTING .glb.

Only the JSON chunk is rewritten; the BIN chunk (and any other chunk) is copied byte for byte.
Same filters as tew_gltf_export.py (--layer/--no-layer/--center/--radius/--xy/--split-by-layer).
The glb must use the same coordinate setup as the exporter (Y-up from Z-up local units, no root transform).

  python add_lights_to_glb.py --in fileroom_textured_slim.glb --lights lights.json --out fileroom.glb \
      --center=-4.5,7.1,0 --radius=12
Conversion rules: see tew_lights.py.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tew_lights as TL


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--lights", required=True)
    ap.add_argument("--out", required=True)
    TL.add_filter_args(ap)
    a = ap.parse_args(argv)
    j, rest = TL.read_glb(a.inp)
    if TL.EXT in (j.get("extensions") or {}) or any(TL.EXT in (n.get("extensions") or {}) for n in j.get("nodes", [])):
        raise SystemExit("input already contains KHR_lights_punctual lights; run on the light-free glb")
    rows = json.load(open(a.lights))
    sel = TL.select_from_args(rows, a)
    st = TL.add_lights(j, sel, a.light_scale, a.range_scale, a.light_center_offset, a.spot_inner_frac, a.split_by_layer)
    TL.report(st)
    probs = TL.check_gltf_lights(j)
    if probs:
        raise SystemExit("light check failed:\n  " + "\n  ".join(probs))
    TL.write_glb(a.out, j, rest)
    print("wrote %s (%d bytes)" % (a.out, os.path.getsize(a.out)))


if __name__ == "__main__":
    main()
