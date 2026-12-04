#!/usr/bin/env python3
"""check_normal_maps.py -- verify the hair normal map's layout and green convention.

The hair/eyelash normal maps are stand-alone `.bimage` BC3 payloads, not virtual
textures.  This prints:

  * channel ranges and whether alpha is constant (DXT5nm would store X in A);
  * the correlation of R/G with the gradient of the diffuse luminance, using
    the same test as the map pipeline.  After the green flip, R vs d/du and
    G vs d/dv have opposite signs because PNG rows run down; the raw G is the
    negative of the saved G.

Usage:
    python check_normal_maps.py
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

BASE = "characters__pl__pl0010__model__texture__pl0010_hair_c_ng"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tex-dir", default=None)
    a = ap.parse_args(argv)
    tex = a.tex_dir or str(config.WORK / "textures" / "char")
    dpath = os.path.join(tex, BASE + "_d.png")
    npath = os.path.join(tex, BASE + "_n.png")
    if not (os.path.isfile(dpath) and os.path.isfile(npath)):
        raise SystemExit("run decode_character_textures.py first")

    dif = np.asarray(Image.open(dpath).convert("RGBA"))
    nimg = Image.open(npath)
    nrm = np.asarray(nimg.convert("RGB"))
    if nimg.mode == "RGBA":
        nalpha = np.asarray(nimg)[:, :, 3]
        alpha_note = "RGBA, alpha unique %d (%d..%d)" % (
            len(np.unique(nalpha)), nalpha.min(), nalpha.max())
        constant_alpha = len(np.unique(nalpha)) == 1
    else:
        alpha_note = "%s (no alpha channel)" % nimg.mode
        constant_alpha = True
    if dif.shape[:2] != nrm.shape[:2]:
        h, w = dif.shape[:2]
        nrm = np.asarray(Image.fromarray(nrm).resize((w, h), Image.Resampling.LANCZOS))
    # work at half resolution: enough for the gradient test, much faster
    dif = dif[::2, ::2]
    nrm = nrm[::2, ::2]
    alpha = dif[:, :, 3]

    print("hair normal: %d x %d, %s"
          % (nrm.shape[1], nrm.shape[0], alpha_note))
    for i, name in enumerate("RGB"):
        c = nrm[:, :, i]
        print("  %s: %d..%d mean %.1f" % (name, c.min(), c.max(), c.mean()))

    L = 0.2126 * dif[:, :, 0] + 0.7152 * dif[:, :, 1] + 0.0722 * dif[:, :, 2]
    L = np.asarray(Image.fromarray(np.uint8(np.clip(L, 0, 255)))
                   .filter(ImageFilter.GaussianBlur(2))).astype(np.float32)
    gy, gx = np.gradient(L)
    mask = (alpha > 127) & (np.abs(gx) + np.abs(gy) > 2)
    N = nrm.astype(np.float32) / 127.5 - 1.0

    def corr(a, b):
        return np.corrcoef(a[mask], b[mask])[0, 1]

    print("gradient correlations over %d opaque texels:" % mask.sum())
    print("  R vs d/du: %+.4f" % corr(N[:, :, 0], gx))
    print("  G vs d/dv: %+.4f  (saved, OpenGL)" % corr(N[:, :, 1], gy))
    print("  raw G     : %+.4f  (DirectX)" % corr(-N[:, :, 1], gy))

    ok = (constant_alpha and corr(N[:, :, 1], gy) > 0.2
          and corr(-N[:, :, 1], gy) < -0.2)
    print("verdict: %s (plain RGB, green flipped to OpenGL)"
          % ("OK" if ok else "UNEXPECTED"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
