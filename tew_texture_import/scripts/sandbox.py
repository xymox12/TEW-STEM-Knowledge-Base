#!/usr/bin/env python3
"""Sandbox bookkeeping for the texture-swap tests.

The sandbox is a full third copy of the game install.  This script never
touches the two real installs; it only hashes, compares and writes *inside*
the sandbox, and it keeps its manifests in the work folder.

Commands
--------
    manifest   sha256 every file under the sandbox -> <work>/sandbox/<name>.json
    verify     re-hash and report changed / missing / extra files
    restore    copy differing or missing files back from the reference install
    clean      list (and with --yes move to <sandbox>/_to_delete/) files that are
               not in the manifest
    info       path, file count, size, free space on the target drive

Safety
------
* ``--sandbox`` (or ``TEW_SANDBOX``) is required.  There is no guessed default.
* The sandbox must contain ``EvilWithin.exe`` and must not be, contain, or sit
  inside the reference install (``TEW_GAME_ROOT``).
* ``clean`` never deletes: it moves to ``<sandbox>/_to_delete/<timestamp>/``.
* ``restore`` writes only paths listed in the manifest, under the sandbox.

Usage
-----
    set TEW_SANDBOX=<SANDBOX>
    python scripts/sandbox.py manifest
    python scripts/sandbox.py verify
    python scripts/sandbox.py restore
    python scripts/sandbox.py clean          # list only
    python scripts/sandbox.py clean --yes    # move to _to_delete/
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

CHUNK = 1 << 20
STATE_DIR = config.SANDBOX_STATE


def die(msg, code=2):
    sys.stderr.write("ERROR: %s\n" % msg)
    raise SystemExit(code)


def resolve_sandbox(arg):
    p = arg or os.environ.get("TEW_SANDBOX")
    if not p:
        die("no sandbox given; pass --sandbox <dir> or set TEW_SANDBOX")
    p = os.path.realpath(os.path.abspath(os.path.expanduser(p)))
    if not os.path.isdir(p):
        die("sandbox does not exist: %s" % p)
    if not os.path.isfile(os.path.join(p, "EvilWithin.exe")):
        die("sandbox has no EvilWithin.exe: %s" % p)
    ref = os.path.realpath(str(config.GAME_ROOT))
    if p == ref:
        die("sandbox is the reference install; refusing")
    if p.startswith(ref + os.sep) or ref.startswith(p + os.sep):
        die("sandbox and reference install overlap; refusing")
    if os.path.splitdrive(p)[1] in ("\\", "/"):
        die("sandbox is a drive root; refusing")
    return p


def state_path(sandbox, name=None):
    os.makedirs(str(STATE_DIR), exist_ok=True)
    if name is None:
        name = os.path.basename(sandbox.rstrip("\\/")) or "sandbox"
    return os.path.join(str(STATE_DIR), name + ".manifest.json")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def walk(sandbox):
    """Relative posix paths of every file, skipping the _to_delete staging area."""
    out = []
    skip = "_to_delete"
    for root, dirs, files in os.walk(sandbox):
        rel_root = os.path.relpath(root, sandbox)
        if rel_root.split(os.sep)[0] == skip:
            dirs[:] = []
            continue
        for f in files:
            rel = os.path.normpath(os.path.join(rel_root, f))
            if rel == ".":
                rel = f
            out.append(rel.replace(os.sep, "/"))
    out.sort()
    return out


def cmd_manifest(args, sandbox):
    t0 = time.time()
    files = walk(sandbox)
    rows = {}
    total = 0
    for i, rel in enumerate(files, 1):
        p = os.path.join(sandbox, rel.replace("/", os.sep))
        st = os.stat(p)
        rows[rel] = {"size": st.st_size, "sha256": sha256_file(p),
                     "mtime_ns": st.st_mtime_ns}
        total += st.st_size
        if i % 25 == 0 or i == len(files):
            sys.stdout.write("\r  hashed %d/%d files  %.1f/%.1f GB  %.0fs"
                             % (i, len(files), total / 1e9,
                                sum(r["size"] for r in rows.values()) / 1e9,
                                time.time() - t0))
            sys.stdout.flush()
    sys.stdout.write("\n")
    doc = {"sandbox": sandbox, "reference": str(config.GAME_ROOT),
           "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "files": rows, "count": len(rows), "bytes": total}
    path = state_path(sandbox, args.name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    os.replace(tmp, path)
    print("manifest: %s  (%d files, %.2f GB)" % (path, len(rows), total / 1e9))
    return 0


def load_manifest(sandbox, name=None):
    path = state_path(sandbox, name)
    if not os.path.isfile(path):
        die("no manifest at %s; run: python scripts/sandbox.py manifest" % path)
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if os.path.realpath(doc.get("sandbox", "")) != sandbox:
        die("manifest is for %s, not %s" % (doc.get("sandbox"), sandbox))
    return path, doc


def compare(sandbox, doc):
    want = doc["files"]
    have = set(walk(sandbox))
    changed, missing, extra = [], [], []
    for rel in sorted(want):
        p = os.path.join(sandbox, rel.replace("/", os.sep))
        if not os.path.isfile(p):
            missing.append(rel)
            continue
        if os.path.getsize(p) != want[rel]["size"] or sha256_file(p) != want[rel]["sha256"]:
            changed.append(rel)
    extra = sorted(have - set(want))
    return changed, missing, extra


def cmd_verify(args, sandbox):
    path, doc = load_manifest(sandbox, args.name)
    print("manifest:", path, "created", doc.get("created"))
    changed, missing, extra = compare(sandbox, doc)
    print("files in manifest: %d" % len(doc["files"]))
    for label, rows in (("changed", changed), ("missing", missing), ("extra", extra)):
        print("%-8s %d" % (label, len(rows)))
        for rel in rows[:args.limit]:
            print("   ", rel)
        if len(rows) > args.limit:
            print("    ... %d more" % (len(rows) - args.limit))
    return 0 if not (changed or missing or extra) else 1


def cmd_restore(args, sandbox):
    path, doc = load_manifest(sandbox, args.name)
    changed, missing, extra = compare(sandbox, doc)
    todo = changed + missing
    if not todo:
        print("nothing to restore: every manifest file matches")
        return 0
    print("restoring %d file(s) from %s" % (len(todo), config.GAME_ROOT))
    for rel in todo:
        src = os.path.join(str(config.GAME_ROOT), rel.replace("/", os.sep))
        dst = os.path.join(sandbox, rel.replace("/", os.sep))
        if not os.path.isfile(src):
            print("  MISSING IN REFERENCE, skipped: %s" % rel)
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if args.dry_run:
            print("  would copy %s" % rel)
            continue
        shutil.copy2(src, dst)
        if sha256_file(dst) != doc["files"][rel]["sha256"]:
            die("restored file does not match the manifest: %s" % rel)
        print("  restored %s" % rel)
    if extra:
        print("%d extra file(s) left in place; run `clean` to list/move them" % len(extra))
    return 0


def cmd_clean(args, sandbox):
    path, doc = load_manifest(sandbox, args.name)
    changed, missing, extra = compare(sandbox, doc)
    print("manifest:", path)
    print("extra files (not in the manifest): %d" % len(extra))
    for rel in extra:
        print("   ", rel)
    if not extra:
        return 0
    if not args.yes:
        print("dry run; pass --yes to move these into %s"
              % os.path.join(sandbox, "_to_delete", "<timestamp>"))
        return 0
    stamp = time.strftime("%Y%m%d-%H%M%S")
    root = os.path.join(sandbox, "_to_delete", stamp)
    for rel in extra:
        src = os.path.join(sandbox, rel.replace("/", os.sep))
        dst = os.path.join(root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)
        print("  moved %s -> %s" % (rel, os.path.relpath(dst, sandbox)))
    print("moved %d file(s) under %s (nothing deleted)" % (len(extra), root))
    return 0


def cmd_info(args, sandbox):
    files = walk(sandbox)
    total = sum(os.path.getsize(os.path.join(sandbox, f.replace("/", os.sep)))
                for f in files)
    free = shutil.disk_usage(sandbox).free
    print("sandbox   :", sandbox)
    print("files     :", len(files))
    print("bytes     : %.2f GB" % (total / 1e9))
    print("free space: %.1f GB" % (free / 1e9))
    print("reference :", config.GAME_ROOT)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("manifest", "verify", "restore", "clean", "info"))
    ap.add_argument("--sandbox", default=None,
                    help="sandbox folder (default: TEW_SANDBOX)")
    ap.add_argument("--name", default=None,
                    help="manifest name (default: the sandbox folder name)")
    ap.add_argument("--limit", type=int, default=40,
                    help="rows printed per category (verify)")
    ap.add_argument("--yes", action="store_true", help="clean: actually move files")
    ap.add_argument("--dry-run", action="store_true", help="restore: print only")
    args = ap.parse_args(argv)
    sandbox = resolve_sandbox(args.sandbox)
    return {"manifest": cmd_manifest, "verify": cmd_verify, "restore": cmd_restore,
            "clean": cmd_clean, "info": cmd_info}[args.command](args, sandbox)


if __name__ == "__main__":
    raise SystemExit(main())
