#!/usr/bin/env python3
"""analyze_mesh.py -- split a `.md6mesh` by submesh/material and report overlaps and skin data.

Answers, for one mesh file:

  * one row per submesh: material, vertices, triangles, index sharing, bbox,
    rigid vs blended vertices, dominant joint (through md6skin's id mapping);
  * which submeshes are coincident (quantised vertex positions shared by two
    submeshes) -- damage overlays duplicate the base garment surface and would
    render as speckle if both are drawn opaque;
  * material groups and their triangle counts;
  * skeleton summary: joint count, IBM identity padding, per-vertex joint-id
    mapping samples, weight-byte statistics.

Writes `mesh/analysis_<id>.json` under the work folder and prints the report.

Usage:
    python analyze_mesh.py --id pl0000
    python analyze_mesh.py --id pl0000 --overlap-q 0.05
"""
import argparse
import collections
import itertools
import json
import math
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402

DAMAGE = "damage"


def submesh_bbox(s):
    xs = [v[0] for v in s.verts]
    ys = [v[1] for v in s.verts]
    zs = [v[2] for v in s.verts]
    return [min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)]


def analysis(path, overlap_q):
    sk = md6skin.load(path)
    h, subs = sk.header, sk.subs
    rows = []
    for s in subs:
        jt = [tuple(j) for j in s.joints]
        rigid = sum(1 for j, b in zip(jt, s.skin_raw) if b == 0 and len(set(j)) == 1)
        blended = len(jt) - rigid
        first = collections.Counter(j[0] for j in jt).most_common(3)
        rows.append({
            "name": s.name,
            "material": s.material,
            "verts": len(s.verts),
            "tris": len(s.indices) // 3,
            "unique_indices": len(set(s.indices)),
            "indexed": len(set(s.indices)) < len(s.indices),
            "bbox": submesh_bbox(s),
            "rigid_verts": rigid,
            "blended_verts": blended,
            "dominant_joints": [[sk.name(j), k] for j, k in first],
            "damage": DAMAGE in s.name.lower() or DAMAGE in s.material.lower(),
        })

    groups = collections.OrderedDict()
    for r in rows:
        g = groups.setdefault(r["material"], {"tris": 0, "verts": 0, "submeshes": [], "damage": r["damage"]})
        g["tris"] += r["tris"]
        g["verts"] += r["verts"]
        g["submeshes"].append(r["name"])

    # coincident surfaces: quantised vertex positions shared by two submeshes
    def cells(s):
        return {(int(round(v[0] / overlap_q)), int(round(v[1] / overlap_q)),
                 int(round(v[2] / overlap_q))) for v in s.verts}

    cs = [cells(s) for s in subs]
    overlaps = []
    for i, j in itertools.combinations(range(len(subs)), 2):
        inter = len(cs[i] & cs[j])
        if not inter:
            continue
        frac = inter / min(len(cs[i]), len(cs[j]))
        if frac >= 0.30:
            overlaps.append({
                "a": subs[i].name, "b": subs[j].name,
                "shared": inter, "fraction": round(frac, 3),
                "damage_pair": DAMAGE in subs[i].name.lower() or DAMAGE in subs[j].name.lower(),
            })

    # skin statistics
    w2 = collections.Counter()
    w34 = collections.Counter()
    distinct = collections.Counter()
    for s in subs:
        for j, b in zip(s.joints, s.skin_raw):
            d = len(set(j))
            distinct[d] += 1
            if d == 2:
                w2[b] += 1
            elif d >= 3:
                w34[b] += 1
    ibm_identity = 0
    for m in h["inverse_bind"]:
        if (all(abs(m[i] - (1.0 if i in (0, 5, 10) else 0.0)) < 1e-6 for i in range(12))):
            ibm_identity += 1

    return {
        "file": path,
        "joints": len(h["joint_names"]),
        "joint_names": h["joint_names"],
        "joint_id_to_slot": {str(k): v for k, v in sorted(sk.slots.items())},
        "inverse_bind": h["inverse_bind"],
        "permutation_len": len(sk.perm),
        "permutation_is_padded_identity": sorted(sk.perm) == list(range(1, len(sk.perm) + 1)),
        "ibm_count": len(h["inverse_bind"]),
        "ibm_identity_slots": ibm_identity,
        "submeshes": rows,
        "materials": groups,
        "overlaps": sorted(overlaps, key=lambda x: -x["fraction"]),
        "skin": {
            "distinct_joint_counts": dict(distinct),
            "weights_2joint": dict(sorted(w2.items())),
            "weights_3or4joint_distinct_values": len(w34),
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--package", default="losing_grip_on_ourselves")
    ap.add_argument("--overlap-q", type=float, default=0.05,
                    help="vertex quantisation in render units for overlap detection (default 0.05)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    path = config.EXTRACT / a.package / "characters" / "pl" / a.id / "model"
    files = [p for p in path.iterdir() if p.name.lower().endswith(".md6mesh")] if path.is_dir() else []
    if not files:
        print("no mesh for", a.id, "in", path)
        return 1
    # prefer the full (_ng / unsuffixed) file over _l/_m
    def rank(p):
        n = p.stem.lower()
        return (n.endswith("_l") or n.endswith("_m"), n)
    path = sorted(files, key=rank)[0]
    res = analysis(str(path), a.overlap_q)

    out = config.WORK / (a.out or ("mesh/analysis_%s.json" % a.id))
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)

    print("%s: %d joints, %d submeshes, %d materials"
          % (a.id, res["joints"], len(res["submeshes"]), len(res["materials"])))
    print("\n%-26s %-46s %6s %6s %8s %s"
          % ("submesh", "material", "verts", "tris", "rigid%", "dominant joint"))
    for r in res["submeshes"]:
        print("%-26s %-46s %6d %6d %7.0f%% %s%s"
              % (r["name"], r["material"].split("/")[-1], r["verts"], r["tris"],
                 100.0 * r["rigid_verts"] / max(1, r["verts"]),
                 r["dominant_joints"][0][0] if r["dominant_joints"] else "-",
                 "  [DAMAGE]" if r["damage"] else ""))
    print("\ncoincident submeshes (>=30%% of the smaller vertex set at q=%.3f):" % a.overlap_q)
    for o in res["overlaps"]:
        print("  %5.1f%% %5d  %-26s vs %-26s%s"
              % (100 * o["fraction"], o["shared"], o["a"], o["b"],
                 "  [damage]" if o["damage_pair"] else ""))
    print("\nmaterials:")
    for m, g in res["materials"].items():
        print("  %-46s %6d tris  %d submesh(es)%s"
              % (m.split("/")[-1], g["tris"], len(g["submeshes"]),
                 "  [DAMAGE]" if g["damage"] else ""))
    print("\nskin: distinct-joint vertex counts %s" % res["skin"]["distinct_joint_counts"])
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
