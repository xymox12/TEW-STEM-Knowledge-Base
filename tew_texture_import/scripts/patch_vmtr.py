#!/usr/bin/env python3
"""Rename the clothes material's record in ``virtualtextures/common_vmtr.vmtr``.

The virtual-texture bind is by material name through this text index, not by the
decl.  Renaming the record leaves the atlas pages untouched but removes the
name -> rect association, so the material should stop being bound as a virtual
texture.  Used with B8c (``usevirtualmapping 0``) to test whether the decl maps
then drive the rendered clothes.

The file is ASCII text:

    29          // file format version
    1143        // num vmtrs
    //   x      y width  hght flags  timeStamp    mtrCheck
    26880 26880 3840 3840 0 0 -694609164 "characters/pl/pl0000/.../pl00_clothes_c_ng"

``install`` appends ``_novt`` to the quoted name of exactly one record; the
count, all other records and the file layout are unchanged.  The 122 KB file is
backed up next to it and ``uninstall`` restores it byte for byte.

Usage:
    python scripts\\patch_vmtr.py status
    python scripts\\patch_vmtr.py install --dry-run
    python scripts\\patch_vmtr.py install
    python scripts\\patch_vmtr.py uninstall
    python scripts\\patch_vmtr.py self-test
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

GAME = str(config.LIVE_GAME)
EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"
VMTR = "common_vmtr.vmtr"
TARGET = "characters/pl/pl0000/model/texture/pl00_clothes_c_ng"
SUFFIX = "_novt"
BACKUP_NAME = VMTR + ".novt.bak"
MANIFEST = config.WORK / "vmtr_patch" / "manifest.json"


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def check_game_root(root):
    root = os.path.realpath(root)
    if root != os.path.realpath(GAME):
        raise SystemExit("refusing game root %s (allowed: %s)" % (root, GAME))
    exe = os.path.join(root, "EvilWithin.exe")
    if not os.path.isfile(exe):
        raise SystemExit("EvilWithin.exe not found under %s" % root)
    h = sha256_file(exe)
    if h != EXE_SHA256:
        raise SystemExit("unexpected EvilWithin.exe build: %s" % h)
    return root


def paths(root):
    atlas = Path(root) / "virtualtextures"
    return atlas / VMTR, atlas / BACKUP_NAME


def parse_header(lines):
    if len(lines) < 2:
        raise SystemExit("%s: too short" % VMTR)
    try:
        version = int(lines[0].split()[0])
        count = int(lines[1].split()[0])
    except (ValueError, IndexError):
        raise SystemExit("%s: bad version/count header" % VMTR)
    return version, count


def record_lines(lines):
    return [l for l in lines[2:]
            if l.strip() and not l.lstrip().startswith(b"//")]


def find_name_line(lines, name):
    needle = ('"%s"' % name).encode("ascii")
    return [i for i, l in enumerate(lines) if needle in l]


def transform(data, new_suffix=SUFFIX):
    """Return (new_bytes, info) with exactly one record name renamed."""
    lines = data.splitlines(keepends=True)
    version, count = parse_header(lines)
    recs = record_lines(lines)
    if len(recs) != count:
        raise SystemExit("record count %d != header %d" % (len(recs), count))
    hits = find_name_line(lines, TARGET)
    if len(hits) != 1:
        raise SystemExit("expected exactly one record for %s, found %d"
                         % (TARGET, len(hits)))
    i = hits[0]
    old = lines[i]
    orig_lines = list(lines)
    old_needle = ('"%s"' % TARGET).encode("ascii")
    new_name = TARGET + new_suffix
    new_needle = ('"%s"' % new_name).encode("ascii")
    new_line = old.replace(old_needle, new_needle, 1)
    if new_line == old:
        raise SystemExit("rename made no change")
    lines[i] = new_line
    out = b"".join(lines)
    # verify
    nlines = out.splitlines(keepends=True)
    nversion, ncount = parse_header(nlines)
    if (nversion, ncount) != (version, count):
        raise SystemExit("version/count changed")
    if len(record_lines(nlines)) != ncount:
        raise SystemExit("record count changed")
    if len(find_name_line(nlines, TARGET)) != 0:
        raise SystemExit("old name still present")
    if len(find_name_line(nlines, new_name)) != 1:
        raise SystemExit("new name not unique")
    changed = [k for k in range(len(orig_lines)) if orig_lines[k] != nlines[k]]
    if changed != [i]:
        raise SystemExit("more than one line changed: %s" % changed)
    if nlines[i].replace(new_needle, old_needle, 1) != old:
        raise SystemExit("changed line differs outside the name")
    return out, {
        "line": i + 1,
        "old_name": TARGET,
        "new_name": new_name,
        "version": version,
        "count": count,
        "bytes_before": len(data),
        "bytes_after": len(out),
        "sha256_before": sha256_bytes(data),
        "sha256_after": sha256_bytes(out),
    }


def load_manifest():
    if MANIFEST.is_file():
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {"installed": False}


def save_manifest(m):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, sort_keys=True)


def cmd_status(args):
    root = check_game_root(args.game_root)
    v, b = paths(root)
    if not v.is_file():
        raise SystemExit("%s not found" % v)
    data = v.read_bytes()
    lines = data.splitlines(keepends=True)
    version, count = parse_header(lines)
    old = len(find_name_line(lines, TARGET))
    new = len(find_name_line(lines, TARGET + SUFFIX))
    state = "original" if old == 1 and new == 0 else (
        "renamed" if old == 0 and new == 1 else "unknown")
    print("vmtr      : %s" % v)
    print("version   : %d" % version)
    print("records   : %d (header %d)" % (len(record_lines(lines)), count))
    print("target    : %s" % TARGET)
    print("old name  : %d   new name: %d" % (old, new))
    print("state     : %s" % state)
    print("backup    : %s %s" % (b, "ok" if b.is_file() else "missing"))
    print("manifest  : %s" % ("installed" if load_manifest().get("installed")
                              else "not installed"))
    return 0


def cmd_install(args):
    root = check_game_root(args.game_root)
    v, b = paths(root)
    data = v.read_bytes()
    new, info = transform(data, getattr(args, "suffix", SUFFIX))
    print("vmtr      : %s" % v)
    print("record    : line %d  %s -> %s" % (info["line"], info["old_name"],
                                             info["new_name"]))
    print("records   : %d  version %d" % (info["count"], info["version"]))
    print("bytes     : %d -> %d" % (info["bytes_before"], info["bytes_after"]))
    print("backup    : %s" % b)
    if args.dry_run:
        print("\nDRY RUN: would rename one record; nothing written.")
        return 0
    if b.is_file() and sha256_file(str(b)) != info["sha256_before"]:
        raise SystemExit("existing backup does not match the current file")
    if not b.is_file():
        shutil.copy2(v, b)
    if sha256_file(str(b)) != info["sha256_before"]:
        raise SystemExit("backup hash mismatch")
    tmp = str(v) + ".novt.tmp"
    with open(tmp, "wb") as f:
        f.write(new)
    if sha256_file(tmp) != info["sha256_after"]:
        os.remove(tmp)
        raise SystemExit("temp write mismatch")
    # re-verify the written copy through the same structural checks
    tlines = new.splitlines(keepends=True)
    if len(find_name_line(tlines, TARGET)) or \
            len(find_name_line(tlines, info["new_name"])) != 1:
        os.remove(tmp)
        raise SystemExit("temp verification failed")
    os.replace(tmp, v)
    if sha256_file(str(v)) != info["sha256_after"]:
        raise SystemExit("swap did not land")
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    save_manifest({
        "installed": True,
        "file": str(v),
        "backup": str(b),
        "original_sha256": info["sha256_before"],
        "patched_sha256": info["sha256_after"],
        "line": info["line"],
        "old_name": info["old_name"],
        "new_name": info["new_name"],
        "time": int(time.time()),
    })
    print("renamed one record; backup kept at %s" % b)
    return 0


def cmd_uninstall(args):
    root = check_game_root(args.game_root)
    v, b = paths(root)
    m = load_manifest()
    if not m.get("installed"):
        print("nothing to uninstall")
        return 0
    if not b.is_file():
        raise SystemExit("backup missing: %s" % b)
    if sha256_file(str(v)) != m["patched_sha256"]:
        raise SystemExit("current vmtr is not the one this tool wrote; refusing")
    if sha256_file(str(b)) != m["original_sha256"]:
        raise SystemExit("backup hash mismatch")
    tmp = str(v) + ".restore.tmp"
    shutil.copy2(b, tmp)
    if sha256_file(tmp) != m["original_sha256"]:
        os.remove(tmp)
        raise SystemExit("restore temp hash mismatch")
    os.replace(tmp, v)
    if sha256_file(str(v)) != m["original_sha256"]:
        raise SystemExit("restored file hash mismatch")
    m["installed"] = False
    m["restored_time"] = int(time.time())
    save_manifest(m)
    print("restored %s" % v)
    return 0


def cmd_self_test(args):
    root = check_game_root(args.game_root)
    v, _ = paths(root)
    out = config.WORK / "vmtr_selftest"
    out.mkdir(parents=True, exist_ok=True)
    src = out / VMTR
    shutil.copy2(v, src)
    data = src.read_bytes()
    new, info = transform(data)
    dst = out / (VMTR + ".renamed")
    dst.write_bytes(new)
    back = dst.read_bytes()
    # structural checks on the written copy
    lines = back.splitlines(keepends=True)
    version, count = parse_header(lines)
    if len(record_lines(lines)) != count:
        raise SystemExit("self-test: record count mismatch")
    if len(find_name_line(lines, TARGET)) or \
            len(find_name_line(lines, info["new_name"])) != 1:
        raise SystemExit("self-test: name check failed")
    if back.replace(('"%s"' % info["new_name"]).encode(),
                    ('"%s"' % TARGET).encode(), 1) != data:
        raise SystemExit("self-test: bytes differ outside the name")
    print("self-test : ok")
    print("source    : %s  %d B  sha %s" % (src, len(data),
                                            sha256_bytes(data)[:16]))
    print("renamed   : %s  %d B  sha %s" % (dst, len(back),
                                            sha256_bytes(back)[:16]))
    print("line %d : %s -> %s" % (info["line"], info["old_name"],
                                  info["new_name"]))
    print("records : %d  version %d" % (info["count"], info["version"]))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command",
                    choices=["status", "install", "uninstall", "self-test"])
    ap.add_argument("--game-root", default=GAME)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--suffix", default=SUFFIX)
    a = ap.parse_args(argv)
    if a.command == "status":
        return cmd_status(a)
    if a.command == "install":
        return cmd_install(a)
    if a.command == "uninstall":
        return cmd_uninstall(a)
    return cmd_self_test(a)


if __name__ == "__main__":
    sys.exit(main())
