#!/usr/bin/env python3
"""Read-only: disassemble shipped render programs with the game's own compiler DLL.

    .venv\\Scripts\\python scripts\\disasm_program.py occluderssssskin occluderfacial ...
        [--stage pd3d] [--game-root <OLD_GAME_ROOT>]

Writes <TEW_WORK>\\survey\\asm\\<program>.<stage>.asm (game-derived, work folder only,
never committed) and prints each program's resource bindings and output signature.
Nothing is written to the game.
"""
import argparse
import ctypes
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import shader_route as SR  # noqa: E402


def disassemble(dll: Path, dxbc: bytes) -> str:
    lib = ctypes.WinDLL(str(dll))
    fn = lib.D3DDisassemble
    fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_char_p,
                   ctypes.POINTER(ctypes.c_void_p)]
    fn.restype = ctypes.c_long
    buf = ctypes.create_string_buffer(dxbc)
    out = ctypes.c_void_p()
    hr = fn(ctypes.cast(buf, ctypes.c_void_p), len(dxbc), 0, None, ctypes.byref(out))
    if hr < 0:
        raise SystemExit("D3DDisassemble failed 0x%08x" % (hr & 0xFFFFFFFF))
    return SR._blob_bytes(out).decode("latin-1")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("programs", nargs="+")
    ap.add_argument("--stage", default="pd3d", choices=["pd3d", "vd3d"])
    ap.add_argument("--game-root", default=str(config.GAME_ROOT))
    a = ap.parse_args(argv)
    root = Path(a.game_root)
    outdir = config.SURVEY / "asm"
    outdir.mkdir(parents=True, exist_ok=True)
    for prog in a.programs:
        internal = "generated/shader_retail/hlsl_pc/%s.%s" % (prog, a.stage)
        pkgs = SR.packages_with(root, internal)
        if not pkgs:
            print("%s: not found" % internal)
            continue
        payload = SR.Entry(root / "base" / pkgs[0], internal).payload
        size = int.from_bytes(payload[4:8], "big")
        asm = disassemble(root / "D3DCompiler_43.dll", payload[8:8 + size])
        path = outdir / ("%s.%s.asm" % (prog, a.stage))
        path.write_text(asm, encoding="latin-1")
        print("== %s (%s, %d bytes DXBC) -> %s" % (prog, pkgs[0], size, path.name))
        sec = False
        for line in asm.splitlines():
            if line.startswith("// Output signature"):
                sec = True
            if sec:
                print(line)
                if line.startswith("ps_") or line.startswith("vs_"):
                    break
        outs = sorted(set(re.findall(r"\bo\d+(?:\.\w+)?", asm)))
        print("   outputs written: " + " ".join(outs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
