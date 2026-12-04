#!/usr/bin/env python3
"""render_meshes.py -- orthographic previews of `.md6mesh` meshes (PIL painter's algorithm).

Renders 4 azimuths around the model (game Z-up) and writes a labelled sheet.
Filters let one file be split by submesh/material without writing intermediate
meshes:

    --exclude-material damage        drop submeshes whose material contains "damage"
    --exclude-submesh damage         drop submeshes whose name contains "damage"
    --keep-submesh a,b,c             keep only these exact submesh names
    --attach other.md6mesh           merge another mesh (e.g. the head prop)
    --group-by-material              one row per material group instead of per file
    --views 90,135,270               which azimuths to render

Usage:
    python render_meshes.py --id pl0000 --out renders/pl0000.png
    python render_meshes.py --id pl0000 --exclude-material damage --size 480 --out renders/pl0000_default.png
    python render_meshes.py --id pl0000 --group-by-material --views 90,135 --out renders/pl0000_groups.png
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6mesh_parse  # noqa: E402
import character_table  # noqa: E402
import pkgscan  # noqa: E402

TILE = 360
PAD = 26


def sub_color(i):
    h = (i * 0.37) % 1.0
    r = 0.55 + 0.35 * math.cos(2 * math.pi * (h + 0.0))
    g = 0.55 + 0.35 * math.cos(2 * math.pi * (h + 0.33))
    b = 0.55 + 0.35 * math.cos(2 * math.pi * (h + 0.66))
    return int(r * 255), int(g * 255), int(b * 255)


def submesh_tris(s, color):
    """(p0, p1, p2, normal, colour) for one submesh; stored winding is clockwise."""
    out = []
    if not s.verts:
        return out
    P = np.asarray([v[:3] for v in s.verts], dtype=np.float64)
    T = np.asarray(list(s.triangles()), dtype=np.int64)
    if len(T) == 0:
        return out
    T = T[:, [0, 2, 1]]
    N = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    ln = np.linalg.norm(N, axis=1)
    ln[ln < 1e-9] = 1.0
    N /= ln[:, None]
    for t, n in zip(T, N):
        out.append((P[t[0]], P[t[1]], P[t[2]], n, color))
    return out


def collect(paths, exclude_material=(), exclude_submesh=(), keep=None, color0=0,
            only_contains=None):
    """Returns (all triangles, ordered material -> triangles, material -> tri count)."""
    tris, groups, counts = [], {}, {}
    ci = color0
    for pi, path in enumerate(paths):
        h, subs = md6mesh_parse.parse(path)
        for s in subs:
            name, mat = s.name.lower(), s.material.lower()
            if only_contains and not any(x in name for x in only_contains):
                continue
            if any(x in mat for x in exclude_material):
                continue
            if any(x in name for x in exclude_submesh):
                continue
            if keep is not None and pi == 0 and name not in keep:
                continue
            t = submesh_tris(s, sub_color(ci))
            ci += 1
            tris.extend(t)
            groups.setdefault(s.material, []).extend(t)
            counts[s.material] = counts.get(s.material, 0) + len(t)
    return tris, groups, counts


def filter_z(tris, zmin=None, zmax=None):
    if zmin is None and zmax is None:
        return tris
    out = []
    for t in tris:
        z = (t[0][2] + t[1][2] + t[2][2]) / 3.0
        if zmin is not None and z < zmin:
            continue
        if zmax is not None and z > zmax:
            continue
        out.append(t)
    return out


def render(tris, size=TILE, azim_deg=0.0, elev_deg=8.0):
    a = math.radians(azim_deg)
    e = math.radians(elev_deg)
    vd = np.array([math.cos(e) * math.sin(a), -math.cos(e) * math.cos(a), -math.sin(e)])
    right = np.array([math.cos(a), math.sin(a), 0.0])
    up = np.cross(vd, right)
    pts = np.array([[t[0], t[1], t[2]] for t in tris])
    allp = pts.reshape(-1, 3)
    sx, sy = allp @ right, allp @ up
    x0, x1, y0, y1 = sx.min(), sx.max(), sy.min(), sy.max()
    scale = (size - 2 * PAD) / max(x1 - x0, y1 - y0, 1e-6)

    def proj(p):
        return ((p @ right - x0) * scale + PAD, size - ((p @ up - y0) * scale + PAD))

    depth = np.array([p.mean(axis=0) @ vd for p in pts])
    order = np.argsort(depth)
    img = Image.new("RGBA", (size, size), (24, 26, 30, 255))
    dr = ImageDraw.Draw(img)
    light = -vd
    for i in order:
        p0, p1, p2, n, col = tris[i]
        lam = max(0.0, float(n @ light))
        c = tuple(int(min(255, ch * (0.30 + 0.75 * lam))) for ch in col)
        dr.polygon([proj(p0), proj(p1), proj(p2)], fill=c)
    return img


def label_row(imgs, text, size=TILE):
    out = Image.new("RGBA", (size * len(imgs), size + 26), (16, 17, 20, 255))
    for i, im in enumerate(imgs):
        out.paste(im, (i * size, 26))
    ImageDraw.Draw(out).text((6, 7), text, fill=(235, 235, 235))
    return out


def build_sheet(rows, size, out_path):
    tiles = []
    for text, tris in rows:
        if not tris:
            continue
        tiles.append(label_row([render(tris, size, az, 8.0) for az in (90, 135, 270)], text, size))
    if not tiles:
        print("nothing to render")
        return False
    W = max(t.width for t in tiles)
    H = sum(t.height for t in tiles)
    sheet = Image.new("RGBA", (W, H), (16, 17, 20, 255))
    y = 0
    for t in tiles:
        sheet.paste(t, (0, y))
        y += t.height
    sheet.save(out_path)
    print("wrote", out_path, sheet.size)
    return True


def build_custom_views(views, rows, size, out_path):
    tiles = []
    for text, tris in rows:
        if not tris:
            continue
        tiles.append(label_row([render(tris, size, az, 8.0) for az in views], text, size))
    if not tiles:
        return False
    W = max(t.width for t in tiles)
    H = sum(t.height for t in tiles)
    sheet = Image.new("RGBA", (W, H), (16, 17, 20, 255))
    y = 0
    for t in tiles:
        sheet.paste(t, (0, y))
        y += t.height
    sheet.save(out_path)
    print("wrote", out_path, sheet.size)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", action="append", default=[], help="character id (repeatable)")
    ap.add_argument("--character", default=None,
                    help="render this character's default or named assembly")
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--all", action="store_true", help="every mesh in the report")
    ap.add_argument("--package", default="losing_grip_on_ourselves")
    ap.add_argument("--attach", action="append", default=[], help="extra .md6mesh to merge")
    ap.add_argument("--exclude-material", action="append", default=[])
    ap.add_argument("--exclude-submesh", action="append", default=[])
    ap.add_argument("--keep-submesh", default=None,
                    help="comma separated exact submesh names (overrides exclusions)")
    ap.add_argument("--only-submesh-contains", action="append", default=[],
                    help="keep only submeshes whose name contains this text (repeatable)")
    ap.add_argument("--group-by-material", action="store_true")
    ap.add_argument("--zmin", type=float, default=None, help="drop triangles below this game Z")
    ap.add_argument("--zmax", type=float, default=None, help="drop triangles above this game Z")
    ap.add_argument("--views", default=None,
                    help="comma separated azimuths for a custom sheet (default 0,90,180,270)")
    ap.add_argument("--out", default="renders/mesh_sheet.png")
    ap.add_argument("--size", type=int, default=TILE)
    a = ap.parse_args(argv)

    keep = None
    if a.keep_submesh:
        keep = {s.strip().lower() for s in a.keep_submesh.split(",") if s.strip()}
    ex_mat = [s.lower() for s in a.exclude_material]
    ex_sub = [s.lower() for s in a.exclude_submesh]
    only = [s.lower() for s in a.only_submesh_contains] or None

    views = [float(x) for x in a.views.split(",")] if a.views else None
    char_mode = a.character is not None
    if char_mode:
        cid = a.character.lower()
        table = character_table.load()
        entry = character_table.get(table, cid)
        if a.assembly:
            recs = character_table.assembly_meshes(table, cid, a.assembly)
        else:
            recs = character_table.source_meshes(table, cid, "default")
        if a.attachments:
            scan = pkgscan.scan(verbose=False)
            for att in entry["attachments"]:
                rec = scan["meshes"].get(att["mesh"])
                if rec:
                    recs.append((rec["id"], rec))
        rows = []
        extract = []
        for rid, rec in recs:
            r = dict(rec)
            owner = table["characters"].get(rid)
            if owner:
                r.setdefault("prefix", owner["prefix"])
                r.setdefault("id", owner["id"])
            extract.append(r)
        root = config.WORK / cid / "extract"
        pkgscan.extract_meshes(extract, root, verbose=False)
        for r in extract:
            p = pkgscan.mesh_file(root, r)
            rows.append({"id": r["id"], "file": str(p), "path": str(p),
                         "bbox": [[0, 0, 0], [0, 0, 0]]})
        if a.out is None:
            out_path = (config.WORK / cid / "assemblies" / a.assembly / "renders" /
                        (a.assembly + ".png")) if a.assembly else (
                config.WORK / cid / "renders" / "mesh_sheet.png")
        else:
            out_path = config.WORK / a.out if not os.path.isabs(a.out) else a.out
    else:
        report = json.load(open(config.WORK / "mesh" / "report.json", encoding="utf-8"))
        rows = [r for r in report if "error" not in r and r["package"] == a.package]
        if a.id:
            ids = {i.lower() for i in a.id}
            rows = [r for r in rows if r["id"].lower() in ids]
        rows.sort(key=lambda r: (r["id"], r["file"]))
        out_path = config.WORK / a.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def row_paths(r):
        if r.get("path"):
            return [r["path"]]
        return [str(config.EXTRACT / r["package"] / r["file"])]

    if a.group_by_material:
        # one row per material group, over all selected files merged
        paths = [p for r in rows for p in row_paths(r)]
        paths += [str(x) for x in a.attach]
        tris, groups, counts = collect(paths, ex_mat, ex_sub, keep, only_contains=only)
        for m in list(groups): groups[m] = filter_z(groups[m], a.zmin, a.zmax)
        items = sorted(groups.items(), key=lambda kv: -counts[kv[0]])
        sheet_rows = [("%s  tris=%d" % (m.split("/")[-1], counts[m]), t)
                      for m, t in items]
        ok = (build_custom_views(views, sheet_rows, a.size, out_path)
              if views else build_sheet(sheet_rows, a.size, out_path))
        return 0 if ok else 1

    sheet_rows = []
    for r in rows:
        paths = row_paths(r) + [str(x) for x in a.attach]
        tris, _g, _c = collect(paths, ex_mat, ex_sub, keep, only_contains=only)
        tris = filter_z(tris, a.zmin, a.zmax)
        if not r.get("path"):
            b = r["bbox"]
            dims = (b[1][0] - b[0][0], b[1][1] - b[0][1], b[1][2] - b[0][2])
        else:
            P = np.array([[t[0], t[1], t[2]] for t in tris]).reshape(-1, 3)
            dims = tuple(P.max(0) - P.min(0)) if len(P) else (0, 0, 0)
        tags = []
        if ex_mat:
            tags.append("no material containing " + ",".join(ex_mat))
        if ex_sub:
            tags.append("no submesh containing " + ",".join(ex_sub))
        if a.attach:
            tags.append("+ %s" % ", ".join(os.path.basename(x) for x in a.attach))
        text = "%s %s  tris=%d bbox %.0fx%.0fx%.0f  %s" % (
            r["id"], os.path.basename(r["file"]), sum(1 for _ in tris),
            dims[0], dims[1], dims[2], " ".join(tags))
        sheet_rows.append((text, tris))
        print("rendered", r["id"], r["file"])
    ok = (build_custom_views(views, sheet_rows, a.size, out_path)
          if views else build_sheet(sheet_rows, a.size, out_path))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
