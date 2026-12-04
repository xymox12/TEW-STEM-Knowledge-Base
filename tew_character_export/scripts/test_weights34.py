#!/usr/bin/env python3
"""test_weights34.py -- decide the 3/4-bone weight encoding without the hierarchy.

The 2-bone encoding is proven (byte 23 = the weight of the second id in 16
levels, first id gets the rest).  Vertices with 3 or 4 distinct ids use the same
byte and were unresolved; this script decides it on **both shipped skeletons**:
the body (`pl0000_ng`) and the head prop (`pl0010_ng`, whose face and beard are
what the final model actually shows).

Candidates (`j0..j3` are the four stored joint ids, `h = b>>4`, `l = b&15`):

  nibble      w = (1-h-l, h, l, 0)                 stage-6 leader
  nibble_l3   w = (1-h-l, h, 0, l)                 low nibble on slot 3
  nibble_swap w = (1-h-l, l, h, 0)                 nibbles swapped
  pair        w = ((1-h)/2, h/2, (1-l)/2, l/2)     two 2-bone skins, 50/50
  pair_alt    w = ((1-h)/2, h/2, l/2, (1-l)/2)     variant
  nested      w = [(1-l),(l)] (x) [(1-h),h]        two-level blend:
              w = ((1-l)(1-h), (1-l)h, l(1-h), lh)
  h_only      w = (1-h, h)                          ignores the low nibble
  b_only      w = (1-b/255, b/255)                  ignores the nibble split
  equal       w = 1/k                               control
  rigid2      w = (1, 0, 0, 0)                      negative control

Checks:

  id layout   the padding pattern per weight class.  The encoder fills unused
              slots with the primary joint, which is what makes the
              "dead influence" test below possible.
  encoding    sum == 1; which slots can ever carry weight; and the 2-bone case
              must reproduce w = h exactly.  Logical tests: a candidate that
              fails one is wrong, not merely worse.
  smoothness  mean per-edge total variation of the per-joint weight field,
              relative to the proven 2-bone edges of the same mesh.
  beard       the beard blends jaw->head along its length; the proven 2-bone
              beard vertices give the calibration curve, and each candidate is
              scored against it.
  deform      jaw open and head turn at two angles with the stage-2 hierarchy,
              both raw and **normalised by the proven 2-bone edges of the same
              submesh** (at a large angle every candidate stretches the cheek
              band; the ratio removes the pose's global effect).

Outputs:
    rig/weights34.json
    rig/renders/w34_<mesh>_<candidate>_jaw.png     jaw weight on the beard
    rig/renders/w34_<mesh>_<candidate>_deform.png  jaw-open stretch at 8 deg

Usage:
    python scripts/test_weights34.py
    python scripts/test_weights34.py --no-render
"""
import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
MESHES = {
    "body": ("characters/pl/pl0000/model/pl0000_ng.md6mesh", "m_beard"),
    "head": ("characters/pl/pl0010/model/pl0010_ng.md6mesh", "m_beard1"),
}
FACE_SUBS = {"body": ("m_beard", "m_face", "m_mouth3__mo", "m_shirt__nn"),
             "head": ("m_beard1", "m_face", "m_mouth1", "m_eyelash_u_r")}
POSE_ANGLES = {"jaw": (25.0, 8.0), "head": (30.0, 10.0)}

CANDIDATES = ("nibble", "nibble_l3", "nibble_swap", "pair", "pair_alt",
              "nested", "h_only", "b_only", "equal", "rigid2")


def decode_raw(js, b, scheme):
    """Apply a candidate's formula to the raw byte, for every weight class.

    Used by the encoding test, where a candidate has to explain the 2-bone
    vertices too (they are proven, so a scheme that does not reproduce
    `w(js[1]) == h` there is wrong).
    """
    d = len(set(js))
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    if d == 1:
        return {js[0]: 1.0}
    if scheme == "nibble":
        pairs = [(js[0], 1.0 - h - l), (js[1], h), (js[2], l)]
    elif scheme == "nibble_l3":
        pairs = [(js[0], 1.0 - h - l), (js[1], h), (js[3], l)]
    elif scheme == "nibble_swap":
        pairs = [(js[0], 1.0 - h - l), (js[1], l), (js[2], h)]
    elif scheme == "pair":
        pairs = [(js[0], (1.0 - h) / 2), (js[1], h / 2),
                 (js[2], (1.0 - l) / 2), (js[3], l / 2)]
    elif scheme == "pair_alt":
        pairs = [(js[0], (1.0 - h) / 2), (js[1], h / 2),
                 (js[2], l / 2), (js[3], (1.0 - l) / 2)]
    elif scheme == "nested":
        pairs = [(js[0], (1.0 - l) * (1.0 - h)), (js[1], (1.0 - l) * h),
                 (js[2], l * (1.0 - h)), (js[3], l * h)]
    elif scheme == "h_only":
        pairs = [(js[0], 1.0 - h), (js[1], h)]
    elif scheme == "b_only":
        w = b / 255.0
        pairs = [(js[0], 1.0 - w), (js[1], w)]
    elif scheme == "equal":
        pairs = [(x, 1.0) for x in dict.fromkeys(js)]
    elif scheme == "rigid2":
        pairs = [(js[0], 1.0)]
    else:
        raise ValueError(scheme)
    acc = {}
    for k, w in pairs:
        if w > 1e-12:
            acc[k] = acc.get(k, 0.0) + w
    s = sum(acc.values())
    return {k: v / s for k, v in acc.items()} if s > 0 else {}


def decode(js, b, scheme):
    """Same, but the proven 2-bone case is decoded the proven way.

    The 2-bone encoding is established, so every comparison of the *3/4-bone*
    decode holds it fixed; `decode_raw` is used where a candidate must explain
    the 2-bone case as well.
    """
    if len(set(js)) == 2:
        h = (b >> 4) / 16.0
        return {js[0]: 1.0 - h, js[1]: h}
    return decode_raw(js, b, scheme)


def mat4(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def load_hierarchy(sk):
    path = config.WORK / "rig" / "hierarchy.json"
    if not path.is_file():
        raise SystemExit("run rig_hierarchy.py first: %s is missing" % path)
    data = json.load(open(path, encoding="utf-8"))
    parent_name = {n: j["parent"] for n, j in data["joints"].items()}
    name_of = {sk.name(j): j for j in sk.slots if not sk.is_padding(j)}
    name_of["origin"] = 0
    parent = {}
    for n, p in parent_name.items():
        # a sub-mesh (the head prop) may not contain every ancestor: a link to a
        # joint outside this mesh becomes a local root, which is all the pose
        # tests need
        if n in name_of:
            parent[name_of[n]] = name_of[p] if (p and p in name_of) else None
    return parent, name_of


def bind_globals(sk):
    return {j: np.linalg.inv(mat4(sk.ibm(j)))
            for j in sk.slots if not sk.is_padding(j)}


def subtree(parent, root):
    kids = defaultdict(list)
    for c, p in parent.items():
        if p is not None:
            kids[p].append(c)
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(kids[n])
    return out


def rotation(axis, deg, pivot):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    if axis == "y":
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    else:
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    G = np.eye(4)
    G[:3, :3] = R
    G[:3, 3] = np.asarray(pivot) - R @ np.asarray(pivot)
    return G


def skin(P, joints, raw, S, scheme):
    out = np.empty_like(P)
    for i, (js, b) in enumerate(zip(joints, raw)):
        p = np.array([P[i, 0], P[i, 1], P[i, 2], 1.0])
        q = np.zeros(3)
        for j, w in decode(js, b, scheme).items():
            M = S.get(j)
            if M is not None:
                q += w * (M @ p)[:3]
        out[i] = q
    return out


def edge_ratios(P0, P1, T):
    e0 = np.stack([np.linalg.norm(P0[T[:, 0]] - P0[T[:, 1]], axis=1),
                   np.linalg.norm(P0[T[:, 1]] - P0[T[:, 2]], axis=1),
                   np.linalg.norm(P0[T[:, 2]] - P0[T[:, 0]], axis=1)], axis=1)
    e1 = np.stack([np.linalg.norm(P1[T[:, 0]] - P1[T[:, 1]], axis=1),
                   np.linalg.norm(P1[T[:, 1]] - P1[T[:, 2]], axis=1),
                   np.linalg.norm(P1[T[:, 2]] - P1[T[:, 0]], axis=1)], axis=1)
    return (e1 / np.maximum(e0, 1e-9)).reshape(-1)


def summarize(r):
    if r.size == 0:
        return None
    return {"edges": int(r.size), "max": float(r.max()),
            "p99": float(np.percentile(r, 99)),
            "edges_over_1_25": int((r > 1.25).sum()),
            "mad": float(np.mean(np.abs(r - 1.0)))}


# ---------------------------------------------------------------------------
def analyse(sk, label, beard_name):
    POS = {j: np.array(sk.position(j)) for j in sk.slots if not sk.is_padding(j)}
    parent, name_of = load_hierarchy(sk)
    G = bind_globals(sk)
    out = {"mesh": label, "counts": {}}

    subs = []
    for s in sk.subs:
        T = np.asarray(list(s.triangles()), dtype=np.int64)
        if len(T) == 0:
            continue
        P = np.asarray([v[:3] for v in s.verts], dtype=np.float64)
        J = [tuple(js) for js in s.joints]
        B = list(s.skin_raw)
        edges = set()
        for x, y, z in T:
            edges.add((min(x, y), max(x, y)))
            edges.add((min(y, z), max(y, z)))
            edges.add((min(z, x), max(z, x)))
        subs.append({"name": s.name, "P": P, "T": T, "J": J, "B": B,
                     "edges": sorted(edges)})

    # ---- 1. id layout --------------------------------------------------
    pat = defaultdict(Counter)
    for sub in subs:
        for js in sub["J"]:
            d = len(set(js))
            pat[d][js] += 1
    print("\n== %s: weight classes and id padding ==" % label)
    layout = {}
    for cls in sorted(pat):
        n = sum(pat[cls].values())
        # which slot positions repeat slot 0 / 1 / 2
        rep = Counter()
        for js, cnt in pat[cls].items():
            key = tuple(sorted(k for k in range(4) if js[k] == js[0]))
            rep[key] += cnt
        layout[cls] = {"vertices": n,
                       "repeats_of_slot0": {str(k): v for k, v in rep.most_common(3)}}
        print("   class %d: %5d vertices, slot0 repeated at %s"
              % (cls, n, dict(rep.most_common(3))))
    out["counts"] = {k: v["vertices"] for k, v in layout.items()}
    out["id_layout"] = {str(k): v for k, v in layout.items()}

    # ---- 2. encoding ---------------------------------------------------
    print("\n   encoding invariants:")
    print("   %-12s %10s %10s %14s %12s" % ("scheme", "max|sum-1|", "neg w",
                                            "2-bone dev", "slots 3b/4b"))
    enc = {}
    for sch in CANDIDATES:
        sums = negs = 0
        two_dev = 0.0
        for sub in subs:
            for js, b in zip(sub["J"], sub["B"]):
                ws = decode_raw(js, b, sch)
                sums = max(sums, abs(sum(ws.values()) - 1.0))
                negs += sum(1 for w in ws.values() if w < -1e-9)
                if len(set(js)) == 2:
                    two_dev = max(two_dev, abs(ws.get(js[1], 0.0) - (b >> 4) / 16.0))
        slots = {}
        for cls, ids in ((3, (11, 22, 33, 11)), (4, (11, 22, 33, 44))):
            w = decode_raw(ids, 0x44, sch)
            slots["%db" % cls] = sorted({k for k in (0, 1, 2, 3) if ids[k] in w})
        enc[sch] = {"max_sum_error": sums, "negative_weights": negs,
                    "two_bone_deviation": two_dev, "slots": slots}
        print("   %-12s %10.1e %10d %14.3f %5s / %s"
              % (sch, sums, negs, two_dev, slots["3b"], slots["4b"]))
    out["encoding"] = enc

    # ---- 3. smoothness -------------------------------------------------
    smooth = {}
    for sch in CANDIDATES:
        ca, cb, cc = [], [], []
        for sub in subs:
            W = [decode(sub["J"][i], sub["B"][i], sch) for i in range(len(sub["J"]))]
            cls = [len(set(x)) for x in sub["J"]]
            for u, v in sub["edges"]:
                wa, wb = W[u], W[v]
                keys = set(wa) | set(wb)
                tv = 0.5 * sum(abs(wa.get(k, 0.0) - wb.get(k, 0.0)) for k in keys)
                ca.append(tv)
                if cls[u] <= 2 and cls[v] <= 2:
                    cb.append(tv)
                if cls[u] >= 3 or cls[v] >= 3:
                    cc.append(tv)
        smooth[sch] = {"tv_all": float(np.mean(ca)),
                       "tv_proven": float(np.mean(cb)) if cb else None,
                       "tv_34": float(np.mean(cc)) if cc else None,
                       "ratio": (float(np.mean(cc)) / float(np.mean(cb)))
                       if cb and cc else None}
    out["smoothness"] = smooth
    print("\n   smoothness (TV on 3/4 edges / TV on proven edges, lower = smoother):")
    for sch in CANDIDATES:
        r = smooth[sch]["ratio"]
        print("   %-12s %10.5f (%s)" % (sch, r if r else -1,
                                        "n/a" if not r else "%.3f" % r))

    # ---- 4. beard calibration -----------------------------------------
    beard = next((s for s in subs if s["name"].lower() == beard_name.lower()), None)
    cal = {}
    if beard and "jaw" in name_of and "head" in name_of:
        jaw, head = name_of["jaw"], name_of["head"]
        axis = (POS[head] - POS[jaw]) / np.linalg.norm(POS[head] - POS[jaw])
        proj = np.array([float(np.dot(p - POS[jaw], axis)) for p in beard["P"]])
        pair = [i for i, js in enumerate(beard["J"])
                if len(set(js)) == 2 and set(js) == {jaw, head}]
        if len(pair) >= 100:
            wcal = np.array([decode(beard["J"][i], beard["B"][i], "nibble").get(jaw, 0.0)
                             for i in pair])
            o = np.argsort(proj[pair])
            pps, ws = proj[pair][o], wcal[o]
            nb = 16
            edges = np.linspace(pps.min(), pps.max() + 1e-9, nb + 1)
            cx, my = [], []
            for k in range(nb):
                m = (pps >= edges[k]) & (pps < edges[k + 1])
                if m.sum() >= 20:
                    cx.append(float(pps[m].mean()))
                    my.append(float(ws[m].mean()))
            pred = np.interp(proj, np.array(cx), np.array(my))
            multi = [i for i, js in enumerate(beard["J"]) if len(set(js)) >= 3]
            both = [i for i in multi if {jaw, head} <= set(beard["J"][i])]
            scores = {}
            print("\n   beard (%s): %d proven 2-bone (jaw,head) verts, "
                  "corr(w_jaw, proj) = %.3f" % (beard["name"], len(pair),
                                                np.corrcoef(wcal, proj[pair])[0, 1]))
            print("   %-12s %10s %10s %13s" % ("scheme", "MAE jaw", "corr jaw",
                                               "MAE jaw+head"))
            for sch in CANDIDATES:
                jw = np.array([decode(beard["J"][i], beard["B"][i], sch).get(jaw, 0.0)
                               for i in both])
                hw = np.array([decode(beard["J"][i], beard["B"][i], sch).get(head, 0.0)
                               for i in both])
                scores[sch] = {
                    "mae_jaw": float(np.abs(jw - pred[both]).mean()),
                    "corr_jaw": float(np.corrcoef(jw, pred[both])[0, 1]),
                    "mae_jaw_head": float(np.abs(jw + hw - pred[both]).mean()),
                }
                print("   %-12s %10.4f %10.3f %13.4f"
                      % (sch, scores[sch]["mae_jaw"], scores[sch]["corr_jaw"],
                         scores[sch]["mae_jaw_head"]))
            cal = {"pair_verts": len(pair),
                   "corr_proj": float(np.corrcoef(wcal, proj[pair])[0, 1]),
                   "curve": {"proj": cx, "w_jaw": my}, "scores": scores}
    out["beard_calibration"] = cal

    # ---- 5. deformation, two angles, normalised ------------------------
    print("\n   deformation (p99 stretch and MAD; ratio = 3/4 edges / proven edges):")
    print("   %-12s %-5s %4s %8s %14s %8s"
          % ("scheme", "pose", "deg", "p99", "p99 ratio", ">1.25"))
    deform = {}
    for sch in CANDIDATES:
        deform[sch] = {}
        for joint_name, angles in POSE_ANGLES.items():
            jid = name_of[joint_name]
            moved = set(subtree(parent, jid))
            for deg in angles:
                axis = "y" if joint_name == "jaw" else "z"
                world = rotation(axis, deg, G[jid][:3, 3])
                posed = {j: (world @ G[j] if j in moved else G[j]) for j in G}
                S = {j: posed[j] @ mat4(sk.ibm(j)) for j in posed}
                r34, rp = [], []
                for sub in subs:
                    cls = np.asarray([len(set(x)) for x in sub["J"]])
                    if not (cls >= 3).any():
                        continue
                    P1 = skin(sub["P"], sub["J"], sub["B"], S, sch)
                    ratio = edge_ratios(sub["P"], P1, sub["T"])
                    # edges are stored triangle by triangle: [ab, bc, ca]
                    for k in range(3):
                        a = sub["T"][:, k]
                        b = sub["T"][:, (k + 1) % 3]
                        m = (cls[a] >= 3) | (cls[b] >= 3)
                        r34.append(ratio[k::3][m])
                        rp.append(ratio[k::3][~m])
                r34 = np.concatenate(r34) if r34 else np.array([])
                rp = np.concatenate(rp) if rp else np.array([])
                s34, sp = summarize(r34), summarize(rp)
                key = "%s_%g" % (joint_name, deg)
                deform[sch][key] = {
                    "p99": s34["p99"], "max": s34["max"],
                    "edges_over_1_25": s34["edges_over_1_25"],
                    "mad": s34["mad"],
                    "proven_p99": sp["p99"], "proven_mad": sp["mad"],
                    "ratio_p99": s34["p99"] / sp["p99"] if sp["p99"] else None,
                    "ratio_mad": s34["mad"] / sp["mad"] if sp["mad"] else None,
                }
                d = deform[sch][key]
                print("   %-12s %-5s %4.0f %8.3f %14.2f %8d"
                      % (sch, joint_name, deg, d["p99"], d["ratio_p99"],
                         d["edges_over_1_25"]))
    out["deformation"] = deform
    out["submeshes"] = [s["name"] for s in subs]
    out["_subs"] = subs
    out["_beard"] = beard
    out["_parent"] = parent
    out["_name_of"] = name_of
    out["_G"] = G
    return out


# ---------------------------------------------------------------------------
def _proj_faces(sub, axis_u=1, axis_v=2, size=560, bounds=None):
    P = sub["P"]
    T = sub["T"][:, [0, 2, 1]]
    if bounds is None:
        lo = P.min(axis=0) - 0.5
        hi = P.max(axis=0) + 0.5
    else:
        lo, hi = np.asarray(bounds[0], float), np.asarray(bounds[1], float)
    span = max(hi[axis_u] - lo[axis_u], hi[axis_v] - lo[axis_v]) * 1.08
    sc = (size - 20) / span
    cu = (lo[axis_u] + hi[axis_u]) / 2
    cv = (lo[axis_v] + hi[axis_v]) / 2

    def uv(p):
        return (size / 2 + (p[axis_u] - cu) * sc, size / 2 - (p[axis_v] - cv) * sc)
    return P, T, uv


def _heat(v, lo=0.0, hi=1.0):
    t = min(1.0, max(0.0, (v - lo) / max(1e-9, hi - lo)))
    if t < 0.5:
        u = t / 0.5
        return (int(30 + 200 * u), int(70 + 120 * u), int(220 - 120 * u))
    u = (t - 0.5) / 0.5
    return (int(230 + 25 * u), int(190 - 140 * u), int(100 - 80 * u))


def renders(res, label, outdir):
    """jaw-weight heat map on the beard, per candidate"""
    beard = res["_beard"]
    if beard is None:
        return []
    jaw = res["_name_of"]["jaw"]
    made = []
    for sch in ("nested", "nibble"):
        w = [decode(beard["J"][i], beard["B"][i], sch).get(jaw, 0.0)
             for i in range(len(beard["J"]))]
        size = 560
        P, T, uv = _proj_faces(beard, size=size)
        img = Image.new("RGB", (size + 4, size + 22), (16, 17, 20))
        dr = ImageDraw.Draw(img)
        faces = sorted(((P[t[0], 0] + P[t[1], 0] + P[t[2], 0], t) for t in T),
                       key=lambda x: x[0])
        for _, t in faces:
            dr.polygon([uv(P[t[0]]), uv(P[t[1]]), uv(P[t[2]])],
                       fill=_heat(sum(w[i] for i in t) / 3.0))
        dr.text((6, size + 4), "%s %s: jaw weight" % (label, sch), fill=(225, 225, 225))
        p = outdir / ("w34_%s_%s_jaw.png" % (label, sch))
        img.save(p)
        made.append(p.name)
    return made


def render_deform(res, label, sk, outdir):
    """jaw open 8 deg on the beard, stretch painted per triangle"""
    beard = res["_beard"]
    if beard is None:
        return []
    name_of, G, parent = res["_name_of"], res["_G"], res["_parent"]
    jid = name_of["jaw"]
    moved = set(subtree(parent, jid))
    world = rotation("y", 8.0, G[jid][:3, 3])
    posed = {j: (world @ G[j] if j in moved else G[j]) for j in G}
    made = []
    for sch in ("nested", "nibble"):
        S = {j: posed[j] @ mat4(sk.ibm(j)) for j in posed}
        P1 = skin(beard["P"], beard["J"], beard["B"], S, sch)
        size = 560
        P, T, uv = _proj_faces(beard, size=size)
        ratio = edge_ratios(beard["P"], P1, beard["T"])
        img = Image.new("RGB", (size + 4, size + 22), (16, 17, 20))
        dr = ImageDraw.Draw(img)
        order = sorted(range(len(T)),
                       key=lambda k: P[T[k][0], 0] + P[T[k][1], 0] + P[T[k][2], 0])
        for k in order:
            t = T[k]
            r = max(ratio[3 * k], ratio[3 * k + 1], ratio[3 * k + 2])
            dr.polygon([uv(P1[t[0]]), uv(P1[t[1]]), uv(P1[t[2]])],
                       fill=_heat(abs(r - 1.0), 0.0, 0.2))
        dr.text((6, size + 4), "%s %s: jaw 8 deg, |stretch-1|" % (label, sch),
                fill=(225, 225, 225))
        p = outdir / ("w34_%s_%s_deform.png" % (label, sch))
        img.save(p)
        made.append(p.name)
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args(argv)

    report = {"candidates": list(CANDIDATES), "poses": POSE_ANGLES, "meshes": {}}
    outdir = config.WORK / "rig" / "renders"
    outdir.mkdir(parents=True, exist_ok=True)
    made = []
    for label, (rel, beard_name) in MESHES.items():
        sk = md6skin.load(str(config.EXTRACT / PACKAGE / rel))
        res = analyse(sk, label, beard_name)
        if not a.no_render:
            made += renders(res, label, outdir)
            made += render_deform(res, label, sk, outdir)
        res = {k: v for k, v in res.items() if not k.startswith("_")}
        report["meshes"][label] = res
    report["renders"] = made

    dest = config.WORK / "rig" / "weights34.json"
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print("\nwrote %s" % dest)
    if made:
        print("wrote renders:", ", ".join(made))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
