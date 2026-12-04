#!/usr/bin/env python3
"""Quantitatively compare old and stored-hierarchy GLBs in identical world poses.

Pose axes are anchored to the old export's bind frame, then reused unchanged
for both files. Region figures use dominant JOINTS_0 influence as a practical
proxy; they are not anatomical segmentation.

Usage: python scripts/compare_pose_exports.py [--old out/sebastian_rigged.glb]
       [--new out/sebastian_rigged_stored.glb] [--out renders/stored/pose_metrics.json]
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config
config.add_map_scripts_to_path()
import rig_pose_check as P
import validate_character_glb as V


def unit(v):
    return np.asarray(v, float) / np.linalg.norm(v)


def rodrigues(axis, deg):
    x, y, z = unit(axis)
    t = math.radians(deg)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)


def pose_data(path, poses):
    j, b = V.load(path)
    names = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    G = V.node_globals(j)
    skin_nodes = {}
    for nd in j["nodes"]:
        if "skin" in nd and "mesh" in nd:
            skin_nodes[nd["skin"]] = nd["mesh"]
    base = {}
    for si, mi in skin_nodes.items():
        base[si] = P.skin_mesh(j, b, G, mi, si)
    outputs = {}
    for pose_name, (joint, axis, deg) in poses.items():
        root = names[joint]
        piv = G[root][:3, 3]
        R = rodrigues(axis, deg)
        W = np.eye(4)
        W[:3, :3] = R
        W[:3, 3] = piv - R @ piv
        posed = dict(G)
        moved_nodes = P.subtree(j, root)
        moved_joint_names = {j["nodes"][n].get("name", "") for n in moved_nodes}
        for n in moved_nodes:
            posed[n] = W @ G[n]
        rows = {}
        for si, mi in skin_nodes.items():
            now = P.skin_mesh(j, b, posed, mi, si)
            joint_names = [j["nodes"][n].get("name", "") for n in j["skins"][si]["joints"]]
            rows[j["skins"][si].get("name", str(si))] = summarize(
                base[si], now, joint_names, axis, piv, moved_joint_names)
        outputs[pose_name] = rows
    return outputs


def summarize(base, now, joint_names, axis, pivot, moved_joint_names):
    # Anatomical region masks are deliberately explicit dominant-joint proxies.
    groups = {
        "face": lambda n: bool(re.search(r"(^|_)(head|jaw|eye|nose|mouth|lip|tongue|ear|brow|cheek)(_|$)", n)),
        "collar": lambda n: bool(re.search(r"(^|_)(neck|clavicle|shoulder)(_|$)", n)),
        "sleeve": lambda n: bool(re.search(r"(^|_)(upperarm|shoulder)(_|$)", n)),
        "forearm": lambda n: bool(re.search(r"(^|_)(forearm|hand|thumb|index|middle|ring|pinky)(_|$)", n)),
        "forearm_helper": lambda n: "sup_forearm" in n,
    }
    disp_all, r_all, vertex_rows, edge_rows = [], [], [], []
    group_values = {k: {"disp": [], "ratios": [], "vertices": 0, "moved": 0, "stationary": 0} for k in groups}
    moved_by_joint = {}
    stationary_by_joint = {}
    stationary_face_weights = []
    total_edges = trimmed = 0
    for pb, pn in zip(base, now):
        d = np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1)
        disp_all.append(d)
        dominant = np.asarray([joint_names[k] for k in pb["dom"]])
        face_joint_ids = {i for i, n in enumerate(joint_names)
                          if re.search(r"(^|_)(head|jaw|eye|nose|mouth|lip|tongue|ear|brow|cheek)(_|$)", n)}
        face_weight = np.zeros(len(d), float)
        for influence in range(pb["joint_ids"].shape[1]):
            ids = pb["joint_ids"][:, influence]
            face_weight += pb["weights"][:, influence] * np.isin(ids, list(face_joint_ids))
        statmask = d <= 1e-4
        stationary_face_weights.extend(face_weight[statmask].tolist())
        for joint_name in np.unique(dominant):
            mask = dominant == joint_name
            item = moved_by_joint.setdefault(str(joint_name), {"vertices": 0, "moved": 0, "max_displacement": 0.0})
            item["vertices"] += int(mask.sum())
            item["moved"] += int((d[mask] > 1e-4).sum())
            item["max_displacement"] = max(item["max_displacement"], float(d[mask].max()))
            stat = stationary_by_joint.setdefault(str(joint_name), {
                "vertices": 0, "stationary": 0, "dominant_joint_in_pose_subtree": str(joint_name) in moved_joint_names,
                "max_stationary_displacement": 0.0, "axis_radii": [],
                "displacement_max": 0.0})
            stationary = d[mask] <= 1e-4
            rel = pb["skinned"][mask] - pivot
            radius = np.linalg.norm(rel - np.outer(rel @ axis, axis), axis=1)
            stat["vertices"] += int(mask.sum())
            stat["stationary"] += int(stationary.sum())
            stat["max_stationary_displacement"] = max(
                stat["max_stationary_displacement"],
                float(d[mask][stationary].max()) if stationary.any() else 0.0)
            stat["displacement_max"] = max(stat["displacement_max"], float(d[mask].max()))
            if stationary.any():
                stat["axis_radii"].extend(radius[stationary].tolist())
        T = pb["tris"]
        e0 = np.stack([np.linalg.norm(pb["skinned"][T[:, k]] - pb["skinned"][T[:, (k+1)%3]], axis=1) for k in range(3)], axis=1)
        e1 = np.stack([np.linalg.norm(pn["skinned"][T[:, k]] - pn["skinned"][T[:, (k+1)%3]], axis=1) for k in range(3)], axis=1)
        med = float(np.median(e0))
        keep = e0 > 0.05 * med
        ratios = e1 / np.maximum(e0, 1e-9)
        r_all.append(ratios[keep])
        vertex_rows.extend((float(dv), str(dominant[k]), int(k)) for k, dv in enumerate(d))
        for tri_i, tri in enumerate(T):
            for edge_i in range(3):
                if keep[tri_i, edge_i]:
                    u, v = int(tri[edge_i]), int(tri[(edge_i + 1) % 3])
                    edge_rows.append((float(ratios[tri_i, edge_i]), float(e0[tri_i, edge_i]),
                                      str(dominant[u]), str(dominant[v]), u, v))
        trimmed += int((~keep).sum())
        total_edges += int(e0.size)
        for key, match in groups.items():
            mask = np.asarray([match(n) for n in dominant])
            g = group_values[key]
            g["disp"].append(d[mask])
            g["vertices"] += int(mask.sum())
            g["moved"] += int((d[mask] > 1e-4).sum())
            g["stationary"] += int((d[mask] <= 1e-4).sum())
            # Count only edges whose two ends are both dominated by the group.
            emask = np.stack([mask[T[:, k]] & mask[T[:, (k+1)%3]] for k in range(3)], axis=1) & keep
            g["ratios"].append(ratios[emask])
    D = np.concatenate(disp_all)
    R = np.concatenate(r_all)
    def stats(d, r):
        d = np.concatenate(d) if d and any(len(x) for x in d) else np.array([0.0])
        r = np.concatenate(r) if r and any(len(x) for x in r) else np.array([1.0])
        return {"vertices": int(len(d)), "moved_vertices": int((d > 1e-4).sum()),
                "disp_p99": float(np.percentile(d, 99)), "disp_p999": float(np.percentile(d, 99.9)),
                "disp_max": float(d.max()), "edge_count": int(len(r)),
                "stretch_p99": float(np.percentile(r, 99)), "stretch_p999": float(np.percentile(r, 99.9)),
                "stretch_max": float(r.max()), "edges_over_1_25": int((r > 1.25).sum())}
    out = stats([D], [R])
    out["edges_trimmed_below_5pct_median"] = trimmed
    out["edges_total"] = total_edges
    out["moved_vertices_by_dominant_joint"] = moved_by_joint
    for stat in stationary_by_joint.values():
        radii = np.asarray(stat.pop("axis_radii"), float)
        stat["axis_radius_median"] = float(np.median(radii)) if len(radii) else None
        stat["axis_radius_max"] = float(radii.max()) if len(radii) else None
    out["stationary_vertices_by_dominant_joint"] = stationary_by_joint
    out["stationary_vertices_by_dominant_joint_name"] = {
        name: row["stationary"] for name, row in stationary_by_joint.items() if row["stationary"]}
    sfw = np.asarray(stationary_face_weights, float)
    out["stationary_face_influence"] = {
        "stationary_vertices": int(len(sfw)),
        "with_any_face_joint_weight_gt_1e-4": int((sfw > 1e-4).sum()),
        "with_face_joint_weight_over_half": int((sfw > 0.5).sum()),
        "max_face_joint_weight": float(sfw.max()) if len(sfw) else 0.0,
        "median_face_joint_weight": float(np.median(sfw)) if len(sfw) else 0.0,
    }
    out["largest_displacement_vertices"] = [
        {"displacement": d, "dominant_joint": n, "vertex_index_within_primitive": i}
        for d, n, i in sorted(vertex_rows, reverse=True)[:10]]
    out["largest_edge_stretches"] = [
        {"stretch_ratio": r, "bind_edge_length": l, "dominant_joints": [a, b],
         "vertex_indices_within_primitive": [u, v]}
        for r, l, a, b, u, v in sorted(edge_rows, reverse=True)[:10]]
    out["dominant_joint_region_proxies"] = {}
    for key, val in group_values.items():
        out["dominant_joint_region_proxies"][key] = stats(val["disp"], val["ratios"])
        out["dominant_joint_region_proxies"][key]["stationary_vertices"] = val["stationary"]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old", default="out/sebastian_rigged.glb")
    ap.add_argument("--new", default="out/sebastian_rigged_stored.glb")
    ap.add_argument("--out", default="renders/stored/pose_metrics.json")
    a = ap.parse_args()
    old_path = str(config.WORK / a.old) if not os.path.isabs(a.old) else a.old
    new_path = str(config.WORK / a.new) if not os.path.isabs(a.new) else a.new
    j, _ = V.load(old_path)
    names = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    G = V.node_globals(j)
    forearm = names["l_forearm"]
    hand = names["l_hand"]
    wrist_axis = unit(G[hand][:3, 3] - G[forearm][:3, 3])
    head = names["head"]
    head_axes = G[head][:3, :3]
    yaw_axis = unit(head_axes @ np.array([0, 0, -1.0]))
    # Select pitch sign by testing which X direction moves the nose downward.
    nose = G[names["nose_center"]][:3, 3]
    pivot = G[head][:3, 3]
    pitch_axis = unit(head_axes @ np.array([1.0, 0, 0]))
    test = rodrigues(pitch_axis, 1.0) @ (nose - pivot) + pivot
    if test[1] > nose[1]:
        pitch_axis = -pitch_axis
    poses = {
        "wrist_twist_90": ("l_hand", wrist_axis, 90.0),
        "head_yaw_40": ("head", yaw_axis, 40.0),
        "head_pitch_25": ("head", pitch_axis, 25.0),
    }
    result = {"schema": 1, "axis_convention": "world axes derived once from old GLB bind pose and reused unchanged for both GLBs",
              "poses": {k: {"joint": v[0], "world_axis": v[1].tolist(), "degrees": v[2]} for k,v in poses.items()},
              "region_method": "vertices are assigned by dominant JOINTS_0 influence name; edge ratios require both vertices' dominant joints in group; proxies, not anatomical segmentation",
              "old_file": os.path.basename(old_path), "new_file": os.path.basename(new_path),
              "old": pose_data(old_path, poses), "new": pose_data(new_path, poses)}
    out = str(config.WORK / a.out) if not os.path.isabs(a.out) else a.out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({"poses": result["poses"], "output": out}, indent=2))
    for pose in poses:
        print("\n" + pose)
        for version in ("old", "new"):
            print(" ", version)
            for skin, metric in result[version][pose].items():
                print("   %-6s moved %d/%d; p99 %.5f max %.5f; stretch p99 %.3f max %.2f" %
                      (skin, metric["moved_vertices"], metric["vertices"], metric["disp_p99"], metric["disp_max"], metric["stretch_p99"], metric["stretch_max"]))
                for region, m in metric["dominant_joint_region_proxies"].items():
                    print("     %-8s moved %d/%d; p99 %.5f max %.5f; stretch p99 %.3f max %.2f" %
                          (region, m["moved_vertices"], m["vertices"], m["disp_p99"], m["disp_max"], m["stretch_p99"], m["stretch_max"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
