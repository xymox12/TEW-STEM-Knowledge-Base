#!/usr/bin/env python3
"""Accessory sheets: meshes, materials, atlas rects, UV masks and island maps.

This module is the shared description of Sebastian's (pl0000) non-clothes,
non-skin, non-head gear:

    pl0000_tools_c_ng          boots, belt, holster, shoulder/back straps,
                               pouches and the vest buttons (one leather sheet)
    pl0000_tools_metal_c_ng    belt buckle, holster/finger ring, buckles,
                               clasps and the police badge (one metal sheet)
    pl00_clothes_c_ng          the belt strap that is only visible in the
                               damage kit (`m_vest_damage_belt__dv`); the rest
                               of that rect is clothes

`pl00_leg_rope_c_ng` is deliberately *not* here: it belongs to pl0006, not
pl0000 (the 2026-11-21 inventory attributed it to Sebastian by mistake).

The module also collects the other characters that use the same material
*names*: the .vmtr record is keyed by the name, so they resolve to the same
rect.  Survey and installer both need that list.

No function here writes a game file.  Meshes are read from the packages (or a
cache under the work folder) and images go under the work folder.
"""
import gzip
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import md6mesh_parse  # noqa: E402
from tango_extract import Package  # noqa: E402

# material -> (label, category names in display order)
ACCESSORY_MATERIALS = {
    "characters/pl/pl0000/model/texture/pl0000_tools_c_ng": {
        "short": "pl0000_tools_c_ng",
        "label": "leather gear",
        "categories": ["boots", "belt", "holster", "straps", "pouches",
                       "vest_buttons"],
        "diffuse_slot": 1,
    },
    "characters/pl/pl0000/model/texture/pl0000_tools_metal_c_ng": {
        "short": "pl0000_tools_metal_c_ng",
        "label": "metal gear",
        "categories": ["fittings", "belt_buckle", "holster_ring"],
        "diffuse_slot": 1,
    },
    "characters/pl/pl0000/model/texture/pl00_clothes_c_ng": {
        "short": "pl00_clothes_c_ng",
        "label": "clothes sheet (damage-kit belt)",
        "categories": ["damage_belt", "clothes_other"],
        "diffuse_slot": 1,
    },
}

# Stable colours for the island maps.
CATEGORY_COLOURS = {
    "boots": (220, 64, 48),
    "belt": (60, 190, 90),
    "holster": (56, 108, 220),
    "straps": (240, 196, 48),
    "pouches": (232, 120, 32),
    "vest_buttons": (176, 72, 200),
    "fittings": (150, 158, 170),
    "belt_buckle": (200, 96, 220),
    "holster_ring": (255, 150, 40),
    "damage_belt": (60, 190, 90),
    "clothes_other": (70, 70, 70),
}

TOOLS_C = "characters/pl/pl0000/model/texture/pl0000_tools_c_ng"
TOOLS_METAL = "characters/pl/pl0000/model/texture/pl0000_tools_metal_c_ng"
CLOTHES = "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"


def norm(name):
    return (name or "").replace("\\", "/").strip("/").lower()


# ---------------------------------------------------------------------------
# .vmtr index
# ---------------------------------------------------------------------------
_VMTR_LINE = None


def load_vmtr(vt_dir=None):
    """{atlas: {material: {x,y,w,h,flags,hash,file}}} for every *_vmtr.vmtr."""
    import re
    global _VMTR_LINE
    if _VMTR_LINE is None:
        _VMTR_LINE = re.compile(
            r'^\s*(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)\s+(-?\d+)\s+(-?\d+)\s+'
            r'(-?\d+)\s+"([^"]*)"\s*$')
    vt_dir = Path(vt_dir or config.VT_DIR)
    out = {}
    for path in sorted(vt_dir.glob("*_vmtr.vmtr")):
        atlas = path.name[:-len("_vmtr.vmtr")]
        recs = {}
        with open(path, encoding="latin-1") as fh:
            for line in fh:
                m = _VMTR_LINE.match(line)
                if not m:
                    continue
                x, y, w, h, flags, _ts, mh, name = m.groups()
                recs[norm(name)] = {
                    "x": int(x), "y": int(y), "w": int(w), "h": int(h),
                    "flags": int(flags), "hash": int(mh),
                    "file": path.name,
                }
        out[atlas] = recs
    return out


def atlas_path(atlas, vt_dir=None):
    vt_dir = Path(vt_dir or config.VT_DIR)
    return vt_dir / (atlas + "_vmtr.pages")


# ---------------------------------------------------------------------------
# Mesh access
# ---------------------------------------------------------------------------
_NAMES = None


def names_index():
    global _NAMES
    if _NAMES is None:
        path = config.INDEX / "names.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            _NAMES = json.load(fh)
    return _NAMES


def mesh_cache_dir():
    d = config.SURVEY / "accessories" / "md6"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_mesh(resource=None, file=None, package=None):
    """Parse an md6mesh.  `resource` is the packaged name; `file` the
    characters/... path from the character mesh report.

    An already extracted copy under the character work folder is reused first
    (fast); otherwise the payload is read from a package and cached under the
    texture-import work folder.
    """
    if resource is None:
        if file is None:
            raise ValueError("resource or file required")
        resource = "generated/nextgen/" + file[:-len(".md6mesh")] + ".bmd6model"
    resource = norm(resource)
    cache = mesh_cache_dir() / (Path(resource).stem + ".md6mesh")
    if not cache.is_file():
        names = names_index()
        copies = names.get(resource)
        if not copies:
            # case-insensitive fallback
            low = resource.lower()
            copies = names.get(low)
            if not copies:
                raise KeyError("mesh resource not in any package: %s" % resource)
        pkg_name, entry, _off, _comp, _uncomp = copies[0]
        pkg = Package(str(config.BASE / (pkg_name + ".tangoresource")))
        cache.write_bytes(pkg.payload(entry))
    _hdr, subs = md6mesh_parse.parse(str(cache))
    return subs


def load_mesh_report():
    path = config.CHAR_WORK / "mesh" / "report.json"
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def unique_meshes(report=None):
    """One row per distinct mesh file; the report repeats it per package."""
    report = report or load_mesh_report()
    seen = {}
    for row in report:
        if "error" in row:
            continue
        key = (row.get("id"), row.get("file"))
        cur = seen.get(key)
        if cur is None:
            cur = dict(row)
            cur["packages"] = [row.get("package")]
            seen[key] = cur
        elif row.get("package") not in cur["packages"]:
            cur["packages"].append(row.get("package"))
    return list(seen.values())


def meshes_using_material(material, report=None):
    """Unique meshes whose submesh material equals `material`."""
    material = norm(material)
    out = []
    for row in unique_meshes(report):
        subs = [s for s in row.get("submeshes", [])
                if norm(s.get("material")) == material]
        if subs:
            item = dict(row)
            item["using_submeshes"] = subs
            out.append(item)
    return out


def character_table():
    path = config.CHAR_WORK / "_inventory" / "characters.json"
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def users_of_material(material, report=None, table=None):
    """Every character mesh that uses `material`, from the character table
    *and* the mesh report, deduplicated by (character id, mesh stem).

    The character table is complete for the 209 shipped characters; the mesh
    report adds meshes the table does not carry (e.g. the DLC2 pl0220/pl0301
    variants).  Used by the sharing analysis.
    """
    material = norm(material)
    table = table or character_table()
    out = {}
    for cid, ch in table.get("characters", {}).items():
        for mesh, rec in (ch.get("meshes") or {}).items():
            subs = [s for s in rec.get("submeshes", [])
                    if norm(s.get("material")) == material]
            if not subs:
                continue
            key = (cid, mesh)
            out[key] = {
                "id": cid, "mesh": mesh, "prefix": ch.get("prefix"),
                "display": ch.get("display_name"),
                "packages": sorted(rec.get("packages") or
                                   ([rec["package"]] if rec.get("package") else [])),
                "using_submeshes": subs,
                "resource": "generated/nextgen/characters/%s/%s/model/%s.bmd6model"
                            % (ch.get("prefix") or mesh[:2], cid, mesh),
            }
    for row in unique_meshes(report):
        subs = [s for s in row.get("submeshes", [])
                if norm(s.get("material")) == material]
        if not subs:
            continue
        stem = Path(row["file"]).stem
        key = (row.get("id"), stem)
        if key in out:
            continue
        out[key] = {
            "id": row.get("id"), "mesh": stem, "prefix": None,
            "display": None,
            "packages": sorted(set(row.get("packages") or [])),
            "using_submeshes": subs,
            "resource": "generated/nextgen/" + row["file"][:-len(".md6mesh")] +
                        ".bmd6model",
        }
    return list(out.values())


def load_mesh_for_user(user):
    """Load a user's mesh; tries the derived resource and a case-insensitive
    fallback.  Returns None when the mesh is not shipped under that name."""
    names = names_index()
    candidates = [user["resource"]]
    rid = user.get("id") or ""
    mesh = user.get("mesh") or ""
    prefix = user.get("prefix") or (rid[:2] if rid else "")
    if prefix and rid and mesh:
        candidates.append("generated/nextgen/characters/%s/%s/model/%s.bmd6model"
                          % (prefix, mesh, mesh))
    for res in candidates:
        res = norm(res)
        if res in names:
            return load_mesh(resource=res)
    low = {k.lower(): k for k in names}
    for res in candidates:
        if res.lower() in low:
            return load_mesh(resource=low[res.lower()])
    return None


def pl0000_mesh():
    for row in unique_meshes():
        if row.get("id") == "pl0000" and "pl0000_ng" in row.get("file", ""):
            return row
    raise RuntimeError("pl0000_ng mesh row not found in the character report")


# ---------------------------------------------------------------------------
# UV geometry
# ---------------------------------------------------------------------------
def _find(parent, a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


def _union(parent, a, b):
    ra, rb = _find(parent, a), _find(parent, b)
    if ra != rb:
        parent[rb] = ra


def components_3d(sub, eps=0.02):
    """Group triangles into 3D-connected parts.

    Vertices in the md6 are split at UV/normal seams, so index connectivity
    fragments the parts.  Welding positions (eps in render units) recovers the
    physical piece: belt, holster body, each strap, each pouch, each boot.
    Returns (triangles, per-triangle component id, stats per component).
    """
    tris = list(sub.triangles())
    P = np.asarray([v[:3] for v in sub.verts], dtype=np.float64)
    Q = np.round(P / eps).astype(np.int64)
    parent = list(range(len(tris)))
    edges = {}
    for ti, t in enumerate(tris):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ka, kb = tuple(Q[a]), tuple(Q[b])
            key = (ka, kb) if ka <= kb else (kb, ka)
            if key in edges:
                _union(parent, ti, edges[key])
            else:
                edges[key] = ti
    groups = {}
    for ti in range(len(tris)):
        groups.setdefault(_find(parent, ti), []).append(ti)
    # renumber in descending triangle count (stable, readable)
    order = sorted(groups.values(), key=len, reverse=True)
    tri_comp = [0] * len(tris)
    stats = []
    for ci, idxs in enumerate(order):
        vs = set()
        for ti in idxs:
            tri_comp[ti] = ci
            vs.update(tris[ti])
        Pp = P[list(vs)]
        UV = np.asarray([[sub.verts[v][3], sub.verts[v][4]] for v in vs])
        stats.append({
            "tris": len(idxs),
            "z": (float(Pp[:, 2].min()), float(Pp[:, 2].max())),
            "centroid": [float(x) for x in Pp.mean(0)],
            "dims": [float(x) for x in (Pp.max(0) - Pp.min(0))],
            "uv": [float(x) for x in UV.min(0)] + [float(x) for x in UV.max(0)],
        })
    return tris, tri_comp, stats


def classify_holster_component(st):
    """Name a 3D part of `m_holster__lt` from its size and height."""
    z0, z1 = st["z"]
    dims = st["dims"]
    c = st["centroid"]
    if dims[0] > 10.0 and dims[1] > 10.0 and z1 < 62.0:
        return "belt"           # the band that goes round the waist
    if c[1] > 6.0 and (z1 - z0) > 8.0 and z0 < 58.0:
        return "holster"        # the large leather body on the hip
    if z0 >= 63.0:
        return "straps"         # shoulder harness / back straps / keepers
    return "pouches"            # belt pouches, flaps and cartridge loops


def classify_submesh(material, sub, tri_comp=None, comp_stats=None):
    """Per-triangle category ids for one submesh of an accessory material."""
    material = norm(material)
    name = (sub.name or "").lower()
    ntri = len(sub.indices) // 3
    if material == CLOTHES:
        cat = "damage_belt" if "damage_belt" in name else "clothes_other"
        return [cat] * ntri
    if material == TOOLS_METAL:
        if "ring" in name:
            return ["holster_ring"] * ntri
        if "vest_metal" in name:
            return ["belt_buckle"] * ntri
        return ["fittings"] * ntri
    # tools_c_ng
    if "boots" in name:
        return ["boots"] * ntri
    if "botton" in name or "button" in name:
        return ["vest_buttons"] * ntri
    if "holster" in name:
        out = [None] * ntri
        for ci, st in enumerate(comp_stats):
            cat = classify_holster_component(st)
            for ti in range(ntri):
                if tri_comp[ti] == ci:
                    out[ti] = cat
        return [c or "pouches" for c in out]
    return ["pouches"] * ntri


# ---------------------------------------------------------------------------
# UV rasterisation (wrapped, so islands outside 0..1 land on the sheet)
# ---------------------------------------------------------------------------
def _unwrap(values):
    mn, mx = min(values), max(values)
    if mx - mn > 0.5:
        values = [v + 1.0 if v < 0.5 else v for v in values]
    mn = min(values)
    if mn < 0.0 or mn >= 1.0:
        shift = math.floor(mn)
        values = [v - shift for v in values]
    return values


def rasterise_labels(tris, sub, labels, width, height):
    """Fold a wrapped 1x label image.

    Triangles are unwrapped across the UV seam and drawn into a 2x2 canvas;
    the four quadrants are then folded together (max label wins).  `labels` is
    one category name per triangle.
    """
    from PIL import Image, ImageDraw
    names = sorted(set(labels))
    ids = {n: i + 1 for i, n in enumerate(names)}
    canvas = Image.new("L", (width * 2, height * 2), 0)
    draw = ImageDraw.Draw(canvas)
    verts = sub.verts
    for ti, (a, b, c) in enumerate(tris):
        us = _unwrap([verts[a][3], verts[b][3], verts[c][3]])
        vs = _unwrap([verts[a][4], verts[b][4], verts[c][4]])
        pts = [(us[0] * width, vs[0] * height),
               (us[1] * width, vs[1] * height),
               (us[2] * width, vs[2] * height)]
        draw.polygon(pts, fill=ids[labels[ti]])
    arr = np.asarray(canvas)
    folded = np.maximum.reduce([
        arr[0:height, 0:width], arr[0:height, width:2 * width],
        arr[height:2 * height, 0:width], arr[height:2 * height, width:2 * width],
    ])
    return folded, {i + 1: n for i, n in enumerate(names)}


def accessory_masks(material, width, height, subs=None, mesh_row=None):
    """{category: bool mask} and a label image for one material on pl0000.

    Only the selected pl0000_ng body mesh is used.  Width/height are the
    atlas rect dimensions.
    """
    subs = subs if subs is not None else load_mesh(file=pl0000_mesh()["file"])
    mask = np.zeros((height, width), np.uint8)
    key_to_id = {}
    next_id = 1
    for sub in subs:
        if norm(sub.material) != norm(material):
            continue
        if norm(material) == TOOLS_C and "holster" in (sub.name or "").lower():
            tris, tri_comp, stats = components_3d(sub)
            labels = classify_submesh(material, sub, tri_comp, stats)
        else:
            tris = list(sub.triangles())
            labels = classify_submesh(material, sub)
        part, part_ids = rasterise_labels(tris, sub, labels, width, height)
        for pid, name in part_ids.items():
            if name not in key_to_id:
                key_to_id[name] = next_id
                next_id += 1
            mask[part == pid] = key_to_id[name]
    out = {}
    for name, cid in key_to_id.items():
        out[name] = mask == cid
    return out, mask, {v: k for k, v in key_to_id.items()}


def coverage_mask(material, width, height, mesh_row):
    """Union UV coverage of any mesh that uses `material`."""
    mask = np.zeros((height, width), bool)
    for sub in load_mesh(file=mesh_row["file"]):
        if norm(sub.material) != norm(material):
            continue
        tris = list(sub.triangles())
        part, _ids = rasterise_labels(tris, sub, ["x"] * len(tris), width, height)
        mask |= part > 0
    return mask


def coverage_of_submeshes(submesh_list, width, height):
    """Union UV coverage of a list of parsed submeshes, and the label map."""
    mask = np.zeros((height, width), bool)
    for sub in submesh_list:
        tris = list(sub.triangles())
        part, _ids = rasterise_labels(tris, sub, ["x"] * len(tris), width, height)
        mask |= part > 0
    return mask


def colourise(mask, names, categories):
    """RGB array from a label image."""
    rgb = np.zeros(mask.shape + (3,), np.uint8)
    for cid, name in names.items():
        if name in CATEGORY_COLOURS:
            rgb[mask == cid] = CATEGORY_COLOURS[name]
    return rgb


def overlay(diffuse, mask, names, alpha=0.55):
    """Blend the category colours over a diffuse RGB array."""
    rgb = colourise(mask, names, None).astype(np.float64)
    hit = (mask > 0)
    out = diffuse.astype(np.float64).copy()
    if out.ndim == 2:
        out = np.repeat(out[..., None], 3, axis=2)
    out[hit] = out[hit] * (1.0 - alpha) + rgb[hit] * alpha
    return out.clip(0, 255).astype(np.uint8)


def save_island(rgb, categories, path, row=26):
    """Save a flat category map with a colour key underneath."""
    from PIL import Image, ImageDraw
    img = Image.fromarray(rgb)
    rows = max(1, (len(categories) + 3) // 4)
    out = Image.new("RGB", (img.width, img.height + row * rows), (0, 0, 0))
    out.paste(img, (0, 0))
    draw = ImageDraw.Draw(out)
    y = img.height + 4
    x = 4
    for cat in categories:
        col = CATEGORY_COLOURS.get(cat, (255, 255, 255))
        if x + 300 > out.width:
            x = 4
            y += row
        draw.rectangle([x, y, x + 18, y + 18], fill=col)
        draw.text((x + 24, y + 3), cat, fill=(235, 235, 235))
        x += 300
    out.save(path)


def load_diffuse(atlas, rect, mip=0):
    """Decode one rect's diffuse plane (slot 1) through the game decoder."""
    sys.path.insert(0, str(config.SCRIPTS))
    from vt_rect_planes import decode_rect
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="acc_", dir=str(config.WORK)))
    try:
        decode_rect(atlas, rect, mip, str(tmp), progress=False)
        from PIL import Image
        img = Image.open(tmp / "slot1_diffuse.png")
        return np.asarray(img.convert("RGB"))
    finally:
        for p in tmp.glob("*"):
            try:
                p.unlink()
            except OSError:
                pass
        try:
            tmp.rmdir()
        except OSError:
            pass


def page_ranges(rect, mip):
    """(x0,x1,y0,y1) page indices for a rect at a mip (120 texels per page)."""
    x, y, w, h = rect
    s = 120 << mip
    return x // s, (x + w - 1) // s, y // s, (y + h - 1) // s


def pages_for_rect(rect, max_mip=6):
    """[(mip, x, y)] page list, one entry per page record touching the rect."""
    out = []
    for mip in range(max_mip + 1):
        x0, x1, y0, y1 = page_ranges(rect, mip)
        for py in range(y0, y1 + 1):
            for px in range(x0, x1 + 1):
                out.append((mip, px, py))
    return out


def rect_overlap(a, b, margin=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + margin <= bx or bx + bw + margin <= ax or
                ay + ah + margin <= by or by + bh + margin <= ay)
