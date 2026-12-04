#!/usr/bin/env python3
"""Build a lossless "edit" glb from the full-res pl0020 export.

The exporter writes every opaque base colour as JPEG quality 91, so its glb is a
preview, not the sheet pixels.  For painting, this script appends the exported
mip-0 sheet PNGs to the glb as new images and points the three raincoat
materials at them.  Geometry, skins and every other image stay untouched.

Usage:
    python scripts\\make_edit_glb.py ^
        --glb ..\\dump\\characters\\pl0020_fullres\\out\\pl0020.glb ^
        --out ..\\dump\\characters\\pl0020_fullres\\out\\pl0020_edit.glb
"""
import argparse
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

import raincoat as R  # noqa: E402
from PIL import Image  # noqa: E402
import io  # noqa: E402

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


def read_glb(path):
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or version != 2:
        raise SystemExit("not a glTF 2.0 binary: %s" % path)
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


def png_bytes(path):
    im = Image.open(path).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue(), im.size


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--export", default=str(config.WORK / "raincoat" / "export"))
    a = ap.parse_args(argv)
    js, binary = read_glb(a.glb)
    binary = bytearray(binary)
    js.setdefault("bufferViews", [])
    js.setdefault("images", [])
    js.setdefault("textures", [])
    by_source = {}
    for m in js.get("materials", []):
        src = (m.get("extras") or {}).get("source_material")
        if src:
            by_source[R.norm(src)] = m
    replaced = {}
    for mat, info in R.SHEETS.items():
        m = by_source.get(mat)
        if not m:
            raise SystemExit("material missing from glb: %s" % mat)
        sheet = Path(a.export) / (info["short"] + ".png")
        data, size = png_bytes(sheet)
        while len(binary) % 4:
            binary.append(0)
        bv_index = len(js["bufferViews"])
        js["bufferViews"].append({"buffer": 0, "byteOffset": len(binary),
                                  "byteLength": len(data)})
        binary += data
        img_index = len(js["images"])
        js["images"].append({"bufferView": bv_index, "mimeType": "image/png",
                             "name": info["short"]})
        tex_index = len(js["textures"])
        sampler = 0
        old = ((m.get("pbrMetallicRoughness") or {})
               .get("baseColorTexture") or {}).get("index")
        if old is not None and "sampler" in js["textures"][old]:
            sampler = js["textures"][old]["sampler"]
        js["textures"].append({"source": img_index, "sampler": sampler})
        m.setdefault("pbrMetallicRoughness", {})["baseColorTexture"] = {
            "index": tex_index, "texCoord": 0}
        replaced[info["short"]] = {"image": img_index, "texture": tex_index,
                                   "size": list(size), "bytes": len(data)}
    js["buffers"][0]["byteLength"] = len(bytes(binary) + b"\x00" * ((-len(binary)) % 4))
    write_glb(a.out, js, binary)
    print("wrote", a.out)
    for k, v in replaced.items():
        print("  %-22s %sx%s  %s B (lossless PNG)" % (
            k, v["size"][0], v["size"][1], v["bytes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
