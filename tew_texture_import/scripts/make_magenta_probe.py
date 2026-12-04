#!/usr/bin/env python3
"""Build the magenta probe for the B8c decl-binding test.

The probe answers one question: when the clothes decl is switched to
``usevirtualmapping 0`` and its ``diffusemap`` points at ``hand_p_ng``, does
the rendered clothes material sample that image?

The payload keeps the shipped ``hand_p_ng.bimage`` header and record table
byte for byte (BC1, 2048^2, 10 mips) and replaces every mip with one repeated
solid-magenta BC1 block.  It is meant to be installed with
``patch_packages.py --replace-bimage ... --payload ...`` on top of the b8c
decl (``--stack``).  If the clothes turn magenta the decl maps are bound; if
they stay normal the material still samples the VT atlas.

Usage:
    python scripts\\make_magenta_probe.py [--package inner_recesses] [--out DIR]
"""
import argparse
import hashlib
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import bimage_header  # noqa: E402
from patch_packages import PackageView  # noqa: E402

GAME = str(config.LIVE_GAME)
BASE = os.path.join(GAME, "base")
RESOURCE = ("generated/textures/characters/pl/pl0000/model/texture/"
            "hand_p_ng.bimage")
STEM = "hand_p_ng"

# BC1 block: c0 = magenta (RGB565 31,0,31), c1 = black, every index 0.
# c0 > c1 selects the 4-colour mode, so index 0 decodes to exactly c0.
BC1_MAGENTA = struct.pack("<HHI", 0xF81F, 0x0000, 0)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def magenta_payload(original):
    h = bimage_header.parse_bytes(original)
    if h["top_codec"] != "BC1":
        raise SystemExit("hand_p_ng is %s, this builder only handles BC1"
                         % h["top_codec"])
    if (h["width"], h["height"]) != (2048, 2048):
        raise SystemExit("unexpected size %dx%d"
                         % (h["width"], h["height"]))
    if h["texture_type"] != 0 or h["face_count"] != 1:
        raise SystemExit("unexpected texture type %d / faces %d"
                         % (h["texture_type"], h["face_count"]))
    out = bytearray(original[:bimage_header.HEADER_SIZE])
    for r in h["records"]:
        blocks = max(1, (r["w"] + 3) // 4) * max(1, (r["h"] + 3) // 4)
        data = BC1_MAGENTA * blocks
        if len(data) != r["size"]:
            raise SystemExit("record %dx%d: rebuilt %d bytes, original %d"
                             % (r["w"], r["h"], len(data), r["size"]))
        out += struct.pack(">5I", r["mip"], r["face"], r["w"], r["h"],
                           r["size"])
        out += data
    if h["trailing"]:
        out += original[h["records_end"]:]
    return bytes(out), h


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", default="inner_recesses")
    ap.add_argument("--out",
                    default=os.path.join(str(config.WORK), "magenta_probe"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    path = os.path.join(BASE, a.package + ".tangoresource")
    view = PackageView(path)
    try:
        idx = view.find(RESOURCE)
        if idx < 0:
            raise SystemExit("%s: %s not found" % (a.package, RESOURCE))
        original = view.read_payload(idx)
        _, off, comp, uncomp = view.entries[idx]
    finally:
        view.close()

    new, h = magenta_payload(original)
    if len(new) != len(original):
        raise SystemExit("payload length %d != %d"
                         % (len(new), len(original)))
    if new[:bimage_header.HEADER_SIZE] != \
            original[:bimage_header.HEADER_SIZE]:
        raise SystemExit("header is not byte-identical")
    nh = bimage_header.parse_bytes(new)
    if [(r["mip"], r["face"], r["w"], r["h"], r["size"])
            for r in nh["records"]] != \
            [(r["mip"], r["face"], r["w"], r["h"], r["size"])
             for r in h["records"]]:
        raise SystemExit("record table changed")
    if len(nh["records"]) != 10:
        raise SystemExit("expected 10 mips, got %d" % len(nh["records"]))

    top = bimage_header.decode_rgba(new, nh)
    mean = [float(top[..., c].mean()) for c in range(4)]
    if not (mean[0] > 250 and mean[1] < 5 and mean[2] > 250
            and mean[3] > 250):
        raise SystemExit("magenta decode is not solid: mean %s" % mean)
    # every mip must decode solid magenta too (alpha is 255 everywhere)
    for i, r in enumerate(nh["records"]):
        px = bimage_header.decode_record_rgba(new, r, nh["format"])
        if not (px[..., 0].min() > 250 and px[..., 1].max() < 5
                and px[..., 2].min() > 250):
            raise SystemExit("mip %d is not solid magenta" % i)

    out_payload = os.path.join(a.out, STEM + "_magenta.bimage")
    with open(out_payload, "wb") as f:
        f.write(new)
    Image.fromarray(top[..., :3], "RGB").save(
        os.path.join(a.out, STEM + "_magenta.png"))
    orig_top = bimage_header.decode_rgba(original, h)
    Image.fromarray(orig_top[..., :3], "RGB").save(
        os.path.join(a.out, STEM + "_original.png"))

    # Which packages hold this entry, and do their copies share the layout?
    found = []
    for fn in sorted(os.listdir(BASE)):
        if not fn.endswith(".tangoresource"):
            continue
        v = PackageView(os.path.join(BASE, fn))
        try:
            i = v.find(RESOURCE)
            if i < 0:
                continue
            payload = v.read_payload(i)
            ih = bimage_header.parse_bytes(payload)
            found.append({
                "package": fn[:-len(".tangoresource")],
                "entry": i,
                "comp": v.entries[i][2],
                "uncomp": v.entries[i][3],
                "sha256": sha(payload),
                "format": ih["format"],
                "codec": ih["top_codec"],
                "width": ih["width"],
                "height": ih["height"],
                "mips": ih["mip_count"],
                "layout_ok": (
                    [(r["mip"], r["face"], r["w"], r["h"], r["size"])
                     for r in ih["records"]] ==
                    [(r["mip"], r["face"], r["w"], r["h"], r["size"])
                     for r in h["records"]]),
            })
        finally:
            v.close()
    bad = [r["package"] for r in found if not r["layout_ok"]]
    if bad:
        raise SystemExit("record layout differs in: %s" % ", ".join(bad))

    meta = {
        "resource": RESOURCE,
        "source_package": a.package,
        "source_entry": idx,
        "source_offset": off,
        "source_comp": comp,
        "source_uncomp": uncomp,
        "source_sha256": sha(original),
        "probe_sha256": sha(new),
        "probe_bytes": len(new),
        "header": {k: h.get(k) for k in (
            "stamp", "version", "magic", "flags_u64", "texture_type",
            "width", "height", "depth", "num_levels", "b20", "format",
            "filter", "repeat", "reserved_2d", "top_codec", "mip_count",
            "trailing")},
        "pixels": "solid magenta (255,0,255), alpha 255, all mips",
        "decoded_mean_rgba": mean,
        "packages": found,
        "distinct_source_copies": len({r["sha256"] for r in found}),
        "payload": out_payload,
    }
    with open(os.path.join(a.out, "magenta_probe.json"), "w",
              encoding="ascii") as f:
        json.dump(meta, f, indent=1, sort_keys=True)

    print("source     : %s#%d  %d B comp / %d B uncomp  sha %s"
          % (a.package, idx, comp, uncomp, meta["source_sha256"][:16]))
    print("probe file : %s  %d B  sha %s"
          % (out_payload, len(new), meta["probe_sha256"][:16]))
    print("format     : %s %dx%d  mips %d  header byte-identical  "
          "record table unchanged" % (h["top_codec"], h["width"], h["height"],
                                      h["mip_count"]))
    print("pixels     : solid magenta, alpha 255, all 10 mips verified")
    print("packages   : %d contain the entry, %d distinct source copies, "
          "layout matches in all" % (len(found),
                                     meta["distinct_source_copies"]))
    print("preview    : %s" % os.path.join(a.out, STEM + "_magenta.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
