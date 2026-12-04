#!/usr/bin/env python3
"""Render the B7 clothes art (pl0000) against the baked transfer (pl0020).

Both glbs are temporary copies in the work folder: the pl0000 clothes material
gets the B7 baked diffuse as base colour, and the pl0020 clothes material gets
the baked transfer; the coat primitives are removed from pl0020 so the
waistcoat/trousers are visible.  The three views (front, 3/4, back) are stacked
into one comparison image.

Nothing here writes a game file.

Usage:
    python scripts\\render_clothes_compare.py
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


def read_glb(path):
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise SystemExit("not a glb: %s" % path)
    off, js, binary = 12, None, b""
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8:off + 8 + clen]
        if ctype == JSON_CHUNK:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == BIN_CHUNK:
            binary = chunk
        off += 8 + clen + ((-clen) % 4)
    return js, binary


def write_glb(path, js, binary):
    raw = json.dumps(js, separators=(",", ":")).encode("utf-8")
    raw += b" " * ((-len(raw)) % 4)
    binary = bytes(binary) + b"\x00" * ((-len(binary)) % 4)
    total = 12 + 8 + len(raw) + 8 + len(binary)
    out = bytearray()
    out += struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(raw), JSON_CHUNK)
    out += raw
    out += struct.pack("<II", len(binary), BIN_CHUNK)
    out += binary
    Path(path).write_bytes(bytes(out))


def png_bytes(path, size):
    im = Image.open(path).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    import io
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def png_bytes_array(rgb):
    """Encode an H x W x 3 uint8 array as PNG bytes."""
    import io
    im = Image.fromarray(np.ascontiguousarray(rgb, dtype=np.uint8), "RGB")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def material_index(js, source):
    for i, m in enumerate(js.get("materials", [])):
        if R.norm((m.get("extras") or {}).get("source_material", "")) == source:
            return i
    return None


def replace_base(js, binary, mat_index, png, size):
    binary = bytearray(binary)
    while len(binary) % 4:
        binary.append(0)
    bv = len(js["bufferViews"])
    js["bufferViews"].append({"buffer": 0, "byteOffset": len(binary),
                              "byteLength": len(png)})
    binary += png
    img = len(js["images"])
    js["images"].append({"bufferView": bv, "mimeType": "image/png"})
    tex = len(js["textures"])
    old = ((js["materials"][mat_index].get("pbrMetallicRoughness") or {})
           .get("baseColorTexture") or {}).get("index")
    sampler = js["textures"][old].get("sampler", 0) if old is not None else 0
    js["textures"].append({"source": img, "sampler": sampler})
    js["materials"][mat_index].setdefault("pbrMetallicRoughness", {})[
        "baseColorTexture"] = {"index": tex, "texCoord": 0}
    js["buffers"][0]["byteLength"] = len(binary)
    return js, binary


def drop_primitive_material(js, mat_index):
    for mesh in js.get("meshes", []):
        prims = [p for p in mesh.get("primitives", [])
                 if p.get("material") != mat_index]
        mesh["primitives"] = prims


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pl0000", default=str(config.WORK / ".." / "characters" / "pl0000" / "out" / "pl0000.glb"))
    ap.add_argument("--pl0020", default=str(config.WORK / ".." / "characters" / "pl0020" / "out" / "pl0020.glb"))
    ap.add_argument("--b7", default=str(config.WORK / "bimage" / "bake" / "diffuse_baked.png"))
    ap.add_argument("--bake", default=str(config.WORK / "raincoat" / "export" / "clothes_bake" / "pl0020_clothes_c_ng_bake_v3.png"))
    ap.add_argument("--out", default=str(config.WORK / "raincoat" / "export" / "clothes_compare.png"))
    ap.add_argument("--views", default="270,315,90")
    a = ap.parse_args(argv)
    work = config.WORK / "raincoat" / "render"
    work.mkdir(parents=True, exist_ok=True)

    js, binary = read_glb(a.pl0000)
    mi = material_index(js, R.norm("characters/pl/pl0000/model/texture/pl00_clothes_c_ng"))
    if mi is None:
        raise SystemExit("pl0000 clothes material not found")
    js, binary = replace_base(js, binary, mi, png_bytes(a.b7, 1920), 1920)
    p0 = work / "pl0000_b7.glb"
    write_glb(p0, js, binary)

    js, binary = read_glb(a.pl0020)
    mc = material_index(js, R.COAT)
    mi = material_index(js, R.CLOTHES)
    if mi is None:
        raise SystemExit("pl0020 clothes material not found")
    js, binary = replace_base(js, binary, mi, png_bytes(a.bake, 1920), 1920)
    if mc is not None:
        drop_primitive_material(js, mc)
    p2 = work / "pl0020_bake_nocoat.glb"
    write_glb(p2, js, binary)

    renderer = config.CHAR_SCRIPTS / "glb_render.py"
    outs = []
    for label, path in (("pl0000  B7 clothes", p0),
                        ("pl0020  transfer (coat hidden)", p2)):
        out = work / (label.split()[0] + "_views.png")
        cmd = [sys.executable, str(renderer), str(path),
               "--views", a.views, "--out", str(out), "--title", label,
               "--size", "900"]
        print(" ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
        outs.append((label, out))
    ims = [Image.open(p).convert("RGB") for _l, p in outs]
    w = max(im.width for im in ims)
    resized = []
    for (label, _p), im in zip(outs, ims):
        if im.width != w:
            im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        bar = Image.new("RGB", (w, 34), (24, 24, 24))
        ImageDraw.Draw(bar).text((10, 9), label, fill=(235, 235, 235))
        canvas = Image.new("RGB", (w, bar.height + im.height), (0, 0, 0))
        canvas.paste(bar, (0, 0))
        canvas.paste(im, (0, bar.height))
        resized.append(canvas)
    total_h = sum(im.height for im in resized) + 8
    out = Image.new("RGB", (w, total_h), (0, 0, 0))
    y = 0
    for im in resized:
        out.paste(im, (0, y))
        y += im.height + 4
    out.save(a.out)
    print("wrote", a.out)
    # close-ups: panel 0 = front, panel 2 = back (the view order is 270,315,90)
    regions = {
        "collar": (0.24, 0.08, 0.76, 0.45),
        "waistcoat_back": (0.24, 0.10, 0.76, 0.55),
        "trousers_back": (0.24, 0.48, 0.76, 1.00),
    }
    panels = {}
    for label, im in (("pl0000 B7", ims[0]), ("pl0020 transfer", ims[1])):
        pw = im.width // 3
        panels[label] = [im.crop((i * pw, 0, (i + 1) * pw, im.height))
                         for i in range(3)]
    for name, (l, t, r, b) in regions.items():
        view = 2 if name != "collar" else 0
        crops = []
        for label in ("pl0000 B7", "pl0020 transfer"):
            panel = panels[label][view]
            box = (int(l * panel.width), int(t * panel.height),
                   int(r * panel.width), int(b * panel.height))
            crops.append((label, panel.crop(box)))
        cw = max(c.width for _l, c in crops)
        ch = sum(c.height + 34 for _l, c in crops)
        canvas = Image.new("RGB", (cw, ch), (0, 0, 0))
        yy = 0
        for label, c in crops:
            bar = Image.new("RGB", (cw, 30), (24, 24, 24))
            ImageDraw.Draw(bar).text((8, 7), label, fill=(235, 235, 235))
            canvas.paste(bar, (0, yy))
            canvas.paste(c, (0, yy + 30))
            yy += 30 + c.height
        p = Path(a.out).with_name(Path(a.out).stem + "_" + name + ".png")
        canvas.save(p)
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
