#!/usr/bin/env python3
"""decode_bimage.py -- decode a stand-alone `.bimage` (character textures) to PNG.

`.bimage` headers are parsed by the map pipeline's `bimage.py`; this script adds
the character format codes (6, 7, 8, 10) by looking at the per-mip record size:
8 bytes per 4x4 block = BC1, 16 = BC3 (or BC2 for 4-bit alpha).  It also handles
the two output conventions used by the character materials: normal maps (green
flipped for glTF/OpenGL) and single-channel masks.

Usage (resource inside a package, like the extractor):
    python decode_bimage.py --package losing_grip_on_ourselves `
        --name generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage `
        --mode color --out textures/char/pl0010_hair_c_ng_d.png

    python decode_bimage.py --file some.bimage --mode normal --out n.png
    python decode_bimage.py --file some.bimage --info
"""
import argparse
import os
import struct
import sys
import tempfile

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import bimage  # noqa: E402
import tango_extract  # noqa: E402


def decode_bc2(data, w, h):
    """BC2/DXT3: 8 bytes 4-bit alpha + BC1-style colour (always 4-colour)."""
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    a = np.frombuffer(data, np.uint8)[:bw * bh * 16].reshape(bh * bw, 16)
    alpha_bytes = a[:, :8]
    # 4 bits per pixel, row-major, low nibble first
    al = np.zeros((len(a), 16), np.uint8)
    for i in range(8):
        al[:, 2 * i] = (alpha_bytes[:, i] & 0x0F) * 17
        al[:, 2 * i + 1] = (alpha_bytes[:, i] >> 4) * 17
    al = al.reshape(bh * bw, 4, 4).transpose(0, 2, 1).reshape(bh * 4, bw * 4)[:h, :w]
    # colour: BC1 blocks forced to 4-colour mode
    c = a[:, 8:].copy()
    c0 = c[:, 0].astype(np.uint16) | (c[:, 1].astype(np.uint16) << 8)
    c1 = c[:, 2].astype(np.uint16) | (c[:, 3].astype(np.uint16) << 8)
    # decode_bc1 uses the c0>c1 test; ensure 4-colour by swapping when needed
    swap = c0 <= c1
    c[swap, 0], c[swap, 1] = c[swap, 1], c[swap, 0]
    c[swap, 2], c[swap, 3] = c[swap, 3], c[swap, 2]
    rgb = bimage.decode_bc1(c.tobytes(), w, h)
    rgb[:, :, 3] = al
    return rgb


def read_records(path):
    h, b = bimage.parse(path)
    return h, b


def pick_record(h, mip, max_size):
    recs = [r for r in h["records"] if r["mip"] == mip]
    if not recs and max_size:
        cand = [r for r in h["records"] if r["w"] <= max_size]
        recs = [max(cand, key=lambda r: r["w"])] if cand else h["records"][:1]
    if not recs:
        recs = h["records"][:1]
    return recs[0]


def alpha_levels(arr):
    a = arr[:, :, 3]
    return int(np.unique(a).size), int(a.min()), int(a.max())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--package", help="package name (without .tangoresource)")
    src.add_argument("--file", help="path to a .bimage file")
    ap.add_argument("--name", help="resource name inside the package")
    ap.add_argument("--mip", type=int, default=0)
    ap.add_argument("--max-size", type=int, default=None,
                    help="with --mip: pick the largest mip not wider than this")
    ap.add_argument("--mode", choices=["color", "normal", "spec", "mask", "alpha", "auto"],
                    default="auto")
    ap.add_argument("--keep-dx", action="store_true",
                    help="do not flip the normal-map green channel")
    ap.add_argument("--codec", choices=["auto", "bc1", "bc2", "bc3"], default="auto")
    ap.add_argument("--out", default=None)
    ap.add_argument("--info", action="store_true")
    a = ap.parse_args(argv)

    tmp = None
    if a.package:
        if not a.name:
            ap.error("--package needs --name")
        pkg = tango_extract.Package(str(config.BASE / (a.package + ".tangoresource")))
        idx = [i for i, e in enumerate(pkg.entries)
               if pkg.name_of(e[0]).lower() == a.name.lower()]
        if not idx:
            ap.error("resource not in package: %s" % a.name)
        blob = pkg.payload(idx[0])
        tmp = tempfile.NamedTemporaryFile(suffix=".bimage", delete=False)
        tmp.write(blob)
        tmp.close()
        path = tmp.name
    else:
        path = a.file

    try:
        h, b = read_records(path)
        r = pick_record(h, a.mip, a.max_size)
        blocks = max(1, (r["w"] + 3) // 4) * max(1, (r["h"] + 3) // 4)
        bpb = r["size"] / blocks if blocks else 0
        data = b[r["off"]:r["off"] + r["size"]]
        codec = a.codec
        if codec == "auto":
            # codec from header f21 (bimage.block_codec); the record size is only a check
            codec = {"BC1": "bc1", "BC3": "bc3", "R8": "r8", "RGBA8": "rgba8"}.get(bimage.block_codec(r), "?")
        if codec in ("r8", "rgba8"):
            img = bimage.decode_record(b, r)
        elif codec == "bc1":
            img = bimage.decode_bc1(data, r["w"], r["h"])
        elif codec == "bc2":
            img = decode_bc2(data, r["w"], r["h"])
        elif codec == "bc3":
            img = bimage.decode_bc3(data, r["w"], r["h"])
        else:
            raise SystemExit("record %dx%d size %d does not match f21=%d" % (r["w"], r["h"], r["size"], h["f21"]))

        if a.info:
            lv, amin, amax = alpha_levels(img)
            print("fmt=%d %dx%d mip=%d size=%d bytes/block=%.2f codec=%s"
                  % (h["fmt"], r["w"], r["h"], r["mip"], r["size"], bpb, codec))
            print("alpha: %d distinct level(s), %d..%d" % (lv, amin, amax))
            print("top mip %dx%d, %d mip records, trailing %d"
                  % (h["width"], h["height"], len(h["records"]), h["trailing"]))
            return 0

        if a.out is None:
            ap.error("--out is required unless --info")

        rgb = img[:, :, :3]
        if a.mode == "normal":
            if not a.keep_dx:
                rgb = rgb.copy()
                rgb[:, :, 1] = 255 - rgb[:, :, 1]
            out = rgb
        elif a.mode in ("spec", "mask"):
            out = img[:, :, :1].repeat(3, axis=2) if a.mode == "spec" else img[:, :, 3:4].repeat(3, axis=2)
        elif a.mode == "alpha":
            out = img[:, :, 3:4].repeat(3, axis=2)
        elif a.mode == "auto":
            lv, amin, amax = alpha_levels(img)
            out = img if (amin < 255 or amax > 0) and lv > 1 else rgb
        else:  # color
            out = img
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        if out.shape[2] == 4:
            Image.fromarray(out, "RGBA").save(a.out, optimize=True)
        else:
            Image.fromarray(out[:, :, :3], "RGB").save(a.out, optimize=True)
        print("%-34s fmt=%-2d %dx%d codec=%s -> %s"
              % (os.path.basename(a.out), h["fmt"], r["w"], r["h"], codec,
                 "RGBA" if out.shape[2] == 4 else "RGB"))
        return 0
    finally:
        if tmp is not None:
            os.unlink(tmp.name)


if __name__ == "__main__":
    raise SystemExit(main())
