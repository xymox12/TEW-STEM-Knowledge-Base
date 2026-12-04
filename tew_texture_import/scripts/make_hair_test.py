#!/usr/bin/env python3
"""Build a blue-tinted test version of pl0010_hair_c_ng.bimage.

Reads the shipped payload from a chosen package (default ``inner_recesses``),
decodes the top mip, applies a strong blue tint while keeping the original
alpha, encodes the 10 BC3 mips, and reuses the original BC3 alpha sub-blocks so
the decoded alpha is bit-exact.  The header fields and record table are copied
from the original.

Usage:
    python scripts\\make_hair_test.py [--package inner_recesses] [--out DIR]
"""
import argparse
import hashlib
import json
import os
import struct
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import bimage_header  # noqa: E402
import bimage_writer  # noqa: E402
from patch_packages import PackageView  # noqa: E402

GAME = str(config.LIVE_GAME)
BASE = os.path.join(GAME, "base")
RESOURCE = ("generated/textures/characters/pl/pl0010/model/texture/"
            "pl0010_hair_c_ng.bimage")
STEM = "pl0010_hair_c_ng"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def tint_blue(rgba, preserve_green=False):
    out = np.array(rgba, dtype=np.float32, copy=True)
    r, g, b = out[..., 0], out[..., 1], out[..., 2]
    out[..., 0] = np.clip(np.rint(0.20 * r), 0, 255)
    if preserve_green:
        out[..., 1] = rgba[..., 1]
    else:
        out[..., 1] = np.clip(np.rint(0.35 * g + 20.0), 0, 255)
    out[..., 2] = np.clip(np.rint(140.0 + 0.60 * b), 0, 255)
    out[..., 3] = rgba[..., 3]
    return out.astype(np.uint8)


def psnr(a, b):
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = float((d * d).mean())
    return 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", default="inner_recesses")
    ap.add_argument("--out", default=os.path.join(str(config.WORK), "hair_test"))
    ap.add_argument("--preserve-green", action="store_true",
                    help="keep the green channel (the hair flow map) and tint R/B")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    path = os.path.join(BASE, a.package + ".tangoresource")
    view = PackageView(path)
    try:
        idx = view.find(RESOURCE)
        if idx < 0:
            raise SystemExit("%s: %s not found" % (a.package, RESOURCE))
        original = view.read_payload(idx)
        a_, off, comp, uncomp = view.entries[idx]
    finally:
        view.close()

    h = bimage_header.parse_bytes(original)
    if h["top_codec"] != "BC3" or h["width"] != 2048 or h["height"] != 2048:
        raise SystemExit("unexpected original: %s %dx%d" % (h["top_codec"],
                                                            h["width"], h["height"]))
    if len(h["records"]) != 10:
        raise SystemExit("expected 10 mips, got %d" % len(h["records"]))
    orig_top = bimage_header.decode_rgba(original, h)
    tinted = tint_blue(orig_top, a.preserve_green)

    levels = bimage_writer.make_mips(tinted, mode="auto", codec="BC3")
    if len(levels) != len(h["records"]):
        raise SystemExit("mip count %d != %d" % (len(levels), len(h["records"])))
    for lvl, rec in zip(levels, h["records"]):
        if (lvl.shape[1], lvl.shape[0]) != (rec["w"], rec["h"]):
            raise SystemExit("mip %d is %dx%d, original %dx%d"
                             % (rec["mip"], lvl.shape[1], lvl.shape[0],
                                rec["w"], rec["h"]))

    out = bytearray(original[:bimage_header.HEADER_SIZE])
    rec_meta = []
    for lvl, rec in zip(levels, h["records"]):
        data = bytearray(bimage_writer.encode_record(lvl, "BC3"))
        orig_data = original[rec["off"]:rec["off"] + rec["size"]]
        if len(data) != len(orig_data):
            raise SystemExit("mip %d encoded %d bytes, original %d"
                             % (rec["mip"], len(data), len(orig_data)))
        # BC3: first 8 bytes of each 16-byte block are the alpha block.
        for i in range(0, len(data), 16):
            data[i:i + 8] = orig_data[i:i + 8]
        if len(data) != rec["size"]:
            raise SystemExit("mip %d size changed" % rec["mip"])
        out += struct.pack(">5I", rec["mip"], rec["face"], rec["w"], rec["h"],
                           len(data))
        out += data
        rec_meta.append({"mip": rec["mip"], "w": rec["w"], "h": rec["h"],
                         "bytes": len(data)})
    if h["trailing"]:
        out += original[h["records_end"]:]
    new = bytes(out)
    if len(new) != len(original):
        raise SystemExit("payload length %d != %d" % (len(new), len(original)))
    if new[:bimage_header.HEADER_SIZE] != original[:bimage_header.HEADER_SIZE]:
        raise SystemExit("header is not byte-identical")

    nh = bimage_header.parse_bytes(new)
    if [(r["mip"], r["face"], r["w"], r["h"], r["size"]) for r in nh["records"]] != \
            [(r["mip"], r["face"], r["w"], r["h"], r["size"]) for r in h["records"]]:
        raise SystemExit("record table changed")
    new_top = bimage_header.decode_rgba(new, nh)
    color_psnr = psnr(new_top[..., :3], tinted[..., :3])
    color_mae = float(np.abs(new_top[..., :3].astype(int) -
                             tinted[..., :3].astype(int)).mean())
    alpha_ok = np.array_equal(new_top[..., 3], orig_top[..., 3])
    alpha_mae = float(np.abs(new_top[..., 3].astype(int) -
                             orig_top[..., 3].astype(int)).mean())
    # check every mip's alpha too
    alpha_all = True
    for i, rec in enumerate(h["records"]):
        oa = bimage_header.decode_record_rgba(original, rec, h["format"])
        na = bimage_header.decode_record_rgba(new, nh["records"][i], nh["format"])
        if not np.array_equal(oa[..., 3], na[..., 3]):
            alpha_all = False
            break

    suffix = "_blue_rb.bimage" if a.preserve_green else "_blue.bimage"
    out_path = os.path.join(a.out, STEM + suffix)
    with open(out_path, "wb") as f:
        f.write(new)
    meta = {
        "resource": RESOURCE,
        "source_package": a.package,
        "source_entry": idx,
        "source_offset": off,
        "source_comp": comp,
        "source_uncomp": uncomp,
        "source_sha256": sha(original),
        "blue_sha256": sha(new),
        "bytes": len(new),
        "header": {k: h.get(k) for k in (
            "stamp", "version", "magic", "flags_u64", "texture_type",
            "width", "height", "depth", "num_levels", "b20", "format",
            "filter", "repeat", "reserved_2d", "top_codec", "mip_count",
            "trailing")},
        "tint": ("R=0.20R, G=unchanged (flow), B=140+0.60B, alpha unchanged"
                 if a.preserve_green else
                 "R=0.20R, G=0.35G+20, B=140+0.60B, alpha unchanged"),
        "records": rec_meta,
        "color_psnr_db": color_psnr,
        "color_mae": color_mae,
        "alpha_exact_top": bool(alpha_ok),
        "alpha_exact_all_mips": bool(alpha_all),
        "alpha_mae": alpha_mae,
        "file": out_path,
    }
    manifest_name = "hair_test_rb.json" if a.preserve_green else "hair_test.json"
    with open(os.path.join(a.out, manifest_name), "w", encoding="ascii") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    print("source      : %s#%d  %d B comp / %d B uncomp  sha %s"
          % (a.package, idx, comp, uncomp, meta["source_sha256"][:16]))
    print("blue file   : %s  %d B  sha %s" % (out_path, len(new),
                                               meta["blue_sha256"][:16]))
    print("header      : stamp %d version %d fmt %d filter %d repeat %d "
          "mips %d %dx%d" % (h["stamp"], h["version"], h["format"], h["filter"],
                             h["repeat"], h["num_levels"], h["width"], h["height"]))
    print("color       : PSNR %.2f dB  MAE %.2f" % (color_psnr, color_mae))
    print("alpha       : top exact %s  all mips exact %s  MAE %.3f"
          % (alpha_ok, alpha_all, alpha_mae))
    return 0


if __name__ == "__main__":
    sys.exit(main())
