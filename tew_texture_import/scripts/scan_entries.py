# Read-only: list package entries whose names contain any given text.
# Usage: python scan_entries.py <game_root> <text> [<text> ...]
# Writes nothing. Uses PackageView from patch_packages.py.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_packages as pp  # noqa: E402


def main():
    game = sys.argv[1]
    pats = sys.argv[2:]
    base = os.path.join(game, "base")
    hits = 0
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".tangoresource"):
            continue
        view = pp.PackageView(os.path.join(base, fn))
        try:
            for i in range(len(view.entries)):
                name = view.name_of(i)
                if isinstance(name, bytes):
                    name = name.decode("utf-8", "replace")
                if any(p in name for p in pats):
                    print("%s\t%d\t%s" % (fn, i, name))
                    hits += 1
        finally:
            view.close()
    print("hits: %d" % hits)


if __name__ == "__main__":
    main()
