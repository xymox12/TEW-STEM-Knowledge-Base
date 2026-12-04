"""Paths for STEM.

This file is the only place that knows where things live.  Everything else
imports it.  The repository runs from any folder:

    lib/      code (tracked)
    local/    artwork, game-derived sources, STEM workspace (git-ignored)

Machine paths come from env.local.ps1 (copy env.example.ps1) or the environment:

    TEW_GAME_ROOT     untouched copy of the game, read only
    TEW_LIVE_GAME     the install writers may modify (default: TEW_GAME_ROOT)
    TEW_WORK          install ledgers, backups and outputs (default: local/work)
    TEW_CHAR_WORK     character inventory data (default: local/characters)
    TEW_SANDBOX       sandbox copy of the game (never guessed; must be set)
"""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
COMMAND_CONSOLE = REPO.parent
SCRIPTS = REPO / "scripts"
LIB = REPO / "lib"          # code brought in from the map and character export projects
LOCAL = REPO / "local"      # git-ignored: artwork, game-derived sources, STEM workspace


def _load_local_env():
    """Read this machine's paths from env.local.ps1. Variables already set win."""
    import re
    path = REPO / "env.local.ps1"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = re.match(r"^\$env:(\w+)\s*=\s*'([^']*)'", line.strip())
        if m and not os.environ.get(m.group(1)):
            os.environ[m.group(1)] = m.group(2)


_load_local_env()


def _env_path(name, default=None):
    value = os.environ.get(name)
    if value:
        return Path(value).expanduser().resolve()
    return Path(default).resolve() if default else None


GAME_ROOT = _env_path("TEW_GAME_ROOT", COMMAND_CONSOLE.parent)
# Live install that writers may modify (install_mod, patch_packages, patch_vt_pages).
# Set TEW_LIVE_GAME (env.ps1 does this); falls back to GAME_ROOT.
LIVE_GAME = _env_path("TEW_LIVE_GAME", GAME_ROOT)
MAP_SCRIPTS = _env_path("TEW_MAP_SCRIPTS", LIB)
CHAR_SCRIPTS = _env_path("TEW_CHAR_SCRIPTS", LIB)
CHAR_WORK = _env_path("TEW_CHAR_WORK", LOCAL / "characters")
WORK = _env_path("TEW_WORK", LOCAL / "work")
SANDBOX = _env_path("TEW_SANDBOX")           # no default: the user chooses it

EXE = GAME_ROOT / "EvilWithin.exe"
BASE = GAME_ROOT / "base"
VT_DIR = GAME_ROOT / "virtualtextures"

# Work-folder sub-directories.  Everything here is game-derived and therefore
# git-ignored; the README's "Regenerating the outputs" section maps each one to
# the command that writes it.
INDEX = WORK / "index"           # cached package / bimage / vmtr indexes
VT_INDEX = INDEX / "pages"       # cached .pages record indexes (npz)
SURVEY = WORK / "survey"         # task A outputs
DECODED = WORK / "decoded"       # decoded reference images and ground truth
SESSION = WORK / "session"       # console-session dumps and swap payloads
SANDBOX_STATE = WORK / "sandbox" # sandbox manifests live here, next to the repo


def add_reference_scripts_to_path():
    """Make the two reference projects' modules importable (never copied)."""
    for p in (SCRIPTS, MAP_SCRIPTS, CHAR_SCRIPTS):
        p = str(p)
        if p not in sys.path:
            sys.path.append(p)


def ensure_work_dirs():
    for d in (INDEX, VT_INDEX, SURVEY, DECODED, SESSION, SANDBOX_STATE):
        d.mkdir(parents=True, exist_ok=True)


def check(verbose=True):
    """Return a list of problems with the configured paths."""
    problems = []
    if not EXE.is_file():
        problems.append("EvilWithin.exe not found: %s" % EXE)
    if not BASE.is_dir():
        problems.append("base folder not found: %s" % BASE)
    if not VT_DIR.is_dir():
        problems.append("virtualtextures folder not found: %s" % VT_DIR)
    if not MAP_SCRIPTS.is_dir():
        problems.append("map pipeline scripts not found: %s" % MAP_SCRIPTS)
    if SANDBOX is None:
        problems.append("TEW_SANDBOX is not set (needed only by scripts/sandbox.py)")
    if verbose:
        for k in ("REPO", "GAME_ROOT", "MAP_SCRIPTS", "CHAR_SCRIPTS", "WORK", "SANDBOX"):
            print("%-12s %s" % (k, globals()[k]))
        for p in problems:
            print("NOTE:", p)
    return problems


if __name__ == "__main__":
    raise SystemExit(0 if not check() else 1)
