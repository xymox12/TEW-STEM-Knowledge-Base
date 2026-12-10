"""Independent checker.

Own container reader, own weight decode, own application of the profile's map.
It imports neither rig.py nor mapping.py nor builder.py: only the profile (data)
and numpy.
"""
import re
import struct

import numpy as np

from .util import sha16

INV_AREA = 1e-4      # numerical sliver guard for the inversion count
VIS_AREA = 0.03      # "visible size" subset (reported, not used to pass/fail)


def read_rig(d):
    n = d[0x30]
    p = struct.unpack_from(">I", d, 0x29)[0] + 0x2D
    names = []
    for _ in range(n):
        ln = struct.unpack_from("<I", d, p)[0]
        names.append(d[p + 4:p + 4 + ln].decode("latin-1"))
        p += 4 + ln
    tier = (n + 7) // 8
    cap = 8 * tier
    bbox_off = p + 424 * tier - 4 * n
    ibm_off = bbox_off - 48 * cap
    perm = list(d[ibm_off - (8 * tier - 1):ibm_off])
    ibms = [struct.unpack_from(">12f", d, ibm_off + 48 * j) for j in range(cap)]
    id2name, id2pivot = {}, {}
    for s in range(len(perm)):
        jid = perm[s]
        if jid == 0 or s + 1 >= n:
            continue
        id2name[jid] = names[s + 1]
        m = ibms[s + 1]
        r = np.array([[m[0], m[1], m[2]], [m[4], m[5], m[6]],
                      [m[8], m[9], m[10]]])
        id2pivot[jid] = -r.T @ np.array([m[3], m[7], m[11]])
    return dict(n=n, names=names, perm=perm, bbox_off=bbox_off, ibms=ibms,
                id2name=id2name, id2pivot=id2pivot,
                mesh_bbox=struct.unpack_from(">6f", d, bbox_off))


def read_subs(d, rig):
    nsub = struct.unpack_from(">I", d, rig["bbox_off"] + 24)[0]
    p = rig["bbox_off"] + 28
    subs = []
    for _ in range(nsub):
        nl = struct.unpack_from("<I", d, p)[0]
        p += 4
        name = d[p:p + nl].decode("latin-1")
        p += nl
        ml = struct.unpack_from("<I", d, p)[0]
        p += 4
        mat = d[p:p + ml].decode("latin-1")
        p += ml
        p += 1
        vc, tri = struct.unpack_from(">II", d, p)
        p += 8
        bbox = struct.unpack_from(">6f", d, p)
        p += 24
        verts = np.empty((vc, 5))
        normals = np.empty((vc, 3))
        joints = np.empty((vc, 4), dtype=np.int64)
        skin = np.empty(vc, dtype=np.int64)
        for i in range(vc):
            verts[i] = struct.unpack_from(">5f", d, p + 32 * i)
            normals[i] = [(d[p + 32 * i + 20 + k] - 128) / 127.0
                          for k in range(3)]
            skin[i] = d[p + 32 * i + 23]
            joints[i] = list(d[p + 32 * i + 28:p + 32 * i + 32])
        p += 32 * vc
        idx = np.array(struct.unpack_from(">%dH" % (3 * tri), d, p),
                       dtype=np.int64).reshape(-1, 3)
        p += 6 * tri
        trailer = d[p:p + 11]
        p += 11
        subs.append(dict(name=name, material=mat, verts=verts, normals=normals,
                         joints=joints, skin=skin, indices=idx,
                         bbox=bbox, trailer=trailer))
    cnt = struct.unpack_from(">I", d, p)[0]
    p += 4
    for _ in range(cnt):
        ln = struct.unpack_from("<I", d, p)[0]
        p += 4 + ln + 4 + 8
    return subs, p


def decode(b):
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    return np.array([(1 - l) * (1 - h), (1 - l) * h, l * (1 - h), l * h])


def angles(a, b):
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    ok = (na > 1e-12) & (nb > 1e-12)
    d = np.zeros(len(a))
    d[ok] = np.clip((a[ok] * b[ok]).sum(axis=1) / (na[ok] * nb[ok]), -1.0, 1.0)
    return np.degrees(np.arccos(d))


def pct(x, q):
    return float(np.percentile(x, q)) if len(x) else None


def check(profile, mesh_bytes, src_bytes, target_bytes):
    prof = profile
    override = prof["joints"].get("override") or {}
    jmap = prof["joints"].get("map") or {}
    tgt = read_rig(target_bytes)
    tgt_name2id = {}
    for jid, nm in tgt["id2name"].items():
        tgt_name2id.setdefault(nm, jid)
    tgt_piv = {tgt["id2name"][j]: p for j, p in tgt["id2pivot"].items()}

    sub_override = prof["submeshes"].get("joint_override") or {}

    def target_of(name, sub=None):
        so = sub_override.get(sub) or {}
        if name in so:
            return so[name]
        if name in override:
            return override[name]
        if name in tgt_name2id:
            return name
        return jmap.get(name)

    built = read_rig(mesh_bytes)
    bsubs, cursor = read_subs(mesh_bytes, built)

    # weights.transfer, re-derived here: region from the source-mapped joint
    # names, expected weights = nearest target-body pool vertex (same side)
    tspec = (prof.get("weights") or {}).get("transfer") or {}
    trx = {k: [re.compile(x) for x in tspec.get(k) or []]
           for k in ("region", "exclude", "pool", "pool_exclude")}

    def t_any(names, key):
        return any(r.search(n) for n in names for r in trx[key])

    def t_side(names, key):
        for n in names:
            if any(r.search(n) for r in trx[key]) and n[:2] in ("l_", "r_"):
                return n[0]
        return None

    t_pool = {}
    if tspec:
        tsubs, _ = read_subs(target_bytes, tgt)
        for ts in tsubs:
            tw = np.array([decode(x) for x in ts["skin"]])
            for k in range(len(ts["verts"])):
                nms = [tgt["id2name"].get(int(j)) for j, wt in
                       zip(ts["joints"][k], tw[k]) if wt > 0]
                nms = [x for x in nms if x]
                if not t_any(nms, "pool") or t_any(nms, "pool_exclude"):
                    continue
                t_pool.setdefault(t_side(nms, "pool"), []).append(
                    (ts["verts"][k, :3], ts["joints"][k], tw[k]))
        t_pool = {k: (np.array([x[0] for x in v]), v)
                  for k, v in t_pool.items()}
    transferred_total = 0
    mspec = (prof.get("weights") or {}).get("mirror") or {}
    m_rx = [re.compile(x) for x in mspec.get("region") or []]
    m_to = mspec.get("to")
    m_axis = int(mspec.get("axis", 1))
    m_max = float(mspec.get("max_dist", 0.25))
    m_only = set(mspec.get("submeshes") or [])
    mirrored_total = 0

    def m_swap(nm):
        if nm.startswith("l_"):
            return "r_" + nm[2:]
        if nm.startswith("r_"):
            return "l_" + nm[2:]
        return nm
    src = read_rig(src_bytes)
    ssubs, _ = read_subs(src_bytes, src)
    src_by = {s["name"]: s for s in ssubs}
    rename = prof["submeshes"].get("rename") or {}
    rev = {v: k for k, v in rename.items()}

    report = {"mesh": {"size": len(mesh_bytes), "sha256_16": sha16(mesh_bytes)},
              "source": {"joints": src["n"]}, "target_joints": tgt["n"],
              "submeshes": [], "problems": []}
    prob = report["problems"]

    if cursor + 4 != len(mesh_bytes):
        prob.append("cursor_end+4 != size (%d vs %d)" % (cursor, len(mesh_bytes)))
    if built["n"] != tgt["n"]:
        prob.append("built joint count %d != target %d" % (built["n"], tgt["n"]))

    nb = min(built["bbox_off"], tgt["bbox_off"])
    same_skel = (mesh_bytes[:nb] == target_bytes[:nb]
                 and built["bbox_off"] == tgt["bbox_off"])
    report["skeleton_identical"] = bool(same_skel)
    if not same_skel:
        first = next((i for i in range(nb) if mesh_bytes[i] != target_bytes[i]),
                     None)
        prob.append("skeleton differs from stock (first byte %r)" % first)
    pmax = 0.0
    for jid, p in built["id2pivot"].items():
        q = tgt["id2pivot"].get(jid)
        if q is not None:
            pmax = max(pmax, float(np.linalg.norm(p - q)))
    report["pivot_max_delta"] = pmax
    if pmax > 1e-4:
        prob.append("pivots differ from stock (%.6f)" % pmax)

    allv = np.concatenate([s["verts"][:, :3] for s in bsubs])
    actual = [allv[:, 0].min(), allv[:, 1].min(), allv[:, 2].min(),
              allv[:, 0].max(), allv[:, 1].max(), allv[:, 2].max()]
    report["mesh_bbox_stored"] = [round(x, 3) for x in built["mesh_bbox"]]
    report["mesh_bbox_actual"] = [round(float(x), 3) for x in actual]
    report["mesh_bbox_err"] = float(np.max(np.abs(
        np.array(built["mesh_bbox"]) - np.array(actual))))

    rigid_med, rigid_seb, amb_total, amb_max = [], [], 0, 0.0
    for s in bsubs:
        row = {"name": s["name"], "verts": len(s["verts"]),
               "tris": len(s["indices"])}
        v = s["verts"][:, :3]
        row["bbox_err"] = float(np.max(np.abs(np.array(s["bbox"]) - np.array(
            [v[:, 0].min(), v[:, 1].min(), v[:, 2].min(),
             v[:, 0].max(), v[:, 1].max(), v[:, 2].max()]))))
        tj = int.from_bytes(bytes(s["trailer"])[4:6], "big")
        if tj != built["n"]:
            prob.append("%s trailer joints %r != %d" % (s["name"], tj, built["n"]))
        if s["joints"].size:
            bad = int(((s["joints"] > built["n"] - 1) | (s["joints"] < 0)).sum())
            if bad:
                prob.append("%s: %d joint ids out of range" % (s["name"], bad))

        idx = s["indices"]
        a, b, c = v[idx[:, 0]], v[idx[:, 1]], v[idx[:, 2]]
        tn = np.cross(b - a, c - a)
        area = 0.5 * np.linalg.norm(tn, axis=1)
        gn = np.zeros_like(v)
        for k in range(3):
            np.add.at(gn, idx[:, k], -tn)
        ln = np.linalg.norm(gn, axis=1)
        ln[ln < 1e-12] = 1.0
        gn /= ln[:, None]
        sn = s["normals"] / np.maximum(np.linalg.norm(s["normals"], axis=1)[:, None],
                                       1e-12)
        row["nrm_med"] = pct(angles(sn, gn), 50)

        w = np.array([decode(x) for x in s["skin"]])
        nnz = (w > 0).sum(axis=1)
        rigid = nnz == 1
        row["rigid_n"] = int(rigid.sum())
        if rigid.any():
            jid = s["joints"][rigid, 0]
            rv = v[rigid]
            own, seb = [], []
            for k, j in enumerate(jid):
                nm = built["id2name"].get(int(j))
                if nm is None:
                    continue
                own.append(float(np.linalg.norm(rv[k] - built["id2pivot"][int(j)])))
                t = nm if nm in tgt_piv else target_of(nm)
                if t in tgt_piv:
                    seb.append(float(np.linalg.norm(rv[k] - tgt_piv[t])))
            row["rigid_med"] = pct(own, 50)
            row["rigid_p90"] = pct(own, 90)
            row["rigid_seb_med"] = pct(seb, 50)
            row["rigid_seb_p90"] = pct(seb, 90)
            rigid_med += own
            rigid_seb += seb

        srcname = rev.get(s["name"], s["name"])
        sr = src_by.get(srcname)
        if sr is None and s["name"] in (prof["submeshes"].get(
                "add_from_target") or []):
            # copied from the target body: everything but positions and the
            # bbox must equal the target's submesh of the same name
            tsub = {x["name"]: x for x in read_subs(target_bytes, tgt)[0]}
            ts = tsub.get(s["name"])
            row["added_from_target"] = True
            if ts is None:
                prob.append("%s: not in the target body" % s["name"])
            else:
                same = (np.array_equal(ts["indices"], s["indices"])
                        and np.array_equal(ts["joints"], s["joints"])
                        and np.array_equal(ts["skin"], s["skin"])
                        and np.allclose(ts["normals"], s["normals"])
                        and np.allclose(ts["verts"][:, 3:], s["verts"][:, 3:])
                        and ts["material"] == s["material"])
                row["matches_target"] = bool(same)
                if not same:
                    prob.append("%s: differs from the target body's copy"
                                % s["name"])
            report["submeshes"].append(row)
            continue
        if sr is None:
            row["missing_in_source"] = True
            report["submeshes"].append(row)
            continue
        row["src_name"] = srcname
        sv = sr["verts"][:, :3]
        sidx = sr["indices"]
        ssn = sr["normals"] / np.maximum(
            np.linalg.norm(sr["normals"], axis=1)[:, None], 1e-12)
        row["nrm_src_med"] = pct(angles(sn, ssn), 50)
        row["nrm_src_max"] = (float(np.max(angles(sn, ssn)))
                              if len(sn) else None)
        if np.array_equal(sidx, idx) and len(sv) == len(v):
            sa, sb, sc = sv[sidx[:, 0]], sv[sidx[:, 1]], sv[sidx[:, 2]]
            stn = np.cross(sb - sa, sc - sa)
            sarea = 0.5 * np.linalg.norm(stn, axis=1)
            an = angles(tn, stn)
            dot = (tn * stn).sum(axis=1)
            ok = (area > 1e-9) & (sarea > 1e-9)
            use = ok & (sarea > INV_AREA)
            vis = ok & (sarea > VIS_AREA)
            row["inverted"] = int(((dot < 0) & use).sum())
            row["inverted_all"] = int(((dot < 0) & ok).sum())
            row["inverted_vis"] = int(((dot < 0) & vis).sum())
            row["area_p1"] = pct(np.divide(area, sarea, out=np.ones_like(area),
                                           where=ok)[use], 1)
            row["area_p99"] = pct(np.divide(area, sarea, out=np.ones_like(area),
                                            where=ok)[use], 99)
            if row["inverted"]:
                prob.append("%s: %d inverted triangles"
                            % (s["name"], row["inverted"]))
        else:
            row["inverted"] = None
            prob.append("%s: index buffer/vertex count differs from source"
                        % s["name"])

        sw = np.array([decode(x) for x in sr["skin"]])
        # weights.mirror, re-derived from the unmirrored source: expected
        # (source joint name, weight) list per mirrored vertex
        m_exp = {}
        if mspec and (not m_only or srcname in m_only) and len(sv) == len(v):
            for k in range(len(sv)):
                nms = [src["id2name"].get(int(sr["joints"][k, sl]))
                       for sl in range(4) if sw[k, sl] > 0]
                if not any(x and x.startswith(m_to + "_") and
                           any(r.search(x) for r in m_rx) for x in nms):
                    continue
                q = sv[k].copy()
                q[m_axis] = -q[m_axis]
                dd = np.linalg.norm(sv - q, axis=1)
                kk = int(np.argmin(dd))
                if dd[kk] > m_max:
                    continue
                m_exp[k] = [(m_swap(src["id2name"].get(int(sr["joints"][kk, sl]))
                                    or ""), sw[kk, sl]) for sl in range(4)
                            if sw[kk, sl] > 0]
            row["mirrored"] = len(m_exp)
            mirrored_total += len(m_exp)
        t_exp = {}
        if tspec and len(sv) == len(v):
            for k in range(len(sv)):
                nms = []
                for slot in range(4):
                    if sw[k, slot] <= 0:
                        continue
                    nm0 = src["id2name"].get(int(sr["joints"][k, slot]))
                    t0 = target_of(nm0, srcname) if nm0 is not None else None
                    if t0:
                        nms.append(t0)
                if not t_any(nms, "region") or t_any(nms, "exclude"):
                    continue
                sd = t_side(nms, "region")
                if sd not in t_pool:
                    prob.append("%s: no transfer pool for side %r"
                                % (s["name"], sd))
                    continue
                pts, rows = t_pool[sd]
                kk = int(np.argmin(np.linalg.norm(pts - v[k], axis=1)))
                t_exp[k] = rows[kk]
            row["transferred"] = len(t_exp)
            transferred_total += len(t_exp)
        sdom = sr["joints"][np.arange(len(sr["joints"])),
                            np.argmax(sw, axis=1)]
        bdom = s["joints"][np.arange(len(s["joints"])), np.argmax(w, axis=1)]
        mism = []
        for k in range(len(sdom)):
            if k in t_exp or k in m_exp:
                continue
            nm = src["id2name"].get(int(sdom[k]))
            exp = target_of(nm, srcname) if nm is not None else None
            got = built["id2name"].get(int(bdom[k]))
            if exp is not None and exp != got:
                mism.append({"vert": int(k), "expected": exp, "got": got})
        row["main_joint_mismatch"] = len(mism)
        if mism:
            row["main_joint_examples"] = mism[:5]
            prob.append("%s: %d main-joint names differ" % (s["name"], len(mism)))

        exp = np.zeros((len(v), built["n"]), dtype=np.float32)
        for k in range(len(sv)):
            for slot in range(4):
                wt = sw[k, slot]
                if wt <= 0:
                    continue
                nm = src["id2name"].get(int(sr["joints"][k, slot]))
                t = target_of(nm, srcname) if nm is not None else None
                if t in tgt_name2id:
                    exp[k, tgt_name2id[t]] += wt
        for k, lst in m_exp.items():
            exp[k] = 0.0
            for nm0, wt in lst:
                t0 = target_of(nm0, srcname)
                if t0 in tgt_name2id:
                    exp[k, tgt_name2id[t0]] += wt
        for k, (_, tj, tw) in t_exp.items():
            exp[k] = 0.0
            for slot in range(4):
                if tw[slot] > 0:
                    exp[k, int(tj[slot])] += tw[slot]
        act = np.zeros_like(exp)
        for k in range(len(v)):
            for slot in range(4):
                wt = w[k, slot]
                if wt <= 0:
                    continue
                act[k, int(s["joints"][k, slot])] += wt
        err = np.abs(exp - act).max(axis=1)
        row["w_max"] = float(err.max()) if len(err) else 0.0
        row["w_bad"] = int((err > 1e-6).sum())
        if row["w_max"] > 1e-6:
            prob.append("%s: weight error %.6f on %d vertices"
                        % (s["name"], row["w_max"], row["w_bad"]))

        amb = 0
        for k in range(len(v)):
            ids = [int(x) for x in s["joints"][k]]
            if len(set(ids)) != 2:
                continue
            wd = np.array([1 - (s["skin"][k] >> 4) / 16.0,
                           (s["skin"][k] >> 4) / 16.0, 0.0, 0.0])
            an, ad = {}, {}
            for i in range(4):
                if w[k, i] > 0:
                    an[ids[i]] = an.get(ids[i], 0.0) + w[k, i]
                if wd[i] > 0:
                    ad[ids[i]] = ad.get(ids[i], 0.0) + wd[i]
            diff = max((abs(an.get(j, 0.0) - ad.get(j, 0.0))
                        for j in set(an) | set(ad)), default=0.0)
            if diff > 1e-6:
                amb += 1
                amb_max = max(amb_max, diff)
        row["decode_ambiguity_n"] = amb
        report["submeshes"].append(row)
        amb_total += amb

    rows = report["submeshes"]
    crit = {
        "weight_max_error": max((r.get("w_max") or 0.0) for r in rows),
        "weight_ok": all((r.get("w_max") or 0.0) <= 1e-6 for r in rows),
        "inverted_total": int(sum(r.get("inverted") or 0 for r in rows)),
        "normal_max_median": max((r.get("nrm_src_med") or 0.0) for r in rows),
        "bbox_max": max(r["bbox_err"] for r in rows),
        "main_joint_mismatch": int(sum(r.get("main_joint_mismatch") or 0
                                       for r in rows)),
        "decode_ambiguity_n": amb_total,
        "decode_ambiguity_max": amb_max,
        "weights_transferred": transferred_total,
        "weights_mirrored": mirrored_total,
        "rigid_median": pct(rigid_seb, 50),
        "rigid_p90": pct(rigid_seb, 90),
    }
    crit["inverted_ok"] = crit["inverted_total"] == 0
    crit["normal_ok"] = crit["normal_max_median"] <= 2.0
    crit["bbox_ok"] = crit["bbox_max"] < 0.01
    crit["main_joint_ok"] = crit["main_joint_mismatch"] == 0
    crit["pass"] = (crit["weight_ok"] and crit["inverted_ok"]
                    and crit["normal_ok"] and crit["bbox_ok"]
                    and crit["main_joint_ok"] and not prob)
    report["criteria"] = crit
    report["problems"] = prob
    return report
