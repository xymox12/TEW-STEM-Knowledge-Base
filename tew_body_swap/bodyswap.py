#!/usr/bin/env python3
"""Player body-swap tool for The Evil Within 1.

Run `python bodyswap.py <command> --help` for each command; start with
`scan`, then `map --write`, then `build` and `check`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bswap.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
