#!/usr/bin/env python3
"""
tango_world_offline.py -- decode The Evil Within world collision fully offline.

Input is the ``world`` resource extracted from a .tangoresource by
tango_extract.py.  The file is 8 concatenated Havok 2013 binary tagfiles; each
holds an ``hkpBvCompressedMeshShape``.  This tool parses the tagfiles without
the game running and writes OBJ/PLY.

The binary tagfile object encoding used here (reversed from EvilWithin.exe and
verified against the live, deserialised shapes):

* metadata: class / member table with signed-LEB128 varints and string refs
  (a referenced string N resolves to literalPool[N-2]);
* object: class index -> present-member bitmap -> values, parents first;
* an array is ``count varint`` then ``header byte`` then the data:
    header 0x01  raw elements (used for structs / fixed arrays)
    header 0x08  integer elements, signed LEB128
    header 0x10  64-bit integer elements, signed LEB128
    header 0x06  vector elements (3 floats each)
* an array of structs is **column-major**: one bitmap for the whole array,
  then each present member as a column across all elements.  A nested struct
  member is itself a bitmap + its members' columns.  A nested array member is
  stored per element (count/header/data) and concatenated.

Mesh decode is identical to tango_collision_live.py:
  * section s owns (nodes.size+1)/2 consecutive primitives;
  * each primitive is 4 local vertex indices;
      local <  numPackedVertices -> packedVertices[firstPackedVertex+local]
      else -> sharedVertices[sharedVerticesIndex[sharedBase+local-P]]
  * packed vertex: x=v&0x7FF, y=(v>>11)&0x7FF, z=(v>>22)&0x3FF,
      pos = codecParms.min + codecParms.scale*index;
  * shared vertex (u64): 21/21/22 bits over the tree domain;
  * indices[3]==indices[2] means triangle; DE AD DE AD is a sentinel.

Usage:
    python tango_world_offline.py <world> <out_dir> [--blocks 1,2,3]
"""

import argparse, json, os, struct, sys

MAGIC = bytes.fromhex("1e0db0cacefa11d0")


def rd(b, p):
    x = b[p]; p += 1
    sign = x & 1
    mag = (x >> 1) & 0x3F
    sh = 6
    while x & 0x80:
        x = b[p]; p += 1
        mag |= (x & 0x7F) << sh
        sh += 7
    return (-mag if sign else mag), p


def rd_ref(b, p):
    x = b[p]; p += 1
    ref = x & 1
    mag = (x >> 1) & 0x3F
    sh = 6
    while x & 0x80:
        x = b[p]; p += 1
        mag |= (x & 0x7F) << sh
        sh += 7
    return mag, ref, p


def split_blocks(data):
    idx = []
    s = 0
    while True:
        i = data.find(MAGIC, s)
        if i < 0:
            break
        idx.append(i)
        s = i + 1
    return [(idx[k], idx[k + 1] if k + 1 < len(idx) else len(data))
            for k in range(len(idx))]


class Schema:
    def __init__(self, blk):
        self.b = blk
        self.pool = []
        self.classes = []
        p = 8
        _, p = rd(blk, p)
        _, p = rd(blk, p)
        _, p = self.strref(p)
        for _ in range(4):
            _, p = rd(blk, p)
        tag, p = rd(blk, p)
        while tag == 2:
            name, p = self.strref(p)
            cver, p = rd(blk, p)
            parent, p = rd(blk, p)
            nm, p = rd(blk, p)
            mem = []
            for _ in range(nm):
                mn, p = self.strref(p)
                mt, p = rd(blk, p)
                ex = None
                if mt in (9, 25):
                    ex, p = self.strref(p)
                elif mt in (33, 35):
                    ex, p = rd(blk, p)
                mem.append((mn, mt, ex))
            self.classes.append((name, cver, parent, mem))
            tag, p = rd(blk, p)
        self.metaend = p
        self.names = [self.res(c[0]) for c in self.classes]
        self.name2idx = {}
        for i, n in enumerate(self.names):
            self.name2idx.setdefault(n, i)
        self.flat = []
        for i, (nm, ver, parent, mem) in enumerate(self.classes):
            chain = []
            k = parent - 1 if parent else -1
            while k >= 0:
                chain.append(k)
                pk = self.classes[k][2]
                k = pk - 1 if pk else -1
            chain.reverse()
            mm = []
            for ci in chain:
                mm.extend(self.classes[ci][3])
            mm.extend(mem)
            self.flat.append(mm)

    def strref(self, p):
        mag, ref, p = rd_ref(self.b, p)
        if ref:
            return ("R", mag), p
        s = self.b[p:p + mag].decode("latin-1", "replace")
        self.pool.append(s)
        return ("L", s), p + mag

    def res(self, x):
        if x is None:
            return None
        k, v = x
        if k == "L":
            return v
        return self.pool[v - 2] if 0 <= v - 2 < len(self.pool) else "<ref%d>" % v

    def tn(self, ex):
        return self.res(ex) if isinstance(ex, tuple) else None


class Reader:
    def __init__(self, blk, schema):
        self.b = blk
        self.s = schema

    def single(self, pos, cls):
        mem = self.s.flat[cls]
        nbm = (len(mem) + 7) // 8
        bm = self.b[pos:pos + nbm]
        pos += nbm
        out = {}
        for i, (mn, mt, ex) in enumerate(mem):
            if bm[i >> 3] & (1 << (i & 7)):
                out[i], pos = self.single_value(pos, mt, ex)
        return out, pos

    def single_value(self, pos, mt, ex):
        b = self.b
        if mt == 0:
            return struct.unpack_from("<i", b, pos)[0], pos + 4
        if mt == 1:
            return b[pos], pos + 1
        if mt == 2:
            return rd(b, pos)
        if mt == 3:
            return struct.unpack_from("<f", b, pos)[0], pos + 4
        if mt == 4:
            return struct.unpack_from("<4f", b, pos), pos + 16
        if mt == 9:
            return self.single(pos, self.s.name2idx[self.s.tn(ex)])
        if mt == 25:
            return self.array_struct(pos, self.s.name2idx[self.s.tn(ex)])
        if mt == 18:
            return self.array_int(pos)
        if mt == 26:
            return self.array_str(pos)
        if mt & 0xF == 1 and (mt & 0x20):
            n = ex if isinstance(ex, int) else 0
            return list(b[pos:pos + n]), pos + n
        if mt & 0xF == 3 and (mt & 0x20):
            n = ex if isinstance(ex, int) else 0
            return struct.unpack_from("<%df" % n, b, pos), pos + 4 * n
        raise ValueError("single mt=%d at %#x" % (mt, pos))

    def array_int(self, pos):
        cnt, pos = rd(self.b, pos)
        hdr = self.b[pos]
        pos += 1
        vals = []
        for _ in range(cnt):
            if hdr in (0x08, 0x10):
                v, pos = rd(self.b, pos)
            elif hdr == 0x01:
                v = struct.unpack_from("<I", self.b, pos)[0]
                pos += 4
            else:
                raise ValueError("array_int hdr %#x at %#x" % (hdr, pos - 1))
            vals.append(v)
        return vals, pos

    def array_str(self, pos):
        cnt, pos = rd(self.b, pos)
        _, pos = rd(self.b, pos)
        out = []
        for _ in range(cnt):
            mag, ref, pos = rd_ref(self.b, pos)
            if ref:
                out.append(None)
            else:
                out.append(self.b[pos:pos + mag])
                pos += mag
        return out, pos

    def array_struct(self, pos, cls):
        mem = self.s.flat[cls]
        cnt, pos = rd(self.b, pos)
        nbm = (len(mem) + 7) // 8
        bm = self.b[pos:pos + nbm]
        pos += nbm
        present = [i for i in range(len(mem)) if bm[i >> 3] & (1 << (i & 7))]
        cols = {}
        for i in present:
            mn, mt, ex = mem[i]
            if mt == 25:
                arr = []
                for _ in range(cnt):
                    e, pos = self.array_struct(pos, self.s.name2idx[self.s.tn(ex)])
                    arr.append(e)
                cols[i] = arr
            elif mt == 9:
                cols[i], pos = self.struct_column(pos, self.s.name2idx[self.s.tn(ex)], cnt)
            else:
                cols[i], pos = self.scalar_column(pos, mt, ex, cnt)
        return [{i: cols[i][e] for i in present} for e in range(cnt)], pos

    def struct_column(self, pos, cls, cnt):
        mem = self.s.flat[cls]
        nbm = (len(mem) + 7) // 8
        bm = self.b[pos:pos + nbm]
        pos += nbm
        present = [i for i in range(len(mem)) if bm[i >> 3] & (1 << (i & 7))]
        cols = {}
        for i in present:
            mn, mt, ex = mem[i]
            if mt == 9:
                cols[i], pos = self.struct_column(pos, self.s.name2idx[self.s.tn(ex)], cnt)
            elif mt == 25:
                arr = []
                for _ in range(cnt):
                    e, pos = self.array_struct(pos, self.s.name2idx[self.s.tn(ex)])
                    arr.append(e)
                cols[i] = arr
            else:
                cols[i], pos = self.scalar_column(pos, mt, ex, cnt)
        return [{i: cols[i][e] for i in present} for e in range(cnt)], pos

    def scalar_column(self, pos, mt, ex, cnt):
        b = self.b
        base = mt & 0xF
        if base == 1 and (mt & 0x20):
            n = ex if isinstance(ex, int) else 0
            return [list(b[pos + e * n:pos + (e + 1) * n]) for e in range(cnt)], pos + cnt * n
        if base == 3 and (mt & 0x20):
            n = ex if isinstance(ex, int) else 0
            return [struct.unpack_from("<%df" % n, b, pos + e * 4 * n) for e in range(cnt)], pos + cnt * 4 * n
        if mt == 0:
            return [struct.unpack_from("<i", b, pos + 4 * e)[0] for e in range(cnt)], pos + cnt * 4
        if mt == 1:
            return [b[pos + e] for e in range(cnt)], pos + cnt
        if mt == 2:
            hdr = b[pos]
            pos += 1
            if hdr not in (0x08, 0x10):
                raise ValueError("varint col hdr %#x at %#x" % (hdr, pos - 1))
            vals = []
            for _ in range(cnt):
                v, pos = rd(b, pos)
                vals.append(v)
            return vals, pos
        if mt == 3:
            return [struct.unpack_from("<f", b, pos + 4 * e)[0] for e in range(cnt)], pos + cnt * 4
        if mt == 4:
            hdr = b[pos]
            pos += 1
            if hdr != 0x06:
                raise ValueError("vec4 col hdr %#x at %#x" % (hdr, pos - 1))
            return [struct.unpack_from("<3f", b, pos + 12 * e) for e in range(cnt)], pos + cnt * 12
        raise ValueError("scalar mt=%d at %#x" % (mt, pos))


# ---------------------------------------------------------------------------
# block -> decoded arrays
# ---------------------------------------------------------------------------

def read_block(blk, schema):
    r = Reader(blk, schema)
    pos = schema.metaend
    clsidx, pos = rd(blk, pos)
    root, pos = r.single(pos, clsidx - 1)
    tree_idx = None
    for i, (mn, mt, ex) in enumerate(schema.flat[clsidx - 1]):
        if schema.res(mn) == "tree":
            tree_idx = i
    if tree_idx not in root:
        raise ValueError("no tree member")
    tree = root[tree_idx]
    tcls = schema.name2idx["hkpBvCompressedMeshShapeTree"]
    tflat = schema.flat[tcls]

    def get(name):
        for i, (mn, mt, ex) in enumerate(tflat):
            if schema.res(mn) == name:
                return tree.get(i)
        return None

    dom = get("domain")
    out = {
        "domain": (list(dom[0])[:3], list(dom[1])[:3]) if dom else None,
        "nodes": get("nodes"),
        "sections": get("sections"),
        "primitives": get("primitives"),
        "sharedVerticesIndex": get("sharedVerticesIndex"),
        "packedVertices": get("packedVertices"),
        "sharedVertices": get("sharedVertices"),
        "primitiveDataRuns": get("primitiveDataRuns"),
    }
    return out


# ---------------------------------------------------------------------------
# mesh
# ---------------------------------------------------------------------------

def decode_packed(v, codec):
    mn, sc = codec[0:3], codec[3:6]
    return (mn[0] + sc[0] * (v & 0x7FF),
            mn[1] + sc[1] * ((v >> 11) & 0x7FF),
            mn[2] + sc[2] * ((v >> 22) & 0x3FF))


def decode_shared(v, dmin, dmax):
    sx = (dmax[0] - dmin[0]) / float((1 << 21) - 1)
    sy = (dmax[1] - dmin[1]) / float((1 << 21) - 1)
    sz = (dmax[2] - dmin[2]) / float((1 << 22) - 1)
    return (dmin[0] + (v & 0x1FFFFF) * sx,
            dmin[1] + ((v >> 21) & 0x1FFFFF) * sy,
            dmin[2] + ((v >> 42) & 0x3FFFFF) * sz)


def build_mesh(d):
    pv = [v & 0xFFFFFFFF for v in (d["packedVertices"] or [])]
    sv = [v & 0xFFFFFFFFFFFFFFFF for v in (d["sharedVertices"] or [])]
    svi = [v & 0xFFFF for v in (d["sharedVerticesIndex"] or [])]
    prims = b"".join(bytes(p[0]) for p in (d["primitives"] or []))
    dmin, dmax = d["domain"]
    verts, faces = [], []
    sbase = 0
    pstart = 0
    for sec in d["sections"]:
        P = sec.get(7, 0)
        S = sec.get(8, 0)
        F = sec.get(3, 0)
        cnt = (len(sec[0]) + 1) // 2
        vmap = {}
        for k in range(P):
            vmap[k] = len(verts)
            verts.append(decode_packed(pv[F + k], sec[2]))
        for k in range(S):
            vmap[P + k] = len(verts)
            verts.append(decode_shared(sv[svi[sbase + k]], dmin, dmax))
        lim = P + S
        for pi in range(pstart, pstart + cnt):
            b = prims[pi * 4:pi * 4 + 4]
            if b == bytes([0xDE, 0xAD, 0xDE, 0xAD]):
                continue
            idx = [vmap[x] for x in b if x < lim]
            if len(idx) == 4 and b[3] == b[2]:
                idx = idx[:3]
            if len(idx) >= 3:
                faces.append(idx)
        pstart += cnt
        sbase += S
    return verts, faces


def write_obj(path, verts, faces):
    with open(path, "w") as f:
        f.write("# The Evil Within collision mesh (offline decode)\n")
        for p in verts:
            f.write("v %.5f %.5f %.5f\n" % p)
        for q in faces:
            f.write("f " + " ".join(str(i + 1) for i in q) + "\n")


def write_ply(path, verts, faces):
    with open(path, "w") as f:
        f.write("ply\nformat ascii 1.0\n")
        f.write("element vertex %d\nproperty float x\nproperty float y\n"
                "property float z\n" % len(verts))
        f.write("element face %d\nproperty list uchar int vertex_indices\n"
                "end_header\n" % len(faces))
        for p in verts:
            f.write("%.5f %.5f %.5f\n" % p)
        for q in faces:
            f.write("%d %s\n" % (len(q), " ".join(str(i) for i in q)))


def write_svg(path, verts, faces):
    """Top-down (X/Y) wireframe; walls (horizontal normals) brighter."""
    if not verts:
        return
    xs = [p[0] for p in verts]
    ys = [p[1] for p in verts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    W = 1600
    H = max(200, min(1600, int(W * (maxy - miny) / max(maxx - minx, 1e-6))))
    sc = min((W - 40) / max(maxx - minx, 1e-6), (H - 40) / max(maxy - miny, 1e-6))

    def proj(p):
        return (20 + (p[0] - minx) * sc, 20 + (maxy - p[1]) * sc)

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d">' % (W, H, W, H),
           '<rect width="%d" height="%d" fill="#101010"/>' % (W, H)]
    for face in faces:
        p = [verts[i] for i in face]
        ax, ay, az = p[1][0]-p[0][0], p[1][1]-p[0][1], p[1][2]-p[0][2]
        bx, by, bz = p[2][0]-p[0][0], p[2][1]-p[0][1], p[2][2]-p[0][2]
        nx, ny, nz = ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx
        l = (nx*nx+ny*ny+nz*nz) ** 0.5 or 1.0
        wall = abs(nz / l) < 0.5
        d = " ".join("%.1f,%.1f" % proj(q) for q in p)
        out.append('<polygon points="%s" fill="none" stroke="%s" '
                   'stroke-width="%.1f" stroke-opacity="%.2f"/>'
                   % (d, "#ff6060" if wall else "#60a0ff",
                      1.4 if wall else 0.5, 0.95 if wall else 0.3))
    out.append("</svg>")
    open(path, "w").write("\n".join(out))
    print("wrote", path)



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("world")
    ap.add_argument("out")
    ap.add_argument("--blocks", default="all")
    args = ap.parse_args()
    data = open(args.world, "rb").read()
    spans = split_blocks(data)
    os.makedirs(args.out, exist_ok=True)
    decoded = {}
    for bi, (a, b) in enumerate(spans):
        blk = data[a:b]
        schema = Schema(blk)
        d = read_block(blk, schema)
        decoded[str(bi)] = d
        secs = d["sections"] or []
        print("block %d: nodes=%d sections=%d prims=%d svi=%d pv=%d sv=%d pdr=%d"
              % (bi, len(d["nodes"] or []), len(secs), len(d["primitives"] or []),
                 len(d["sharedVerticesIndex"] or []), len(d["packedVertices"] or []),
                 len(d["sharedVertices"] or []), len(d["primitiveDataRuns"] or [])))
    json.dump(decoded, open(os.path.join(args.out, "offline_dump.json"), "w"))

    blocks = (sorted(int(k) for k in decoded) if args.blocks == "all"
              else [int(x) for x in args.blocks.split(",")])
    verts, faces = [], []
    for bi in blocks:
        v, f = build_mesh(decoded[str(bi)])
        off = len(verts)
        verts.extend(v)
        faces.extend([[i + off for i in q] for q in f])
        print("  block %d: %d verts, %d faces" % (bi, len(v), len(f)))
    write_obj(os.path.join(args.out, "collision_offline.obj"), verts, faces)
    write_ply(os.path.join(args.out, "collision_offline.ply"), verts, faces)
    write_svg(os.path.join(args.out, "collision_offline_topdown.svg"), verts, faces)
    print("wrote %s/collision_offline.obj|ply (%d verts, %d faces)"
          % (args.out, len(verts), len(faces)))


if __name__ == "__main__":
    main()
