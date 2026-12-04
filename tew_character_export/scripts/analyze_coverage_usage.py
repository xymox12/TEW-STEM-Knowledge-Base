#!/usr/bin/env python3
"""analyze_coverage_usage.py -- decide which materials really need the coverage cut-out.

`decode_vt_coverage.py` decodes the decl's `covermap` (VT slot 0 alpha) for every
material that declares one.  Most of those atlases are mostly background: the
geometry's UV islands sit on the opaque part, so using alpha would be harmless
but would still change the export.  This step samples the coverage mask at the
actual triangles of the meshes being exported and writes
`textures/coverage_usage.json`; `prepare_export_textures.py` only applies the
cut-out when a triangle really samples a transparent texel.

A triangle is a "card face" when any of its vertices, edge midpoints or centroid
falls below the 0.5 cut-off.  This catches the Sadist's shoelace card (its
vertices sit on the lace drawing, the middle of the card on the background)
without touching cloth whose UVs never leave the opaque island.

Usage:
    python analyze_coverage_usage.py --character em1100
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
config.add_map_scripts_to_path()
import md6mesh_parse  # noqa: E402

CUTOFF = 128
BARY = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (.5, .5, 0), (0, .5, .5),
        (.5, 0, .5), (1 / 3., 1 / 3., 1 / 3.)]


def safe(name):
    return name.replace("\\", "/").strip("/").replace("/", "__")


def sample_triangles(uv, tris, alpha):
    h, w = alpha.shape
    hits = 0
    for t in tris:
        bad = False
        for w0, w1, w2 in BARY:
            u = w0 * uv[t[0], 0] + w1 * uv[t[1], 0] + w2 * uv[t[2], 0]
            v = w0 * uv[t[0], 1] + w1 * uv[t[1], 1] + w2 * uv[t[2], 1]
            px = int((u % 1) * w) % w
            py = int((v % 1) * h) % h
            if alpha[py, px] < CUTOFF:
                bad = True
                break
        if bad:
            hits += 1
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", required=True)
    a = ap.parse_args(argv)
    cid = a.character.lower()
    tex = config.WORK / cid / "textures"
    table = json.loads((tex / "material_table.json").read_text(encoding="utf-8"))
    root = config.WORK / cid / "extract"
    if not root.is_dir():
        print("no extract folder:", root)
        return 1
    masks = {}
    for name, rec in table.items():
        if not rec.get("coverage"):
            continue
        p = tex / "coverage" / (safe(name) + "_a.png")
        if p.is_file():
            masks[name] = np.asarray(Image.open(p).convert("L"))
    out = {name: {"use_coverage": False, "card_tris": 0, "total_tris": 0,
                  "meshes": []} for name in masks}
    for path in sorted(root.rglob("*.md6mesh")):
        try:
            _h, subs = md6mesh_parse.parse(str(path))
        except Exception as exc:
            print("WARN: %s: %s" % (path.name, exc))
            continue
        for s in subs:
            name = (s.material or "").lower()
            if name not in masks or not s.verts:
                continue
            uv = np.asarray([v[3:5] for v in s.verts], dtype=np.float64)
            tris = np.asarray(list(s.triangles()), dtype=np.int64)
            if len(tris) == 0:
                continue
            hits = sample_triangles(uv, tris, masks[name])
            row = out[name]
            row["total_tris"] += len(tris)
            row["card_tris"] += hits
            row["meshes"].append({"mesh": path.stem, "submesh": s.name,
                                  "triangles": int(len(tris)),
                                  "card_tris": int(hits)})
            if hits:
                row["use_coverage"] = True
    for name, row in out.items():
        row["meshes"] = [m for m in row["meshes"] if m["card_tris"]]
        row["cut_frac"] = round(row["card_tris"] / max(row["total_tris"], 1), 4)
    (tex / "coverage_usage.json").write_text(json.dumps(out, indent=1),
                                             encoding="utf-8")
    used = [n for n, r in out.items() if r["use_coverage"]]
    print("[coverage usage] %s: %d mask(s), %d used by card faces"
          % (cid, len(out), len(used)))
    for name in used:
        r = out[name]
        print("  %-46s %d/%d triangles sample transparency"
              % (name.rsplit("/", 1)[-1], r["card_tris"], r["total_tris"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
