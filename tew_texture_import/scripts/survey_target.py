#!/usr/bin/env python3
"""Task A: offline survey of Sebastian's head/face textures.

Reads the cached index (``scripts/index_game.py``) and the shipped decls, and
answers, with counts and hashes:

1. which materials of ``pl0000_ng`` / ``pl0010_ng`` cover the head sheet, and
   every texture key each decl references;
2. for each texture: package/entry, internal path, stored size, compression,
   and every header field that can be named -- or, if it is virtual-textured,
   the atlas, rect and page geometry;
3. every other copy of the same texture (other packages, other spellings),
   with a byte-identity verdict on the decoded payload;
4. (A4 is ``scripts/probe_decoder.py``) what the decoder emits;
5. swap-donor candidates with exactly the same width, height, mip count and
   codec as each plain map, prefixed by whether they belong to another face.

Outputs ``<work>/survey/survey.json`` and ``<work>/survey/survey.md``.

Usage:
    python scripts/index_game.py
    python scripts/survey_target.py
"""
import gzip
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

config.add_reference_scripts_to_path()
import md6mesh_parse
from tango_extract import Package

HEAD_MESH = "generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model"
HEADPROP_MESH = "generated/nextgen/characters/pl/pl0010/model/pl0010_ng.bmd6model"
MD6_DECL = "generated/decls/md6def/pl/pl0000.md6.decl"
MD6_PROP_DECL = "generated/decls/md6def/pl/pl0010.md6.decl"

# Materials that touch the head/sheet, in the order the report lists them.
TARGET_MATERIALS = [
    "characters/pl/pl0000/model/texture/pl0000_head_c_ng",
    "characters/pl/pl0010/model/texture/pl0010_face_c_ng",
    "characters/pl/pl0000/model/texture/pl0000_teethtongue_c_ng",
    "characters/pl/pl0000/model/texture/pl00_eye_c_ng",
    "characters/pl/pl0000/model/texture/pl00_eye_cornea_c_ng",
    "characters/pl/pl0000/model/texture/pl0000_eye_occlusion_c_ng",
    "characters/pl/pl0010/model/texture/pl0010_hair_c_ng",
    "characters/pl/pl0010/model/texture/pl0010_beard_c_ng",
    "characters/pl/pl0010/model/texture/pl0010_eyelash_c_ng",
]

TEXTURE_KEYS = (
    "diffusemap", "diffusemap2", "bumpmap", "specularmap", "specularcolormap",
    "powermap", "powermapfullres", "ssssscattermask", "translucencymask",
    "sparebumpmap", "sparespecularmap", "spare1map", "materialmap", "covermap",
    "transmap", "transmissionmap",
)


def load(name, gz=False):
    path = str(config.INDEX / name)
    op = gzip.open if gz else open
    with op(path, "rt", encoding="utf-8") as f:
        return json.load(f)


class PkgCache:
    """A package reader cache that keeps only a couple of packages in memory.

    Each ``.tangoresource`` is up to ~580 MB, so an unbounded dict of all 29
    packages would not fit; two is enough for decl/payload reads in file order.
    """

    def __init__(self, limit=2):
        self.limit = limit
        self.order = []
        self.items = {}

    def get(self, name):
        if name in self.items:
            return self.items[name]
        if len(self.items) >= self.limit:
            old = self.order.pop(0)
            del self.items[old]
        p = Package(str(config.BASE / (name + ".tangoresource")))
        self.items[name] = p
        self.order.append(name)
        return p


def read_resource(names, pkg_cache, resource_name):
    """Return payload bytes for one internal resource name (first copy)."""
    hits = names.get(resource_name) or []
    for pkg, idx, off, comp, uncomp in hits:
        return pkg_cache.get(pkg).payload(idx), pkg, idx
    return None, None, None


def parse_decl(text):
    """Flat key -> value map of an id Tech 5 decl (last value wins, as in the engine)."""
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("//") or s.startswith("{"):
            continue
        m = re.match(r'^([A-Za-z0-9_]+)\s+(.*)$', s)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if v.startswith("{"):
            continue
        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1]
        out[k.lower()] = v.replace("\\", "/")
    return out


def stem(name):
    return os.path.splitext(os.path.basename(name))[0]


def norm(name):
    return name.replace("\\", "/")


def variant_stems(s):
    """The stem itself plus the shipped LOD spellings (none exist for Sebastian)."""
    b = re.sub(r"_ng$", "", s.lower())
    out = {s.lower(), b, b + "_ng"}
    for tok in ("_l", "_m", "_l1", "_l2", "_l3", "_lod", "_h"):
        out.add(b + tok)
    return out


def main():
    config.ensure_work_dirs()
    bimages = load("bimages.json")
    decls = load("decls.json")
    names = load("names.json.gz", gz=True)
    vmtr = load("vmtr.json")
    loose = load("loose.json")

    bimage_by_stem = {}
    for b in bimages:
        bimage_by_stem.setdefault(stem(b["name"]).lower(), []).append(b)
    decl_by_name = {}
    for d in decls:
        decl_by_name.setdefault(d["name"].lower(), []).append(d)
    vmtr_by_name = {}
    for atlas, mats in vmtr.items():
        for name, v in mats.items():
            vmtr_by_name.setdefault(name.lower(), []).append(dict(v, atlas=atlas))

    pkg_cache = PkgCache(2)
    result = {"targets": {}, "materials": [], "copies": {}, "donors": {},
              "loose": loose, "notes": []}

    # ---- meshes and submesh -> material ------------------------------------
    mesh_rows = []
    for path, label in ((HEAD_MESH, "pl0000_ng (body)"), (HEADPROP_MESH, "pl0010_ng (head prop)")):
        data, pkg, idx = read_resource(names, pkg_cache, path)
        if data is None:
            result["notes"].append("mesh not found: %s" % path)
            continue
        p = str(config.WORK / "survey" / (os.path.basename(path) + ".tmp"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        _h, subs = md6mesh_parse.parse(p)
        os.remove(p)
        mesh_rows.append({"label": label, "resource": path, "package": pkg,
                          "submeshes": [{"name": s.name, "material": s.material,
                                         "vertices": len(s.verts),
                                         "triangles": len(s.indices) // 3} for s in subs],
                          "materials": sorted({s.material for s in subs})})
    result["targets"]["meshes"] = mesh_rows
    head_subs = {"m_face", "m_head", "m_head_damage__hd", "m_eye", "m_eyeoc",
                 "m_Cornea", "m_eye_occ", "m_beard", "m_beard1", "m_hair",
                 "m_eyelash_u_r", "m_mouth1", "m_mouth3__mo"}
    head_mats = set()
    for m in mesh_rows:
        for s in m["submeshes"]:
            if s["name"] in head_subs:
                head_mats.add(s["material"])
    result["targets"]["head_submeshes"] = sorted(head_subs)
    result["targets"]["head_materials"] = sorted(head_mats)

    # md6 decls: kits (which submeshes form the head) and material sets
    for md6, label in ((MD6_DECL, "pl0000"), (MD6_PROP_DECL, "pl0010")):
        data, pkg, idx = read_resource(names, pkg_cache, md6)
        if data is None:
            continue
        text = data.decode("latin-1")
        kits = {}
        m = re.search(r"meshKits\s*\{(.*?)\n\t\}", text, re.S)
        if m:
            for km in re.finditer(r'"([^"]+)"\s*=\s*"([^"]*)"', m.group(1)):
                kits[km.group(1)] = km.group(2).split()
        sets = []
        m = re.search(r"materialSets\s*\{(.*?)\n\t\}", text, re.S)
        if m:
            for sm in re.finditer(r'materialSet\s*\{(.*?)\}', m.group(1), re.S):
                sets.append(re.findall(r'"([^"]+)"', sm.group(1)))
        result["targets"].setdefault("md6", {})[label] = {
            "resource": md6, "package": pkg, "mesh_kits": kits, "material_sets": sets}

    # ---- materials --------------------------------------------------------
    for mat in TARGET_MATERIALS:
        decl_name = "generated/decls/material/%s.decl" % mat
        hits = decl_by_name.get(decl_name.lower()) or []
        row = {"material": mat, "decl": decl_name, "copies": len(hits), "textures": []}
        if not hits:
            row["status"] = "decl not found"
            result["materials"].append(row)
            continue
        # Prefer an_emergency_call, else the first copy.
        hits.sort(key=lambda d: (d["package"] != "an_emergency_call", d["package"]))
        d = hits[0]
        row["decl_package"] = d["package"]
        row["decl_entry"] = d["entry"]
        row["decl_file_offset"] = d["file_offset"]
        row["decl_comp_size"] = d["comp_size"]
        row["decl_uncomp_size"] = d["uncomp_size"]
        row["decl_sha256"] = d["payload_sha256"]
        text, _p, _i = read_resource(names, pkg_cache, decl_name)
        kv = parse_decl(text.decode("latin-1"))
        row["decl_keys"] = {k: v for k, v in kv.items() if k in TEXTURE_KEYS or
                            k in ("virtualmaterial", "usevirtualmapping", "virtualmapping",
                                  "virtualtexturefeedbackfloat", "materialid", "materialtype",
                                  "lppalbedoprogram", "sssprogram", "depthfillprogram",
                                  "translucencyprogram")}
        alias = kv.get("virtualmaterial")
        row["alias_of"] = alias

        vt_name = alias if alias else mat
        vt_rows = vmtr_by_name.get(vt_name.lower()) or vmtr_by_name.get(mat.lower()) or []
        row["virtual"] = bool(vt_rows) or kv.get("usevirtualmapping") == "1.000000"
        row["vmtr"] = vt_rows

        for key in TEXTURE_KEYS:
            val = kv.get(key)
            if not val:
                continue
            s = stem(val)
            bmatches = bimage_by_stem.get(s.lower()) or []
            tex = {"key": key, "name": val, "stem": s}
            if bmatches:
                bmatches.sort(key=lambda b: (b["package"] != "an_emergency_call", b["package"]))
                b = bmatches[0]
                h = b["header"]
                tex.update({
                    "storage": "bimage",
                    "package": b["package"], "entry": b["entry"],
                    "resource": b["name"], "file_offset": b["file_offset"],
                    "comp_size": b["comp_size"], "uncomp_size": b["uncomp_size"],
                    "compression": b["compression"], "payload_sha256": b["payload_sha256"],
                    "width": h["width"], "height": h["height"], "mip_count": h["mip_count"],
                    "face_count": h["face_count"], "faces_per_mip": h["faces_per_mip"],
                    "fmt": h["fmt"], "codec": h["top_codec"],
                    "bytes_per_block": h["top_bytes_per_block"],
                    "alpha": h["alpha"].split(" (")[0], "header_words": {
                        "stamp": h["stamp"], "version": h["version"], "magic": h["magic"],
                        "flags_u64": h["flags_u64"], "depth": h["depth"], "b20": h["b20"],
                        "f21": h["f21"], "f25": h["f25"], "f29": h["f29"]},
                    "record_sizes": sorted({r["size"] for r in h["records"]}),
                })
            elif row["virtual"]:
                tex.update({"storage": "virtual", "atlas": (vt_rows[0]["atlas"] if vt_rows else None),
                            "vmtr": (vt_rows[0] if vt_rows else None)})
            else:
                tex.update({"storage": "unresolved"})
            row["textures"].append(tex)
        result["materials"].append(row)
        print("%-62s %-8s %d textures" % (mat, "virtual" if row["virtual"] else "plain",
                                          len(row["textures"])))

    # ---- copies -----------------------------------------------------------
    # Index every entry by the stem of its file name, so a texture can be found
    # under every resource path it ships as.
    by_stem = {}
    for n, rows in names.items():
        by_stem.setdefault(stem(n).lower(), []).append(n)

    wanted = set()
    for row in result["materials"]:
        for t in row["textures"]:
            wanted.add(t["stem"].lower())

    for s in sorted(wanted):
        spellings = set()
        for vs in variant_stems(s):
            for n in by_stem.get(vs, []):
                spellings.add(n)
        variants = []
        for n in sorted(spellings):
            for pkg, idx, off, comp, uncomp in names[n]:
                variants.append({"name": n, "package": pkg, "entry": idx,
                                 "comp_size": comp, "uncomp_size": uncomp})
        rows = [b for b in bimages if stem(b["name"]).lower() in variant_stems(s)]
        hashes = sorted({b["payload_sha256"] for b in rows if b["payload_sha256"]})
        result["copies"][s] = {
            "spellings": sorted(spellings),
            "packages": sorted({v["package"] for v in variants}),
            "count": len(variants),
            "bimage_copies": len(rows),
            "bimage_packages": sorted({b["package"] for b in rows}),
            "distinct_payloads": len(hashes),
            "identical": len(hashes) == 1,
            "payload_sha256": hashes,
            "lod_variants_found": sorted({v for v in variant_stems(s)
                                          if v != s and by_stem.get(v)}),
        }

    # ---- copy detail: does the *content* differ, or only the header? ------
    detail = {}
    for s in sorted(wanted):
        rows = [b for b in bimages if stem(b["name"]).lower() in variant_stems(s)]
        if not rows:
            continue
        detail[s] = {"copies": len(rows), "groups": {}, "stamps": set(),
                     "sizes": {}}
    by_pkg = {}
    # one pass: package -> its rows for every texture
    todo = {}
    for s in detail:
        for b in bimages:
            if stem(b["name"]).lower() in variant_stems(s):
                todo.setdefault(b["package"], []).append((s, b))
    for pkg_name in sorted(todo):
        pkg = Package(str(config.BASE / (pkg_name + ".tangoresource")))
        for s, b in todo[pkg_name]:
            data = pkg.payload(b["entry"])
            h = b["header"]
            rec = b"".join(data[r["off"]:r["off"] + r["size"]] for r in h["records"])
            key = hashlib.sha256(rec).hexdigest()
            detail[s]["groups"].setdefault(key, []).append(b["package"])
            detail[s]["stamps"].add(h["stamp"])
            detail[s]["sizes"].setdefault(
                (h["width"], h["height"], h["mip_count"], h["top_codec"]),
                set()).add(b["package"])
        print("  copy detail: %s (%d rows)" % (pkg_name, len(todo[pkg_name])))
        del pkg
    for s, v in detail.items():
        v["same_pixels"] = len(v["groups"]) == 1
        v["record_groups"] = {k: sorted(x) for k, x in v["groups"].items()}
        v["header_stamps"] = sorted(v["stamps"])
        v["geometry_codecs"] = ["%dx%d/%dmip/%s (%d copies)" %
                                (k[0], k[1], k[2], k[3], len(x))
                                for k, x in v["sizes"].items()]
        for k in ("groups", "stamps", "sizes"):
            v.pop(k)
    result["copy_detail"] = detail

    # decl copies of each target material: text identical?
    decl_detail = {}
    for row in result["materials"]:
        decl_name = row.get("decl")
        if not decl_name:
            continue
        rows = decl_by_name.get(decl_name.lower()) or []
        groups = {}
        for d in rows:
            data, _p, _i = read_resource(names, pkg_cache, d["name"])
            if data is None:
                continue
            groups.setdefault(hashlib.sha256(data).hexdigest(), []).append(d["package"])
        row["decl_copies"] = len(rows)
        row["decl_text_groups"] = len(groups)
        row["decl_text_identical"] = len(groups) == 1
        decl_detail[row["material"]] = {
            "copies": len(rows),
            "text_groups": len(groups),
            "comp_sizes": sorted({d["comp_size"] for d in rows}),
            "uncomp_sizes": sorted({d["uncomp_size"] for d in rows}),
        }
    result["decl_copies"] = decl_detail

    # ---- donors -----------------------------------------------------------
    def suffix_of(s):
        m = re.search(r"_([a-z0-9]+?)(_ng)?$", s.lower())
        return m.group(1) if m else ""

    for row in result["materials"]:
        for t in row["textures"]:
            if t["storage"] != "bimage":
                continue
            key = t["stem"].lower()
            same_suffix = suffix_of(key)
            cands = []
            for b in bimages:
                h = b["header"]
                if h["width"] != t["width"] or h["height"] != t["height"]:
                    continue
                if h["mip_count"] != t["mip_count"] or h["top_codec"] != t["codec"]:
                    continue
                if stem(b["name"]).lower() in variant_stems(key):
                    continue
                nm = stem(b["name"]).lower()
                score = 0
                if suffix_of(nm) == same_suffix:
                    score += 8
                if "head" in nm or "face" in nm:
                    score += 4
                if "/pl" in b["name"]:
                    score += 2
                if b["payload_sha256"] == t["payload_sha256"]:
                    score -= 8            # byte-identical: not a visible donor
                cands.append({"package": b["package"], "resource": b["name"],
                              "entry": b["entry"], "comp_size": b["comp_size"],
                              "uncomp_size": b["uncomp_size"],
                              "sha256": b["payload_sha256"],
                              "identical_to_target": b["payload_sha256"] == t["payload_sha256"],
                              "score": score})
            cands.sort(key=lambda c: (-c["score"], c["resource"]))
            result["donors"][t["stem"]] = {
                "width": t["width"], "height": t["height"], "mips": t["mip_count"],
                "codec": t["codec"], "candidates": cands[:8],
            }

    result["donors"]["_note"] = (
        "A swap donor must match width, height, mip count and codec. The face "
        "diffuse has no entry because it is virtual-textured (no .bimage).")

    with open(str(config.SURVEY / "survey.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    write_markdown(result)
    print("wrote", config.SURVEY / "survey.json")
    return 0


def fmt_bytes(n):
    return "%.2f MB" % (n / 1e6) if n >= 1e6 else "%d B" % n


def write_markdown(r):
    L = []
    A = L.append
    A("# Task A survey (generated)\n")
    A("Generated by `python scripts/survey_target.py`; raw data in `survey.json`.\n")
    A("## Meshes\n")
    for m in r["targets"].get("meshes", []):
        A("- **%s** `%s` (%s, %d submeshes, %d distinct materials)" %
          (m["label"], m["resource"], m["package"], len(m["submeshes"]),
           len(m.get("materials", []))))
        A("  - materials: " + ", ".join("`%s`" % x for x in m.get("materials", [])))
    A("")
    A("Head/face submeshes seen: " + " ".join(r["targets"].get("head_submeshes", [])))
    A("")
    A("Materials covering the head sheet (%d):" % len(r["targets"].get("head_materials", [])))
    for x in r["targets"].get("head_materials", []):
        A("- `%s`" % x)
    A("")
    A("\n## Head kits and material sets\n")
    for k, v in (r["targets"].get("md6") or {}).items():
        A("### %s (`%s` in %s)" % (k, v["resource"], v["package"]))
        for kit, subs in v["mesh_kits"].items():
            A("- kit `%s`: %s" % (kit, " ".join(subs)))
        for s in v["material_sets"]:
            A("- materialSet: %s" % " -> ".join(s))
        A("")
    A("## Materials and textures\n")
    A("| material | storage | texture key | resource | package/entry | stored | raw | image | codec | fmt | alpha |")
    A("|---|---|---|---|---|---:|---:|---|---|---|---|")
    for m in r["materials"]:
        if not m.get("textures"):
            A("| `%s` | %s | | | | | | | | | |" % (m["material"], m.get("status", "?")))
            continue
        for t in m["textures"]:
            if t["storage"] == "bimage":
                A("| `%s` | bimage | %s | `%s` | %s#%d | %s | %s | %dx%d, %d mip | %s | %d | %s |"
                  % (m["material"], t["key"], t["name"], t["package"], t["entry"],
                     fmt_bytes(t["comp_size"]), fmt_bytes(t["uncomp_size"]),
                     t["width"], t["height"], t["mip_count"], t["codec"], t["fmt"], t["alpha"]))
            elif t["storage"] == "virtual":
                v = t.get("vmtr") or {}
                A("| `%s` | virtual | %s | `%s` | %s rect | | | %sx%s | VT | | |"
                  % (m["material"], t["key"], t["name"], v.get("atlas", "?"),
                     v.get("w", "?"), v.get("h", "?")))
            else:
                A("| `%s` | unresolved | %s | `%s` | | | | | | | |"
                  % (m["material"], t["key"], t["name"]))
    A("\n## Copies\n")
    A("| texture | entry copies | packages | .bimage copies | distinct payloads | byte-identical | LOD spellings |")
    A("|---|---:|---:|---:|---:|---|---|")
    for k, v in sorted(r["copies"].items()):
        A("| `%s` | %d | %s | %d | %d | %s | %s |"
          % (k, v["count"], ", ".join(v["packages"]), v["bimage_copies"],
             v["distinct_payloads"], "yes" if v["identical"] else "no",
             ", ".join(v.get("lod_variants_found") or []) or "-"))
    A("\n## Copies: are they byte-identical?\n")
    A("| texture | copies | same texel payload | distinct record groups | header stamps |")
    A("|---|---:|---|---:|---|")
    for k, v in sorted(r.get("copy_detail", {}).items()):
        A("| `%s` | %d | %s | %d | %s |"
          % (k, v["copies"], "yes" if v["same_pixels"] else "no",
             len(v["record_groups"]), ", ".join("0x%08x" % s for s in v["header_stamps"])))
    A("\nDecl copies (one per package that ships the material):\n")
    A("| material | copies | identical text | compressed size range |")
    A("|---|---:|---|---|")
    for k, v in sorted(r.get("decl_copies", {}).items()):
        A("| `%s` | %d | %s | %s..%s |" % (k, v["copies"],
                                           "yes" if v["text_groups"] == 1 else "no",
                                           v["comp_sizes"][0], v["comp_sizes"][-1]))
    A("\n## Loose files shipped by the game\n")
    for f in r.get("loose", []):
        h = f.get("header") or {}
        A("- `%s` (%d B)%s" % (f["path"], f["size_bytes"],
                               (", bimage %dx%d fmt %d, %s" %
                                (h["width"], h["height"], h["fmt"], h["top_codec"]))
                               if h else ""))

    A("\n## Swap donors\n")
    A(r["donors"].get("_note", ""))
    A("")
    for k, v in sorted(r["donors"].items()):
        if k.startswith("_"):
            continue
        A("### `%s` (%dx%d, %d mips, %s)" % (k, v["width"], v["height"], v["mips"], v["codec"]))
        if not v["candidates"]:
            A("- no exact match")
        for c in v["candidates"][:5]:
            A("- `%s` (%s#%d, %s)%s" % (c["resource"], c["package"], c["entry"],
                                        fmt_bytes(c["comp_size"]),
                                        "  [byte-identical]" if c["identical_to_target"] else ""))
        A("")
    with open(str(config.SURVEY / "survey.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
