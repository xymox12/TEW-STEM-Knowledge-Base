#!/usr/bin/env python3
"""route_planner.py -- collision-free camera route through a .glb interior.

Slices the scene at body height into a floor grid, then joins waypoints with
A* (cells closer than --clearance to geometry are blocked; paths prefer room
centres) and writes the decimated route as JSON for the fly-through page.

All coordinates are the game's local map units, Z-up (the .glb is Y-up and is
converted back with (x, y, z)_yup -> (x, -z, y)).

    python route_planner.py fileroom.glb route.json
        [--bounds=-10.5,1.5,-1,9.5] [--floor-z -0.17] [--clearance 0.15]
        [--waypoints "-4,8;-5,6.6;-6,4.3;-7.8,4;..."] [--ascii]

Only numpy is needed.  Prints an ASCII map with the route when --ascii.
"""
import argparse
import collections
import heapq
import json
import struct

import numpy as np

DEFAULT_WP = "-4,8;-5,6.6;-6,4.3;-7.8,4;-6,3.6;-3.2,4.2;-2,3.6;-4.5,3.5;-6.4,2.7;-6.1,1.6;-4.6,1.3;-2.8,1.4;-4.2,1"


def load_triangles(path):
    d = open(path, "rb").read()
    jl = struct.unpack("<I", d[12:16])[0]
    j = json.loads(d[20:20 + jl])
    B = d[20 + jl + 8:]
    CT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}
    NC = {"VEC3": 3, "SCALAR": 1, "VEC2": 2, "VEC4": 4}

    def acc(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(B, CT[a["componentType"]], a["count"] * NC[a["type"]], o).reshape(a["count"], -1)

    tris = []

    def walk(ni, P):
        n = j["nodes"][ni]
        M = P @ (np.array(n["matrix"]).reshape(4, 4).T if "matrix" in n else np.eye(4))
        if "mesh" in n:
            for pr in j["meshes"][n["mesh"]]["primitives"]:
                p = acc(pr["attributes"]["POSITION"]).astype(float)
                ix = acc(pr["indices"]).reshape(-1, 3)
                w = (np.c_[p, np.ones(len(p))] @ M.T)[:, :3]
                tris.append(w[ix])
        for c in n.get("children", []):
            walk(c, M)

    for r in j["scenes"][j.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    T = np.concatenate(tris)
    return np.stack([T[..., 0], -T[..., 2], T[..., 1]], -1)       # back to Z-up


def rasterise(L, bounds, res, floor_z, band):
    x0, x1, y0, y1 = bounds
    W, H = int((x1 - x0) / res), int((y1 - y0) / res)
    occ = np.zeros((H, W), bool)
    floor = np.zeros((H, W), bool)
    rng = np.random.default_rng(0)
    cr = np.cross(L[:, 1] - L[:, 0], L[:, 2] - L[:, 0])
    nz = np.abs(cr[:, 2]) / (np.linalg.norm(cr, axis=1) + 1e-9)
    zmin, zmax = L[..., 2].min(1), L[..., 2].max(1)
    inb = (L[..., 0].max(1) > x0) & (L[..., 0].min(1) < x1) & (L[..., 1].max(1) > y0) & (L[..., 1].min(1) < y1)
    sel_floor = inb & (nz > 0.9) & (zmax < floor_z + 0.12) & (zmin > floor_z - 0.23)
    sel_obst = inb & (zmax > floor_z + band[0]) & (zmin < floor_z + band[1])
    for sel, tgt, zb in ((sel_floor, floor, None), (sel_obst, occ, band)):
        T = L[sel]
        for s in range(0, len(T), 20000):
            t = T[s:s + 20000]
            a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
            n = np.clip((a / (res * res) * 3).astype(int), 3, 4000)
            idx = np.repeat(np.arange(len(t)), n)
            r1 = np.sqrt(rng.random(len(idx)))
            r2 = rng.random(len(idx))
            P = (1 - r1)[:, None] * t[idx, 0] + (r1 * (1 - r2))[:, None] * t[idx, 1] + (r1 * r2)[:, None] * t[idx, 2]
            P = np.concatenate([P, t.reshape(-1, 3)])
            if zb:
                P = P[(P[:, 2] > floor_z + zb[0]) & (P[:, 2] < floor_z + zb[1])]
            ix = ((P[:, 0] - x0) / res).astype(int)
            iy = ((P[:, 1] - y0) / res).astype(int)
            k = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
            tgt[iy[k], ix[k]] = True
    return occ, floor


def distance_to_obstacle(occ):
    H, W = occ.shape
    dist = np.full((H, W), 10 ** 6)
    q = collections.deque()
    for r, c in zip(*np.nonzero(occ)):
        dist[r, c] = 0
        q.append((r, c))
    while q:
        r, c = q.popleft()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < H and 0 <= cc < W and dist[rr, cc] > dist[r, c] + 1:
                dist[rr, cc] = dist[r, c] + 1
                q.append((rr, cc))
    return dist


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("glb")
    ap.add_argument("out")
    ap.add_argument("--bounds", default="-10.5,1.5,-1,9.5", help="x0,x1,y0,y1 (local units)")
    ap.add_argument("--res", type=float, default=0.05)
    ap.add_argument("--floor-z", type=float, default=-0.17)
    ap.add_argument("--clearance", type=float, default=0.15)
    ap.add_argument("--spacing", type=float, default=0.3)
    ap.add_argument("--waypoints", default=DEFAULT_WP, help="x,y;x,y;...")
    ap.add_argument("--ascii", action="store_true")
    a = ap.parse_args(argv)

    bounds = [float(v) for v in a.bounds.split(",")]
    L = load_triangles(a.glb)
    occ, floor = rasterise(L, bounds, a.res, a.floor_z, (0.15, 0.72))
    dist = distance_to_obstacle(occ)
    free = (dist >= int(round(a.clearance / a.res))) & floor
    x0, _, y0, _ = bounds
    H, W = occ.shape

    def snap(x, y):
        r, c = int((y - y0) / a.res), int((x - x0) / a.res)
        best = None
        for rr in range(r - 30, r + 31):
            for cc in range(c - 30, c + 31):
                if 0 <= rr < H and 0 <= cc < W and free[rr, cc]:
                    d = (rr - r) ** 2 + (cc - c) ** 2
                    if best is None or d < best[0]:
                        best = (d, rr, cc)
        if best is None:
            raise SystemExit("no free floor near waypoint %s" % ((x, y),))
        return best[1], best[2]

    def astar(s, t):
        g = {s: 0.0}
        came = {}
        heap = [(0.0, s)]
        while heap:
            _, u = heapq.heappop(heap)
            if u == t:
                break
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if not dr and not dc:
                        continue
                    v = (u[0] + dr, u[1] + dc)
                    if not (0 <= v[0] < H and 0 <= v[1] < W) or not free[v]:
                        continue
                    ng = g[u] + (1 + 3.0 / max(dist[v], 1)) * (1.414 if dr and dc else 1)
                    if ng < g.get(v, 1e18):
                        g[v] = ng
                        came[v] = u
                        heapq.heappush(heap, (ng + np.hypot(v[0] - t[0], v[1] - t[1]), v))
        if t not in came and t != s:
            raise SystemExit("waypoints not connected: %s -> %s (cells)" % (s, t))
        p = [t]
        while p[-1] != s:
            p.append(came[p[-1]])
        return p[::-1]

    wps = [tuple(float(v) for v in w.split(",")) for w in a.waypoints.split(";") if w.strip()]
    cells = []
    for s, t in zip(wps, wps[1:]):
        seg = astar(snap(*s), snap(*t))
        cells += seg if not cells else seg[1:]
    P = [(x0 + (c + 0.5) * a.res, y0 + (r + 0.5) * a.res) for r, c in cells]
    route = [P[0]]
    for p in P[1:]:
        if np.hypot(p[0] - route[-1][0], p[1] - route[-1][1]) >= a.spacing:
            route.append(p)
    route.append(P[-1])
    length = sum(np.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(route, route[1:]))
    json.dump({"floor_z": a.floor_z, "points_zup": [[round(x, 3), round(y, 3)] for x, y in route],
               "length": round(float(length), 2), "clearance": a.clearance},
              open(a.out, "w"), indent=0)
    print("%d route points, length %.1f units -> %s" % (len(route), length, a.out))
    if a.ascii:
        s = 5
        mark = {(int((y - y0) / a.res) // s, int((x - x0) / a.res) // s) for x, y in route}
        for r in range(H - 1, -1, -s):
            line = ""
            for c in range(0, W, s):
                if (r // s, c // s) in mark:
                    line += "o"
                    continue
                o = occ[max(0, r - s + 1):r + 1, c:c + s].any()
                f = floor[max(0, r - s + 1):r + 1, c:c + s].any()
                line += "#" if o else ("." if f else " ")
            if line.strip():
                print("%6.2f %s" % (y0 + r * a.res, line))


if __name__ == "__main__":
    main()
