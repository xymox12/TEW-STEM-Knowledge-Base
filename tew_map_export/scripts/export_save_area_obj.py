#!/usr/bin/env python3
"""export_save_area_obj.py -- build a visual OBJ from a TEW save snapshot.

Combines:
  * entity placements from an `instance*.zwei` save (parse_save_entities.py)
  * LMB meshes from the chapter package (tango_extract.Package)

For each saved entity with a model, the model is resolved by basename, parsed,
transformed by the entity axis/origin and written to one OBJ with a group per
entity.  This is fully offline: no game process, no GPU capture.

The save is a checkpoint snapshot.  Create a save at the area you want and run
this tool on its `instanceNNNN.zwei`.

Usage:
    python export_save_area_obj.py --save "C:\\...\\QUICKSAVE\\instance8598.zwei" \
        --center=-4.5,7.1,0 --radius=18 --layer saveroom \
        --out dump\\losing_grip\\saveroom_visual.obj

Coordinates in the OBJ are local map units (render / 128).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import lmb_parse                      # noqa: E402
import lmb_preview                    # noqa: E402
import parse_save_entities as PSE     # noqa: E402
import tango_extract                  # noqa: E402

SCALE = 128.0
def _find_game_root(start=None):
    """Walk up from this script until a folder holding EvilWithin.exe and base/ is found."""
    d = os.path.abspath(start or os.path.dirname(__file__))
    while True:
        if os.path.isfile(os.path.join(d, "EvilWithin.exe")) and os.path.isdir(os.path.join(d, "base")):
            return d
        p = os.path.dirname(d)
        if p == d:
            return os.environ.get("TEW_GAME_ROOT")  # None: --game is required
        d = p


DEFAULT_GAME = _find_game_root()


def pkg_lwo_index(pkg) -> dict[str, list[int]]:
    """basename -> entries holding a compiled visual mesh (.bmodel, legacy .lwo).

    Since the 2026-11-14 name-pool fix the shipped meshes are
    `generated/models/<path>.bmodel` with an `\\x18LMB` payload; `.lwo` names do
    not exist as resources (they are model paths inside decls/entity data).
    """
    out = {}
    for i, (a, o, c, u) in enumerate(pkg.entries):
        nm = pkg.name_of(a).replace("\\", "/")
        low = nm.lower()
        if low.endswith(".bmodel") or low.endswith(".lwo"):
            out.setdefault(low.rsplit("/", 1)[-1], []).append(i)
    return out


def pkg_md6_index(pkg) -> dict[str, list[int]]:
    """basename -> entries holding an animated mesh (.bmd6model / legacy .md6mesh)."""
    out = {}
    for i, (a, o, c, u) in enumerate(pkg.entries):
        nm = pkg.name_of(a).replace("\\", "/")
        low = nm.lower()
        if low.endswith(".bmd6model") or low.endswith(".md6mesh"):
            out.setdefault(low.rsplit("/", 1)[-1], []).append(i)
    return out


def _compiled_stem(model: str) -> str:
    m = model.replace("\\", "/")
    low = m.lower()
    for ext in (".lwo", ".md6mesh", ".md6"):
        if ext in low:
            return m[:low.find(ext)]
    return m


def _entry_name(pkg, i):
    return pkg.name_of(pkg.entries[i][0]).replace("\\", "/").lower()


def _pick_entry(pkg, cands, wanted, magic):
    """Prefer exact path, then generated/models/, then any entry with `magic`."""
    cands = sorted(set(cands))
    if not cands:
        return None
    wanted = [w.lower() for w in wanted]
    magic_by = {}

    def has_magic(i):
        if i not in magic_by:
            magic_by[i] = pkg.payload(i)[:4]
        return magic_by[i] == magic

    def key(i):
        nm = _entry_name(pkg, i)
        try:
            exact = wanted.index(nm)
        except ValueError:
            exact = len(wanted)
        return (exact, not nm.startswith("generated/models/"), not has_magic(i))
    for i in sorted(cands, key=key):
        if has_magic(i):
            return i
    return None


_SUFFIX = re.compile(r"_(ng|l1|l2|l3|shadow)$", re.I)


def resolve_entry(model: str, index: dict[str, list[int]], pkg=None) -> int | None:
    """Pick the package entry for a saved/entity model path.

    `models/A/B.lwo` maps to the compiled mesh `generated/models/A/B.bmodel`.
    When that exact mesh is not shipped, try the `_ng` then `_l1.._l3` variants
    (several props ship only LODs).  LOD suffixes already in the path resolve
    directly.
    """
    stem = _compiled_stem(model)
    low = stem.lower()
    variants = [stem]
    if not _SUFFIX.search(low):
        variants += [stem + "_ng", stem + "_l1", stem + "_l2", stem + "_l3"]
    wanted = []
    for v in variants:
        if low.startswith("models/"):
            wanted.append("generated/" + v + ".bmodel")
        wanted.append(v + ".bmodel")
    wanted.append(stem + ".lwo")
    cands = []
    for w in wanted:
        cands += index.get(w.rsplit("/", 1)[-1], [])
    if not cands:
        return None
    if pkg is None:
        return cands[0]
    return _pick_entry(pkg, cands, wanted, b"\x18LMB")


def extract_md6(pkg, index: dict[str, list[int]], model: str, cache: str) -> str | None:
    """Resolve `bg/bg0314.md6` -> `generated/models/bg/bg0314.bmd6model`, cached as .md6mesh.

    Also handles the `_ng` suffix (`bg/bg0059.md6` ships as
    `characters/bg/bg0059/model/bg0059_ng.bmd6model`) and the md6def decl
    (`generated/decls/md6def/<stem>.md6.decl`), whose `mesh` line names the
    real .md6mesh (`tr/tr0017b.md6` -> `characters/tr/tr0017/model/tr0017.md6mesh`).
    """
    stem = _compiled_stem(model)
    low = stem.lower()
    wanted = []
    if low.startswith("bg/"):
        wanted.append("generated/models/" + stem + ".bmd6model")
    wanted.append("generated/models/" + stem + ".bmd6model")
    wanted.append(stem + ".bmd6model")
    wanted.append(stem + ".md6mesh")
    cands = []
    for w in wanted:
        cands += index.get(w.rsplit("/", 1)[-1], [])
    # `_ng` variant of the same stem (common for bg/ and zz/ props)
    for suffix in ("_ng.bmd6model", "_ng.md6mesh"):
        key = stem.rsplit("/", 1)[-1].lower() + suffix
        cands += index.get(key, [])
        wanted.append(key)
    # md6def decl: the shipped filename often has a suffix (tr0017b -> tr0017)
    if not cands:
        decl = "generated/decls/md6def/" + low + ".md6.decl"
        for i, (a, _o, _c, _u) in enumerate(pkg.entries):
            if pkg.name_of(a).replace("\\", "/").lower() != decl:
                continue
            text = pkg.payload(i).decode("latin-1", "replace")
            m = re.search(r'mesh\s+"([^"]+)"', text)
            if m:
                base = m.group(1).replace("\\", "/").rsplit("/", 1)[-1].lower()
                if base.endswith(".md6mesh"):
                    base = base[:-len(".md6mesh")]
                cands += index.get(base + ".bmd6model", []) + index.get(base + ".md6mesh", [])
                wanted.extend([base + ".bmd6model", base + ".md6mesh"])
            break
    i = _pick_entry(pkg, cands, wanted, b"\x1a6MM")
    if i is None:
        return None
    nm = pkg.name_of(pkg.entries[i][0]).replace("\\", "/")
    base = nm.rsplit("/", 1)[-1]
    path = os.path.join(cache, base.rsplit(".", 1)[0] + ".md6mesh")
    ok = False
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            ok = fh.read(4) == b"\x1a6MM"
    if not ok:
        os.makedirs(cache, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(pkg.payload(i))
    return path



_DECL_MODEL = re.compile(r'(?:\bmodel|lodmodel\[\d+\])\s*=\s*"([^"]+\.lwo)"', re.I)


def lmb_resource(pkg, index: dict[str, list[int]], model: str) -> str | None:
    """Full package resource path that extract_lmb caches for `model` (MAPF-OI-41).

    None when the model does not resolve to an LMB entry (extract_lmb may then
    follow a decl instead).
    """
    i = resolve_entry(model, index, pkg)
    if i is None or pkg.payload(i)[:4] != b"\x18LMB":
        return None
    return pkg.name_of(pkg.entries[i][0]).replace("\\", "/")


def extract_lmb(pkg, index: dict[str, list[int]], model: str, cache: str,
                _depth: int = 0) -> str | None:
    i = resolve_entry(model, index, pkg)
    if i is None:
        return None
    data = pkg.payload(i)
    if data[:4] != b"\x18LMB":
        # entityDef decl sharing the mesh name: follow model, then LOD models
        if _depth == 0 and data[:1] == b"{":
            text = data.decode("latin-1", "replace")
            for ref in _DECL_MODEL.findall(text):
                if ref.lower() == model.replace("\\", "/").lower():
                    continue
                path = extract_lmb(pkg, index, ref, cache, _depth + 1)
                if path:
                    return path
        return None
    nm = pkg.name_of(pkg.entries[i][0]).replace("\\", "/")
    path = os.path.join(cache, lmb_parse.cache_name(nm))
    ok = False
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            ok = fh.read(4) == b"\x18LMB"
    if not ok:
        os.makedirs(cache, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
    return path


def transform(v, m, origin, mode):
    x, y, z = v
    if mode == "cols":
        wx = m[0] * x + m[1] * y + m[2] * z
        wy = m[3] * x + m[4] * y + m[5] * z
        wz = m[6] * x + m[7] * y + m[8] * z
    else:
        wx = m[0] * x + m[3] * y + m[6] * z
        wy = m[1] * x + m[4] * y + m[7] * z
        wz = m[2] * x + m[5] * y + m[8] * z
    return ((wx + origin[0]) / SCALE,
            (wy + origin[1]) / SCALE,
            (wz + origin[2]) / SCALE)


def model_rank(model: str) -> int:
    low = model.lower()
    if "_shadow" in low:
        return 9
    if "_l3" in low:
        return 3
    if "_l2" in low:
        return 2
    if "_l1" in low:
        return 1
    return 0


def is_visual_model(model: str) -> bool:
    low = model.lower()
    bad = ("clip", "collisionmodel", "col_", "occluder", "playerclip",
           "cameraclip", "monsterclip", "vehicleclip", "shadow")
    return not any(b in low for b in bad)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", required=True, help="instance*.zwei or decompressed .bin")
    ap.add_argument("--game", default=DEFAULT_GAME)
    ap.add_argument("--map", default="losing_grip_on_ourselves")
    ap.add_argument("--package", default="", help="explicit .tangoresource")
    ap.add_argument("--center", default="", help="x,y,z local (filters entities)")
    ap.add_argument("--radius", type=float, default=0.0,
                    help="keep entities within this radius of --center")
    ap.add_argument("--layer", default="", help="keep entities whose layer contains this")
    ap.add_argument("--exclude-layer", default="",
                    help="comma-separated layer substrings to drop")
    ap.add_argument("--exclude-name", default="",
                    help="comma-separated entity-name prefixes/substrings to drop")
    ap.add_argument("--only-model", default="",
                    help="only keep entities whose model contains this substring")
    ap.add_argument("--exclude-model", default="",
                    help="comma-separated model substrings to drop")
    ap.add_argument("--exclude-class", default="",
                    help="comma-separated class prefixes to drop")
    ap.add_argument("--keep-empty-layer", action="store_true",
                    help="with --layer, also keep entities that have no layer")
    ap.add_argument("--preset", choices=("", "opening", "static"), default="",
                    help="opening: drop pickups, inactive faveroom/other-area "
                         "layers and non-geometry classes")
    ap.add_argument("--axis-mode", choices=("cols", "rows"), default="rows")
    ap.add_argument("--no-ceilings", action="store_true",
                    help="drop upward-facing horizontal triangles above --ceiling-z")
    ap.add_argument("--ceiling-z", type=float, default=1.2,
                    help="local z above which horizontal faces are treated as ceilings")
    ap.add_argument("--out", required=True, help="output OBJ")
    ap.add_argument("--json", default="", help="output placement manifest")
    args = ap.parse_args(argv)
    if not args.game:
        raise SystemExit("no game install found: pass --game or set TEW_GAME_ROOT")

    data = open(args.save, "rb").read()
    payload, how = PSE.decompress_save(data)
    rows = PSE.build_rows(payload)
    print("entities in save: %d (%s)" % (len(rows), how))

    if args.preset:
        if args.preset in ("opening", "static"):
            keep_classes = ("idStaticEntity", "idInstanceEntity", "idProp",
                            "idProp_Moveable", "idStatic", "idMoveable")
            filtered = []
            for r in rows:
                cls = r["class"]
                if not any(cls.startswith(k) for k in keep_classes):
                    continue
                low = r["name"].lower()
                if any(low.startswith(k) for k in
                       ("common_game_prop", "sroomitm", "game_prop", "item_",
                        "archive_")):
                    continue
                if "faveroom" in low:
                    continue
                if any("faveroom" in l.lower() for l in r["layers"]):
                    continue
                if args.preset == "opening" and r["layers"]:
                    active = ("saveroom_control/saveroom_fileroom",
                              "saveroom_control/saveroom_2nd_version",
                              "saveroom_control/saveroom_lobotomy_props")
                    if not any(a in l.lower() for l in r["layers"] for a in active):
                        continue
                filtered.append(r)
            rows = filtered
            print("preset %s: %d entities" % (args.preset, len(rows)))

    if args.exclude_name:
        needles = [s.strip().lower() for s in args.exclude_name.split(",") if s.strip()]
        rows = [r for r in rows
                if not any(n in r["name"].lower() for n in needles)]
    if args.exclude_layer:
        needles = [s.strip().lower() for s in args.exclude_layer.split(",") if s.strip()]
        rows = [r for r in rows
                if not any(n in l.lower() for l in r["layers"] for n in needles)]
    if args.exclude_class:
        needles = [s.strip() for s in args.exclude_class.split(",") if s.strip()]
        rows = [r for r in rows
                if not any(r["class"].startswith(n) for n in needles)]
    if args.only_model:
        needle = args.only_model.lower()
        rows = [r for r in rows
                if any(needle in m.lower() for m in r["models"])]
    if args.exclude_model:
        needles = [s.strip().lower() for s in args.exclude_model.split(",") if s.strip()]
        rows = [r for r in rows
                if not any(n in m.lower() for m in r["models"] for n in needles)]

    if args.layer:
        needle = args.layer.lower()
        rows = [r for r in rows
                if any(needle in l.lower() for l in r["layers"])
                or (args.keep_empty_layer and not r["layers"])]
    if args.center:
        c = [float(v) for v in args.center.split(",")]
        if len(c) != 3:
            raise SystemExit("--center needs x,y,z")
        r = args.radius or 25.0
        keep = []
        for row in rows:
            p = row["origin_local"]
            if ((p[0]-c[0])**2 + (p[1]-c[1])**2 + (p[2]-c[2])**2) <= r*r:
                keep.append(row)
        rows = keep
    print("selected entities: %d" % len(rows))

    pkg_path = args.package or os.path.join(args.game, "base", args.map + ".tangoresource")
    pkg = tango_extract.Package(pkg_path)
    index = pkg_lwo_index(pkg)
    cache = os.path.join(os.path.dirname(os.path.abspath(args.out)), "lmb_cache")

    verts = []
    faces = []
    groups = []
    used = []
    skipped = []
    for row in rows:
        model = None
        for m in row["models"]:
            if is_visual_model(m):
                if model is None or model_rank(m) < model_rank(model):
                    model = m
        if not model:
            continue
        path = extract_lmb(pkg, index, model, cache)
        if not path:
            skipped.append((row["name"], model, "not in package"))
            continue
        try:
            _, subs, _, _ = lmb_parse.parse(path)
        except Exception as exc:
            skipped.append((row["name"], model, "parse: %s" % exc))
            continue
        off = len(verts)
        nv = 0
        nf = 0
        bad_subs = 0
        for sub in subs:
            if (sub.name.startswith("textures/common/") or "clip" in sub.name.lower()
                    or "occluder" in sub.name.lower()):
                continue
            if len(sub.verts) == 0 or len(sub.indices) < 3:
                continue
            if not all(math.isfinite(v[0]) and math.isfinite(v[1]) and math.isfinite(v[2])
                       for v in sub.verts):
                bad_subs += 1
                continue
            base = nv
            for (x, y, z, u, vv) in sub.verts:
                verts.append(transform((x, y, z), row["axis"], row["origin_render"], args.axis_mode))
            for a, b, c in sub.triangles():
                ia, ib, ic = off + base + a, off + base + b, off + base + c
                if args.no_ceilings:
                    pa, pb, pc = verts[ia], verts[ib], verts[ic]
                    ux, uy, uz = pb[0]-pa[0], pb[1]-pa[1], pb[2]-pa[2]
                    vx, vy, vz = pc[0]-pa[0], pc[1]-pa[1], pc[2]-pa[2]
                    nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                    ln = (nx*nx + ny*ny + nz*nz) ** 0.5 or 1.0
                    cz = (pa[2] + pb[2] + pc[2]) / 3.0
                    if abs(nz / ln) > 0.7 and cz > args.ceiling_z:
                        continue
                faces.append((ia, ib, ic))
                nf += 1
            nv += len(sub.verts)
        if nv == 0:
            continue
        groups.append((row["name"], off + 1, nv, nf))
        used.append(row)

    if not verts:
        print("no geometry produced")
        return 1

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# The Evil Within -- save-derived visual area OBJ\n")
        fh.write("# save: %s\n" % os.path.abspath(args.save))
        fh.write("# map: %s\n" % args.map)
        fh.write("# center: %s radius: %s layer: %s\n"
                 % (args.center, args.radius, args.layer))
        fh.write("# entities used: %d  vertices: %d  triangles: %d\n"
                 % (len(used), len(verts), len(faces)))
        for p in verts:
            fh.write("v %.5f %.5f %.5f\n" % p)
        cur = 0
        written = set()
        for name, first, nv, nf in groups:
            safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
            if safe in written:
                safe += "_%d" % first
            written.add(safe)
            fh.write("\ng %s\n" % safe)
            for a, b, c in faces[cur:cur + nf]:
                fh.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
            cur += nf

    print("wrote %s: %d entities, %d verts, %d tris"
          % (out, len(used), len(verts), len(faces)))
    print("skipped: %d" % len(skipped))
    for s in skipped[:10]:
        print("  ", s)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"save": os.path.abspath(args.save),
                       "entities_used": used,
                       "skipped": skipped,
                       "obj": out}, fh, indent=1)
            fh.write("\n")
        print("wrote", args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
