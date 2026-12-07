"""Build the target mesh: repoint, slot remap, rename/drop, uniform scale."""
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


def _remap_record(rec, id2name, target_names, jmap, override, trailer_n,
                  submesh, unmapped):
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

    out = bytearray(stock_bytes[:sl["bbox_off"]])
    out += struct.pack(">6f", *hdr["mesh_bbox"])
    out += struct.pack(">I", len(sel))
    unmapped = []
    for old in sel:
        s = subs[old]
        rec = bytearray(src[ranges[old][0]:ranges[old][1]])
        if s.name in rename:
            rec = _rename_record(rec, rename[s.name])
        out += _remap_record(rec, id2name, target_names, jmap, override,
                             len(sl["names"]), s.name, unmapped)
    if unmapped:
        lines = ["  sub=%s vert=%d jid=%r name=%r target=%r weight=%.4f" % row
                 for row in unmapped[:20]]
        raise Fail("unmapped nonzero-weight slots: %d\n%s"
                   % (len(unmapped), "\n".join(lines)))

    draws = prof["submeshes"].get("draws", "flat")
    if draws == "flat":
        entries = []
        for new, old in enumerate(sel):
            s = subs[old]
            path = s.material.encode("latin-1")
            entries.append((new, struct.pack("<I", len(path)) + path
                            + struct.pack(">III", new, 0, len(s.verts) - 1)))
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

    report = {"submeshes": len(sel), "draws": len(entries),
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
