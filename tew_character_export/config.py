"""Shared paths for The Evil Within character export.

This is the only file that knows where things live. Everything else imports
this module and asks it for paths.

Layout assumed (the repository lives inside the game's Command_console folder):

    <game root>/
        EvilWithin.exe
        base/                       *.tangoresource packages
        virtualtextures/            *.vmtr + *.pages
        Command_console/
            tew_map_export/scripts/ documented map pipeline (imported, never modified)
            tew_character_export/   this repository
            dump/characters/        work + output folder (git-ignored, outside this repo)

Each path can be overridden with an environment variable, so the repo works if
it is moved or if the work folder lives on another disk.

    TEW_GAME_ROOT    game install root
    TEW_MAP_SCRIPTS  directory holding the map pipeline's scripts
    TEW_WORK         work / output folder
"""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
COMMAND_CONSOLE = REPO.parent
SCRIPTS = REPO / "scripts"


def _env_path(name, default):
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else Path(default)


GAME_ROOT = _env_path("TEW_GAME_ROOT", COMMAND_CONSOLE.parent)
MAP_SCRIPTS = _env_path("TEW_MAP_SCRIPTS", COMMAND_CONSOLE / "tew_map_export" / "scripts")
WORK = _env_path("TEW_WORK", COMMAND_CONSOLE / "dump" / "characters")

EXE = GAME_ROOT / "EvilWithin.exe"
BASE = GAME_ROOT / "base"
VT_DIR = GAME_ROOT / "virtualtextures"

# Sub-folders of the work folder. All of them are git-ignored: they hold data
# extracted from the retail game and can be regenerated with the README steps.
EXTRACT = WORK / "extract"        # package payloads (md6mesh, bimage, decls)
MESH = WORK / "mesh"              # parsed mesh caches
TEX = WORK / "textures"           # decoded PNGs
OUT = WORK / "out"                # .glb files
RENDER = WORK / "renders"         # preview renders
INDEX = WORK / "pages_index"      # cached virtual-texture page indexes


def add_map_scripts_to_path():
    """Make the map pipeline's modules importable (they are imported, not copied).

    Appended, not prepended: a script copied into this repository's `scripts/`
    must win over the map pipeline's version of the same module.
    """
    local = str(SCRIPTS)
    if local not in sys.path:
        sys.path.insert(0, local)
    p = str(MAP_SCRIPTS)
    if p not in sys.path:
        sys.path.append(p)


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
    if verbose:
        for k in ("REPO", "GAME_ROOT", "MAP_SCRIPTS", "WORK"):
            print("%-12s %s" % (k, globals()[k]))
        for p in problems:
            print("PROBLEM:", p)
    return problems


def ensure_work_dirs():
    for d in (EXTRACT, MESH, TEX, OUT, RENDER, INDEX):
        d.mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    raise SystemExit(1 if check() else 0)
