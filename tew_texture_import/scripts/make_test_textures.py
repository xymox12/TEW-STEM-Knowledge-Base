#!/usr/bin/env python3
"""Build the three swap payloads for the hair loose-file test (no general encoder).

Outputs under ``<work>/session/swap``:

* one ``<donor>_donor.bimage`` per requested donor: the donor's original bytes,
  unmodified, ready to be copied to the target's loose path;
* ``<target>_magenta.bimage``: the target's header copied byte for byte, every
  record rebuilt with one repeated solid-magenta BC3 block.  This is the
  hand-built texture the stage-1 plan allows (no encoder).

It also prints the loose destination path (``base\\generated\\textures\\...``)
and verifies the magenta payload by decoding it again with the reference
codec.

Usage:
    python scripts/make_test_textures.py
    python scripts/make_test_textures.py --target pl0010_hair_c_ng \
        --donors pl1010_hair_c_ng,pl9000_hair_c_ng
"""
import argparse
import hashlib
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

config.add_reference_scripts_to_path()
import bimage_header
from tango_extract import Package

OUT = config.SESSION / "swap"


def rows_for(stem):
    rows = []
    with open(str(config.INDEX / "bimages.json"), encoding="utf-8") as f:
        for b in json.load(f):
            if os.path.splitext(os.path.basename(b["name"]))[0].lower() == stem.lower():
                rows.append(b)
    rows.sort(key=lambda b: (b["package"] != "an_emergency_call", b["package"]))
    return rows


def payload_of(row):
    pkg = Package(str(config.BASE / (row["package"] + ".tangoresource")))
    return pkg.payload(row["entry"])


def bc3_magenta_block():
    """BC3 block: alpha 255 everywhere, colour c0 = magenta, indices 0."""
    alpha = struct.pack("<BB", 0xFF, 0xFF) + b"\x00" * 6
    colour = struct.pack("<HHI", 0xF81F, 0x0000, 0)   # c0 > c1 -> 4-colour, idx 0 = c0
    return alpha + colour


def magenta_payload(original):
    h = bimage_header.parse_bytes(original)
    if h["top_codec"] != "BC3":
        raise SystemExit("target is %s, this builder only handles BC3" % h["top_codec"])
    block = bc3_magenta_block()
    out = bytearray(original[:bimage_header.HEADER_SIZE])
    for r in h["records"]:
        blocks = max(1, (r["w"] + 3) // 4) * max(1, (r["h"] + 3) // 4)
        data = block * blocks
        if len(data) != r["size"]:
            raise SystemExit("record %dx%d: rebuilt %d bytes, original %d"
                             % (r["w"], r["h"], len(data), r["size"]))
        out += struct.pack(">5I", r["mip"], r["face"], r["w"], r["h"], r["size"])
        out += data
    if h["trailing"]:
        out += original[h["records_end"]:]
    return bytes(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default="pl0010_hair_c_ng")
    ap.add_argument("--donors", default="pl1010_hair_c_ng,pl9000_hair_c_ng")
    ap.add_argument("--spec-target", default="pl0000_head_s_ng")
    ap.add_argument("--spec-donor", default="pl9000_head_s_ng")
    a = ap.parse_args(argv)
    config.ensure_work_dirs()
    OUT.mkdir(parents=True, exist_ok=True)

    trows = rows_for(a.target)
    if not trows:
        raise SystemExit("target not found: %s" % a.target)
    trow = trows[0]
    original = payload_of(trow)
    th = trow["header"]
    out = {"target": {"stem": a.target, "resource": trow["name"],
                      "package": trow["package"], "entry": trow["entry"],
                      "loose_path": trow["name"].replace("/", "\\"),
                      "width": th["width"], "height": th["height"],
                      "mips": th["mip_count"], "codec": th["top_codec"],
                      "fmt": th["fmt"],
                      "sha256": hashlib.sha256(original).hexdigest()},
           "donors": [], "magenta": None,
           "note": "loose root is <game>\\base\\ + the internal resource name"}

    for stem in [d.strip() for d in a.donors.split(",") if d.strip()]:
        rows = rows_for(stem)
        if not rows:
            print("WARN donor not found:", stem)
            continue
        drow = rows[0]
        data = payload_of(drow)
        dh = drow["header"]
        same_shape = (dh["width"] == th["width"] and dh["height"] == th["height"]
                      and dh["mip_count"] == th["mip_count"]
                      and dh["top_codec"] == th["top_codec"])
        path = OUT / ("%s_donor.bimage" % stem)
        path.write_bytes(data)
        row = {"stem": stem, "resource": drow["name"], "package": drow["package"],
               "entry": drow["entry"], "bytes": len(data),
               "sha256": hashlib.sha256(data).hexdigest(),
               "same_geometry_and_codec": same_shape,
               "file": str(path)}
        out["donors"].append(row)
        print("%-28s %s#%d  %d B  exact-format=%s  -> %s"
              % (stem, drow["package"], drow["entry"], len(data), same_shape, path))

    mag = magenta_payload(original)
    mag_path = OUT / ("%s_magenta.bimage" % a.target)
    mag_path.write_bytes(mag)
    mh = bimage_header.parse_bytes(mag)
    img = bimage_header.decode_rgba(mag, mh)
    px = tuple(int(x) for x in img[0, 0])
    ok = (mh["width"] == th["width"] and mh["height"] == th["height"]
          and mh["mip_count"] == th["mip_count"]
          and mh["top_codec"] == "BC3" and px[:3] == (255, 0, 255))
    out["magenta"] = {"file": str(mag_path), "bytes": len(mag),
                      "sha256": hashlib.sha256(mag).hexdigest(),
                      "records": len(mh["records"]), "pixel_0_0": px,
                      "verified": bool(ok)}
    print("%-28s %d B  records=%d  pixel(0,0)=%s  verified=%s  -> %s"
          % (a.target + "_magenta", len(mag), len(mh["records"]), px, ok, mag_path))

    # backup: a spec-map donor for the same loose test on pl0000_head_s_ng
    srows = rows_for(a.spec_donor)
    if srows:
        srow = srows[0]
        data = payload_of(srow)
        sh = srow["header"]
        spath = OUT / ("%s_donor.bimage" % a.spec_donor)
        spath.write_bytes(data)
        ths = rows_for(a.spec_target)[0]["header"]
        out["spec_backup"] = {
            "target": a.spec_target, "donor": a.spec_donor,
            "resource": srow["name"], "package": srow["package"],
            "entry": srow["entry"], "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "same_geometry_and_codec": (sh["width"] == ths["width"] and
                                        sh["height"] == ths["height"] and
                                        sh["mip_count"] == ths["mip_count"] and
                                        sh["top_codec"] == ths["top_codec"]),
            "file": str(spath),
            "loose_path": srow["name"].replace("/", "\\")}
        print("%-28s %s#%d  %d B  exact-format=%s  -> %s"
              % (a.spec_donor, srow["package"], srow["entry"], len(data),
                 out["spec_backup"]["same_geometry_and_codec"], spath))

    with open(str(OUT / "swap_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("\nwrote", OUT / "swap_manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
