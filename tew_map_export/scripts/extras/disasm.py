"""Offline disassembler helper for EvilWithin.exe (image base 0x140000000).

.text is mapped 1:1 (VA - image base == file offset).  For other sections the
PE section table is parsed properly.
"""
import os, sys, struct, capstone

# the retail exe; TEW_EXE, else <game root>\EvilWithin.exe (TEW_GAME_ROOT, default the
# parent of Command_console in the default layout)
EXE = os.environ.get("TEW_EXE") or os.path.join(
    os.environ.get("TEW_GAME_ROOT")
    or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."),
    "EvilWithin.exe")
IB = 0x140000000
_data = open(EXE, "rb").read()

# ---- parse PE sections -------------------------------------------------
_pe = struct.unpack_from("<I", _data, 0x3C)[0]
_nsec = struct.unpack_from("<H", _data, _pe + 6)[0]
_optsz = struct.unpack_from("<H", _data, _pe + 20)[0]
_secs = []
for i in range(_nsec):
    o = _pe + 24 + _optsz + i * 40
    name = _data[o:o + 8].rstrip(b"\0").decode("ascii", "replace")
    vsize, va, rsize, rptr = struct.unpack_from("<IIII", _data, o + 8)
    _secs.append((name, va, vsize, rptr, rsize))


def off(va):
    rva = va - IB
    for name, sva, vsize, rptr, rsize in _secs:
        if sva <= rva < sva + max(vsize, rsize):
            return rptr + (rva - sva)
    raise ValueError("VA 0x%x not in any section" % va)


def read(va, n):
    o = off(va)
    return _data[o:o + n]


def u32(va):
    return struct.unpack_from("<I", read(va, 4))[0]


def u64(va):
    return struct.unpack_from("<Q", read(va, 8))[0]


_md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
_md.detail = True


def dis(va, n=64, count=0):
    code = read(va, n)
    out = []
    for ins in _md.disasm(code, va):
        out.append(ins)
        if count and len(out) >= count:
            break
    return out


def show(va, n=64, count=0):
    for ins in dis(va, n, count):
        print("%016x  %-24s %s %s" % (ins.address,
                                       ins.bytes.hex(), ins.mnemonic, ins.op_str))


if __name__ == "__main__":
    va = int(sys.argv[1], 16)
    n = int(sys.argv[2], 0) if len(sys.argv) > 2 else 96
    c = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0
    show(va, n, c)
