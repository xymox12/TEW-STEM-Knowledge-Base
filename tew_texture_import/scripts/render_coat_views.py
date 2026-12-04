#!/usr/bin/env python3
"""Render pl0020 with the coat ON, dry and wet, for judging it before install.

Both layers are decoded from the patched atlas at mip 0 (segment 0 dry,
segment 4 wet) and put on the coat material; the clothes material gets the
region bake.  Every view is a work-folder glb; no game file is written.

Outputs in ``raincoat\\export``:
    coat_views_dry.png / coat_views_wet.png   front, 3/4, back
    coat_compare.png                          both layers stacked
    coat_closeups.png                         coat front and back, 2x

Usage:
    python scripts\\render_coat_views.py --atlas-dir <work>\\raincoat\\build_real_cprime
"""
import argparse
import json
import subprocess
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
import acc_mod as M  # noqa: E402
import render_clothes_compare as RC  # noqa: E402


def decode_layers(atlas_dir):
    rect = R.rects_of(R.COAT)["common"]
    old = config.VT_DIR
    config.VT_DIR = Path(atlas_dir)
    M._INDEX_CACHE.pop("common", None)
    try:
        dry, _ = M.decode_rect_rgb("common", rect, 0)
        wet = R.decode_rect_slot("common", rect, 0, 3)[0][..., :3]
    finally:
        config.VT_DIR = old
        M._INDEX_CACHE.pop("common", None)
    return dry, wet


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--atlas-dir", default=str(config.WORK / "raincoat" / "build_real_cprime"))
    ap.add_argument("--glb", default=str(config.WORK / ".." / "characters" / "pl0020" / "out" / "pl0020.glb"))
    ap.add_argument("--bake", default=str(config.WORK / "raincoat" / "export" / "clothes_user" / "pl0020_clothes_user_composite.png"))
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    a = ap.parse_args(argv)
    exp = Path(a.export)
    work = config.WORK / "raincoat" / "render"
    work.mkdir(parents=True, exist_ok=True)
    dry, wet = decode_layers(a.atlas_dir)
    print("coat dry", dry.shape, "wet", wet.shape)

    panels = {}
    for name, coat_img in (("dry", dry), ("wet", wet)):
        js, binary = RC.read_glb(a.glb)
        mc = RC.material_index(js, R.COAT)
        mi = RC.material_index(js, R.CLOTHES)
        if mc is None:
            raise SystemExit("coat material not found")
        js, binary = RC.replace_base(js, binary, mc,
                                     RC.png_bytes_array(coat_img), 1920)
        js, binary = RC.replace_base(js, binary, mi,
                                     RC.png_bytes(Path(a.bake), 1920), 1920)
        glb = work / ("pl0020_coat_%s.glb" % name)
        RC.write_glb(glb, js, binary)
        out = exp / ("coat_views_%s.png" % name)
        cmd = [sys.executable, str(config.CHAR_SCRIPTS / "glb_render.py"),
               str(glb), "--views", "270,315,90", "--out", str(out),
               "--title", "pl0020 coat %s 270,315,90" % name,
               "--size", "900"]
        subprocess.run(cmd, check=True)
        panels[name] = Image.open(out).convert("RGB")
        print("wrote", out)

    # stacked comparison with labels
    bar = 34
    w = max(p.width for p in panels.values())
    rows = []
    for name in ("dry", "wet"):
        im = panels[name]
        label = "coat %s: dry (segment 0)" if name == "dry" else \
            "coat %s: wet (segment 4)"
        canvas = Image.new("RGB", (w, bar + im.height), (0, 0, 0))
        d = ImageDraw.Draw(canvas)
        d.text((10, 10), label % name, fill=(235, 235, 235))
        canvas.paste(im, (0, bar))
        rows.append(canvas)
    total = Image.new("RGB", (w, sum(r.height for r in rows) + 8), (0, 0, 0))
    y = 0
    for r in rows:
        total.paste(r, (0, y))
        y += r.height + 4
    total.save(exp / "coat_compare.png")
    print("wrote", exp / "coat_compare.png")

    # close-ups: front = panel 0, back = panel 2
    regions = {"front": (0, 0.26, 0.10, 0.74, 0.72),
               "back": (2, 0.26, 0.08, 0.74, 0.72)}
    crops = []
    for name in ("dry", "wet"):
        im = panels[name]
        pw = im.width // 3
        for rname, (view, l, t, r, b) in regions.items():
            panel = im.crop((view * pw, 0, (view + 1) * pw, im.height))
            box = (int(l * panel.width), int(t * panel.height),
                   int(r * panel.width), int(b * panel.height))
            c = panel.crop(box)
            c = c.resize((c.width * 2, c.height * 2), Image.LANCZOS)
            crops.append(("coat %s - %s" % (name, rname), c))
    cw = max(c.width for _l, c in crops)
    ch = sum(c.height + 30 for _l, c in crops)
    sheet = Image.new("RGB", (cw, ch), (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    y = 0
    for label, c in crops:
        d.text((8, y + 6), label, fill=(235, 235, 235))
        sheet.paste(c, (0, y + 30))
        y += 30 + c.height
    sheet.save(exp / "coat_closeups.png")
    print("wrote", exp / "coat_closeups.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
