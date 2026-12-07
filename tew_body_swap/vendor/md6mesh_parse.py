"""Vendored MD6 mesh container reader.

Provenance (copied 2026-12-07):
  repo  tew_map_export (main)
  file  scripts/md6mesh_parse.py
  sha256 98350b08ca135b7db3933e3203c822e83b430a3e6f4d51c7e27df4d40c0ac842

Local change: none.
Licence: MIT, "The TEW Knowledge authors" (same terms as the source repo).
"""

#!/usr/bin/env python3
"""md6mesh_parse.py -- decode Tango/id Tech 5 'MD6 mesh' (.md6mesh) files
(The Evil Within).  See md6mesh_format.md for the format notes.

    parse(path) -> (header_dict, subs)

Each element of `subs` is an `SubMesh` with the same interface as
lmb_parse.SubMesh (.name .flags .verts .indices .meta .topology .triangles())
plus .normals, .tangents, .joints, .material, .bbox.

Vertices are already in MODEL space (the bind pose); the stored per-joint
matrices are inverse-bind matrices (model -> joint) and are NOT applied.
Units are the same "render units" as LMB (128 = 1 map unit).
"""
import struct
import sys

HEADER_MAGIC = b"\x1a6MM"
VERTEX_SIZE = 32


def _triangles(indices, topology, vcount):
    lim = vcount
    if topology == "list":
        for k in range(0, len(indices) - 2, 3):
            a, b, c = indices[k], indices[k + 1], indices[k + 2]
            if a < lim and b < lim and c < lim and a != b and b != c and a != c:
                yield a, b, c
        return
    raise ValueError("md6mesh topology is always list")


class SubMesh:
    __slots__ = ("name", "flags", "verts", "indices", "meta", "topology",
                 "material", "normals", "tangents", "joints", "weights", "bbox",
                 "trailer", "skin_raw")

    def __init__(self, name, flags, verts, indices, meta, topology, material,
                 normals, tangents, joints, bbox, trailer, skin_raw=None):
        self.name = name
        self.flags = flags          # the u8 at the start of the submesh header (always 1 so far)
        self.verts = verts          # list[(x,y,z,u,v)]  model space, render units
        self.indices = indices      # flat list, triangle LIST
        self.meta = meta            # raw 24-byte bbox block
        self.topology = topology    # always "list"
        self.material = material    # material path string (also in .name? no: .name is the mesh/geometry name)
        self.normals = normals      # list[(nx,ny,nz)] unit length
        self.tangents = tangents    # list[(tx,ty,tz)]
        self.joints = joints        # list[(j0,j1,j2,j3)] raw bytes 28..31: joint index+1 (1-based into joint_names), see notes
        self.weights = None         # not stored: rigid skinning
        self.bbox = bbox            # (minx,miny,minz,maxx,maxy,maxz) as stored
        self.trailer = trailer      # raw 11-byte per-submesh trailer
        self.skin_raw = skin_raw    # raw vertex byte 23 (0 for rigid verts; multiples of 16 on blended verts; meaning unverified)

    def triangles(self):
        return _triangles(self.indices, self.topology, len(self.verts))


def _dec_n(b0, b1, b2):
    x, y, z = (b0 - 128) / 127.0, (b1 - 128) / 127.0, (b2 - 128) / 127.0
    l = (x * x + y * y + z * z) ** 0.5
    if l < 1e-6:
        return (0.0, 0.0, 1.0)
    return (x / l, y / l, z / l)


def parse(path, strict=True):
    d = open(path, "rb").read()
    if d[:4] != HEADER_MAGIC:
        raise ValueError("not an md6mesh: %r" % d[:8])
    if d[-4:] != HEADER_MAGIC:
        raise ValueError("missing trailing magic")
    stamp = struct.unpack_from(">I", d, 4)[0]
    bb_lo = struct.unpack_from(">3f", d, 8)
    bb_hi = struct.unpack_from(">3f", d, 20)
    n = d[0x30]
    names_off = struct.unpack_from(">I", d, 0x29)[0] + 0x2D
    p = names_off
    names = []
    for _ in range(n):
        l = struct.unpack_from("<I", d, p)[0]
        if not 0 < l < 256:
            raise ValueError("bad joint name length %d at %#x" % (l, p))
        names.append(d[p + 4:p + 4 + l].decode("latin-1"))
        p += 4 + l
    tier = (n + 7) // 8
    cap = 8 * tier
    mesh_bbox_off = p + 424 * tier - 4 * n
    ibm_off = mesh_bbox_off - 48 * cap
    ibms = []
    for j in range(n):
        m = struct.unpack_from(">12f", d, ibm_off + 48 * j)
        ibms.append(m)           # row-major 3x4: [r00 r01 r02 tx, r10 ..., r20 ...]
    mesh_bbox = struct.unpack_from(">6f", d, mesh_bbox_off)
    nsub = struct.unpack_from(">I", d, mesh_bbox_off + 24)[0]
    p = mesh_bbox_off + 28
    subs = []
    for si in range(nsub):
        nl = struct.unpack_from("<I", d, p)[0]; p += 4
        name = d[p:p + nl].decode("latin-1"); p += nl
        ml = struct.unpack_from("<I", d, p)[0]; p += 4
        mat = d[p:p + ml].decode("latin-1"); p += ml
        flags = d[p]
        vc, tri = struct.unpack_from(">II", d, p + 1)
        p += 9
        if vc > 1_000_000 or tri > 5_000_000:
            raise ValueError("bad counts vc=%d tri=%d" % (vc, tri))
        meta = d[p:p + 24]
        bbox = struct.unpack_from(">6f", d, p)
        p += 24
        end = p + 32 * vc + 6 * tri + 11
        if end > len(d):
            raise ValueError("submesh %r overruns file" % name)
        verts, normals, tangents, joints, skin_raw = [], [], [], [], []
        for _v in range(vc):
            x, y, z, u, v = struct.unpack_from(">5f", d, p)
            verts.append((x, y, z, u, v))
            normals.append(_dec_n(d[p + 20], d[p + 21], d[p + 22]))
            tangents.append(_dec_n(d[p + 24], d[p + 25], d[p + 26]))
            joints.append(tuple(d[p + 28:p + 32]))
            skin_raw.append(d[p + 23])
            p += 32
        indices = list(struct.unpack_from(">%dH" % (3 * tri), d, p))
        p += 6 * tri
        trailer = d[p:p + 11]
        p += 11
        subs.append(SubMesh(name, flags, verts, indices, meta, "list", mat,
                            normals, tangents, joints, bbox, trailer, skin_raw))
    # material table: u32 BE count, then count x [u32 LE len, path, u32 BE idx, 7 x 00, u8 ?]
    cnt = struct.unpack_from(">I", d, p)[0]
    p += 4
    mats = []
    for _ in range(cnt):
        l = struct.unpack_from("<I", d, p)[0]; p += 4
        mp = d[p:p + l].decode("latin-1"); p += l
        idx = struct.unpack_from(">I", d, p)[0]; p += 4
        extra = d[p:p + 8]; p += 8
        mats.append((idx, mp, extra))
    hdr = dict(stamp=stamp, bbox_default=(bb_lo, bb_hi), joint_names=names,
               inverse_bind=ibms, mesh_bbox=mesh_bbox, num_submeshes=nsub,
               materials=mats, cursor_end=p, file_size=len(d),
               joint_tier=tier)
    if strict and p + 4 != len(d):
        raise ValueError("parse ended at %d, file is %d" % (p + 4, len(d)))
    return hdr, subs


def main(argv):
    for path in argv[1:]:
        h, subs = parse(path)
        print("%s  joints=%d subs=%d end=%d/%d" % (path, len(h["joint_names"]), len(subs),
              h["cursor_end"] + 4, h["file_size"]))
        for s in subs:
            xs = [v[0] for v in s.verts]; ys = [v[1] for v in s.verts]; zs = [v[2] for v in s.verts]
            print("  %-34s v=%-5d t=%-5d x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f  %s" % (
                s.name, len(s.verts), len(s.indices) // 3, min(xs), max(xs), min(ys), max(ys),
                min(zs), max(zs), s.material))


if __name__ == "__main__":
    main(sys.argv)
