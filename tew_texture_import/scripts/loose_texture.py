#!/usr/bin/env python3
"""Loose-file textures for hair and beard (development route).

Hair is a plain BC3 ``.bimage``, not a virtual texture, so a loose file at the same
path as the packaged one is served instead once ``loose_mode.py enable`` runs at the
main menu.  Hair is proven in game (TEX-T56); the beard uses the same route and is
unproven.  No package is touched, so there is nothing to patch: apply writes one
file, remove deletes it.  Production installs use the package-payload route.

    python scripts\\loose_texture.py apply  --part hair  --png hair.png
    python scripts\\loose_texture.py apply  --part beard --png beard.png
    python scripts\\loose_texture.py apply  --part beard --tint magenta   (no art)
    python scripts\\loose_texture.py status
    python scripts\\loose_texture.py remove --part hair      (or --part all)

The payload is built by ``make_hair_from_image.py`` (keeps the game's header, flow
channel and cut-out alpha, encodes BC3 mips from your PNG); the game's own
``.bimage`` is only read.  ``apply`` needs the game closed; start the game, run
``loose_mode.py enable`` at the main menu, then load a save where the part shows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import shader_route as SR  # noqa: E402

PARTS = {
    "hair": "pl0010_hair_c_ng",
    "beard": "pl0010_beard_c_ng",
}
REL_DIR = Path("base/generated/textures/characters/pl/pl0010/model/texture")
STATE = config.WORK / "loose_texture"


def load():
    p = STATE / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"files": {}}


def save(m):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "manifest.json.tmp"
    tmp.write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, STATE / "manifest.json")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def target(root, part):
    return Path(root) / REL_DIR / (PARTS[part] + ".bimage")


TINTS = {"magenta": (255, 0, 255), "red": (255, 0, 0), "blue": (0, 0, 255),
         "white": (255, 255, 255), "yellow": (255, 255, 0)}


def make_tint_png(spec, path):
    """Flat 2048x2048 test sheet: a colour name or R,G,B."""
    from PIL import Image
    if spec in TINTS:
        rgb = TINTS[spec]
    else:
        try:
            rgb = tuple(int(x) for x in spec.split(","))
            assert len(rgb) == 3 and all(0 <= c <= 255 for c in rgb)
        except Exception:
            SR.fail("--tint: use one of %s or R,G,B" % ", ".join(sorted(TINTS)))
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (2048, 2048), rgb).save(path)
    return path


def cmd_apply(a):
    root = SR.check_root(a.game_root, scratch=False)
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    if a.tint:
        a.png = str(make_tint_png(a.tint, STATE / a.part / "tint.png"))
        print("test sheet: flat %s -> %s" % (a.tint, a.png))
    if not a.png:
        SR.fail("--png or --tint is required")
    m = load()
    if a.part in m["files"]:
        print("replacing the earlier %s file" % a.part)
    out = STATE / a.part
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(REPO / "scripts" / "make_hair_from_image.py"),
           "--image", a.png, "--out", str(out), "--game-root", str(root),
           "--alpha", a.alpha]
    if a.part == "beard":
        cmd.append("--beard")
    if subprocess.run(cmd).returncode != 0:
        SR.fail("make_hair_from_image.py failed")
    built = out / (PARTS[a.part] + "_new.bimage")
    if not built.is_file():
        SR.fail("expected output not found: %s" % built)
    dst = target(root, a.part)
    rec = m["files"].get(a.part)
    if rec is None:
        backup = None
        if dst.exists():
            backup = STATE / (a.part + "_original.bimage")
            shutil.copy2(dst, backup)
            print("backup   : existing %s -> %s" % (dst.name, backup))
        rec = {"path": str(dst), "backup": str(backup) if backup else None}
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built, dst)
    rec["sha256"] = sha(dst)
    m["files"][a.part] = rec
    save(m)
    print("loose    : %s" % dst)
    print("Next: start the game, at the MAIN MENU run  python scripts\\loose_mode.py enable")
    print("      then load a save where the %s is visible." % a.part)
    return 0


def remove_one(m, part):
    rec = m["files"][part]
    p = Path(rec["path"])
    bk = rec.get("backup")
    if bk and Path(bk).is_file():
        shutil.copy2(bk, p)
        print("restored : %s (the file that was there before)" % p)
    elif p.is_file():
        p.unlink()
        print("removed  : %s" % p)
    else:
        print("already gone: %s" % p)
    del m["files"][part]


def cmd_remove(a):
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    m = load()
    parts = list(m["files"]) if a.part == "all" else [a.part]
    for part in parts:
        if part not in m["files"]:
            print("%s: nothing applied" % part)
            continue
        remove_one(m, part)
        save(m)
    return 0


def cmd_status(a):
    m = load()
    if not m["files"]:
        print("no loose hair/beard textures applied")
    for part, rec in m["files"].items():
        p = Path(rec["path"])
        state = "missing" if not p.is_file() else (
            "ok" if sha(p) == rec["sha256"] else "changed since apply")
        print("%-6s %-20s %s" % (part, state, p))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply")
    p.add_argument("--part", choices=sorted(PARTS), required=True)
    p.add_argument("--png")
    p.add_argument("--tint", help="no art needed: flat test sheet (magenta, red, blue, "
                   "white, yellow, or R,G,B). R and B are used; the game's green flow stays")
    p.add_argument("--alpha", choices=["shipped", "new", "binarize"], default="shipped",
                   help="shipped keeps the game's cut-out (default)")
    p.add_argument("--game-root", default=str(config.LIVE_GAME))
    r = sub.add_parser("remove")
    r.add_argument("--part", choices=sorted(PARTS) + ["all"], default="all")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    return {"apply": cmd_apply, "remove": cmd_remove, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
