#!/usr/bin/env python3
"""export_map_obj.py -- repeatable OBJ export for The Evil Within map geometry.

This is the offline, scriptable replacement for the HTML map viewer.  It reads
the chapter package shipped in the game install, pulls the compiled `world`
collision resource out of it, decodes that Havok 2013 tagfile bundle, and
writes OBJ + a JSON manifest.  Nothing is read from the running game.

Pipeline:
    base/<map>.tangoresource
        -> resource maps/root/chapter/<map>/world
        -> Havok hkpBvCompressedMeshShape tagfiles
        -> OBJ (local map units)

Usage
-----
    # whole chapter, default map (losing_grip_on_ourselves)
    python export_map_obj.py

    # explicit game install + output directory
    python export_map_obj.py --game "<stock install>" \
        --map losing_grip_on_ourselves --out dump\\losing_grip\\obj

    # only the chapter-start collision cluster (connected component)
    python export_map_obj.py --opening --out dump\\losing_grip\\obj_opening

    # only a coordinate window
    python export_map_obj.py --bbox -40,-30,-5,10,25,5 --out dump\\losing_grip\\obj_box

    # re-export an already extracted world resource (no package access)
    python export_map_obj.py --world dump\\losing_grip\\raw\\world

Units and axes
--------------
The decoded vertices are in local map units, the same frame used by
``ew_layer_log.py --where`` after dividing render coordinates by 128:

    render = local * 128

The OBJ is written in local units by default.  ``--units render`` multiplies by
128.  ``--scale`` multiplies whatever unit was chosen (e.g. ``--scale 0.01`` to
treat one local unit as 1 cm).

The `world` resource is world-brush / clip collision.  It is not the visual
level mesh: building interiors, terrain and props live in LMB level meshes whose
instance transforms are not shipped as a named resource.  This exporter
therefore produces a collision/blocker shell, not a rendered map.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tango_extract                                  # noqa: E402
import tango_world_offline as W                       # noqa: E402

DEFAULT_MAP = "losing_grip_on_ourselves"
DEFAULT_OUT = os.path.join(HERE, "dump", "losing_grip", "obj")
# live chapter-start position in local units (ew_layer_log.py --where)
DEFAULT_OPENING_POINT = (-4.5574, 7.1411, -0.1686)

UNIT_SCALE = {"local": 1.0, "render": 128.0}


# ---------------------------------------------------------------------------
# package / resource access
# ---------------------------------------------------------------------------

def candidate_game_roots(explicit: str | None) -> list[str]:
    roots: list[str] = []
    if explicit:
        roots.append(explicit)
    for name in ("TEW_GAME_DIR", "TEW_GAME_ROOT"):
        env = os.environ.get(name)
        if env:
            roots.append(env)
    # default layout: <game root>\Command_console\tew_map_export\scripts
    roots.append(os.path.join(os.path.dirname(HERE), "..", ".."))
    out, seen = [], set()
    for r in roots:
        r = os.path.abspath(r)
        if r.lower() in seen:
            continue
        seen.add(r.lower())
        out.append(r)
    return out


def find_package(game_root: str, map_name: str) -> str:
    base = os.path.join(game_root, "base")
    pkg = os.path.join(base, map_name + ".tangoresource")
    if os.path.isfile(pkg):
        return pkg
    raise SystemExit("package not found: %s" % pkg)


def resource_name(name: str) -> str:
    return name.replace("\\", "/").lstrip("/")


def extract_world(pkg_path: str, map_name: str) -> tuple[bytes, dict]:
    """Return the world payload and its package metadata."""
    pkg = tango_extract.Package(pkg_path)
    wanted = ["maps/root/chapter/%s/world" % map_name,
              "generated/maps/root/chapter/%s/world.dcm" % map_name]
    hit = None
    for i, (name_idx, off, comp, uncomp) in enumerate(pkg.entries):
        nm = resource_name(pkg.name_of(name_idx))
        if nm in wanted or any(nm.endswith("/" + w) for w in wanted):
            hit = (i, nm, off, comp, uncomp)
            break
    if hit is None:
        # fall back to any *<map>/world[.dcm], then to any world at all
        cands = []
        for i, (name_idx, off, comp, uncomp) in enumerate(pkg.entries):
            nm = resource_name(pkg.name_of(name_idx))
            if (nm.endswith("/world") or nm.endswith("/world.dcm")) and map_name in nm:
                cands.append((i, nm, off, comp, uncomp))
        if not cands:
            cands = [
                (i, resource_name(pkg.name_of(a)), o, c, u)
                for i, (a, o, c, u) in enumerate(pkg.entries)
                if resource_name(pkg.name_of(a)).endswith(("/world", "/world.dcm"))
            ]
        if not cands:
            raise SystemExit("no world resource in %s" % pkg_path)
        hit = cands[0]
    idx, nm, off, comp, uncomp = hit
    data = pkg.payload(idx)
    meta = {
        "package": os.path.abspath(pkg_path),
        "package_bytes": os.path.getsize(pkg_path),
        "resource": nm,
        "resource_offset": off,
        "resource_compressed_bytes": comp,
        "resource_bytes": uncomp,
        "resource_sha256": hashlib.sha256(data).hexdigest(),
    }
    return data, meta


# ---------------------------------------------------------------------------
# decode
# ---------------------------------------------------------------------------

def decode_world(data: bytes) -> tuple[dict, list[dict]]:
    """Decode every block; return the decoded blocks plus stats."""
    spans = W.split_blocks(data)
    if not spans:
        raise SystemExit("no Havok tagfiles found in world resource")
    decoded = {}
    stats = []
    for bi, (a, b) in enumerate(spans):
        blk = data[a:b]
        schema = W.Schema(blk)
        d = W.read_block(blk, schema)
        decoded[str(bi)] = d
        verts, faces = W.build_mesh(d)
        stats.append({
            "block": bi,
            "nodes": len(d["nodes"] or []),
            "sections": len(d["sections"] or []),
            "primitives": len(d["primitives"] or []),
            "vertices": len(verts),
            "faces": len(faces),
            "domain_min": list(d["domain"][0]) if d["domain"] else None,
            "domain_max": list(d["domain"][1]) if d["domain"] else None,
        })
    return decoded, stats


def combine_blocks(decoded: dict, blocks: list[int]):
    verts, faces = [], []
    groups = []
    for bi in blocks:
        v, f = W.build_mesh(decoded[str(bi)])
        off = len(verts)
        base_face = len(faces)
        verts.extend(v)
        faces.extend([[i + off for i in q] for q in f])
        groups.append({
            "block": bi,
            "first_vert": off + 1,
            "vert_count": len(v),
            "first_face": base_face + 1,
            "face_count": len(f),
        })
    return verts, faces, groups


# ---------------------------------------------------------------------------
# selection
# ---------------------------------------------------------------------------

def _qf(p, q=1e-4):
    return (round(p[0] / q), round(p[1] / q), round(p[2] / q))


class DSU:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def face_components(verts, faces):
    n = len(verts)
    dsu = DSU(n)
    # 1. merge duplicated positions (sections repeat vertices)
    first = {}
    for i, p in enumerate(verts):
        k = _qf(p)
        if k in first:
            dsu.union(first[k], i)
        else:
            first[k] = i
    # 2. faces tie their own vertices together
    for f in faces:
        if len(f) < 2:
            continue
        a = f[0]
        for b in f[1:]:
            dsu.union(a, b)
    comps = {}
    for fi, f in enumerate(faces):
        if not f:
            continue
        r = dsu.find(f[0])
        comps.setdefault(r, []).append(fi)
    return comps, dsu


def select_component(verts, faces, point):
    comps, _ = face_components(verts, faces)
    best = None
    for root, fl in comps.items():
        dmin = None
        for fi in fl:
            for i in faces[fi]:
                p = verts[i]
                d = ((p[0] - point[0]) ** 2 +
                     (p[1] - point[1]) ** 2 +
                     (p[2] - point[2]) ** 2)
                if dmin is None or d < dmin:
                    dmin = d
        cand = (dmin, root, fl)
        if best is None or cand[0] < best[0]:
            best = cand
    if best is None:
        raise SystemExit("no faces to select")
    return best[2], len(comps), best[0] ** 0.5


def select_near(verts, faces, point, radius):
    """Select every connected component with a vertex within `radius`."""
    comps, _ = face_components(verts, faces)
    keep = []
    r2 = radius * radius
    for root, fl in comps.items():
        hit = False
        for fi in fl:
            for i in faces[fi]:
                p = verts[i]
                if ((p[0]-point[0])**2 + (p[1]-point[1])**2 +
                        (p[2]-point[2])**2) <= r2:
                    hit = True
                    break
            if hit:
                break
        if hit:
            keep.extend(fl)
    return sorted(keep), len(comps)


def select_faces(verts, faces, bbox):
    out = []
    x0, y0, z0, x1, y1, z1 = bbox
    for fi, f in enumerate(faces):
        ok = True
        for i in f:
            p = verts[i]
            if not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and z0 <= p[2] <= z1):
                ok = False
                break
        if ok:
            out.append(fi)
    return out


def compact(verts, faces, keep):
    remap = {}
    out_v = []
    out_f = []
    for fi in keep:
        nf = []
        for i in faces[fi]:
            if i not in remap:
                remap[i] = len(out_v)
                out_v.append(verts[i])
            nf.append(remap[i])
        out_f.append(nf)
    return out_v, out_f


def bbox_of(verts, faces):
    if not faces:
        return None
    xs = [verts[i][0] for f in faces for i in f]
    ys = [verts[i][1] for f in faces for i in f]
    zs = [verts[i][2] for f in faces for i in f]
    return [min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)]


# ---------------------------------------------------------------------------
# OBJ output
# ---------------------------------------------------------------------------

def write_obj(path, verts, faces, header_lines):
    """Write a deterministic OBJ.  Faces keep their native polygon size."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for line in header_lines:
            fh.write("# %s\n" % line)
        fh.write("\n")
        for p in verts:
            fh.write("v %.6f %.6f %.6f\n" % (p[0], p[1], p[2]))
        fh.write("\n")
        for face in faces:
            fh.write("f " + " ".join(str(i + 1) for i in face) + "\n")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def parse_csv_floats(text: str, n: int, name: str):
    vals = [float(v) for v in text.replace(" ", "").split(",")]
    if len(vals) != n:
        raise SystemExit("%s needs %d comma-separated numbers" % (name, n))
    return vals


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Export a The Evil Within chapter's world collision to OBJ.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python export_map_obj.py\n"
               "  python export_map_obj.py --opening\n"
               "  python export_map_obj.py --map losing_grip_on_ourselves "
               "--out dump\\chapter6_obj\n"
               "  python export_map_obj.py --world dump\\losing_grip\\raw\\world\n",
    )
    ap.add_argument("--game", default="",
                    help="game install root (folder containing base\\); "
                         "default: TEW_GAME_DIR or the sibling install")
    ap.add_argument("--map", default=None,
                    help="map/chapter package name (default: the package basename "
                         "with --pkg, else %s)" % DEFAULT_MAP)
    ap.add_argument("--pkg", default="",
                    help="explicit .tangoresource path (overrides --game/--map)")
    ap.add_argument("--world", default="",
                    help="already extracted world resource (skips the package)")
    ap.add_argument("--out", default=DEFAULT_OUT,
                    help="output directory (default: %(default)s)")
    ap.add_argument("--name", default="",
                    help="OBJ basename (default: <map>_world)")
    ap.add_argument("--units", choices=sorted(UNIT_SCALE), default="local",
                    help="coordinate units in the OBJ (default: local)")
    ap.add_argument("--scale", type=float, default=1.0,
                    help="extra multiplier after --units (default: 1.0)")
    ap.add_argument("--blocks", default="all",
                    help="comma-separated block indices, or 'all' (default)")
    ap.add_argument("--opening", action="store_true",
                    help="export only the chapter-start collision cluster "
                         "(connected components within 70 units of the live "
                         "chapter-start position)")
    ap.add_argument("--component-at", default="",
                    help="export the single connected component nearest x,y,z")
    ap.add_argument("--near", default="",
                    help="export components with a vertex within "
                         "x,y,z,radius (local units)")
    ap.add_argument("--bbox", default="",
                    help="export faces inside x0,y0,z0,x1,y1,z1 (local units)")
    ap.add_argument("--drop-shell", action="store_true",
                    help="drop connected components that span the whole map "
                         "bounds (the world shell)")
    ap.add_argument("--list-components", action="store_true",
                    help="print connected components and exit")
    ap.add_argument("--no-raw", action="store_true",
                    help="do not keep a copy of the extracted world resource")
    ap.add_argument("--force", action="store_true",
                    help="re-extract even if a cached raw copy exists")
    args = ap.parse_args(argv)
    if args.map is None:
        args.map = (os.path.splitext(os.path.basename(args.pkg))[0]
                    if args.pkg else DEFAULT_MAP)

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    raw_dir = os.path.join(out_dir, "raw")
    raw_world = os.path.join(raw_dir, args.map + ".world")

    meta = {}
    if args.world:
        world_path = os.path.abspath(args.world)
        data = open(world_path, "rb").read()
        meta = {
            "package": None,
            "resource": world_path,
            "resource_bytes": len(data),
            "resource_sha256": hashlib.sha256(data).hexdigest(),
        }
    elif args.pkg:
        data, meta = extract_world(os.path.abspath(args.pkg), args.map)
    elif os.path.isfile(raw_world) and not args.force:
        data = open(raw_world, "rb").read()
        meta = {
            "package": None,
            "resource": raw_world + " (cached)",
            "resource_bytes": len(data),
            "resource_sha256": hashlib.sha256(data).hexdigest(),
        }
    else:
        game = None
        for root in candidate_game_roots(args.game or None):
            try:
                game = root
                pkg = find_package(root, args.map)
                break
            except SystemExit:
                game = None
        if not game:
            raise SystemExit(
                "could not find base\\%s.tangoresource; pass --game or --pkg"
                % args.map)
        pkg = find_package(game, args.map)
        data, meta = extract_world(pkg, args.map)
        if not args.no_raw:
            os.makedirs(raw_dir, exist_ok=True)
            with open(raw_world, "wb") as fh:
                fh.write(data)
            meta["cached_world"] = raw_world

    decoded, stats = decode_world(data)
    print("world: %d Havok block(s), %d bytes" % (len(stats), len(data)))
    for s in stats:
        print("  block %d: nodes=%d sections=%d prims=%d verts=%d faces=%d" %
              (s["block"], s["nodes"], s["sections"], s["primitives"],
               s["vertices"], s["faces"]))

    if args.blocks == "all":
        blocks = sorted(int(k) for k in decoded)
    else:
        blocks = [int(x) for x in args.blocks.split(",") if x.strip()]

    units = UNIT_SCALE[args.units] * args.scale
    verts, faces, groups = combine_blocks(decoded, blocks)

    if args.list_components:
        comps, _ = face_components(verts, faces)
        print("\nconnected components (local units):")
        for root, fl in sorted(comps.items(), key=lambda kv: -len(kv[1])):
            pts = [verts[i] for fi in fl for i in faces[fi]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; zs = [p[2] for p in pts]
            print("  %5d faces  x %8.2f..%8.2f  y %8.2f..%8.2f  z %7.2f..%7.2f"
                  % (len(fl), min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
        return 0

    keep = list(range(len(faces)))
    filter_info = {"type": "whole-map"}
    if args.near or args.opening:
        if args.near:
            nx, ny, nz, nr = parse_csv_floats(args.near, 4, "--near")
        else:
            nx, ny, nz = DEFAULT_OPENING_POINT
            nr = 70.0
        keep, ncomp = select_near(verts, faces, (nx, ny, nz), nr)
        filter_info = {"type": "near", "point": [nx, ny, nz],
                       "radius": nr, "components": ncomp,
                       "coords": "local"}
        print("near (%g, %g, %g) r=%g: %d of %d faces"
              % (nx, ny, nz, nr, len(keep), len(faces)))
    elif args.component_at:
        pt = parse_csv_floats(args.component_at, 3, "--component-at")
        sel, ncomp, dist = select_component(verts, faces, pt)
        keep = sel
        filter_info = {"type": "component", "point": pt,
                       "components": ncomp,
                       "point_distance": round(dist, 4),
                       "coords": "local"}
        print("component at (%g, %g, %g): %d of %d faces (nearest %.2f units)"
              % (pt[0], pt[1], pt[2], len(keep), len(faces), dist))
    elif args.bbox:
        bb = parse_csv_floats(args.bbox, 6, "--bbox")
        keep = select_faces(verts, faces, bb)
        filter_info = {"type": "bbox", "bbox": bb, "coords": "local"}
        print("bbox faces: %d of %d" % (len(keep), len(faces)))

    if args.drop_shell and filter_info["type"] == "whole-map":
        comps, _ = face_components(verts, faces)
        dropped = 0
        keep = []
        for root, fl in comps.items():
            pts = [verts[i] for fi in fl for i in faces[fi]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            if max(xs) - min(xs) > 1000.0 and max(ys) - min(ys) > 1000.0:
                dropped += 1
                continue
            keep.extend(fl)
        keep.sort()
        filter_info = {"type": "whole-map", "drop_shell": True,
                       "dropped_components": dropped}
        print("dropped %d shell component(s); %d of %d faces remain"
              % (dropped, len(keep), len(faces)))

    sel_v, sel_f = compact(verts, faces, keep)
    if units != 1.0:
        sel_v = [tuple(c * units for c in p) for p in sel_v]
    bb = bbox_of(sel_v, sel_f)
    name = args.name or (args.map + "_world")

    header = [
        "The Evil Within -- %s world collision" % args.map,
        "generated by export_map_obj.py (offline Havok tagfile decode)",
        "resource: %s" % meta.get("resource"),
        "sha256: %s" % meta.get("resource_sha256"),
        "units: %s (scale %.6g)" % (args.units, units),
        "vertices: %d  faces: %d" % (len(sel_v), len(sel_f)),
        "bbox: %.4f %.4f %.4f .. %.4f %.4f %.4f" % tuple(bb),
        "world-brush / clip collision only -- no visual meshes, no textures",
    ]
    obj_path = os.path.join(out_dir, name + ".obj")
    write_obj(obj_path, sel_v, sel_f, header)

    manifest = {
        "tool": "export_map_obj.py",
        "version": 1,
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "map": args.map,
        "units": args.units,
        "scale": units,
        "world": meta,
        "blocks": stats,
        "used_blocks": blocks,
        "filter": filter_info,
        "faces_out": len(sel_f),
        "vertices_out": len(sel_v),
        "bbox": bb,
        "obj": os.path.abspath(obj_path),
        "note": "world-brush collision only; LMB visual meshes carry no "
                "shipped instance transforms",
    }
    manifest_path = os.path.join(out_dir, name + ".json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")

    print("\nwrote %s" % obj_path)
    print("      %d verts, %d faces, bbox %.2f %.2f %.2f .. %.2f %.2f %.2f"
          % (len(sel_v), len(sel_f), bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]))
    print("wrote %s" % manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
