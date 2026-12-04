#!/usr/bin/env python3
"""Extract a plain ``.bimage`` to PNG, or recolour one to grey.

Two jobs, because the hair/beard route needs both:

``extract``
    Read one internal ``.bimage`` from a package (the pristine
    ``package_backup`` copy by default), decode the top mip, and write
    ``<stem>_color.png``, ``<stem>_on_black.png`` (colour x alpha) and
    ``<stem>_alpha.png``.  Edit the colour PNG in any image editor, then feed
    it back through ``make_hair_from_image.py``.

``grey``
    Recolour a colour PNG to neutral grey while keeping its luminance detail
    and its alpha.  The mapping is ``L' = (L - median) * contrast + target``
    over the texels with alpha > 200, then a small tint.  It is a starting
    point for a greying pass, not a substitute for painting.

Usage:
    python scripts\\bimage_source.py extract --resource \\
        generated/textures/characters/pl/pl0010/model/texture/pl0010_beard_c_ng.bimage \\
        --out <work>\\beard_orig

    python scripts\\bimage_source.py grey --image <work>\\beard_orig\\pl0010_beard_c_ng_color.png \\
        --out <work>\\bimage\\modded_src\\sebastian_beard_2026-11-21.png

Read-only: never writes the package or the game.
"""
import argparse
import os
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


def luma(rgb):
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1]
            + 0.114 * rgb[..., 2])


def cmd_extract(a):
    base = os.path.join(a.game_root, "base")
    src = os.path.abspath(a.source) if a.source else os.path.join(
        base, a.package + ".tangoresource")
    if not os.path.isfile(src):
        raise SystemExit("source package not found: %s" % src)
    view = PackageView(src)
    try:
        idx = view.find(a.resource)
        if idx < 0:
            raise SystemExit("%s: %s not found" % (a.package, a.resource))
        payload = view.read_payload(idx)
    finally:
        view.close()

    h = bimage_header.parse_bytes(payload)
    top = bimage_header.decode_rgba(payload, h)
    stem = os.path.splitext(os.path.basename(a.resource))[0]
    os.makedirs(a.out, exist_ok=True)

    Image.fromarray(top, "RGBA").save(
        os.path.join(a.out, stem + "_color.png"))
    alpha = top[..., 3:4].astype(np.uint16)
    comp = ((top[..., :3].astype(np.uint16) * alpha) // 255).astype(np.uint8)
    Image.fromarray(comp, "RGB").save(
        os.path.join(a.out, stem + "_on_black.png"))
    Image.fromarray(top[..., 3], "L").save(
        os.path.join(a.out, stem + "_alpha.png"))
    vis = top[..., 3] > 200
    print("package : %s" % src)
    print("resource: %s" % a.resource)
    print("image   : %dx%d %s, %d mips"
          % (h["width"], h["height"], h["top_codec"], len(h["records"])))
    print("opaque  : %d texels (alpha > 200)" % int(vis.sum()))
    print("wrote   : %s" % os.path.join(a.out, stem + "_color.png"))
    return 0


def cmd_grey(a):
    im = Image.open(a.image).convert("RGBA")
    src = np.array(im, dtype=np.uint8)
    rgb = src[..., :3].astype(np.float32)
    lum = luma(rgb)
    vis = src[..., 3] > 200
    med = float(np.median(lum[vis])) if vis.any() else 128.0
    out_l = np.clip((lum - med) * a.contrast + a.target, 0.0, 255.0)
    tint = [float(t) for t in a.tint.split(",")]
    if len(tint) != 3:
        raise SystemExit("--tint needs three comma-separated factors")
    grey = np.stack([out_l * t for t in tint], axis=-1)
    out = np.clip(grey, 0.0, 255.0).astype(np.uint8)
    res = np.dstack([out, src[..., 3]]).astype(np.uint8)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    Image.fromarray(res, "RGBA").save(a.out)
    out_l_vis = luma(out[vis].astype(np.float32)) if vis.any() else out_l
    print("image   : %s  %s" % (a.image, im.size))
    print("input   : median L %.1f over %d opaque texels" % (med, int(vis.sum())))
    print("output  : median L %.1f, range %.0f..%.0f"
          % (float(np.median(out_l_vis)), float(out_l.min()),
             float(out_l.max())))
    print("wrote   : %s" % os.path.abspath(a.out))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("extract", help="decode a .bimage to PNGs")
    e.add_argument("--resource", required=True)
    e.add_argument("--package", default="inner_recesses")
    e.add_argument("--game-root", default=GAME)
    e.add_argument("--source", default=None,
                   help="package to read; default <game-root>/base/<package>"
                        ".tangoresource.  Point at "
                        "dump/texture_import/package_backup/<package>"
                        ".tangoresource for the pristine payload")
    e.add_argument("--out", required=True)
    e.set_defaults(func=cmd_extract)

    g = sub.add_parser("grey", help="recolour a colour PNG to grey")
    g.add_argument("--image", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--target", type=float, default=120.0,
                   help="output L at the input median (default 120)")
    g.add_argument("--contrast", type=float, default=1.6,
                   help="slope around the median (default 1.6)")
    g.add_argument("--tint", default="1.02,1.00,0.97",
                   help="R,G,B multipliers after the mapping (default a "
                        "slightly warm grey)")
    g.set_defaults(func=cmd_grey)

    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
