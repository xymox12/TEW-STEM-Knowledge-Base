#!/usr/bin/env python3
"""Check that a character glb carries the raincoat sheets (read only).

The stage-9 exporter embeds the material images in the glb.  This script reads
the glb back, finds each raincoat material by ``extras.source_material`` and
compares its base-colour image with the exported mip-0 sheet PNG.  The glb base
colour is written as JPEG quality 91 by ``prepare_export_textures.write_base``,
so the expected difference is the JPEG error, not the sheet art.

Usage:
    python scripts\\check_raincoat_glb.py --glb dump\\characters\\pl0020_fullres\\pl0020\\out\\pl0020.glb
"""
import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

import raincoat as R  # noqa: E402
from PIL import Image  # noqa: E402


def read_glb(path):
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise SystemExit("not a glb: %s" % path)
    off = 12
    js = None
    binary = None
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            binary = chunk
        off += 8 + clen + ((-clen) % 4)
    return js, binary


def image_bytes(js, binary, image_index):
    img = js["images"][image_index]
    if "bufferView" in img:
        bv = js["bufferViews"][img["bufferView"]]
        start = bv.get("byteOffset", 0)
        return binary[start:start + bv["byteLength"]]
    uri = img.get("uri") or ""
    if uri.startswith("data:"):
        import base64
        return base64.b64decode(uri.split(",", 1)[1])
    return Path(uri).read_bytes()


def psnr(a, b):
    if a.shape != b.shape:
        return None, None
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = (d * d).mean()
    return (99.0 if mse == 0 else float(10 * np.log10(255 * 255 / mse)),
            int(np.abs(d).max()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glb", required=True)
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    a = ap.parse_args(argv)
    js, binary = read_glb(a.glb)
    by_source = {}
    for m in js.get("materials", []):
        src = (m.get("extras") or {}).get("source_material")
        if src:
            by_source[R.norm(src)] = m
    out = {"glb": str(Path(a.glb).resolve()), "materials": {}}
    for mat, info in R.SHEETS.items():
        m = by_source.get(mat)
        if not m:
            out["materials"][info["short"]] = {"error": "material not in glb"}
            continue
        pbr = m.get("pbrMetallicRoughness") or {}
        tex = (pbr.get("baseColorTexture") or {}).get("index")
        if tex is None:
            out["materials"][info["short"]] = {"error": "no base colour texture"}
            continue
        src_img = js["textures"][tex]["source"]
        raw = image_bytes(js, binary, src_img)
        im = Image.open(__import__("io").BytesIO(raw)).convert("RGB")
        sheet = Image.open(Path(a.export) / (info["short"] + ".png")).convert("RGB")
        arr = np.asarray(im)
        ref = np.asarray(sheet)
        if im.size != sheet.size:
            im = im.resize(sheet.size, Image.Resampling.LANCZOS)
            arr = np.asarray(im)
        p, mx = psnr(arr, ref)
        out["materials"][info["short"]] = {
            "image_size": list(im.size), "sheet_size": list(sheet.size),
            "glb_image_mime": js["images"][src_img].get("mimeType"),
            "psnr_vs_sheet": None if p is None else round(p, 3),
            "max_abs_vs_sheet": mx,
            "identical": bool(mx == 0),
        }
        print("%-22s %s %sx%s  PSNR %s dB  max %s" % (
            info["short"], out["materials"][info["short"]]["glb_image_mime"],
            im.width, im.height, out["materials"][info["short"]]["psnr_vs_sheet"],
            mx))
    out_path = Path(a.export) / "glb_check.json"
    out_path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
