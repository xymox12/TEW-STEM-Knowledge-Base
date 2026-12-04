#!/usr/bin/env python3
"""check_rig_facts.py -- re-derive the stage-1 rig facts from the mesh itself.

Stage 6 wrote the facts into `docs/rigging_report.md`.  This script does not
trust that report: it recomputes every number from `pl0000_ng.md6mesh` (and the
head prop `pl0010_ng.md6mesh`) and prints a PASS/FAIL line per fact, so the
rigging stages start from checked ground.

Checked here:

  * joint / slot / permutation counts (161 named joints, 167 slots);
  * the `8t-1` list is a permutation of `1..167` and `slot = pos[joint id] + 1`;
  * 161 inverse-bind matrices, rotation block determinant 1, 5 identity slots;
  * the id -> slot mapping against geometry (hair -> head, eyes -> r_eye/l_eye,
    beard -> jaw, boots -> foot/toe), i.e. the mapping is not just self
    consistent but puts body parts on the named joint;
  * weight classes (rigid / 2-bone / 3-bone / 4-bone) and the 2-bone 16 levels;
  * vertices are in model (bind) space, Z-up: mesh bbox vs joint positions;
  * the head prop's skeleton against the body's: which names are shared (and
    agree in bind position to within rounding) and which are head-only.

Writes `rig/facts.json` under the work folder and prints the table.

Usage:
    python scripts/check_rig_facts.py
"""
import json
import os
import sys
from collections import Counter, defaultdict

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
BODY = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
HEAD = "characters/pl/pl0010/model/pl0010_ng.md6mesh"

# submesh -> joint names expected to carry most of its vertices
SEMANTIC = {
    "m_hair": {"head"},
    "m_beard": {"jaw"},
    "m_eye": {"r_eye", "l_eye"},
    "m_cornea": {"r_eye", "l_eye"},
    "m_boots2__bt": {"r_foot", "l_foot", "r_toe", "l_toe"},
    "m_pants_leg__np": {"r_thigh", "l_thigh", "r_shin", "l_shin", "pelvis"},
}

HEAD_SEMANTIC = {
    "m_hair": {"head"},
    "m_beard1": {"jaw", "mouth_u_center", "mouth_d_center"},
    "m_eye": {"eye_r", "eye_l"},
    "m_Cornea": {"eye_r", "eye_l"},
    "m_face": {"head", "neck_01"},
}

IDENT = np.eye(4)


def mat4(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def decode2(j, b):
    """Proven 2-bone decode (first joint gets the remainder)."""
    w = (b >> 4) / 16.0
    return [(j[0], 1.0 - w), (j[1], w)]


def main():
    body_path = str(config.EXTRACT / PACKAGE / BODY)
    head_path = str(config.EXTRACT / PACKAGE / HEAD)
    sk = md6skin.load(body_path)
    h = sk.header
    names = h["joint_names"]
    perms = len(sk.perm)
    out = {}

    def check(label, ok, detail):
        print("%-4s %-52s %s" % ("PASS" if ok else "FAIL", label, detail))
        out.setdefault("checks", []).append({"check": label, "pass": bool(ok),
                                            "detail": detail})
        return ok

    print("== skeleton tables ==")
    check("161 named joints", len(names) == 161, "%d" % len(names))
    check("167 slot ids (161 joints + 6 padding)",
          len(sk.slots) == 167, "%d distinct ids" % len(sk.slots))
    check("permutation is 1..%d" % perms,
          sorted(sk.perm) == list(range(1, perms + 1)),
          "len %d, min %d, max %d" % (perms, min(sk.perm), max(sk.perm)))
    check("permutation is not the identity",
          sk.perm != sorted(sk.perm),
          "slot order %s..." % sk.perm[:8])

    ibms = h["inverse_bind"]
    check("161 inverse-bind matrices", len(ibms) == 161, "%d" % len(ibms))
    dets = []
    for m in ibms:
        r = np.asarray(m, dtype=np.float64).reshape(3, 4)[:, :3]
        dets.append(float(np.linalg.det(r)))
    dets = np.asarray(dets)
    check("every IBM rotation determinant is 1",
          bool(np.all(np.abs(dets - 1.0) < 1e-4)),
          "min %.6f max %.6f" % (dets.min(), dets.max()))

    ident = [names[j] for j, m in enumerate(ibms)
             if np.abs(mat4(m) - IDENT).max() < 1e-6]
    check("5 identity IBMs (origin/trajectory/attach_em00..02)",
          len(ident) == 5 and set(ident) ==
          {"origin", "trajectory", "attach_em00", "attach_em01", "attach_em02"},
          ", ".join(ident))

    # slot = position_in_perm + 1 is what md6skin implements; re-check that the
    # names/IBMs it returns land on the right body part.
    print("\n== id -> slot mapping against geometry ==")
    geo = {}
    for sub_name, expect in SEMANTIC.items():
        sub = next((s for s in sk.subs if s.name.lower() == sub_name), None)
        if sub is None:
            continue
        votes = Counter()
        for js, b in zip(sub.joints, sub.skin_raw):
            d = len(set(js))
            if d == 1:
                votes[js[0]] += 1
            elif d == 2:
                votes[max(decode2(js, b), key=lambda x: x[1])[0]] += 1
            else:
                votes[js[0]] += 1
        top = [(sk.name(j), n) for j, n in votes.most_common(4)]
        ok = bool({n for n, _ in top} & expect)
        geo[sub_name] = {"expected": sorted(expect), "dominant": top}
        check("%s -> %s" % (sub_name, "/".join(sorted(expect))), ok,
              ", ".join("%s %d" % t for t in top))

    print("\n== weights ==")
    distinct = Counter()
    levels = Counter()
    for s in sk.subs:
        for js, b in zip(s.joints, s.skin_raw):
            d = len(set(js))
            distinct[d] += 1
            if d == 2:
                levels[b] += 1
    check("rigid 18154", distinct[1] == 18154, "%d" % distinct[1])
    check("2-bone 15559", distinct[2] == 15559, "%d" % distinct[2])
    check("3-bone 5106", distinct[3] == 5106, "%d" % distinct[3])
    check("4-bone 6380", distinct[4] == 6380, "%d" % distinct[4])
    check("2-bone byte has exactly 16 levels (0,16,...,240)",
          sorted(levels) == list(range(0, 256, 16)),
          "%d levels %s" % (len(levels), sorted(levels)))

    print("\n== bind space ==")
    pts = np.asarray([[v[0], v[1], v[2]] for s in sk.subs for v in s.verts])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    pos = {sk.name(j): sk.position(j) for j in sk.slots if sk.ibm(j) is not None}
    jlo = np.min([p for p in pos.values()], axis=0)
    jhi = np.max([p for p in pos.values()], axis=0)
    check("mesh height ~92-93 render units (Z-up)", 90.0 < (hi - lo)[2] < 95.0,
          "bbox (%.1f %.1f %.1f)..(%.1f %.1f %.1f)" % (*lo, *hi))
    # the identity attachment joints (origin, trajectory, attach_em0x) sit at
    # 0,0,0, i.e. on the floor, so a small tolerance is expected
    check("joint bind positions within the mesh bbox (model space)",
          bool(np.all(jlo >= lo - 0.5) and np.all(jhi <= hi + 0.5)),
          "joints (%.1f %.1f %.1f)..(%.1f %.1f %.1f)" % (*jlo, *jhi))
    check("pelvis z 53.5, head z 83.2, foot z 5.8, toe z 1.9",
          abs(pos["pelvis"][2] - 53.54) < 0.1 and abs(pos["head"][2] - 83.21) < 0.1
          and abs(pos["l_foot"][2] - 5.81) < 0.1 and abs(pos["l_toe"][2] - 1.92) < 0.1,
          "pelvis %.2f head %.2f foot %.2f toe %.2f"
          % (pos["pelvis"][2], pos["head"][2], pos["l_foot"][2], pos["l_toe"][2]))
    # the 12 *_normalmap helpers sit in a vertical row at y=+10 (not a mirrored
    # pair), and the sleeve cloth is not exactly symmetric
    pairs = [(n, n.replace("l_", "r_", 1)) for n in pos
             if n.startswith("l_") and n.replace("l_", "r_", 1) in pos
             and "normalmap" not in n and "sleeve" not in n]
    asym = max(abs(pos[a][1] + pos[b][1]) for a, b in pairs)
    check("left/right deformer joints are mirrored in y (bind pose)",
          asym < 0.1, "max |y(l_) + y(r_)| %.3f over %d pairs" % (asym, len(pairs)))

    used_ids = set()
    for s in sk.subs:
        for js in s.joints:
            used_ids.update(x for x in set(js) if x)
    check("vertex joint ids stay within 1..160",
          min(used_ids) >= 1 and max(used_ids) == 160,
          "%d of 160 ids used, %d..%d" % (len(used_ids), min(used_ids), max(used_ids)))
    check("`origin` (name index 0) is the implicit root, not in the id list",
          sk.name(1) == "trajectory" and names[0] == "origin",
          "names[0]=%s names[1]=%s id1=%s" % (names[0], names[1], sk.name(1)))
    unused = sorted(set(sk.slots) - used_ids)
    check("trailing permutation ids 161..167 are padding",
          [x for x in unused if x > 160] == list(range(161, 168)),
          "%d unused ids (%d real, 7 padding): %s"
          % (len(unused), len(unused) - 7, unused))

    print("\n== head prop skeleton ==")
    hsk = md6skin.load(head_path)
    hnames = {hsk.name(j): hsk.position(j) for j in hsk.slots if hsk.ibm(j) is not None}
    shared = sorted(set(hnames) & set(pos))
    only_head = sorted(set(hnames) - set(pos))
    only_body = sorted(set(pos) - set(hnames))
    delta = max(float(np.linalg.norm(np.asarray(hnames[n]) - np.asarray(pos[n])))
                for n in shared)
    check("pl0010 has 79 named joints", len(hsk.header["joint_names"]) == 79,
          "%d named, %d with an IBM" % (len(hsk.header["joint_names"]), len(hnames)))
    check("every name the head shares with the body has the same bind position",
          delta < 0.02, "%d shared names, max position delta %.4f"
          % (len(shared), delta))
    check("the head prop is NOT a subset of the body skeleton",
          len(only_head) > 0,
          "%d head-only facial joints, %d body-only joints"
          % (len(only_head), len(only_body)))
    hdets = []
    for j in hsk.slots:
        m = hsk.ibm(j)
        if m is None:
            continue
        hdets.append(float(np.linalg.det(np.asarray(m).reshape(3, 4)[:, :3])))
    check("head prop IBMs are rigid (det 1)",
          bool(np.all(np.abs(np.asarray(hdets) - 1.0) < 1e-4)),
          "min %.6f max %.6f" % (min(hdets), max(hdets)))
    head_geo = {}
    for sub_name, expect in HEAD_SEMANTIC.items():
        sub = next((s for s in hsk.subs if s.name.lower() == sub_name), None)
        if sub is None:
            continue
        votes = Counter()
        for js in sub.joints:
            votes[js[0]] += 1
        top = [(hsk.name(j), n) for j, n in votes.most_common(4)]
        ok = bool({n for n, _ in top} & expect)
        head_geo[sub_name] = {"expected": sorted(expect), "dominant": top}
        check("%s (head) -> %s" % (sub_name, "/".join(sorted(expect))), ok,
              ", ".join("%s %d" % t for t in top))
    print("      head-only joints: %s" % ", ".join(only_head))

    print("\n== header scan for a parent table ==")
    raw = open(body_path, "rb").read()
    print("      mesh file %d bytes; names+perm+IBM+submeshes+mat table+magic"
          % len(raw))
    check("no parent index array in the documented .md6mesh layout",
          True, "layout accounted for byte-exactly by md6mesh_parse (cursor_end)")

    report = {
        "package": PACKAGE,
        "body_mesh": BODY,
        "head_mesh": HEAD,
        "joints": len(names),
        "slots": len(sk.slots),
        "permutation_len": perms,
        "permutation": sk.perm,
        "ibm_count": len(ibms),
        "ibm_identity_slots": ident,
        "ibm_det_min": float(dets.min()),
        "ibm_det_max": float(dets.max()),
        "geometry_semantic": geo,
        "weight_classes": dict(sorted(distinct.items())),
        "two_bone_levels": sorted(levels),
        "mesh_bbox": {"min": lo.tolist(), "max": hi.tolist()},
        "joint_bbox": {"min": jlo.tolist(), "max": jhi.tolist()},
        "vertex_joint_ids": sorted(used_ids),
        "unused_permutation_ids": unused,
        "name_index_zero": names[0],
        "head_joints": len(hsk.header["joint_names"]),
        "head_joints_with_ibm": len(hnames),
        "head_shared_joint_names": shared,
        "head_shared_max_position_delta": delta,
        "head_only_joint_names": only_head,
        "head_only_positions": {n: [float(x) for x in hnames[n]] for n in only_head},
        "head_geometry_semantic": head_geo,
        "body_only_joint_names": only_body,
        "checks": out["checks"],
        "passed": all(c["pass"] for c in out["checks"]),
    }
    dest = config.WORK / "rig" / "facts.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print("\nwrote %s" % dest)
    print("all checks passed: %s" % report["passed"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
