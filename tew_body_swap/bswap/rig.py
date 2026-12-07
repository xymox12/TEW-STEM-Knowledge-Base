"""MD6 character mesh layout: names, permutation, IBMs, pivots, submesh ranges.

This is the builder-side format layer.  The checker deliberately implements its
own copy of this reading (see checker.py), as the two sides of the check must
not share code that decides what a joint id means.
"""
import struct

import numpy as np


def read_layout(d):
    n = d[0x30]
    names_off = struct.unpack_from(">I", d, 0x29)[0] + 0x2D
    p = names_off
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
    parents = list(struct.unpack_from(">%dh" % n, d, 0x5D + 40 * cap))

    id2name, name2id, slot_of, pivots = {}, {}, {}, {}
    for s in range(len(perm)):
        jid = perm[s]
        if jid == 0 or s + 1 >= n:
            continue
        nm = names[s + 1]
        id2name[jid] = nm
        name2id.setdefault(nm, jid)
        slot_of[jid] = s + 1
        m = ibms[s + 1]
        r = np.array([[m[0], m[1], m[2]], [m[4], m[5], m[6]],
                      [m[8], m[9], m[10]]])
        pivots[nm] = -r.T @ np.array([m[3], m[7], m[11]])
    return dict(n=n, names=names, perm=perm, tier=tier, cap=cap,
                bbox_off=bbox_off, ibm_off=ibm_off, ibms=ibms, parents=parents,
                id2name=id2name, name2id=name2id, slot_of=slot_of,
                pivots=pivots,
                mesh_bbox=struct.unpack_from(">6f", d, bbox_off))


def submesh_ranges(d, bbox_off):
    """(start, end) byte range of each submesh record, and the draw-table start."""
    nsub = struct.unpack_from(">I", d, bbox_off + 24)[0]
    p = bbox_off + 28
    out = []
    for _ in range(nsub):
        s = p
        nl = struct.unpack_from("<I", d, p)[0]
        p += 4 + nl
        ml = struct.unpack_from("<I", d, p)[0]
        p += 4 + ml
        p += 1
        vc, tri = struct.unpack_from(">II", d, p)
        p += 8 + 24 + 32 * vc + 6 * tri + 11
        out.append((s, p))
    return out, p


def submesh_blocks(d, bbox_off):
    """(bbox offset, vertex count, triangle count, record end) per submesh."""
    nsub = struct.unpack_from(">I", d, bbox_off + 24)[0]
    p = bbox_off + 28
    out = []
    for _ in range(nsub):
        nl = struct.unpack_from("<I", d, p)[0]
        p += 4 + nl
        ml = struct.unpack_from("<I", d, p)[0]
        p += 4 + ml
        p += 1
        vc, tri = struct.unpack_from(">II", d, p)
        p += 8
        end = p + 24 + 32 * vc + 6 * tri + 11
        out.append((p, vc, tri, end))
        p = end
    return out


def decode_weights(b):
    """Nested decode: h and l nibbles / 16 (best supported, CHR-O01)."""
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    return ((1 - l) * (1 - h), (1 - l) * h, l * (1 - h), l * h)


def fit_scale(src_pivots, tgt_pivots, names):
    """Least-squares uniform scale through the origin over `names`."""
    a = np.array([src_pivots[n] for n in names])
    b = np.array([tgt_pivots[n] for n in names])
    s = float((a * b).sum() / (a * a).sum())
    r = s * a - b
    res = np.linalg.norm(r, axis=1)
    res_s = np.linalg.norm(r - r.mean(axis=0), axis=1)
    ratios = np.linalg.norm(b, axis=1) / np.maximum(
        np.linalg.norm(a, axis=1), 1e-9)
    order = np.argsort(-res)
    return {
        "factor": s,
        "joints": len(names),
        "residual_median": float(np.median(res)),
        "residual_p90": float(np.percentile(res, 90)),
        "residual_max": float(res.max()) if len(res) else 0.0,
        "shift_median": float(np.median(res_s)),
        "shift_p90": float(np.percentile(res_s, 90)),
        "ratio_p10": float(np.percentile(ratios, 10)),
        "ratio_p50": float(np.percentile(ratios, 50)),
        "ratio_p90": float(np.percentile(ratios, 90)),
        "worst": [{"joint": names[i], "residual": round(float(res[i]), 3)}
                  for i in order[:5]],
    }
