#!/usr/bin/env python3
"""compare_dance_helpers.py -- old vs data-driven helper rule on the dance bake.

Samples the `dance` and `dance_inplace` clips of two baked GLBs (the previous
FOLLOW/TWIST bake and the new `expressions`-table bake), skins both with their
own JOINTS_0 / WEIGHTS_0 / inverseBindMatrices, and reports the skin difference
and edge-stretch numbers.  It does not modify either file.

Usage:
    python scripts/compare_dance_helpers.py \
        --old <work>/helper_drivers/sebastian_dance_old.glb \
        --new <work>/out/sebastian_dance.glb \
        --frames 40 --out <work>/renders/helper_rules/dance_metrics.json
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
config.add_map_scripts_to_path()
import rig_pose_check as P  # noqa: E402
import validate_character_glb as V  # noqa: E402

HELPERS = [
    "l_sup_upperarm_00", "l_sup_upperarm_01", "l_sup_elbow", "l_sup_knee",
    "l_sup_forearm_00", "l_sup_forearm_01", "l_sleeve",
    "r_sup_upperarm_00", "r_sup_upperarm_01", "r_sup_elbow", "r_sup_knee",
    "r_sup_forearm_00", "r_sup_forearm_01", "r_sleeve",
]


def rot(m):
    s = np.linalg.norm(m[:3, :3], axis=0)
    return m[:3, :3] / np.maximum(s, 1e-12)


def local_from_trs(n):
    m = np.eye(4)
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        m[:3, :3] = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    if "scale" in n:
        m[:3, :3] = m[:3, :3] @ np.diag(n["scale"])
    if "translation" in n:
        m[:3, 3] = n["translation"]
    return m


class Dance:
    def __init__(self, path):
        self.j, self.b = V.load(str(path))
        self.names = {n.get("name"): i for i, n in enumerate(self.j["nodes"])}
        self.parent = {}
        for i, n in enumerate(self.j["nodes"]):
            for c in n.get("children", []):
                self.parent[c] = i
        self.G0 = V.node_globals(self.j)
        self.skins = {}
        for n in self.j["nodes"]:
            if "skin" in n and "mesh" in n:
                self.skins[n["skin"]] = n["mesh"]
        self.base = {}
        for si, mi in self.skins.items():
            prims = P.skin_mesh(self.j, self.b, self.G0, mi, si)
            for p in prims:
                p["skin_index"] = si
            self.base[si] = prims
        self.joint_names = {
            si: [self.j["nodes"][x].get("name", "") for x in sk["joints"]]
            for si, sk in enumerate(self.j["skins"])}

    def globals(self, frame, anim_name):
        anim = next(a for a in self.j["animations"] if a["name"] == anim_name)
        channels = anim["channels"]
        samplers = anim["samplers"]
        L = [local_from_trs(n) for n in self.j["nodes"]]
        for ch in channels:
            node = ch["target"]["node"]
            path = ch["target"]["path"]
            sm = samplers[ch["sampler"]]
            vals = V.read_accessor(self.j, self.b, sm["output"])
            k = min(frame, len(vals) - 1)
            if path == "rotation":
                x, y, z, w = vals[k]
                self.j["nodes"][node]["rotation"] = [float(x), float(y), float(z), float(w)]
            elif path == "translation":
                self.j["nodes"][node]["translation"] = [float(v) for v in vals[k]]
            elif path == "scale":
                self.j["nodes"][node]["scale"] = [float(v) for v in vals[k]]
        L = [local_from_trs(n) for n in self.j["nodes"]]
        G = [None] * len(self.j["nodes"])

        def walk(i):
            G[i] = (G[self.parent[i]] if i in self.parent else np.eye(4)) @ L[i]
            for c in self.j["nodes"][i].get("children", []):
                walk(c)

        for r in self.j["scenes"][0]["nodes"]:
            walk(r)
        return G


def skinned(d, G):
    out = []
    for si, mi in sorted(d.skins.items()):
        prims = P.skin_mesh(d.j, d.b, dict(enumerate(G)), mi, si)
        for p in prims:
            p["skin_index"] = si
        out.extend(prims)
    return out


def pool_metrics(d, now, G_now):
    disp, ratios, sleeve, rigid, helper = [], [], [], [], []
    helper_top = []
    moved = 0
    for prim_i, (pb, pn) in enumerate(zip([p for si in sorted(d.base) for p in d.base[si]], now)):
        si = pb["skin_index"]
        names = d.joint_names[si]
        dd = np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1)
        disp.append(dd)
        moved += int((dd > 1e-4).sum())
        dom = np.asarray([names[k] for k in pb["dom"]])
        T = pb["tris"]
        e0 = np.stack([np.linalg.norm(pb["skinned"][T[:, k]] - pb["skinned"][T[:, (k + 1) % 3]], axis=1)
                       for k in range(3)], axis=1)
        e1 = np.stack([np.linalg.norm(pn["skinned"][T[:, k]] - pn["skinned"][T[:, (k + 1) % 3]], axis=1)
                       for k in range(3)], axis=1)
        med = float(np.median(e0))
        keep = e0 > 0.05 * med
        rr = e1 / np.maximum(e0, 1e-9)
        ratios.append(rr[keep])
        sm = np.isin(dom, ["l_sleeve", "r_sleeve"])
        em = np.stack([sm[T[:, k]] & sm[T[:, (k + 1) % 3]] for k in range(3)], axis=1) & keep
        if em.any():
            sleeve.append(rr[em])
        hm = np.isin(dom, HELPERS)
        hem = np.stack([hm[T[:, k]] & hm[T[:, (k + 1) % 3]] for k in range(3)], axis=1) & keep
        if hem.any():
            helper.append(rr[hem])
            for tri_i in range(len(T)):
                for edge_i in range(3):
                    if not hem[tri_i, edge_i]:
                        continue
                    u, v = int(T[tri_i, edge_i]), int(T[tri_i, (edge_i + 1) % 3])
                    helper_top.append({
                        "ratio": float(rr[tri_i, edge_i]),
                        "bind_length": float(e0[tri_i, edge_i]),
                        "dominant": [str(dom[u]), str(dom[v])],
                        "vertices": [u, v],
                        "primitive": prim_i,
                        "skin": int(pb["skin_index"]),
                        "bind_positions": [pb["skinned"][u].tolist(),
                                           pb["skinned"][v].tolist()],
                        "posed_positions": [pn["skinned"][u].tolist(),
                                            pn["skinned"][v].tolist()],
                    })
        for jn in ("l_sleeve", "r_sleeve"):
            mask = dom == jn
            if not mask.any():
                continue
            fi = d.names[jn[0] + "_forearm"]
            Wf, Pf = rot(G_now[fi]), G_now[fi][:3, 3]
            local = d.G0[fi][:3, :3].T @ (pb["skinned"][mask] - d.G0[fi][:3, 3]).T
            expected = (Pf + (Wf @ local).T)
            rigid.append(np.linalg.norm(pn["skinned"][mask] - expected, axis=1))
    D = np.concatenate(disp)
    R = np.concatenate(ratios)
    S = np.concatenate(sleeve) if sleeve else np.array([1.0])
    Hh = np.concatenate(helper) if helper else np.array([1.0])
    RG = np.concatenate(rigid) if rigid else np.array([0.0])
    return {
        "vertices": int(len(D)), "moved": int(moved),
        "disp_p99": float(np.percentile(D, 99)), "disp_max": float(D.max()),
        "stretch_p99": float(np.percentile(R, 99)), "stretch_p999": float(np.percentile(R, 99.9)),
        "stretch_max": float(R.max()), "edges_over_1_25": int((R > 1.25).sum()),
        "sleeve_stretch_p99": float(np.percentile(S, 99)),
        "sleeve_stretch_max": float(S.max()), "sleeve_edges_over_1_25": int((S > 1.25).sum()),
        "sleeve_rigid_p99": float(np.percentile(RG, 99)), "sleeve_rigid_max": float(RG.max()),
        "helper_stretch_p99": float(np.percentile(Hh, 99)),
        "helper_stretch_max": float(Hh.max()),
        "helper_worst": sorted(helper_top, key=lambda r: -r["ratio"])[:10],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", default="helper_drivers/sebastian_dance_old.glb")
    ap.add_argument("--new", default="out/sebastian_dance.glb")
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--out", default="renders/helper_rules/dance_metrics.json")
    a = ap.parse_args()
    old_path = Path(a.old) if os.path.isabs(a.old) else config.WORK / a.old
    new_path = Path(a.new) if os.path.isabs(a.new) else config.WORK / a.new
    dold, dnew = Dance(old_path), Dance(new_path)
    anim = next(a for a in dold.j["animations"] if a["name"] == "dance")
    nframes = V.read_accessor(dold.j, dold.b, anim["samplers"][0]["input"]).shape[0]
    frames = np.linspace(0, nframes - 1, a.frames).round().astype(int)
    report = {"old": str(old_path), "new": str(new_path),
              "frames": [int(x) for x in frames], "clips": {}}
    for clip in ("dance", "dance_inplace"):
        all_new, all_old, diff = [], [], []
        worst = {"frames": []}
        for f in frames:
            Go = dold.globals(int(f), clip)
            Gn = dnew.globals(int(f), clip)
            po = skinned(dold, Go)
            pn = skinned(dnew, Gn)
            mo = pool_metrics(dold, po, Go)
            mn = pool_metrics(dnew, pn, Gn)
            for row in mn["helper_worst"]:
                row["frame"] = int(f)
                row["clip"] = clip
            all_old.append(mo)
            all_new.append(mn)
            dd = np.concatenate([
                np.linalg.norm(a["skinned"] - b["skinned"], axis=1)
                for a, b in zip(pn, po)])
            diff.append(dd)
            worst["frames"].append({
                "frame": int(f), "skin_delta_max": float(dd.max()),
                "new_stretch_max": all_new[-1]["stretch_max"],
                "old_stretch_max": all_old[-1]["stretch_max"]})
        D = np.concatenate(diff)
        def agg(rows, key):
            vals = np.array([r[key] for r in rows], float)
            return {"max": float(vals.max()), "median": float(np.median(vals))}
        report["clips"][clip] = {
            "skin_delta_p99": float(np.percentile(D, 99)),
            "skin_delta_max": float(D.max()),
            "skin_delta_vertex_frames": int((D > 1e-4).sum()),
            "skin_delta_vertices_per_frame_mean": float((D > 1e-4).reshape(len(frames), -1).sum(1).mean()),
            "new": {k: agg(all_new, k) for k in
                    ("stretch_max", "stretch_p99", "sleeve_stretch_max",
                     "sleeve_stretch_p99", "sleeve_rigid_max",
                     "helper_stretch_max", "helper_stretch_p99")},
            "old": {k: agg(all_old, k) for k in
                    ("stretch_max", "stretch_p99", "sleeve_stretch_max",
                     "sleeve_stretch_p99", "sleeve_rigid_max",
                     "helper_stretch_max", "helper_stretch_p99")},
            "new_edges_over_1_25_sum": int(sum(r["edges_over_1_25"] for r in all_new)),
            "old_edges_over_1_25_sum": int(sum(r["edges_over_1_25"] for r in all_old)),
            "worst_delta_frame": max(worst["frames"], key=lambda x: x["skin_delta_max"]),
            "helper_worst": sorted(
                [r for row in all_new for r in row["helper_worst"]],
                key=lambda r: -r["ratio"])[:20],
            "helper_worst_by_frame": [
                {"frame": int(f), "max": float(max(
                    [r["ratio"] for r in row["helper_worst"]] or [1.0]))}
                for f, row in zip(frames, all_new)],
            "helper_frames_above": {
                str(t): int(sum(1 for row in all_new
                                if row["helper_stretch_max"] > t))
                for t in (2.0, 5.0, 10.0)},
        }
    out = Path(a.out) if os.path.isabs(a.out) else config.WORK / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("old", old_path)
    print("new", new_path)
    for clip, row in report["clips"].items():
        print("\n%s (%d sampled frames)" % (clip, len(frames)))
        print("  new-vs-old skin delta: max %.5f  p99 %.5f  mean moved/frame %.1f"
              % (row["skin_delta_max"], row["skin_delta_p99"],
                 row["skin_delta_vertices_per_frame_mean"]))
        for v in ("new", "old"):
            n = row[v]
            print("  %s: stretch max %.3f (med of frame max %.3f)  p99 %.3f  "
                  "sleeve max %.2f p99 %.2f  rigid %.4f  helper max %.2f p99 %.2f  "
                  ">1.25 sum %d"
                  % (v, n["stretch_max"]["max"], n["stretch_max"]["median"],
                     n["stretch_p99"]["max"], n["sleeve_stretch_max"]["max"],
                     n["sleeve_stretch_p99"]["max"],
                     n["sleeve_rigid_max"]["max"], n["helper_stretch_max"]["max"],
                     n["helper_stretch_p99"]["max"],
                     row[v + "_edges_over_1_25_sum"]))
        print("  helper >2/5/10 frames: %s" % row["helper_frames_above"])
        for w in row["helper_worst"][:5]:
            print("    frame %d  %.3f  %s  bind %.5f  prim %d  verts %s"
                  % (w["frame"], w["ratio"], "+".join(w["dominant"]),
                     w["bind_length"], w["primitive"], w["vertices"]))
    print("\nwritten:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
