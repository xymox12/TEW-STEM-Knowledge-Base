"""SHA-256 helpers. One implementation, used by every layer."""
import hashlib
from pathlib import Path

CHUNK = 1 << 22


def sha256_file(path, chunk=CHUNK):
    h = hashlib.sha256()
    with open(Path(path), "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def size_of(path):
    return Path(path).stat().st_size
