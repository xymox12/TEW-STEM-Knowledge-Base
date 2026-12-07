"""Vendored readers, imported from `vendor/` without touching sys.path globally."""
import sys
from pathlib import Path

_VENDOR = str(Path(__file__).resolve().parent.parent / "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

import md6mesh_parse as mp      # noqa: E402
import tangoresource as tr      # noqa: E402,F401

__all__ = ["mp", "tr"]
