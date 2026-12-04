#!/usr/bin/env python3
"""Read the engine log after a clothes-decl test run and report a verdict.

Every run archives the log first, as

    <work>\\logs\\qconsole_<YYYYmmdd-HHMMSS>_<variant>.log

so the next run cannot overwrite the previous baseline.  The timestamp is the
log's last-write time.  An identical source log is archived only once; pass
``--variant`` to label a run explicitly (for example ``baseline``).

The decl patch is only proven at runtime by the material asking for the six
unshipped image names.  In production the package is tried first and the loose
file is the fallback, so the loader prints one

    Loose file missing from package: .../pl0000_Clothes_C_NG

line per map it actually loads.  No such line means the material never left the
virtual texture (wrong decl copy, cached decl, or the damage variant).

Usage:
    python scripts/check_clothes_log.py
    python scripts/check_clothes_log.py --log "<path>\\qconsole.log"
    python scripts/check_clothes_log.py --variant b8
    python scripts/check_clothes_log.py --variant baseline

The retail writer resolves to the Saved Games base by default.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

NAMES = [
    "pl0000_Clothes_C_NG",
    "pl0000_Clothes_N_NG",
    "pl0000_Clothes_S_NG",
    "pl0000_Clothes_P_ng",
    "pl00_Clothes_N2",
    "pl00_Clothes_N3",
]
ERRORS = [
    "Missing decl",
    "couldn't read production file",
    "can't read file",
    "resourceFileMagic",
]

BEGIN_RE = re.compile(
    r"--------- BeginBackgroundLoads\(\) -------- package\[(.*?)\], numFiles\[(\d+)\]")
END_RE = re.compile(
    r"--------- EndBackgroundLoads\(\) ---------- package\[(.*?)\], numFiles\[(\d+)/(\d+)\]")


def background_batches(lines):
    """Return (open_begin, completed) for the background-load markers.

    The engine prints Begin when a batch starts and End only after every file
    in it has retired. A Begin with no later End is the player-load hang seen
    with the B2 decl.
    """
    open_begin = None
    completed = []
    for number, line in enumerate(lines, 1):
        m = BEGIN_RE.search(line)
        if m:
            open_begin = (number, m.group(1), int(m.group(2)))
        m = END_RE.search(line)
        if m:
            completed.append((number, m.group(1), int(m.group(2)), int(m.group(3))))
            open_begin = None
    return open_begin, completed


def default_log() -> str:
    """The retail log writer resolves to the save base, not the install."""
    return os.path.expanduser(
        r"~\Saved Games\TangoGameworks\The Evil Within (Epic)\base\qconsole.log")


def manifest_variant():
    """Return (variant, installed) from the package manifest, if present."""
    path = os.path.join(str(config.WORK), "package_backup", "manifest.json")
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return None, False
    variant = m.get("variant")
    installed = any(e.get("state") == "installed" for e in m.get("installed", []))
    return variant, installed


def choose_variant(explicit):
    if explicit:
        return explicit
    variant, installed = manifest_variant()
    if variant:
        return variant if installed else variant + "-uninstalled"
    return "unpatched"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def safe_label(text):
    label = re.sub(r"[^A-Za-z0-9._-]+", "_", text or "unknown").strip("._-")
    return label or "unknown"


def archive_log(log, variant, archive_dir):
    """Copy the log once per (last-write time, variant).  Return the path."""
    os.makedirs(archive_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(os.path.getmtime(log)))
    base = "qconsole_%s_%s" % (stamp, safe_label(variant))
    src_hash = None
    for n in range(100):
        name = base + ("" if n == 0 else "-%d" % n) + ".log"
        dest = os.path.join(archive_dir, name)
        if not os.path.exists(dest):
            shutil.copy2(log, dest)
            print("archived: %s" % dest)
            return dest
        if src_hash is None:
            src_hash = sha256_file(log)
        if sha256_file(dest) == src_hash:
            print("archived: %s (already present)" % dest)
            return dest
    print("archived: skipped, too many copies named %s" % base)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", default=None)
    ap.add_argument("--game-root", default=str(config.LIVE_GAME),
                    help="only used to locate a fallback install log")
    ap.add_argument("--variant", default=None,
                    help="label for the archive (default: package manifest variant, "
                         "with -uninstalled when no package is patched)")
    ap.add_argument("--archive-dir", default=None,
                    help="where to copy the log (default: <work>\\logs)")
    a = ap.parse_args(argv)
    log = a.log or default_log()
    if not os.path.isfile(log):
        alt = os.path.join(a.game_root, "base", "qconsole.log")
        if os.path.isfile(alt):
            log = alt
    if not os.path.isfile(log):
        print("log not found: %s" % log)
        print("Start the game, run Command_console\\ew_layer_log.py, load the save,")
        print("then run this again. The writer flushes every line, so a hang still leaves")
        print("a readable log.")
        return 2
    variant = choose_variant(a.variant)
    archive_dir = a.archive_dir or os.path.join(str(config.WORK), "logs")
    print("variant: %s" % variant)
    try:
        archive_log(log, variant, archive_dir)
    except OSError as exc:
        print("archive failed: %s" % exc)
    text = open(log, encoding="latin-1", errors="replace").read()
    lines = text.splitlines()
    print("log: %s (%d lines)" % (log, len(lines)))

    open_begin, completed = background_batches(lines)
    print("\nbackground loads:")
    if completed:
        last = completed[-1]
        print("  completed batches: %d, last line %d: package[%s] %d/%d"
              % (len(completed), last[0], last[1], last[2], last[3]))
    else:
        print("  completed batches: 0")
    if open_begin:
        print("  STUCK: line %d BeginBackgroundLoads() package[%s] numFiles[%d]"
              " has no End line" % open_begin)
        print("  tail:")
        for number in range(max(1, open_begin[0] - 3), len(lines) + 1):
            print("    %d: %s" % (number, lines[number - 1]))
    else:
        print("  no open batch (every Begin has an End)")

    print("\nloose-file fallback lines:")
    found = {}
    for n in NAMES:
        hits = [l for l in lines if "Loose file missing from package" in l and n in l]
        found[n] = len(hits)
        print("  %-24s %d" % (n, len(hits)))

    print("\nerrors mentioning the decl or the reader:")
    errs = []
    for l in lines:
        if "Loose file missing from package" in l:
            continue
        low = l.lower()
        if any(e.lower() in low for e in ERRORS) or (
                "pl00_clothes" in low and ("error" in low or "missing decl" in low)):
            errs.append(l)
            print("  " + l)
    if not errs:
        print("  none")

    print("\nfindImageInMaterial / listImages evidence:")
    ev = [l for l in lines if "pl0000_clothes" in l.lower() or "pl00_clothes" in l.lower()]
    for l in ev[:40]:
        print("  " + l)
    if not ev:
        print("  none")

    total = sum(found.values())
    print("\nverdict:")
    if open_begin:
        print("  BACKGROUND BATCH STUCK: package[%s] numFiles[%d] never reached"
              " EndBackgroundLoads()." % (open_begin[1], open_begin[2]))
        print("  This is the B2/B8 failure mode (vt_wait_analysis.md 2.6), not the")
        print("  VT feedback wait. B8 replaced the six map names and still hung;")
        print("  its live diff found one new failed image, pl0000_clothes_i_ng")
        print("  used as diffusemap. Try B8b with a BC1 diffuse, and run")
        print("  scripts/diag_batch.py while hung for the current state.")
        return 1
    if errs:
        print("  decl/reader error present - send the lines above.")
        return 1
    if variant.startswith("b8"):
        if "SpecificationComplete" in text:
            print("  PASS (B8): the load reached SpecificationComplete; the six")
            print("  unshipped map names were the trigger. The clothes should show")
            print("  the substituted shipped textures, not the modded ones.")
            return 0
        print("  B8 did not reach SpecificationComplete and no batch is open -")
        print("  send the tail of the log; the load failed before/after the batch.")
        return 1
    if all(found[n] for n in NAMES):
        print("  PASS: the material asked for all six loose maps; the decl patch took effect.")
        print("  Expect the tinted set to render red.")
        return 0
    if total:
        print("  PARTIAL: %d of 6 names were requested." % sum(1 for n in NAMES if found[n]))
        print("  Check the save's outfit (damage variant is not patched) and the loose files.")
        return 1
    print("  NO loose-file lines: the material is still virtual.")
    print("  Quit to the desktop, relaunch, load the save; then check `status`.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
