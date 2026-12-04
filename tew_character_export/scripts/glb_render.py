#!/usr/bin/env python3
"""glb_render.py -- textured CPU renders of an exported character .glb.

Reads the .glb back (no source mesh, no Blender, no browser), paints its
triangles with a z-buffer and the embedded base-colour textures, and writes one
image per view or a contact sheet.  Front is yaw 270 (the convention the Stage 9
checkpoint uses); `--views 270,315,0,90` gives front, 3/4, side and back.

With `--pose JOINT:AXIS:DEG` the script poses one joint's subtree and skins
every skinned primitive with the file's own JOINTS_0 / WEIGHTS_0 / IBM tables,
so the render shows the deformed model (used for elbow/knee/arm checks).

Alpha modes: MASK discards below `alphaCutoff`; BLEND is composited without
writing depth (cornea, eye occlusion); OPAQUE writes depth.

Usage:
    python scripts/glb_render.py out/np00xx.glb --views 270,315,0,90 \
        --out renders/np00xx_views.png --title "np00xx default"
    python scripts/glb_render.py out/em8400_rigged.glb --pose l_forearm:z:-60 \
        --views 270,315 --out renders/em8400_elbow.png
"""
import argparse
import io
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
import validate_character_glb as V  # noqa: E402

VIEW_NAMES = {270: "front", 315: "three-quarter", 0: "side", 90: "back",
              180: "side-opposite", 45: "three-quarter-opposite"}


# --------------------------------------------------------------------------
def load(path):
    return V.load(path)


def node_matrix(nd):
    if "matrix" in nd:
        return np.array(nd["matrix"], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    if "translation" in nd:
        m[:3, 3] = nd["translation"]
    if "rotation" in nd:
        x, y, z, w = nd["rotation"]
        m[:3, :3] = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    if "scale" in nd:
        m[:3, :3] = m[:3, :3] @ np.diag(nd["scale"])
    return m


def globals_of(j):
    out = {}

    def walk(i, parent):
        out[i] = parent @ node_matrix(j["nodes"][i])
        for c in j["nodes"][i].get("children", []):
            walk(c, out[i])
    for root in j["scenes"][j.get("scene", 0)]["nodes"]:
        walk(root, np.eye(4))
    return out


def subtree(j, root):
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(j["nodes"][n].get("children", []))
    return out


def pose_globals(j, G, joint, axis, deg):
    names = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    if joint not in names:
        raise SystemExit("joint %r is not in the file (have %s)"
                         % (joint, ", ".join(x for x in names if x)[:200]))
    ni = names[joint]
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    R = {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
         "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
         "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]
    pivot = G[ni][:3, 3]
    W = np.eye(4)
    W[:3, :3] = R
    W[:3, 3] = pivot - R @ pivot
    out = dict(G)
    for n in subtree(j, ni):
        out[n] = W @ G[n]
    return out, joint


# --------------------------------------------------------------------------
def read_accessor(j, b, idx):
    return V.read_accessor(j, b, idx)


def load_images(j, b):
    cache = {}

    def img(ti):
        if ti in cache:
            return cache[ti]
        src = j["textures"][ti]["source"]
        im = j["images"][src]
        if "bufferView" in im:
            bv = j["bufferViews"][im["bufferView"]]
            o = bv.get("byteOffset", 0)
            raw = b[o:o + bv["byteLength"]]
            I = np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"),
                           dtype=np.float32) / 255.0
        else:
            I = None
        cache[ti] = I
        return I
    return img


def collect(j, b, G=None, max_texture=1024):
    """Parts with display geometry, UVs, triangles, colour and alpha settings."""
    G = G or globals_of(j)
    get_img = load_images(j, b)
    parts = []
    skin_data = {}

    def skin_of(si):
        if si in skin_data:
            return skin_data[si]
        sk = j["skins"][si]
        ibms = read_accessor(j, b, sk["inverseBindMatrices"])
        S = np.stack([G[ni] @ ibms[k].reshape(4, 4).T
                      for k, ni in enumerate(sk["joints"])])
        skin_data[si] = S
        return S

    def walk(i, P):
        nd = j["nodes"][i]
        W = P @ node_matrix(nd)
        if "mesh" in nd:
            for pr in j["meshes"][nd["mesh"]]["primitives"]:
                at = pr["attributes"]
                pos = read_accessor(j, b, at["POSITION"]).astype(np.float64)
                nrm = (read_accessor(j, b, at["NORMAL"]).astype(np.float64)
                       if "NORMAL" in at else None)
                if "skin" in nd:
                    S = skin_of(nd["skin"])
                    JJ = read_accessor(j, b, at["JOINTS_0"]).astype(np.int64)
                    WW = read_accessor(j, b, at["WEIGHTS_0"]).astype(np.float64)
                    WW = WW / (65535.0 if j["accessors"][at["WEIGHTS_0"]]
                               ["componentType"] == 5123 else 255.0)
                    ph = np.concatenate([pos, np.ones((len(pos), 1))], axis=1)
                    acc = np.zeros((len(pos), 4))
                    nacc = np.zeros((len(pos), 3)) if nrm is not None else None
                    for k in range(4):
                        M = S[JJ[:, k]]                     # (n,4,4)
                        acc += WW[:, k:k + 1] * np.einsum("nij,nj->ni", M, ph)
                        if nrm is not None:
                            nacc += WW[:, k:k + 1] * np.einsum(
                                "nij,nj->ni", M[:, :3, :3], nrm)
                    pos = acc[:, :3]
                    if nrm is not None:
                        nrm = nacc
                else:
                    pos = (np.concatenate([pos, np.ones((len(pos), 1))],
                                          axis=1) @ W.T)[:, :3]
                    if nrm is not None:
                        nrm = nrm @ W[:3, :3].T
                if nrm is not None:
                    nrm = nrm / np.maximum(
                        np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
                uv = (read_accessor(j, b, at["TEXCOORD_0"]).astype(np.float64)
                      if "TEXCOORD_0" in at else
                      np.zeros((len(pos), 2)))
                idx = (read_accessor(j, b, pr["indices"]).astype(np.int64)
                       .reshape(-1, 3) if "indices" in pr else
                       np.arange(len(pos)).reshape(-1, 3))
                m = (j["materials"][pr["material"]] if "material" in pr else {})
                pbr = m.get("pbrMetallicRoughness", {})
                bc = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1]),
                              dtype=np.float64)
                tex = None
                if "baseColorTexture" in pbr:
                    tex = get_img(pbr["baseColorTexture"]["index"])
                    if tex is not None and max(tex.shape[:2]) > max_texture:
                        im = Image.fromarray((tex * 255).astype(np.uint8))
                        im.thumbnail((max_texture, max_texture))
                        tex = np.asarray(im, dtype=np.float32) / 255.0
                parts.append({
                    "pos": pos, "nrm": nrm, "uv": uv, "tris": idx,
                    "bc": bc, "tex": tex,
                    "mode": m.get("alphaMode", "OPAQUE"),
                    "cutoff": float(m.get("alphaCutoff", 0.5)),
                    "name": m.get("name", ""),
                })
        for c in nd.get("children", []):
            walk(c, W)
    for r in j["scenes"][j.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return parts


# --------------------------------------------------------------------------
def render(parts, yaw, size=520, elev=8.0):
    allp = np.vstack([p["pos"] for p in parts])
    lo, hi = allp.min(0), allp.max(0)
    c = (lo + hi) / 2
    a = math.radians(yaw)
    e = math.radians(elev)
    R = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0],
                  [-math.sin(a), 0, math.cos(a)]])
    tilt = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)],
                     [0, math.sin(e), math.cos(e)]])
    sc = size * 0.92 / max(hi[1] - lo[1], hi[0] - lo[0], hi[2] - lo[2], 1e-6)
    Z = np.full((size, size), -1e30)
    C = np.zeros((size, size, 3)) + np.array([0.09, 0.10, 0.11])
    L = np.array([0.45, 0.65, 0.75])
    L /= np.linalg.norm(L)
    for p in parts:
        v = (p["pos"] - c) @ R.T @ tilt.T
        X = v[:, 0] * sc + size / 2
        Y = size / 2 - v[:, 1] * sc
        D = v[:, 2]
        uv, tex, bc = p["uv"], p["tex"], p["bc"]
        nrm = p["nrm"]
        for t in p["tris"]:
            x, y, d = X[t], Y[t], D[t]
            x0 = int(max(0, math.floor(x.min())))
            x1 = int(min(size - 1, math.ceil(x.max())))
            y0 = int(max(0, math.floor(y.min())))
            y1 = int(min(size - 1, math.ceil(y.max())))
            if x1 < x0 or y1 < y0:
                continue
            den = ((y[1] - y[2]) * (x[0] - x[2]) +
                   (x[2] - x[1]) * (y[0] - y[2]))
            if abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + .5,
                                 np.arange(y0, y1 + 1) + .5)
            w0 = ((y[1] - y[2]) * (gx - x[2]) +
                  (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) +
                  (x[0] - x[2]) * (gy - y[2])) / den
            w2 = 1 - w0 - w1
            m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not m.any():
                continue
            dz = w0 * d[0] + w1 * d[1] + w2 * d[2]
            sub = Z[y0:y1 + 1, x0:x1 + 1]
            if p["mode"] == "BLEND":
                front = m & (dz >= sub - 1e-6)
            else:
                front = m & (dz > sub)
            if not front.any():
                continue
            col = np.tile(bc[:3], (front.sum(), 1))
            alpha = np.full(front.sum(), bc[3])
            if tex is not None:
                u = (w0 * uv[t[0], 0] + w1 * uv[t[1], 0] +
                     w2 * uv[t[2], 0])[front]
                vv = (w0 * uv[t[0], 1] + w1 * uv[t[1], 1] +
                      w2 * uv[t[2], 1])[front]
                h, wd = tex.shape[:2]
                px = tex[((vv % 1) * h).astype(int) % h,
                         ((u % 1) * wd).astype(int) % wd]
                col = px[:, :3] * bc[:3]
                alpha = px[:, 3] * bc[3]
            if nrm is not None:
                nn = (w0[front] * nrm[t[0], 0] + w1[front] * nrm[t[1], 0] +
                      w2[front] * nrm[t[2], 0])
                ny = (w0[front] * nrm[t[0], 1] + w1[front] * nrm[t[1], 1] +
                      w2[front] * nrm[t[2], 1])
                nz = (w0[front] * nrm[t[0], 2] + w1[front] * nrm[t[1], 2] +
                      w2[front] * nrm[t[2], 2])
                ln = np.sqrt(nn * nn + ny * ny + nz * nz)
                ln[ln < 1e-9] = 1
                sh = 0.32 + 0.68 * np.abs((nn * L[0] + ny * L[1] +
                                           nz * L[2]) / ln)
            else:
                sh = 1.0
            sh = np.clip(sh * (0.85 + 0.25 * (bc[3] > 0)), 0, 1.5)
            if p["mode"] == "MASK":
                keep = alpha >= p["cutoff"]
                if not keep.any():
                    continue
                mm = np.zeros_like(front)
                mm[front] = keep
                front = mm
                col = col[keep]
                sh = sh[keep]
                alpha = alpha[keep]
                sub[front] = dz[front]
            cell = C[y0:y1 + 1, x0:x1 + 1]
            if p["mode"] == "BLEND":
                a3 = alpha[:, None]
                cell[front] = cell[front] * (1 - a3) + col * sh[:, None] * a3
            else:
                cell[front] = col * sh[:, None]
                sub[front] = dz[front]
    return Image.fromarray((np.clip(C, 0, 1) * 255).astype(np.uint8))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb")
    ap.add_argument("--views", default="270,315,0,90",
                    help="comma separated yaw angles (front = 270)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--title", default=None)
    ap.add_argument("--size", type=int, default=520)
    ap.add_argument("--max-texture", type=int, default=1024)
    ap.add_argument("--pose", default=None,
                    help="JOINT:AXIS:DEG (axis x|y|z), e.g. l_forearm:z:-60")
    ap.add_argument("--crop", default=None,
                    help="normalised crop left,top,right,bottom of each view "
                         "(e.g. 0.30,0.60,0.72,1.0 for the feet)")
    ap.add_argument("--elev", type=float, default=8.0,
                    help="camera elevation in degrees (default 8)")
    a = ap.parse_args(argv)
    path = a.glb if os.path.isabs(a.glb) else str(config.WORK / a.glb)
    j, b = load(path)
    G = globals_of(j)
    pose_label = ""
    if a.pose:
        joint, axis, deg = a.pose.split(":")
        G, _ = pose_globals(j, G, joint, axis, float(deg))
        pose_label = "  pose %s %s%.0f" % (joint, axis, float(deg))
    parts = collect(j, b, G, a.max_texture)
    views = [float(x) for x in a.views.split(",")]
    crop = None
    if a.crop:
        crop = [float(x) for x in a.crop.split(",")]
        if len(crop) != 4:
            raise SystemExit("--crop wants left,top,right,bottom")
    ims = []
    for v in views:
        im = render(parts, v, a.size, a.elev)
        if crop:
            l, t, r, bo = crop
            box = (max(0, int(l * a.size)), max(0, int(t * a.size)),
                   min(a.size, int(r * a.size)), min(a.size, int(bo * a.size)))
            im = im.crop(box).resize((a.size, a.size), Image.Resampling.LANCZOS)
        ims.append(im)
    title = a.title or os.path.basename(path)
    W = Image.new("RGB", (a.size * len(ims), a.size + 30), (18, 19, 24))
    dr = ImageDraw.Draw(W)
    dr.text((8, 8), "%s%s  views %s" %
            (title, pose_label, ",".join(str(int(v)) for v in views)),
            fill=(225, 225, 228))
    for i, im in enumerate(ims):
        W.paste(im, (a.size * i, 30))
        dr.text((a.size * i + 8, 14), VIEW_NAMES.get(int(views[i]), str(int(views[i]))),
                fill=(170, 172, 180))
    out = a.out
    if out is None:
        out = os.path.join(os.path.dirname(path), "renders",
                           os.path.splitext(os.path.basename(path))[0] + "_views.png")
    if not os.path.isabs(out):
        out = str(config.WORK / out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    W.save(out)
    print("wrote %s (%dx%d)" % (out, W.width, W.height))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
