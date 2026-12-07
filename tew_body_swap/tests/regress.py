#!/usr/bin/env python3
"""Joseph regression: rebuild from the profile and compare the recorded hashes.

Usage:
  python tests/regress.py [--game-root PATH]

Exit 0 when the build, both decls, the prop decl, the check and both dry runs
match the values in profiles/joseph.json.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(*args):
    p = subprocess.run([PY, str(REPO / "bodyswap.py"), *args],
                       capture_output=True, text=True, cwd=str(REPO))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-root", default=os.environ.get("TEW_GAME_ROOT"))
    a = ap.parse_args()
    if not a.game_root:
        raise SystemExit("give --game-root or set TEW_GAME_ROOT")

    prof = json.loads((REPO / "profiles" / "joseph.json").read_text("utf-8"))
    exp = prof["regression"]
    out = REPO / "out" / "joseph"
    common = ["--profile", "joseph", "--game-root", a.game_root]
    results = []

    def step(name, cmd, ok_extra=None):
        code, text = run(*cmd)
        ok = code == 0 if ok_extra is None else ok_extra(code, text)
        results.append((name, ok, text))
        return text

    step("validate", ["validate", *common])
    step("scan", ["scan", *common])
    step("build", ["build", *common])
    step("decl", ["decl", *common])
    step("check", ["check", *common])

    mesh = out / "joseph.bmd6model"
    nowarp = out / "joseph.nowarp.bmd6model"
    decl = out / "joseph.decl.nocloth"
    decl_far = out / "joseph.decl.nocloth.propfar"
    propdecl = out / "prop.decl.nocloth.clean"

    checks = [
        ("mesh (scaled)", mesh, exp["scaled_mesh_sha256"]),
        ("mesh (nowarp)", nowarp, exp["nowarp_mesh_sha256"]),
        ("player decl", decl, exp["decl_sha256"]),
        ("player decl far", decl_far, exp["decl_far_sha256"]),
        ("prop decl clean", propdecl, exp["propdecl_sha256"]),
    ]
    for label, path, want in checks:
        got = sha(path) if path.is_file() else "-"
        results.append((label, got == want, got))

    wants = exp["dryrun_patched_sha256"]["losing_grip_on_ourselves"]
    for variant, decl_path in (("normal", decl), ("far", decl_far)):
        _, text = run("dry-run", *common, "--package",
                      "losing_grip_on_ourselves", "--mesh", str(mesh),
                      "--decl", str(decl_path), "--propdecl", str(propdecl))
        m = re.search(r"patched sha256 ([0-9a-f]{16})", text)
        results.append(("dry-run %s" % variant,
                        bool(m) and m.group(1) == wants[variant],
                        m.group(1) if m else "-"))

    print("\n%-18s %-8s %s" % ("step / artifact", "result", "value"))
    ok = True
    for name, good, value in results:
        ok = ok and good
        print("%-18s %-8s %s" % (name, "MATCH" if good else "FAIL",
                                 value[:40].replace("\n", " ")))
    print("\n%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
