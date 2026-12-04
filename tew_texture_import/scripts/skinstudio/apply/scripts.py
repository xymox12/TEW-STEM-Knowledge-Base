"""The only place the GUI runs the reference scripts.

The GUI never writes a game file itself. It builds an argv list, runs the
script, and keeps the output. ``read_only`` refuses anything that could
mutate the game; ``--dry-run`` counts as non-mutating.
"""
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..core import paths

MUTATING_VERBS = ("install", "uninstall")
CREATE_NO_WINDOW = 0x08000000


class ReadOnlyError(RuntimeError):
    pass


@dataclass
class Result:
    argv: list
    rc: int
    stdout: str
    stderr: str
    seconds: float
    dry_run: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def ok(self):
        return self.rc == 0

    def tail(self, lines=8):
        text = (self.stdout or self.stderr or "").strip().splitlines()
        return "\n".join(text[-lines:])


def mutating(argv):
    """True when this argv could write game files."""
    tokens = [str(a).lower() for a in argv]
    if "--dry-run" in tokens or "--sandbox" in tokens:
        return False
    return any(t in MUTATING_VERBS for t in tokens)


def run(argv, read_only=False, dry_run=False, timeout=None, cwd=None,
        env=None, runner=None):
    """Run one script and capture everything.

    ``runner`` is injectable for tests and receives the argv plus kwargs.
    """
    argv = [str(a) for a in argv]
    if read_only and mutating(argv):
        raise ReadOnlyError(
            "read-only mode: refusing %s" % " ".join(argv[:3]))
    runner = runner or subprocess.run
    kwargs = dict(capture_output=True, text=True, timeout=timeout,
                  cwd=str(cwd or paths.SCRIPTS), env=env)
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    started = time.time()
    proc = runner(argv, **kwargs)
    return Result(
        argv=argv,
        rc=proc.returncode,
        stdout=proc.stdout or "",
        stderr=proc.stderr or "",
        seconds=round(time.time() - started, 2),
        dry_run=dry_run or "--dry-run" in argv,
    )


def python():
    """The interpreter that owns this package (the repo venv)."""
    import sys
    return sys.executable


def script(name):
    return str(Path(paths.SCRIPTS) / name)
