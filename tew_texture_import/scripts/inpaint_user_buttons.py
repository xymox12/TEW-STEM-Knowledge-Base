#!/usr/bin/env python3
"""Inpaint the painted gold button discs on the user's pl0020 clothes art.

The user's painted waistcoat front panels carry four gold button discs; the
pl0020 mesh already has 3D button domes at the same placket, so a sheet with
painted discs doubles them.  This script removes the four discs and fills them
with surrounding paisley taken from clean areas of the two vest panels
(ring-matched patch copy), inside the panel UV islands only.

It writes ``user_art/pl0020_clothes_user_inpainted.png`` (1920^2) and
``export/clothes_user/button_inpaint.json``.  Nothing else is touched.

Usage:
    python scripts\\inpaint_user_buttons.py
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
import build_clothes_user_sheet as B  # noqa: E402

SIZE = 1920
RAD = 26
# clean paisley on the two vest panels; y 340-475 holds the leather tabs
SOURCE_RECTS = [(995, 175, 1105, 325), (1150, 175, 1270, 325),
                (995, 480, 1105, 535), (1150, 480, 1270, 535)]


def find_discs(art, lab):
    """Gold discs on the two waistcoat front panels, left to right."""
    r, g, b = art[:, :, 0].astype(int), art[:, :, 1].astype(int), \
        art[:, :, 2].astype(int)
    vest = (lab == 6) | (lab == 11)
    gold = (r > 110) & (g > 75) & (b < 100) & (r > g + 20) & vest
    # keep the placket band only, then the four largest round components
    band = np.zeros_like(gold)
    band[200:500, 1120:1180] = True
    gold &= band
    comp, n = B.label_runs(gold)
    out = []
    for c in range(1, n + 1):
        m = comp == c
        a = int(m.sum())
        if a < 80:
            continue
        ys, xs = np.nonzero(m)
        out.append((a, int(xs.mean()), int(ys.mean())))
    out.sort(key=lambda t: t[0], reverse=True)
    return [(cx, cy) for _a, cx, cy in out[:4]]


def inpaint(art, lab, centres, rad=RAD):
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    out = art.astype(np.float64).copy()
    records = []
    for (cx, cy) in centres:
        hole = ((xx - cx) ** 2 + (yy - cy) ** 2 <= rad ** 2) & (lab == 11)
        ring = (((xx - cx) ** 2 + (yy - cy) ** 2 > rad ** 2) &
                ((xx - cx) ** 2 + (yy - cy) ** 2 <= (rad + 8) ** 2) &
                (lab == 11) & ~hole)
        best = None
        for (x0, y0, x1, y1) in SOURCE_RECTS:
            for sx in range(x0 + rad, x1 - rad + 1, 4):
                for sy in range(y0 + rad, y1 - rad + 1, 4):
                    ys = yy[ring] + (sy - cy)
                    xs = xx[ring] + (sx - cx)
                    d = art[ys, xs]
                    o = art[yy[ring], xx[ring]]
                    score = float(np.mean((d.astype(np.float64) -
                                           o.astype(np.float64)) ** 2))
                    if best is None or score < best[0]:
                        best = (score, sx, sy)
        score, sx, sy = best
        ys = yy[hole] + (sy - cy)
        xs = xx[hole] + (sx - cx)
        src = art[ys, xs].astype(np.float64)
        d = np.sqrt((xx[hole] - cx) ** 2 + (yy[hole] - cy) ** 2)
        a = np.clip((rad - d) / 5.0, 0, 1)[:, None]
        out[yy[hole], xx[hole]] = (src * a +
                                   art[yy[hole], xx[hole]].astype(np.float64) *
                                   (1 - a))
        records.append({"centre": [int(cx), int(cy)], "radius": rad,
                        "source": [int(sx), int(sy)],
                        "ring_mse": round(score, 2),
                        "pixels": int(hole.sum())})
    out8 = np.clip(np.rint(out), 0, 255).astype(np.uint8)
    return out8, records


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--art", default=str(B.DEFAULT_ART))
    ap.add_argument("--out", default=str(Path(B.DEFAULT_ART).with_name(
        "pl0020_clothes_user_inpainted.png")))
    ap.add_argument("--report", default=str(B.DEFAULT_OUT / "button_inpaint.json"))
    a = ap.parse_args(argv)
    art = np.asarray(Image.open(a.art).convert("RGB")
                     .resize((SIZE, SIZE), Image.LANCZOS))
    sub = R.submeshes_for(R.CLOTHES, R.character_mesh("pl0020"))[0]
    lab, _ = B.rasterise_islands(sub, SIZE)
    centres = find_discs(art, lab)
    print("discs", centres)
    if len(centres) != 4:
        raise SystemExit("expected 4 painted discs, found %d" % len(centres))
    out, records = inpaint(art, lab, centres)
    Image.fromarray(out).save(a.out)
    # residual gold inside the holes
    gold = ((out[:, :, 0] > 110) & (out[:, :, 1] > 75) &
            (out[:, :, 2] < 100) & (out[:, :, 0].astype(int) >
                                    out[:, :, 1] + 20))
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    residual = 0
    for cx, cy in centres:
        hole = (xx - cx) ** 2 + (yy - cy) ** 2 <= RAD ** 2
        residual += int((gold & hole).sum())
    report = {"art": str(Path(a.art).resolve()), "out": str(Path(a.out).resolve()),
              "discs": records, "residual_gold": residual,
              "radius": RAD, "source_rects": SOURCE_RECTS}
    Path(a.report).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("residual gold", residual)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
