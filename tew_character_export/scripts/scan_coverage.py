#!/usr/bin/env python3
"""scan_coverage.py -- find opaque materials that need the decl's coverage cut-out.

Walks every material in the character table that declares `covermap` as a
virtual texture, decodes slot 0 alpha once per unique atlas rect (shared cache
`<work>/_textures/coverage/`), and reports the materials/ids whose mask has
transparent texels.  These are the "opaque material with a cut-out card"
cases; the pipeline turns them into MASK primitives in
`prepare_export_textures.py`.

Usage:
    python scripts/scan_coverage.py [--mip 1] [--force]
"""
import argparse
import json
import os
import sys
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
config.add_map_scripts_to_path()
import character_table  # noqa: E402
import material_resolver  # noqa: E402
import pkgscan  # noqa: E402
import decode_vt_coverage as C  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mip", type=int, default=1, choices=[0, 1])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    doc = character_table.load(verbose=False)
    resolver = material_resolver.MaterialResolver(pkgscan.scan(verbose=False))
    users = defaultdict(list)
    for cid, entry in doc["characters"].items():
        for name in entry["export_materials"]:
            users[name].append(cid)
    rows, seen = [], {}
    for name in sorted(doc["materials"]):
        resolved = resolver.resolve(name)
        m = {"alphaMode": resolved["alphaMode"]}
        cov = resolved.get("coverage")
        if not cov or (cov.get("storage") or {}).get("kind") != "virtual_texture":
            continue
        st = cov["storage"]
        rect = (st["x"], st["y"], st["w"], st["h"])
        key = (st["atlas"], rect)
        if key in seen:
            stat = dict(seen[key], material=name, users=users.get(name, []))
        else:
            res = C.process(name, cov, a.mip, a.force)
            if not res:
                continue
            _arr, stat = res
            stat["users"] = users.get(name, [])
            seen[key] = stat
            print("%-46s cut %6.2f%%  mean %.3f  %s" %
                  (name.rsplit("/", 1)[-1], stat["cut_frac"] * 100,
                   stat["mean"], st["atlas"]), flush=True)
        rows.append({
            "material": name,
            "users": users.get(name, []),
            "alphaMode": m.get("alphaMode"),
            "cut_frac": stat["cut_frac"],
            "mean": stat["mean"],
            "min": stat["min"], "max": stat["max"],
            "same_as_diffuse": stat["same_as_diffuse"],
            "atlas": st["atlas"], "rect": list(rect),
            "key": stat["key"],
        })
    affected = [r for r in rows if r["alphaMode"] == "OPAQUE" and r["cut_frac"] > 0.0005]
    ids = sorted({cid for r in affected for cid in r["users"]})
    out = {"mip": a.mip, "materials": rows,
           "affected_materials": [r["material"] for r in affected],
           "affected_ids": ids}
    path = config.WORK / "_inventory" / "coverage_scan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    md = ["# Coverage cut-out scan", "",
          "Opaque materials whose `covermap` (VT slot 0 alpha) has transparent",
          "texels.  Decoded at mip %d; cut-off 0.5." % a.mip, "",
          "| material | alpha | cut % | mean | same as diffuse | ids |",
          "|---|---|---:|---:|---|---|"]
    for r in affected:
        md.append("| `%s` | %s | %.2f | %.3f | %s | %s |" %
                  (r["material"].rsplit("/", 1)[-1], r["alphaMode"],
                   r["cut_frac"] * 100, r["mean"],
                   "yes" if r["same_as_diffuse"] else "no",
                   ", ".join(r["users"][:8]) + (" +%d" % (len(r["users"]) - 8)
                                                if len(r["users"]) > 8 else "")))
    md += ["", "%d of %d covermap materials need a cut-out; %d ids." %
           (len(affected), len(rows), len(ids)), ""]
    (config.WORK / "_inventory" / "coverage_scan.md").write_text(
        "\n".join(md), encoding="utf-8")
    print("\n%d materials with a cut-out, %d ids: %s"
          % (len(affected), len(ids), ", ".join(ids[:40])))
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
