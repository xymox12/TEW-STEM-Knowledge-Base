#!/usr/bin/env python3
"""Build a hair or beard colour payload from an external RGBA image.

Keeps the source package's ``.bimage`` header and record table (the resource is
``pl0010_hair_c_ng`` by default, or ``pl0010_beard_c_ng`` with ``--beard`` /
``--resource``), resizes the new image to the resource's own size, and encodes
its BC3 mip chain.  R and B always come from the new image; with
``--alpha shipped`` the BC3 alpha blocks are copied so the decoded alpha is
bit-exact at every mip.

The "shipped" green (flow) and alpha are read from the source package, which is
the live ``<game-root>/base/<package>.tangoresource`` by default.  Once a payload
is installed, those channels are the mod's, not the game's; pass
``--source ...\\package_backup\\<package>.tangoresource`` to read the pristine
copy.  Green carries the hair flow map, so ``--preserve-flow`` tints the decoded
colour towards the flow values and is not the default.

Usage:
    python scripts\\make_hair_from_image.py --image "C:\\...\\hair.png" ^
        --out <work>\\hair_new [--source <package_backup>\\<package>.tangoresource]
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
import bimage_writer  # noqa: E402
from patch_packages import PackageView, load_manifest  # noqa: E402

GAME = str(config.LIVE_GAME)
BASE = os.path.join(GAME, "base")
RESOURCE = ("generated/textures/characters/pl/pl0010/model/texture/"
            "pl0010_hair_c_ng.bimage")
BEARD_RESOURCE = ("generated/textures/characters/pl/pl0010/model/texture/"
                  "pl0010_beard_c_ng.bimage")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def psnr(a, b):
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = float((d * d).mean())
    return 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse)


def warn_if_live_package_patched(package_file):
    """Point out that "shipped" channels would come from an installed mod."""
    for e in load_manifest().get("installed", []):
        if (e.get("state") == "installed"
                and os.path.basename(e.get("file", "")) == package_file):
            print("note      : %s is currently patched (payload %s);"
                  % (package_file, e.get("payload_sha256", "?")[:16]))
            print("            --alpha shipped / --preserve-flow copy that mod's"
                  " channels, not the game's")
            print("            use --source \"%s\" for the pristine payload"
                  % e.get("backup"))
            return


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True)
    ap.add_argument("--preserve-flow", action="store_true",
                    help="keep the source's green (flow) channel instead of the "
                         "new image's green")
    ap.add_argument("--alpha", choices=["shipped", "new", "binarize"],
                    default="shipped",
                    help="source alpha (cutout stays the game's), new alpha, "
                         "or a binarized new alpha")
    ap.add_argument("--alpha-threshold", type=float, default=0.35,
                    help="binarize threshold (0-1)")
    ap.add_argument("--package", default="inner_recesses")
    ap.add_argument("--resource", default=RESOURCE,
                    help="internal .bimage path to rebuild; defaults to the "
                         "hair. Pass the beard path, or use --beard")
    ap.add_argument("--beard", action="store_true",
                    help="shortcut for --resource <pl0010_beard_c_ng.bimage>")
    ap.add_argument("--game-root", default=GAME)
    ap.add_argument("--source", default=None,
                    help="package to read the header, record table and the "
                         "'shipped' green/alpha from; default "
                         "<game-root>/base/<package>.tangoresource.  Point this "
                         "at dump/texture_import/package_backup/<package>"
                         ".tangoresource to use the pristine game payload "
                         "instead of an installed mod")
    ap.add_argument("--out", default=os.path.join(str(config.WORK), "hair_new"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    resource = BEARD_RESOURCE if a.beard else a.resource
    stem = os.path.splitext(os.path.basename(resource))[0]

    base = os.path.join(a.game_root, "base")
    src = os.path.abspath(a.source) if a.source else os.path.join(
        base, a.package + ".tangoresource")
    if not os.path.isfile(src):
        raise SystemExit("source package not found: %s" % src)
    if not a.source:
        warn_if_live_package_patched(a.package + ".tangoresource")
    view = PackageView(src)
    try:
        idx = view.find(resource)
        if idx < 0:
            raise SystemExit("%s: %s not found" % (a.package, resource))
        original = view.read_payload(idx)
        _, off, comp, uncomp = view.entries[idx]
    finally:
        view.close()

    h = bimage_header.parse_bytes(original)
    if h["top_codec"] != "BC3":
        raise SystemExit("unexpected original codec %s (BC3 expected; the "
                         "alpha-block copy needs BC3)"
                         % h["top_codec"])
    width, height = h["width"], h["height"]
    orig_top = bimage_header.decode_rgba(original, h)

    im = Image.open(a.image).convert("RGBA")
    if im.size != (width, height):
        im = im.resize((width, height), Image.LANCZOS)
    new_top = np.array(im, dtype=np.uint8)

    target = np.array(orig_top, dtype=np.uint8, copy=True)
    target[..., 0] = new_top[..., 0]
    target[..., 2] = new_top[..., 2]
    if a.preserve_flow:
        pass
    else:
        target[..., 1] = new_top[..., 1]
    if a.alpha == "shipped":
        target[..., 3] = orig_top[..., 3]
    else:
        target[..., 3] = new_top[..., 3]

    levels = bimage_writer.make_mips(target, mode="auto", codec="BC3")
    if a.alpha == "binarize":
        t = int(round(a.alpha_threshold * 255.0))
        for lvl in levels:
            lvl[..., 3] = np.where(lvl[..., 3] >= t, 255, 0).astype(np.uint8)
        target[..., 3] = np.where(target[..., 3] >= t, 255, 0).astype(np.uint8)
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
        if a.alpha == "shipped":
            # BC3: the first 8 bytes of each 16-byte block are the alpha block.
            for i in range(0, len(data), 16):
                data[i:i + 8] = orig_data[i:i + 8]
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
    if [(r["mip"], r["face"], r["w"], r["h"], r["size"])
            for r in nh["records"]] != \
            [(r["mip"], r["face"], r["w"], r["h"], r["size"])
             for r in h["records"]]:
        raise SystemExit("record table changed")
    new_top_dec = bimage_header.decode_rgba(new, nh)
    alpha_exact = np.array_equal(new_top_dec[..., 3], orig_top[..., 3])
    alpha_all = True
    for i, rec in enumerate(h["records"]):
        oa = bimage_header.decode_record_rgba(original, rec, h["format"])
        na = bimage_header.decode_record_rgba(new, nh["records"][i],
                                              nh["format"])
        if not np.array_equal(oa[..., 3], na[..., 3]):
            alpha_all = False
            break
    green_mae = float(np.abs(new_top_dec[..., 1].astype(int) -
                            target[..., 1].astype(int)).mean())
    color_psnr = psnr(new_top_dec[..., :3], target[..., :3])

    out_path = os.path.join(a.out, stem + "_new.bimage")
    with open(out_path, "wb") as f:
        f.write(new)
    Image.fromarray(new_top_dec[..., :3], "RGB").save(
        os.path.join(a.out, stem + "_new_color.png"))
    composite = np.zeros((height, width, 3), dtype=np.uint8)
    a8 = new_top_dec[..., 3:4].astype(np.uint16)
    composite = ((new_top_dec[..., :3].astype(np.uint16) * a8) // 255
                 ).astype(np.uint8)
    Image.fromarray(composite, "RGB").save(
        os.path.join(a.out, stem + "_new_on_black.png"))

    meta = {
        "resource": resource,
        "source_package": a.package,
        "source_package_file": src,
        "source_entry": idx,
        "source_sha256": sha(original),
        "image": os.path.abspath(a.image),
        "image_size": list(Image.open(a.image).size),
        "payload": out_path,
        "payload_sha256": sha(new),
        "payload_bytes": len(new),
        "policy": ("%s; alpha %s%s" % (
            "R/B new + shipped green flow" if a.preserve_flow
            else "R/G/B new",
            a.alpha, " (threshold %.2f)" % a.alpha_threshold
            if a.alpha == "binarize" else "")),
        "color_psnr_db": color_psnr,
        "green_mae": green_mae,
        "alpha_exact_top": bool(alpha_exact),
        "alpha_exact_all_mips": bool(alpha_all),
        "records": rec_meta,
    }
    with open(os.path.join(a.out, stem + "_new.json"), "w",
              encoding="ascii") as f:
        json.dump(meta, f, indent=1, sort_keys=True)

    print("source    : %s  %d B comp / %d B uncomp  sha %s"
          % (a.package, comp, uncomp, meta["source_sha256"][:16]))
    print("source pkg: %s" % src)
    print("image     : %s  %s" % (a.image, meta["image_size"]))
    print("payload   : %s  %d B  sha %s"
          % (out_path, len(new), meta["payload_sha256"][:16]))
    print("policy    : %s, alpha %s"
          % ("R/B new + shipped green flow" if a.preserve_flow
             else "R/G/B new", a.alpha))
    print("color     : PSNR %.2f dB  green MAE %.2f"
          % (color_psnr, green_mae))
    print("alpha     : top exact %s  all mips exact %s"
          % (alpha_exact, alpha_all))
    return 0


if __name__ == "__main__":
    sys.exit(main())
