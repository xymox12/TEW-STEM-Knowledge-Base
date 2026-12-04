#!/usr/bin/env python3
"""Boots, STEM test route (TEX-OI-54, route a): Sebastian's boots from a painted sheet.

Same machinery as the stage-1 probe (boots_probe.py), but the boots show the look's
sheet, lit by the scene, instead of one solid colour:

  1. inner_recesses.tangoresource, pl0000_ng.bmd6model: the four boot draws and the
     boot submesh record name pl0000_shoes_c_ng instead of pl0000_tools_c_ng.
  2. loose decl pl0000_shoes_c_ng.decl: the stock tools decl with the plain
     lppalbedocharacterwithspec_onlyvmtrs program and a transmissionmap line that
     names the sheet.
  3. common.tangoresource, lppalbedocharacterwithspec_onlyvmtrs.pd3d: replaced by
     shaders/boots_lit_single.hlsl (one output, samples the sheet, lit).
  4. loose sheet pl0000_shoes.bimage, built from the look's boots.png (2048).

Belt, holster, buttons, the other characters and the atlas are not touched.

Commands (repo root, env.ps1 loaded):

    python scripts\\boots_route.py apply --png <boots.png>   install; if already installed, only the sheet is replaced
    python scripts\\boots_route.py status
    python scripts\\boots_route.py uninstall

Package bytes and patch_packages.py: both tools can change the same package. Each one
accepts the other's bytes. Boots records the new package hash with patch_packages
(companion_sha256), and patch_packages keeps the pristine backup as the original. The
boots entry is found by name, so an insert elsewhere in the package does not break its
restore. Either uninstall order ends at stock.

Game closed for apply and uninstall. Backups stay in TEW_WORK\\boots_route and
TEW_WORK\\package_backup.
"""
from __future__ import annotations

import argparse
import re
import shutil
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import shader_route as SR  # noqa: E402
import boots_probe as BP  # noqa: E402
import patch_packages as PP  # noqa: E402

WORK = config.WORK / "boots_route"
SHADER_SRC = REPO / "shaders" / "boots_lit_single.hlsl"
SHEET_REF = "characters/pl/pl0000/model/texture/pl0000_shoes"
SHEET_LOOSE = (Path("base") / "generated" / "textures" / "characters" / "pl" / "pl0000"
               / "model" / "texture" / "pl0000_shoes.bimage")
SHEET_SIZE = "2048x2048"
PROG_LINE = re.compile(rb"lppalbedoprogram[^\r\n]*\r?\n")
# Draw-list offsets in the uncompressed pl0000_ng.bmd6model (survey shoes_model_audit.py,
# stock install). Each surface is a submesh record string plus its draw strings. All of
# them name pl0000_tools_c_ng today, so they all move to the new decl and the same sheet.
SURFACES = {
    "boots": (0x168D28, 0x1B801D, 0x1B8061, 0x1B80A5, 0x1B80E9),   # m_boots2__bt, 4 draws
    "holster": (0x132F38, 0x1B7DB3, 0x1B7DF7, 0x1B7E3B),           # m_holster__lt: belt, holster, pouches, straps
    "buttons": (0x15CAC4, 0x1B7EC3),                               # m_botton__nv: vest buttons
}
DEFAULT_SURFACES = "boots,holster,buttons"


def sha(data: bytes) -> str:
    return SR.sha256_bytes(data)


def decl_with_sheet(stock: bytes) -> bytes:
    """Stock tools decl on the plain program (boots_probe.boots_decl), plus the sheet line."""
    text = BP.boots_decl(stock)
    eol = b"\r\n" if b"\r\n" in text else b"\n"
    m = PROG_LINE.search(text)
    if not m:
        SR.fail("no lppalbedoprogram line in the boots decl")
    line = b'transmissionmap "' + SHEET_REF.encode("ascii") + b'"' + eol
    return text[:m.end()] + line + text[m.end():]


def build_sheet(png: Path) -> bytes:
    if not png.is_file():
        SR.fail("no sheet at %s" % png)
    out = WORK / "sheet" / "pl0000_shoes.bimage"
    SR.build_bimage(png, out, SHEET_SIZE)
    return out.read_bytes()


def repoint(payload: bytes, surfaces) -> bytes:
    """Point the chosen surfaces' record and draw strings at the new material name."""
    buf = bytearray(payload)
    for surf in surfaces:
        for off in SURFACES[surf]:
            if bytes(buf[off:off + len(BP.OLD_MAT)]) != BP.OLD_MAT:
                SR.fail("pl0000_ng.bmd6model at 0x%x is not the tools material string "
                        "(%s); the offsets do not match this install, or it is already "
                        "patched. Nothing written." % (off, surf))
            buf[off:off + len(BP.OLD_MAT)] = BP.NEW_MAT
    return bytes(buf)


def parse_surfaces(text: str):
    names = [s.strip() for s in text.split(",") if s.strip()]
    bad = [s for s in names if s not in SURFACES]
    if bad or not names:
        SR.fail("unknown surface(s) %s; choose from %s" % (bad or text, ", ".join(SURFACES)))
    return names


def plan(root: Path, surfaces=("boots",)):
    """Every write for a fresh apply, built from this install.  Nothing is written here."""
    inner = root / "base" / BP.MODEL_PKG
    stock = SR.Entry(inner, BP.STOCK_DECL)
    # Every package carries its own copy of the model (one per chapter or mission), so
    # the draw-list patch goes into each. repoint() checks the expected strings at every
    # offset before anything is written, so a copy that differs stops the apply.
    model_names = SR.packages_with(root, BP.MODEL)
    if not model_names:
        SR.fail("%s not found in any package under %s" % (BP.MODEL, root))
    jobs = []
    for name in model_names:
        model = SR.Entry(root / "base" / name, BP.MODEL)
        jobs.append((model, repoint(model.payload, surfaces)))
    names = SR.packages_with(root, BP.PLAIN_PROG_ENTRY)
    if not names:
        SR.fail("%s not found in any package under %s" % (BP.PLAIN_PROG_ENTRY, root))
    dxbc = SR.compile_dxbc(root, SHADER_SRC.read_bytes())
    for name in names:
        sh = SR.Entry(root / "base" / name, BP.PLAIN_PROG_ENTRY)
        jobs.append((sh, SR.program_payload(sh.payload, dxbc)))
    return jobs, decl_with_sheet(stock.payload), dxbc


def ensure_pristine(root: Path, name: str):
    """Before a package is touched, its patch_packages backup must be the stock file."""
    ref = Path(config.GAME_ROOT) / "base" / name
    live = root / "base" / name
    bk = PP.BACKUP_DIR / name
    if bk.is_file():
        if PP.sha256_file(str(bk)) != PP.sha256_file(str(ref)):
            SR.fail("%s: the backup in %s is not the stock file; refusing to touch the package"
                    % (name, PP.BACKUP_DIR))
        return
    if PP.sha256_file(str(live)) != PP.sha256_file(str(ref)):
        SR.fail("%s differs from stock and has no backup; refusing" % name)
    PP.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(live), str(bk))
    print("backup   : %s" % bk)


def write_sheet(root: Path, sheet: bytes):
    dest = root / SHEET_LOOSE
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(sheet)
    return dest


def cmd_apply(a):
    root = Path(a.game_root).resolve()
    SR.check_root(root, scratch=False)
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    if SR.load_state(BP.WORK)["entries"]:
        SR.fail("the boots probe is applied; undo it first: python scripts\\boots_probe.py uninstall")
    m = SR.load_state(WORK)
    sheet = build_sheet(Path(a.png))
    if m["entries"]:
        # Already installed: the package and shader writes stay; only the sheet changes.
        if m.get("game_root") and Path(m["game_root"]).resolve() != root:
            SR.fail("boots route belongs to another game root: %s" % m["game_root"])
        dest = write_sheet(root, sheet)
        m["sheet"] = {"path": str(dest), "sha256": sha(sheet)}
        SR.save_state(WORK, m)
        print("sheet    : updated %s" % dest)
        print("If the boots look the same, load chapter 5 again.")
        return 0

    loose_decl = root / BP.NEW_DECL_LOOSE
    loose_sheet = root / SHEET_LOOSE
    for p in (() if a.no_loose else (loose_decl, loose_sheet)):
        if p.exists():
            SR.fail("%s already exists and was not written by this tool; not overwriting" % p)
    surfaces = parse_surfaces(a.surfaces)
    jobs, decl_text, dxbc = plan(root, surfaces)
    print("surfaces : %s" % ", ".join(surfaces))
    if not BP.report_jobs(jobs, decl_text, dxbc):
        SR.fail("a patch does not fit in place; nothing written")
    print("sheet (bimage): %d bytes" % len(sheet))
    for name in sorted({e.path.name for e, _ in jobs}):
        ensure_pristine(root, name)

    m["game_root"] = str(root)
    for entry, payload in jobs:
        rec = SR.patch_entry(entry, payload)
        saved = {k: v for k, v in rec.items() if k != "_new_comp"}
        m["entries"].append(saved)
        SR.save_state(WORK, m)          # backup is on disk before the package is touched
        SR.write_entry(rec, entry.path)
        got = SR.Entry(entry.path, entry.internal).payload
        if sha(got) != rec["patched_sha256"]:
            SR.restore_entry(saved, entry.path)
            m["entries"].remove(saved)
            SR.save_state(WORK, m)
            SR.fail("read-back mismatch in %s; entry restored" % entry.path.name)
        PP.record_companion(entry.path.name, PP.sha256_file(str(entry.path)))
        print("patched  : %s %s" % (entry.path.name, entry.internal.rsplit("/", 1)[-1]))

    if a.no_loose:
        # --no-loose: package patches only. The decl and sheet must come from p1.
        SR.save_state(WORK, m)
        print("loose    : none (--no-loose; decl and sheet come from p1)")
        print("Next: copy the test p1, then start the game fresh (no loose_mode) and load chapter 5.")
        return 0
    loose_decl.parent.mkdir(parents=True, exist_ok=True)
    loose_decl.write_bytes(decl_text)
    dest = write_sheet(root, sheet)
    m["loose"] = {"path": str(loose_decl), "sha256": sha(decl_text)}
    m["sheet"] = {"path": str(dest), "sha256": sha(sheet)}
    SR.save_state(WORK, m)
    print("loose    : %s" % loose_decl)
    print("sheet    : %s" % dest)
    print("Next: start the game, at the MAIN MENU run  .\\stem loose_mode")
    print("      then load chapter 5.  Undo with: .\\stem uninstall")
    return 0


def cmd_status(a):
    m = SR.load_state(WORK)
    print("game root: %s" % (m.get("game_root") or "(none)"))
    if not m["entries"]:
        print("boots route is not applied")
        return 0
    rc = 0
    for rec in m["entries"]:
        p = Path(m["game_root"]) / "base" / rec["package"]
        try:
            e = SR.Entry(p, rec["internal"])
            h = sha(e.payload)
            if h == rec["patched_sha256"]:
                txt = "PATCHED"
            elif h == rec["orig_payload_sha256"]:
                txt = "STOCK (restored)"
            else:
                txt, rc = "CHANGED since apply", 1
        except SystemExit as ex:
            txt, rc = "unreadable: %s" % ex, 1
        print("%-28s %-22s %s" % (rec["package"], txt, rec["internal"].rsplit("/", 1)[-1]))
    for key, label in (("loose", "loose decl"), ("sheet", "loose sheet")):
        item = m.get(key)
        if item:
            p = Path(item["path"])
            print("%-12s %s (%s)" % (label + ":", p, "present" if p.is_file() else "MISSING"))
    return rc


def cmd_uninstall(a):
    m = SR.load_state(WORK)
    if not m["entries"] and not m.get("loose") and not m.get("sheet"):
        print("nothing to uninstall")
        return 0
    root = Path(a.game_root).resolve()
    SR.check_root(root, scratch=False)
    if m.get("game_root") and Path(m["game_root"]).resolve() != root:
        SR.fail("boots route belongs to another game root: %s" % m["game_root"])
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    for rec in reversed(m["entries"]):
        p = root / "base" / rec["package"]
        e = SR.Entry(p, rec["internal"])
        h = sha(e.payload)
        if h == rec["orig_payload_sha256"]:
            print("already  : %s %s (stock)" % (rec["package"], rec["internal"].rsplit("/", 1)[-1]))
        elif h == rec["patched_sha256"]:
            # The slot is where the entry is now; the table row needs the current offset
            # and the original comp/uncomp sizes.
            table = struct.pack(">IIII", e.name_idx, e.off, rec["comp"], rec["uncomp"])
            fix = dict(rec, offset=e.off, table_offset=e.table, table_hex=table.hex())
            SR.restore_entry(fix, p)
            back = SR.Entry(p, rec["internal"])
            if sha(back.payload) != rec["orig_payload_sha256"]:
                SR.fail("%s: restore did not reproduce the stock entry" % rec["package"])
            print("restored : %s %s" % (rec["package"], rec["internal"].rsplit("/", 1)[-1]))
        else:
            SR.fail("%s: %s is neither the stock nor the boots payload; refusing"
                    % (rec["package"], rec["internal"]))
        PP.record_companion(rec["package"], PP.sha256_file(str(p)))
    m["entries"] = []
    for key in ("loose", "sheet"):
        item = m.get(key)
        if item:
            lp = Path(item["path"])
            if lp.is_file():
                lp.unlink()
                print("removed  : %s" % lp)
        m[key] = None
    SR.save_state(WORK, m)
    print("boots route uninstalled; backups stay in %s" % WORK)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply")
    p.add_argument("--png", required=True, help="the look's boots.png")
    p.add_argument("--surfaces", default=DEFAULT_SURFACES,
                   help="comma list from: %s (default %s)" % (", ".join(SURFACES), DEFAULT_SURFACES))
    p.add_argument("--game-root", default=str(config.LIVE_GAME))
    p.add_argument("--no-loose", action="store_true",
                   help="patch packages only; no loose decl or sheet (the p1 route)")
    p.set_defaults(func=cmd_apply)
    for name, fn in (("status", cmd_status), ("uninstall", cmd_uninstall)):
        p = sub.add_parser(name)
        p.add_argument("--game-root", default=str(config.LIVE_GAME))
        p.set_defaults(func=fn)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
