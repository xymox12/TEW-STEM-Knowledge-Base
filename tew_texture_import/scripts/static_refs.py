#!/usr/bin/env python3
"""Offline xref and function index for EvilWithin.exe (no execution).

REA was the intended tool; this is the documented fallback when the MCP
provider is unavailable.  It uses only ``pefile`` and ``capstone`` (already in
the project venv) and produces a cache under ``<work>/index``:

    funcs.json.gz  every .pdata RUNTIME_FUNCTION range (begin, end, unwind RVA)
    xrefs.json.gz  target VA -> [from VA, kind, instruction] for
                   RIP-relative memory operands, image-range immediates and
                   direct call/jmp targets in every executable section

Usage:
    python scripts/static_refs.py build
    python scripts/static_refs.py string "resource_loadLooseFiles"
    python scripts/static_refs.py xrefs 0x1415a3b60
    python scripts/static_refs.py func 0x140238cd0 [--count 40]
"""
import argparse
import glob
import gzip
import json
import os
import struct
import sys
import time

import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_OP_IMM, X86_REG_RIP

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

IMAGE_BASE = 0x140000000
IMAGE_HI = 0x150000000
XREFS = config.INDEX / "xrefs.json.gz"
FUNCS = config.INDEX / "funcs.json.gz"


def load_pe():
    return pefile.PE(str(config.EXE), fast_load=True)


def sections(pe):
    out = []
    for s in pe.sections:
        out.append({
            "name": s.Name.rstrip(b"\0").decode("latin-1"),
            "va": IMAGE_BASE + s.VirtualAddress,
            "vsize": s.Misc_VirtualSize,
            "raw": s.PointerToRawData,
            "rsize": s.SizeOfRawData,
            "exec": bool(s.Characteristics & 0x20000000),
        })
    return out


def va_to_off(secs, va):
    for s in secs:
        if s["va"] <= va < s["va"] + max(s["vsize"], s["rsize"]):
            return s["raw"] + (va - s["va"])
    return None


def read_va(data, secs, va, n):
    o = va_to_off(secs, va)
    return data[o:o + n] if o is not None else b""


def parse_pdata(data, pe, secs):
    """Return [(begin, end, unwind)] sorted by begin from the .pdata table."""
    d = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXCEPTION"]]
    rva, size = d.VirtualAddress, d.Size
    if not rva or not size:
        return []
    off = None
    for s in secs:
        if s["va"] <= IMAGE_BASE + rva < s["va"] + max(s["vsize"], s["rsize"]):
            off = s["raw"] + (IMAGE_BASE + rva - s["va"])
            break
    if off is None:
        return []
    rows = []
    for i in range(size // 12):
        b, e, u = struct.unpack_from("<III", data, off + i * 12)
        rows.append((IMAGE_BASE + b, IMAGE_BASE + e, IMAGE_BASE + u))
    rows.sort()
    return rows


def build(args):
    t0 = time.time()
    pe = load_pe()
    secs = sections(pe)
    data = open(str(config.EXE), "rb").read()
    funcs = parse_pdata(data, pe, secs)
    with gzip.open(str(FUNCS), "wt", encoding="utf-8") as f:
        json.dump([[b, e, u] for b, e, u in funcs], f, separators=(",", ":"))
    print("functions: %d  (%.1fs)" % (len(funcs), time.time() - t0))

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True
    refs = {}
    ncode = 0
    ninst = 0
    exec_ranges = [(s["va"], s["va"] + max(s["vsize"], s["rsize"]))
                   for s in secs if s["exec"]]

    def in_code(va):
        for lo, hi in exec_ranges:
            if lo <= va < hi:
                return True
        return False

    for s in secs:
        if not s["exec"]:
            continue
        code = data[s["raw"]:s["raw"] + s["rsize"]]
        base = s["va"]
        for ins in md.disasm(code, base):
            ninst += 1
            text = "%s %s" % (ins.mnemonic, ins.op_str)
            for op in ins.operands:
                target = None
                kind = None
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    target = ins.address + ins.size + op.mem.disp
                    kind = "rip"
                elif op.type == X86_OP_IMM and IMAGE_BASE <= op.imm < IMAGE_HI:
                    target = op.imm
                    kind = "imm"
                if target is None:
                    continue
                if kind == "imm" and in_code(target):
                    ncode += 1          # call/jmp to code: .pdata already lists functions
                    continue
                key = "%x" % target
                refs.setdefault(key, []).append([ins.address, kind, text])
        print("  %-8s %8d instructions  %8d data refs  %.1fs"
              % (s["name"], ninst, len(refs), time.time() - t0))
    with gzip.open(str(XREFS), "wt", encoding="utf-8") as f:
        json.dump(refs, f, separators=(",", ":"))
    print("xrefs: %d data targets from %d instructions (%d code calls skipped)  total %.1fs"
          % (len(refs), ninst, ncode, time.time() - t0))
    return 0


def load_funcs():
    with gzip.open(str(FUNCS), "rt", encoding="utf-8") as f:
        return json.load(f)


def load_xrefs():
    with gzip.open(str(XREFS), "rt", encoding="utf-8") as f:
        return json.load(f)


def find_string(needle, wide=False):
    data = open(str(config.EXE), "rb").read()
    pe = load_pe()
    secs = sections(pe)
    pat = needle.encode("utf-16-le") if wide else needle.encode("latin-1")
    out = []
    for s in secs:
        if s["name"] not in (".rdata", ".data", ".text"):
            continue
        blob = data[s["raw"]:s["raw"] + s["rsize"]]
        i = 0
        while True:
            i = blob.find(pat, i)
            if i < 0:
                break
            out.append(s["va"] + i)
            i += 1
    return out


def cmd_string(args):
    refs = load_xrefs()
    for va in find_string(args.text, args.wide):
        o = va_to_off(sections(load_pe()), va)
        nul = open(str(config.EXE), "rb").read()[o:o + 200].split(b"\0")[0]
        print("string %#x  %r" % (va, nul[:120]))
        for row in refs.get("%x" % va, []):
            print("   from %#x  %s" % (row[0], row[2]))
    return 0


def cmd_xrefs(args):
    refs = load_xrefs()
    for va in args.target:
        print("target %#x:" % va)
        for row in refs.get("%x" % va, []):
            print("   from %#x  %s" % (row[0], row[2]))
    return 0


def func_at(funcs, va):
    lo, hi = 0, len(funcs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        b, e, u = funcs[mid]
        if va < b:
            hi = mid - 1
        elif va >= e:
            lo = mid + 1
        else:
            return b, e, u
    return None


def cmd_func(args):
    pe = load_pe()
    secs = sections(pe)
    data = open(str(config.EXE), "rb").read()
    funcs = load_funcs()
    for va in args.target:
        r = func_at(funcs, va)
        print("address %#x -> function %s" % (va, ("%#x..%#x" % (r[0], r[1])) if r else "unknown"))
        start, end = (r[0], r[1]) if r else (va, va + 0x100)
        code = read_va(data, secs, start, end - start)
        md = Cs(CS_ARCH_X86, CS_MODE_64)
        for i, ins in enumerate(md.disasm(code, start)):
            if i >= args.count:
                print("   ...")
                break
            print("%016x  %-20s %s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    p = sub.add_parser("string")
    p.add_argument("text")
    p.add_argument("--wide", action="store_true")
    p = sub.add_parser("xrefs")
    p.add_argument("target", nargs="+", type=lambda x: int(x, 0))
    p = sub.add_parser("func")
    p.add_argument("target", nargs="+", type=lambda x: int(x, 0))
    p.add_argument("--count", type=int, default=60)
    a = ap.parse_args(argv)
    config.ensure_work_dirs()
    return {"build": build, "string": cmd_string, "xrefs": cmd_xrefs,
            "func": cmd_func}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
