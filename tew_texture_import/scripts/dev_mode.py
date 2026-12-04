#!/usr/bin/env python3
"""Enable the engine's loose-file (development) mode at runtime.

Retail calls ``idLib::SetProduction`` and sets the production global
``DAT_149c9ee40`` to 3.  The resource open ``FUN_140084d90`` takes the
loose-first branch only when that value is <= 2 and
``resource_loadLooseFiles`` (``DAT_1428cd4d8``) is non-zero:

    if ((loose == 0) || (2 < production)) loose_first = false;
    else { ... try the loose file before the package ... }
    pkg = package_lookup(name);
    if (pkg == 0 && !loose_first) { ... try the loose file ... }

``com_production`` and ``com_forcePreproduction`` are registered but never
read, and the console ``set`` path is gated, so the switch is a memory patch.
The default is the CE "patch A": NOP the ``JGE`` at ``FUN_140084d90+0x22``
(RVA 0x84DB2, bytes ``7D 74`` -> ``90 90``), which skips the production test
and leaves the rest of the engine's production state alone.  ``--production``
additionally writes the production global for a broader test; it is refused
without ``--force-production`` because production=2 **crashed in game**
(2026-11-20).  No file is changed; a restart resets everything.

Usage (game running, at the main menu):
    python scripts\\dev_mode.py status
    python scripts\\dev_mode.py enable            # patch the gate
    python scripts\\dev_mode.py enable --production 2 --force-production
    python scripts\\dev_mode.py restore           # put the gate bytes back

``enable`` saves the current values/bytes to ``dump/texture_import/dev_mode.json``
first; ``restore`` uses them.  The values reset when the game exits.
"""
import argparse
import hashlib
import json
import os
import struct
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(REPO))  # Command_console
import config  # noqa: E402

try:
    import ew_layer_log as ell  # noqa: E402
except Exception as exc:  # pragma: no cover - reported to the user
    raise SystemExit("cannot import ew_layer_log.py: %s" % exc)

GAME = str(config.LIVE_GAME)
EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"
RVA_PRODUCTION = 0x09C9EE40     # DAT_149c9ee40, idLib production mode
RVA_LOOSE = 0x028CD4D8          # DAT_1428cd4d8, resource_loadLooseFiles
RVA_GATE = 0x00084DB2           # JGE at FUN_140084d90+0x22 (skips loose-first)
GATE_ORIG = b"\x7d\x74"         # JGE +0x74
GATE_NOP = b"\x90\x90"          # fall through to the loose-first block
STATE = config.WORK / "dev_mode.json"


def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def target():
    pid = ell.find_pid("EvilWithin.exe")
    if not pid:
        raise SystemExit("EvilWithin.exe is not running")
    base, size, path = ell.module_base(pid, "EvilWithin.exe")
    if sha256_file(path) != EXE_SHA256:
        raise SystemExit("unexpected EvilWithin.exe build: %s" % path)
    return ell.Target(pid, base), path


def read_state(t):
    return {
        "production": t.u32(RVA_PRODUCTION),
        "loose": t.u32(RVA_LOOSE),
        "gate": t.read(RVA_GATE, 2).hex(),
    }


def print_state(t, label):
    s = read_state(t)
    print("%s: production=%d  resource_loadLooseFiles=%d  gate=%s"
          % (label, s["production"], s["loose"], s["gate"]))
    return s


def write_state(t, production, loose):
    t.write(RVA_PRODUCTION, struct.pack("<I", production))
    t.write(RVA_LOOSE, struct.pack("<I", loose))


def write_gate(t, data):
    t.write(RVA_GATE, data)


def cmd_status(a):
    t, path = target()
    try:
        print("target    : %s" % path)
        print_state(t, "current")
        print("loose-first if production <= 2 and loose != 0; the gate patch")
        print("makes the production test irrelevant (loose != 0 is enough).")
    finally:
        t.close()
    return 0


def cmd_enable(a):
    t, path = target()
    try:
        before = print_state(t, "before")
        if before["gate"] != GATE_ORIG.hex() and before["gate"] != GATE_NOP.hex():
            raise SystemExit("unexpected gate bytes %s" % before["gate"])
        if a.production is not None and not a.force_production:
            raise SystemExit(
                "--production %d is not applied: it flips the ~194 readers of "
                "the production global and production=2 crashed in game. Use "
                "the gate patch (no --production), or pass --force-production "
                "if you really want the broader mode." % a.production)
        if a.production is not None:
            print("WARNING: writing production=%d; the broader mode crashed "
                  "with 2. The gate patch alone is the safe switch." % a.production)
        if not a.dry_run:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            if not STATE.is_file():
                with open(STATE, "w", encoding="utf-8") as f:
                    json.dump(before, f, indent=1, sort_keys=True)
            write_gate(t, GATE_NOP)
            if before["loose"] == 0:
                t.write(RVA_LOOSE, struct.pack("<I", 1))
            if a.production is not None:
                t.write(RVA_PRODUCTION, struct.pack("<I", a.production))
        print_state(t, "after" if not a.dry_run else "would be")
        if not a.dry_run:
            print("loose-first is on for new resource opens; load the save after this.")
        return 0
    finally:
        t.close()


def cmd_restore(a):
    t, path = target()
    try:
        saved = {"production": 3, "loose": 1, "gate": GATE_ORIG.hex()}
        if STATE.is_file():
            with open(STATE, encoding="utf-8") as f:
                saved.update(json.load(f))
        if a.dry_run:
            print("would restore production=%d loose=%d gate=%s"
                  % (saved["production"], saved["loose"], saved["gate"]))
            return 0
        write_gate(t, bytes.fromhex(saved["gate"]))
        write_state(t, int(saved["production"]), int(saved["loose"]))
        print_state(t, "restored")
        return 0
    finally:
        t.close()


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "enable", "restore"])
    ap.add_argument("--production", type=int, default=None,
                    help="risky: also write the production global (needs "
                         "--force-production). production=2 crashed in game.")
    ap.add_argument("--force-production", action="store_true",
                    help="allow --production; the gate patch is the safe switch")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.command == "status":
        return cmd_status(a)
    if a.command == "enable":
        return cmd_enable(a)
    return cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
