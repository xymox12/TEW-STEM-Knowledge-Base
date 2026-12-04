#!/usr/bin/env python3
"""test_weights.py -- stage-6 3/4-bone weight test plus transform sanity checks.

The 2-bone weight byte (vertex byte 23, 16 levels) is proven.  Vertices with
3-4 distinct joint ids use the same byte, which looks like two packed 4-bit
weights.  This script applies four candidate decodings to the shirt collar
(the submesh with the most 3/4-joint vertices) and reports edge stretch.

Three tests are run, each with every decoding:

  rigid   the same world transform G is applied to *every* joint, so every
          skin matrix S = G @ W @ IBM is exactly G.  Convex weights must give
          zero stretch; any stretch means the transform maths (IBM use, joint
          mapping or composition order) is wrong, not the weights.
  neck    a 25 deg local rotation of neck_00 with the inferred hierarchy.
  branch  25 deg about neck_00 applied to neck_00 and every head/face/hair
          joint below it (the collar also hangs off neck_00).  Vertices inside
          the branch move rigidly; only the seam between moving and static
          joints may stretch, so the comparison is restricted to that seam.

The parent map is inferred from names + bind positions; only the joints used by
the collar are needed.  This is an analysis aid, not a production exporter.

Outputs:
    mesh/weight_test.json
    renders/stage6_weight_test.png     neck rotation, all decodings
    renders/stage6_weight_checks.png   rigid control + branch rotation
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402
from render_meshes import render  # noqa: E402

MESH = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
SUBMESH = "m_shirt__nn"
ROT_DEG = 25.0

PARENTS = {
    "origin": None,
    "pelvis": "origin",
    "spine_00": "pelvis",
    "spine_01": "spine_00",
    "spine_02": "spine_01",
    "neck_00": "spine_02",
    "neck_01": "neck_00",
    "head": "neck_01",
    "jaw": "head",
    "tie": "neck_00",           # cloth bone at z 73.6, hangs off the neck
    "r_shoulder": "spine_02",
    "l_shoulder": "spine_02",
    "r_collar_01": "neck_00",
    "r_collar_02": "r_collar_01",
    "l_collar_01": "neck_00",
    "l_collar_02": "l_collar_01",
}

# Facial/hair joints that the small parent map above does not cover.  The
# branch test adds these to the neck subtree (neck_00 and its descendants).
HEAD_BRANCH = {
    "neck_00", "neck_01", "head", "jaw",
    "r_ripbtm", "l_ripbtm", "ripdtm", "tan_00", "tan_01",
    "r_eye", "l_eye", "r_eyelid", "l_eyelid", "r_eyelid_down", "l_eyelid_down",
    "r_ripcorner", "l_ripcorner", "r_riptop", "l_riptop", "riptop",
    "r_nose", "l_nose",
    "r_eyebrow_00", "l_eyebrow_00", "r_eyebrow_01", "l_eyebrow_01",
    "r_cheek_up", "l_cheek_up", "r_cheek_down", "l_cheek_down",
    "cloth_04", "cloth_05", "cloth_06",
    "l_forehead_normalmap", "r_forehead_normalmap",
    "l_eyeside_normalmap", "r_eyeside_normalmap",
    "l_eye_normalmap", "r_eye_normalmap", "glabella_normalmap",
    "nose_normalmap", "l_mouthside_normalmap", "r_mouthside_normalmap",
    "jawtip_normalmap", "neck_normalmap",
}


def mat4(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]],
                    dtype=np.float64)


def rotation_about(pivot, a):
    """World rotation of angle a about X through `pivot`."""
    R = rot_x(a)
    G = np.eye(4)
    G[:3, :3] = R[:3, :3]
    G[:3, 3] = pivot - R[:3, :3] @ pivot
    return G


def normalize(ws):
    ws = [(j, w) for j, w in ws if w > 1e-8]
    s = sum(w for _, w in ws)
    return [(j, w / s) for j, w in ws] if s > 0 else []


def decode(j, b, scheme):
    """Return [(joint id, weight)] for one vertex."""
    distinct = len(set(j))
    if distinct == 1:
        return [(j[0], 1.0)]
    if distinct == 2:
        w1 = (b >> 4) / 16.0
        return normalize([(j[0], 1.0 - w1), (j[1], w1)])
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    if scheme == "nibble":
        # j0 = remainder, j1 = high nibble, j2 = low nibble, j3 unused
        return normalize([(j[0], max(0.0, 1.0 - h - l)), (j[1], h), (j[2], l)])
    if scheme == "pair":
        # two 2-bone pairs; normalize the doubled total
        return normalize([(j[0], (1.0 - h) * 0.5), (j[1], h * 0.5),
                          (j[2], (1.0 - l) * 0.5), (j[3], l * 0.5)])
    if scheme == "rigid2":
        return [(j[0], 1.0)]
    if scheme == "equal":
        ids = list(dict.fromkeys(j))
        return [(x, 1.0 / len(ids)) for x in ids]
    raise ValueError(scheme)


def triangles(P, T, color):
    out = []
    T = T[:, [0, 2, 1]]
    N = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    ln = np.linalg.norm(N, axis=1)
    ln[ln < 1e-9] = 1.0
    N /= ln[:, None]
    for t, n in zip(T, N):
        out.append((P[t[0]], P[t[1]], P[t[2]], n, color))
    return out


def edge_ratios(P0, P1, T):
    e0 = np.stack([np.linalg.norm(P0[T[:, 0]] - P0[T[:, 1]], axis=1),
                   np.linalg.norm(P0[T[:, 1]] - P0[T[:, 2]], axis=1),
                   np.linalg.norm(P0[T[:, 2]] - P0[T[:, 0]], axis=1)], axis=1)
    e1 = np.stack([np.linalg.norm(P1[T[:, 0]] - P1[T[:, 1]], axis=1),
                   np.linalg.norm(P1[T[:, 1]] - P1[T[:, 2]], axis=1),
                   np.linalg.norm(P1[T[:, 2]] - P1[T[:, 0]], axis=1)], axis=1)
    return (e1 / np.maximum(e0, 1e-9)).reshape(-1)


def summarize(ratio):
    if ratio.size == 0:
        return None
    return {
        "edges": int(ratio.size),
        "max": float(ratio.max()),
        "p99": float(np.percentile(ratio, 99)),
        "mean_abs_dev": float(np.mean(np.abs(ratio - 1.0))),
        "edges_over_1_01": int((ratio > 1.01).sum()),
        "edges_over_1_25": int((ratio > 1.25).sum()),
    }


def skin_positions(P0, joints, weights, S, scheme):
    P1 = np.empty_like(P0)
    for vi, (js, b) in enumerate(zip(joints, weights)):
        p = np.array([P0[vi, 0], P0[vi, 1], P0[vi, 2], 1.0])
        q = np.zeros(3)
        for j_, w in decode(js, b, scheme):
            M = S.get(j_)
            q += w * ((M @ p)[:3] if M is not None else p[:3])
        P1[vi] = q
    return P1


def paint(P0, P1, T):
    """Per-triangle colour: red where an edge stretches > 1.0."""
    tris = []
    for t in T:
        a, b, c = P0[t[0]], P0[t[1]], P0[t[2]]
        qa, qb, qc = P1[t[0]], P1[t[1]], P1[t[2]]
        e0 = max(np.linalg.norm(a - b), np.linalg.norm(b - c), np.linalg.norm(c - a))
        e1 = max(np.linalg.norm(qa - qb), np.linalg.norm(qb - qc), np.linalg.norm(qc - qa))
        r = e1 / max(e0, 1e-9)
        tcol = min(1.0, max(0.0, (r - 1.0) / 0.35))
        col = (int(60 + 195 * tcol), int(70 * (1 - tcol) + 40),
               int(230 * (1 - tcol) + 20))
        n = np.cross(qb - qa, qc - qa)
        ln = np.linalg.norm(n)
        n = n / ln if ln > 1e-9 else np.array([0, 0, 1.0])
        tris.append((qa, qb, qc, n, col))
    return tris


def sheet(rows, out, cell=360):
    W0 = cell * 3
    height = (cell + 26) * len(rows)
    canvas = Image.new("RGBA", (W0, height), (16, 17, 20, 255))
    dr = ImageDraw.Draw(canvas)
    for ri, (label, imgs) in enumerate(rows):
        y = ri * (cell + 26)
        dr.text((6, y + 7), label, fill=(235, 235, 235))
        for ci, im in enumerate(imgs):
            canvas.paste(im, (ci * cell, y + 26))
    canvas.save(out)
    print("wrote %s  %s" % (out, canvas.size))


def main():
    path = str(config.EXTRACT / "losing_grip_on_ourselves" / MESH)
    sk = md6skin.load(path)
    sub = next(s for s in sk.subs if s.name.lower() == SUBMESH)
    P0 = np.asarray([v[:3] for v in sub.verts], dtype=np.float64)
    T = np.asarray(list(sub.triangles()), dtype=np.int64)
    J = list(sub.joints)
    B = list(sub.skin_raw)

    by_name = {}
    for jid_ in sk.slots:
        by_name.setdefault(sk.name(jid_), jid_)
    ibm0 = mat4(sk.header["inverse_bind"][0])
    W = {0: np.linalg.inv(ibm0)}
    IBM = {0: ibm0}
    for jid_ in sk.slots:
        ibm = sk.ibm(jid_)
        if ibm is None:                 # padding slot, no matrix
            continue
        IBM[jid_] = mat4(ibm)
        W[jid_] = np.linalg.inv(IBM[jid_])

    jid = {"origin": 0}
    for name in PARENTS:
        if name in by_name:
            jid[name] = by_name[name]
    parent = {jid[name]: (jid[p] if p else None) for name, p in PARENTS.items()
              if name in jid}
    parent[0] = None

    all_ids = sorted(IBM)
    identity = np.eye(4)
    identity_error = max(float(np.abs(W[i] @ IBM[i] - identity).max()) for i in all_ids)

    neck = jid["neck_00"]
    pivot = W[neck][:3, 3]
    G = rotation_about(pivot, math.radians(ROT_DEG))

    # --- rigid control: one world transform for every joint ----------------
    rigid_pose = {i: G @ W[i] for i in all_ids}
    rigid_S = {i: rigid_pose[i] @ IBM[i] for i in all_ids}
    rigid_s_error = max(float(np.abs(rigid_S[i] - G).max()) for i in all_ids)
    # negative control: post-multiplying rotates each joint about its own
    # pivot, so the same weights must show stretch -- proves the check bites.
    bad_S = {i: W[i] @ G @ IBM[i] for i in all_ids}
    bad_ratio = edge_ratios(P0, skin_positions(P0, J, B, bad_S, "nibble"), T)
    negative_control = summarize(bad_ratio)

    # --- neck-only pose (the stage-6 test kept for comparison) -------------
    desc = []
    def walk(n):
        desc.append(n)
        for c, p in parent.items():
            if p == n:
                walk(c)
    walk(neck)
    neck_pose = dict(W)
    for n in desc:
        neck_pose[n] = G @ W[n]
    neck_S = {i: neck_pose[i] @ IBM[i] for i in all_ids}

    # --- branch: neck_00 and every joint below it -------------------------
    # the inferred neck subtree (neck, head, jaw, collars, tie) plus the
    # facial deformers and hair helpers that are not in the small parent map.
    branch_ids = set(desc) | {by_name[n] for n in HEAD_BRANCH if n in by_name}
    branch_pose = {i: (G @ W[i] if i in branch_ids else W[i]) for i in all_ids}
    branch_S = {i: branch_pose[i] @ IBM[i] for i in all_ids}

    schemes = ["nibble", "pair", "rigid2", "equal"]
    results = {"rigid": {}, "neck": {}, "branch": {}}

    # how the collar vertices sit relative to the branch (decode independent
    # for the moving/static split, nibble used for the weight sums)
    status = []
    for js, b in zip(J, B):
        ws = decode(js, b, "nibble")
        m = sum(w for j_, w in ws if j_ in branch_ids)
        s = sum(w for j_, w in ws if j_ not in branch_ids)
        status.append(0 if m < 1e-6 else (1 if s < 1e-6 else 2))
    status = np.asarray(status)
    branch_used = {"moving": int((status == 1).sum()),
                   "static": int((status == 0).sum()),
                   "mixed": int((status == 2).sum())}

    # 3/4-bone vertices; decoders can only differ on edges touching one
    multi = np.asarray([len(set(js)) >= 3 for js in J])
    def split_edges(P1, scheme, moved_set):
        stat = []
        for js, b in zip(J, B):
            ws = decode(js, b, scheme)
            m = sum(w for j_, w in ws if j_ in moved_set)
            s = sum(w for j_, w in ws if j_ not in moved_set)
            stat.append(0 if m < 1e-6 else (1 if s < 1e-6 else 2))
        stat = np.asarray(stat)
        ratio = edge_ratios(P0, P1, T)
        # edges are stored triangle by triangle: [ab, bc, ca]
        s = stat[T]
        ea = np.stack([s[:, 0], s[:, 1], s[:, 2]], axis=1)
        eb = np.stack([s[:, 1], s[:, 2], s[:, 0]], axis=1)
        # a seam edge touches a blended vertex or crosses moving/static
        seam = ((ea == 2) | (eb == 2) | (ea != eb)).reshape(-1)
        interior = ~seam
        # 3/4-bone decoders can only differ on edges touching such a vertex
        m = multi[T]
        multi_edge = (np.stack([m[:, 0], m[:, 1], m[:, 2]], axis=1)
                      | np.stack([m[:, 1], m[:, 2], m[:, 0]], axis=1)).reshape(-1)
        return (summarize(ratio), summarize(ratio[interior]), summarize(ratio[seam]),
                summarize(ratio[seam & multi_edge]))

    images = {"neck": {}, "branch": {}}
    for scheme in schemes:
        # rigid
        P1 = skin_positions(P0, J, B, rigid_S, scheme)
        results["rigid"][scheme] = summarize(edge_ratios(P0, P1, T))
        # neck
        P1 = skin_positions(P0, J, B, neck_S, scheme)
        results["neck"][scheme] = dict(zip(("all", "interior", "seam", "seam_multi"),
                                           split_edges(P1, scheme, set(desc))))
        images["neck"][scheme] = [render(paint(P0, P1, T), 360, az, 8.0)
                                  for az in (90, 135, 270)]
        # branch
        P1 = skin_positions(P0, J, B, branch_S, scheme)
        results["branch"][scheme] = dict(zip(("all", "interior", "seam", "seam_multi"),
                                             split_edges(P1, scheme, branch_ids)))
        images["branch"][scheme] = [render(paint(P0, P1, T), 360, az, 8.0)
                                    for az in (90, 135, 270)]

    bind_imgs = [render(triangles(P0, T, (150, 150, 150)), 360, az, 8.0)
                 for az in (90, 135, 270)]

    def label(name, st):
        if not st:
            return name
        return "%s  max %.2f  p99 %.2f  >1.25: %d" % (
            name, st["max"], st["p99"], st["edges_over_1_25"])

    rows = [("bind", bind_imgs)]
    for scheme in schemes:
        st = results["neck"][scheme]["all"]
        rows.append((label("neck · " + scheme, st), images["neck"][scheme]))
    sheet(rows, config.WORK / "renders" / "stage6_weight_test.png")

    rows = [("bind", bind_imgs)]
    rigid_P1 = skin_positions(P0, J, B, rigid_S, "nibble")
    rows.append(("rigid control · every joint · max %.3f"
                 % results["rigid"]["nibble"]["max"],
                 [render(paint(P0, rigid_P1, T), 360, az, 8.0)
                  for az in (90, 135, 270)]))
    for scheme in schemes:
        b = results["branch"][scheme]
        rows.append((label("branch · " + scheme + " · seam", b["seam"]),
                     images["branch"][scheme]))
    sheet(rows, config.WORK / "renders" / "stage6_weight_checks.png")

    report = {
        "submesh": SUBMESH,
        "rotation_deg": ROT_DEG,
        "transform_check": {
            "identity_w_ibm_max_abs": identity_error,
            "rigid_s_minus_g_max_abs": rigid_s_error,
            "negative_control_post_multiply": negative_control,
            "note": ("G is pre-multiplied on every W; S = G W IBM must be G. "
                     "Post-multiplying is the negative control."),
        },
        "rigid": results["rigid"],
        "neck": results["neck"],
        "branch": results["branch"],
        "branch_joints": sorted(n for n in HEAD_BRANCH if n in by_name),
        "branch_vertices": branch_used,
        "submesh_joints": sorted({sk.name(j_) for js in J for j_ in set(js)}),
        "branch_note": ("The collar submesh has no head/face/hair weights, so the "
                        "neck and branch numbers coincide. The branch pose still "
                        "rotates the whole head set; beard/face is the next test."),
        "parent_map": {n: p for n, p in PARENTS.items() if n in jid},
    }
    out_json = config.WORK / "mesh" / "weight_test.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print("wrote", out_json)

    print("\nidentity |W*IBM - I| max: %.2e" % identity_error)
    print("rigid     |S - G| max: %.2e" % rigid_s_error)
    print("negative control (post-multiply): max %.2f  edges>1.01 %d"
          % (negative_control["max"], negative_control["edges_over_1_01"]))
    print("branch vertices:", branch_used)
    for test in ("rigid", "neck", "branch"):
        print("\n%s" % test)
        for scheme in schemes:
            st = results[test][scheme]
            if test == "rigid":
                print("  %-8s max %.3f  p99 %.3f" % (scheme, st["max"], st["p99"]))
            else:
                sm = st["seam_multi"]
                print("  %-8s all %.2f  interior %.2f  seam %.2f  "
                      "3/4-seam %.2f (>1.25 %d)"
                      % (scheme, st["all"]["max"], st["interior"]["max"],
                         st["seam"]["max"], sm["max"] if sm else -1,
                         sm["edges_over_1_25"] if sm else 0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
