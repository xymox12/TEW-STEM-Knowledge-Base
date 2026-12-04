#!/usr/bin/env python3
"""Preview the user-painted face on both outfits (and the pl0011 cutscene head).

Replaces, on temporary work-folder glbs:
  * the head material base with the edited head sheet:
      - pl0000 (default outfit): the user's face + the game's grime;
      - pl0020 (long coat): the user's face, clean;
      - pl0011 (coat, ch1/ch15 cutscene): the same clean coat sheet;
  * the hair and beard material bases with the grey payloads decoded from the
    .bimage files (RGBA, so the shipped cutout drives the alpha test).

Renders head-and-shoulders at ~1440 px tall, front and 3/4, and writes
``raincoat/export/preview_heads_grey.png``.  Nothing here writes a game file.

Usage:
    python scripts\\render_head_preview.py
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
import render_clothes_compare as RC  # noqa: E402

HEAD0 = "characters/pl/pl0000/model/texture/pl0000_head_c_ng"
HEAD2 = "characters/pl/pl0020/model/texture/pl0020_head_c_ng"
HEAD11 = "characters/pl/pl0011/model/texture/pl0011_face_c_ng"
HAIR = "characters/pl/pl0010/model/texture/pl0010_hair_c_ng"
BEARD = "characters/pl/pl0010/model/texture/pl0010_beard_c_ng"


def png_rgba(arr):
    import io
    im = Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8), "RGBA")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=str(config.WORK / ".." / "characters"))
    ap.add_argument("--head-dir", default=str(config.WORK / "head_stage"))
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    ap.add_argument("--size", type=int, default=3200)
    a = ap.parse_args(argv)
    exp = Path(a.export)
    exp.mkdir(parents=True, exist_ok=True)
    work = config.WORK / "raincoat" / "render"
    work.mkdir(parents=True, exist_ok=True)
    hd = Path(a.head_dir)
    hair = np.asarray(Image.open(hd / "hair_grey.png").convert("RGBA"))
    beard = np.asarray(Image.open(hd / "beard_grey.png").convert("RGBA"))

    # the glb material names come from the character export, not the game mesh
    models = [
        ("pl0000", "default outfit", Path(a.work) / "pl0000" / "out" / "pl0000.glb",
         [("characters/pl/pl0010/model/texture/pl0010_face_c_ng",
           hd / "pl0000_head_edited_1920.png")],
         (0.32, 0.015, 0.68, 0.275)),
        ("pl0020", "long coat", Path(a.work) / "pl0020" / "out" / "pl0020.glb",
         [(HEAD2, hd / "pl0020_head_edited_1920.png"),
          (HEAD0, hd / "pl0000_head_edited_1920.png")],
         (0.32, 0.015, 0.68, 0.275)),
        ("pl0011", "coat cutscene", Path(a.work) / "pl0011" / "out" / "pl0011.glb",
         [(HEAD11, hd / "pl0011_face_edited_1920.png")],
         (0.06, 0.015, 0.94, 0.66)),
    ]
    panels = {}
    boxes = {}
    for name, label, glb, heads, box in models:
        if not glb.is_file():
            print("  (%s: glb missing, skipped)" % name)
            continue
        js, binary = RC.read_glb(glb)
        for head_mat, head_png in heads:
            mi = RC.material_index(js, head_mat)
            if mi is None:
                print("  (%s: no %s material)" % (name, head_mat.split("/")[-1]))
                continue
            js, binary = RC.replace_base(js, binary, mi,
                                         RC.png_bytes(head_png, 1920), 1920)
        for mat, rgba in ((HAIR, hair), (BEARD, beard)):
            mi = RC.material_index(js, mat)
            if mi is None:
                print("  (%s: no %s material)" % (name, mat.split("/")[-1]))
                continue
            js, binary = RC.replace_base(js, binary, mi, png_rgba(rgba), 2048)
        out_glb = work / ("%s_face.glb" % name)
        RC.write_glb(out_glb, js, binary)
        out = work / ("%s_face_views.png" % name)
        cmd = [sys.executable, str(config.CHAR_SCRIPTS / "glb_render.py"),
               str(out_glb), "--views", "270,315", "--out", str(out),
               "--title", "%s %s - user face" % (name, label), "--size", str(a.size)]
        print(" ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
        panels[name] = (label, Image.open(out).convert("RGB"))
        boxes[name] = box

    # head-and-shoulders crops
    crops = {}
    for name, (label, im) in panels.items():
        pw = im.width // 2
        row = []
        for i in range(2):
            panel = im.crop((i * pw, 0, (i + 1) * pw, im.height))
            bx = boxes[name]
            box = (int(bx[0] * panel.width), int(bx[1] * panel.height),
                   int(bx[2] * panel.width), int(bx[3] * panel.height))
            c = panel.crop(box)
            c = c.resize((round(c.width * 1440 / c.height), 1440),
                         Image.LANCZOS)
            row.append(c)
        crops[name] = row
    names = [n for n in ("pl0000", "pl0020", "pl0011") if n in crops]
    cw = max(c.width for row in crops.values() for c in row)
    bar = 34
    sheet = Image.new("RGB", (cw * 2 + 8, (1440 + bar) * len(names) + 8),
                      (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for r, name in enumerate(names):
        label = panels[name][0]
        for i, view in enumerate(("front", "three-quarter")):
            x = i * (cw + 8)
            y = r * (1440 + bar + 8)
            d.text((x + 8, y + 10), "%s - %s - %s" % (name, label, view),
                   fill=(235, 235, 235))
            sheet.paste(crops[name][i], (x, y + bar))
    sheet.save(exp / "preview_heads_grey.png")
    print("wrote", exp / "preview_heads_grey.png", sheet.size)
    for name, row in crops.items():
        p = exp / ("preview_head_%s.png" % name)
        combined = Image.new("RGB", (row[0].width + row[1].width + 8, 1440),
                             (0, 0, 0))
        combined.paste(row[0], (0, 0))
        combined.paste(row[1], (row[0].width + 8, 0))
        combined.save(p)
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
