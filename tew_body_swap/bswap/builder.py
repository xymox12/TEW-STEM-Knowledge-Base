"""Build the target mesh: repoint, slot remap, rename/drop, uniform scale."""
import re
import struct

import numpy as np

from . import rig
from .formats import mp
from .mapping import resolve
from .util import Fail, read_bytes


def repoint(data, pairs):
    """Replace material path strings in place (equal length only)."""
    out = bytearray(data)
    report = []
    for pair in pairs or []:
        old = pair["from"].encode("latin-1")
        new = pair["to"].encode("latin-1")
        if not old or not new:
            raise Fail("material repoint needs from/to")
        if len(old) != len(new):
            raise Fail("repoint length mismatch: %d -> %d"
                       % (len(old), len(new)))
        offs, p = [], out.find(old)
        while p >= 0:
            offs.append(p)
            p = out.find(old, p + 1)
        if not offs:
            raise Fail("material string not found: %s" % pair["from"])
        for p in offs:
            out[p:p + len(old)] = new
        report.append({"from": pair["from"], "to": pair["to"],
                       "occurrences": len(offs),
                       "bytes_changed": len(offs) * sum(
                           1 for a, b in zip(old, new) if a != b)})
    return bytes(out), report


def _rename_record(rec, new):
    ln = struct.unpack_from("<I", rec, 0)[0]
    return bytearray(struct.pack("<I", len(new)) + new.encode("latin-1")
                     + rec[4 + ln:])


def _set_material(rec, new):
    p = 0
    nl = struct.unpack_from("<I", rec, p)[0]
    p += 4 + nl
    ml = struct.unpack_from("<I", rec, p)[0]
    return bytearray(rec[:p] + struct.pack("<I", len(new))
                     + new.encode("latin-1") + rec[p + 4 + ml:])


def _remap_record(rec, id2name, target_names, jmap, override, trailer_n,
                  submesh, unmapped, flip_v=False):
    p = 0
    nl = struct.unpack_from("<I", rec, p)[0]
    p += 4 + nl
    ml = struct.unpack_from("<I", rec, p)[0]
    p += 4 + ml
    p += 1
    vc = struct.unpack_from(">I", rec, p)[0]
    p += 8 + 24
    for vi in range(vc):
        o = p + 32 * vi
        if flip_v:
            v = struct.unpack_from(">f", rec, o + 16)[0]
            struct.pack_into(">f", rec, o + 16, 1.0 - v)
        ids = list(rec[o + 28:o + 32])
        w = rig.decode_weights(rec[o + 23])
        new = []
        for jid, wt in zip(ids, w):
            if wt <= 0:
                new.append(0)
                continue
            nm = id2name.get(jid)
            tgt = resolve(nm, jmap, override, target_names) if nm else None
            if jid == 0 or nm is None or tgt is None or tgt not in target_names:
                unmapped.append((submesh, vi, jid, nm, tgt, wt))
                new.append(0)
                continue
            new.append(target_names[tgt])
        rec[o + 28:o + 32] = bytes(new)
    rec[-7:-5] = struct.pack(">H", trailer_n)
    return rec


def build(stock_bytes, src_path, prof, log=None):
    """Return (mesh_bytes, report).  `src_path` is the material-repointed source."""
    src = read_bytes(src_path)
    mspec = (prof.get("weights") or {}).get("mirror")
    if mspec:
        src, _ = mirror_weights(src, mspec, log=log or print)
    hdr, subs = mp.parse(src_path)
    sl = rig.read_layout(stock_bytes)
    hl = rig.read_layout(src)
    if len(sl["names"]) < 2:
        raise Fail("target mesh has no joints")
    target_names = dict(sl["name2id"])
    id2name = hl["id2name"]
    ranges, mat_start = rig.submesh_ranges(src, hl["bbox_off"])
    if len(ranges) != len(subs):
        raise Fail("submesh walk %d != parsed %d" % (len(ranges), len(subs)))
    by_name = {s.name: i for i, s in enumerate(subs)}
    keep = prof["submeshes"]["keep"]
    missing = [n for n in keep if n not in by_name]
    if missing:
        raise Fail("submeshes not in the source: %s" % ", ".join(missing))
    sel = [by_name[n] for n in keep]
    newidx = {old: i for i, old in enumerate(sel)}
    rename = dict(prof["submeshes"].get("rename") or {})
    jmap = dict(prof["joints"].get("map") or {})
    override = dict(prof["joints"].get("override") or {})
    matmap = {pair["from"]: pair["to"]
              for pair in (prof.get("materials") or {}).get("override") or []}
    flip_set = set(prof["submeshes"].get("flip_v") or [])
    # per-submesh joint override (source submesh name -> {source joint:
    # target joint}), applied on top of joints.override for that submesh only
    sub_override = prof["submeshes"].get("joint_override") or {}
    bad = [n for n in sub_override if n not in keep]
    if bad:
        raise Fail("submeshes.joint_override names submeshes not kept: %s"
                   % ", ".join(bad))

    out = bytearray(stock_bytes[:sl["bbox_off"]])
    out += struct.pack(">6f", *hdr["mesh_bbox"])
    nsub_pos = len(out)
    out += struct.pack(">I", len(sel))
    unmapped = []
    for old in sel:
        s = subs[old]
        rec = bytearray(src[ranges[old][0]:ranges[old][1]])
        if s.material in matmap:
            s.material = matmap[s.material]
            rec = _set_material(rec, s.material)
        if s.name in rename:
            rec = _rename_record(rec, rename[s.name])
        ov = dict(override, **(sub_override.get(s.name) or {}))
        out += _remap_record(rec, id2name, target_names, jmap, ov,
                             len(sl["names"]), s.name, unmapped,
                             s.name in flip_set)
    added = []
    add_names = list(prof["submeshes"].get("add_from_target") or [])
    if add_names:
        tranges, _ = rig.submesh_ranges(stock_bytes, sl["bbox_off"])
        tinfo = {}
        for a, b in tranges:
            q = a
            nl = struct.unpack_from("<I", stock_bytes, q)[0]
            nm = stock_bytes[q + 4:q + 4 + nl].decode("latin-1")
            q += 4 + nl
            ml = struct.unpack_from("<I", stock_bytes, q)[0]
            mat = stock_bytes[q + 4:q + 4 + ml].decode("latin-1")
            q += 4 + ml + 1
            vc = struct.unpack_from(">I", stock_bytes, q)[0]
            tinfo[nm] = (a, b, mat, vc)
        for nm in add_names:
            if nm not in tinfo:
                raise Fail("submeshes.add_from_target: %s is not in the "
                           "target body" % nm)
            if nm in {rename.get(subs[o].name, subs[o].name) for o in sel}:
                raise Fail("submeshes.add_from_target: %s clashes with a "
                           "kept submesh name" % nm)
            a, b, mat, vc = tinfo[nm]
            out += stock_bytes[a:b]
            added.append((nm, mat, vc))
    if unmapped:
        lines = ["  sub=%s vert=%d jid=%r name=%r target=%r weight=%.4f" % row
                 for row in unmapped[:20]]
        raise Fail("unmapped nonzero-weight slots: %d\n%s"
                   % (len(unmapped), "\n".join(lines)))

    struct.pack_into(">I", out, nsub_pos, len(sel) + len(added))
    draws = prof["submeshes"].get("draws", "flat")
    if added and draws != "flat":
        raise Fail("submeshes.add_from_target needs draws = flat")
    if draws == "flat":
        entries = []
        for new, old in enumerate(sel):
            s = subs[old]
            path = s.material.encode("latin-1")
            entries.append((new, struct.pack("<I", len(path)) + path
                            + struct.pack(">III", new, 0, len(s.verts) - 1)))
        for i, (nm, mat, vc) in enumerate(added):
            new = len(sel) + i
            path = mat.encode("latin-1")
            entries.append((new, struct.pack("<I", len(path)) + path
                            + struct.pack(">III", new, 0, vc - 1)))
    else:
        entries = []
        for idx, raw in _parse_draws(src[mat_start:len(src) - 4]):
            if idx in newidx:
                entries.append((newidx[idx], raw))
    out += struct.pack(">I", len(entries))
    for old, raw in entries:
        ln = struct.unpack_from("<I", raw, 0)[0]
        out += raw[:4 + ln] + struct.pack(">I", old) + raw[4 + ln + 4:]
    out += b"\x1a6MM"

    report = {"submeshes": len(sel) + len(added), "draws": len(entries),
              "added_from_target": [a[0] for a in added],
              "joints": len(sl["names"]),
              "renames": [{"from": k, "to": v} for k, v in rename.items()
                          if k in {s.name for s in subs}],
              "drop_not_in_source": [n for n in prof["submeshes"].get("drop", [])
                                     if n not in by_name],
              "unmapped_slots": 0}
    return bytes(out), report


def _parse_draws(mat):
    cnt = struct.unpack_from(">I", mat, 0)[0]
    p, out = 4, []
    for _ in range(cnt):
        s = p
        ln = struct.unpack_from("<I", mat, p)[0]
        p += 4 + ln
        idx = struct.unpack_from(">I", mat, p)[0]
        p += 4 + 8
        out.append((idx, mat[s:p]))
    return out


def scale(data, factor, log=None):
    """Uniform scale about the origin; positions and every bbox rewritten.

    Per-submesh bboxes are min/max of the float64 products; the mesh bbox is
    min/max of the values as packed back as float32 (kept identical to the
    reference implementation so the regression stays byte-exact).
    """
    d = bytearray(data)
    lay = rig.read_layout(bytes(d))
    subs = rig.submesh_blocks(bytes(d), lay["bbox_off"])
    per = []
    for p, vc, tri, end in subs:
        vo = p + 24
        xs = np.empty(vc)
        ys = np.empty(vc)
        zs = np.empty(vc)
        for i in range(vc):
            x, y, z = struct.unpack_from(">3f", d, vo + 32 * i)
            xs[i] = x * factor
            ys[i] = y * factor
            zs[i] = z * factor
            struct.pack_into(">3f", d, vo + 32 * i, xs[i], ys[i], zs[i])
        struct.pack_into(">6f", d, p, xs.min(), ys.min(), zs.min(),
                         xs.max(), ys.max(), zs.max())
        per.append({"min": [round(float(xs.min()), 3),
                            round(float(ys.min()), 3),
                            round(float(zs.min()), 3)],
                    "max": [round(float(xs.max()), 3),
                            round(float(ys.max()), 3),
                            round(float(zs.max()), 3)]})
    allv = []
    for p, vc, tri, end in subs:
        vo = p + 24
        allv.append(np.array([struct.unpack_from(">3f", d, vo + 32 * i)
                              for i in range(vc)]))
    v = np.concatenate(allv)
    struct.pack_into(">6f", d, lay["bbox_off"],
                     v[:, 0].min(), v[:, 1].min(), v[:, 2].min(),
                     v[:, 0].max(), v[:, 1].max(), v[:, 2].max())
    return bytes(d), {"factor": factor, "submeshes": per,
                      "mesh_bbox": [round(float(x), 3) for x in
                                    struct.unpack_from(
                                        ">6f", d, lay["bbox_off"])]}



def warp(data, src_bytes, factor, spec, log=None):
    """Per-joint warp (profile `warp`, opt-in), run on the scaled mesh.

    `spec["joints"]`: regexes naming the warped target joints; each needs a
    same-named source joint.  Its offset is d = target pivot - factor * source
    pivot.  Each vertex moves by v' = v + sum_k w_k * u_k(v), where u_k is:

    * mode "translate": u_k = d_k (rigid per joint);
    * mode "stretch": a ramp along the bone.  If k has exactly one warped
      child c, u_k = lerp(s_k, d_c, t), t = projection of v on the scaled
      source segment k -> c, clamped to 0..1; otherwise u_k = s_k.  s_k = d_k,
      except for a chain root (parent not warped), where s_k = 0 so the warp
      starts with no offset where it meets the unwarped body.

    `spec["normalize"]` = [lo, hi] (optional): a vertex whose warped weight
    sum W is at least `hi` moves by sum(w_k u_k) / W (it follows the warped
    joints fully); below `lo` it keeps the plain sum; in between it blends.
    `spec["alias"]` ({target joint: warped joint}) gives a joint the same
    rule as another warped joint (ramp included).
    `spec["borrow"]` ({target joint: warped joint}) gives a joint that is not
    warped by name (for example a helper with no same-named source joint) the
    constant offset d of another warped joint.

    Only positions change: normals, tangents, UVs, weights and joint ids are
    untouched; per-submesh and mesh bboxes are recomputed from the packed
    float32 positions.
    """
    mode = spec.get("mode", "translate")
    if mode not in ("translate", "stretch"):
        raise Fail("warp.mode %r is not supported" % mode)
    pats = [re.compile(x) for x in spec.get("joints") or []]
    if not pats:
        raise Fail("warp.joints is empty")
    d = bytearray(data)
    lay = rig.read_layout(bytes(d))
    src = rig.read_layout(src_bytes)
    f = float(factor)
    names = lay["names"]
    parent = {names[i]: (names[p] if p >= 0 else None)
              for i, p in enumerate(lay["parents"])}
    off, spiv = {}, {}
    for nm in sorted(lay["name2id"]):
        if not any(p.search(nm) for p in pats):
            continue
        if nm not in src["pivots"]:
            raise Fail("warp joint %s has no same-named source joint" % nm)
        off[nm] = lay["pivots"][nm] - f * src["pivots"][nm]
        spiv[nm] = f * src["pivots"][nm]
    if not off:
        raise Fail("warp.joints matched no target joint")
    rules = {}
    for nm in off:
        start = off[nm] if (mode == "translate" or parent.get(nm) in off) \
            else np.zeros(3)
        kids = [c for c in off if parent.get(c) == nm]
        if mode == "stretch" and len(kids) == 1:
            a, b = spiv[nm], spiv[kids[0]]
            seg = b - a
            L2 = float(seg @ seg)
            rules[lay["name2id"][nm]] = ("ramp", start, off[kids[0]], a, seg,
                                         L2 if L2 > 1e-12 else 1.0)
        else:
            rules[lay["name2id"][nm]] = ("const", start)
    for nm, other in (spec.get("alias") or {}).items():
        # alias: a target joint uses another warped joint's rule (ramp or
        # constant), e.g. a twist helper that now carries the forearm skin
        if nm not in lay["name2id"] or other not in off:
            raise Fail("warp.alias %s -> %s: unknown joint" % (nm, other))
        rules[lay["name2id"][nm]] = rules[lay["name2id"][other]]
    for nm, other in (spec.get("borrow") or {}).items():
        if nm not in lay["name2id"] or other not in off:
            raise Fail("warp.borrow %s -> %s: unknown joint" % (nm, other))
        rules[lay["name2id"][nm]] = ("const", off[other])
    norm = spec.get("normalize")
    norm_lo, norm_hi = (None, None) if not norm else \
        (float(norm[0]), float(norm[1]))
    subs = rig.submesh_blocks(bytes(d), lay["bbox_off"])
    moved, dmax = 0, 0.0
    allv = []
    for p, vc, tri, end in subs:
        vo = p + 24
        pts = np.empty((vc, 3))
        for i in range(vc):
            o = vo + 32 * i
            v = np.array(struct.unpack_from(">3f", d, o))
            w = rig.decode_weights(d[o + 23])
            delta = np.zeros(3)
            hit = False
            wsum = 0.0
            for jid, wt in zip(d[o + 28:o + 32], w):
                r = rules.get(jid)
                if wt <= 0 or r is None:
                    continue
                if r[0] == "const":
                    u = r[1]
                else:
                    _, s0, s1, a, seg, L2 = r
                    t = min(1.0, max(0.0, float((v - a) @ seg) / L2))
                    u = s0 + t * (s1 - s0)
                delta += wt * u
                wsum += wt
                hit = True
            if hit and norm_lo is not None and 0.0 < wsum < 1.0:
                # a vertex mostly on warped joints follows them fully, so a
                # small weight on an unwarped joint (spine, shoulder) does not
                # hold it back and dent the skin; ramps in between
                f = min(1.0, max(0.0, (wsum - norm_lo) / (norm_hi - norm_lo)))
                delta = (1.0 - f) * delta + f * (delta / wsum)
            if hit and float(np.abs(delta).max()) > 0.0:
                struct.pack_into(">3f", d, o, *(v + delta))
                moved += 1
                dmax = max(dmax, float(np.linalg.norm(delta)))
            pts[i] = struct.unpack_from(">3f", d, o)
        struct.pack_into(">6f", d, p, *pts.min(axis=0), *pts.max(axis=0))
        allv.append(pts)
    v = np.concatenate(allv)
    struct.pack_into(">6f", d, lay["bbox_off"], *v.min(axis=0), *v.max(axis=0))
    rep = {"mode": mode, "joints": len(rules), "moved_verts": moved,
           "max_offset": round(dmax, 3),
           "offsets": {nm: round(float(np.linalg.norm(off[nm])), 3)
                       for nm in off}}
    return bytes(d), rep


def transfer(data, target_bytes, spec, log=None):
    """Copy skin weights from the nearest target-body vertex (profile
    `weights.transfer`, opt-in), run on the final (scaled, warped) mesh.

    A built vertex is in the region when one of its weighted joints matches
    `region` and none matches `exclude`.  Its four joint ids and its weight
    byte are replaced, byte for byte, by those of the nearest target-body
    vertex that has a weighted joint matching `pool`, none matching
    `pool_exclude`, and (for l_/r_ joints) the same side.  Positions,
    normals and UVs are untouched; target encodings are copied, never
    re-quantised.
    """
    rx = {k: [re.compile(x) for x in spec.get(k) or []]
          for k in ("region", "exclude", "pool", "pool_exclude")}
    if not rx["region"] or not rx["pool"]:
        raise Fail("weights.transfer needs region and pool")

    def hit(names, key):
        return any(p.search(n) for n in names for p in rx[key])

    def side(names, key):
        for n in names:
            if any(p.search(n) for p in rx[key]) and n[:2] in ("l_", "r_"):
                return n[0]
        return None

    tl = rig.read_layout(target_bytes)
    pool = {"l": [], "r": [], None: []}
    for p, vc, tri, end in rig.submesh_blocks(target_bytes, tl["bbox_off"]):
        vo = p + 24
        for i in range(vc):
            o = vo + 32 * i
            w = rig.decode_weights(target_bytes[o + 23])
            names = [tl["id2name"].get(j) for j, wt in
                     zip(target_bytes[o + 28:o + 32], w) if wt > 0]
            names = [n for n in names if n]
            if not hit(names, "pool") or hit(names, "pool_exclude"):
                continue
            pool[side(names, "pool")].append(
                (struct.unpack_from(">3f", target_bytes, o),
                 bytes(target_bytes[o + 28:o + 32]), target_bytes[o + 23]))
    arr = {k: (np.array([x[0] for x in v]) if v else None)
           for k, v in pool.items()}

    d = bytearray(data)
    lay = rig.read_layout(bytes(d))
    n, dists = 0, []
    for p, vc, tri, end in rig.submesh_blocks(bytes(d), lay["bbox_off"]):
        vo = p + 24
        for i in range(vc):
            o = vo + 32 * i
            w = rig.decode_weights(d[o + 23])
            names = [lay["id2name"].get(j) for j, wt in
                     zip(d[o + 28:o + 32], w) if wt > 0]
            names = [x for x in names if x]
            if not hit(names, "region") or hit(names, "exclude"):
                continue
            sd = side(names, "region")
            if arr.get(sd) is None:
                raise Fail("weights.transfer: no pool vertices for side %r"
                           % sd)
            v = np.array(struct.unpack_from(">3f", d, o))
            dd = np.linalg.norm(arr[sd] - v, axis=1)
            k = int(np.argmin(dd))
            _, ids, wb = pool[sd][k]
            d[o + 28:o + 32] = ids
            d[o + 23] = wb
            n += 1
            dists.append(float(dd[k]))
    rep = {"transferred": n,
           "nearest_median": round(float(np.median(dists)), 3) if dists else 0,
           "nearest_max": round(float(np.max(dists)), 3) if dists else 0}
    return bytes(d), rep


def mirror_weights(src, spec, log=None):
    """Give one side of the source mesh the mirrored weights of the other
    side (profile `weights.mirror`, opt-in); runs on the source bytes before
    the joint remap, in source joint names.

    spec: {"to": "l" or "r", "region": [regexes of source joints], "axis": 1,
    "max_dist": 0.25, "submeshes": [optional source submesh names]}.  A vertex
    of a listed submesh with a weighted joint that matches `region` and starts
    with `to`_ takes the weight byte and the four joint ids of the vertex
    nearest to its reflection (coordinate `axis` negated) in the same
    submesh, with each joint name side-swapped (l_ <-> r_).  The weight byte
    is copied, never re-quantised.
    """
    to = spec.get("to")
    if to not in ("l", "r"):
        raise Fail("weights.mirror.to must be l or r")
    frm = "r" if to == "l" else "l"
    rx = [re.compile(x) for x in spec.get("region") or []]
    if not rx:
        raise Fail("weights.mirror.region is empty")
    axis = int(spec.get("axis", 1))
    maxd = float(spec.get("max_dist", 0.25))
    only = set(spec.get("submeshes") or [])
    d = bytearray(src)
    lay = rig.read_layout(bytes(d))
    name2id = lay["name2id"]

    def swap(nm):
        if nm.startswith(frm + "_"):
            return to + nm[1:]
        if nm.startswith(to + "_"):
            return frm + nm[1:]
        return nm

    ranges, _ = rig.submesh_ranges(bytes(d), lay["bbox_off"])
    n = far = 0
    for start, end in ranges:
        p = start
        nl = struct.unpack_from("<I", d, p)[0]
        name = bytes(d[p + 4:p + 4 + nl]).decode("latin-1")
        p += 4 + nl
        ml = struct.unpack_from("<I", d, p)[0]
        p += 4 + ml + 1
        vc = struct.unpack_from(">I", d, p)[0]
        vo = p + 8 + 24
        if only and name not in only:
            continue
        pos = np.array([struct.unpack_from(">3f", d, vo + 32 * i)
                        for i in range(vc)])
        orig = [(bytes(d[vo + 32 * i + 28:vo + 32 * i + 32]),
                 d[vo + 32 * i + 23]) for i in range(vc)]
        for i in range(vc):
            ids, wb = orig[i]
            w = rig.decode_weights(wb)
            names = [lay["id2name"].get(j) for j, wt in zip(ids, w) if wt > 0]
            if not any(x and x.startswith(to + "_") and
                       any(r.search(x) for r in rx) for x in names):
                continue
            q = pos[i].copy()
            q[axis] = -q[axis]
            dd = np.linalg.norm(pos - q, axis=1)
            k = int(np.argmin(dd))
            if dd[k] > maxd:
                far += 1
                continue
            pids, pwb = orig[k]
            new = []
            for j in pids:
                nm = lay["id2name"].get(j)
                if j == 0 or nm is None:
                    new.append(j)
                    continue
                sw = swap(nm)
                if sw not in name2id:
                    raise Fail("weights.mirror: no source joint %s" % sw)
                new.append(name2id[sw])
            o = vo + 32 * i
            d[o + 28:o + 32] = bytes(new)
            d[o + 23] = pwb
            n += 1
    if log:
        log("mirrored weights %s -> %s: %d vertices, %d without a partner "
            "within %.2f" % (frm, to, n, far, maxd))
    return bytes(d), {"mirrored": n, "no_partner": far}


def fit_added(data, stock_bytes, src_bytes, factor, prof, log=None):
    """Place the submeshes copied from the target body (submeshes.
    add_from_target) on the swapped body; run last, after scale, warp and
    weight edits.

    Each vertex starts from its original target-body position and moves by
    v' = v - sum_k w_k d_k, with d_k = target pivot(k) - factor * source
    pivot(s(k)), where s(k) is k itself or, for a target-only joint (holster
    rings, attach joints), its nearest ancestor that the source also has.
    Joints matched by warp.joints count as already fitted (d = 0), because the
    warp moved the swapped body onto the target there.  Weights, normals and
    indices are the target's, unchanged; bboxes are recomputed.
    """
    names = list(prof["submeshes"].get("add_from_target") or [])
    if not names:
        return data, {}
    d = bytearray(data)
    lay = rig.read_layout(bytes(d))
    tl = rig.read_layout(stock_bytes)
    src = rig.read_layout(src_bytes)
    f = float(factor)
    wpat = [re.compile(x) for x in
            ((prof.get("warp") or {}).get("joints") or [])]
    fit = prof["submeshes"].get("add_fit") or {}
    fixed = [re.compile(x) for x in fit.get("fixed_joints") or []]
    parent = {tl["names"][i]: (tl["names"][p] if p >= 0 else None)
              for i, p in enumerate(tl["parents"])}
    off = {}
    for jid, nm in tl["id2name"].items():
        if any(p.search(nm) for p in wpat) or any(p.search(nm) for p in fixed):
            # warped joints are already on the target; fixed joints (e.g.
            # the attach joint a holstered weapon hangs from) stay put
            off[jid] = np.zeros(3)
            continue
        a = nm
        while a is not None and a not in src["pivots"]:
            a = parent.get(a)
        if a is None:
            off[jid] = np.zeros(3)
            continue
        if any(p.search(a) for p in wpat):
            off[jid] = np.zeros(3)
            continue
        off[jid] = tl["pivots"][a] - f * src["pivots"][a]

    def blocks(buf, bbox_off):
        out = {}
        for (p, vc, tri, end), (a, b) in zip(
                rig.submesh_blocks(buf, bbox_off),
                rig.submesh_ranges(buf, bbox_off)[0]):
            nl = struct.unpack_from("<I", buf, a)[0]
            out[buf[a + 4:a + 4 + nl].decode("latin-1")] = (p, vc)
        return out

    bb = blocks(bytes(d), lay["bbox_off"])
    tb = blocks(stock_bytes, tl["bbox_off"])
    moved = []
    for nm in names:
        p, vc = bb[nm]
        tp, tvc = tb[nm]
        if vc != tvc:
            raise Fail("fit_added: %s vertex count changed" % nm)
        pts = np.empty((vc, 3))
        for i in range(vc):
            o, to = p + 24 + 32 * i, tp + 24 + 32 * i
            v = np.array(struct.unpack_from(">3f", stock_bytes, to))
            w = rig.decode_weights(d[o + 23])
            delta = np.zeros(3)
            for jid, wt in zip(d[o + 28:o + 32], w):
                if wt > 0:
                    delta += wt * off.get(jid, np.zeros(3))
            struct.pack_into(">3f", d, o, *(v - delta))
            pts[i] = struct.unpack_from(">3f", d, o)
            moved.append(float(np.linalg.norm(delta)))
        struct.pack_into(">6f", d, p, *pts.min(axis=0), *pts.max(axis=0))
    push = fit.get("push_out")
    prep = {}
    if push:
        prep = _push_out(d, lay, bb, names, push, fixed)
    allv = []
    for p, vc, tri, end in rig.submesh_blocks(bytes(d), lay["bbox_off"]):
        allv.append(np.array([struct.unpack_from(">3f", d, p + 24 + 32 * i)
                              for i in range(vc)]))
    v = np.concatenate(allv)
    struct.pack_into(">6f", d, lay["bbox_off"], *v.min(axis=0), *v.max(axis=0))
    rep = {"submeshes": names, "vertices": len(moved), "push_out": prep,
           "offset_median": round(float(np.median(moved)), 3) if moved else 0,
           "offset_max": round(float(np.max(moved)), 3) if moved else 0}
    return bytes(d), rep


def _push_out(d, lay, bb, names, spec, fixed):
    """Move added-submesh vertices that sit inside (or closer than `margin`
    to) the body surface outward along the body's stored normals.  The push
    is a Gaussian-smoothed field over all added vertices (radius `radius`),
    applied `iterations` times, so straps and the metal on them move
    together.  Vertices weighted more than half to a fixed joint are not
    pushed.  Positions only; bboxes of the added submeshes are rewritten.
    """
    margin = float(spec.get("margin", 0.25))
    radius = float(spec.get("radius", 1.5))
    iters = int(spec.get("iterations", 4))
    maxd = float(spec.get("max_dist", 4.0))
    body = spec.get("body") or []
    bp, bn = [], []
    for nm in body:
        if nm not in bb:
            raise Fail("add_fit.push_out.body: no submesh %s" % nm)
        p, vc = bb[nm]
        for i in range(vc):
            o = p + 24 + 32 * i
            bp.append(struct.unpack_from(">3f", d, o))
            nv = np.array([(d[o + 20 + k] - 128) / 127.0 for k in range(3)])
            bn.append(nv / (np.linalg.norm(nv) + 1e-12))
    bp, bn = np.array(bp), np.array(bn)
    idx, pos, free = [], [], []
    for nm in names:
        p, vc = bb[nm]
        for i in range(vc):
            o = p + 24 + 32 * i
            idx.append(o)
            pos.append(struct.unpack_from(">3f", d, o))
            w = rig.decode_weights(d[o + 23])
            fw = sum(wt for j, wt in zip(d[o + 28:o + 32], w)
                     if wt > 0 and any(r.search(lay["id2name"].get(j, ""))
                                       for r in fixed))
            free.append(fw <= 0.5)
    pos = np.array(pos)
    free = np.array(free)
    start = pos.copy()

    def gaps(P):
        g = np.empty(len(P))
        nrm = np.empty((len(P), 3))
        far = np.zeros(len(P), dtype=bool)
        for a in range(0, len(P), 512):
            dd = np.linalg.norm(P[a:a + 512, None, :] - bp[None], axis=2)
            k = np.argmin(dd, axis=1)
            nrm[a:a + 512] = bn[k]
            g[a:a + 512] = ((P[a:a + 512] - bp[k]) * bn[k]).sum(axis=1)
            far[a:a + 512] = dd[np.arange(len(k)), k] > maxd
        return g, nrm, far

    for _ in range(iters):
        g, nrm, far = gaps(pos)
        raw = np.where(((g < margin) & free & ~far)[:, None],
                       (margin - g)[:, None] * nrm, 0.0)
        field = np.zeros_like(raw)
        for a in range(0, len(pos), 512):
            dd = np.linalg.norm(pos[a:a + 512, None, :] - pos[None], axis=2)
            wgt = np.exp(-0.5 * (dd / (radius / 2.0)) ** 2)
            wgt[dd > radius] = 0.0
            # keep the strongest push nearby, spread smoothly
            mag = np.linalg.norm(raw, axis=1)
            best = np.argmax(wgt * mag[None], axis=1)
            field[a:a + 512] = raw[best] * wgt[np.arange(len(best)), best][:, None]
        field[~free] = 0.0
        pos = pos + field
    g, _, far = gaps(pos)
    for o, v in zip(idx, pos):
        struct.pack_into(">3f", d, o, *v)
    for nm in names:
        p, vc = bb[nm]
        pts = np.array([struct.unpack_from(">3f", d, p + 24 + 32 * i)
                        for i in range(vc)])
        struct.pack_into(">6f", d, p, *pts.min(axis=0), *pts.max(axis=0))
    mv = np.linalg.norm(pos - start, axis=1)
    near = ~far
    return {"moved": int((mv > 1e-6).sum()),
            "push_median": round(float(np.median(mv[mv > 1e-6])), 3)
            if (mv > 1e-6).any() else 0.0,
            "push_max": round(float(mv.max()), 3),
            "inside_after_pct": round(100.0 * float((g[near] < 0).mean()), 1),
            "deep_after_pct": round(100.0 * float((g[near] < -0.5).mean()), 1)}
