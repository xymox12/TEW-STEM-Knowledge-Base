#!/usr/bin/env python3
"""check_scale_lookup.py -- compare the old and new entityDef scale lookup.

Re-runs only the scale lookup (no export) for every placed record of every
chapter in dump/chapters/ and prints, per chapter, how many records change.
"old" = whole-decl case-insensitive regex (matched inertiaScale);
"new" = build_placements.render_scale_from_decl (renderModelInfo block only).

    python check_scale_lookup.py [--game <game root>] [--chapters <dir>]
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_placements as BP   # noqa: E402
import tango_extract            # noqa: E402

OLD = re.compile(r"scale\s*=\s*\{\s*x\s*=\s*([-+0-9.eE]+)\s*;\s*y\s*=\s*"
                 r"([-+0-9.eE]+)\s*;\s*z\s*=\s*([-+0-9.eE]+)", re.I)


def fmt(s):
    return "x".join("%g" % v for v in s) if s else "1"


def main():
    ap = argparse.ArgumentParser()
    root = os.path.abspath(os.path.join(HERE, "..", ".."))
    ap.add_argument("--game", default=os.path.abspath(os.path.join(root, "..")))
    ap.add_argument("--chapters", default=os.path.join(root, "dump", "chapters"))
    a = ap.parse_args()
    tot_old, tot_new = collections.Counter(), collections.Counter()
    changed = collections.Counter()
    for ch in sorted(os.listdir(a.chapters)):
        cd = os.path.join(a.chapters, ch)
        if not os.path.isfile(os.path.join(cd, "placements.json")):
            continue
        man = json.load(open(os.path.join(cd, "manifest.json")))
        pkg = tango_extract.Package(os.path.join(a.game, "base",
                                                 man["chapter"]["package"] + ".tangoresource"))
        by = {}
        for i, (nm, _o, _c, _u) in enumerate(pkg.entries):
            by.setdefault(pkg.name_of(nm).replace("\\", "/").lower(), []).append(i)
        ents = json.load(open(os.path.join(cd, "entities.json")))
        ed = {(e["name"], tuple(round(v, 1) for v in e["origin_render"])): e.get("entity_def")
              for e in ents}
        cache = {}

        def look(d):
            if d not in cache:
                o = n = None
                for i in by.get("generated/decls/entitydef/" + d.replace("\\", "/").lower()
                                + ".decl", []):
                    t = pkg.payload(i).decode("latin-1", "replace")
                    m = OLD.search(t)
                    o = [float(g) for g in m.groups()] if m else None
                    n = BP.render_scale_from_decl(t)
                    break
                cache[d] = (o, n)
            return cache[d]
        c_old, c_new = collections.Counter(), collections.Counter()
        for p in json.load(open(os.path.join(cd, "placements.json")))["placements"]:
            d = ed.get((p["name"], tuple(round(v, 1) for v in p["origin_render"])))
            o, n = look(d) if d else (None, None)
            if fmt(o) != fmt(n if n else [1, 1, 1]) and not (o is None and not n):
                changed[(d, fmt(o), fmt(n))] += 1
            if o and any(abs(v - 1) > 1e-9 for v in o):
                c_old[fmt(o)] += 1
            if n and any(abs(v - 1) > 1e-9 for v in n):
                c_new[fmt(n)] += 1
        tot_old.update(c_old)
        tot_new.update(c_new)
        print("%-28s before %-40s after %s" % (ch, dict(c_old), dict(c_new)))
    print("\nrecords whose scale changes (entity_def, before -> after: records):")
    for (d, o, n), c in sorted(changed.items(), key=lambda kv: -kv[1]):
        print("  %-60s %s -> %s: %d" % (d, o, n, c))
    print("TOTAL before", dict(tot_old))
    print("TOTAL after ", dict(tot_new))


if __name__ == "__main__":
    main()
