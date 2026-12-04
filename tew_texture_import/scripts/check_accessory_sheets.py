#!/usr/bin/env python3
"""Prove that a per-chapter accessory sheet is identical at every mip.

Decision 3 (2026-11-22): before one edited PNG is reused for all chapter
atlases, decode the metal rect at mips 0-6 from every atlas that holds it and
compare every atlas with a reference.  The check is read-only.

Usage:
    python scripts\\check_accessory_sheets.py
    python scripts\\check_accessory_sheets.py --material pl0000_tools_metal_c_ng
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402

from PIL import Image  # noqa: E402


def psnr(a, b):
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = (d * d).mean()
    return 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--material", default=A.TOOLS_METAL)
    ap.add_argument("--mips", default="0,1,2,3,4,5,6")
    ap.add_argument("--out", default=str(config.SURVEY / "accessories" / "sheet_check"))
    a = ap.parse_args(argv)
    mips = [int(x) for x in a.mips.split(",")]
    vmtr = A.load_vmtr()
    name = A.norm(a.material)
    recs = {atlas: r[name] for atlas, r in vmtr.items() if name in r}
    if not recs:
        raise SystemExit("no .vmtr record for %s" % a.material)
    out = Path(a.out) / A.ACCESSORY_MATERIALS[name]["short"]
    out.mkdir(parents=True, exist_ok=True)

    import tew_page_emu
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()

    result = {"material": name, "mips": {}, "identical_all_mips": True,
              "atlases": sorted(recs)}
    atlases = sorted(recs)
    for mip in mips:
        print("mip %d" % mip, flush=True)
        ref_atlas = atlases[0]
        ref = None
        rows = {}
        for atlas in atlases:
            r = recs[atlas]
            rect = (r["x"], r["y"], r["w"], r["h"])
            img, missing = M.decode_rect_rgb(atlas, rect, mip, emu=emu)
            if ref is None:
                ref = img
                Image.fromarray(img).save(out / ("mip%d.png" % mip))
            d = np.abs(img.astype(np.int16) - ref.astype(np.int16))
            rows[atlas] = {
                "rect": list(rect), "size": list(img.shape[1::-1]),
                "missing_pages": missing,
                "max_abs": int(d.max()),
                "mean_abs": round(float(d.mean()), 6),
                "psnr": round(float(psnr(img, ref)), 3),
                "identical": bool(d.max() == 0 and missing == 0),
            }
            if not rows[atlas]["identical"]:
                result["identical_all_mips"] = False
                Image.fromarray(img).save(out / ("mip%d_%s.png" % (mip, atlas)))
            print("  %-28s max %3d  mean %.4f  PSNR %6.2f  missing %d" % (
                atlas, d.max(), d.mean(), rows[atlas]["psnr"], missing),
                flush=True)
        result["mips"][str(mip)] = rows
    (out / "check.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("identical at every mip:", result["identical_all_mips"])
    return 0 if result["identical_all_mips"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
