#!/usr/bin/env python3
"""Build the cached indexes the survey and later stages read.

One pass over ``base/*.tangoresource`` (payloads are decompressed in memory;
nothing is written next to the game) plus the ``.vmtr`` text files and the
loose files the game ships under ``base/generated``.

Outputs (all under ``<work>/index``, git-ignored):

    packages.json   one row per package (size, entries, directory offsets)
    names.json.gz   every resource name -> [package, entry, offset, comp, uncomp]
    bimages.json    every .bimage entry with its header, codec and payload sha256
    decls.json      every .decl entry (material, md6def, entitydef, ...)
    vmtr.json       atlas -> resource name -> rect/flags/hash
    loose.json      loose files under base/generated, with payload sha256

Usage:
    python scripts/index_game.py [--no-hash] [--packages a,b] [--force]

``--force`` rebuilds everything.  Without it each index is rebuilt only when
its input package list/size changes.
"""
import argparse
import glob
import gzip
import hashlib
import json
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

config.add_reference_scripts_to_path()
import bimage_header
from tango_extract import Package

# Resource kinds we care about; everything else is only named in names.json.gz.
BIMAGE_EXT = ".bimage"
DECL_EXT = ".decl"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _write(path, obj, indent=None):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=indent, sort_keys=bool(indent))
    os.replace(tmp, path)


def _write_gz(path, obj):
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(obj, f, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, path)


def parse_vmtr(path):
    """Parse one ``.vmtr`` text file.  Returns {name: {x,y,w,h,flags,hash}}."""
    out = {}
    with open(path, encoding="latin-1") as f:
        lines = f.read().splitlines()
    for line in lines:
        s = line.strip()
        if not s or s.startswith("//") or s[0] not in "-0123456789":
            continue
        m = re.match(r'^(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+"(.*)"\s*$', s)
        if not m:
            continue
        x, y, w, h, flags, _ts, hsh, name = m.groups()
        out[name] = {"x": int(x), "y": int(y), "w": int(w), "h": int(h),
                     "flags": int(flags), "hash": int(hsh)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-hash", action="store_true",
                    help="skip payload sha256 (faster; copies cannot be compared)")
    ap.add_argument("--packages", default=None,
                    help="comma-separated package stems to scan (default: all)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)

    config.ensure_work_dirs()
    pkgs = sorted(glob.glob(str(config.BASE / "*.tangoresource")))
    if a.packages:
        want = {p.strip().lower() for p in a.packages.split(",") if p.strip()}
        pkgs = [p for p in pkgs if os.path.basename(p)[:-len(".tangoresource")].lower() in want]

    signature = [{"path": os.path.relpath(p, str(config.GAME_ROOT)),
                  "size": os.path.getsize(p)} for p in pkgs]
    sig_path = str(config.INDEX / "signature.json")
    old_sig = None
    if os.path.exists(sig_path):
        try:
            old_sig = json.load(open(sig_path, encoding="utf-8"))
        except Exception:
            old_sig = None
    if old_sig == signature and not a.force:
        have = all(os.path.exists(str(config.INDEX / n)) for n in
                   ("packages.json", "names.json.gz", "bimages.json", "decls.json"))
        if have:
            print("index is up to date (%d packages); use --force to rebuild" % len(pkgs))
            return 0

    t0 = time.time()
    packages, bimages, decls = [], [], []
    names = {}
    for pi, path in enumerate(pkgs):
        stem = os.path.basename(path)[:-len(".tangoresource")]
        t = time.time()
        pkg = Package(path)
        packages.append({"package": stem, "path": os.path.relpath(path, str(config.GAME_ROOT)),
                         "size_bytes": len(pkg.data), "names": pkg.name_count,
                         "entries": len(pkg.entries), "dir_off": pkg.dir_off,
                         "dir_size": pkg.dir_size})
        nb = nc = 0
        for i, (name_idx, off, comp, uncomp) in enumerate(pkg.entries):
            name = pkg.name_of(name_idx)
            names.setdefault(name, []).append([stem, i, off, comp, uncomp])
            low = name.lower()
            if low.endswith(BIMAGE_EXT):
                data = pkg.payload(i)
                h = bimage_header.parse_bytes(data)
                rec = {"package": stem, "entry": i, "name": name,
                       "file_offset": off, "comp_size": comp, "uncomp_size": uncomp,
                       "compression": "stored" if comp == uncomp else "deflate",
                       "payload_sha256": None if a.no_hash else _sha(data),
                       "header": h}
                bimages.append(rec)
                nb += 1
            elif low.endswith(DECL_EXT):
                data = pkg.payload(i)
                decls.append({"package": stem, "entry": i, "name": name,
                              "file_offset": off, "comp_size": comp,
                              "uncomp_size": uncomp, "payload_sha256": _sha(data)})
                nc += 1
        print("[%2d/%2d] %-34s %6d entries  %4d bimage  %4d decl  %5.1fs"
              % (pi + 1, len(pkgs), stem, len(pkg.entries), nb, nc, time.time() - t))
        del pkg

    vmtr = {}
    for path in sorted(glob.glob(str(config.VT_DIR / "*.vmtr"))):
        atlas = os.path.basename(path)[:-len("_vmtr.vmtr")]
        vmtr[atlas] = parse_vmtr(path)

    loose = []
    for path in sorted(glob.glob(str(config.BASE / "generated" / "**" / "*"), recursive=True)):
        if not os.path.isfile(path):
            continue
        data = open(path, "rb").read()
        row = {"path": os.path.relpath(path, str(config.GAME_ROOT)),
               "size_bytes": len(data), "sha256": _sha(data)}
        if path.lower().endswith(BIMAGE_EXT):
            row["header"] = bimage_header.parse_bytes(data)
        loose.append(row)

    _write(str(config.INDEX / "packages.json"), packages)
    _write_gz(str(config.INDEX / "names.json.gz"), names)
    _write(str(config.INDEX / "bimages.json"), bimages)
    _write(str(config.INDEX / "decls.json"), decls)
    _write(str(config.INDEX / "vmtr.json"), vmtr)
    _write(str(config.INDEX / "loose.json"), loose)
    _write(str(config.INDEX / "signature.json"), signature)

    print("packages %d  names %d  bimage %d  decl %d  vmtr atlases %d  loose %d  (%.1fs)"
          % (len(packages), len(names), len(bimages), len(decls), len(vmtr),
             len(loose), time.time() - t0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
