#!/usr/bin/env python3
"""
tango_collision_live.py -- decode The Evil Within world collision into OBJ/PLY.

The ``world`` resource (extracted from a .tangoresource by tango_extract.py) is
8 concatenated Havok 2013 binary tagfiles holding hkpBvCompressedMeshShape
objects.  This tool finds the *live, deserialised* shapes in a running
EvilWithin.exe and exports their decompressed triangle/quad mesh.

Why live: the on-disk tagfile stores the arrays in a packed form whose framing
is still only partly reversed, while the loaded shape holds ordinary hkArrays
that can be read directly.

How shapes are found
--------------------
Each tagfile stores the shape's overall AABB (the tree ``hkAabb``) as plain
float32s.  We recover those AABBs from the extracted ``world`` file, then scan
the target process for the exact 32-byte ``min vec4 + max vec4`` pattern.  A
valid hit gives the tree address directly:

    domain = tree + 16          (hkcdStaticTreeTree<...>::m_domain)
    shape  = tree - 112         (hkpBvCompressedMeshShape::m_tree)

Runtime layouts (64-bit, Havok 2013):

    tree +  0  hkArray<Codec3Axis5> nodes        {ptr,size,cap}
    tree + 16  hkAabb domain                      min[4] max[4]
    tree + 48  int32 numPrimitiveKeys
    tree + 52  int32 bitsPerKey
    tree + 56  uint32 maxKeyValue
    tree + 64  hkArray<Section> sections
    tree + 80  hkArray<Primitive> primitives     (4 bytes: uint8 indices[4])
    tree + 96  hkArray<uint16> sharedVerticesIndex
    tree +112  hkArray<uint32> packedVertices
    tree +128  hkArray<uint64> sharedVertices
    tree +144  hkArray<DataRun> primitiveDataRuns

    Section (96 bytes):
      +0  hkArray<Codec3Axis4> nodes
      +16 hkAabb domain
      +48 float codecParms[6]        [minX,minY,minZ, scaleX,scaleY,scaleZ]
      +72 uint32 firstPackedVertex
      +76 uint32 sharedVertices.data
      +80 uint32 primitives.data
      +84 uint32 dataRuns.data
      +88 uint8  numPackedVertices
      +89 uint8  numSharedIndices
      +90 uint16 leafIndex
      +92 uint8 page, +93 flags, +94 layerData, +95 unusedData

Decoding
--------
* Section s owns the next (nodes.size + 1) / 2 primitives, in section order.
  This identity is exact: the counts sum to the global primitive count and
  match primitiveDataRuns.
* Each primitive is 4 local vertex indices.
      local <  numPackedVertices -> packedVertices[firstPackedVertex + local]
      local >= numPackedVertices -> sharedVertices[
              sharedVerticesIndex[sharedBase + local - numPackedVertices] ]
  where sharedBase is the running sum of previous sections' numSharedIndices.
* Packed vertex (uint32): x=v&0x7FF, y=(v>>11)&0x7FF, z=(v>>22)&0x3FF;
      pos = codecParms.min + codecParms.scale * index.
* Shared vertex (uint64) is quantised over the *tree* domain, 21/21/22 bits:
      pos = domain.min + (domain.max-domain.min) * index / ((1<<bits)-1).
* A primitive with indices[3] == indices[2] is a triangle.
* Bi 0xDE 0xAD 0xDE 0xAD is an unused sentinel.

Usage
-----
    python tango_collision_live.py --pid 1234 \
        --world dump/losing_grip/.../world --out dump/losing_grip/collision

    python tango_collision_live.py --pid 1234 --world ... --out ... --all
"""

import argparse, ctypes, ctypes.wintypes as wt, json, math, os, struct, sys, time

MAGIC = bytes.fromhex("1e0db0cacefa11d0")
DEAD = bytes([0xDE, 0xAD, 0xDE, 0xAD])

# ----------------------------------------------------------------------------
# extracted-world helpers
# ----------------------------------------------------------------------------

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


def find_tree_domains(data):
    """Return {block_index: 32-byte min vec4 + max vec4 pattern}."""
    out = {}
    for bi, (a, b) in enumerate(split_blocks(data)):
        blk = data[a:b]
        for o in range(0x400, min(len(blk) - 32, 0x1400)):
            v = struct.unpack_from("<8f", blk, o)
            if v[3] != 0.0 or v[7] != 0.0:
                continue
            if not all(math.isfinite(x) and abs(x) < 1e6 for x in v):
                continue
            if not all(v[k] <= v[4 + k] for k in range(3)):
                continue
            if all(abs(v[k]) < 1e-3 for k in range(3)):
                continue
            if any(abs(v[k] - v[4 + k]) < 1e-6 for k in range(3)):
                continue
            out[bi] = blk[o:o + 32]
            break
    return out


# ----------------------------------------------------------------------------
# process memory
# ----------------------------------------------------------------------------

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
PAGE_GUARD = 0x100
PAGE_NOACCESS = 0x01


class _MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_ulonglong),
                ("AllocationBase", ctypes.c_ulonglong),
                ("AllocationProtect", wt.DWORD),
                ("__a1", wt.DWORD),
                ("RegionSize", ctypes.c_ulonglong),
                ("State", wt.DWORD),
                ("Protect", wt.DWORD),
                ("Type", wt.DWORD),
                ("__a2", wt.DWORD)]


class Proc:
    def __init__(self, pid):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.OpenProcess.restype = wt.HANDLE
        self.k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        self.k.ReadProcessMemory.restype = wt.BOOL
        self.k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_ulonglong,
                                             ctypes.c_void_p, ctypes.c_size_t,
                                             ctypes.POINTER(ctypes.c_size_t)]
        self.k.VirtualQueryEx.restype = ctypes.c_size_t
        self.k.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_ulonglong,
                                          ctypes.c_void_p, ctypes.c_size_t]
        self.h = self.k.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION,
                                    False, pid)
        if not self.h:
            raise RuntimeError("OpenProcess(%d) failed: %d"
                               % (pid, ctypes.get_last_error()))

    def read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t(0)
        if not self.k.ReadProcessMemory(self.h, addr, buf, n, ctypes.byref(got)) \
                or got.value != n:
            return None
        return buf.raw

    def scan(self, patterns, progress=True):
        """patterns: dict bytes->tag. Returns list of (address, tag)."""
        mbi = _MBI()
        addr = 0
        hits = []
        scanned = 0
        regions = 0
        t0 = time.time()
        while addr < 0x7FFFFFFFFFFF:
            if self.k.VirtualQueryEx(self.h, addr, ctypes.byref(mbi),
                                     ctypes.sizeof(mbi)) == 0:
                break
            regions += 1
            base, size = mbi.BaseAddress, mbi.RegionSize
            if (mbi.State == MEM_COMMIT and not (mbi.Protect & PAGE_GUARD)
                    and mbi.Protect not in (0, PAGE_NOACCESS) and size > 0):
                off = 0
                while off < size:
                    n = min(1 << 20, size - off)
                    buf = self.read(base + off, n)
                    if buf:
                        scanned += n
                        for pat, tag in patterns.items():
                            p = 0
                            while True:
                                j = buf.find(pat, p)
                                if j < 0:
                                    break
                                hits.append((base + off + j, tag))
                                p = j + 1
                    off += n
            addr = base + size
            if progress and regions % 2000 == 0:
                print("  regions=%d scanned=%dMB hits=%d %.0fs"
                      % (regions, scanned >> 20, len(hits), time.time() - t0))
        return hits

    def arr(self, addr):
        b = self.read(addr, 16)
        return struct.unpack("<QII", b) if b else None

    def u32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<I", b)[0] if b else None

    def u8(self, addr):
        b = self.read(addr, 1)
        return b[0] if b else None

    def u16(self, addr):
        b = self.read(addr, 2)
        return struct.unpack("<H", b)[0] if b else None


# ----------------------------------------------------------------------------
# decode / export
# ----------------------------------------------------------------------------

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


def dump_shape(proc, tree):
    d = {"tree": tree, "shape": tree - 112}
    d["domain"] = list(struct.unpack("<8f", proc.read(tree + 16, 32)))
    d["numPrimitiveKeys"] = struct.unpack("<i", proc.read(tree + 48, 4))[0]
    d["bitsPerKey"] = struct.unpack("<i", proc.read(tree + 52, 4))[0]
    d["maxKeyValue"] = proc.u32(tree + 56)
    d["nodes"] = proc.arr(tree + 0)
    d["sections"] = proc.arr(tree + 64)
    d["primitives"] = proc.arr(tree + 80)
    d["sharedVerticesIndex"] = proc.arr(tree + 96)
    d["packedVertices"] = proc.arr(tree + 112)
    d["sharedVertices"] = proc.arr(tree + 128)
    d["primitiveDataRuns"] = proc.arr(tree + 144)

    def bytes_of(a, elem):
        ptr, size, cap = a
        if not ptr or not size:
            return ""
        b = proc.read(ptr, size * elem)
        return b.hex() if b else ""

    d["nodes_bytes"] = bytes_of(d["nodes"], 5)
    d["primitives_bytes"] = bytes_of(d["primitives"], 4)
    d["sharedVerticesIndex_bytes"] = bytes_of(d["sharedVerticesIndex"], 2)
    d["packedVertices_bytes"] = bytes_of(d["packedVertices"], 4)
    d["sharedVertices_bytes"] = bytes_of(d["sharedVertices"], 8)
    d["primitiveDataRuns_bytes"] = bytes_of(d["primitiveDataRuns"], 8)

    sptr, ssize, scap = d["sections"]
    secs = []
    for i in range(ssize):
        s = sptr + i * 96
        sec = {
            "index": i,
            "nodes": list(proc.arr(s + 0)),
            "domain": list(struct.unpack("<8f", proc.read(s + 16, 32))),
            "codecParms": list(struct.unpack("<6f", proc.read(s + 48, 24))),
            "firstPackedVertex": proc.u32(s + 72),
            "sharedVertices": proc.u32(s + 76),
            "primitives": proc.u32(s + 80),
            "dataRuns": proc.u32(s + 84),
            "numPackedVertices": proc.u8(s + 88),
            "numSharedIndices": proc.u8(s + 89),
            "leafIndex": proc.u16(s + 90),
            "page": proc.u8(s + 92),
            "flags": proc.u8(s + 93),
            "layerData": proc.u8(s + 94),
            "unusedData": proc.u8(s + 95),
        }
        np_, ns, nc = sec["nodes"]
        sec["nodes_bytes"] = (proc.read(np_, ns * 4).hex() if np_ and ns else "")
        secs.append(sec)
    d["section_data"] = secs
    return d


def build_mesh(d):
    pv = struct.unpack("<%dI" % d["packedVertices"][1],
                       bytes.fromhex(d["packedVertices_bytes"]))
    sv = struct.unpack("<%dQ" % d["sharedVertices"][1],
                       bytes.fromhex(d["sharedVertices_bytes"]))
    svi = struct.unpack("<%dH" % d["sharedVerticesIndex"][1],
                        bytes.fromhex(d["sharedVerticesIndex_bytes"]))
    prims = bytes.fromhex(d["primitives_bytes"])
    dom = d["domain"]
    dmin, dmax = dom[0:3], dom[4:7]
    verts, faces = [], []
    sbase = 0
    pstart = 0
    for s in d["section_data"]:
        P = s["numPackedVertices"]
        S = s["numSharedIndices"]
        F = s["firstPackedVertex"]
        cnt = (s["nodes"][1] + 1) // 2
        vmap = {}
        for k in range(P):
            vmap[k] = len(verts)
            verts.append(decode_packed(pv[F + k], s["codecParms"]))
        for k in range(S):
            vmap[P + k] = len(verts)
            verts.append(decode_shared(sv[svi[sbase + k]], dmin, dmax))
        lim = P + S
        for pi in range(pstart, pstart + cnt):
            b = prims[pi * 4:pi * 4 + 4]
            if b == DEAD:
                continue
            idx = [vmap[x] for x in b if x < lim]
            if len(idx) == 4 and b[3] == b[2]:
                idx = idx[:3]
            if len(idx) >= 3:
                faces.append(idx)
        pstart += cnt
        sbase += S
    return verts, faces


def export_obj(path, verts, faces):
    with open(path, "w") as f:
        f.write("# The Evil Within collision mesh\n")
        for p in verts:
            f.write("v %.5f %.5f %.5f\n" % p)
        for q in faces:
            f.write("f " + " ".join(str(i + 1) for i in q) + "\n")


def export_ply(path, verts, faces):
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--world", required=True, help="extracted world resource")
    ap.add_argument("--out", required=True)
    ap.add_argument("--blocks", default="all",
                    help="'all' or comma separated block indices")
    args = ap.parse_args()

    data = open(args.world, "rb").read()
    doms = find_tree_domains(data)
    print("domains found for blocks:", sorted(doms))
    proc = Proc(args.pid)
    hits = proc.scan({pat: bi for bi, pat in doms.items()})
    print("scan hits:", [(hex(a), bi) for a, bi in hits])
    best = {}
    for a, bi in hits:
        tree = a - 16
        npk = proc.u32(tree + 48)
        sections = proc.arr(tree + 64)
        packed = proc.arr(tree + 112)
        if not sections or not packed:
            continue
        if packed[1] > 5_000_000 or sections[1] > 100_000:
            continue
        best.setdefault(bi, (tree, npk, packed[1]))
    os.makedirs(args.out, exist_ok=True)
    shapes = {}
    for bi, (tree, npk, npacked) in sorted(best.items()):
        print("block %d: tree=%#x numPrimKeys=%d packed=%d"
              % (bi, tree, npk, npacked))
        shapes[str(bi)] = dump_shape(proc, tree)
    json.dump(shapes, open(os.path.join(args.out, "dump.json"), "w"))

    if args.blocks == "all":
        blocks = sorted(int(k) for k in shapes)
    else:
        blocks = [int(x) for x in args.blocks.split(",")]
    verts, faces = [], []
    for bi in blocks:
        if str(bi) not in shapes:
            continue
        v, f = build_mesh(shapes[str(bi)])
        off = len(verts)
        verts.extend(v)
        faces.extend([[i + off for i in q] for q in f])
        print("  block %d: %d verts, %d faces" % (bi, len(v), len(f)))
    export_obj(os.path.join(args.out, "collision.obj"), verts, faces)
    export_ply(os.path.join(args.out, "collision.ply"), verts, faces)
    print("wrote %s/collision.obj|ply  (%d verts, %d faces)"
          % (args.out, len(verts), len(faces)))
