"""Preflight: refuse early, with the observed values in the message."""
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .hashes import sha256_file, size_of

CREATE_NO_WINDOW = 0x08000000


@dataclass
class Verdict:
    ok: bool = True
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def fail(self, message):
        self.ok = False
        self.errors.append(message)
        return self

    def warn(self, message):
        self.warnings.append(message)
        return self


def exe_sha(root=None):
    root = Path(root or paths.GAME)
    exe = root / paths.EXE.name
    if not exe.is_file():
        raise FileNotFoundError("EvilWithin.exe not found under %s" % root)
    return sha256_file(exe)


def check_root(root=None, expected_exe=None):
    """Allowlist the game root and verify the exe build."""
    verdict = Verdict()
    root = Path(root or paths.GAME)
    allowed = {os.path.realpath(p) for p in paths.ALLOWED_ROOTS}
    if os.path.realpath(root) not in allowed:
        return verdict.fail("refusing game root %s (allowed: %s)"
                            % (root, ", ".join(sorted(allowed))))
    try:
        observed = exe_sha(root)
    except FileNotFoundError as exc:
        return verdict.fail(str(exc))
    expected = expected_exe or paths.EXPECTED_EXE_SHA256
    if observed != expected:
        return verdict.fail(
            "unexpected EvilWithin.exe build: %s (expected %s)"
            % (observed, expected))
    return verdict


def game_running(name=None, tasklist_output=None):
    """True when the game process exists. ``tasklist_output`` is for tests."""
    name = name or paths.GAME_PROCESS
    if tasklist_output is None:
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq %s" % name, "/NH"],
                capture_output=True, text=True, timeout=30,
                creationflags=CREATE_NO_WINDOW)
            tasklist_output = proc.stdout or ""
        except (OSError, subprocess.SubprocessError):
            return False
    low = tasklist_output.lower()
    return name.lower() in low and "no tasks" not in low


def package_backup_bytes(package_dir=None, pristine=None):
    """Bytes the payload installer will copy into package_backup."""
    package_dir = Path(package_dir or paths.PACKAGE_DIR)
    names = None
    if pristine is not None:
        names = list(pristine.packages)
    total = 0
    for path in package_dir.glob("*.tangoresource"):
        if names is not None and path.stem not in names:
            continue
        total += size_of(path)
    return total


def atlas_peak_bytes(atlas=None):
    """Peak during an atlas install: original + .b7.bak + temp."""
    atlas = Path(atlas or paths.ATLAS)
    return 3 * size_of(atlas)


def check_apply(root=None, peak_bytes=0, free=None, running=None,
                expected_exe=None, exe_sha_observed=None):
    """All checks that must pass before the first byte is written."""
    if exe_sha_observed is None:
        verdict = check_root(root, expected_exe)
    else:
        verdict = Verdict()
        expected = expected_exe or paths.EXPECTED_EXE_SHA256
        if exe_sha_observed != expected:
            verdict.fail("unexpected EvilWithin.exe build: %s (expected %s)"
                         % (exe_sha_observed, expected))
    if running is None:
        running = game_running()
    if running:
        verdict.fail("EvilWithin.exe is running; close the game first")
    if free is None:
        probe = Path(root or paths.GAME)
        free = shutil.disk_usage(probe).free
    if peak_bytes > free:
        verdict.fail(
            "not enough free space: need %s, have %s"
            % (_gb(peak_bytes), _gb(free)))
    return verdict


def _gb(value):
    return "%.1f GB" % (value / float(1 << 30))
