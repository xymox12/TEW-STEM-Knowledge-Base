#!/usr/bin/env python3
"""Read-only: is the ``_onlyvmtrs`` albedo program used by any material decl?

The clothes shader route repoints one decl at ``lppalbedocharacterwithspec_onlyvmtrs``
and replaces that program's ``_outputseparatespecular`` pixel shader.  That is only
per-clothes if no other decl uses ``_onlyvmtrs``.  Chapter 5 was checked earlier; this
scans every ``*.tangoresource`` under the game's ``base`` folder.

    .venv\\Scripts\\python scripts\\check_onlyvmtrs.py [--game-root <GAME_ROOT>]

Writes nothing to the game.  Exit 0: no decl uses it.  Exit 1: users found (listed).
Exit 2: a package could not be read.
"""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import patch_packages as PP  # noqa: E402

NEEDLE = b"_onlyvmtrs"
DECL_PREFIX = "generated/decls/"


def scan(path):
    """Return (decl_count, [decl names using the needle])."""
    view = PP.PackageView(str(path))
    users, n = [], 0
    try:
        for i in range(len(view.entries)):
            name = view.name_of(i).replace("\\", "/")
            if not (name.lower().startswith(DECL_PREFIX) and name.lower().endswith(".decl")):
                continue
            n += 1
            if NEEDLE in view.read_payload(i):
                users.append(name)
    finally:
        view.close()
    return n, users


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", default=str(config.GAME_ROOT),
                    help="install to scan (default: TEW_GAME_ROOT, the stock copy)")
    args = ap.parse_args(argv)
    base = Path(args.game_root) / "base"
    pkgs = sorted(base.glob("*.tangoresource"))
    if not pkgs:
        print("no packages under %s" % base)
        return 2
    total_users, bad = [], 0
    for p in pkgs:
        try:
            n, users = scan(p)
        except Exception as e:  # report and keep going
            print("%-34s ERROR %s" % (p.name, e))
            bad += 1
            continue
        print("%-34s %6d decls, %d use _onlyvmtrs" % (p.name, n, len(users)))
        total_users += [(p.name, u) for u in users]
    print()
    if total_users:
        print("USED by %d decl(s):" % len(total_users))
        for pkg, u in total_users:
            print("  %s: %s" % (pkg, u))
        return 1
    print("%d package(s) scanned: no decl uses _onlyvmtrs%s"
          % (len(pkgs) - bad, " (but %d unreadable)" % bad if bad else ""))
    return 2 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
