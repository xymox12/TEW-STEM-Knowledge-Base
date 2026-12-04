#!/usr/bin/env python3
"""validate_tango_names.py -- self-test for the .tangoresource name pool.

The resource-name pool starts with a u32 BE count and then exactly that many
NUL-terminated names.  Until 2026-11-14 `tango_extract.py` split the pool from
byte 0, so every name was reported 1-2 entries early (the number of NUL bytes
inside the count).  That silently mis-labelled meshes, materials and decls.

This script proves the current reader is aligned.  It scores three independent
name<->payload checks for every package and reports the shift that fits best:

  ext      resource name extension vs payload magic (.bmodel -> LMB,
           .bmd6model -> md6mesh, .dcm -> Havok, .decl -> text, .bimage -> 545c)
  matdecl  material decl: name == generated/decls/material/<diffusemap>.decl
  entdecl  entityDef decl: its renderModelInfo.model stem appears in the name

A correct reader scores best at shift 0.  Exits non-zero if any package's best
shift is not 0 or a check falls below its threshold.

    python validate_tango_names.py [--dir <game>\\base] [--json out.json]
"""
import argparse
import collections
import json
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tango_extract  # noqa: E402

EXT_KIND = {".bmodel": ("LMB",), ".bmd6model": ("md6mesh",), ".dcm": ("havok",),
            ".decl": ("text",), ".bma": ("havok",), ".entitysource": ("table5",),
            ".mapfileinfo": ("table5",), ".proc": ("proc", "LMB"),
            ".areaprobe": ("areaprobe",), ".sbsp": ("sbsp",), ".bgt": ("bgt",),
            ".bsnd": ("bsnf",), ".lipsync": ("lipsync",), ".bmd6anim": ("bmd6anim",),
            ".swf": ("swf",), ".bswf": ("bswf",), ".dmodel": ("dmodel",),
            ".aas_monster48": ("aas",), ".baas_monster48": ("aas",), ".aas": ("aas",)}
KIND_BY_HEAD = {b"\x18LMB": "LMB", b"\x1a6MM": "md6mesh", b"\x00\x00\x00\x05": "table5",
                b"{": "text", b"\x54\x5c": "bimage", b"bsnf": "bsnf",
                b"\x4c\x49\x50\x5a": "lipsync", b"\x17\x36\x41\x4d": "bmd6anim",
                b"mapProcFile": "proc", b"SND\x09": "sbsp", b"LPP\x04": "areaprobe",
                b"2SAA": "aas", b"Light_": "bgt", b"CWS": "swf", b"FWS": "swf",
                b"BSW\x11": "bswf", b"\x08LMD": "dmodel"}
THRESH = {"ext": 0.95, "matdecl": 0.80, "entdecl": 0.10}


def payload_head(pkg, i, n=8):
    a, o, comp, uncomp = pkg.entries[i]
    if comp == uncomp:
        return pkg.data[o:o + n]
    try:
        return zlib.decompressobj(-15).decompress(pkg.data[o:o + comp][:8192], n)
    except zlib.error:
        return b""


def payload(pkg, i):
    return pkg.payload(i)


def head_kind(head):
    for magic, kind in KIND_BY_HEAD.items():
        if head.startswith(magic):
            return kind
    if head[:3] == b"\x00\x00\x00":
        return "havok"
    return "other"


def ext_of(name):
    base = name.rsplit("/", 1)[-1]
    return ("." + base.rsplit(".", 1)[-1].lower()) if "." in base else ""


def best_shift(checks, n_names):
    """checks = [(nameIdx, predicate(name)->bool)]; score each shift."""
    scores = collections.Counter()
    totals = collections.Counter()
    for a, pred in checks:
        for s in range(-4, 5):
            j = a + s
            if not (0 <= j < n_names):
                continue
            totals[s] += 1
            if pred(j):
                scores[s] += 1
    best = max(scores, key=lambda s: (scores[s], -abs(s))) if scores else 0
    return best, scores, totals


def check_package(path):
    pkg = tango_extract.Package(path)
    n = len(pkg.strings)
    res = {"entries": len(pkg.entries), "names": n}

    # 1. extension vs payload magic
    ext_checks = []
    for i, (a, o, comp, uncomp) in enumerate(pkg.entries):
        want = EXT_KIND.get(ext_of(pkg.strings[a]) if a < n else ())
        if not want:
            continue
        got = head_kind(payload_head(pkg, i))
        ext_checks.append((a, lambda j, w=want, g=got: g in w))
    b, scores, totals = best_shift(ext_checks, n)
    res["ext"] = {"best": b, "rate0": round(scores[0] / max(1, totals[0]), 4),
                  "best_rate": round(scores[b] / max(1, totals[b]), 4)}

    # runs of consecutive entries whose name extension and payload disagree
    bad = []
    for i, (a, o, comp, uncomp) in enumerate(pkg.entries):
        want = EXT_KIND.get(ext_of(pkg.strings[a]) if a < n else ())
        if not want:
            continue
        got = head_kind(payload_head(pkg, i))
        if got not in want:
            bad.append((i, pkg.strings[a], "/".join(want), got))
    runs = []
    cur = []
    for item in bad:
        if cur and item[0] == cur[-1][0] + 1:
            cur.append(item)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = [item]
    if len(cur) >= 2:
        runs.append(cur)
    res["runs"] = [{"start": r[0][0], "end": r[-1][0],
                    "names": [x[1] for x in r], "want": [x[2] for x in r],
                    "got": [x[3] for x in r]} for r in runs]
    res["mismatches"] = len(bad)

    # 2. material decl self-reference
    mat_checks = []
    for i, (a, o, comp, uncomp) in enumerate(pkg.entries):
        name = pkg.strings[a] if a < n else ""
        if not name.endswith(".decl") or "/decls/material/" not in name:
            continue
        d = payload(pkg, i)
        if d[:1] != b"{":
            continue
        m = re.search(rb'diffusemap\s+"(models/[^"]+)"', d[:4000])
        if not m:
            continue
        want = ("generated/decls/material/" + m.group(1).decode("latin-1") + ".decl").lower()
        mat_checks.append((a, lambda j, w=want: pkg.strings[j].lower() == w))
    b, scores, totals = best_shift(mat_checks, n)
    res["matdecl"] = {"n": len(mat_checks), "best": b,
                      "rate0": round(scores[0] / max(1, totals[0]), 4),
                      "best_rate": round(scores[b] / max(1, totals[b]), 4)}

    # 3. entityDef decl -> model stem
    ent_checks = []
    for i, (a, o, comp, uncomp) in enumerate(pkg.entries):
        name = pkg.strings[a] if a < n else ""
        if not name.endswith(".decl") or "/decls/entitydef/" not in name:
            continue
        if uncomp > 4000 or uncomp < 200:
            continue
        d = payload(pkg, i)
        if d[:1] != b"{":
            continue
        m = re.search(rb'renderModelInfo\s*=\s*\{\s*model\s*=\s*"([^"]+)"', d)
        if not m:
            continue
        stem = m.group(1).decode("latin-1").replace("\\", "/").rsplit("/", 1)[-1].lower()
        if stem.endswith(".lwo") or stem.endswith(".md6"):
            stem = stem.rsplit(".", 1)[0]
        ent_checks.append((a, lambda j, s=stem: (
            pkg.strings[j].lower().endswith("/" + s + ".decl")
            or pkg.strings[j].lower() == s + ".decl")))
    b, scores, totals = best_shift(ent_checks, n)
    res["entdecl"] = {"n": len(ent_checks), "best": b,
                      "rate0": round(scores[0] / max(1, totals[0]), 4),
                      "best_rate": round(scores[b] / max(1, totals[b]), 4)}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default=os.path.join("base"))
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)

    files = sorted(f for f in os.listdir(a.dir) if f.endswith(".tangoresource"))
    report = {}
    bad = []
    print("%-32s %7s %6s | %-22s | %-22s | %-22s" % (
        "package", "entries", "names", "ext (best/rate@0)", "matdecl", "entdecl"))
    for fn in files:
        try:
            r = check_package(os.path.join(a.dir, fn))
        except Exception as exc:                     # strict pool parse failed
            print("%-32s ERROR %s" % (fn, exc))
            bad.append((fn, "exception", str(exc)))
            continue
        report[fn] = r
        ok = (r["ext"]["best"] == 0 and r["matdecl"]["best"] == 0 and r["entdecl"]["best"] == 0
              and r["ext"]["rate0"] >= THRESH["ext"]
              and (r["matdecl"]["n"] == 0 or r["matdecl"]["rate0"] >= THRESH["matdecl"])
              and (r["entdecl"]["n"] < 10 or r["entdecl"]["rate0"] >= THRESH["entdecl"]))
        if not ok:
            bad.append((fn, r["ext"], r["matdecl"], r["entdecl"]))
        print("%-32s %7d %6d | %+d %.3f/%.3f       | %+d %.3f/%.3f       | %+d %.3f/%.3f   %s" % (
            fn, r["entries"], r["names"],
            r["ext"]["best"], r["ext"]["best_rate"], r["ext"]["rate0"],
            r["matdecl"]["best"], r["matdecl"]["best_rate"], r["matdecl"]["rate0"],
            r["entdecl"]["best"], r["entdecl"]["best_rate"], r["entdecl"]["rate0"],
            "OK" if ok else "FAIL"))
        for run in r["runs"]:
            print("     MISALIGNED RUN entries %d..%d: %s" % (
                run["start"], run["end"], list(zip(run["want"], run["got"]))[:6]))
            for nm in run["names"][:6]:
                print("        ", nm)
        r.pop("runs", None)
    if a.json:
        json.dump(report, open(a.json, "w"), indent=1)
        print("wrote", a.json)
    if bad:
        print("\nFAILED: %d package(s)" % len(bad))
        for b in bad:
            print("  ", b)
        return 1
    print("\nall %d packages pass at shift 0" % len(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
