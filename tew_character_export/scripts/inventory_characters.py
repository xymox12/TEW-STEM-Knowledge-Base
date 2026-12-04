#!/usr/bin/env python3
"""inventory_characters.py -- list character (`characters/...`) assets shipped in the game packages.

Reads (never modifies) the retail packages and the virtual-texture indexes, and
answers two questions:

  * which `.md6mesh` / `.md6` decl / material resources exist for a character ID
    prefix (default: `pl`, the player-character family), and in which package;
  * which materials of that family are virtual textures, in which atlas and at
    which rect.

Usage:
    python inventory_characters.py --packages common,losing_grip --prefix pl
    python inventory_characters.py --all-packages --prefix pl --out inventory.json

The optional `--out` file is written under the work folder (game-derived data,
git-ignored).
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import tango_extract  # noqa: E402

VMTR_LINE = re.compile(
    r'^\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+"([^"]*)"\s*$'
)


def read_vmtr(path):
    """material name -> dict(x, y, w, h, flags), plus file-level version/count."""
    out = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = VMTR_LINE.match(line.rstrip("\r\n"))
            if not m:
                continue
            x, y, w, h = (int(m.group(i)) for i in (1, 2, 3, 4))
            out.setdefault(m.group(8).lower(), {"x": x, "y": y, "w": w, "h": h,
                                                "flags": int(m.group(5))})
    return out


def vmtr_inventory(prefix):
    """{character id: {material: [atlas, ...]}} over every *_vmtr.vmtr."""
    ids = defaultdict(lambda: defaultdict(list))
    for name in sorted(os.listdir(config.VT_DIR)):
        if not name.lower().endswith(".vmtr"):
            continue
        atlas = name[:-5]
        for mat, rect in read_vmtr(os.path.join(config.VT_DIR, name)).items():
            m = re.match(r"characters/%s/(%s\d{3,4})/" % (prefix, prefix), mat)
            if m:
                ids[m.group(1)][mat].append(atlas)
    return ids


def package_names(path):
    pkg = tango_extract.Package(path)
    for i, (name_idx, off, comp, uncomp) in enumerate(pkg.entries):
        yield pkg.name_of(name_idx), comp, uncomp


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packages", default="common,losing_grip_on_ourselves",
                    help="comma separated package base names (without .tangoresource)")
    ap.add_argument("--all-packages", action="store_true",
                    help="every *.tangoresource in base/")
    ap.add_argument("--prefix", default="pl", help="character ID prefix (default pl)")
    ap.add_argument("--out", default=None, help="write JSON here (under the work folder)")
    a = ap.parse_args(argv)

    if a.all_packages:
        pkgs = sorted(p[:-len(".tangoresource")] for p in os.listdir(config.BASE)
                      if p.lower().endswith(".tangoresource"))
    else:
        pkgs = [p.strip() for p in a.packages.split(",") if p.strip()]

    pat = re.compile(r"characters/%s|(^|/)%s\d{3,4}(/|\.|_)" % (a.prefix, a.prefix), re.I)
    result = {"packages": {}, "vmtr": {}}
    for p in pkgs:
        path = config.BASE / (p + ".tangoresource")
        if not path.is_file():
            print("missing package:", path)
            continue
        hits = []
        for nm, comp, uncomp in package_names(path):
            if pat.search(nm):
                hits.append({"name": nm, "comp": comp, "uncomp": uncomp})
        result["packages"][p] = hits
        print("%-32s %5d character resources" % (p, len(hits)))

    vm = vmtr_inventory(a.prefix)
    result["vmtr"] = {k: {m: v for m, v in mats.items()} for k, mats in vm.items()}
    print("\n%-8s %6s %6s  %s" % ("id", "mats", "atlases", "material names"))
    for cid in sorted(vm):
        mats = vm[cid]
        atl = sorted({at for v in mats.values() for at in v})
        print("%-8s %6d %6d  %s" % (cid, len(mats), len(atl),
                                    ", ".join(sorted(m.split("/")[-1] for m in mats))))

    if a.out:
        out = config.WORK / a.out
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)
        print("\nwrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
