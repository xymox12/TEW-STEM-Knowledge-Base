#!/usr/bin/env python3
"""Make a strongly tinted accessory source PNG for the sandbox test.

The tint is applied per category mask; the importer still uses the same mask, so
only the accessory islands are re-encoded.  The source outside the mask is left
as the original art (it is not used by the importer).

Usage:
    python scripts\\make_accessory_tint.py --export <work>\\accessories\\export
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
import acc_sheets as A  # noqa: E402

COLOURS = {
    "tools": {
        "boots": (220, 40, 40),
        "belt": (40, 200, 80),
        "holster": (50, 90, 230),
        "straps": (240, 200, 40),
        "pouches": (240, 130, 30),
        "vest_buttons": (180, 60, 200),
    },
    "metal": {
        "fittings": (80, 200, 230),
        "belt_buckle": (230, 60, 200),
        "holster_ring": (255, 150, 30),
    },
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", default=str(config.WORK / "accessories" / "export"))
    ap.add_argument("--alpha", type=float, default=0.75,
                    help="colour fraction (0.75 = strong tint)")
    a = ap.parse_args(argv)
    root = Path(a.export)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    made = {}
    for mat, entry in manifest["materials"].items():
        short = entry["short"]
        kind = "metal" if "metal" in short else "tools"
        src = np.array(Image.open(root / (short + ".png")).convert("RGB"),
                       dtype=np.float64)
        out = src.copy()
        used = []
        for cat, col in COLOURS[kind].items():
            mp = root / "masks" / ("%s_%s.png" % (short, cat))
            if not mp.is_file():
                continue
            m = np.array(Image.open(mp).convert("L")) > 127
            if not m.any():
                continue
            c = np.array(col, dtype=np.float64)
            out[m] = out[m] * (1.0 - a.alpha) + c * a.alpha
            used.append({"category": cat, "colour": list(col),
                         "pixels": int(m.sum())})
        p = root / (short + "_tint.png")
        Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8)).save(p)
        made[mat] = {"png": str(p.resolve()), "categories": used}
        print("%-32s %s" % (short, p))
        if entry.get("chapters"):
            chap_dir = root / (short + "_chapters_tint")
            chap_dir.mkdir(parents=True, exist_ok=True)
            for atlas, ch in entry["chapters"].items():
                srcp = Path(ch["png"])
                simg = np.array(Image.open(srcp).convert("RGB"),
                                dtype=np.float64)
                sout = simg.copy()
                for cat, col in COLOURS[kind].items():
                    mp = root / "masks" / ("%s_%s.png" % (short, cat))
                    if not mp.is_file():
                        continue
                    m = np.array(Image.open(mp).convert("L")) > 127
                    if not m.any():
                        continue
                    c = np.array(col, dtype=np.float64)
                    sout[m] = sout[m] * (1.0 - a.alpha) + c * a.alpha
                Image.fromarray(np.clip(np.rint(sout), 0, 255).astype(np.uint8)).save(
                    chap_dir / (atlas + ".png"))
            made[mat]["chapters"] = str(chap_dir.resolve())
            print("%-32s %s (%d chapters)" % ("", chap_dir, len(entry["chapters"])))
    (root / "tint_manifest.json").write_text(json.dumps(made, indent=1),
                                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
