#!/usr/bin/env python3
"""Exhaustive RIP-relative reader/writer scan for a few interesting globals.

Answers "is there any other code that can change this value?" with a full
linear disassembly of ``.text`` (capstone, skip-data on).  For every instruction
whose memory operand resolves to one of the watched addresses it records
read/write access, the mnemonic and the raw bytes.

Also scans for the address materialised as a 64-bit immediate or as a 32-bit
RVA, which would be the only way to write through a register.

Watched addresses (VA, image base 0x140000000):

    0x149C9EE40  productionMode (idLib::SetProduction)
    0x1428CD4D8  cached resource_loadLooseFiles
    0x1428CD458  cached resource_dumpfiles
    0x14294D518  cached image_allowreloads
    0x142257368  cached com_productionTestBuild
    0x149C9D468  cached com_production
    0x142258908  cached com_forcePreproduction
    0x148ECE548  cached vt_allowDevelopmentPages
    0x148ECE5E8  cached vt_loadDevlopmentVMTRPages

Usage:
    python scripts/gate_scan.py [--out <file>]
"""
import argparse
import os
import struct
import sys
import time

import capstone
import pefile
from capstone import CS_AC_WRITE, CS_ARCH_X86, CS_MODE_64, Cs
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    import config
    targets = {
        0x149C9EE40: "productionMode",
        0x1428CD4D8: "cached resource_loadLooseFiles",
        0x1428CD458: "cached resource_dumpfiles",
        0x14294D518: "cached image_allowreloads",
        0x142257368: "cached com_productionTestBuild",
        0x149C9D468: "cached com_production",
        0x142258908: "cached com_forcePreproduction",
        0x148ECE548: "cached vt_allowDevelopmentPages",
        0x148ECE5E8: "cached vt_loadDevlopmentVMTRPages",
    }
    pe = pefile.PE(str(config.EXE), fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    data = open(str(config.EXE), "rb").read()
    text = next(s for s in pe.sections if s.Name.startswith(b".text"))
    blob = data[text.PointerToRawData:text.PointerToRawData + text.SizeOfRawData]
    va = base + text.VirtualAddress
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True
    writers = {t: [] for t in targets}
    readers = {t: [] for t in targets}
    n = 0
    t0 = time.time()
    for ins in md.disasm(blob, va):
        n += 1
        if ins.mnemonic.startswith("."):
            continue
        try:
            ops = ins.operands
        except capstone.CsError:
            continue
        for op in ops:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                ea = ins.address + ins.size + op.mem.disp
                for t in targets:
                    if t <= ea < t + 4:
                        rec = "%#x  %-8s %-46s %s" % (ins.address, ins.mnemonic,
                                                      ins.op_str, ins.bytes.hex())
                        (writers if op.access & CS_AC_WRITE else readers)[t].append(rec)
    lines = ["scanned %d instructions in %.1fs" % (n, time.time() - t0),
             "  address materialised as 64-bit immediate or 32-bit RVA:"]
    for t, name in targets.items():
        hits = 0
        for pat in (struct.pack("<Q", t), struct.pack("<I", t - base)):
            i = 0
            while True:
                i = blob.find(pat, i)
                if i < 0:
                    break
                hits += 1
                lines.append("    %-38s %#x  pattern %s" % (name, va + i, pat.hex()))
                i += 1
        lines.append("  %-38s writers %2d  readers %3d" % (name, len(writers[t]), len(readers[t])))
        for r in writers[t]:
            lines.append("    W " + r)
        for r in readers[t][:4]:
            lines.append("    R " + r)
    out = "\n".join(lines)
    print(out)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")
        print("\nwrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
