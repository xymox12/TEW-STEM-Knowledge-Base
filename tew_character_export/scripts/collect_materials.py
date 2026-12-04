#!/usr/bin/env python3
"""collect_materials.py -- material table for the meshes being exported.

For every material used by the selected meshes this script records:

  * the material decl (`generated/decls/material/<material>.decl`) and its keys;
  * storage: virtual texture (atlases + rect), `.bimage`, card
    (`transmap`/`texturemap`), alias (`virtualmaterial`) or missing;
  * each texture the decl names and where it lives;
  * alpha mode/cut-off from the decl, and the placeholder cause if the material
    will have no base-colour texture.

Resolution comes from `material_resolver.py` (the cached package scan), so the
Haunted's part materials resolve as well as Sebastian's body materials.  The
material set is exactly the materials of the selected meshes.

Usage:
    python collect_materials.py --character np00xx
    python collect_materials.py --character pl1000 --out materials/pl1000.json
    python collect_materials.py --id pl0000 --id pl0020 --out materials/sebastian.json
"""
import argparse
import json
import os
import sys
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

import character_table  # noqa: E402
import material_resolver  # noqa: E402
import pkgscan  # noqa: E402


def mesh_materials(report_rows, package):
    mats = {}
    for r in report_rows:
        if r.get("package") != package or "error" in r:
            continue
        for s in r["submeshes"]:
            mats.setdefault(s["material"].lower(), s["material"])
    return mats


def selected_materials(a):
    if a.character:
        table = character_table.load()
        entry = character_table.get(table, a.character)
        scan = pkgscan.scan(verbose=False)
        mats = {m: m for m in entry["export_materials"]
                if a.include_damage or "damage" not in m.lower()}
        if getattr(a, "all_materials", False):
            for m in entry.get("materials") or []:
                if a.include_damage or "damage" not in m.lower():
                    mats.setdefault(m.lower(), m)
            for row in entry.get("assemblies", []):
                for mesh in row.get("parts") or []:
                    _owner, rec = character_table._find_mesh(table, mesh)
                    if not rec:
                        continue
                    for sub in rec["submeshes"]:
                        m = sub["material"]
                        if a.include_damage or "damage" not in m.lower():
                            mats.setdefault(m.lower(), m)
        if a.assembly:
            for rid, rec in character_table.assembly_meshes(table, a.character,
                                                            a.assembly):
                for sub in rec["submeshes"]:
                    if not a.include_damage and "damage" in sub["material"].lower():
                        continue
                    mats.setdefault(sub["material"].lower(), sub["material"])
        if a.attachments:
            for att in entry["attachments"]:
                rec = scan["meshes"].get(att["mesh"])
                if rec:
                    for sub in rec["submeshes"]:
                        mats.setdefault(sub["material"].lower(), sub["material"])
        return mats, [a.character]
    report = json.load(open(config.WORK / "mesh" / "report.json", encoding="utf-8"))
    ids = {i.lower() for i in a.id}
    rows = [r for r in report if r.get("id", "").lower() in ids]
    return mesh_materials(rows, a.package), sorted(ids)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None)
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--id", action="append", default=[],
                    help="character id (repeatable; legacy mode)")
    ap.add_argument("--package", default="losing_grip_on_ourselves",
                    help="legacy chapter package that ships the decls/bimages")
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--all-materials", action="store_true",
                    help="also include every own mesh's materials (variants/LODs)")
    ap.add_argument("--include-damage", action="store_true")
    ap.add_argument("--out", default=None, help="write JSON here (under the work folder)")
    a = ap.parse_args(argv)

    mats, ids = selected_materials(a)
    if not mats:
        print("no materials for the selection")
        return 1
    resolver = material_resolver.load()
    result = {"package": a.package, "ids": ids, "materials": {}}
    print("%-36s %-12s %-8s %s" % ("material", "storage", "alpha", "notes"))
    for key, name in sorted(mats.items()):
        entry = resolver.resolve(name)
        decl = resolver.decl(name)
        entry["decl"] = (decl or {}).get("params")
        result["materials"][name] = entry
        st = entry["storage"]
        label = {"virtual_texture": "VT", "bimage": "bimage",
                 "card": "card", "alias": "alias"}.get(st["kind"], "missing")
        note = ("placeholder: " + entry["placeholder"]["cause"]
                if entry["placeholder"].get("is_placeholder")
                else entry["alpha_cause"])
        print("%-36s %-12s %-8s %s" % (entry["short"][:36], label,
                                       entry["alphaMode"], note))

    if a.out:
        # honour an absolute path (a custom --out root); relative paths keep the
        # documented "under the work folder" behaviour
        out = Path(a.out)
        out = out if out.is_absolute() else config.WORK / out
    elif a.character:
        out = config.WORK / a.character.lower() / "materials" / (a.character.lower() + ".json")
    else:
        out = None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)
        print("\nwrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
