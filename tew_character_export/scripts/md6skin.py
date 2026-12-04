#!/usr/bin/env python3
"""md6skin.py -- read the skeleton/skin tables of a `.md6mesh` that md6mesh_parse leaves raw.

The map pipeline's parser returns joint names, inverse-bind matrices and the four
per-vertex joint bytes, but not the mapping between those bytes and the joint
tables.  This module reconstructs it (verified on pl0000/pl0001/pl0010/pl0020 and
a rigid prop):

    every .md6mesh stores, between the joint names and the IBM table, a list of
    `8*ceil(n/8) - 1` bytes: entry `k` (0-based) is the joint id stored in slot
    `k+1`, so `joint_names[k+1]` / `inverse_bind[k+1]` describe that joint.

    for a per-vertex joint id J, the joint's slot is
        slot = (index of J in that permutation list) + 1
    and `joint_names[slot]` / `inverse_bind[slot]` are that joint's name and IBM.

    `joint_names[0]` is `origin` and never appears in the list: it is the
    implicit root.  Ids `1..n-1` are the real joints, the last `8*ceil(n/8) - n`
    list ids are padding and carry no name.

Checked against geometry: hair vertices (id 72) map to `head`, eyes (82/83) to
`r_eye`/`l_eye`, beard (81) to `jaw`, boots (44/45/49/50) to
`r_foot`/`l_foot`/`r_toe`/`l_toe`, on every file that was tested.

The IBM table in the file has `8*ceil(n/8)` entries (padding entries are
identity).  `load()` reads all of them, so `ibm()` never returns None for a
known id; `is_padding()` marks the trailing ids that have no joint name.

Weight byte (vertex byte 23):
  * 2 distinct joint ids: 16 levels (0, 16, ... 240); it is the weight of the
    *second* id (id[1]); id[0] gets 1-w.  Verified on the beard: w correlates
    -0.83 with the projection along head->jaw.
  * 3-4 distinct ids: arbitrary 0..224.  Consistent with two packed 4-bit
    weights (two 2-bone skins) but not proven; treat as unresolved.
"""
import struct

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import md6mesh_parse
except ImportError:                     # standalone run: ask config for the map scripts
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import config
    config.add_map_scripts_to_path()
    import md6mesh_parse


class Skin:
    __slots__ = ("header", "subs", "perm", "slots", "ibms", "file_size")

    def __init__(self, header, subs, perm, ibms=None):
        self.header = header
        self.subs = subs
        self.perm = perm
        # joint id (1-based byte value) -> slot (index into header arrays)
        self.slots = {}
        # the list entries are 1-based joint ids; values above n are padding
        for pos, jid in enumerate(perm):
            self.slots.setdefault(jid, pos + 1)
        # the full 8t-entry IBM table, padding slots included (identity); the
        # parser only returns the first n, so a joint at slot == n would have
        # been silently dropped before this was read.
        self.ibms = ibms if ibms is not None else header["inverse_bind"]
        self.file_size = header["file_size"]

    def slot(self, jid):
        return self.slots.get(jid)

    def is_padding(self, jid):
        """True for the trailing list ids that have no joint name."""
        s = self.slots.get(jid)
        return s is None or s >= len(self.header["joint_names"])

    def real_ids(self):
        return sorted(j for j in self.slots if not self.is_padding(j))

    def name(self, jid):
        slot = self.slots.get(jid)
        if slot is None:
            return "?id%d" % jid
        names = self.header["joint_names"]
        return names[slot] if slot < len(names) else "?slot%d" % slot

    def ibm(self, jid):
        slot = self.slots.get(jid)
        if slot is None or slot >= len(self.ibms):
            return None
        return self.ibms[slot]

    def position(self, jid):
        m = self.ibm(jid)
        if m is None:
            return None
        r = (m[0:3], m[4:7], m[8:11])
        t = (m[3], m[7], m[11])
        return tuple(-sum(r[k][c] * t[k] for k in range(3)) for c in range(3))


def _perm_offset(d, header):
    """File offset of the 8t-1 byte joint-id permutation list."""
    n = len(header["joint_names"])
    t = (n + 7) // 8
    names_off = struct.unpack_from(">I", d, 0x29)[0] + 0x2D
    p = names_off
    for _ in range(n):
        ln = struct.unpack_from("<I", d, p)[0]
        p += 4 + ln
    mesh_bbox_off = p + 424 * t - 4 * n
    ibm_off = mesh_bbox_off - 48 * 8 * t
    return ibm_off - (8 * t - 1)


def load(path):
    header, subs = md6mesh_parse.parse(path)
    d = open(path, "rb").read()
    n = len(header["joint_names"])
    t = (n + 7) // 8
    perm_off = _perm_offset(d, header)
    perm = list(d[perm_off:perm_off + (8 * t - 1)])
    # the file's IBM table has 8t entries; md6mesh_parse returns the first n
    ibm_off = perm_off + (8 * t - 1)
    ibms = [struct.unpack_from(">12f", d, ibm_off + 48 * j) for j in range(8 * t)]
    return Skin(header, subs, perm, ibms)


if __name__ == "__main__":
    import sys
    s = load(sys.argv[1])
    h = s.header
    print("%d joints, %d slots, permutation %d entries"
          % (len(h["joint_names"]), len(s.slots), len(s.perm)))
    for jid in sorted(s.slots):
        p = s.position(jid)
        print("id %3d -> %-26s (%5.1f, %5.1f, %5.1f)"
              % (jid, s.name(jid), p[0], p[1], p[2]))
