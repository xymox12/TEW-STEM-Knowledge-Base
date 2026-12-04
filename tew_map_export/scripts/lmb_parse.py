#!/usr/bin/env python3
"""lmb_parse.py -- decode Tango 'LMB' level-mesh resources (The Evil Within).

Layout (derived from shipped files; little/big-endian mix is real):

    header
      0..3    \x18LMB
      4..7    version/flags
      8..11   u32 BE  numSubmeshes
      12..    submeshes start immediately

    per submesh
      u32 LE  materialNameLength
      char    materialName[]
      u32 BE  marker                 (0xFFFFFFFF, or 1 in some cooked variants)
      u32 BE  vertexCount
      u32 BE  indexCount
      u32 BE  flags                  31 = triangle LIST, 543 = triangle STRIP
      u8[40]  metadata               (uv scale/offset etc.; not needed to draw)
      vertex[vertexCount]            32 bytes each:
            f32 BE x, y, z            mesh-local position in RENDER units
            f32 BE u, v
            u32    packed normal
            u32    packed tangent
            u8[4]  RGBA
      u16 BE  indices[indexCount]
      u8[32]  submesh footer

    material table after the last submesh (ignored)

2026-11-11 fix: the metadata block is 40 bytes, not 72, and each submesh has
a 32-byte footer.  The old parser read 72 + 32*v + 2*i, which lands on the
next submesh by coincidence (72 = 40 + 32) but shifts every vertex by one,
reads the index buffer 16 indices late and puts index bytes into the last
vertex -- the cause of the "spiky", wrongly joined render.  flags 31 buffers
are plain triangle lists (indexCount == vertexCount, no 0xFFFF), flags 543
buffers are strips with 0xFFFF restarts.

Positions are mesh-local render units. Divide by 128 for local map units, then
apply the instance transform; LMB does not store that transform.
"""

import struct
import sys

META_SIZE = 40
FOOTER_SIZE = 32
VERTEX_SIZE = 32


class SubMesh:
    __slots__ = ("name", "flags", "verts", "indices", "meta", "topology")

    def __init__(self, name, flags, verts, indices, meta, topology):
        self.name = name
        self.flags = flags
        self.verts = verts        # list[(x,y,z,u,v)]
        self.indices = indices    # list[int], raw buffer (0xFFFF = restart for strips)
        self.meta = meta
        self.topology = topology  # "list" or "strip"

    def triangles(self):
        return triangles(self.indices, self.topology, len(self.verts))



import hashlib as _hashlib
import os as _os


def cache_name(resource_path):
    """Cache file name for a package resource path (MAPF-OI-41).

    Keyed by the full package path, not the basename: several LMB basenames
    (ye_iron_plate_01_ng, kk_bed_00_ng, kn_mirror_00_ng, ye_tile_column_00)
    exist in two folders with different meshes. The name keeps the basename for
    readability and appends 12 hex digits of sha1(lowercased full path), so
    the extension (.bmodel / .lwo, which picks the parser) is unchanged.
    """
    p = resource_path.replace("\\", "/").lower()
    base = p.rsplit("/", 1)[-1]
    stem, ext = _os.path.splitext(base)
    return "%s__%s%s" % (stem, _hashlib.sha1(p.encode("utf-8")).hexdigest()[:12], ext)


def topology_of(flags, indices):
    if 0xFFFF in indices:
        return "strip"
    if flags == 31 and len(indices) % 3 == 0:
        return "list"
    if flags == 543:
        return "strip"
    return "list" if len(indices) % 3 == 0 else "strip"


def triangles(indices, topology="strip", vcount=None):
    """Yield (a, b, c) triangles; drops degenerate/out-of-range ones."""
    lim = vcount if vcount is not None else 0xFFFF
    if topology == "list":
        for k in range(0, len(indices) - 2, 3):
            a, b, c = indices[k], indices[k + 1], indices[k + 2]
            if a < lim and b < lim and c < lim and a != b and b != c and a != c:
                yield a, b, c
        return
    strip = []
    for i in indices:
        if i == 0xFFFF:
            strip = []
            continue
        strip.append(i)
        if len(strip) >= 3:
            a, b, c = strip[-3], strip[-2], strip[-1]
            if a == b or b == c or a == c or max(a, b, c) >= lim:
                continue
            if (len(strip) & 1) == 0:  # alternate winding
                yield a, b, c
            else:
                yield a, c, b


def parse(path):
    d = open(path, "rb").read()
    if d[:4] != b"\x18LMB":
        raise ValueError("not an LMB file: %r" % d[:8])
    num = struct.unpack_from(">I", d, 8)[0]
    pos = 12
    mesh_name = ""

    subs = []
    for _ in range(num):
        mlen = struct.unpack_from("<I", d, pos)[0]
        if not 0 < mlen < 512:
            raise ValueError("bad material name length %d at %d" % (mlen, pos))
        pos += 4
        mname = d[pos:pos + mlen].decode("latin-1")
        pos += mlen
        marker, vcount, icount, flags = struct.unpack_from(">4I", d, pos)
        pos += 16
        if not (0 <= vcount < 10_000_000 and 0 <= icount < 50_000_000 and
                flags < 1_000_000):
            raise ValueError("bad submesh counts marker=%08x v=%d i=%d flags=%d at %d"
                             % (marker, vcount, icount, flags, pos))
        end = pos + META_SIZE + VERTEX_SIZE * vcount + 2 * icount + FOOTER_SIZE
        if end > len(d):
            raise ValueError("submesh %r overruns file (%d > %d)" % (mname, end, len(d)))
        meta = d[pos:pos + META_SIZE]
        pos += META_SIZE
        verts = []
        for _v in range(vcount):
            x, y, z, u, vv = struct.unpack_from(">5f", d, pos)
            verts.append((x, y, z, u, vv))
            pos += VERTEX_SIZE
        indices = list(struct.unpack_from(">%dH" % icount, d, pos))
        pos += 2 * icount + FOOTER_SIZE
        subs.append(SubMesh(mname, flags, verts, indices, meta,
                            topology_of(flags, indices)))

    return mesh_name, subs, pos, len(d)


def main(argv):
    path = argv[1]
    name, subs, end, size = parse(path)
    print("mesh %r  submeshes %d  consumed %d / %d" % (name, len(subs), end, size))
    tv = tt = 0
    xmin = ymin = zmin = 1e30
    xmax = ymax = zmax = -1e30
    for s in subs:
        nt = sum(1 for _ in s.triangles())
        tv += len(s.verts)
        tt += nt
        if not s.verts:
            continue
        xs = [p[0] for p in s.verts]; ys = [p[1] for p in s.verts]; zs = [p[2] for p in s.verts]
        xmin = min(xmin, min(xs)); xmax = max(xmax, max(xs))
        ymin = min(ymin, min(ys)); ymax = max(ymax, max(ys))
        zmin = min(zmin, min(zs)); zmax = max(zmax, max(zs))
        print("  %-52s v=%-6d i=%-6d fl=%-4d %-5s tris=%-6d x %8.0f..%8.0f y %8.0f..%8.0f z %7.0f..%7.0f"
              % (s.name, len(s.verts), len(s.indices), s.flags, s.topology, nt,
                 min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
    print("total verts %d  tris %d" % (tv, tt))
    print("render bbox x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f"
          % (xmin, xmax, ymin, ymax, zmin, zmax))
    print("local  bbox x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f"
          % (xmin / 128, xmax / 128, ymin / 128, ymax / 128, zmin / 128, zmax / 128))


if __name__ == "__main__":
    main(sys.argv)
