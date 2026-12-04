#!/usr/bin/env python3
"""inspect_map_manifest.py -- read the TEW .tangoresource directory manifest.

The package has two structures:

  * the normal entry table (27,530 x 16-byte records
    {nameIdx, offset, compSize, uncompSize}) that tango_extract.py reads;
  * a second 12-byte-record manifest after it ({nameIdx, kind, resourceId}).

Some map resources are named in the string pool but have no entry in either
table.  For `losing_grip_on_ourselves` that includes:

    generated/maps/root/chapter/losing_grip_on_ourselves.entitysource
    maps/root/chapter/losing_grip_on_ourselves.sbsp

This tool reports which map resources are inline and which are manifest-only,
and can extract the inline ones.

Usage:
    python inspect_map_manifest.py --map losing_grip_on_ourselves
    python inspect_map_manifest.py --map losing_grip_on_ourselves --json out.json
    python inspect_map_manifest.py --map remnants --extract dump\\remnants

Requires tango_extract.py.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tango_extract  # noqa: E402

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


def find_package(game: str, map_name: str) -> str:
    p = os.path.join(game, "base", map_name + ".tangoresource")
    if os.path.isfile(p):
        return p
    raise SystemExit("package not found: %s" % p)


def read_manifest(pkg, limit: int | None = None) -> list[dict]:
    """Read the post-entry 12-byte manifest.

    Record: u32 nameIdx (BE), u32 kind (BE), u32 resourceId (BE).

    The region is not uniformly 12-byte records: later sections contain
    different tables, so only records whose nameIdx is inside the string pool
    are retained.  That is enough to identify build-only resources.
    """
    b = pkg.dir
    start = pkg.entry_off + len(pkg.entries) * 16
    out = []
    n = (len(b) - start) // 12
    if limit:
        n = min(n, limit)
    names = pkg.strings
    for i in range(n):
        a, kind, rid = struct.unpack_from(">III", b, start + i * 12)
        if a < len(names):
            out.append({"index": i, "name_index": a, "name": names[a],
                        "kind": kind, "resource_id": rid})
    return out


def inline_by_name(pkg) -> dict[str, dict]:
    out = {}
    for i, (a, off, comp, uncomp) in enumerate(pkg.entries):
        name = pkg.name_of(a).replace("\\", "/")
        out.setdefault(name, {
            "entry": i, "name_index": a, "offset": off,
            "compressed_bytes": comp, "bytes": uncomp,
            "stored": "raw" if comp == uncomp else "deflate",
        })
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", default=DEFAULT_GAME,
                    help="game install root (default: %(default)s)")
    ap.add_argument("--package", default="",
                    help="explicit .tangoresource path")
    ap.add_argument("--map", default="losing_grip_on_ourselves",
                    help="map/package name (default: %(default)s)")
    ap.add_argument("--filter", default="",
                    help="only report names containing this substring")
    ap.add_argument("--json", default="",
                    help="write the full report to this JSON file")
    ap.add_argument("--extract", default="",
                    help="extract inline map resources to this directory")
    ap.add_argument("--all-names", action="store_true",
                    help="also report non-map resources from the manifest")
    args = ap.parse_args(argv)
    if not args.game:
        raise SystemExit("no game install found: pass --game or set TEW_GAME_ROOT")

    pkg_path = args.package or find_package(args.game, args.map)
    pkg = tango_extract.Package(pkg_path)
    print("package: %s" % pkg_path)
    print("entries: %d   strings: %d   dir: 0x%x+0x%x"
          % (len(pkg.entries), len(pkg.strings), pkg.dir_off, len(pkg.dir)))

    inline = inline_by_name(pkg)
    manifest = read_manifest(pkg)
    man_by_name = {m["name"]: m for m in manifest}

    # names that look like this map's resources
    names = [n for n in set(list(inline) + list(man_by_name))
             if args.map.lower() in n.lower()]
    if args.all_names:
        names = sorted(set(list(inline) + list(man_by_name)))
    else:
        names = sorted(names)
    if args.filter:
        names = [n for n in names if args.filter.lower() in n.lower()]

    rows = []
    for name in names:
        e = inline.get(name)
        m = man_by_name.get(name)
        row = {
            "name": name,
            "inline": bool(e),
            "manifest": bool(m),
            "entry": e,
            "manifest_record": m,
        }
        rows.append(row)
        if e:
            state = "inline %9d B  %s" % (e["bytes"], e["stored"])
        elif m:
            state = "manifest-only (kind=%d id=%d)" % (m["kind"], m["resource_id"])
        else:
            state = "name only"
        print("  %-104s %s" % (name, state))

    # manifest-only names are the interesting ones
    missing = [r for r in rows if not r["inline"]]
    print("\nmanifest-only map resources: %d" % len(missing))
    for r in missing:
        m = r["manifest_record"]
        print("  %s  kind=%s id=%s" %
              (r["name"], m["kind"] if m else "-", m["resource_id"] if m else "-"))

    if args.extract:
        os.makedirs(args.extract, exist_ok=True)
        for r in rows:
            e = r["entry"]
            if not e:
                continue
            data = pkg.payload(e["entry"])
            safe = r["name"].replace("/", os.sep).replace("\\", os.sep)
            path = os.path.join(args.extract, safe)
            os.makedirs(os.path.dirname(path) or args.extract, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            print("  extracted %s (%d bytes)" % (path, len(data)))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"package": pkg_path, "rows": rows,
                       "manifest_only": missing}, fh, indent=2)
            fh.write("\n")
        print("wrote %s" % args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
