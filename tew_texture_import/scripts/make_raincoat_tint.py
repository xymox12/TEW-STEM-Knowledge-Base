#!/usr/bin/env python3
"""Build the raincoat diagnostic tint sources (solid colours per layer).

    coat dry albedo   red over body/front/sym, blue over the buttons
    coat wet albedo   green over the whole coat (segment 4 / decoder slot 3)
    trousers          magenta
    head              cyan

The importer writes each colour only inside the sheet's UV mask; the PNGs are
full 1920^2 rect crops, so they can be inspected directly.  Nothing here writes
a game file.

Usage:
    python scripts\\make_raincoat_tint.py
    python scripts\\make_raincoat_tint.py --out <work>\\raincoat\\export\\tint
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
import acc_mod as M  # noqa: E402

from PIL import Image  # noqa: E402

RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
MAGENTA = (255, 0, 255)
CYAN = (0, 255, 255)


def paint(base, mask, colour):
    out = np.array(base, dtype=np.uint8, copy=True)
    out[mask] = colour
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    export = Path(a.export)
    out = Path(a.out) if a.out else export / "tint"
    out.mkdir(parents=True, exist_ok=True)
    subs = R.character_mesh("pl0020")
    man = {"created": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "colours": {"coat_dry": RED, "coat_buttons": BLUE,
                       "coat_wet": GREEN, "pants": MAGENTA, "head": CYAN},
           "files": {}}

    def load(short):
        p = export / (short + ".png")
        return np.array(Image.open(p).convert("RGB"))

    # coat: red body/front/sym, blue buttons
    coat = load("pl0020_coat_c_ng")
    masks, _label, _ids = R.sheet_masks(R.COAT, coat.shape[1], coat.shape[0],
                                       subs=subs)
    warm = np.zeros(coat.shape[:2], bool)
    for c in ("coat_body", "coat_sym", "coat_front"):
        warm |= masks[c]
    dry = paint(coat, warm, RED)
    dry = paint(dry, masks["coat_buttons"], BLUE)
    Image.fromarray(dry).save(out / "pl0020_coat_c_ng_tint.png")
    # second layer: green over the whole coat (including buttons)
    allcoat = np.zeros(coat.shape[:2], bool)
    for c in R.SHEETS[R.COAT]["categories"]:
        allcoat |= masks[c]
    wet = paint(coat, allcoat, GREEN)
    Image.fromarray(wet).save(out / "pl0020_coat_c_ng_second.png")

    # trousers
    pants = load("pl0020_clothes_c_ng")
    pmask, _pm, _pl, _pi = R.union_mask(R.CLOTHES, pants.shape[1],
                                       pants.shape[0], subs=subs)
    Image.fromarray(paint(pants, pmask, MAGENTA)).save(
        out / "pl0020_clothes_c_ng_tint.png")

    # head
    head = load("pl0020_head_c_ng")
    hmask, _hm, _hl, _hi = R.union_mask(R.HEAD, head.shape[1], head.shape[0],
                                       subs=subs)
    Image.fromarray(paint(head, hmask, CYAN)).save(
        out / "pl0020_head_c_ng_tint.png")

    for name in ("pl0020_coat_c_ng_tint.png", "pl0020_coat_c_ng_second.png",
                 "pl0020_clothes_c_ng_tint.png", "pl0020_head_c_ng_tint.png"):
        p = out / name
        man["files"][name] = {"path": str(p.resolve()),
                              "sha256": M.sha256_file(p),
                              "size": [Image.open(p).width, Image.open(p).height]}
        print("%-40s %s" % (name, man["files"][name]["sha256"][:16]))
    (out / "tint_manifest.json").write_text(json.dumps(man, indent=1),
                                            encoding="utf-8")
    print("wrote", out / "tint_manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
