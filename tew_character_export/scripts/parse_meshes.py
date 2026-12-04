#!/usr/bin/env python3
"""parse_meshes.py -- parse every extracted .md6mesh and write a mesh report.

Reads the files written by extract_character_meshes.py (work folder) and uses
the map pipeline's md6mesh_parse.py unchanged.  Writes `mesh/report.json` with,
per file: package, joint count/names, overall bind-pose bbox, and one entry per
submesh (name, material, vertex/triangle counts, bbox).

Usage:
    python parse_meshes.py                 # all extracted meshes
    python parse_meshes.py --package losing_grip_on_ourselves --id pl0000
"""
import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6mesh_parse  # noqa: E402


def bbox_of(subs):
    lo = [1e30] * 3
    hi = [-1e30] * 3
    for s in subs:
        for v in s.verts:
            for i in range(3):
                lo[i] = min(lo[i], v[i])
                hi[i] = max(hi[i], v[i])
    return lo, hi


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", default=None)
    ap.add_argument("--id", default=None)
    ap.add_argument("--out", default="mesh/report.json")
    a = ap.parse_args(argv)

    root = config.EXTRACT
    rows = []
    for pkg in sorted(os.listdir(root)):
        pdir = root / pkg
        if not pdir.is_dir():
            continue
        if a.package and pkg != a.package:
            continue
        for dirpath, _dirs, files in os.walk(pdir):
            for fn in sorted(files):
                if not fn.lower().endswith(".md6mesh"):
                    continue
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, pdir).replace(os.sep, "/")
                parts = rel.split("/")
                cid = parts[2] if len(parts) > 2 and parts[0] == "characters" else "?"
                if a.id and cid.lower() != a.id.lower():
                    continue
                try:
                    h, subs = md6mesh_parse.parse(path)
                except Exception as exc:  # report, do not stop
                    rows.append({"package": pkg, "id": cid, "file": rel,
                                 "error": "%s: %s" % (type(exc).__name__, exc)})
                    continue
                lo, hi = bbox_of(subs)
                rows.append({
                    "package": pkg,
                    "id": cid,
                    "file": rel,
                    "bytes": os.path.getsize(path),
                    "joints": len(h["joint_names"]),
                    "joint_names": h["joint_names"],
                    "mesh_bbox": list(h["mesh_bbox"]),
                    "bbox": [lo, hi],
                    "submeshes": [{
                        "name": s.name,
                        "material": s.material,
                        "verts": len(s.verts),
                        "tris": len(s.indices) // 3,
                        "joints_used": sorted({j for jt in s.joints for j in jt if j}),
                        "skin_bytes": sorted({b for b in s.skin_raw}),
                    } for s in subs],
                    "materials": sorted({s.material for s in subs}),
                })

    out = config.WORK / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    errors = [r for r in rows if "error" in r]
    print("parsed %d mesh files, %d errors -> %s" % (len(rows), len(errors), out))
    for r in errors[:10]:
        print("  ERROR", r["file"], r["error"])
    print("\n%-8s %-32s %4s %6s %7s  %s" %
          ("id", "file", "jnt", "verts", "tris", "materials"))
    for r in rows:
        if "error" in r:
            continue
        nv = sum(s["verts"] for s in r["submeshes"])
        nt = sum(s["tris"] for s in r["submeshes"])
        b = r["bbox"]
        print("%-8s %-32s %4d %6d %7d  bbox %.0fx%.0fx%.0f  %s" % (
            r["id"], os.path.basename(r["file"]), r["joints"], nv, nt,
            b[1][0] - b[0][0], b[1][1] - b[0][1], b[1][2] - b[0][2],
            ", ".join(m.split("/")[-1] for m in r["materials"])[:90]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
