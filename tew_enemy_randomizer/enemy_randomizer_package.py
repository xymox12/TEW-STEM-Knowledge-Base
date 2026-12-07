#!/usr/bin/env python3
"""Build/install/restore a chapter package with a replacement .entitysource.

PROTOTYPE for the Epic Games Store build only.  Keep your own backup of the
live chapter package before installing; the automatic .bak_enemy_randomizer is
a convenience, not a substitute.  Close the game before installing/restoring.

The replacement payload is produced by randomize_enemies.py.  This tool uses
the proven texture-import package writer (`patch_packages.build_replaced_bytes`)
so the entry table and any later payload offsets stay consistent, including
when the new deflate stream is larger than the old slot.

Usage:
    python enemy_randomizer_package.py build   --chapter <chapter> \
        --payload <new>.entitysource --out <new>.tangoresource
    python enemy_randomizer_package.py install --chapter <chapter> --new <new package>
    python enemy_randomizer_package.py restore --chapter <chapter>
    python enemy_randomizer_package.py status  --chapter <chapter>

`build` finds the entity-table entry by content and uses that entry's real
name; `--entry` overrides it.  The default build mode inserts the new deflate
stream and shifts the later payloads (`--in-place` / `--pad` are experiments).

`install` makes a one-time backup `<pkg>.bak_enemy_randomizer` and refuses to
overwrite an existing backup.  It refuses a live package that is not stock
(another mod installed?) unless `--force-nonstock` is given.  Every successful
install writes `<pkg>.enemy_randomizer.json` (sha256, size, source, date).
With a backup present, `install` and `restore` also refuse a live package that
is neither stock nor the package recorded in that sidecar, unless
`--force-nonstock`.  `restore` copies the backup back and keeps the sidecar.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import randomizer_config as config  # noqa: E402

TEXTURE_SCRIPTS = []
if config.TEXTURE_IMPORT_SCRIPTS:
    TEXTURE_SCRIPTS.append(config.TEXTURE_IMPORT_SCRIPTS)
TEXTURE_SCRIPTS.append(os.path.join(os.path.dirname(HERE),
                                    "tew_texture_import", "scripts"))
for path in TEXTURE_SCRIPTS:
    if os.path.isdir(path):
        sys.path.insert(0, path)
        break
else:
    raise SystemExit(
        "Cannot find patch_packages.py. Set TEXTURE_IMPORT_SCRIPTS in %s."
        % os.path.join(HERE, "randomizer_config.py"))


def _find_map_scripts(start):
    cur = os.path.abspath(start)
    for _ in range(6):
        candidate = os.path.join(cur, "tew_map_export", "scripts")
        if os.path.isdir(candidate):
            return candidate
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    raise RuntimeError("could not find tew_map_export/scripts above %s" % start)


MAP_SCRIPTS = _find_map_scripts(HERE)
sys.path.insert(0, MAP_SCRIPTS)

import patch_packages  # noqa: E402
import pkg_entities    # noqa: E402
import tango_extract   # noqa: E402
from randomize_enemies import find_entity_payload  # noqa: E402

BACKUP_SUFFIX = ".bak_enemy_randomizer"
SIDECAR_SUFFIX = ".enemy_randomizer.json"
DATA_DIR = os.path.join(HERE, "data")
STOCK_TABLE = os.path.join(DATA_DIR, "stock_packages.json")


def game_running():
    """True while EvilWithin.exe runs.

    Windows: fails closed.  If `tasklist` cannot be run or fails, report the
    game as running so install/restore refuse; `--skip-process-check` is the
    explicit override.  Other platforms: no-op (the game is Windows-only).
    """
    if os.name != "nt":
        return False
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe", "/NH"],
            capture_output=True, text=True, timeout=10)
    except Exception:
        return True
    if res.returncode != 0:
        return True
    return "EvilWithin.exe" in (res.stdout or "")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_stock_table():
    with open(STOCK_TABLE, encoding="utf-8") as f:
        return json.load(f)


def stock_state(path):
    """Classify a package against data/stock_packages.json.

    Returns (state, detail) where state is "stock", "non-stock" or "unknown"
    (the package name is not in the table, e.g. another build or a DLC).
    """
    name = os.path.basename(path)
    if name.endswith(BACKUP_SUFFIX):
        name = name[:-len(BACKUP_SUFFIX)]
    rec = load_stock_table().get(name)
    if rec is None:
        return "unknown", "%s is not in data/stock_packages.json" % name
    size = os.path.getsize(path)
    if size != rec["size"]:
        return "non-stock", "size %d, stock is %d" % (size, rec["size"])
    h = sha256_file(path)
    if h != rec["sha256"]:
        return "non-stock", "sha256 %s, stock is %s" % (h, rec["sha256"])
    return "stock", h


def require_stock(path, what, force):
    """Print the stock check and return False (refuse) unless stock or forced."""
    state, detail = stock_state(path)
    if state == "stock":
        print("%-10s: stock (%s)" % (what, detail))
        return True
    if force:
        print("%-10s: WARNING not stock: %s" % (what, detail))
        print("            continuing because --force-nonstock was given")
        return True
    print("%s is not a stock package: %s" % (what, detail), file=sys.stderr)
    if state == "non-stock":
        print("Likely cause: another mod is installed on this chapter "
              "(tew_body_swap, tew_texture_import or similar).", file=sys.stderr)
    print("Restore the chapter to stock first, or pass --force-nonstock "
          "to override.", file=sys.stderr)
    return False


def sidecar_path(pkg):
    return pkg + SIDECAR_SUFFIX


def read_sidecar(pkg):
    """The install record next to a package, or None."""
    path = sidecar_path(pkg)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def live_matches_sidecar(pkg, digest=None):
    rec = read_sidecar(pkg)
    if not rec or not rec.get("sha256"):
        return False
    if digest is None:
        digest = sha256_file(pkg)
    return digest == rec["sha256"]


def write_sidecar(pkg, new_path):
    """Record the installed package next to it.  Never deleted automatically."""
    data = {
        "tool": "tew_enemy_randomizer",
        "version": 1,
        "sha256": sha256_file(pkg),
        "size": os.path.getsize(pkg),
        "source": os.path.abspath(new_path),
        "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    path = sidecar_path(pkg)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)
    return data


def check_live_before_backed_op(pkg, force):
    """With a backup present, the live package must be stock or ours.

    Returns False (refuse) for a foreign package unless `force`.
    """
    if not os.path.exists(pkg):
        print("live      : (missing)")
        return True
    state, detail = stock_state(pkg)
    if state == "stock":
        print("live      : stock (%s)" % detail)
        return True
    digest = sha256_file(pkg)
    if live_matches_sidecar(pkg, digest):
        print("live      : randomised (ours) %s" % digest)
        return True
    if force:
        print("live      : WARNING not stock and not ours: %s" % detail)
        print("            continuing because --force-nonstock was given")
        return True
    print("live package is not stock and not this tool's install: %s" % detail,
          file=sys.stderr)
    print("Likely cause: another mod is installed on this chapter "
          "(tew_body_swap, tew_texture_import or similar).", file=sys.stderr)
    print("Restore the chapter to stock first, or pass --force-nonstock "
          "to override.", file=sys.stderr)
    return False


def entry_payload(path, entry_name):
    p = tango_extract.Package(path)
    for i, e in enumerate(p.entries):
        if p.name_of(e[0]) == entry_name:
            return i, p.payload(i)
    return -1, None


def resolve_pkg(args, for_build=False):
    """Use --pkg if given, otherwise derive it from --chapter + randomizer_config.GAME_ROOT."""
    if args.pkg:
        return args.pkg
    if args.chapter:
        if not config.GAME_ROOT:
            raise SystemExit(
                "no game root: set GAME_ROOT in %s, set TEW_GAME_ROOT, "
                "or pass --pkg." % os.path.join(HERE, "randomizer_config.py"))
        live = os.path.join(config.GAME_ROOT, "base",
                            args.chapter + ".tangoresource")
        if for_build:
            backup = live + BACKUP_SUFFIX
            return backup if os.path.exists(backup) else live
        return live
    raise SystemExit("pass --pkg, or --chapter with randomizer_config.GAME_ROOT set.")


def resolve_entry(args, pkg):
    """Return (entry_name, entry_index) for the entity table.

    --entry overrides; otherwise the entry is found by content, exactly as
    randomize_enemies.py does, and its real package name is used.
    """
    if args.entry:
        return args.entry, None
    package = tango_extract.Package(pkg)
    entry_index, _payload = find_entity_payload(package)
    return package.name_of(package.entries[entry_index][0]), entry_index


def cmd_build(args):
    pkg = resolve_pkg(args, for_build=True)
    if not require_stock(pkg, "source", args.force_nonstock):
        return 1
    entry, found_index = resolve_entry(args, pkg)
    payload = open(args.payload, "rb").read()
    print("payload   : %s  %d bytes  sha256 %s" %
          (args.payload, len(payload), hashlib.sha256(payload).hexdigest()))
    print("package   : %s  %d bytes" % (pkg, os.path.getsize(pkg)))
    # Safe default: insert the new deflate stream at the old offset and shift
    # every later payload (DESIGN.md).  --pad keeps the old compressed slot and
    # zero-fills the tail (experiment: a strict decompressor rejects it);
    # --in-place leaves the old tail as a gap (tango_extract rejects that
    # tiling).  Insert still happens when the new stream does not fit.
    new_file, info, original_entries = patch_packages.build_replaced_bytes(
        pkg, entry, payload, force_insert=not args.in_place,
        pad_to_old=args.pad)
    if found_index is None:
        print("entry     : %s (override)" % entry)
    else:
        print("entry     : %d %s (found by content)" % (found_index, entry))
    print("mode      : %s  old_comp %d -> new_comp %d  delta %+d" %
          (info["mode"], info["old_comp_size"], info["new_comp_size"], info["delta"]))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(new_file)
    try:
        # Verify the new package and the replaced payload.
        idx, got = entry_payload(tmp, entry)
        if got is None:
            raise RuntimeError("entry not found in rebuilt package")
        if hashlib.sha256(got).hexdigest() != hashlib.sha256(payload).hexdigest():
            raise RuntimeError("payload hash mismatch in rebuilt package")
        rows, stats = pkg_entities.decode_payload(got)
        print("verify    : entry %d, %d records, undecoded %d" %
              (idx, stats["records"], len(stats["undecoded"])))
        if stats["undecoded"]:
            raise RuntimeError("rebuilt entity table has undecoded records")
        # Check the whole package: entry table, offsets and every other payload.
        patch_packages.verify_replaced_patch(tmp, info, pkg, original_entries)
        print("verify    : package table and other payloads OK")
        os.replace(tmp, args.out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print("wrote     : %s  %d bytes  sha256 %s" %
          (args.out, os.path.getsize(args.out), sha256_file(args.out)))
    return 0


def cmd_install(args):
    print("PROTOTYPE: Epic Games Store build only. "
          "Keep an independent backup of the live package.")
    if not args.skip_process_check and game_running():
        print("EvilWithin.exe is running (or its state could not be checked); "
              "close the game before installing.", file=sys.stderr)
        print("--skip-process-check overrides the check.", file=sys.stderr)
        return 1
    if not os.path.exists(args.new):
        print("new package not found: %s" % args.new, file=sys.stderr)
        return 1
    pkg = resolve_pkg(args)
    if not os.path.exists(pkg):
        print("live package not found: %s" % pkg, file=sys.stderr)
        return 1
    backup = pkg + BACKUP_SUFFIX
    if os.path.exists(backup):
        state, detail = stock_state(backup)
        if state != "stock":
            print("backup is not stock: %s (%s)" % (backup, detail), file=sys.stderr)
            print("Refusing to install over it: restoring it would not return "
                  "the chapter to stock. Keep your own copy and remove or "
                  "replace the backup first.", file=sys.stderr)
            return 1
        # A stock backup is a valid baseline with or without --reuse-backup;
        # the live package may be stock or our own randomised package.  Never
        # delete it.
        if not check_live_before_backed_op(pkg, args.force_nonstock):
            return 1
        print("backup    : existing stock backup, reusing %s" % backup)
    else:
        if args.reuse_backup:
            print("--reuse-backup requested but no backup exists at %s" % backup,
                  file=sys.stderr)
            return 1
        if not require_stock(pkg, "live package", args.force_nonstock):
            return 1
        shutil.copy2(pkg, backup)
        print("backup    : %s" % backup)
    temp = pkg + ".installing"
    try:
        shutil.copy2(args.new, temp)
        os.replace(temp, pkg)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    try:
        rec = write_sidecar(pkg, args.new)
    except Exception as exc:
        print("installed, but could not write %s: %s"
              % (sidecar_path(pkg), exc), file=sys.stderr)
        print("status will not recognise this install as ours.", file=sys.stderr)
        return 1
    print("record    : %s  sha256 %s" % (sidecar_path(pkg), rec["sha256"]))
    print("installed : %s -> %s" % (args.new, pkg))
    print("restore   : python %s restore --pkg \"%s\"" %
          (os.path.abspath(__file__), pkg))
    return 0


def cmd_restore(args):
    if not args.skip_process_check and game_running():
        print("EvilWithin.exe is running (or its state could not be checked); "
              "close the game before restoring.", file=sys.stderr)
        print("--skip-process-check overrides the check.", file=sys.stderr)
        return 1
    pkg = resolve_pkg(args)
    backup = pkg + BACKUP_SUFFIX
    if not os.path.exists(backup):
        print("no backup at %s" % backup, file=sys.stderr)
        return 1
    if not check_live_before_backed_op(pkg, args.force_nonstock):
        return 1
    temp = pkg + ".restoring"
    try:
        shutil.copy2(backup, temp)
        os.replace(temp, pkg)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    print("restored  : %s -> %s" % (backup, pkg))
    return 0


def cmd_status(args):
    pkg = resolve_pkg(args)
    if not os.path.exists(pkg):
        print("package not found: %s" % pkg, file=sys.stderr)
        return 1
    backup = pkg + BACKUP_SUFFIX
    state, detail = stock_state(pkg)
    digest = sha256_file(pkg)
    rec = read_sidecar(pkg)
    if state == "stock":
        label = "stock"
    elif rec and digest == rec.get("sha256"):
        label = "randomised (ours)"
    else:
        label = "non-stock, not ours"
    print("package   : %s" % pkg)
    print("sha256    : %s" % digest)
    print("state     : %s%s" % (label, "" if state == "stock" else "  [%s]" % detail))
    if rec:
        print("sidecar   : %s  sha256 %s  source %s  date %s" % (
            sidecar_path(pkg), rec.get("sha256"), rec.get("source"),
            rec.get("date")))
        if state != "stock" and digest != rec.get("sha256"):
            print("            sidecar does not match the live package")
    else:
        print("sidecar   : (none)")
    if os.path.exists(backup):
        bstate, bdetail = stock_state(backup)
        print("backup    : %s  %s  sha256 %s" % (backup, bstate, sha256_file(backup)))
        if bstate != "stock":
            print("            WARNING backup is not stock: %s" % bdetail)
        elif state == "stock":
            print("            note: stock backup present; install reuses it "
                  "without --reuse-backup")
    else:
        print("backup    : (none)")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--pkg", default="",
                   help="package to read (default: stock backup under GAME_ROOT)")
    b.add_argument("--chapter", default="",
                   help="chapter name, resolved under randomizer_config.GAME_ROOT/base/")
    b.add_argument("--entry", default="",
                   help="override the entry name (default: found by content)")
    b.add_argument("--payload", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--in-place", action="store_true",
                   help="write at the old offset without padding (experiment)")
    b.add_argument("--pad", action="store_true",
                   help="keep the old compressed slot and zero-fill the tail "
                        "(experiment: a strict decompressor rejects it)")
    b.add_argument("--force-nonstock", action="store_true",
                   help="build even when the source package is not stock")
    b.set_defaults(func=cmd_build)

    i = sub.add_parser("install")
    i.add_argument("--pkg", default="",
                   help="live package (default: GAME_ROOT/base/<chapter>.tangoresource)")
    i.add_argument("--chapter", default="",
                   help="chapter name, resolved under randomizer_config.GAME_ROOT/base/")
    i.add_argument("--new", required=True)
    i.add_argument("--reuse-backup", action="store_true",
                   help="keep the existing stock backup (also automatic when "
                        "the backup is stock)")
    i.add_argument("--force-nonstock", action="store_true",
                   help="install even when the live package is not stock")
    i.add_argument("--skip-process-check", action="store_true",
                   help="do not check whether EvilWithin.exe is running")
    i.set_defaults(func=cmd_install)

    r = sub.add_parser("restore")
    r.add_argument("--pkg", default="",
                   help="live package (default: GAME_ROOT/base/<chapter>.tangoresource)")
    r.add_argument("--chapter", default="",
                   help="chapter name, resolved under randomizer_config.GAME_ROOT/base/")
    r.add_argument("--force-nonstock", action="store_true",
                   help="restore even when the live package is not stock and not ours")
    r.add_argument("--skip-process-check", action="store_true",
                   help="do not check whether EvilWithin.exe is running")
    r.set_defaults(func=cmd_restore)

    s = sub.add_parser("status")
    s.add_argument("--pkg", default="",
                   help="live package (default: GAME_ROOT/base/<chapter>.tangoresource)")
    s.add_argument("--chapter", default="",
                   help="chapter name, resolved under randomizer_config.GAME_ROOT/base/")
    s.set_defaults(func=cmd_status)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
