"""Locations, taken from config.py. One game root: the live install."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(REPO))
import config  # noqa: E402

GAME = config.LIVE_GAME
ALLOWED_ROOTS = (GAME,)
EXE = GAME / "EvilWithin.exe"
EXPECTED_EXE_SHA256 = (
    "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db")

WORK = config.WORK
STUDIO = WORK / "skinstudio"
STATE = STUDIO / "state.json"
INTERFACE = STUDIO / "interface.json"

PRISTINE_PACKAGES = WORK / "package_original_sha256.json"
ORIGINAL_ATLAS_SHA256 = (
    "b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00")

ATLAS = GAME / "virtualtextures" / "common_vmtr.pages"
PACKAGE_DIR = GAME / "base"
GAME_PROCESS = "EvilWithin.exe"

# Scripts whose command line is the GUI's API. Keep in sync with
# docs/gui_interface.md (regenerate with: run_skinstudio.py pin).
REFERENCE_SCRIPTS = (
    "patch_vt_pages.py",
    "make_b7_tiles.py",
    "verify_b7_atlas.py",
    "patch_packages.py",
    "make_hair_from_image.py",
    "bimage_source.py",
    "vt_rect_planes.py",
    "index_game.py",
)

TOOL_NAME = "skinstudio"
SCHEMA = 1
