#!/usr/bin/env python3
"""rig_tiebreak.py -- settle the ambiguous parent links with a pose test.

`hierarchy.json` marks seven links as ambiguous (stage 2).  For each one this
script builds two hierarchies that differ only in that joint's parent, poses one
joint, and measures the deformation of the edges that touch the ambiguous
joint's region.  The parent with the smaller stretch wins.

Scoring: only edges with at least one endpoint dominated by a joint that the
pose moves are counted, and only if the bind length is above a floor (the mouth
cards contain duplicate-vertex edges).  Two numbers are compared: p99 relative
stretch and mean absolute deviation from 1; A wins if both are not worse.

    python scripts/rig_tiebreak.py            # report only
    python scripts/rig_tiebreak.py --apply    # write the winners into hierarchy.json

Outputs `rig/tiebreak.json`; with `--apply` the changed links get
`"source": "tiebreak"` in `rig/hierarchy.json`.
"""
import argparse
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
BODY = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
HEAD = "characters/pl/pl0010/model/pl0010_ng.md6mesh"

# joint, current parent, alternative parent, pose joint, axis, degrees, meshes
CASES = [
    ("r_ripcorner", "head", "jaw", "jaw", "y", 12.0, ("body", "head")),
    ("l_ripcorner", "head", "jaw", "jaw", "y", 12.0, ("body", "head")),
    ("r_riptop", "head", "jaw", "jaw", "y", 12.0, ("body", "head")),
    ("l_riptop", "head", "jaw", "jaw", "y", 12.0, ("body", "head")),
    ("riptop", "head", "jaw", "jaw", "y", 12.0, ("body",)),
    ("r_backstrap_02", "spine_02", "r_backstrap_01", "r_backstrap_01", "y", 20.0, ("body",)),
    ("bn_vestbackbelt", "spine_01", "pelvis", "spine_01", "y", 20.0, ("body",)),
    ("r_sup_forearm_01", "r_forearm", "r_hand", "r_hand", "z", 60.0, ("body",)),
    ("l_sup_forearm_01", "l_forearm", "l_hand", "l_hand", "z", 60.0, ("body",)),
    ("r_backstrap_01", "spine_02", "r_shoulder", "head", "y", 30.0, ("body",)),
    ("l_backstrap", "spine_02", "l_shoulder", "head", "y", 30.0, ("body",)),
    ("bn_backholsterring", "l_backstrap", "spine_02", "l_backstrap", "y", 20.0, ("body",)),
    ("neck_center", "jaw", "head", "jaw", "y", 12.0, ("head",)),
    ("neck_r_side", "jaw", "head", "jaw", "y", 12.0, ("head",)),
    ("neck_l_side", "jaw", "head", "jaw", "y", 12.0, ("head",)),
]


def mat4(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def decode_arrays(J, B):
    """(n,4) joint ids and weights for every vertex, nested decode."""
    n = len(J)
    jj = np.zeros((n, 4), dtype=np.int64)
    ww = np.zeros((n, 4), dtype=np.float64)
    for i, (js, b) in enumerate(zip(J, B)):
        d = len(set(js))
        h = (b >> 4) / 16.0
        l = (b & 15) / 16.0
        if d == 1:
            pairs = [(js[0], 1.0)]
        elif d == 2:
            pairs = [(js[0], 1.0 - h), (js[1], h)]
        else:
            pairs = [(js[0], (1 - l) * (1 - h)), (js[1], (1 - l) * h),
                     (js[2], l * (1 - h)), (js[3], l * h)]
        acc = {}
        for k, w in pairs:
            if w > 1e-9:
                acc[k] = acc.get(k, 0.0) + w
        s = sum(acc.values())
        items = sorted(acc.items(), key=lambda x: -x[1])[:4]
        for c, (j, w) in enumerate(items):
            jj[i, c] = j
            ww[i, c] = w / s
    return jj, ww


def load_meshes():
    out = {}
    for label, rel in (("body", BODY), ("head", HEAD)):
        sk = md6skin.load(str(config.EXTRACT / PACKAGE / rel))
        ids = [j for j in sk.slots if not sk.is_padding(j)]
        lut = np.zeros(max(ids) + 1, dtype=np.int64)     # 0 = unused slot
        for i, j in enumerate(ids):
            lut[j] = i
        G = np.stack([np.linalg.inv(mat4(sk.ibm(j))) for j in ids])
        subs = []
        for s in sk.subs:
            T = np.asarray(list(s.triangles()), dtype=np.int64)
            if len(T) == 0:
                continue
            J = [tuple(js) for js in s.joints]
            jj, ww = decode_arrays(J, list(s.skin_raw))
            jj = lut[jj]
            subs.append({"name": s.name,
                         "P": np.asarray([v[:3] for v in s.verts], dtype=np.float64),
                         "T": T, "jj": jj, "ww": ww,
                         "dom": jj[np.arange(len(jj)), ww.argmax(axis=1)]})
        out[label] = {"sk": sk, "ids": ids, "G": G, "subs": subs,
                      "id_of": {sk.name(j): j for j in ids},
                      "pos": {sk.name(j): np.array(sk.position(j)) for j in ids}}
    return out


def measure(meshes, labels, parent, pose_name, axis, deg, focus=None, floor=1e-4):
    """stretch on edges touching the moved subtree, per mesh"""
    res = {}
    for label in labels:
        m = meshes[label]
        ids = m["ids"]
        G = m["G"]
        name_of = {v: k for k, v in m["id_of"].items()}
        kids = defaultdict(list)
        for c, p in parent.items():
            if p is not None and c in m["id_of"].values() and p in m["id_of"].values():
                kids[p].append(c)
        if pose_name not in m["id_of"]:
            continue
        jid = m["id_of"][pose_name]
        moved, stack = set(), [jid]
        while stack:
            n = stack.pop()
            moved.add(n)
            stack.extend(kids[n])
        piv = G[ids.index(jid)][:3, 3]
        t = math.radians(deg)
        cc, ss = math.cos(t), math.sin(t)
        R = {"y": np.array([[cc, 0, ss], [0, 1, 0], [-ss, 0, cc]]),
             "z": np.array([[cc, -ss, 0], [ss, cc, 0], [0, 0, 1]])}[axis]
        W = np.eye(4)
        W[:3, :3] = R
        W[:3, 3] = piv - R @ piv
        pose = np.stack([(W @ G[i] if ids[i] in moved else G[i]) for i in range(len(ids))])
        ibms = np.stack([mat4(m["sk"].ibm(j)) for j in ids])
        S = pose @ ibms
        mv = np.array([ids[i] in moved for i in range(len(ids))])
        # restrict the comparison to the ambiguous joint's own region: the same
        # edge set under both candidate parents, so A and B are paired
        if focus is not None and focus in m["id_of"]:
            fid = m["id_of"][focus]
            fsub, stack = set(), [fid]
            while stack:
                n = stack.pop()
                fsub.add(n)
                stack.extend(kids[n])
            fmask = np.array([ids[i] in fsub for i in range(len(ids))])
        else:
            fmask = None
        r = []
        for sub in m["subs"]:
            # edges touching the focus region, whether or not it moves: the
            # seam is what differs between the two candidate parents
            near = fmask[sub["dom"]] if fmask is not None else mv[sub["dom"]]
            if not near.any():
                continue
            Ww = sub["ww"]
            ph = np.concatenate([sub["P"], np.ones((len(sub["P"]), 1))], axis=1)
            acc = np.zeros((len(sub["P"]), 4))
            for c in range(4):
                acc += Ww[:, c:c + 1] * np.einsum("nij,nj->ni", S[sub["jj"][:, c]], ph)
            Q = acc[:, :3]
            T = sub["T"]
            for k in range(3):
                u, v = T[:, k], T[:, (k + 1) % 3]
                sel = near[u] | near[v]
                if not sel.any():
                    continue
                e0 = np.linalg.norm(sub["P"][u] - sub["P"][v], axis=1)
                e1 = np.linalg.norm(Q[u] - Q[v], axis=1)
                keep = sel & (e0 > floor)
                if keep.any():
                    r.append(e1[keep] / e0[keep])
        r = np.concatenate(r) if r else np.array([1.0])
        res[label] = {"edges": int(r.size), "p99": float(np.percentile(r, 99)),
                      "p999": float(np.percentile(r, 99.9)),
                      "mad": float(np.mean(np.abs(r - 1.0))),
                      "over_1_05": int((r > 1.05).sum())}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)

    hpath = config.WORK / "rig" / "hierarchy.json"
    hier = json.load(open(hpath, encoding="utf-8"))
    parent_by_name = {n: j["parent"] for n, j in hier["joints"].items()}
    meshes = load_meshes()
    # one id-space for the parent map (the body's ids; the head prop shares the
    # names, and `measure` translates per mesh)
    base = {}
    for n, p in parent_by_name.items():
        if n in meshes["body"]["id_of"] and p in meshes["body"]["id_of"]:
            base[meshes["body"]["id_of"][n]] = meshes["body"]["id_of"][p]

    out = {"cases": {}, "applied": bool(a.apply)}
    print("%-20s %-14s %-14s %8s %8s %11s  %s"
          % ("joint", "current", "alternative", "p99 A", "p99 B", "mad A/B", "verdict"))
    changed = 0
    for (joint, cur, alt, pose, axis, deg, labels) in CASES:
        if parent_by_name.get(joint) != cur:
            print("%-20s skipped: hierarchy has %r" % (joint, parent_by_name.get(joint)))
            continue
        res = {}
        for tag, pname in (("A", cur), ("B", alt)):
            pm = dict(base)
            if joint in meshes["body"]["id_of"] and pname in meshes["body"]["id_of"]:
                pm[meshes["body"]["id_of"][joint]] = meshes["body"]["id_of"][pname]
            res[tag] = measure(meshes, labels, pm, pose, axis, deg, focus=joint)
        p99 = {t: float(np.mean([v["p99"] for v in res[t].values()])) for t in res}
        mad = {t: float(np.mean([v["mad"] for v in res[t].values()])) for t in res}
        # only move when B is clearly better: >=5 % lower p99 and >=1e-3 mad
        better = (p99["B"] < p99["A"] * 0.95) and (mad["B"] < mad["A"] - 1e-3)
        win = "B" if better else "A"
        verdict = ("keep %s" % cur if win == "A"
                   else "move to %s (%.0f%% p99, mad %.1e -> %.1e)"
                   % (alt, 100 * (1 - p99["B"] / max(p99["A"], 1e-9)),
                      mad["A"], mad["B"]))
        print("%-20s %-14s %-14s %8.4f %8.4f %5.2e/%5.2e  %s"
              % (joint, cur, alt, p99["A"], p99["B"], mad["A"], mad["B"], verdict))
        out["cases"][joint] = {"current": cur, "alternative": alt, "pose": pose,
                               "axis": axis, "deg": deg, "result": res,
                               "p99": p99, "mad": mad,
                               "significant": bool(better),
                               "winner": alt if win == "B" else cur}
        if win == "B":
            parent_by_name[joint] = alt
            changed += 1

    dest = config.WORK / "rig" / "tiebreak.json"
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\n%d of %d links move; wrote %s" % (changed, len(CASES), dest))

    if a.apply and changed:
        for n, j in hier["joints"].items():
            c = out["cases"].get(n)
            if c and c["winner"] != c["current"]:
                j["parent"] = c["winner"]
                j["source"] = j["evidence"] = "tiebreak"
        for link in hier["links"]:
            c = out["cases"].get(link["joint"])
            if c and c["winner"] != c["current"]:
                link["parent"] = c["winner"]
                link["source"] = link["evidence"] = "tiebreak"
        with open(hpath, "w", encoding="utf-8") as fh:
            json.dump(hier, fh, indent=1)
        print("applied to %s" % hpath)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
