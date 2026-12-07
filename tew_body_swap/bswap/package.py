"""Write a clean, shareable copy of this tool.

Copies every text/code file except build output, installer state and game data,
then scans the copied text for absolute paths (drive letters, user profile
paths, the local user name) and refuses to hand it over if any is found.

Usage: bodyswap.py package --dest DIR [--zip FILE]
"""
import fnmatch
import re
import shutil
import zipfile
from pathlib import Path

from .util import Fail, REPO

EXCLUDE_DIRS = {"out", "state", "__pycache__", ".git", ".venv", "venv"}
EXCLUDE_GLOBS = ("*.bmd6model", "*.bmodel", "*.md6mesh", "*.decl",
                 "*.decl.*", "*.tangoresource", "*.bimage", "*.vtpi",
                 "*.pyc", "*.zip", "*.log")

_SEP = chr(92)   # backslash, assembled so this file does not match its own scan
PATTERNS = [
    (re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[" + _SEP + "/]"),
     "drive-letter path"),
    (re.compile(_SEP * 2 + "Users" + _SEP * 2, re.I), "Windows user profile"),
    (re.compile("/" + "Users/"), "macOS user profile"),
    (re.compile("/" + "home/"), "Linux home path"),
]


def files(root):
    root = Path(root)
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if any(fnmatch.fnmatch(p.name, g) for g in EXCLUDE_GLOBS):
            continue
        yield p, rel


def as_text(path):
    b = path.read_bytes()
    if b"\0" in b[:8192]:
        return None
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def scan(root, user=Path.home().name):
    """Return [(relpath, line, reason, text)] for absolute paths/user names."""
    pats = list(PATTERNS)
    if user and len(user) > 2:
        pats.append((re.compile(re.escape(user), re.I), "local user name"))
    hits, scanned = [], 0
    for p, rel in files(root):
        t = as_text(p)
        if t is None:
            continue
        scanned += 1
        for i, line in enumerate(t.splitlines(), 1):
            for rx, why in pats:
                if rx.search(line):
                    hits.append((str(rel), i, why, line.strip()[:120]))
                    break
    return hits, scanned


def run(args):
    dest = Path(args.dest)
    if dest.exists() and any(dest.iterdir()):
        raise Fail("destination exists and is not empty: %s" % dest)
    try:
        dest.resolve().relative_to(REPO.resolve())
    except ValueError:
        pass
    else:
        raise Fail("destination must be outside the tool folder")

    hits, scanned = scan(REPO)
    if hits:
        print("absolute paths / user names found in %d place(s):" % len(hits))
        for rel, line, why, text in hits:
            print("  %-40s:%-5d %-22s %s" % (rel, line, why, text))
        raise Fail("refusing to package: clean these first", code=9)

    total, count = 0, 0
    rows = []
    for p, rel in files(REPO):
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, out)
        size = out.stat().st_size
        total += size
        count += 1
        rows.append((str(rel).replace("\\", "/"), size))
    print("scanned %d text files, no absolute paths or user names" % scanned)
    print("wrote %d files, %s bytes, to %s" % (count, "{:,}".format(total),
                                               dest))
    for rel, size in rows:
        print("  %8s  %s" % ("{:,}".format(size), rel))

    if args.zip:
        zp = Path(args.zip)
        zp.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, _ in rows:
                z.write(dest / rel, rel)
        print("zip: %s (%s bytes)" % (zp, "{:,}".format(zp.stat().st_size)))
    return 0
