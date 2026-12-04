# Read-only: for each decl text given, list every entry whose payload contains it.
# Usage:
#   python usage_scan.py <game_root> <text> [<text> ...]          (model entries only)
#   python usage_scan.py --all <game_root> <text> [<text> ...]    (every entry)
# The candidate's own decl entry (<text>.decl) is skipped. Writes nothing.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_packages as pp  # noqa: E402


def main():
    args = sys.argv[1:]
    scan_all = bool(args) and args[0] == "--all"
    if scan_all:
        args = args[1:]
    game = args[0]
    texts = [t.encode("latin-1") for t in args[1:]]
    base = os.path.join(game, "base")
    counts = {t.decode("latin-1"): [] for t in texts}
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".tangoresource"):
            continue
        view = pp.PackageView(os.path.join(base, fn))
        try:
            for i in range(len(view.entries)):
                name = view.name_of(i)
                low = name.lower()
                if not scan_all and not low.endswith(".bmd6model"):
                    continue
                data = None
                for t in texts:
                    own = low.endswith("/" + t.decode("latin-1").lower() + ".decl")
                    if own:
                        continue
                    if data is None:
                        data = view.read_payload(i)
                    if t in data:
                        counts[t.decode("latin-1")].append("%s  %s" % (fn, name))
        finally:
            view.close()
    for t, hits in counts.items():
        print("%s : %d entries" % (t, len(hits)))
        for h in hits:
            print("    " + h)


if __name__ == "__main__":
    main()
