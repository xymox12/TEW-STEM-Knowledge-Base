#!/usr/bin/env python3
"""Survey Sebastian's accessory sheets (checkpoint 1 of the accessory task).

Read-only over the packages, the atlases and the character mesh report.  The
output is a readable report, a JSON table and one island map per sheet:

    <work>/survey/accessories/accessories.md
    <work>/survey/accessories/accessories.json
    <work>/survey/accessories/island_<material>.png       flat category map
    <work>/survey/accessories/overlay_<material>.png      map over the diffuse
    <work>/survey/accessories/sharing_<material>.png      Sebastian vs others
    <work>/survey/accessories/masks/<material>_<cat>.png  binary mask per part

Categories and the sheet -> material mapping live in ``acc_sheets.py``.

Usage:
    python scripts\\survey_accessories.py
    python scripts\\survey_accessories.py --no-decode   # reuse decoded sheets
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
from tango_extract import Package  # noqa: E402

from PIL import Image  # noqa: E402

OUT = config.SURVEY / "accessories"
CHAPTER_ATLASES = [
    "a_planted_seed_will_grow", "an_emergency_call", "an_evil_within",
    "casualties", "claws_of_the_horde", "inner_recesses",
    "losing_grip_on_ourselves", "remnants", "reunion", "the_craftsmans_tools",
    "the_cruelest_intentions", "the_keeper", "the_ride", "ulterior_motives",
]
DLC_ATLASES = ["dlc1_chapter1", "dlc1_chapter2", "dlc2_chapter3",
               "dlc2_chapter4", "dlc_box_stage_0_main"]
VIEWER_ATLASES = ["modelviewer", "modelviewer_dlc1", "modelviewer_dlc2",
                  "title_dlc3"]


def group_of(atlas):
    low = atlas.lower()
    if low in {x.lower() for x in CHAPTER_ATLASES}:
        return "base"
    if low in {x.lower() for x in DLC_ATLASES}:
        return "dlc"
    if low in {x.lower() for x in VIEWER_ATLASES}:
        return "viewer"
    if low == "common":
        return "common"
    return "other"


# ---------------------------------------------------------------------------
def decl_text(package, entry):
    pkg = Package(str(config.BASE / (package + ".tangoresource")))
    return pkg.payload(entry).decode("latin-1")


def find_decl_rows(name):
    with open(config.INDEX / "decls.json", encoding="utf-8") as fh:
        rows = json.load(fh)
    return [r for r in rows if r["name"] == name]


def decl_for(material, package="an_emergency_call"):
    """First copy of a material decl (identical text in every package)."""
    resource = "generated/decls/material/" + material + ".decl"
    rows = find_decl_rows(resource)
    if not rows:
        return None, None
    row = next((r for r in rows if r["package"] == package), rows[0])
    return row, decl_text(row["package"], row["entry"])


def parse_decl_params(text):
    """Only the simple `key value` lines we need from a material decl."""
    import re
    params = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("//") or "{" in line:
            continue
        m = re.match(r'([A-Za-z0-9_]+)\s+(.+)', line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        elif re.match(r'^-?\d+(\.\d+)?$', val):
            val = float(val) if "." in val else int(val)
        params[key.lower()] = val
    return params


def alias_scan(targets):
    """Every material decl whose `virtualmaterial` points at one of `targets`."""
    cache = OUT / "aliases.json"
    key = hashlib.sha256(("v2|" + json.dumps(sorted(targets))).encode()).hexdigest()[:16]
    if cache.is_file():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("key") == key:
            return data["aliases"]
    with open(config.INDEX / "decls.json", encoding="utf-8") as fh:
        rows = json.load(fh)
    rows = [r for r in rows if r["name"].startswith("generated/decls/material/")
            and r["name"].endswith(".decl")]
    by_pkg = {}
    for r in rows:
        by_pkg.setdefault(r["package"], []).append(r)
    want = {A.norm(t) for t in targets}
    aliases = []
    uniq = {}
    import re
    for pkg_name, items in sorted(by_pkg.items()):
        path = config.BASE / (pkg_name + ".tangoresource")
        if not path.is_file():
            continue
        pkg = Package(str(path))
        for r in items:
            try:
                text = pkg.payload(r["entry"]).decode("latin-1")
            except Exception:
                continue
            if "virtualmaterial" not in text:
                continue
            for line in text.splitlines():
                if "virtualmaterial" not in line.lower():
                    continue
                m = re.search(r'"([^"]*)"', line)
                if not m:
                    continue
                val = A.norm(m.group(1))
                if val in want:
                    key = (r["name"], m.group(1))
                    cur = uniq.get(key)
                    if cur is None:
                        uniq[key] = {"material": r["name"], "package": pkg_name,
                                     "packages": [pkg_name],
                                     "virtualmaterial": m.group(1)}
                    elif pkg_name not in cur["packages"]:
                        cur["packages"].append(pkg_name)
    result = sorted(uniq.values(), key=lambda a: (a["virtualmaterial"], a["material"]))
    for a in result:
        a["packages"] = sorted(a["packages"])
    cache.write_text(json.dumps({"key": key, "aliases": result}, indent=1),
                     encoding="utf-8")
    return result


def bimage_index():
    with open(config.INDEX / "bimages.json", encoding="utf-8") as fh:
        b = json.load(fh)
    out = {}
    for r in b:
        name = A.norm(r["name"])
        if name.endswith(".bimage"):
            name = name[:-len(".bimage")]
        out.setdefault(name, []).append(r)
    return out


def bimages_for(bimages, name):
    """Resolve a decl texture name against the packaged .bimage names."""
    key = A.norm(name)
    for cand in (key, "generated/textures/" + key):
        if cand in bimages:
            return bimages[cand]
    # the decl and the package differ in case in places; try a suffix match
    for k, rows in bimages.items():
        if k.endswith("/" + key):
            return rows
    return None


def bimage_group_summary(rows):
    groups = {}
    for r in rows:
        name = r["package"]
        if name.startswith("dlc1_") or name == "dlc_box_stage_0_main":
            g = "dlc1"
        elif name.startswith("dlc2_") or name == "title_dlc3":
            g = "dlc2"
        elif name.startswith("modelviewer") or name.startswith("title"):
            g = "viewer"
        else:
            g = "base"
        groups.setdefault(g, set()).add(r["payload_sha256"])
    return {k: sorted(v) for k, v in groups.items()}


# ---------------------------------------------------------------------------
def save_island(rgb, categories, path):
    """Category map with a colour key under it."""
    from PIL import ImageDraw
    row = 26
    img = Image.fromarray(rgb)
    out = Image.new("RGB", (img.width, img.height + row * max(1, (len(categories) + 3) // 4)),
                    (0, 0, 0))
    out.paste(img, (0, 0))
    draw = ImageDraw.Draw(out)
    y = img.height + 4
    x = 4
    for i, cat in enumerate(categories):
        col = A.CATEGORY_COLOURS.get(cat, (255, 255, 255))
        if x + 300 > out.width:
            x = 4
            y += row
        draw.rectangle([x, y, x + 18, y + 18], fill=col)
        draw.text((x + 24, y + 3), cat, fill=(235, 235, 235))
        x += 300
    out.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-decode", action="store_true",
                    help="reuse decoded diffuse sheets if present")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "masks").mkdir(parents=True, exist_ok=True)
    (out / "decoded").mkdir(parents=True, exist_ok=True)
    for stale in (out / "masks").glob("*.png"):
        stale.unlink()

    vmtr = A.load_vmtr()
    bimages = bimage_index()
    report = A.load_mesh_report()
    meshes = A.unique_meshes(report)

    pl = next(r for r in meshes
              if r.get("id") == "pl0000" and "pl0000_ng" in r.get("file", ""))
    pl_subs = A.load_mesh(file=pl["file"])

    # ---- submesh -> accessory ------------------------------------------------
    submesh_rows = []
    accessory_cats = {c for info in A.ACCESSORY_MATERIALS.values()
                      for c in info["categories"]} - {"clothes_other", "other"}

    def other_category(sub):
        mat = A.norm(sub.material)
        name = (sub.name or "").lower()
        if mat == A.CLOTHES:
            return "clothes (damage kit)" if "damage" in name else "clothes"
        if mat.endswith("/pl00_clothes_damage_c_ng"):
            return "clothes (damage kit)"
        if mat.endswith("/hand_c_ng"):
            return "skin (hand)"
        if mat.endswith("/pl0000_damage_c_ng"):
            return "damage/blood"
        if any(k in mat for k in ("head", "face", "teeth", "eye", "hair",
                                  "beard", "eyelash", "cornea")):
            return "head/skin"
        return "other"

    for i, sub in enumerate(pl_subs):
        mat = A.norm(sub.material)
        if mat in A.ACCESSORY_MATERIALS:
            if mat == A.TOOLS_C and "holster" in (sub.name or "").lower():
                tris, tri_comp, stats = A.components_3d(sub)
                labels = A.classify_submesh(mat, sub, tri_comp, stats)
                parts = []
                for ci, st in enumerate(stats):
                    parts.append({"part": A.classify_holster_component(st),
                                  "tris": st["tris"],
                                  "z": [round(x, 1) for x in st["z"]],
                                  "centroid": [round(x, 1) for x in st["centroid"]],
                                  "dims": [round(x, 1) for x in st["dims"]]})
            else:
                labels = A.classify_submesh(mat, sub)
                parts = [{"part": labels[0] if labels else "?",
                          "tris": len(labels)}]
            cats = sorted(set(labels))
        else:
            cats = [other_category(sub)]
            parts = [{"part": cats[0], "tris": len(sub.indices) // 3}]
        submesh_rows.append({
            "index": i, "submesh": sub.name, "material": sub.material,
            "verts": len(sub.verts), "tris": len(sub.indices) // 3,
            "categories": cats, "parts": parts,
            "accessory": any(c in accessory_cats for c in cats),
        })

    # ---- per-material storage and rects -------------------------------------
    materials = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        name = A.norm(mat)
        recs = {atlas: recs.get(name) for atlas, recs in vmtr.items()
                if recs.get(name)}
        row, text = decl_for(name)
        params = parse_decl_params(text) if text else {}
        materials[mat] = {
            "short": info["short"], "label": info["label"],
            "categories": info["categories"],
            "rects": recs,
            "decl_resource": row["name"] if row else None,
            "decl_packages": len(find_decl_rows(row["name"])) if row else 0,
            "decl_params": {k: params.get(k) for k in
                            ("diffusemap", "bumpmap", "specularmap", "powermap",
                             "materialmap", "virtualmapping",
                             "usevirtualmapping", "virtualmaterial")},
            "aliases": [],
        }

    # ---- per-sheet island maps ----------------------------------------------
    sheets = {}
    mask_cache = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        recs = materials[mat]["rects"]
        if not recs:
            continue
        # preferred atlas: common for the two common sheets, ch5 for metal
        atlas = "common" if "common" in recs else (
            "Inner_Recesses" if "Inner_Recesses" in recs else sorted(recs)[0])
        rec = recs[atlas]
        rect = (rec["x"], rec["y"], rec["w"], rec["h"])
        width, height = rec["w"], rec["h"]
        masks, label_img, id_to_name = A.accessory_masks(mat, width, height,
                                                        subs=pl_subs)
        mask_cache[mat] = masks
        # Which pixels of each category are also sampled by a *different*
        # submesh of the same material (e.g. the damage belt on the clothes
        # sheet lies under the clean clothes triangles)?
        sub_cats = {}
        for sub in pl_subs:
            if A.norm(sub.material) != A.norm(mat):
                continue
            if A.norm(mat) == A.TOOLS_C and "holster" in (sub.name or "").lower():
                _t, _tc, _st = A.components_3d(sub)
                lbl = A.classify_submesh(mat, sub, _tc, _st)
            else:
                lbl = A.classify_submesh(mat, sub)
            sub_cats[sub.name] = set(lbl)
        overlap_other = {}
        for cat, m in masks.items():
            others = [s for s in pl_subs
                      if A.norm(s.material) == A.norm(mat)
                      and cat not in sub_cats.get(s.name, set())]
            cov = A.coverage_of_submeshes(others, width, height) if others else None
            overlap_other[cat] = int((m & cov).sum()) if cov is not None else 0
        sheets[mat] = {
            "atlas": atlas, "rect": list(rect), "size": [width, height],
            "mask_pixels": {k: int(v.sum()) for k, v in masks.items()},
            "overlap_other_submesh": overlap_other,
        }
        # flat island map
        rgb = A.colourise(label_img, id_to_name, info["categories"])
        save_island(rgb, info["categories"],
                    out / ("island_%s.png" % info["short"]))
        # masks
        for cat, m in masks.items():
            Image.fromarray((m.astype(np.uint8) * 255)).save(
                out / "masks" / ("%s_%s.png" % (info["short"], cat)))
        # overlay on the diffuse (decode once, cache it)
        dec_path = out / "decoded" / ("%s.png" % info["short"])
        if dec_path.is_file():
            diffuse = np.asarray(Image.open(dec_path).convert("RGB"))
        elif a.no_decode:
            diffuse = None
        else:
            diffuse = A.load_diffuse(atlas, rect, 0)
            Image.fromarray(diffuse).save(dec_path)
        if diffuse is not None:
            if diffuse.shape[:2] != (height, width):
                diffuse = np.asarray(Image.fromarray(diffuse).resize(
                    (width, height), Image.LANCZOS))
            Image.fromarray(A.overlay(diffuse, label_img, id_to_name)).save(
                out / ("overlay_%s.png" % info["short"]))

    # ---- sharing: same record across meshes/characters ----------------------
    sharing = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        users = A.users_of_material(mat, report)
        sheet = sheets.get(mat)
        other_union = None
        user_rows = []
        W = H = None
        if sheet is not None:
            W, H = sheet["size"]
            other_union = np.zeros((H, W), bool)
            seb_any = np.zeros((H, W), bool)
            for m in mask_cache[mat].values():
                seb_any |= m
        for u in users:
            if u.get("id") == "pl0000" and u.get("mesh") == "pl0000_ng":
                continue
            subs = None
            cov = None
            if W:
                subs = A.load_mesh_for_user(u)
                if subs is None:
                    cov = None
                else:
                    cov = np.zeros((H, W), bool)
                    for sub in subs:
                        if A.norm(sub.material) != A.norm(mat):
                            continue
                        tris = list(sub.triangles())
                        part, _ids = A.rasterise_labels(
                            tris, sub, ["x"] * len(tris), W, H)
                        cov |= part > 0
                    other_union |= cov
            if cov is None:
                ov = None
                ov_any = None
            else:
                ov = {cat: int((cov & m).sum())
                      for cat, m in mask_cache[mat].items()}
                ov_any = int((cov & seb_any).sum())
            user_rows.append({
                "id": u.get("id"), "mesh": u.get("mesh"),
                "display": u.get("display"),
                "packages": sorted(set(u.get("packages", []))),
                "submeshes": [s["name"] for s in u["using_submeshes"]],
                "tris": sum(int(s.get("tris") or 0) for s in u["using_submeshes"]),
                "overlap": ov, "overlap_any": ov_any,
                "loaded": subs is not None,
            })
        sharing[mat] = user_rows
        if other_union is not None and sheet is not None:
            shares = {
                "sebastian_only": int((seb_any & ~other_union).sum()),
                "shared": int((seb_any & other_union).sum()),
                "other_only": int((~seb_any & other_union).sum()),
                "sebastian": int(seb_any.sum()),
                "other": int(other_union.sum()),
            }
            sharing[mat + "__pixels"] = shares
            img = np.zeros((H, W, 3), np.uint8)
            img[seb_any & ~other_union] = (60, 200, 90)
            img[seb_any & other_union] = (245, 170, 40)
            img[~seb_any & other_union] = (70, 130, 230)
            Image.fromarray(img).save(out / (
                "sharing_%s.png" % A.ACCESSORY_MATERIALS[mat]["short"]))

        # categories of the same material that share pixels (clothes: the
        # damage belt lies on the clean clothes sheet)
        cats = list(mask_cache.get(mat, {}))
        intra = {}
        for i, a_ in enumerate(cats):
            for b_ in cats[i + 1:]:
                n = int((mask_cache[mat][a_] & mask_cache[mat][b_]).sum())
                if n:
                    intra[a_ + "+" + b_] = n
        sharing[mat + "__intra"] = intra

    # ---- aliases -------------------------------------------------------------
    aliases = alias_scan(list(A.ACCESSORY_MATERIALS))
    for al in aliases:
        target = next((m for m in A.ACCESSORY_MATERIALS
                       if A.norm(m) == A.norm(al["virtualmaterial"])), None)
        if target:
            materials[target]["aliases"].append(al)

    # ---- page sharing per atlas ---------------------------------------------
    page_share = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        per_atlas = {}
        for atlas, rec in materials[mat]["rects"].items():
            rect = (rec["x"], rec["y"], rec["w"], rec["h"])
            pages = {}
            for mip, px, py in A.pages_for_rect(rect):
                pages.setdefault(mip, set()).add((px, py))
            hits = {}
            for name, orec in vmtr[atlas].items():
                if name == A.norm(mat):
                    continue
                orect = (orec["x"], orec["y"], orec["w"], orec["h"])
                mips = []
                for mip, pset in pages.items():
                    ox0, ox1, oy0, oy1 = A.page_ranges(orect, mip)
                    for py in range(oy0, oy1 + 1):
                        for px in range(ox0, ox1 + 1):
                            if (px, py) in pset:
                                mips.append(mip)
                                break
                        else:
                            continue
                        break
                if mips:
                    hits[name] = {"rect": [orec["x"], orec["y"], orec["w"], orec["h"]],
                                  "mips": sorted(set(mips))}
            # exact/overlapping rectangles
            overlaps = [n for n, o in vmtr[atlas].items()
                        if n != A.norm(mat) and A.rect_overlap(
                            rect, (o["x"], o["y"], o["w"], o["h"]))]
            per_atlas[atlas] = {
                "group": group_of(atlas),
                "pages_per_mip": {str(m): len(p) for m, p in sorted(pages.items())},
                "page_total": sum(len(p) for p in pages.values()),
                "shared_pages": hits,
                "overlapping_rects": overlaps,
                "atlas_bytes": A.atlas_path(atlas).stat().st_size,
            }
        page_share[mat] = per_atlas

    # ---- plain .bimage maps --------------------------------------------------
    plain = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        params = materials[mat]["decl_params"]
        for key, val in params.items():
            if not isinstance(val, str) or not val:
                continue
            name = A.norm(val)
            if name.startswith("_") or name.endswith(("_ng", "_n_ng")):
                pass
            rows = bimages_for(bimages, val)
            if rows:
                hdr = rows[0]["header"]
                plain.setdefault(mat, []).append({
                    "key": key, "name": val,
                    "width": hdr["width"], "height": hdr["height"],
                    "mips": hdr["mip_count"], "codec": hdr["top_codec"],
                    "comp_size": rows[0]["comp_size"],
                    "packages": len(rows),
                    "groups": bimage_group_summary(rows),
                    "payload_sha256": sorted({r["payload_sha256"] for r in rows}),
                })

    # ---- disk estimate -------------------------------------------------------
    # Growth is estimated from the proven builds: the 1920x1920 head rect
    # (343 pages) grew the atlas by 2,380,160 B; the 960x480 rect has 46 pages.
    # The clothes + damage variant C repack is 14,609,728 B and must be
    # included in every common-atlas install.
    GROWTH_1920 = 2380160
    GROWTH_960 = 46 * (2380160 / 343.0)
    CLOTHES_C_DAMAGE_C = 14609728
    disk = {}
    for mat, info in A.ACCESSORY_MATERIALS.items():
        files = []
        for atlas, rec in materials[mat]["rects"].items():
            size = A.atlas_path(atlas).stat().st_size
            if rec["w"] == 1920:
                growth = GROWTH_1920
            elif rec["w"] == 3840:
                growth = CLOTHES_C_DAMAGE_C
            elif rec["w"] == 960:
                growth = GROWTH_960
            else:
                growth = 0
            files.append({"atlas": atlas, "group": group_of(atlas),
                          "bytes": size, "growth": int(growth),
                          "new_bytes": size + int(growth)})
        disk[mat] = {
            "files": files,
            "backup_bytes": sum(f["bytes"] for f in files),
            "new_bytes": sum(f["new_bytes"] for f in files),
            "growth_bytes": sum(f["growth"] for f in files),
        }
    disk["__common_combined"] = {
        "note": "one common repack for clothes + damage C + tools",
        "new_bytes": A.atlas_path("common").stat().st_size +
                     CLOTHES_C_DAMAGE_C + GROWTH_1920,
        "growth_bytes": CLOTHES_C_DAMAGE_C + GROWTH_1920,
    }

    # ---- JSON ---------------------------------------------------------------
    result = {
        "materials": materials,
        "submeshes": submesh_rows,
        "sheets": {k: {"atlas": v["atlas"], "rect": v["rect"],
                       "mask_pixels": v["mask_pixels"],
                       "overlap_other_submesh": v.get("overlap_other_submesh")}
                   for k, v in sheets.items()},
        "sharing": sharing,
        "page_share": page_share,
        "plain_bimages": plain,
        "disk_estimate": disk,
        "other_users": {m: [u["id"] + "/" + u["mesh"] for u in rows]
                        for m, rows in sharing.items()
                        if not m.endswith("__pixels") and not m.endswith("__intra")},
    }
    (out / "accessories.json").write_text(json.dumps(result, indent=1),
                                          encoding="utf-8")
    write_report(out / "accessories.md", result, bimages)
    print("wrote", out / "accessories.md")
    return 0


def write_report(path, d, bimages):
    L = []
    A_ = L.append
    A_("# Sebastian accessory survey (checkpoint 1)")
    A_("")
    A_("Read-only: packages and atlases were opened for reading. No game file "
       "was written.")
    A_("")
    A_("## 1. Submeshes")
    A_("")
    A_("`pl0000_ng` has 31 submeshes / 14 materials; the table lists all 31 so "
       "the non-accessory parts (clothes, skin, head, damage) are explicit.")
    A_("")
    A_("| # | submesh | tris | material | accessory | categories |")
    A_("|---:|---|---:|---|---|---|")
    for s in d["submeshes"]:
        parts = ", ".join(sorted({p["part"] for p in s["parts"]}))
        A_("| %d | `%s` | %d | `%s` | %s | %s |" % (
            s["index"], s["submesh"], s["tris"],
            s["material"].split("/")[-1],
            "**yes**" if s.get("accessory") else "no", parts))
    A_("")
    A_("`pl00_leg_rope_c_ng` is **not** in this table: it belongs to pl0006 "
       "(`m_leg_rope_rp`), not pl0000. The 2026-11-21 inventory listed it as "
       "Sebastian's by mistake.")
    A_("")
    A_("## 2. Materials and storage")
    A_("")
    A_("| material | storage | rect(s) | atlases | plain maps | aliases |")
    A_("|---|---|---|---|---|---|")
    for mat, m in d["materials"].items():
        recs = m["rects"]
        if recs:
            pick = "common" if "common" in recs else sorted(recs)[0]
            r0 = recs[pick]
            rects = "%d,%d %dx%d (`%s`)" % (r0["x"], r0["y"], r0["w"], r0["h"], pick)
            if len(recs) > 1:
                rects += " + %d more (see §3)" % (len(recs) - 1)
        else:
            rects = "-"
        plain = ", ".join("%s=%s" % (p["key"], p["name"].split("/")[-1]) + " (%s)" % p["codec"]
                          for p in d["plain_bimages"].get(mat, [])) or "-"
        al = ", ".join(a["material"].split("/")[-1] for a in m["aliases"]) or "-"
        A_("| `%s` | %s | %s | %s | %s | %s |" % (
            m["short"], "virtual" if recs else "plain", rects,
            ", ".join(sorted(recs)) or "-", plain, al))
    A_("")
    A_("## 3. Rect per atlas")
    A_("")
    for mat, m in d["materials"].items():
        A_("### `%s`" % m["short"])
        A_("")
        A_("| atlas | group | rect | pages (mip 0..6) | total | atlas size |")
        A_("|---|---|---|---|---:|---:|")
        for atlas, ps in d["page_share"].get(mat, {}).items():
            rec = m["rects"][atlas]
            pages = ", ".join("%s:%s" % (k, v) for k, v in ps["pages_per_mip"].items())
            A_("| `%s` | %s | %d,%d %dx%d | %s | %d | %.3f GB |" % (
                atlas, ps["group"], rec["x"], rec["y"], rec["w"], rec["h"],
                pages, ps["page_total"], ps["atlas_bytes"] / 1e9))
        A_("")
    A_("## 4. Sharing")
    A_("")
    for mat, m in d["materials"].items():
        A_("### `%s`" % m["short"])
        A_("")
        rows = d["sharing"].get(mat, [])
        if rows:
            A_("Other meshes that use the same material name (same record). "
               "`overlap` is the share of each Sebastian category covered by "
               "that character's UVs.")
            A_("")
            A_("| character | display | mesh | packages | submeshes | tris | overlap |")
            A_("|---|---|---|---|---|---:|---|")
            cats = d["materials"][mat]["categories"]
            for u in rows:
                ov = u.get("overlap")
                if ov is None:
                    ovtxt = "- (mesh not loaded)"
                else:
                    parts = []
                    for c in cats:
                        n = ov.get(c, 0)
                        tot = d["sheets"].get(mat, {}).get("mask_pixels", {}).get(c, 0)
                        if n and tot:
                            parts.append("%s %.0f%%" % (c, 100.0 * n / tot))
                    ovtxt = ", ".join(parts) or "0"
                A_("| %s | %s | %s | %s | %s | %d | %s |" % (
                    u["id"], u.get("display") or "-", u["mesh"],
                    ", ".join(u["packages"]), ", ".join(u["submeshes"]),
                    u["tris"], ovtxt))
            A_("")
        px = d["sharing"].get(mat + "__pixels")
        if px:
            A_("UV pixels on the sheet: Sebastian %d, other users %d; "
               "shared %d, Sebastian-only %d, other-only %d." % (
                   px["sebastian"], px["other"], px["shared"],
                   px["sebastian_only"], px["other_only"]))
        intra = d["sharing"].get(mat + "__intra") or {}
        if intra:
            A_("")
            A_("Categories of this material that share UV pixels: " +
               ", ".join("%s %d px" % (k, v) for k, v in intra.items()))
        ov_other = d["sheets"].get(mat, {}).get("overlap_other_submesh") or {}
        if any(ov_other.values()):
            A_("")
            A_("Pixels of a category also sampled by a different submesh of "
               "the same material (a mask edit would change both):")
            A_("")
            for cat, n in ov_other.items():
                if n:
                    tot = d["sheets"][mat]["mask_pixels"].get(cat, 0)
                    A_("- %s: %d of %d px (%.1f%%)" % (
                        cat, n, tot, 100.0 * n / tot if tot else 0.0))
        al = m["aliases"]
        if al:
            A_("")
            A_("`virtualmaterial` aliases (a decl that binds the same record):")
            for a in al:
                A_("`%s` in %s -> `%s`" % (
                    a["material"], ", ".join("`%s`" % p for p in a.get("packages") or
                                             [a.get("package")]),
                    a["virtualmaterial"]))
        A_("")
        ps = d["page_share"].get(mat, {})
        shared = {atlas: v for atlas, v in ps.items() if v["shared_pages"]}
        if shared:
            A_("Pages shared with other records (deep mips):")
            A_("")
            for atlas, v in shared.items():
                sample = list(v["shared_pages"].items())[:8]
                A_("- `%s`: %d other records; e.g. %s" % (
                    atlas, len(v["shared_pages"]),
                    "; ".join("%s (mips %s)" % (n.split("/")[-1], mips["mips"])
                              for n, mips in sample)))
        A_("")
    A_("## 5. Plain `.bimage` maps")
    A_("")
    seen = set()
    for mat, rows in d["plain_bimages"].items():
        for p in rows:
            key = (p["key"], p["name"])
            if key in seen:
                continue
            seen.add(key)
            A_("- `%s` (%s): %dx%d, %d mips, %s, comp %d, %d package copies, "
               "payload variants %s; groups %s" % (
                   p["name"], p["key"], p["width"], p["height"], p["mips"],
                   p["codec"], p["comp_size"], p["packages"],
                   ", ".join(s[:8] for s in p["payload_sha256"]),
                   "; ".join("%s=%s" % (g, ",".join(x[:8] for x in v))
                             for g, v in sorted(p["groups"].items()))))
    A_("")
    A_("## 6. Disk and install cost")
    A_("")
    A_("Growth is estimated from the proven builds. The 1920x1920 head rect "
       "(343 pages) grew an atlas by 2,380,160 B; the 960x480 rect has 46 "
       "pages, so about 319 kB per atlas. The clothes + damage variant C repack "
       "is 14,609,728 B and has to be repeated in every common-atlas install.")
    A_("")
    A_("| material | files | backup | estimated growth | new size |")
    A_("|---|---:|---:|---:|---:|")
    for mat, info in d["materials"].items():
        de = d["disk_estimate"][mat]
        A_("| `%s` | %d | %.3f GB | %.2f MB | %.3f GB |" % (
            info["short"], len(de["files"]), de["backup_bytes"] / 1e9,
            de["growth_bytes"] / 1e6, de["new_bytes"] / 1e9))
    comb = d["disk_estimate"]["__common_combined"]
    A_("| clothes + damage C + tools (one common repack) | 1 | 3.548 GB | "
       "%.2f MB | %.3f GB |" % (comb["growth_bytes"] / 1e6,
                                comb["new_bytes"] / 1e9))
    A_("")
    A_("The metal sheet needs all 23 per-chapter atlases. Their art is "
       "pixel-identical across chapters (ch5, ch4, ch10 and ch1 decoded to the "
       "same 960x480 image, max diff 0), so one edited PNG serves every atlas; "
       "only the rect differs. Patching all 23 at once touches 41.2 GB of "
       "atlases. With the current installer's backup + temporary copy the peak "
       "is about 124 GB; a common-only or one-chapter install is 8-11 GB. The "
       "installer should take a chapter list and refuse the all-atlas install "
       "unless asked.")
    A_("")
    A_("`modelviewer*` and `title_dlc3` hold the record but are not needed to "
       "see Sebastian in game.")
    A_("")
    path.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
