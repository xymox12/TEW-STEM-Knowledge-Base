"""Pristine hashes: what the untouched game files look like.

Both patch scripts back up whatever is on disk and call it "original". That is
safe for them but wrong for us: with a third-party mod installed, "restore"
would restore that mod. These ledgers let the GUI tell pristine, ours and
foreign apart before any write.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from . import paths

PRISTINE = "pristine"
OURS = "ours"
FOREIGN = "foreign"
ABSENT = "absent"


class PristineError(RuntimeError):
    pass


@dataclass(frozen=True)
class Pristine:
    packages: dict      # package name -> pristine sha256
    atlas: str


def load(package_ledger=None, atlas_sha=None):
    path = Path(package_ledger or paths.PRISTINE_PACKAGES)
    if not path.is_file():
        raise PristineError("pristine package ledger not found: %s" % path)
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    packages = {}
    for row in rows:
        name = row.get("package")
        sha = row.get("real_sha256") or row.get("old_sha256")
        if not name or not sha:
            raise PristineError("malformed pristine row: %r" % (row,))
        packages[name] = sha
    return Pristine(packages=packages,
                    atlas=atlas_sha or paths.ORIGINAL_ATLAS_SHA256)


def classify(observed, original, ours=()):
    """Classify one observed file hash.

    ``ours`` is any hash this tool recorded as written by it.
    """
    if observed is None:
        return ABSENT
    if observed == original:
        return PRISTINE
    if observed in set(ours):
        return OURS
    return FOREIGN


def atlas_state(observed, ledger_hashes=(), atlas_sha=None):
    return classify(observed,
                    atlas_sha or paths.ORIGINAL_ATLAS_SHA256,
                    ledger_hashes)
