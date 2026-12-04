#!/usr/bin/env python3
"""rig_pose_check.py -- pose an exported skinned .glb offline and report quality.

Reads the .glb back (not the source mesh), builds the joint globals from the
node hierarchy, applies one world-space rotation to a joint's subtree, skins
**every** skinned mesh with the file's own JOINTS_0 / WEIGHTS_0 /
inverseBindMatrices, and reports:

  * how many vertices moved, and which joints own them (so a jaw pose can be
    checked to move the lips and not, say, the neck);
  * absolute displacement (max / p99, in glTF units and in percent of body
    height);
  * relative edge stretch only on edges longer than `--min-edge` x the median
    edge length of the same mesh.  1 % of the median is still too low here:
    `m_mouth1` contains duplicate-vertex edges at 0.8-6 % of the median, and
    their ratio is meaningless, so the default is 5 % and the excluded count is
    printed.  p99.9 is reported next to p99 for the same reason.

With `--render` it draws all skinned meshes together (front view), so the head
prop is included.

Usage:
    python scripts/rig_pose_check.py out/sebastian_rigged.glb \
        --joint jaw --axis z --deg 12 --render
    python scripts/rig_pose_check.py out/sebastian_rigged.glb \
        --joint l_upperarm --axis z --deg 55 --render --out rig/renders/arm.png
"""
import argparse
import collections
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import validate_character_glb as V  # noqa: E402


def subtree(j, root):
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(j["nodes"][n].get("children", []))
    return out


def skin_mesh(j, b, G, mesh_index, skin_index):
    sk = j["skins"][skin_index]
    ibms = V.read_accessor(j, b, sk["inverseBindMatrices"])
    S = np.stack([G[ni] @ ibms[k].reshape(4, 4).T
                  for k, ni in enumerate(sk["joints"])])
    out = []
    for p in j["meshes"][mesh_index]["primitives"]:
        pos = V.read_accessor(j, b, p["attributes"]["POSITION"]).astype(np.float64)
        JJ = V.read_accessor(j, b, p["attributes"]["JOINTS_0"]).astype(np.int64)
        WW = V.read_accessor(j, b, p["attributes"]["WEIGHTS_0"]).astype(np.float64)
        WW = WW / (65535.0 if j["accessors"][p["attributes"]["WEIGHTS_0"]]
                   ["componentType"] == 5123 else 255.0)
        ph = np.concatenate([pos, np.ones((len(pos), 1))], axis=1)
        acc = np.zeros((len(pos), 4))
        for c in range(4):
            acc += WW[:, c:c + 1] * np.einsum("nij,nj->ni", S[JJ[:, c]], ph)
        T = V.read_accessor(j, b, p["indices"]).astype(np.int64).reshape(-1, 3)
        dom = JJ[np.arange(len(JJ)), WW.argmax(axis=1)]
        out.append({"pos": pos, "skinned": acc[:, :3], "tris": T,
                    "dom": dom, "joint_ids": JJ, "weights": WW, "skin": sk})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb")
    ap.add_argument("--joint", default="jaw")
    ap.add_argument("--axis", choices=["x", "y", "z"], default="z")
    ap.add_argument("--axis-vector", default=None,
                    help="world-space X,Y,Z axis vector; overrides --axis")
    ap.add_argument("--deg", type=float, default=12.0)
    ap.add_argument("--min-edge", type=float, default=0.05,
                    help="ignore edges shorter than this fraction of the median "
                         "(default 5%%; 1%% still lets m_mouth1 duplicate edges in)")
    ap.add_argument("--report-joints", default="head,jaw,neck_center,neck_r_side,"
                                                "neck_l_side,neck_01",
                    help="print moved/total for these joints")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    path = a.glb if os.path.isabs(a.glb) else str(config.WORK / a.glb)
    j, b = V.load(path)
    names = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    if a.joint not in names:
        raise SystemExit("joint %r not in the file" % a.joint)
    G = V.node_globals(j)
    ni = names[a.joint]
    piv = G[ni][:3, 3]
    t = math.radians(a.deg)
    c, s = math.cos(t), math.sin(t)
    R = {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
         "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
         "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[a.axis]
    axis_label = a.axis
    if a.axis_vector:
        try:
            axis = np.asarray([float(x) for x in a.axis_vector.split(",")], dtype=float)
            if axis.shape != (3,) or not np.isfinite(axis).all() or np.linalg.norm(axis) < 1e-12:
                raise ValueError
        except ValueError:
            raise SystemExit("--axis-vector must be three finite comma-separated numbers")
        axis /= np.linalg.norm(axis)
        x, y, z = axis
        K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
        R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
        axis_label = "vector " + ",".join("%.6g" % v for v in axis)
    W = np.eye(4)
    W[:3, :3] = R
    W[:3, 3] = piv - R @ piv
    posed = dict(G)
    moved_nodes = subtree(j, ni)
    for n in moved_nodes:
        posed[n] = W @ G[n]

    mesh_of_skin = {}
    for n in j["nodes"]:
        if "skin" in n and "mesh" in n:
            mesh_of_skin[n["skin"]] = n["mesh"]

    print("%s: %s %.0f deg about %s, subtree of %d nodes"
          % (os.path.basename(path), a.joint, a.deg, axis_label, len(moved_nodes)))

    all_base, all_now = [], []
    report = {}
    for sk_i, sk in enumerate(j["skins"]):
        if sk_i not in mesh_of_skin:
            continue
        mi = mesh_of_skin[sk_i]
        base = skin_mesh(j, b, G, mi, sk_i)
        now = skin_mesh(j, b, posed, mi, sk_i)
        all_base += base
        all_now += now
        name = sk.get("name", str(sk_i))
        joints = [j["nodes"][x].get("name") for x in sk["joints"]]
        nverts = 0
        moved = 0
        disp = []
        ratios = []
        per_joint = collections.Counter()
        trimmed = 0
        total_edges = 0
        for pb, pn in zip(base, now):
            d = np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1)
            disp.append(d)
            mv = d > 1e-4
            nverts += len(d)
            moved += int(mv.sum())
            for k in np.nonzero(mv)[0]:
                per_joint[joints[pb["dom"][k]]] += 1
            T = pb["tris"]
            med = float(np.median(np.linalg.norm(
                pb["skinned"][T[:, 0]] - pb["skinned"][T[:, 1]], axis=1)))
            for k in range(3):
                u, v = T[:, k], T[:, (k + 1) % 3]
                e0 = np.linalg.norm(pb["skinned"][u] - pb["skinned"][v], axis=1)
                e1 = np.linalg.norm(pn["skinned"][u] - pn["skinned"][v], axis=1)
                keep = e0 > a.min_edge * med
                trimmed += int((~keep).sum())
                total_edges += len(e0)
                ratios.append((e1 / np.maximum(e0, 1e-9))[keep])
        disp = np.concatenate(disp)
        r = np.concatenate(ratios) if ratios else np.array([1.0])
        height = 0.726                      # model height in glTF units
        report[name] = {
            "verts": nverts, "moved": moved,
            "disp_max": float(disp.max()), "disp_p99": float(np.percentile(disp, 99)),
            "stretch_max": float(r.max()), "stretch_min": float(r.min()),
            "stretch_p99": float(np.percentile(r, 99)),
            "edges": int(r.size), "edges_over_1_25": int((r > 1.25).sum()),
            "edges_below_0_75": int((r < 0.75).sum()),
            "edges_trimmed": trimmed, "edges_total": total_edges,
            "top_joints": per_joint.most_common(12),
        }
        print("\n%s skin (%d joints)" % (name, len(joints)))
        print("  vertices %d, moved %d" % (nverts, moved))
        print("  displacement: max %.4f (%.1f %% of height), p99 %.4f"
              % (disp.max(), 100 * disp.max() / height,
                 np.percentile(disp, 99)))
        print("  edge stretch (edges > %.1f%% of median %d/%d kept): "
              "min %.2f, max %.2f, p99 %.3f, p99.9 %.3f, >1.25 %d, <0.75 %d"
              % (a.min_edge * 100, r.size, total_edges, r.min(), r.max(),
                 np.percentile(r, 99), np.percentile(r, 99.9),
                 int((r > 1.25).sum()), int((r < 0.75).sum())))
        if per_joint:
            print("  moved vertices by dominant joint: "
                  + ", ".join("%s %d" % kv for kv in per_joint.most_common(8)))
        want = [x.strip() for x in a.report_joints.split(",") if x.strip()]
        want = [w for w in want if w in joints]
        if want:
            line = []
            for w in want:
                k = joints.index(w)
                tot = mv = 0
                for pb, pn in zip(base, now):
                    d = np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1)
                    m = pb["dom"] == k
                    tot += int(m.sum())
                    mv += int((d[m] > 1e-4).sum())
                line.append("%s %d/%d" % (w, mv, tot))
            print("  moved/total for: " + ", ".join(line))

    if a.render:
        render(all_base, all_now, path, a)

    print("\nJSON " + str(report))
    return 0


def render(base, now, path, a):
    """front view of the posed model, all skins together (Y-up)"""
    W, H = 900, 760
    pts = np.concatenate([p["skinned"] for p in now])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = max(hi[1] - lo[1], hi[2] - lo[2]) * 1.15
    sc = (H - 40) / span

    def uv(q):
        u = -(q[2] - (lo[2] + hi[2]) / 2) * sc
        v = (q[1] - (lo[1] + hi[1]) / 2) * sc
        return (W / 2 + u, H / 2 - v)

    img = Image.new("RGB", (W, H), (18, 19, 22))
    dr = ImageDraw.Draw(img)
    faces = []
    for p in now:
        Q = p["skinned"]
        T = p["tris"]
        N = np.cross(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]])
        ln = np.maximum(np.linalg.norm(N, axis=1), 1e-12)
        N = N / ln[:, None]
        for k in range(len(T)):
            faces.append((float(Q[T[k, 0], 0] + Q[T[k, 1], 0] + Q[T[k, 2], 0]),
                          Q[T[k, 0]], Q[T[k, 1]], Q[T[k, 2]], N[k]))
    faces.sort(key=lambda f: f[0])
    light = np.array([0.55, -0.25, 0.75])
    light /= np.linalg.norm(light)
    for _, p0, p1, p2, n in faces:
        col = int(46 + 110 * abs(float(n @ light)))
        dr.polygon([uv(p0), uv(p1), uv(p2)], fill=(col, col + 2, col + 6))
    dr.text((8, 8), "%s  %s %.0f deg  (%d meshes)"
            % (os.path.basename(path), a.joint, a.deg, len(now)),
            fill=(235, 235, 235))
    out = a.out or str(config.WORK / "rig" / "renders" / "pose_check.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    print("wrote", out)


if __name__ == "__main__":
    raise SystemExit(main())
