#!/usr/bin/env python3
"""Decode one virtual-texture rectangle's decoder slots to PNG previews.

The page decoder returns six 128x128 RGBA-shaped slots (see
``tew_map_export/docs/pages_decoder_api.md`` and ``vt_extract.py``):

    slot 0  specular R, power/gloss G (the other channels are spare/fallback)
    slot 1  YCoCg diffuse (R=Co, G=Cg, A=Y)
    slot 2  DXT5nm normal (X=A, Y=G)
    slot 3  second plane set (plain-RGB normal in the sampled clothes pages)
    slot 4  zero in the sampled pages
    slot 5  fallback/composed image

This script stitches the 120x120 page cores, crops the requested rect, and
writes one PNG per useful slot plus a small JSON summary.  It does not write
game files and does not run EvilWithin.exe: the page decoder is emulated with
Unicorn, exactly as ``vt_extract.py`` does.

Usage:
    python scripts/vt_rect_planes.py --atlas common --rect 26880,26880,3840,3840 \
        --mip 0 --out <work>/bimage/vt_clothes_mip0
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import vt_extract  # noqa: E402
import tew_page_emu  # noqa: E402


def decode_rect(atlas, rect, mip, out_dir, exe=None, progress=True):
    rx, ry, rw, rh = rect
    exe = exe or str(config.EXE)
    vt_dir = str(config.VT_DIR)
    index_dir = str(config.VT_INDEX)
    pages_path = os.path.join(vt_dir, atlas + "_vmtr.pages")
    idx, _ = vt_extract.load_or_build_index(pages_path, index_dir, atlas, progress=False)
    lookup = vt_extract.mip_lookup(idx, mip)
    px0, px1, py0, py1 = vt_extract.page_range(rx, ry, rw, rh, mip)
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    n = vt_extract.PAGE_PX - 2 * vt_extract.BORDER
    print("pages %dx%d = %d" % (npx, npy, npx * npy))
    slots = np.zeros((6, npy * n, npx * n, 4), np.uint8)
    missing = 0
    emu = tew_page_emu.Emu(exe)
    emu.init_statics()
    decoded = 0
    with open(pages_path, "rb") as fh:
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                ent = lookup.get((px, py))
                if ent is None:
                    missing += 1
                    continue
                off, size = ent
                fh.seek(off)
                rec = fh.read(size)
                try:
                    a = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(
                        6, vt_extract.PAGE_PX, vt_extract.PAGE_PX, 4)
                except Exception as ex:
                    print("page %s failed: %s" % ((px, py), ex))
                    missing += 1
                    continue
                core = a[:, vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER,
                         vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER]
                y0, x0 = (py - py0) * n, (px - px0) * n
                slots[:, y0:y0 + n, x0:x0 + n] = core
                decoded += 1
                if progress and decoded % 64 == 0:
                    print("  %d/%d" % (decoded, npx * npy))
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    crop = slots[:, cy:cy + oh, cx:cx + ow]
    os.makedirs(out_dir, exist_ok=True)
    # slot 0: specular R and power/gloss G
    vt_extract.save_png(crop[0][..., 0].copy(), os.path.join(out_dir, "slot0_r_spec.png"))
    vt_extract.save_png(crop[0][..., 1].copy(), os.path.join(out_dir, "slot0_g_power.png"))
    vt_extract.save_png(crop[0], os.path.join(out_dir, "slot0_rgba.png"))
    # slot 1: diffuse preview
    vt_extract.save_png(vt_extract.make_diffuse(crop[1]), os.path.join(out_dir, "slot1_diffuse.png"))
    # slot 2: DXT5nm normal, both conventions
    vt_extract.NORMAL_DX = True
    vt_extract.save_png(vt_extract.make_normal(crop[2]), os.path.join(out_dir, "slot2_normal_dx.png"))
    vt_extract.NORMAL_DX = False
    vt_extract.save_png(vt_extract.make_normal(crop[2]), os.path.join(out_dir, "slot2_normal_gl.png"))
    # slots 3..5
    for i in (3, 4, 5):
        vt_extract.save_png(crop[i], os.path.join(out_dir, "slot%d.png" % i))
    summary = {
        "atlas": atlas, "rect": [rx, ry, rw, rh], "mip": mip,
        "output_size": [ow, oh], "pages": npx * npy, "decoded": decoded,
        "missing": missing, "out_dir": out_dir,
        "slot_stats": {
            str(i): {
                "r": [int(crop[i][..., 0].min()), int(crop[i][..., 0].max()), round(float(crop[i][..., 0].mean()), 2)],
                "g": [int(crop[i][..., 1].min()), int(crop[i][..., 1].max()), round(float(crop[i][..., 1].mean()), 2)],
                "b": [int(crop[i][..., 2].min()), int(crop[i][..., 2].max()), round(float(crop[i][..., 2].mean()), 2)],
                "a": [int(crop[i][..., 3].min()), int(crop[i][..., 3].max()), round(float(crop[i][..., 3].mean()), 2)],
            } for i in range(6)
        },
    }
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    print(json.dumps(summary, indent=1, sort_keys=True))
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--atlas", default="common")
    ap.add_argument("--rect", required=True, help="x,y,w,h")
    ap.add_argument("--mip", type=int, default=0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exe", default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    rect = tuple(int(x) for x in a.rect.split(","))
    decode_rect(a.atlas, rect, a.mip, a.out, exe=a.exe, progress=not a.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
