"""Read-only health check for the STEM.

Run from the repository root with the project venv:

    .venv\\Scripts\\python scripts\\stem_doctor.py

It checks, and writes nothing:
  * Python version (3.13 is the tested interpreter)
  * the packages in requirements.txt, with their installed versions
  * the paths in config.py (live game, stock game, work folder)
  * the game build: sha256 of EvilWithin.exe against the known build
  * whether EvilWithin.exe is running (writers refuse while it is)

Exit code 0 when nothing failed; 1 when a check failed; warnings do not fail.
"""
import hashlib
import importlib.metadata as md
import os
import subprocess
import sys
from pathlib import Path

# Known build (stock Epic install). Same value as patch_packages.EXPECTED_EXE_SHA256.
EXPECTED_EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"
TESTED_PYTHON = (3, 13)
PACKAGES = ["numpy", "pillow", "pefile", "capstone", "etcpak", "unicorn"]

OK, WARN, FAIL = "OK  ", "WARN", "FAIL"
results = []


def report(level, label, detail=""):
    results.append(level)
    line = f"[{level}] {label}"
    if detail:
        line += f"  {detail}"
    print(line)


def check_python():
    v = sys.version_info
    text = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) == TESTED_PYTHON:
        report(OK, "python", text)
    else:
        report(WARN, "python", f"{text} (tested with {TESTED_PYTHON[0]}.{TESTED_PYTHON[1]})")


def check_packages():
    req = Path(__file__).resolve().parent.parent / "requirements.txt"
    if not req.is_file():
        report(FAIL, "requirements.txt", "missing")
        return
    for name in PACKAGES:
        try:
            report(OK, f"package {name}", md.version(name))
        except md.PackageNotFoundError:
            report(FAIL, f"package {name}", "not installed in this interpreter")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_paths():
    # config.py lives in the repo root, one level above this script.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import config  # local import so a broken config shows as a clear failure

    for label, p in [("GAME_ROOT (stock reference)", config.GAME_ROOT),
                     ("LIVE_GAME (install target)", config.LIVE_GAME),
                     ("WORK (shared work folder)", config.WORK)]:
        if p is None or not Path(p).exists():
            report(FAIL if label != "WORK (shared work folder)" else WARN,
                   label, f"not found: {p}")
        else:
            report(OK, label, str(p))
    if config.LIVE_GAME == config.GAME_ROOT:
        report(WARN, "TEW_LIVE_GAME", "not set; writers will target the stock folder")
    return config


def check_build(config):
    for label, root in [("stock build", config.GAME_ROOT), ("live build", config.LIVE_GAME)]:
        exe = Path(root) / "EvilWithin.exe" if root else None
        if exe is None or not exe.is_file():
            report(WARN, label, f"EvilWithin.exe not found under {root}")
            continue
        h = sha256_file(exe)
        if h == EXPECTED_EXE_SHA256:
            report(OK, label, "matches the known Epic build")
        else:
            report(FAIL, label, f"unknown build, sha256 {h[:16]}...; writers will refuse")


def check_running():
    if sys.platform != "win32":
        report(WARN, "EvilWithin.exe running", "not checked (Windows only)")
        return
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe", "/NH"],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError) as e:
        report(WARN, "EvilWithin.exe running", f"could not check: {e}")
        return
    if "EvilWithin.exe" in out:
        report(WARN, "EvilWithin.exe running", "close the game before any write")
    else:
        report(OK, "EvilWithin.exe running", "no")


def main():
    print("TEW STEM doctor (read-only)")
    check_python()
    check_packages()
    try:
        cfg = check_paths()
    except Exception as e:  # config problems are reported, not raised
        report(FAIL, "config.py", repr(e))
        cfg = None
    if cfg is not None:
        check_build(cfg)
    check_running()
    fails = results.count(FAIL)
    warns = results.count(WARN)
    print(f"\n{fails} failed, {warns} warning(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
