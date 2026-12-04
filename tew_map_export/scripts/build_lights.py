#!/usr/bin/env python3
"""build_lights.py -- save snapshot -> lights.json (decoded idLight records).

Slices every idLight / idLightProbeArea record out of the decompressed save
(`parse_save_entities.py --out-bin`) using the parsed entity table, then runs
light_records.parse_lights on them. Field layout: docs/light_format.md.

    python build_lights.py --save dump\\saves\\save.bin \
        --entities dump\\saves\\entities.json --out dump\\gltf_inputs\\lights.json

Records end at the next parsed entity (at most 6000 bytes).
"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import light_records          # noqa: E402
import parse_save_entities as PSE   # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", required=True, help="instance*.zwei or decompressed .bin")
    ap.add_argument("--entities", default="", help="entities JSON from parse_save_entities "
                                                   "(re-parsed from the save if omitted)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    d, _ = PSE.decompress_save(open(a.save, "rb").read())
    rows = json.load(open(a.entities)) if a.entities else PSE.build_rows(d)
    rows.sort(key=lambda r: r["offset"])
    blob = bytearray()
    sel = []
    for i, r in enumerate(rows):
        if not r["class"].startswith("idLight"):
            continue
        o = r["offset"]
        e = rows[i + 1]["offset"] if i + 1 < len(rows) else len(d)
        e = min(e, o + 6000)
        sel.append({"kind": "light", "name": r["name"], "class": r["class"],
                    "entity_def": r.get("entity_def"), "layers": r["layers"],
                    "models": r["models"], "origin_render": r["origin_render"],
                    "axis": r["axis"], "offset_in_blob": len(blob), "length": e - o,
                    "save_offset": o})
        blob.extend(d[o:e])
    with tempfile.TemporaryDirectory() as td:
        bp, jp = os.path.join(td, "records.bin"), os.path.join(td, "records.json")
        open(bp, "wb").write(blob)
        json.dump(sel, open(jp, "w"))
        lights = light_records.parse_lights(bp, jp)
    json.dump(lights, open(a.out, "w"), indent=1)
    by = {}
    for L in lights:
        by[L.get("type", "?")] = by.get(L.get("type", "?"), 0) + 1
    print("%d light records -> %s  %s" % (len(lights), a.out, by))


if __name__ == "__main__":
    main()
