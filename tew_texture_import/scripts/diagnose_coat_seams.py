#!/usr/bin/env python3
"""Explain the coat seam step: page boundaries vs the mask edge.

Decodes the patched coat rect (mip 0, segment 0 dry and segment 4 wet) from a
built atlas, rebuilds the intended composite (art inside the pl0020 coat mask,
stock outside), and compares the step at every 120-texel page boundary:

* inside the mask on both sides,
* crossing the mask edge,
* outside the mask on both sides.

Also writes a heat map for each layer: the patched coat dimmed, with every
page-boundary column/row drawn in the heat ramp by its per-pixel delta, and a
zoom strip of the worst boundary.

Usage:
    python scripts\\diagnose_coat_seams.py --atlas-dir <work>\\raincoat\\build_real
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402

STEP = 120


def comp_rect(mask, source, stock):
    out = stock.copy()
    out[mask] = source[mask]
    return out


def seam_rows(a, step=STEP):
    """(vertical boundary deltas H x Wb, horizontal W x Hb)."""
    h, w = a.shape[:2]
    xs = list(range(step, w, step))
    ys = list(range(step, h, step))
    dv = np.stack([np.abs(a[:, x - 1].astype(np.int16) -
                        a[:, x].astype(np.int16)).max(1) for x in xs], 1)
    dh = np.stack([np.abs(a[y - 1, :].astype(np.int16) -
                        a[y, :].astype(np.int16)).max(1) for y in ys], 0)
    return dv, dh, xs, ys


def classify(mask, xs, ys):
    """Per-boundary masks: inside (both), cross (one), outside (neither)."""
    h, w = mask.shape
    v_in = np.zeros((h, len(xs)), bool)
    v_cross = np.zeros((h, len(xs)), bool)
    h_in = np.zeros((len(ys), w), bool)
    h_cross = np.zeros((len(ys), w), bool)
    for j, x in enumerate(xs):
        m0, m1 = mask[:, x - 1], mask[:, x]
        v_in[:, j] = m0 & m1
        v_cross[:, j] = m0 ^ m1
    for i, y in enumerate(ys):
        m0, m1 = mask[y - 1, :], mask[y, :]
        h_in[i, :] = m0 & m1
        h_cross[i, :] = m0 ^ m1
    v_out = ~(v_in | v_cross)
    h_out = ~(h_in | h_cross)
    return (v_in, v_cross, v_out), (h_in, h_cross, h_out)


def stats(d, sel):
    v = d[sel] if sel is not None else d.ravel()
    if not v.size:
        return {"n": 0, "max": None, "mean": None, "p99": None}
    return {"n": int(v.size), "max": int(v.max()),
            "mean": round(float(v.mean()), 3),
            "p99": int(np.percentile(v, 99))}


def report(name, pat, tgt, mask):
    dv, dh, xs, ys = seam_rows(pat)
    tv, th, _xs, _ys = seam_rows(tgt)
    (vi, vc, vo), (hi, hc, ho) = classify(mask, xs, ys)
    out = {"name": name,
           "all": {"patched": stats(dv, None), "target": stats(tv, None)},
           "vertical": {
               "inside": {"patched": stats(dv, vi), "target": stats(tv, vi)},
               "cross": {"patched": stats(dv, vc), "target": stats(tv, vc)},
               "outside": {"patched": stats(dv, vo), "target": stats(tv, vo)}},
           "horizontal": {
               "inside": {"patched": stats(dh, hi), "target": stats(th, hi)},
               "cross": {"patched": stats(dh, hc), "target": stats(th, hc)},
               "outside": {"patched": stats(dh, ho), "target": stats(th, ho)}}}
    return out, (dv, dh, xs, ys), (tv, th)


def ramp(v):
    """0..80 delta -> blue->cyan->yellow->red."""
    x = np.clip(v.astype(np.float64) / 80.0, 0, 1)
    r = np.clip(1.5 * x, 0, 1)
    g = np.clip(1.5 * x - 0.5, 0, 1)
    b = np.clip(1.0 - 1.5 * x, 0, 1)
    return np.stack([r, g, b], -1)


def heat(name, pat, dv, dh, xs, ys, out_dir):
    h, w = pat.shape[:2]
    base = (pat.astype(np.float64) * 0.35).astype(np.uint8)
    img = base.copy()
    for j, x in enumerate(xs):
        col = ramp(dv[:, j])
        x0, x1 = max(0, x - 2), min(w, x + 2)
        img[:, x0:x1] = (col[:, None, :] * 255).astype(np.uint8)
    for i, y in enumerate(ys):
        row = ramp(dh[i, :])
        y0, y1 = max(0, y - 2), min(h, y + 2)
        img[y0:y1, :] = (row[None, :, :] * 255).astype(np.uint8)
    Image.fromarray(img).save(out_dir / ("coat_seam_heat_%s.png" % name))

    # zoom strip: the 8 worst boundary segments (column or row), 120 px wide
    segs = []
    for j, x in enumerate(xs):
        v = dv[:, j]
        segs.append(("v", x, float(v.max()), int(v.argmax())))
    for i, y in enumerate(ys):
        v = dh[i, :]
        segs.append(("h", y, float(v.max()), int(v.argmax())))
    segs.sort(key=lambda s: -s[2])
    n = min(8, len(segs))
    tile = 120
    zoom = Image.new("RGB", (tile * n + 4 * (n - 1), 2 * tile + 24), (0, 0, 0))
    d = ImageDraw.Draw(zoom)
    for k, (kind, pos, mx, arg) in enumerate(segs[:n]):
        if kind == "v":
            x0 = min(max(0, pos - tile // 2), w - tile)
            y0 = min(max(0, arg - tile // 2), h - tile)
        else:
            x0 = min(max(0, arg - tile // 2), w - tile)
            y0 = min(max(0, pos - tile // 2), h - tile)
        crop = pat[y0:y0 + tile, x0:x0 + tile]
        if crop.shape[0] != tile or crop.shape[1] != tile:
            continue
        crop = np.clip(crop.astype(np.float64) * 1.8, 0, 255).astype(np.uint8)
        im = Image.fromarray(crop)
        # draw a line where the boundary is
        dd = ImageDraw.Draw(im)
        if kind == "v":
            dd.line([tile // 2, 0, tile // 2, tile - 1], fill=(255, 0, 0))
        else:
            dd.line([0, tile // 2, tile - 1, tile // 2], fill=(255, 0, 0))
        zoom.paste(im, (k * (tile + 4), 20))
        d.text((k * (tile + 4) + 2, 4),
               "%s%d max%d" % (kind, pos, int(mx)), fill=(235, 235, 235))
    zoom.save(out_dir / ("coat_seam_worst_%s.png" % name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--atlas-dir", default=str(config.WORK / "raincoat" / "build_real"))
    ap.add_argument("--atlas", default="common")
    ap.add_argument("--out", default=str(config.WORK / "raincoat" / "export" / "coat_seams"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    rect = R.rects_of(R.COAT)[a.atlas]
    mask, minfo = R.mask_for_rect(R.COAT, rect, R.SHEETS[R.COAT]["categories"])
    print("rect", rect, "mask", int(mask.sum()))

    stock_dry, _ = M.decode_rect_rgb(a.atlas, rect, 0)
    stock_wet = R.decode_rect_slot(a.atlas, rect, 0, 3)[0][..., :3]

    old_vt = config.VT_DIR
    config.VT_DIR = Path(a.atlas_dir)
    M._INDEX_CACHE.pop(a.atlas, None)
    try:
        pat_dry, _ = M.decode_rect_rgb(a.atlas, rect, 0)
        pat_wet = R.decode_rect_slot(a.atlas, rect, 0, 3)[0][..., :3]
    finally:
        config.VT_DIR = old_vt
        M._INDEX_CACHE.pop(a.atlas, None)

    dry_src = np.asarray(Image.open(config.WORK / "raincoat" / "user_art" /
                                    "pl0020_coat_charcoal_teal_RGBA.png").convert("RGB"))
    wet_src = np.asarray(Image.open(config.WORK / "raincoat" / "user_art" /
                                    "pl0020_coat_charcoal_teal_second_colour_RGB.png").convert("RGB"))

    rep = {"atlas": a.atlas, "rect": list(rect), "mask_pixels": int(mask.sum()),
           "mask": minfo, "step": STEP,
           "psnr_inside": {}, "layers": {}}
    for name, pat, src, stock in (("dry", pat_dry, dry_src, stock_dry),
                                  ("wet", pat_wet, wet_src, stock_wet)):
        tgt = comp_rect(mask, src, stock)
        d = pat.astype(np.float64) - tgt.astype(np.float64)
        mse = (d[mask] ** 2).mean()
        rep["psnr_inside"][name] = {
            "patched_vs_composite": round(10 * np.log10(255.0 * 255.0 / mse), 3)
            if mse else 99.0,
            "max_abs": int(np.abs(d)[mask].max())}
        r, seams, tseams = report(name, pat, tgt, mask)
        rep["layers"][name] = r
        heat(name, pat, seams[0], seams[1], seams[2], seams[3], out)

    (out / "coat_seams.json").write_text(json.dumps(rep, indent=1),
                                        encoding="utf-8")
    for name in ("dry", "wet"):
        r = rep["layers"][name]
        print("== %s ==" % name)
        for orient in ("vertical", "horizontal"):
            for where in ("inside", "cross", "outside"):
                p = r[orient][where]["patched"]
                t = r[orient][where]["target"]
                print("%-10s %-7s patched max %4s mean %7s | target max %4s mean %7s"
                      % (orient, where, p["max"], p["mean"], t["max"], t["mean"]))
    print("wrote", out / "coat_seams.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
