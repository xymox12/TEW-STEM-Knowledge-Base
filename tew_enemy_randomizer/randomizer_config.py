# Local configuration for the enemy randomiser.
#
# PROTOTYPE - Epic Games Store build of The Evil Within only.
# Back up the live chapter package before first use.  The installer's
# .bak_enemy_randomizer file is a convenience, not a substitute for your own
# backup.

import os

# Live game install root (the folder containing EvilWithin.exe).
# Leave it empty to use the TEW_GAME_ROOT environment variable (as the other
# tools do), or pass full --pkg paths instead.
GAME_ROOT = ""
GAME_ROOT = GAME_ROOT or os.environ.get("TEW_GAME_ROOT", "")

# Folder containing patch_packages.py from tew_texture_import.  Leave it
# empty to use the sibling checkout: <repo root>\tew_texture_import\scripts.
# Set it only when the texture-import tool lives somewhere else.
TEXTURE_IMPORT_SCRIPTS = ""
