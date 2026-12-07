#!/usr/bin/env python3
"""Write data/stock_packages.json from a stock install's base/*.tangoresource.

The table is package name -> {size, sha256}.  It lets the enemy randomiser
tell a stock chapter package from one another mod has patched, so it refuses
to install over a foreign mod or to reuse a non-stock backup.

The hashes are metadata about your own install, not game content; they are
safe to commit.  Regenerate the table for another build:

    python scripts/make_stock_table.py --game-root "<stock install>"

Run it against an unmodified install (the one with EvilWithin.exe).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(os.path.dirname(HERE), "data", "stock_packages.json")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game-root", required=True,
                    help="stock install root (the folder containing EvilWithin.exe)")
    ap.add_argument("--out", default=DEFAULT_OUT,
                    help="output JSON (default: data/stock_packages.json)")
    args = ap.parse_args(argv)

    base = os.path.join(args.game_root, "base")
    if not os.path.isdir(base):
        print("not a game install (no base folder): %s" % args.game_root,
              file=sys.stderr)
        return 1
    names = sorted(n for n in os.listdir(base) if n.endswith(".tangoresource"))
    if not names:
        print("no .tangoresource packages in %s" % base, file=sys.stderr)
        return 1

    table = {}
    for i, name in enumerate(names, 1):
        path = os.path.join(base, name)
        size = os.path.getsize(path)
        digest = sha256_file(path)
        table[name] = {"size": size, "sha256": digest}
        print("[%2d/%d] %-42s %12d  %s" % (i, len(names), name, size, digest))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(table, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, args.out)
    print("wrote %s (%d packages)" % (args.out, len(table)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
