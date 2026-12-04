#!/usr/bin/env python3
"""make_contact_sheet.py -- stack a character's render rows into one image.

The Stage 9 per-character renders are `views.png` (front, 3/4, side, back) and
`pose.png` (textured elbow pose).  This script stacks them (and any assembly
rows) into `renders/contact_sheet.png`, adding a small label above each row.

Usage:
    python scripts/make_contact_sheet.py --character pl1000
    python scripts/make_contact_sheet.py --character np00xx --assembly np00xx__0053_0150_0250
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", required=True)
    ap.add_argument("--assembly", action="append", default=None,
                    help="include one or more assembly render rows (repeatable)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    cid = a.character.lower()
    renders = config.WORK / cid / "renders"
    rows = []
    prefixes = [""]
    for asm in (a.assembly or []):
        prefixes.append(asm + "_")
    for p in prefixes:
        for name in ("views.png", "pose.png"):
            f = renders / (p + name)
            if f.is_file():
                rows.append((p.rstrip("_") or cid, name.split(".")[0], f))
    if not rows:
        raise SystemExit("no render rows under %s" % renders)
    ims = [(label + "  " + kind, Image.open(f).convert("RGB")) for label, kind, f in rows]
    W = max(im.width for _, im in ims)
    H = sum(im.height + 26 for _, im in ims)
    sheet = Image.new("RGB", (W, H), (16, 17, 20))
    dr = ImageDraw.Draw(sheet)
    y = 0
    for label, im in ims:
        dr.text((8, y + 7), label, fill=(225, 225, 228))
        sheet.paste(im, (0, y + 26))
        y += im.height + 26
    out = (config.WORK / a.out) if a.out else (renders / "contact_sheet.png")
    if not os.path.isabs(str(out)):
        out = config.WORK / out
    os.makedirs(os.path.dirname(str(out)), exist_ok=True)
    sheet.save(out)
    print("wrote", out, sheet.size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
