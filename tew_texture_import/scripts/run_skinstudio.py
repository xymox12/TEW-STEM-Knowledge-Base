#!/usr/bin/env python3
"""TEW Character Skin Studio, CLI entry point (P0).

    python scripts\\run_skinstudio.py selftest
    python scripts\\run_skinstudio.py status [--hash]
    python scripts\\run_skinstudio.py pin
    python scripts\\run_skinstudio.py check-interface
    python scripts\\run_skinstudio.py doctor

Writes nothing to the game in P0. The GUI entry point (run_skinstudio.pyw)
arrives with the UI phase.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from skinstudio.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
