#!/usr/bin/env python3
"""Boots probe, stage 1 (TEX-OI-54, route a): Sebastian's boots in one solid colour.

Chapter 5 only.  Three writes, each backed up first (manifest in TEW_WORK\\boots_probe):

  1. inner_recesses.tangoresource, pl0000_ng.bmd6model: the four boot draws and the
     boot submesh record name pl0000_shoes_c_ng instead of pl0000_tools_c_ng.  Five
     same-length swaps at the offsets in docs/shoes_findings.md s.2.2.  Every old
     string is checked before anything is written.
  2. loose decl generated/.../pl0000_shoes_c_ng.decl: the stock tools decl with
     lppalbedoprogram set to lppalbedocharacterwithspec_onlyvmtrs.  The name is new,
     so the game serves it from the loose folder after loose_mode.
  3. common.tangoresource, lppalbedocharacterwithspec_onlyvmtrs.pd3d: replaced by a
     single-output shader that paints one colour.  No stock draw uses this plain
     program (shoes_findings s.3), so only the boots change.

Commands (repo root, env.ps1 loaded, .venv\\Scripts\\python):

    python scripts\\boots_probe.py check [--colour magenta]    read-only: offsets, fit, compile
    python scripts\\boots_probe.py apply [--colour magenta]    writes the live install (game closed)
    python scripts\\boots_probe.py status
    python scripts\\boots_probe.py uninstall                   writes the live install (game closed)

Colours: magenta (default), red, lime, blue.  After apply: start the game, at the MAIN
MENU run  python scripts\\loose_mode.py enable, then load chapter 5.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import shader_route as SR  # noqa: E402  (package access, compiler, entry patching, manifest)

WORK = config.WORK / "boots_probe"
MODEL_PKG = "inner_recesses.tangoresource"
MODEL = "generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model"
OLD_MAT = b"characters/pl/pl0000/model/texture/pl0000_tools_c_ng"
NEW_MAT = b"characters/pl/pl0000/model/texture/pl0000_shoes_c_ng"
assert len(OLD_MAT) == len(NEW_MAT) == 52
# Uncompressed pl0000_ng.bmd6model: submesh 17 record, then draws 30-33 (shoes_findings s.2.2).
BOOT_OFFSETS = (0x168D28, 0x1B801D, 0x1B8061, 0x1B80A5, 0x1B80E9)
STOCK_DECL = "generated/decls/material/characters/pl/pl0000/model/texture/pl0000_tools_c_ng.decl"
NEW_DECL = "generated/decls/material/characters/pl/pl0000/model/texture/pl0000_shoes_c_ng.decl"
NEW_DECL_LOOSE = Path("base") / NEW_DECL
PLAIN_PROG_ENTRY = "generated/shader_retail/hlsl_pc/lppalbedocharacterwithspec_onlyvmtrs.pd3d"
PROG_LINE = re.compile(rb"(lppalbedoprogram[ \t]+)lppalbedocharacterwithspec(?=\r?\n)")
COLOURS = {
    "magenta": (1.0, 0.0, 1.0),
    "red": (1.0, 0.0, 0.0),
    "lime": (0.0, 1.0, 0.0),
    "blue": (0.0, 0.2, 1.0),
}


# --------------------------------------------------------------------------
# Pure helpers (no game, no Windows)
# --------------------------------------------------------------------------
def shader_source(colour: str) -> bytes:
    r, g, b = COLOURS[colour]
    return ("// Boots probe (TEX-OI-54): one solid colour on the plain _onlyvmtrs program.\n"
            "float4 main() : SV_Target0\n{\n"
            "    return float4(%.1f, %.1f, %.1f, 1.0);\n}\n" % (r, g, b)).encode("ascii")


def boots_model(payload: bytes) -> bytes:
    """Repoint the boot draws and the boot submesh record to the new material name."""
    buf = bytearray(payload)
    for off in BOOT_OFFSETS:
        if bytes(buf[off:off + len(OLD_MAT)]) != OLD_MAT:
            SR.fail("pl0000_ng.bmd6model at 0x%x is not the boots material string; "
                    "the offsets in shoes_findings.md do not match this install (or it is "
                    "already patched). Nothing written." % off)
        buf[off:off + len(OLD_MAT)] = NEW_MAT
    return bytes(buf)


def boots_decl(stock: bytes) -> bytes:
    """Stock tools decl with the plain _onlyvmtrs albedo program.  No sssprogram added."""
    if b"sssprogram" in stock:
        SR.fail("the stock tools decl has an sssprogram; this probe expects the plain program")
    out, n = PROG_LINE.subn(rb"\1lppalbedocharacterwithspec_onlyvmtrs", stock)
    if n != 1:
        SR.fail("expected one 'lppalbedoprogram lppalbedocharacterwithspec' line in the "
                "tools decl, found %d" % n)
    return out


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------
def plan(root: Path, colour: str):
    """Everything apply writes, built from this install.  Nothing is written here."""
    inner = root / "base" / MODEL_PKG
    model = SR.Entry(inner, MODEL)
    stock = SR.Entry(inner, STOCK_DECL)
    jobs = [(model, boots_model(model.payload))]
    names = SR.packages_with(root, PLAIN_PROG_ENTRY)
    if not names:
        SR.fail("%s not found in any package under %s" % (PLAIN_PROG_ENTRY, root))
    dxbc = SR.compile_dxbc(root, shader_source(colour))
    for name in names:
        sh = SR.Entry(root / "base" / name, PLAIN_PROG_ENTRY)
        jobs.append((sh, SR.program_payload(sh.payload, dxbc)))
    return jobs, boots_decl(stock.payload), dxbc


def report_jobs(jobs, decl_text, dxbc):
    allok = True
    for entry, payload in jobs:
        ok, comp = SR.fits_in_place(entry, payload)
        allok = allok and ok
        print("%-22s %-34s %d -> %d bytes, compressed %d (slot %d) %s"
              % (entry.path.name, entry.internal.rsplit("/", 1)[-1], entry.uncomp,
                 len(payload), len(comp), entry.comp, "fits" if ok else "DOES NOT FIT"))
    print("decl (loose)           %-34s %d bytes" % (NEW_DECL.rsplit("/", 1)[-1], len(decl_text)))
    print("shader DXBC            %d bytes" % len(dxbc))
    return allok


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def cmd_check(args):
    root = SR.check_root(args.game_root, scratch=False)
    jobs, decl_text, dxbc = plan(root, args.colour)
    ok = report_jobs(jobs, decl_text, dxbc)
    print("nothing written (colour %s)" % args.colour)
    return 0 if ok else 1


def cmd_apply(args):
    root = SR.check_root(args.game_root, scratch=False)
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    m = SR.load_state(WORK)
    if m["entries"] or m.get("loose"):
        SR.fail("boots probe is already applied; run uninstall first")
    loose = root / NEW_DECL_LOOSE
    if loose.exists():
        SR.fail("%s already exists and was not written by this tool; not overwriting" % loose)
    jobs, decl_text, dxbc = plan(root, args.colour)
    if not report_jobs(jobs, decl_text, dxbc):
        SR.fail("a patch does not fit in place; nothing written")
    m["game_root"] = str(root)
    for entry, payload in jobs:
        rec = SR.patch_entry(entry, payload)
        saved = {k: v for k, v in rec.items() if k != "_new_comp"}
        m["entries"].append(saved)
        SR.save_state(WORK, m)          # backup is on disk before the package is touched
        SR.write_entry(rec, entry.path)
        got = SR.Entry(entry.path, entry.internal).payload
        if SR.sha256_bytes(got) != rec["patched_sha256"]:
            SR.restore_entry(saved, entry.path)
            m["entries"].remove(saved)
            SR.save_state(WORK, m)
            SR.fail("read-back mismatch in %s; entry restored" % entry.path.name)
        print("patched  : %s %s" % (entry.path.name, entry.internal.rsplit("/", 1)[-1]))
    loose.parent.mkdir(parents=True, exist_ok=True)
    loose.write_bytes(decl_text)
    m["loose"] = {"path": str(loose), "sha256": SR.sha256_bytes(decl_text), "colour": args.colour}
    SR.save_state(WORK, m)
    print("loose    : %s" % loose)
    print("Next: start the game, at the MAIN MENU run  python scripts\\loose_mode.py enable")
    print("      then load chapter 5.  Undo with: python scripts\\boots_probe.py uninstall")
    return 0


def cmd_status(args):
    m = SR.load_state(WORK)
    print("game root: %s" % (m["game_root"] or "(none)"))
    if not m["entries"] and not m.get("loose"):
        print("boots probe is not applied")
        return 0
    rc = 0
    for rec in m["entries"]:
        p = Path(m["game_root"]) / "base" / rec["package"]
        try:
            e = SR.Entry(p, rec["internal"])
            txt = "PATCHED" if SR.sha256_bytes(e.payload) == rec["patched_sha256"] else "CHANGED since apply"
        except SystemExit as ex:
            txt, rc = "unreadable: %s" % ex, 1
        print("%-28s %-22s %s" % (rec["package"], txt, rec["internal"].rsplit("/", 1)[-1]))
    if m.get("loose"):
        lp = Path(m["loose"]["path"])
        print("loose decl: %s (%s, colour %s)"
              % (lp, "present" if lp.is_file() else "MISSING", m["loose"].get("colour")))
    return rc


def cmd_uninstall(args):
    m = SR.load_state(WORK)
    if not m["entries"] and not m.get("loose"):
        print("nothing to uninstall")
        return 0
    root = SR.check_root(args.game_root, scratch=False)
    if m["game_root"] and Path(m["game_root"]).resolve() != root:
        SR.fail("manifest belongs to another game root: %s" % m["game_root"])
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    for rec in reversed(m["entries"]):
        p = root / "base" / rec["package"]
        e = SR.Entry(p, rec["internal"])
        if (e.off, e.comp, e.uncomp) != (rec["offset"], rec["patched_comp"], rec["patched_uncomp"]):
            SR.fail("%s: entry is not the one this tool patched; refusing" % rec["package"])
        SR.restore_entry(rec, p)
        back = SR.Entry(p, rec["internal"])
        if SR.sha256_bytes(back.payload) != rec["orig_payload_sha256"] or \
                (back.comp, back.uncomp) != (rec["comp"], rec["uncomp"]):
            SR.fail("%s: restore did not reproduce the original entry" % rec["package"])
        print("restored : %s %s" % (rec["package"], rec["internal"].rsplit("/", 1)[-1]))
    m["entries"] = []
    SR.save_state(WORK, m)
    if m.get("loose"):
        lp = Path(m["loose"]["path"])
        if lp.is_file():
            lp.unlink()
            print("removed  : %s" % lp)
        m["loose"] = None
    SR.save_state(WORK, m)
    print("uninstalled; backups stay in %s" % WORK)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "apply", "status", "uninstall"):
        p = sub.add_parser(name)
        p.add_argument("--game-root", default=str(config.LIVE_GAME),
                       help="install to patch (default: the live install)")
        if name in ("check", "apply"):
            p.add_argument("--colour", default="magenta", choices=sorted(COLOURS))
    args = ap.parse_args(argv)
    return {"check": cmd_check, "apply": cmd_apply, "status": cmd_status,
            "uninstall": cmd_uninstall}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
