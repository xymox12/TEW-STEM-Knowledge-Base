#!/usr/bin/env python3
"""materials_report.py -- per-character material/decl report and manifest block.

Reads the material table `build_texture_jobs.py` wrote for a character
(`<work>/<id>/textures/material_table.json`) and the glTF-ready config from
`prepare_export_textures.py`, then writes:

  * `<work>/<id>/materials_report.md` -- storage, alpha mode/cut-off, which maps
    were exported, the placeholder cause, and the hair/eyelash normal/spec maps
    resolved from the decls;
  * `<work>/<id>/manifest.json` -- id, meshes, sources, assemblies, attachments
    and a `materials` block (the same facts in machine-readable form).

"Placeholder" follows the map manifests: a material with no `baseColorTexture`
in the exported glb.  Causes: decl texture missing, transmap/glass, decal, card,
video, or no decl/texture.  A material with a decodable colour/card texture is
not a placeholder even when it is alpha-blended.

Usage:
    python scripts/materials_report.py --character pl1000
    python scripts/materials_report.py --character np00xx --assembly np00xx__0053_0150_0250
"""
import argparse
import json
import os
import sys
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

import character_table  # noqa: E402


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def material_rows(table, cfg):
    out = []
    for name, rec in sorted(table.items()):
        e = (cfg or {}).get(name) or (cfg or {}).get(name.lower()) or {}
        textured = bool(e.get("base") or e.get("occlusion"))
        ph = rec.get("placeholder") or {}
        cause = ph.get("cause") if not textured else None
        if not textured and not cause:
            cause = "no base texture"
        out.append({
            "material": name,
            "short": rec.get("short") or name.rsplit("/", 1)[-1],
            "storage": (rec.get("storage") or {}).get("kind", "missing")
            if isinstance(rec.get("storage"), dict) else rec.get("storage"),
            "storage_detail": rec.get("storage_detail"),
            "alphaMode": rec.get("alphaMode", "OPAQUE"),
            "alphaCutoff": rec.get("alphaCutoff"),
            "alpha_cause": rec.get("alpha_cause"),
            "has_decl": rec.get("has_decl"),
            "decl_resource": rec.get("decl_resource"),
            "textured": textured,
            "maps": [k for k in ("base", "occlusion", "normal", "roughness",
                                 "specular") if e.get(k)],
            "placeholder": (not textured),
            "placeholder_cause": cause,
            "hair_maps": rec.get("hair_maps") or {},
            "decl": rec.get("decl") or {},
        })
    return out


def markdown(cid, entry, rows, assembly=None):
    counts = Counter(r["placeholder_cause"] for r in rows if r["placeholder"])
    lines = ["# %s -- materials\n" % cid]
    lines.append("Default mesh `%s`; material sources: %s." %
                 (entry["default_mesh"],
                  ", ".join("%s/%s (%s)" % (s["id"], s["mesh"], s["role"])
                            for s in entry["material_sources"])))
    if assembly:
        lines.append("Assembly: `%s`." % assembly)
    lines.append("")
    lines.append("| material | storage | alpha | cut | base | maps | placeholder cause |")
    lines.append("|---|---|---|---:|---|---|---|")
    for r in rows:
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s |" %
                     (r["short"], r["storage"], r["alphaMode"],
                      "" if r["alphaCutoff"] is None else r["alphaCutoff"],
                      "yes" if r["textured"] else "**no**",
                      "+".join(r["maps"]) or "-",
                      r["placeholder_cause"] or ""))
    lines.append("")
    lines.append("Placeholders: %d of %d materials%s." %
                 (sum(counts.values()), len(rows),
                  (" (" + ", ".join("%s %d" % kv for kv in sorted(counts.items()))
                   + ")") if counts else ""))
    hair = [r for r in rows if r["hair_maps"]]
    if hair:
        lines.append("\nHair/eyelash maps resolved from decls:")
        for r in hair:
            bits = ["%s=%s" % (role, m.get("name"))
                    for role, m in sorted(r["hair_maps"].items())]
            lines.append("- `%s`: %s" % (r["short"], ", ".join(bits)))
    lines.append("\nDecl keys (alpha/maps):")
    for r in rows:
        keys = r["decl"].keys() if isinstance(r["decl"], dict) else []
        keep = [k for k in keys if any(t in k.lower() for t in
                                       ("map", "alpha", "clip", "program",
                                        "surfacetype", "virtualmaterial"))]
        lines.append("- `%s`: %s" % (r["short"], ", ".join(sorted(keep)) or "-"))
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", required=True)
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--no-manifest", action="store_true",
                    help="only write materials_report.md (the caller owns manifest.json)")
    a = ap.parse_args(argv)
    cid = a.character.lower()
    root = config.WORK / cid
    table = load_json(root / "textures" / "material_table.json", {})
    if not table:
        raise SystemExit("no material table for %s; run build_texture_jobs.py "
                         "--character %s first" % (cid, cid))
    cfg = load_json(root / "textures" / "export" / "material_config.json", {})
    cfg = (cfg or {}).get("materials", {})
    rows = material_rows(table, cfg)
    doc = character_table.load()
    entry = character_table.get(doc, cid)

    report = markdown(cid, entry, rows, a.assembly)
    out_md = root / "materials_report.md"
    out_md.write_text(report, encoding="utf-8")

    manifest_path = root / "manifest.json"
    counts = Counter(r["placeholder_cause"] for r in rows if r["placeholder"])
    if not a.no_manifest:
        manifest = load_json(manifest_path, {}) or {}
        manifest.update({
            "id": cid,
            "name": entry.get("display_name"),
            "prefix": entry.get("prefix"),
            "family": entry.get("family"),
            "default_mesh": entry.get("default_mesh"),
            "sources": entry.get("default_sources"),
            "material_sources": entry.get("material_sources"),
            "meshes": sorted(entry.get("meshes", {})),
            "assemblies": [{"name": x["name"], "parts": x["parts"],
                            "records": x.get("records"),
                            "chapters": x.get("chapters")}
                           for x in entry.get("assemblies", [])],
            "attachments": entry.get("attachments", []),
            "materials": {
                "count": len(rows),
                "placeholders": sum(counts.values()),
                "placeholder_causes": dict(counts),
                "items": rows,
            },
        })
        manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print("wrote %s%s (%d materials, %d placeholders)"
          % (out_md, "" if a.no_manifest else " and " + str(manifest_path),
             len(rows), sum(counts.values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
