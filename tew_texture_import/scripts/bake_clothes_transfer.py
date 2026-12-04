#!/usr/bin/env python3
"""Bake the B7 clothes art from the pl0000 body onto the pl0020 outfit.

Modes
-----
``--mode regions`` (default, part C1')
    per-region method, chosen from the review of the C1 render:

    * **waistcoat front** (pl0020 comp 2, x > its body axis): constrained 3D
      projection onto the pl0000 ``m_vest__nv`` main UV island, outward normals,
      dot >= 0.4, nearest texel inside the source island;
    * **trousers** (pl0020 comp 0, without the black footwear islands): no
      projection; colour transfer of pl0020's own stock texels to the pl0000
      ``m_pants_leg__np`` statistics (per-channel mean/std in Lab), keeping
      pl0020's own detail, seams and stitching;
    * **waistcoat back** (comp 2, x <= its body axis): the same colour transfer
      to the pl0000 vest olive back-panel statistics;
    * **shirt/collar** (comp 1), **hip pouches** (comp 3/4), **tie/buttons**
      (comps 5-8) and anything else: stock.

``--mode fixed``
    the C1 constrained projection over the whole waistcoat (kept to reproduce
    the C1 render).

``--mode old``
    the first C1 transfer (all clean-clothes submeshes, nearest triangle only,
    bilinear source sampling).

Every mode writes diagnostics in pl0020 UV space (1920^2): the source submesh
and source UV island each texel sampled, and near-black texels split
unprojected / dilated / projected.  ``regions`` also writes the region map
(``region_map.png``) and the installer mask (``region_mask.png``).

Source file: ``bimage/bake/diffuse_baked.png`` (the baked diffuse the installed
B7 tiles were built from).  ``--source`` switches to the 1254^2 pre-bake art.

Usage:
    python scripts\\bake_clothes_transfer.py --mode regions
    python scripts\\bake_clothes_transfer.py --mode fixed --diagnose-only
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402

from PIL import Image, ImageDraw  # noqa: E402

CLOTHES_MAT = "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"
TARGET_MAT = R.CLOTHES
SIZE = 1920
SRC_SIZE = 2048
DEFAULT_SOURCE = config.WORK / "bimage" / "bake" / "diffuse_baked.png"
DEFAULT_EXPORT = config.WORK / "raincoat" / "export"
CELL = 3.0

SOURCE_NAMES = ["m_pants_leg__np", "m_vest__nv", "m_shirt__nn",
                "m_r_sholder", "m_r_shrit_arm__na"]
SOURCE_COLOURS = {
    "none": (0, 0, 0),
    "m_pants_leg__np": (40, 90, 220),
    "m_vest__nv": (230, 80, 60),
    "m_shirt__nn": (60, 200, 90),
    "m_r_sholder": (240, 200, 60),
    "m_r_shrit_arm__na": (200, 80, 220),
}

# pl0020 clothes UV islands at the feet: black stock leather, not trousers
FOOTWEAR_ISLANDS = (4, 5)
REGION_COLOURS = {
    "trousers": (200, 48, 190),
    "vest_front": (48, 120, 230),
    "vest_back": (214, 190, 48),
    "stock": (44, 44, 44),
}
REGION_ORDER = ["trousers", "vest_front", "vest_back", "stock"]


# ---------------------------------------------------------------------------
def load_img(path, size):
    im = Image.open(path).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return np.asarray(im)


def srgb_to_lab(rgb):
    """sRGB 0..255 (..., 3) -> CIELAB D65 (..., 3)."""
    a = np.asarray(rgb, np.float64) / 255.0
    a = np.where(a <= 0.04045, a / 12.92,
                 np.power((a + 0.055) / 1.055, 2.4))
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = a @ m.T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    d = 6.0 / 29.0

    def f(t):
        return np.where(t > d ** 3, np.cbrt(t), t / (3 * d * d) + 4.0 / 29.0)

    fx, fy, fz = f(xyz[..., 0]), f(xyz[..., 1]), f(xyz[..., 2])
    return np.stack([116.0 * fy - 16.0, 500.0 * (fx - fy),
                     200.0 * (fy - fz)], -1)


def lab_to_srgb(lab):
    """CIELAB D65 -> sRGB 0..255, clipped to the displayable range."""
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0
    d = 6.0 / 29.0

    def finv(t):
        return np.where(t > d, t ** 3, 3.0 * d * d * (t - 4.0 / 29.0))

    xyz = np.stack([finv(fx), finv(fy), finv(fz)], -1)
    xyz *= np.array([0.95047, 1.0, 1.08883])
    m = np.array([[3.2404542, -1.5371385, -0.4985314],
                  [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    rgb = xyz @ m.T
    rgb = np.where(rgb <= 0.0031308, 12.92 * rgb,
                   1.055 * np.power(np.maximum(rgb, 0.0), 1 / 2.4) - 0.055)
    return np.clip(np.rint(rgb * 255.0), 0, 255)


def uv_islands(sub):
    """Per-triangle UV island id (union-find on shared vertex indices)."""
    tris = list(sub.triangles())
    parent = list(range(len(tris)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    first = {}
    for ti, (a, b, c) in enumerate(tris):
        for v in (a, b, c):
            if v in first:
                union(ti, first[v])
            else:
                first[v] = ti
    roots = {}
    out = []
    for ti in range(len(tris)):
        r = find(ti)
        if r not in roots:
            roots[r] = len(roots) + 1
        out.append(roots[r])
    return out


def orient_outward(tris, normals, axis):
    """Flip each normal to point away from a body axis point (x/y radial)."""
    cen = tris.mean(1)
    rad = cen.copy()
    rad[:, 0] -= axis[0]
    rad[:, 1] -= axis[1]
    rad[:, 2] = 0.0
    flip = np.einsum("ij,ij->i", normals, rad) < 0
    normals = normals.copy()
    normals[flip] *= -1.0
    return normals


def bbox_axis(tris):
    """Body axis point from a 3D bounding-box centre (not the density mean)."""
    p = tris.reshape(-1, 3)
    return (p.min(0) + p.max(0)) * 0.5


def source_table(subs, mode="old"):
    """Flat source triangles with submesh, UV island and normal.

    In ``fixed``/``regions`` mode only the trouser submesh and the vest's
    largest UV island (the body, without the black trim strips) are used.
    """
    tris, uvs, normals, sub_idx, island = [], [], [], [], []
    sub_names = list(SOURCE_NAMES)
    next_island = 1
    constrained = mode in ("fixed", "regions")
    for s in subs:
        mat = A.norm(s.material)
        if mat != A.norm(CLOTHES_MAT):
            continue
        name = (s.name or "").lower()
        if name not in SOURCE_NAMES:
            continue
        if constrained and name not in ("m_pants_leg__np", "m_vest__nv"):
            continue
        si = SOURCE_NAMES.index(name)
        P = np.asarray([v[:3] for v in s.verts], np.float64)
        UV = np.asarray([[v[3], v[4]] for v in s.verts], np.float64)
        isl = uv_islands(s)
        if constrained and name == "m_vest__nv":
            from collections import Counter
            counts = Counter(isl)
            main = max(counts, key=counts.get)
            tris_iter = [t for ti, t in enumerate(s.triangles())
                         if isl[ti] == main]
            ti_iter = [ti for ti in range(len(isl)) if isl[ti] == main]
        else:
            tris_iter = list(s.triangles())
            ti_iter = list(range(len(tris_iter)))
        start = len(tris)
        for ti, (a, b, c) in zip(ti_iter, tris_iter):
            t = P[[a, b, c]]
            n = np.cross(t[1] - t[0], t[2] - t[0])
            ln = np.linalg.norm(n)
            n = n / ln if ln > 1e-9 else np.array([0, 0, 1.0])
            tris.append(t)
            uvs.append(UV[[a, b, c]])
            normals.append(n)
            sub_idx.append(si)
            island.append(next_island + isl[ti] - 1)
        if len(tris) > start:
            axis = bbox_axis(np.asarray(tris[start:]))
            normals[start:] = list(orient_outward(
                np.asarray(tris[start:]), np.asarray(normals[start:]), axis))
        next_island += max(isl)
    return (np.asarray(tris), np.asarray(uvs), np.asarray(normals),
            np.asarray(sub_idx), np.asarray(island), sub_names)


def target_table():
    """Target triangles, UVs, outward normals, per-triangle 3D component.

    The outward test uses each component's own body axis: pl0020's torso is
    offset in x (about +5), so the world origin would flip the vest back's
    normals to the front and the back would sample the front art.
    """
    subs = R.submeshes_for(TARGET_MAT, R.character_mesh("pl0020"))
    tris, uvs, normals, part, isl_ids = [], [], [], [], []
    for s in subs:
        P = np.asarray([v[:3] for v in s.verts], np.float64)
        UV = np.asarray([[v[3], v[4]] for v in s.verts], np.float64)
        _t, comp, _stats = A.components_3d(s)
        isl = uv_islands(s)
        start = len(tris)
        for ti, (a, b, c) in enumerate(s.triangles()):
            t = P[[a, b, c]]
            n = np.cross(t[1] - t[0], t[2] - t[0])
            ln = np.linalg.norm(n)
            n = n / ln if ln > 1e-9 else np.array([0, 0, 1.0])
            tris.append(t)
            uvs.append(UV[[a, b, c]])
            normals.append(n)
            part.append(comp[ti])
            isl_ids.append(isl[ti])
        tris_arr = np.asarray(tris[start:])
        nrm_arr = np.asarray(normals[start:])
        part_arr = np.asarray(part[start:])
        for pid in sorted(set(part_arr.tolist())):
            sel = part_arr == pid
            axis = bbox_axis(tris_arr[sel])
            nrm_arr[sel] = orient_outward(tris_arr[sel], nrm_arr[sel], axis)
        normals[start:] = list(nrm_arr)
    return (np.asarray(tris), np.asarray(uvs), np.asarray(normals),
            np.asarray(part), np.asarray(isl_ids))


def target_regions(part, isl, tris, normals):
    """Per-triangle region name for the pl0020 clothes mesh.

    The vest is one shell; front and back are separated by the shell's 3D
    mid-plane in x (the body's forward axis is +x, the same side as pl0000's
    paisley front).  Triangle normals are not used for the split: the exported
    clean meshes have mixed winding on the back panel.
    """
    vest = tris[part == 2]
    axis2 = bbox_axis(vest)
    out = []
    for ti in range(len(part)):
        c = part[ti]
        if c == 0 and isl[ti] not in FOOTWEAR_ISLANDS:
            out.append("trousers")
        elif c == 2:
            out.append("vest_front" if tris[ti].mean(0)[0] >= axis2[0]
                       else "vest_back")
        else:
            out.append("stock")
    return np.asarray(out), axis2


def rasterise_target(tris, uvs, size, mask):
    W = H = size
    pos, tri_idx, pix = [], [], []
    for ti in range(len(tris)):
        uv = uvs[ti]
        x0 = max(0, int(np.floor(uv[:, 0].min() * W)) - 1)
        x1 = min(W - 1, int(np.ceil(uv[:, 0].max() * W)) + 1)
        y0 = max(0, int(np.floor(uv[:, 1].min() * H)) - 1)
        y1 = min(H - 1, int(np.ceil(uv[:, 1].max() * H)) + 1)
        if x1 < x0 or y1 < y0:
            continue
        xs = np.arange(x0, x1 + 1)
        ys = np.arange(y0, y1 + 1)
        gx, gy = np.meshgrid((xs + 0.5) / W, (ys + 0.5) / H)
        a, b, c = uv
        v0 = b - a
        v1 = c - a
        den = v0[0] * v1[1] - v1[0] * v0[1]
        if abs(den) < 1e-12:
            continue
        w1 = ((gx - a[0]) * v1[1] - v1[0] * (gy - a[1])) / den
        w2 = (v0[0] * (gy - a[1]) - (gx - a[0]) * v0[1]) / den
        w0 = 1.0 - w1 - w2
        inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        if not inside.any():
            continue
        yy, xx = np.nonzero(inside)
        flat = ys[yy] * W + xs[xx]
        keep = mask.ravel()[flat]
        if not keep.any():
            continue
        yy, xx, flat = yy[keep], xx[keep], flat[keep]
        ww = np.stack([w0[yy, xx], w1[yy, xx], w2[yy, xx]], 1)
        pos.append(ww @ tris[ti])
        tri_idx.append(np.full(len(ww), ti))
        pix.append(flat)
    return (np.concatenate(pos), np.concatenate(tri_idx),
            np.concatenate(pix))


# ---------------------------------------------------------------------------
def closest_points(P, A_, B, C):
    ab = B - A_
    ac = C - A_
    ap = P - A_
    d1 = np.einsum("nc,nc->n", ab, ap)
    d2 = np.einsum("nc,nc->n", ac, ap)
    bp = P - B
    d3 = np.einsum("nc,nc->n", ab, bp)
    d4 = np.einsum("nc,nc->n", ac, bp)
    cp = P - C
    d5 = np.einsum("nc,nc->n", ab, cp)
    d6 = np.einsum("nc,nc->n", ac, cp)
    out = np.empty_like(P)
    v = np.zeros(len(P))
    w = np.zeros(len(P))
    done = np.zeros(len(P), bool)

    def setreg(reg, pt, vv, ww):
        out[reg] = pt
        v[reg] = vv
        w[reg] = ww
        done[reg] = True

    m = (~done) & (d1 <= 0) & (d2 <= 0)
    setreg(m, A_[m], 0, 0)
    m = (~done) & (d3 >= 0) & (d4 <= d3)
    setreg(m, B[m], 1, 0)
    m = (~done) & (d1 >= 0) & (d3 <= 0)
    den = d1 - d3
    ok = m & (np.abs(den) > 1e-12)
    if ok.any():
        t = (d1[ok] / den[ok])[:, None]
        setreg(ok, A_[ok] + ab[ok] * t, t[:, 0], np.zeros(ok.sum()))
    m = (~done) & (d6 >= 0) & (d5 <= d6)
    setreg(m, C[m], 0, 1)
    m = (~done) & (d2 >= 0) & (d6 <= 0)
    den = d2 - d6
    ok = m & (np.abs(den) > 1e-12)
    if ok.any():
        t = (d2[ok] / den[ok])[:, None]
        setreg(ok, A_[ok] + ac[ok] * t, np.zeros(ok.sum()), t[:, 0])
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    m = (~done) & (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    den = (d4 - d3) + (d5 - d6)
    ok = m & (np.abs(den) > 1e-12)
    if ok.any():
        t = ((d4[ok] - d3[ok]) / den[ok])[:, None]
        setreg(ok, B[ok] + (C[ok] - B[ok]) * t, 1 - t[:, 0], t[:, 0])
    rem = ~done
    if rem.any():
        den = va[rem] + vb[rem] + vc[rem]
        den = np.where(np.abs(den) < 1e-12, 1.0, den)
        vv = vb[rem] / den
        ww = vc[rem] / den
        out[rem] = A_[rem] + ab[rem] * vv[:, None] + ac[rem] * ww[:, None]
        v[rem] = vv
        w[rem] = ww
    return out, v, w


def project(P, N, tris, tri_sub, tri_isl, tri_n, allowed, min_dot,
            max_dist):
    """Nearest allowed source triangle per point."""
    lo = tris.reshape(-1, 3).min(0) - 1.0
    hi = tris.reshape(-1, 3).max(0) + 1.0
    cent = tris.mean(1)
    dims = np.maximum(1, np.ceil((hi - lo) / CELL).astype(int))
    cells = {}
    for ti, t in enumerate(tris):
        k0 = np.maximum(0, np.floor((t.min(0) - lo) / CELL).astype(int))
        k1 = np.minimum(dims - 1, np.floor((t.max(0) - lo) / CELL).astype(int))
        for z in range(k0[2], k1[2] + 1):
            for y in range(k0[1], k1[1] + 1):
                for x in range(k0[0], k1[0] + 1):
                    cells.setdefault((x, y, z), []).append(ti)
    best = np.full(len(P), np.inf)
    best_t = np.full(len(P), -1, int)
    best_v = np.zeros(len(P))
    best_w = np.zeros(len(P))
    for i, p in enumerate(P):
        k = np.floor((p - lo) / CELL).astype(int)
        idx = None
        q = vv = ww = None
        for r in range(0, 6):
            cand = []
            for z in range(k[2] - r, k[2] + r + 1):
                for y in range(k[1] - r, k[1] + r + 1):
                    for x in range(k[0] - r, k[0] + r + 1):
                        cand.extend(cells.get((x, y, z), []))
            if not cand:
                continue
            idx = np.asarray(sorted(set(cand)))
            keep = np.isin(tri_sub[idx], list(allowed))
            if min_dot > -1.0:
                keep &= np.einsum("c,nc->n", N[i], tri_n[idx]) >= min_dot
            if not keep.any():
                idx = None
                continue
            idx = idx[keep]
            if len(idx) > 12:
                dc = np.linalg.norm(cent[idx] - p, axis=1)
                idx = idx[np.argsort(dc)[:12]]
            q, vv, ww = closest_points(
                np.repeat(p[None, :], len(idx), 0),
                tris[idx, 0], tris[idx, 1], tris[idx, 2])
            d = np.linalg.norm(q - p, axis=1)
            if float(d.min()) <= r * CELL or r == 5:
                break
        if idx is None:
            continue
        d = np.linalg.norm(q - p, axis=1)
        j = int(np.argmin(d))
        if d[j] > max_dist.get(int(tri_sub[idx[j]]), 3.0):
            continue
        best[i] = d[j]
        best_t[i] = idx[j]
        best_v[i] = vv[j]
        best_w[i] = ww[j]
    return best, best_t, best_v, best_w


# ---------------------------------------------------------------------------
def bilinear(img, uv):
    H, W = img.shape[:2]
    x = (uv[:, 0] % 1.0) * W - 0.5
    y = (uv[:, 1] % 1.0) * H - 0.5
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = x - x0
    fy = y - y0
    x0 %= W
    y0 %= H
    x1 = (x0 + 1) % W
    y1 = (y0 + 1) % H
    c00 = img[y0, x0].astype(np.float64)
    c10 = img[y0, x1].astype(np.float64)
    c01 = img[y1, x0].astype(np.float64)
    c11 = img[y1, x1].astype(np.float64)
    return (c00 * (1 - fx)[:, None] * (1 - fy)[:, None] +
            c10 * fx[:, None] * (1 - fy)[:, None] +
            c01 * (1 - fx)[:, None] * fy[:, None] +
            c11 * fx[:, None] * fy[:, None])


def sample_island(img, isl_img, uv, island, window=4):
    """Nearest-texel sample; only from the triangle's own source UV island."""
    H, W = img.shape[:2]
    px = np.clip((uv[:, 0] % 1.0 * W).astype(int), 0, W - 1)
    py = np.clip((uv[:, 1] % 1.0 * H).astype(int), 0, H - 1)
    colour = np.zeros((len(uv), 3), np.float64)
    primary = isl_img[py, px] == island
    colour[primary] = img[py[primary], px[primary]]
    ok = primary.copy()
    for i in np.nonzero(~primary)[0]:
        x, y = int(px[i]), int(py[i])
        hit = None
        for r in range(1, window + 1):
            best = None
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < W and 0 <= yy < H and isl_img[yy, xx] == island[i]:
                        d2 = dx * dx + dy * dy
                        if best is None or d2 < best[0]:
                            best = (d2, xx, yy)
            if best is not None:
                hit = best
                break
        if hit is not None:
            colour[i] = img[hit[2], hit[1]]
            ok[i] = True
    return colour, ok


def source_island_image(src, source_tris, source_uvs, source_isl, size):
    """Rasterise the source UV island ids into a label image."""
    img = np.zeros((size, size), np.int32)
    from PIL import ImageDraw
    canvas = Image.new("I", (size * 2, size * 2), 0)
    draw = ImageDraw.Draw(canvas)
    for ti in range(len(source_tris)):
        uv = source_uvs[ti]
        us = A._unwrap(list(uv[:, 0]))
        vs = A._unwrap(list(uv[:, 1]))
        pts = [(us[0] * size, vs[0] * size), (us[1] * size, vs[1] * size),
               (us[2] * size, vs[2] * size)]
        draw.polygon(pts, fill=int(source_isl[ti]))
    arr = np.asarray(canvas)
    return np.maximum.reduce([
        arr[0:size, 0:size], arr[0:size, size:2 * size],
        arr[size:2 * size, 0:size], arr[size:2 * size, size:2 * size]])


def dilate(values, known, shape, island, steps):
    out = values.copy()
    known = known.copy()
    fill = np.zeros(shape, bool)
    for _ in range(steps):
        grow = ~known
        if not grow.any():
            break
        changed = False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                sk = np.roll(known, (dy, dx), axis=(0, 1))
                sv = np.roll(out, (dy, dx), axis=(0, 1))
                si = np.roll(island, (dy, dx), axis=(0, 1))
                ok = grow & sk & (si == island)
                if ok.any():
                    out[ok] = sv[ok]
                    known[ok] = True
                    fill[ok] = True
                    grow[ok] = False
                    changed = True
        if not changed:
            break
    return out, fill


# ---------------------------------------------------------------------------
def lab_stats(rgb, min_l=None):
    lab = srgb_to_lab(rgb)
    keep = np.ones(len(lab), bool) if min_l is None else lab[:, 0] >= min_l
    lk = lab[keep]
    return {"mean": [round(float(x), 4) for x in lk.mean(0)],
            "std": [round(float(x), 4) for x in lk.std(0)],
            "pixels": int(keep.sum()),
            "rgb_mean": [round(float(x), 2) for x in
                         np.asarray(rgb, np.float64)[keep].mean(0)]}


def colour_transfer(target_rgb, mask, src_stats, ratio_limit=None):
    """Reinhard Lab transfer of ``target`` to ``src_stats`` inside ``mask``."""
    out = np.asarray(target_rgb, np.float64).copy()
    lab = srgb_to_lab(out[mask])
    tgt = {"mean": lab.mean(0), "std": np.maximum(lab.std(0), 1e-6)}
    scale = np.asarray(src_stats["std"]) / tgt["std"]
    if ratio_limit:
        scale = np.clip(scale, 1.0 / ratio_limit, ratio_limit)
    lab2 = (lab - tgt["mean"]) * scale + np.asarray(src_stats["mean"])
    lab2[:, 0] = np.clip(lab2[:, 0], 0.0, 100.0)
    out[mask] = lab_to_srgb(lab2)
    return out, {"target_mean": [round(float(x), 4) for x in tgt["mean"]],
                 "target_std": [round(float(x), 4) for x in tgt["std"]],
                 "scale": [round(float(x), 4) for x in scale]}


# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["old", "fixed", "regions"],
                    default="regions")
    ap.add_argument("--source", default=str(DEFAULT_SOURCE))
    ap.add_argument("--source-size", type=int, default=SRC_SIZE)
    ap.add_argument("--export", default=str(DEFAULT_EXPORT))
    ap.add_argument("--out", default=str(DEFAULT_EXPORT / "clothes_bake"))
    ap.add_argument("--max-distance", type=float, default=3.0)
    ap.add_argument("--trousers-distance", type=float, default=30.0)
    ap.add_argument("--min-dot", type=float, default=0.4)
    ap.add_argument("--ratio-limit", type=float, default=3.0,
                    help="clamp on the per-channel Lab std ratio (regions mode)")
    ap.add_argument("--dilate", type=int, default=16)
    ap.add_argument("--diagnose-only", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # target
    tt, tuv, tn, tpart, tisl = target_table()
    mask, minfo = R.mask_for_rect(R.CLOTHES, (0, 0, SIZE, SIZE),
                                  R.SHEETS[R.CLOTHES]["categories"])
    print("target tris", len(tt), "mask texels", int(mask.sum()), flush=True)

    region = None
    region_img = np.zeros((SIZE, SIZE), np.int32)
    region_ids = {}
    if a.mode == "regions":
        region, axis2 = target_regions(tpart, tisl, tt, tn)
        print("body axis for the vest split", np.round(axis2, 3), flush=True)
        labels = list(region)
        part_img, region_ids = A.rasterise_labels(
            list(R.submeshes_for(TARGET_MAT, R.character_mesh("pl0020"))[0]
                 .triangles()),
            R.submeshes_for(TARGET_MAT, R.character_mesh("pl0020"))[0],
            labels, SIZE, SIZE)
        region_img = part_img
        id_for = {name: cid for cid, name in region_ids.items()}
        counts = {name: int((part_img == cid).sum())
                  for cid, name in region_ids.items()}
        print("region pixels", counts, flush=True)
        use_mask = np.isin(part_img, [cid for cid, name in region_ids.items()
                                      if name != "stock"])
    else:
        use_mask = mask

    # source
    st, suv, sn, ssub, sisl, sname = source_table(R.character_mesh("pl0000"),
                                                  mode=a.mode)
    print("source tris", len(st), "submeshes", sname, flush=True)
    isl_img = source_island_image(None, st, suv, sisl, a.source_size)
    src_img = load_img(a.source, a.source_size)
    target_img = load_img(Path(a.export) / "pl0020_clothes_c_ng.png", SIZE)

    baked = target_img.copy()
    report_regions = {}

    if a.mode == "regions":
        vest_id = id_for["vest_front"]
        # --- colour transfer: trousers and waistcoat back ------------------
        src_stats = {}
        # source statistics, measured on the pl0000 B7 art
        mantle = [s for s in R.character_mesh("pl0000")
                  if (s.name or "").lower() == "m_vest__nv"][0]
        pants = [s for s in R.character_mesh("pl0000")
                 if (s.name or "").lower() == "m_pants_leg__np"][0]
        src_rgb = load_img(a.source, a.source_size)
        S = src_rgb.shape[0]
        for label, sub, sign in (("trousers", pants, None),
                                 ("vest_back", mantle, -1)):
            tris_s = list(sub.triangles())
            V = np.asarray([v[:3] for v in sub.verts], np.float64)
            if sign is None:
                sel = tris_s
            else:
                cen = np.asarray([V[list(t)].mean(0) for t in tris_s])
                axis = cen.mean(0)
                sel = [t for t, c in zip(tris_s, cen)
                       if (c[0] - axis[0]) * sign > 0]
            cov = np.zeros((S, S), bool)
            canvas = Image.new("L", (S * 2, S * 2), 0)
            d = ImageDraw.Draw(canvas)
            for t in sel:
                us = A._unwrap([sub.verts[v][3] for v in t])
                vs = A._unwrap([sub.verts[v][4] for v in t])
                d.polygon([(us[0] * S, vs[0] * S), (us[1] * S, vs[1] * S),
                           (us[2] * S, vs[2] * S)], fill=255)
            arr = np.asarray(canvas)
            cov = np.maximum.reduce([arr[0:S, 0:S], arr[0:S, S:2 * S],
                                     arr[S:2 * S, 0:S], arr[S:2 * S, S:2 * S]]) > 0
            src_stats[label] = lab_stats(src_rgb[cov], min_l=12.0)
            src_stats[label]["triangles"] = len(sel)
            src_stats[label]["pixels_art"] = int(cov.sum())
        for label in ("trousers", "vest_back"):
            cid = id_for[label]
            m = region_img == cid
            baked, tr = colour_transfer(baked, m, src_stats[label],
                                        a.ratio_limit)
            report_regions[label] = {
                "pixels": int(m.sum()),
                "source": src_stats[label],
                "target": lab_stats(target_img[m]),
                "transfer": tr,
                "result": lab_stats(baked[m]),
                "method": "Lab colour transfer from pl0020 stock (ratio limit %.1f)"
                          % a.ratio_limit,
            }
        # --- waistcoat front: constrained projection ------------------------
        front_tris = np.nonzero(region == "vest_front")[0]
        fpos, ftti, fpix = rasterise_target(tt[front_tris],
                                            tuv[front_tris], SIZE,
                                            np.isin(region_img, [vest_id]))
        print("front target points", len(fpos), flush=True)
        allowed = {SOURCE_NAMES.index("m_vest__nv")}
        max_dist = {SOURCE_NAMES.index("m_vest__nv"): a.max_distance}
        d, ti, v, w = project(fpos, tn[front_tris][ftti], st, ssub, sisl, sn,
                              allowed, a.min_dot, max_dist)
        order = np.argsort(d, kind="stable")
        _, first = np.unique(fpix[order], return_index=True)
        keep = order[first]
        fpos, ftti, fpix = fpos[keep], ftti[keep], fpix[keep]
        d, ti, v, w = d[keep], ti[keep], v[keep], w[keep]
        hit = ti >= 0
        uv = np.zeros((len(ti), 2))
        uv[hit] = (suv[ti[hit], 0] * (1 - v[hit] - w[hit])[:, None] +
                   suv[ti[hit], 1] * v[hit, None] +
                   suv[ti[hit], 2] * w[hit, None])
        colour, same = sample_island(src_img, isl_img, uv, sisl[ti])
        accepted = hit & same
        ys, xs = np.divmod(fpix, SIZE)
        values = np.zeros((SIZE, SIZE, 3), np.float64)
        values[ys, xs] = colour
        seed = np.zeros((SIZE, SIZE), bool)
        seed[ys, xs] = accepted
        fill, fill_mask = dilate(values, seed, (SIZE, SIZE), region_img,
                                 a.dilate)
        direct = np.zeros((SIZE, SIZE), bool)
        direct[ys, xs] = accepted
        front_mask = region_img == vest_id
        baked[direct] = np.clip(np.rint(values[direct]), 0, 255).astype(np.uint8)
        use_fill = fill_mask & front_mask
        baked[use_fill] = np.clip(np.rint(fill[use_fill]), 0, 255).astype(np.uint8)
        report_regions["vest_front"] = {
            "pixels": int(front_mask.sum()),
            "target_points": int(len(fpos)),
            "accepted": int(accepted.sum()),
            "filled": int(use_fill.sum()),
            "kept_stock": int((front_mask & ~direct & ~use_fill).sum()),
            "mean_distance": round(float(d[hit].mean()), 3) if hit.any() else None,
            "max_distance": round(float(d[hit].max()), 3) if hit.any() else None,
            "source_submeshes": sorted({sname[ssub[t]] for t in ti[hit]}),
            "target": lab_stats(target_img[front_mask]),
            "result": lab_stats(np.clip(np.rint(baked[front_mask]), 0, 255)),
            "method": "constrained 3D projection, vest main island, dot %.2f"
                      % a.min_dot,
        }
        # region artefacts
        rgbmap = np.zeros((SIZE, SIZE, 3), np.uint8)
        for cid, name in region_ids.items():
            rgbmap[region_img == cid] = REGION_COLOURS.get(name, (90, 90, 90))
        Image.fromarray(rgbmap).save(out / "region_map.png")
        R.save_island(rgbmap, REGION_ORDER, out / "region_map_key.png",
                      palette=REGION_COLOURS)
        Image.fromarray((use_mask * 255).astype(np.uint8)).save(
            out / "region_mask.png")
        print("wrote region map and mask", flush=True)

        report = {
            "mode": a.mode, "source": str(Path(a.source).resolve()),
            "source_size": a.source_size, "size": [SIZE, SIZE],
            "min_dot": a.min_dot, "max_distance": a.max_distance,
            "ratio_limit": a.ratio_limit, "dilate": a.dilate,
            "mask_texels": int(use_mask.sum()),
            "region_pixels": {name: int((region_img == cid).sum())
                              for cid, name in region_ids.items()},
            "regions": report_regions,
            "output": str((out / "pl0020_clothes_c_ng_bake_v3.png").resolve()),
            "region_map": str((out / "region_map.png").resolve()),
            "region_mask": str((out / "region_mask.png").resolve()),
            "notes": {
                "vest_back_geometry": (
                    "the pl0020 waistcoat is two front panels (UV islands 6 and "
                    "11, buttonholes on the placket) joined by shoulder straps; "
                    "it has no back panel. The back view of a coat-hidden render "
                    "shows the inner face of those front panels, which shares "
                    "their UVs, so it cannot be olive without turning the front "
                    "olive too. vest_back is the back-facing shoulder strip, "
                    "colour-transferred to the pl0000 olive back panel."),
            },
        }
        (out / "diagnostics_regions.json").write_text(
            json.dumps(report, indent=1), encoding="utf-8")
        print(json.dumps({k: report[k] for k in
                          ("mask_texels", "region_pixels")}, indent=1),
              flush=True)
        if not a.diagnose_only:
            img8 = np.clip(np.rint(baked), 0, 255).astype(np.uint8)
            Image.fromarray(img8).save(out / "pl0020_clothes_c_ng_bake_v3.png")
            print("wrote", out / "pl0020_clothes_c_ng_bake_v3.png", flush=True)
        return 0

    # --- old / fixed: whole-mesh transfer ----------------------------------
    pos, tti, pix = rasterise_target(tt, tuv, SIZE, mask)
    print("target texels", len(pos), flush=True)
    normals = tn[tti]
    if a.mode == "old":
        allowed = set(range(len(sname)))
        allowed_for = lambda part: allowed
        min_dot = -1.0
        max_dist = {i: 1e9 for i in range(len(sname))}
    else:
        allowed_for = lambda part: (
            {SOURCE_NAMES.index("m_pants_leg__np")} if part == 0 else
            ({SOURCE_NAMES.index("m_vest__nv")} if part in (1, 2, 5, 6, 7, 8)
             else set()))
        min_dot = a.min_dot
        max_dist = {SOURCE_NAMES.index("m_pants_leg__np"): a.trousers_distance,
                    SOURCE_NAMES.index("m_vest__nv"): a.max_distance}

    dist = np.full(len(pos), np.inf)
    src_ti = np.full(len(pos), -1, int)
    vv = np.zeros(len(pos))
    ww = np.zeros(len(pos))
    for part in sorted(set(tpart[tti].tolist())):
        sel = np.nonzero(tpart[tti] == part)[0]
        if not len(sel):
            continue
        allowed = allowed_for(part)
        if not allowed:
            continue
        d, ti, v, w = project(pos[sel], normals[sel], st, ssub, sisl, sn,
                              allowed, min_dot, max_dist)
        dist[sel] = d
        src_ti[sel] = ti
        vv[sel] = v
        ww[sel] = w
    print("projected in %.1fs" % (time.time() - t0), flush=True)

    order = np.argsort(dist, kind="stable")
    _, first = np.unique(pix[order], return_index=True)
    keep = order[first]
    pos, tti, pix = pos[keep], tti[keep], pix[keep]
    dist, src_ti, vv, ww = dist[keep], src_ti[keep], vv[keep], ww[keep]
    part_of_pix = tpart[tti]

    hit = src_ti >= 0
    uv = np.zeros((len(src_ti), 2))
    uv[hit] = (suv[src_ti[hit], 0] * (1 - vv[hit] - ww[hit])[:, None] +
               suv[src_ti[hit], 1] * vv[hit, None] +
               suv[src_ti[hit], 2] * ww[hit, None])
    island_of_tri = sisl[src_ti]

    if a.mode == "old":
        colour = np.zeros((len(src_ti), 3), np.float64)
        colour[hit] = bilinear(src_img, uv[hit])
        accepted = hit & (dist <= a.max_distance)
    else:
        colour, same = sample_island(src_img, isl_img, uv, island_of_tri)
        accepted = hit & same
    print("matched %d of %d" % (int(accepted.sum()), len(accepted)), flush=True)

    ys, xs = np.divmod(pix, SIZE)
    values = np.zeros((SIZE, SIZE, 3), np.float64)
    known = np.zeros((SIZE, SIZE), bool)
    values[ys, xs] = colour
    known[ys, xs] = accepted
    island_img = np.zeros((SIZE, SIZE), np.int32)
    for s in R.submeshes_for(TARGET_MAT, R.character_mesh("pl0020")):
        tris = list(s.triangles())
        _t, comp, _st = A.components_3d(s)
        part, _ids = A.rasterise_labels(tris, s,
                                       ["p%d" % c for c in comp], SIZE, SIZE)
        island_img = np.maximum(island_img, part)
    seed = np.zeros((SIZE, SIZE), bool)
    seed[ys, xs] = accepted
    filled, fill_mask = dilate(values, seed, (SIZE, SIZE), island_img, a.dilate)
    direct = np.zeros((SIZE, SIZE), bool)
    direct[ys, xs] = accepted
    baked[direct] = np.clip(np.rint(values[direct]), 0, 255).astype(np.uint8)
    use_fill = fill_mask & mask
    baked[use_fill] = np.clip(np.rint(filled[use_fill]), 0, 255).astype(np.uint8)

    # diagnostics
    sub_map = np.zeros((SIZE, SIZE, 3), np.uint8)
    for i, name in enumerate(sname):
        sel_i = (src_ti >= 0) & (ssub[np.maximum(src_ti, 0)] == i)
        sub_map[ys[sel_i], xs[sel_i]] = SOURCE_COLOURS.get(name, (128, 128, 128))
    Image.fromarray(sub_map).save(out / ("diag_%s_source_submesh.png" % a.mode))

    rng = np.random.default_rng(7)
    colours = {i: tuple(int(x) for x in rng.integers(60, 255, 3))
               for i in sorted(set(sisl.tolist()))}
    isl_map = np.zeros((SIZE, SIZE, 3), np.uint8)
    for isl in colours:
        sel_i = (src_ti >= 0) & (island_of_tri == isl)
        isl_map[ys[sel_i], xs[sel_i]] = colours[isl]
    Image.fromarray(isl_map).save(out / ("diag_%s_source_island.png" % a.mode))
    legend = {}
    for isl in sorted(set(sisl.tolist())):
        sub_ids = sorted(set(ssub[sisl == isl].tolist()))
        legend[int(isl)] = {
            "colour": list(colours[isl]),
            "submeshes": [sname[i] for i in sub_ids],
            "tris": int((sisl == isl).sum()),
        }

    lum = baked.max(axis=2)
    black = (lum < 16) & mask
    black_map = np.zeros((SIZE, SIZE, 3), np.uint8)
    unproj = black & ~direct & ~fill_mask
    fillb = black & fill_mask
    projb = black & direct
    black_map[unproj] = (220, 40, 40)
    black_map[fillb] = (240, 200, 40)
    black_map[projb] = (40, 120, 240)
    Image.fromarray(black_map).save(out / ("diag_%s_black.png" % a.mode))

    per_part = {}
    for part in sorted(set(part_of_pix.tolist())):
        sel = part_of_pix == part
        d = dist[sel]
        ok = np.isfinite(d)
        per_part["part_%d" % part] = {
            "texels": int(((island_img == part + 1) & mask).sum()),
            "projected": int(ok.sum()),
            "accepted": int(accepted[sel].sum()),
            "mean_distance": round(float(d[ok].mean()), 3) if ok.any() else None,
            "max_distance": round(float(d[ok].max()), 3) if ok.any() else None,
            "source_submeshes": sorted({sname[ssub[t]] for t in src_ti[sel & hit]}),
        }
    report = {
        "mode": a.mode, "source": str(Path(a.source).resolve()),
        "source_size": a.source_size, "size": [SIZE, SIZE],
        "min_dot": a.min_dot if a.mode == "fixed" else None,
        "max_distance": a.max_distance, "trousers_distance": a.trousers_distance,
        "dilate": a.dilate, "texels": int(mask.sum()), "projected": int(hit.sum()),
        "accepted": int(accepted.sum()), "filled": int(use_fill.sum()),
        "kept_stock": int((mask & ~direct & ~use_fill).sum()),
        "black_in_mask": int(black.sum()),
        "black_projected": int(projb.sum()), "black_filled": int(fillb.sum()),
        "black_unprojected": int(unproj.sum()),
        "parts": per_part, "source_islands": legend,
        "output": str((out / ("pl0020_clothes_c_ng_bake%s.png" % (
            "" if a.mode == "old" else "_v2"))).resolve()),
    }
    (out / ("diagnostics_%s.json" % a.mode)).write_text(
        json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in
                      ("mode", "projected", "accepted", "filled", "kept_stock",
                       "black_in_mask", "black_projected", "black_filled",
                       "black_unprojected")}, indent=1), flush=True)
    if not a.diagnose_only:
        name = ("pl0020_clothes_c_ng_bake.png" if a.mode == "old"
                else "pl0020_clothes_c_ng_bake_v2.png")
        Image.fromarray(baked).save(out / name)
        print("wrote", out / name, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
