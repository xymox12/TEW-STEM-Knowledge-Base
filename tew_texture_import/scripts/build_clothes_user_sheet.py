#!/usr/bin/env python3
"""Build the pl0020 clothes sheet from the user's painted art.

The user's 1254^2 RGB sheet is upscaled to 1920 (Lanczos), composited over the
stock pl0020 clothes sheet inside the pl0020 clothes mask, and the painted art is
dilated a few texels past the island edges (into unused sheet only).  Near-black
art inside the mask keeps the stock sheet.

Also reports, per UV island, how much of the island the painted art covers, how
much falls on near-black, and how much samples a component whose majority lies
on a different island (a neighbouring painted piece).

Nothing here writes a game file.

Usage:
    python scripts\\build_clothes_user_sheet.py
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import raincoat as R  # noqa: E402
import acc_sheets as A  # noqa: E402

SIZE = 1920
DEFAULT_ART = config.WORK / "raincoat" / "user_art" / "pl0020_clothes_user_2026-11-20.png"
DEFAULT_EXPORT = config.WORK / "raincoat" / "export"
DEFAULT_OUT = DEFAULT_EXPORT / "clothes_user"
BLACK_MAX = 16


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


def rasterise_islands(sub, size):
    """Island-id image (0 = none) and per-island triangle/UV stats."""
    tris = list(sub.triangles())
    isl = uv_islands(sub)
    n = max(isl)
    canvas = Image.new("I", (size * 2, size * 2), 0)
    draw = ImageDraw.Draw(canvas)
    V = sub.verts
    for ti, (a, b, c) in enumerate(tris):
        us = A._unwrap([V[a][3], V[b][3], V[c][3]])
        vs = A._unwrap([V[a][4], V[b][4], V[c][4]])
        draw.polygon([(us[0] * size, vs[0] * size), (us[1] * size, vs[1] * size),
                      (us[2] * size, vs[2] * size)], fill=int(isl[ti]))
    arr = np.asarray(canvas)
    lab = np.maximum.reduce([arr[0:size, 0:size], arr[0:size, size:2 * size],
                             arr[size:2 * size, 0:size],
                             arr[size:2 * size, size:2 * size]])
    stats = {}
    for i in range(1, n + 1):
        tsel = [ti for ti in range(len(tris)) if isl[ti] == i]
        UV = np.concatenate([[V[v][3], V[v][4]] for ti in tsel for v in tris[ti]])
        uv = UV.reshape(-1, 2)
        stats[i] = {"tris": len(tsel), "uv": [float(uv[:, 0].min()),
                                             float(uv[:, 1].min()),
                                             float(uv[:, 0].max()),
                                             float(uv[:, 1].max())]}
    return lab, stats


def label_runs(mask):
    """4-connected component id per True pixel, via horizontal runs."""
    h, w = mask.shape
    runs = []            # (y, x0, x1, id)
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    prev = []
    for y in range(h):
        row = mask[y]
        if not row.any():
            prev = []
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        starts = np.nonzero(d == 1)[0]
        ends = np.nonzero(d == -1)[0]
        cur = []
        for x0, x1 in zip(starts, ends):
            rid = len(parent)
            parent.append(rid)
            runs.append((y, int(x0), int(x1), rid))
            for py, px0, px1, pid in prev:
                if x0 < px1 and px0 < x1:
                    union(rid, pid)
            cur.append((y, int(x0), int(x1), rid))
        prev = cur
    out = np.zeros((h, w), np.int32)
    roots = {}
    for y, x0, x1, rid in runs:
        r = find(rid)
        if r not in roots:
            roots[r] = len(roots) + 1
        out[y, x0:x1] = roots[r]
    return out, len(roots)


def build(art_path, out_dir, black_max=BLACK_MAX, dilate=8):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    art = Image.open(art_path).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    art = np.asarray(art)
    stock = np.asarray(Image.open(DEFAULT_EXPORT / "pl0020_clothes_c_ng.png")
                       .convert("RGB"))
    subs = R.submeshes_for(R.CLOTHES, R.character_mesh("pl0020"))
    mask, minfo = R.mask_for_rect(R.CLOTHES, (0, 0, SIZE, SIZE),
                                  R.SHEETS[R.CLOTHES]["categories"])
    lab, istats = rasterise_islands(subs[0], SIZE)
    black = (art.max(2) < black_max) & mask
    applied = mask & ~black
    composite = stock.copy()
    composite[applied] = art[applied]

    # dilate the applied art past island edges, into unused sheet only
    known = applied.copy()
    out_img = composite.copy()
    band = np.zeros((SIZE, SIZE), bool)
    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1),
            (-1, -1), (-1, 1), (1, -1), (1, 1)]
    for _ in range(dilate):
        grow = (~known) & (lab == 0)
        if not grow.any():
            break
        for dy, dx in dirs:
            sk = np.roll(known, (dy, dx), axis=(0, 1))
            sc = np.roll(out_img, (dy, dx), axis=(0, 1))
            m = grow & sk
            if m.any():
                out_img[m] = sc[m]
                known[m] = True
                band[m] = True
                grow[m] = False

    edit_mask = known  # applied art + dilation band

    # painted components on the applied art
    comp, ncomp = label_runs(applied)
    comp_sizes = np.zeros(ncomp + 1, np.int64)
    comp_islands = [defaultdict(int) for _ in range(ncomp + 1)]
    comp_bbox = [None] * (ncomp + 1)
    ys, xs = np.nonzero(applied)
    cids = comp[ys, xs]
    for c, y, x in zip(cids, ys, xs):
        comp_sizes[c] += 1
        isl = int(lab[y, x])
        if isl:
            comp_islands[c][isl] += 1
        if comp_bbox[c] is None:
            comp_bbox[c] = [int(x), int(y), int(x), int(y)]
        else:
            b = comp_bbox[c]
            b[0], b[1] = min(b[0], int(x)), min(b[1], int(y))
            b[2], b[3] = max(b[2], int(x)), max(b[3], int(y))
    dominant = [max(ci.items(), key=lambda kv: kv[1])[0] if ci else 0
                for ci in comp_islands]
    comp_island_count = [dict(ci) for ci in comp_islands]

    # per-island report
    rows = {}
    for i in sorted(istats):
        sel = lab == i
        n = int(sel.sum())
        if not n:
            continue
        art_px = int((sel & applied).sum())
        black_px = int((sel & black).sum())
        stock_px = n - art_px
        foreign = 0
        if art_px:
            yy, xx = np.nonzero(sel & applied)
            cc = comp[yy, xx]
            foreign = int(sum(1 for c in cc if dominant[c] != i))
        rows[i] = {"island": i, "tris": istats[i]["tris"], "uv": istats[i]["uv"],
                   "texels": n, "art": art_px, "black": black_px,
                   "stock": stock_px,
                   "foreign_piece": foreign,
                   "art_fraction": round(art_px / n, 4),
                   "black_fraction": round(black_px / n, 4)}
    total = {"texels": int(mask.sum()), "art_pixels": int(applied.sum()),
             "black": int(black.sum()), "stock": int((mask & ~applied).sum()),
             "edit_mask": int(edit_mask.sum()), "dilate_band": int(band.sum()),
             "pieces": ncomp, "dilate": dilate, "black_max": black_max,
             "art_file": str(Path(art_path).resolve())}

    Image.fromarray(composite).save(out / "pl0020_clothes_user_composite.png")
    Image.fromarray(art).save(out / "pl0020_clothes_user_upscaled.png")
    Image.fromarray((edit_mask * 255).astype(np.uint8)).save(out / "user_mask.png")
    # diagnostics
    bmap = stock.copy()
    bmap[black] = (220, 40, 40)
    bmap[band] = (40, 160, 240)
    Image.fromarray(bmap).save(out / "black_and_dilate_map.png")
    rng = np.random.default_rng(3)
    cols = rng.integers(40, 255, (ncomp + 1, 3)).astype(np.uint8)
    pmap = np.zeros((SIZE, SIZE, 3), np.uint8)
    pmap[applied] = cols[comp[applied]]
    Image.fromarray(pmap).save(out / "painted_pieces.png")
    (out / "island_coverage.json").write_text(json.dumps(
        {"total": total, "islands": rows}, indent=1), encoding="utf-8")
    # markdown table
    lines = ["| island | tris | texels | art | black | stock | foreign | art % | black % |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for i in sorted(rows):
        r = rows[i]
        lines.append("| %d | %d | %d | %d | %d | %d | %d | %.2f | %.2f |" % (
            i, r["tris"], r["texels"], r["art"], r["black"], r["stock"],
            r["foreign_piece"], 100 * r["art_fraction"],
            100 * r["black_fraction"]))
    (out / "island_coverage.md").write_text("\n".join(lines) + "\n",
                                            encoding="utf-8")
    # per-island colour map with legend
    irgb = np.zeros((SIZE, SIZE, 3), np.uint8)
    rng2 = np.random.default_rng(9)
    icol = {i: tuple(int(x) for x in rng2.integers(50, 255, 3))
            for i in sorted(rows)}
    for i in sorted(rows):
        irgb[lab == i] = icol[i]
    key = Image.new("RGB", (SIZE, SIZE + 26 * ((len(rows) + 5) // 6)), (0, 0, 0))
    key.paste(Image.fromarray(irgb), (0, 0))
    d = ImageDraw.Draw(key)
    x, y = 8, SIZE + 4
    for i in sorted(rows):
        d.rectangle([x, y, x + 14, y + 14], fill=icol[i])
        d.text((x + 18, y + 1), "%d" % i, fill=(235, 235, 235))
        x += 150
        if x > SIZE - 150:
            x, y = 8, y + 26
    key.save(out / "island_key.png")
    print(json.dumps(total, indent=1))
    print("\n".join(lines))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--art", default=str(DEFAULT_ART))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--black-max", type=int, default=BLACK_MAX)
    ap.add_argument("--dilate", type=int, default=8)
    a = ap.parse_args(argv)
    return build(a.art, a.out, a.black_max, a.dilate)


if __name__ == "__main__":
    raise SystemExit(main())
