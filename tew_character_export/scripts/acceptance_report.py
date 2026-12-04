#!/usr/bin/env python3
"""acceptance_report.py -- one table over the exported character manifests.

Reads `<work>/<id>/manifest.json` and the unrigged/rigged glb headers and writes
a Markdown table plus flags: zero textures, placeholder causes, failed
validation, bind mismatch, empty skins, unusual size or joint count.

Usage:
    python scripts/acceptance_report.py --ids pl0000,pl1000,em8400
    python scripts/acceptance_report.py --all-spawned --out <work>/_inventory/acceptance.md
"""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

MARKERS = ("zero textures", "placeholder", "validate", "bind mismatch",
           "empty skin", "size", "joints")


def glb_header(path: Path) -> dict:
    d = path.read_bytes()
    jl, _jt = struct.unpack_from("<I4s", d, 12)
    j = json.loads(d[20:20 + jl])
    verts = tris = 0
    for mesh in j.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = prim.get("attributes", {}).get("POSITION")
            if pos is not None:
                verts += j["accessors"][pos]["count"]
            idx = prim.get("indices")
            if idx is not None:
                tris += j["accessors"][idx]["count"] // 3
    skins = j.get("skins", [])
    return {
        "bytes": len(d),
        "images": len(j.get("images", [])),
        "materials": len(j.get("materials", [])),
        "meshes": len(j.get("meshes", [])),
        "primitives": sum(len(m.get("primitives", [])) for m in j.get("meshes", [])),
        "vertices": verts,
        "triangles": tris,
        "skins": len(skins),
        "joints": max([len(s.get("joints", [])) for s in skins] or [0]),
        "empty_skins": sum(1 for s in skins if not s.get("joints")),
        "skin_prims": sum(1 for n in j.get("nodes", []) if "skin" in n and "mesh" in n),
    }


def bind_deviation(log: Path):
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"rigged vs unrigged bind pose: .*?max deviation ([-+0-9.eE]+)", text)
    return float(m.group(1)) if m else None


def row_for(root: Path, cid: str) -> dict:
    manifest = root / cid / "manifest.json"
    if not manifest.is_file():
        return {"id": cid, "status": "not exported"}
    m = json.loads(manifest.read_text(encoding="utf-8"))
    glbs = m.get("glbs") or []
    default = next((g for g in glbs if g.get("label") == "default"),
                   glbs[0] if glbs else {})
    u = Path(default["unrigged"]) if default.get("unrigged") else None
    r = Path(default["rigged"]) if default.get("rigged") else None
    uh = glb_header(u) if u and u.is_file() else {}
    rh = glb_header(r) if r and r.is_file() else {}
    mats = m.get("materials") or {}
    causes = mats.get("placeholder_causes") or {}
    warnings = m.get("warnings") or []
    validate_ok = all(not w.startswith("validate") for w in warnings)
    dev = bind_deviation(root / cid / "logs" / "validate.log")
    flags = []
    if uh and uh.get("images", 0) == 0 and m.get("options", {}).get("textures") != "off":
        flags.append("zero textures")
    if causes:
        flags.append("placeholders: " + ", ".join("%s %d" % kv for kv in sorted(causes.items())))
    if not validate_ok:
        flags.append("validate failed")
    if dev is not None and dev > 1e-4:
        flags.append("bind mismatch %.2g" % dev)
    if rh and rh.get("empty_skins"):
        flags.append("empty skin")
    if rh and not (5 <= rh.get("joints", 0) <= 300):
        flags.append("unusual joints %s" % rh.get("joints"))
    size = uh.get("bytes") or 0
    if size and not (0.15e6 <= size <= 40e6):
        flags.append("unusual size %.1f MB" % (size / 1e6))
    return {
        "id": cid,
        "name": m.get("name") or "",
        "class": m.get("entity_class") or m.get("entity_class_reason") or "—",
        "meshes": uh.get("meshes", 0),
        "primitives": uh.get("primitives", 0),
        "joints": rh.get("joints", 0),
        "skins": rh.get("skins", 0),
        "textures": uh.get("images", 0),
        "materials": uh.get("materials", 0),
        "placeholders": mats.get("placeholders", 0),
        "causes": causes,
        "unrigged": u.stat().st_size if u and u.is_file() else 0,
        "rigged": r.stat().st_size if r and r.is_file() else 0,
        "seconds": m.get("export_seconds") or m.get("seconds", 0),
        "validate": "ok" if validate_ok else "FAILED",
        "warnings": len(warnings),
        "flags": flags,
        "status": m.get("status"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", default=None, help="comma separated ids")
    ap.add_argument("--all-spawned", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if a.ids:
        ids = [x.strip().lower() for x in a.ids.split(",") if x.strip()]
    elif a.all_spawned:
        import character_table
        doc = character_table.load(verbose=False)
        ids = [cid for cid, e in doc["characters"].items() if e.get("spawns")]
    else:
        ap.error("give --ids or --all-spawned")
    rows = [row_for(config.WORK, cid) for cid in ids]
    lines = ["# Character acceptance", "",
             "| id | name | class | meshes | joints | skins | textures | "
             "placeholders | glb unrigged | glb rigged | time | validate | warnings | flags |",
             "|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---|---:|---|"]
    for r in rows:
        if r.get("status") == "not exported":
            lines.append("| %s | | | | | | | | | | | | | not exported |" % r["id"])
            continue
        lines.append("| %s | %s | %s | %d | %d | %d | %d | %d%s | %.2f MB | %.2f MB | "
                     "%.1f s | %s | %d | %s |" %
                     (r["id"], r["name"], r["class"], r["meshes"], r["joints"],
                      r["skins"], r["textures"], r["placeholders"],
                      (" (" + ", ".join("%s %d" % kv for kv in sorted(r["causes"].items())) + ")")
                      if r["causes"] else "",
                      r["unrigged"] / 1e6, r["rigged"] / 1e6, r["seconds"],
                      r["validate"], r["warnings"], "; ".join(r["flags"]) or ""))
    flags = [r for r in rows if r.get("flags")]
    lines += ["", "%d id(s), %d with flags." % (len(rows), len(flags))]
    text = "\n".join(lines) + "\n"
    print(text)
    if a.out:
        p = Path(a.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
