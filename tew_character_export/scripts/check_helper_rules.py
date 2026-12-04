#!/usr/bin/env python3
"""check_helper_rules.py -- offline A/B of the data-driven helper rule.

Poses `out/sebastian_rigged_stored.glb` locally (the same signed hinge axes as
the viewer), then applies either

  * the parsed `expressions` rule (`helper_rules.py`), or
  * the previous hand-tuned FOLLOW/TWIST/HOLD stand-ins,

and reports helper turn angles, vertex displacement, edge stretch, sleeve
integrity and the skin difference between the two.  It also writes renders
under `renders/helper_rules/`.

Usage:
    python scripts/check_helper_rules.py [--glb out/sebastian_rigged_stored.glb]
        [--out renders/helper_rules] [--mapping twist_swing|swing_twist]
        [--compose sw_tw|tw_sw] [--variants] [--no-render]
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
config.add_map_scripts_to_path()
import helper_rules as H  # noqa: E402
import rig_pose_check as P  # noqa: E402
import validate_character_glb as V  # noqa: E402

HELPERS = [
    "l_sup_upperarm_00", "l_sup_upperarm_01", "l_sup_elbow", "l_sup_knee",
    "l_sup_forearm_00", "l_sup_forearm_01", "l_sleeve",
    "r_sup_upperarm_00", "r_sup_upperarm_01", "r_sup_elbow", "r_sup_knee",
    "r_sup_forearm_00", "r_sup_forearm_01", "r_sleeve",
]
FOLLOW = [("l_sup_upperarm_00", "l_upperarm"), ("r_sup_upperarm_00", "r_upperarm"),
          ("l_sup_upperarm_01", "l_upperarm"), ("r_sup_upperarm_01", "r_upperarm"),
          ("l_sup_elbow", "l_forearm"), ("r_sup_elbow", "r_forearm"),
          ("l_sup_knee", "l_shin"), ("r_sup_knee", "r_shin")]
TWIST = [("l_sup_forearm_00", "l_forearm", "l_hand", 0.6),
         ("r_sup_forearm_00", "r_forearm", "r_hand", 0.6),
         ("l_sup_forearm_01", "l_forearm", "l_hand", 0.8),
         ("r_sup_forearm_01", "r_forearm", "r_hand", 0.8)]
HOLD = [("l_sleeve", "l_forearm"), ("r_sleeve", "r_forearm")]


def local_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    if "rotation" in n:
        m[:3, :3] = H.quat_to_mat(np.array(n["rotation"]))
    if "scale" in n:
        m[:3, :3] = m[:3, :3] @ np.diag(n["scale"])
    if "translation" in n:
        m[:3, 3] = n["translation"]
    return m


def rot(m):
    s = np.linalg.norm(m[:3, :3], axis=0)
    return m[:3, :3] / np.maximum(s, 1e-12)


def scale_of(m):
    return np.linalg.norm(m[:3, :3], axis=0)


def axis_angle(axis, deg):
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + s * K + (1 - c) * (K @ K)


class Rig:
    def __init__(self, path):
        self.j, self.b = V.load(str(path))
        self.names = {n.get("name"): i for i, n in enumerate(self.j["nodes"])}
        self.parent = {}
        for i, n in enumerate(self.j["nodes"]):
            for c in n.get("children", []):
                self.parent[c] = i
        self.L0 = [local_matrix(n) for n in self.j["nodes"]]
        self.G0 = V.node_globals(self.j)
        self.R0 = {i: rot(self.G0[i]) for i in self.G0}
        self.P0 = {i: self.G0[i][:3, 3] for i in self.G0}
        self.skins = {}
        for n in self.j["nodes"]:
            if "skin" in n and "mesh" in n:
                self.skins[n["skin"]] = n["mesh"]
        self.base = {si: P.skin_mesh(self.j, self.b, self.G0, mi, si)
                     for si, mi in self.skins.items()}
        for si, prims in self.base.items():
            for p in prims:
                p["skin_index"] = si
        # skin-local joint names
        self.joint_names = {
            si: [self.j["nodes"][x].get("name", "") for x in sk["joints"]]
            for si, sk in enumerate(self.j["skins"])}

    def globals(self, L):
        G = [None] * len(self.j["nodes"])

        def walk(i):
            G[i] = (G[self.parent[i]] if i in self.parent else np.eye(4)) @ L[i]
            for c in self.j["nodes"][i].get("children", []):
                walk(c)

        for r in self.j["scenes"][0]["nodes"]:
            walk(r)
        return G

    def pose(self, items):
        """items: [(node index, local axis, degrees)]; post-multiplies local."""
        L = [x.copy() for x in self.L0]
        for i, axis, deg in items:
            R = np.eye(4)
            R[:3, :3] = axis_angle(axis, deg)
            L[i] = L[i] @ R
        return L, self.globals(L)


def axis_bone(r, a, b):
    """Unit vector a -> b in world bind space, expressed in b's local frame.

    The pose post-multiplies b's local matrix, so the axis must be in b's frame.
    """
    v = r.P0[r.names[b]] - r.P0[r.names[a]]
    v = v / np.linalg.norm(v)
    return r.R0[r.names[b]].T @ v


def set_local_rot(L, i, R, keep_scale=True):
    s = scale_of(L[i]) if keep_scale else np.ones(3)
    m = L[i].copy()
    m[:3, :3] = R @ np.diag(s)
    L[i] = m


def apply_new(r, L, G, rules, mapping, compose):
    L = [x.copy() for x in L]
    G = [x.copy() for x in G]
    for rule in rules:
        if rule.helper not in r.names or rule.joint_ref not in r.names:
            continue
        h, f = r.names[rule.helper], r.names[rule.joint_ref]
        pf, ph = r.parent[f], r.parent[h]
        Lf_bind, Lf_now = rot(r.L0[f]), rot(L[f])
        delta = Lf_now @ Lf_bind.T
        C = r.R0[h].T @ r.R0[pf]
        aw = r.P0[f] - r.P0[pf]
        aw = aw / np.linalg.norm(aw)
        axis_h = r.R0[h].T @ aw
        Q, _q = H.scale_rule(delta, C, axis_h, rule.s0, rule.s1, mapping, compose)
        B = rot(r.L0[h])
        set_local_rot(L, h, B @ Q[0])
        G[h] = G[ph] @ L[h]
    return L, G


def apply_old(r, L, G):
    L = [x.copy() for x in L]
    G = [x.copy() for x in G]

    def update(i):
        G[i] = G[r.parent[i]] @ L[i]

    for hname, fname, hdname, share in TWIST:
        if hname not in r.names:
            continue
        h, f, hd = r.names[hname], r.names[fname], r.names[hdname]
        Wf, Whd = rot(G[f]), rot(G[hd])
        bind_rel = r.R0[f].T @ r.R0[hd]
        Q = (Wf.T @ Whd) @ bind_rel.T
        axis = r.R0[f].T @ (r.P0[hd] - r.P0[f])
        axis = axis / np.linalg.norm(axis)
        tw, _sw = H.twist_swing(H.mat_to_quat(Q), axis)
        qs = H.quat_pow(tw, share)
        Wh = Wf @ H.quat_to_mat(qs) @ (r.R0[f].T @ r.R0[h])
        Wp = rot(G[r.parent[h]])
        set_local_rot(L, h, Wp.T @ Wh)
        update(h)
    for cname, fname in HOLD:
        if cname not in r.names:
            continue
        c, f = r.names[cname], r.names[fname]
        if r.parent[c] == f:
            continue
        Wh = rot(G[f]) @ (r.R0[f].T @ r.R0[c])
        Wp = rot(G[r.parent[c]])
        set_local_rot(L, c, Wp.T @ Wh)
        update(c)
    for hname, dname in FOLLOW:
        if hname not in r.names or dname not in r.names:
            continue
        h, d = r.names[hname], r.names[dname]
        if r.parent[h] == d:
            continue
        Wd, Wp = rot(G[d]), rot(G[r.parent[h]])
        Wh = Wd @ (r.R0[d].T @ r.R0[h])
        set_local_rot(L, h, Wp.T @ Wh)
        target = (r.P0[d] + Wd @ (r.R0[d].T @ (r.P0[h] - r.P0[d])))
        sc = scale_of(G[r.parent[h]])[0]
        L[h][:3, 3] = (Wp.T @ (target - G[r.parent[h]][:3, 3])) / max(sc, 1e-12)
        update(h)
    return L, G


def skin_mismatch(base, now):
    out = []
    for pb, pn in zip(base, now):
        out.append(np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1))
    return out


def metrics(r, base, now, delta_other=None, G_now=None):
    disp_all, ratio_all = [], []
    moved = 0
    nverts = 0
    helper_moved = 0
    sleeve_moved = 0
    sleeve_edges = []
    sleeve_rigid = []
    helper_edges = []
    delta_all = []
    for k, (pb, pn) in enumerate(zip(base, now)):
        si = pb.get("skin_index", 0)
        names = r.joint_names[si]
        d = np.linalg.norm(pn["skinned"] - pb["skinned"], axis=1)
        disp_all.append(d)
        nverts += len(d)
        moved += int((d > 1e-4).sum())
        dom = np.asarray([names[k] for k in pb["dom"]])
        helper_moved += int(((d > 1e-4) & np.isin(dom, HELPERS)).sum())
        sleeve_moved += int(((d > 1e-4) & np.isin(dom, ["l_sleeve", "r_sleeve"])).sum())
        T = pb["tris"]
        e0 = np.stack([np.linalg.norm(pb["skinned"][T[:, k]] - pb["skinned"][T[:, (k + 1) % 3]], axis=1)
                       for k in range(3)], axis=1)
        e1 = np.stack([np.linalg.norm(pn["skinned"][T[:, k]] - pn["skinned"][T[:, (k + 1) % 3]], axis=1)
                       for k in range(3)], axis=1)
        med = float(np.median(e0))
        keep = e0 > 0.05 * med
        ratios = e1 / np.maximum(e0, 1e-9)
        ratio_all.append(ratios[keep])
        # sleeve integrity: both endpoints sleeve-dominant, and rigid-on-forearm error
        smask = np.isin(dom, ["l_sleeve", "r_sleeve"])
        emask = np.stack([smask[T[:, k]] & smask[T[:, (k + 1) % 3]] for k in range(3)], axis=1) & keep
        if emask.any():
            sleeve_edges.append(ratios[emask])
        hmask = np.isin(dom, HELPERS)
        hemask = np.stack([hmask[T[:, k]] & hmask[T[:, (k + 1) % 3]] for k in range(3)], axis=1) & keep
        if hemask.any():
            helper_edges.append(ratios[hemask])
        for jn in ("l_sleeve", "r_sleeve"):
            mask = dom == jn
            if not mask.any():
                continue
            side = jn[0]
            fi = r.names[side + "_forearm"]
            if G_now is not None:
                Wf, Pf = rot(G_now[fi]), G_now[fi][:3, 3]
            else:
                Wf, Pf = rot(r.G0[fi]), r.P0[fi]
            # sleeve is parented to the forearm; its bind placement should ride rigidly
            local = r.R0[fi].T @ (pb["skinned"][mask] - r.P0[fi]).T
            expected = (Pf + (Wf @ local).T)
            err = np.linalg.norm(pn["skinned"][mask] - expected, axis=1)
            sleeve_rigid.append(err)
        if delta_other is not None:
            d2 = np.linalg.norm(pn["skinned"] - delta_other[k]["skinned"], axis=1)
            delta_all.append(d2)
    D = np.concatenate(disp_all) if disp_all else np.array([0.0])
    R = np.concatenate(ratio_all) if ratio_all else np.array([1.0])
    SE = np.concatenate(sleeve_edges) if sleeve_edges else np.array([1.0])
    HE = np.concatenate(helper_edges) if helper_edges else np.array([1.0])
    SR = np.concatenate(sleeve_rigid) if sleeve_rigid else np.array([0.0])
    out = {
        "vertices": int(nverts), "moved": int(moved),
        "moved_helper_region": int(helper_moved), "moved_sleeve_region": int(sleeve_moved),
        "disp_p99": float(np.percentile(D, 99)), "disp_max": float(D.max()),
        "stretch_p99": float(np.percentile(R, 99)), "stretch_p999": float(np.percentile(R, 99.9)),
        "stretch_max": float(R.max()), "edges_over_1_25": int((R > 1.25).sum()),
        "sleeve_edges": int(len(SE)), "sleeve_stretch_p99": float(np.percentile(SE, 99)),
        "sleeve_stretch_max": float(SE.max()), "sleeve_edges_over_1_25": int((SE > 1.25).sum()),
        "sleeve_rigid_p99": float(np.percentile(SR, 99)), "sleeve_rigid_max": float(SR.max()),
        "helper_edges": int(len(HE)), "helper_stretch_p99": float(np.percentile(HE, 99)),
        "helper_stretch_max": float(HE.max()),
    }
    if delta_all:
        DA = np.concatenate(delta_all)
        out["skin_delta_p99"] = float(np.percentile(DA, 99))
        out["skin_delta_max"] = float(DA.max())
        out["skin_delta_vertices"] = int((DA > 1e-4).sum())
    return out


def render_panel(prims, label, yaw_deg=35.0, size=(460, 520)):
    W, Hh = size
    yaw = math.radians(yaw_deg)
    cy, sy = math.cos(yaw), math.sin(yaw)
    pts = np.concatenate([p["skinned"] for p in prims])
    # rotate about Y for the 3/4 view
    q = np.c_[pts[:, 0] * cy + pts[:, 2] * sy, pts[:, 1],
              -pts[:, 0] * sy + pts[:, 2] * cy]
    lo, hi = q.min(0), q.max(0)
    span = max(hi[1] - lo[1], hi[2] - lo[2]) * 1.12
    sc = (Hh - 40) / span

    def uv(p):
        return (W / 2 - (p[2] - (lo[2] + hi[2]) / 2) * sc,
                Hh / 2 - (p[1] - (lo[1] + hi[1]) / 2) * sc)

    img = Image.new("RGB", (W, Hh), (18, 19, 22))
    dr = ImageDraw.Draw(img)
    faces = []
    for p in prims:
        Q = p["skinned"]
        R3 = np.c_[Q[:, 0] * cy + Q[:, 2] * sy, Q[:, 1],
                   -Q[:, 0] * sy + Q[:, 2] * cy]
        T = p["tris"]
        N = np.cross(R3[T[:, 1]] - R3[T[:, 0]], R3[T[:, 2]] - R3[T[:, 0]])
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        for k in range(len(T)):
            faces.append((float(R3[T[k, 0], 0] + R3[T[k, 1], 0] + R3[T[k, 2], 0]),
                          R3[T[k, 0]], R3[T[k, 1]], R3[T[k, 2]], N[k]))
    faces.sort(key=lambda f: f[0])
    light = np.array([0.55, -0.25, 0.75])
    light /= np.linalg.norm(light)
    for _, p0, p1, p2, n in faces:
        col = int(46 + 110 * abs(float(n @ light)))
        dr.polygon([uv(p0), uv(p1), uv(p2)], fill=(col, col + 2, col + 6))
    dr.text((8, 8), label, fill=(235, 235, 235))
    return img


def save_pair(r, base, new_prims, old_prims, out_dir, name):
    for view, yaw in (("front", 0.0), ("threeq", 35.0)):
        a = render_panel(new_prims, "%s  data rule  (%s)" % (name, view), yaw)
        b = render_panel(old_prims, "%s  old FOLLOW/TWIST  (%s)" % (name, view), yaw)
        img = Image.new("RGB", (a.width + b.width, max(a.height, b.height)), (12, 12, 14))
        img.paste(a, (0, 0))
        img.paste(b, (a.width, 0))
        path = out_dir / ("%s_%s.png" % (name, view))
        img.save(path)
        print("wrote", path)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glb", default="out/sebastian_rigged_stored.glb")
    ap.add_argument("--out", default="renders/helper_rules")
    ap.add_argument("--mapping", choices=["twist_swing", "swing_twist"],
                    default="twist_swing")
    ap.add_argument("--compose", choices=["sw_tw", "tw_sw"], default="tw_sw")
    ap.add_argument("--variants", action="store_true",
                    help="also run the opposite coefficient mapping and composition")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()

    path = Path(a.glb) if os.path.isabs(a.glb) else config.WORK / a.glb
    out_dir = Path(a.out) if os.path.isabs(a.out) else config.WORK / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    r = Rig(path)
    rules = H.load_tables()["body"]["rules"]
    hinges = json.loads((config.WORK / "rig" / "hinges_stored.json")
                        .read_text(encoding="utf-8"))["joints"]

    def hinge(name):
        return np.array(hinges[name]["local"], dtype=float)

    poses = {
        "bind": [],
        "elbow_60": [(r.names["l_forearm"], hinge("l_forearm"), 60),
                     (r.names["r_forearm"], hinge("r_forearm"), 60)],
        "knee_60": [(r.names["l_shin"], hinge("l_shin"), 60),
                    (r.names["r_shin"], hinge("r_shin"), 60)],
        "wrist_twist_90": [(r.names["l_hand"], axis_bone(r, "l_forearm", "l_hand"), 90),
                           (r.names["r_hand"], axis_bone(r, "r_forearm", "r_hand"), 90)],
        "upperarm_raise_90": [(r.names["l_upperarm"], hinge("l_upperarm"), -90),
                              (r.names["r_upperarm"], hinge("r_upperarm"), -90)],
        # twist about the same parent->joint axis the rule uses
        "upperarm_twist_60": [
            (r.names["l_upperarm"],
             axis_bone(r, "l_shoulder", "l_upperarm"), 60),
            (r.names["r_upperarm"],
             axis_bone(r, "r_shoulder", "r_upperarm"), 60)],
    }

    report = {"glb": str(path), "mapping": a.mapping, "compose": a.compose,
              "rules": [x.as_dict() for x in rules], "poses": {}}
    variants = []
    if a.variants:
        variants = [("twist_swing", "sw_tw"), ("swing_twist", "sw_tw"),
                    ("twist_swing", "tw_sw"), ("swing_twist", "tw_sw")]

    for pname, items in poses.items():
        L, G = r.pose(items)
        Ln, Gn = apply_new(r, L, G, rules, a.mapping, a.compose)
        Lo, Go = apply_old(r, L, G)
        base = r.base
        new_prims = {si: P.skin_mesh(r.j, r.b, dict(enumerate(Gn)), mi, si)
                     for si, mi in r.skins.items()}
        old_prims = {si: P.skin_mesh(r.j, r.b, dict(enumerate(Go)), mi, si)
                     for si, mi in r.skins.items()}
        for si, prims in list(new_prims.items()) + list(old_prims.items()):
            for p in prims:
                p["skin_index"] = si
        new_list = [p for si in sorted(new_prims) for p in new_prims[si]]
        old_list = [p for si in sorted(old_prims) for p in old_prims[si]]
        base_list = [p for si in sorted(base) for p in base[si]]
        m_new = metrics(r, base_list, new_list, old_list, Gn)
        m_old = metrics(r, base_list, old_list, new_list, Go)
        # helper applied/world angles
        angles, angles_old = {}, {}
        for rule in rules:
            if rule.helper not in r.names:
                continue
            h = r.names[rule.helper]
            qa = H.mat_to_quat(rot(Ln[h]) @ rot(r.L0[h]).T)
            qw = H.mat_to_quat(rot(Gn[h]) @ r.R0[h].T)
            angles[rule.helper] = {"applied": float(H.rotation_angle(qa)),
                                   "world": float(H.rotation_angle(qw))}
            qao = H.mat_to_quat(rot(Lo[h]) @ rot(r.L0[h]).T)
            qwo = H.mat_to_quat(rot(Go[h]) @ r.R0[h].T)
            angles_old[rule.helper] = {"applied": float(H.rotation_angle(qao)),
                                       "world": float(H.rotation_angle(qwo))}
        row = {"new": m_new, "old": m_old, "angles": angles, "angles_old": angles_old}
        if variants:
            row["variants"] = {}
            for mapping, compose in variants:
                Lv, Gv = apply_new(r, L, G, rules, mapping, compose)
                pv = []
                for si, mi in sorted(r.skins.items()):
                    for p in P.skin_mesh(r.j, r.b, dict(enumerate(Gv)), mi, si):
                        p["skin_index"] = si
                        pv.append(p)
                row["variants"]["%s/%s" % (mapping, compose)] = metrics(
                    r, base_list, pv, old_list, Gv)
                if pname in ("elbow_60", "knee_60", "wrist_twist_90"):
                    vang = {}
                    for rule in rules:
                        if rule.helper in r.names:
                            h = r.names[rule.helper]
                            qa = H.mat_to_quat(rot(Lv[h]) @ rot(r.L0[h]).T)
                            vang[rule.helper] = float(H.rotation_angle(qa))
                    row["variants"]["%s/%s" % (mapping, compose)]["angles"] = vang
        report["poses"][pname] = row
        if not a.no_render:
            save_pair(r, base, new_list, old_list, out_dir, pname)

    (out_dir / "metrics.json").write_text(json.dumps(report, indent=1),
                                          encoding="utf-8")
    # console table
    print("mapping %s / %s" % (a.mapping, a.compose))
    for pname, row in report["poses"].items():
        n, o = row["new"], row["old"]
        print("\n%s" % pname)
        print("  new: moved %d  disp %.4f  stretch max %.2f p99 %.3f >1.25 %d  "
              "sleeve max %.2f rigid %.4f  vs old p99 %.4f max %.4f (%d verts)"
              % (n["moved"], n["disp_max"], n["stretch_max"], n["stretch_p99"],
                 n["edges_over_1_25"], n["sleeve_stretch_max"],
                 n["sleeve_rigid_max"], n.get("skin_delta_p99", 0),
                 n.get("skin_delta_max", 0), n.get("skin_delta_vertices", 0)))
        print("  old: moved %d  disp %.4f  stretch max %.2f p99 %.3f >1.25 %d  "
              "sleeve max %.2f rigid %.4f"
              % (o["moved"], o["disp_max"], o["stretch_max"], o["stretch_p99"],
                 o["edges_over_1_25"], o["sleeve_stretch_max"],
                 o["sleeve_rigid_max"]))
        show = [k for k in row["angles"] if k in
                ("l_sup_elbow", "r_sup_elbow", "l_sup_knee", "r_sup_knee",
                 "l_sup_forearm_00", "l_sup_forearm_01",
                 "r_sup_forearm_00", "r_sup_forearm_01",
                 "l_sup_upperarm_00", "l_sup_upperarm_01")]
        print("  angles new/old (applied/world): " + "  ".join(
            "%s %.1f/%.1f vs %.1f/%.1f"
            % (k, row["angles"][k]["applied"], row["angles"][k]["world"],
               row["angles_old"][k]["applied"], row["angles_old"][k]["world"])
            for k in show))
    for mapping, compose in variants:
        print("\nVARIANT %s/%s" % (mapping, compose))
        for pname in ("elbow_60", "knee_60", "wrist_twist_90", "upperarm_raise_90"):
            v = report["poses"][pname]["variants"]["%s/%s" % (mapping, compose)]
            ang = v.get("angles", {})
            print("  %-18s stretch max %.2f p99 %.3f sleeve %.2f angles %s"
                  % (pname, v["stretch_max"], v["stretch_p99"],
                     v["sleeve_stretch_max"],
                     {k: round(ang[k], 1) for k in ang if k in
                      ("l_sup_elbow", "l_sup_knee", "l_sup_forearm_00",
                       "l_sup_forearm_01", "l_sup_upperarm_00")}))
    print("\nwritten:", out_dir / "metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
