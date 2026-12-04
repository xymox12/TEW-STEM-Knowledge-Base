#!/usr/bin/env python3
"""Preview the user's painted pl0020 clothes sheet before building.

Two renders:
  * coat ON, head-and-torso at in-game scale (~1440 px tall), front + 3/4,
    like the chapter-1 screenshot;
  * full body without the coat, front / 3/4 / back.

Plus a waistcoat close-up to check the painted buttons and leather tabs against
the 3D button geometry.  The coat is the decoded dry atlas layer; the clothes
material is the user composite.  Work-folder glbs only.

Usage:
    python scripts\\render_clothes_user_preview.py
"""
import argparse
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


def decode_dry_coat(atlas_dir):
    rect = R.rects_of(R.COAT)["common"]
    old = config.VT_DIR
    config.VT_DIR = Path(atlas_dir)
    M._INDEX_CACHE.pop("common", None)
    try:
        dry, _ = M.decode_rect_rgb("common", rect, 0)
    finally:
        config.VT_DIR = old
        M._INDEX_CACHE.pop("common", None)
    return dry


def render(path, views, out, size, title, elev=None):
    cmd = [sys.executable, str(config.CHAR_SCRIPTS / "glb_render.py"), str(path),
           "--views", views, "--out", str(out), "--title", title,
           "--size", str(size)]
    if elev is not None:
        cmd += ["--elev", str(elev)]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    return Image.open(out).convert("RGB")


def label_sheet(panels, out, heading):
    bar = 34
    w = max(p.width for _l, p in panels)
    rows = []
    for label, im in panels:
        canvas = Image.new("RGB", (w, bar + im.height), (0, 0, 0))
        d = ImageDraw.Draw(canvas)
        d.text((10, 10), label, fill=(235, 235, 235))
        canvas.paste(im, ((w - im.width) // 2, bar))
        rows.append(canvas)
    total = Image.new("RGB", (w, sum(r.height for r in rows) + 8), (0, 0, 0))
    y = 0
    for r in rows:
        total.paste(r, (0, y))
        y += r.height + 4
    total.save(out)
    print("wrote", out, total.size)
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glb", default=str(config.WORK / ".." / "characters" / "pl0020" / "out" / "pl0020.glb"))
    ap.add_argument("--atlas-dir", default=str(config.WORK / "raincoat" / "build_real_cprime"))
    ap.add_argument("--clothes",
                    default=str(config.WORK / "raincoat" / "export" / "clothes_user" /
                                "pl0020_clothes_user_composite.png"))
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    a = ap.parse_args(argv)
    exp = Path(a.export)
    work = config.WORK / "raincoat" / "render"
    work.mkdir(parents=True, exist_ok=True)

    dry = decode_dry_coat(a.atlas_dir)
    js, binary = RC.read_glb(a.glb)
    mc = RC.material_index(js, R.COAT)
    mi = RC.material_index(js, R.CLOTHES)
    js, binary = RC.replace_base(js, binary, mc, RC.png_bytes_array(dry), 1920)
    js, binary = RC.replace_base(js, binary, mi, RC.png_bytes(a.clothes, 1920), 1920)
    coat_glb = work / "pl0020_user_coat.glb"
    RC.write_glb(coat_glb, js, binary)
    js2, bin2 = RC.read_glb(coat_glb)
    RC.drop_primitive_material(js2, mc)
    nocoat_glb = work / "pl0020_user_nocoat.glb"
    RC.write_glb(nocoat_glb, js2, bin2)

    # 1. in-game scale: render large, crop head-and-torso
    big = 2560
    coat_views = render(coat_glb, "270,315", work / "user_coat_big.png", big,
                        "pl0020 user clothes, coat on")
    pw = coat_views.width // 2
    # head-and-torso: the model is centred; keep the upper ~54 %
    box = (int(0.22 * pw), int(0.015 * big),
           int(0.78 * pw), int(0.555 * big))
    crops = []
    for i, name in enumerate(("front", "three-quarter")):
        panel = coat_views.crop((i * pw, 0, (i + 1) * pw, coat_views.height))
        c = panel.crop(box)
        c = c.resize((round(c.width * 1440 / c.height), 1440), Image.LANCZOS)
        crops.append(("coat on, open - %s  (head and torso, 1440 px)" % name, c))
    label_sheet(crops, exp / "preview_ingame_coat.png",
                "user clothes - in-game scale")

    # 2. full body without the coat
    nocoat = render(nocoat_glb, "270,315,90", work / "user_nocoat.png", 1500,
                    "pl0020 user clothes, coat hidden")
    pw = nocoat.width // 3
    pans = []
    for i, name in enumerate(("front", "three-quarter", "back")):
        p = nocoat.crop((i * pw, 0, (i + 1) * pw, nocoat.height))
        pans.append(("no coat - %s" % name, p))
    label_sheet(pans, exp / "preview_fullbody_nocoat.png",
                "user clothes - full body")

    # 3. waistcoat close-up: painted buttons vs 3D buttons
    zoom = 2880
    zoom_views = render(nocoat_glb, "270", work / "user_zoom.png", zoom,
                        "pl0020 user clothes, chest")
    # chest band in the fitted full-body render
    z = zoom_views.crop((int(0.29 * zoom), int(0.03 * zoom),
                         int(0.71 * zoom), int(0.46 * zoom)))
    z = z.resize((z.width * 2, z.height * 2), Image.LANCZOS)
    z.save(exp / "preview_waistcoat_buttons.png")
    print("wrote", exp / "preview_waistcoat_buttons.png", z.size)
    btn = z.crop((int(0.42 * z.width), int(0.38 * z.height),
                  int(0.60 * z.width), int(0.82 * z.height)))
    btn = btn.resize((btn.width * 2, btn.height * 2), Image.LANCZOS)
    btn.save(exp / "preview_buttons_zoom.png")
    print("wrote", exp / "preview_buttons_zoom.png", btn.size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
