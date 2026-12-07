"""Small shared helpers: hashing, JSON, paths, errors."""
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor"
PROFILES = REPO / "profiles"


class Fail(Exception):
    """A user-facing failure with an exit code."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def sha16(b):
    return sha256_bytes(b)[:16].upper()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def out_dir(profile_name):
    d = REPO / "out" / profile_name
    d.mkdir(parents=True, exist_ok=True)
    return d


def game_root(args):
    root = getattr(args, "game_root", None) or os.environ.get("TEW_GAME_ROOT")
    if not root:
        raise Fail("give --game-root <install folder> or set TEW_GAME_ROOT")
    root = Path(root)
    if not (root / "base").is_dir():
        raise Fail("%s has no base/ folder; is that the game root?" % root)
    return root


def packages(root):
    return sorted(p.stem for p in (Path(root) / "base").glob("*.tangoresource"))


def state_dir(args):
    d = getattr(args, "state_dir", None) or os.environ.get("TEW_BODY_SWAP_STATE")
    if d:
        return Path(d)
    return REPO / "state"


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        return str(path)


def human(n):
    return "{:,}".format(n)
