#!/usr/bin/env python3
"""Render a top-down SVG of a tango_collision_live.py dump.json.

Walls (faces whose normal is mostly horizontal) are drawn brighter and thicker
than floors, which makes gaps in the collision shell easy to spot.

    python tango_collision_svg.py <dump.json> <out.svg> [--walls-only]
"""

import json, math, sys

def decode_packed(v, c):
    mn, sc = c[0:3], c[3:6]
    return (mn[0] + sc[0]*(v & 0x7FF),
            mn[1] + sc[1]*((v >> 11) & 0x7FF),
            mn[2] + sc[2]*((v >> 22) & 0x3FF))

def decode_shared(v, a, b):
    sx = (b[0]-a[0])/((1<<21)-1)
    sy = (b[1]-a[1])/((1<<21)-1)
    sz = (b[2]-a[2])/((1<<22)-1)
    return (a[0]+(v & 0x1FFFFF)*sx,
            a[1]+((v >> 21) & 0x1FFFFF)*sy,
            a[2]+((v >> 42) & 0x3FFFFF)*sz)

def build(d):
    import struct
    pv = struct.unpack("<%dI" % d["packedVertices"][1], bytes.fromhex(d["packedVertices_bytes"]))
    sv = struct.unpack("<%dQ" % d["sharedVertices"][1], bytes.fromhex(d["sharedVertices_bytes"]))
    svi = struct.unpack("<%dH" % d["sharedVerticesIndex"][1], bytes.fromhex(d["sharedVerticesIndex_bytes"]))
    pr = bytes.fromhex(d["primitives_bytes"])
    dom = d["domain"]; dmn, dmx = dom[0:3], dom[4:7]
    verts, faces = [], []
    sb = ps = 0
    for s in d["section_data"]:
        P, S, F = s["numPackedVertices"], s["numSharedIndices"], s["firstPackedVertex"]
        cnt = (s["nodes"][1]+1)//2
        vm = {}
        for k in range(P):
            vm[k] = len(verts); verts.append(decode_packed(pv[F+k], s["codecParms"]))
        for k in range(S):
            vm[P+k] = len(verts); verts.append(decode_shared(sv[svi[sb+k]], dmn, dmx))
        lim = P+S
        for pi in range(ps, ps+cnt):
            b = pr[pi*4:pi*4+4]
            if b == bytes([0xDE,0xAD,0xDE,0xAD]):
                continue
            i = [vm[x] for x in b if x < lim]
            if len(i) == 4 and b[3] == b[2]:
                i = i[:3]
            if len(i) >= 3:
                faces.append(i)
        ps += cnt; sb += S
    return verts, faces

def normal(p0, p1, p2):
    ax,ay,az = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
    bx,by,bz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
    nx,ny,nz = ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx
    l = math.sqrt(nx*nx+ny*ny+nz*nz) or 1.0
    return nz/l

def main():
    src, dst = sys.argv[1], sys.argv[2]
    walls_only = "--walls-only" in sys.argv
    J = json.load(open(src))
    allv, allf = [], []
    for bi in sorted(J, key=int):
        v, f = build(J[bi])
        off = len(allv); allv += v
        allf += [(int(bi), [i+off for i in q]) for q in f]
    xs = [p[0] for p in allv]; ys = [p[1] for p in allv]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    W = 1600
    H = max(200, min(1600, int(W*(maxy-miny)/max(maxx-minx, 1e-6))))
    sc = min((W-40)/max(maxx-minx, 1e-6), (H-40)/max(maxy-miny, 1e-6))
    def proj(p):
        return (20+(p[0]-minx)*sc, 20+(maxy-p[1])*sc)
    colors = {0:"#888888",1:"#e04040",2:"#40a040",3:"#4060d0",
              4:"#d08000",5:"#a000c0",6:"#00a0a0",7:"#c040a0"}
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W,H,W,H),
           '<rect width="%d" height="%d" fill="#101010"/>' % (W,H)]
    for bi, face in allf:
        pts = [allv[i] for i in face]
        nz = normal(pts[0], pts[1], pts[2])
        wall = abs(nz) < 0.5
        if walls_only and not wall:
            continue
        d = " ".join("%.1f,%.1f" % proj(p) for p in pts)
        out.append('<polygon points="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-opacity="%.2f"/>'
                   % (d, colors.get(bi, "#fff"), 1.4 if wall else 0.5, 0.95 if wall else 0.3))
    out.append("</svg>")
    open(dst, "w").write("\n".join(out))
    print("wrote", dst, len(allv), "verts", len(allf), "faces")

if __name__ == "__main__":
    main()
