#!/usr/bin/env python3
"""Bake the flat-colour waistcoat materials of the edited GLB into the diffuse.

The edited ``sebastian_antique_gold_back.glb`` moves some faces of Sebastian's
clothes material to three flat-colour glTF materials:

    14  Antique gold woven fabric waistcoat back   baseColorFactor (0.2, 0.135, 0.055)
    15  Black fabric waistcoat trim                baseColorFactor (0.006, 0.007, 0.008)
    13  Original waistcoat buttons - brass         baseColorFactor (0.48, 0.28, 0.085)

Materials 14 and 15 are baked into the diffuse at their UV islands, using the
linear -> sRGB conversion of baseColorFactor.  Material 13 is **not** baked;
its UV islands overlap the trousers (reported in the JSON).

The GLB is read directly (glTF 2.0 binary); no glTF library is needed.  The
rasteriser is a small Pillow polygon fill per triangle plus a few pixels of
dilation.  Triangles containing the exporter's (-1, 0) UV artefact are skipped.

Usage:
    python scripts/bake_flat_materials.py --glb <path> --diffuse <png> \
        --out-dir <work>/bimage/bake --size 2048
"""
import argparse
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def load_glb(path):
    data = open(path, "rb").read()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB: %r" % magic)
    off = 12
    js = bin_ = None
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_ = chunk
    if js is None or bin_ is None:
        raise ValueError("GLB has no JSON/BIN chunk")
    return js, bin_


def accessor(js, bin_, index):
    a = js["accessors"][index]
    bv = js["bufferViews"][a["bufferView"]]
    comps = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    dtypes = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
    arr = np.frombuffer(bin_, dtype=dtypes[a["componentType"]],
                        count=a["count"] * comps,
                        offset=bv.get("byteOffset", 0) + a.get("byteOffset", 0))
    return arr.reshape(a["count"], comps) if comps > 1 else arr


def linear_to_srgb(c):
    c = float(c)
    if c <= 0.0031308:
        v = 12.92 * c
    else:
        v = 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return int(round(max(0.0, min(1.0, v)) * 255))


def material_rgb(mat):
    f = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1, 1, 1, 1])
    return tuple(linear_to_srgb(x) for x in f[:3])


def primitives_for(js, wanted):
    out = []
    for mi, mesh in enumerate(js.get("meshes", [])):
        for pi, pr in enumerate(mesh.get("primitives", [])):
            mat = pr.get("material")
            if mat in wanted:
                out.append((mi, pi, mat, pr))
    return out


def raster_mask(js, bin_, pr, size, uv_flip_v=False):
    uv = accessor(js, bin_, pr["attributes"]["TEXCOORD_0"]).astype(np.float64)
    if pr.get("indices") is not None:
        idx = accessor(js, bin_, pr["indices"]).astype(np.int64)
    else:
        idx = np.arange(len(uv), dtype=np.int64)
    tri = idx.reshape(-1, 3)
    W = H = size
    mask = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(mask)
    kept = skipped = 0
    for t in tri:
        p = uv[t].copy()
        # Skip the exporter's (-1, 0) artefact and anything outside the atlas.
        if (p[:, 0] < -0.01).any() or (p[:, 1] < -0.01).any():
            skipped += 1
            continue
        if (p[:, 0] > 1.01).any() or (p[:, 1] > 1.01).any():
            skipped += 1
            continue
        if uv_flip_v:
            p[:, 1] = 1.0 - p[:, 1]
        pts = [(float(p[k, 0] * (W - 1)), float(p[k, 1] * (H - 1))) for k in range(3)]
        draw.polygon(pts, fill=255)
        kept += 1
    return mask, kept, skipped


def bake(glb, diffuse_path, out_dir, size=2048, dilation=3, flip_v=False):
    js, bin_ = load_glb(glb)
    mats = {i: m for i, m in enumerate(js.get("materials", []))}
    wanted = [13, 14, 15]
    prims = primitives_for(js, wanted)
    if not prims:
        raise SystemExit("none of materials 13/14/15 are used by a primitive")
    before = Image.open(diffuse_path).convert("RGBA")
    if before.size != (size, size):
        before = before.resize((size, size), Image.LANCZOS)
    before_arr = np.asarray(before).copy()
    out = before.copy()
    report = {"glb": os.path.basename(glb), "diffuse": os.path.basename(diffuse_path), "size": size,
              "flip_v": flip_v, "dilation_px": dilation, "materials": {}, "primitives": []}
    masks = {}
    for mi, pi, mat, pr in prims:
        mask, kept, skipped = raster_mask(js, bin_, pr, size, uv_flip_v=flip_v)
        masks[mat] = mask
        report["primitives"].append({"mesh": mi, "prim": pi, "material": mat,
                                     "triangles_kept": kept, "triangles_skipped": skipped})
    # Bake 14 then 15; do not bake 13.
    for mat in (14, 15):
        if mat not in masks:
            continue
        m = masks[mat]
        if dilation > 0:
            m = m.filter(ImageFilter.MaxFilter(2 * dilation + 1))
        m = np.asarray(m, np.uint8)
        color = material_rgb(mats[mat])
        a = (m.astype(np.float32) / 255.0)[..., None]
        arr = np.asarray(out).astype(np.float32)
        arr[..., :3] = arr[..., :3] * (1 - a) + np.array(color, np.float32) * a
        arr[..., 3] = 255
        out = Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8))
        report["materials"][str(mat)] = {
            "name": mats[mat].get("name"),
            "baseColorFactor": mats[mat].get("pbrMetallicRoughness", {}).get("baseColorFactor"),
            "srgb": color,
            "pixels": int((m > 0).sum()),
            "baked": True,
        }
    # Material 13 is reported, not baked.
    if 13 in masks:
        m13 = masks[13]
        m13d = m13.filter(ImageFilter.MaxFilter(2 * dilation + 1)) if dilation else m13
        m13n = np.asarray(m13d) > 0
        # The user's overlap rectangle is in UV space; convert to pixels.
        x0, x1 = int(0.40 * (size - 1)), int(0.62 * (size - 1))
        y0, y1 = int(0.53 * (size - 1)), int(0.58 * (size - 1))
        inside = m13n[y0:y1 + 1, x0:x1 + 1].sum()
        total = int(m13n.sum())
        report["materials"]["13"] = {
            "name": mats[13].get("name"),
            "baseColorFactor": mats[13].get("pbrMetallicRoughness", {}).get("baseColorFactor"),
            "srgb": material_rgb(mats[13]),
            "pixels": total,
            "baked": False,
            "overlap_rect_uv": [0.40, 0.53, 0.62, 0.58],
            "overlap_pixels": int(inside),
            "overlap_fraction": round(float(inside) / max(1, total), 4),
        }
    os.makedirs(out_dir, exist_ok=True)
    before.save(os.path.join(out_dir, "diffuse_before.png"))
    out.save(os.path.join(out_dir, "diffuse_baked.png"))
    # Overlay for visual checking: 14 = blue, 15 = green, 13 = red.
    ov = before_arr.copy()
    for mat, col in ((14, (0, 0, 255, 255)), (15, (0, 255, 0, 255)), (13, (255, 0, 0, 255))):
        if mat in masks:
            m = np.asarray(masks[mat]) > 0
            ov[m] = (ov[m].astype(np.float32) * 0.25 + np.array(col, np.float32) * 0.75).astype(np.uint8)
    Image.fromarray(ov).save(os.path.join(out_dir, "material_overlay.png"))
    for mat, m in masks.items():
        m.save(os.path.join(out_dir, "mask_mat%d.png" % mat))
    with open(os.path.join(out_dir, "bake_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, sort_keys=True)
    print(json.dumps(report, indent=1, sort_keys=True))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glb", required=True)
    ap.add_argument("--diffuse", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--dilation", type=int, default=3)
    ap.add_argument("--flip-v", action="store_true")
    a = ap.parse_args(argv)
    bake(a.glb, a.diffuse, a.out_dir, a.size, a.dilation, a.flip_v)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
