"""Profile loading, validation and defaults."""
import copy
import shutil
from pathlib import Path

from .util import Fail, read_json, write_json

SCHEMA = 1

# provisional thresholds, calibrated on one "good" model (see README)
DEFAULT_VERDICT = {
    "good_residual_median": 0.75,
    "good_residual_p90": 1.25,
    "good_residual_max": 2.0,
    "risky_shift_median": 1.8,
    "good_finger_chain_pct": 90.0,
    "risky_finger_chain_pct": 80.0,
    "false_friend_units": 5.0,
    "counterpart_units": 1.5,
    "parent_review_units": 4.0,
    "min_shared_bone_joints": 40,
    "max_unmapped_slots_pct": 1.0,
}

DEFAULTS = {
    "decl": {"newlines": "preserve", "cloth": "strip"},
    "submeshes": {"draws": "flat", "rename": {}, "drop": [], "face": None},
    "joints": {"map": {}, "override": {}, "why": {}},
    "materials": {"repoint": [], "patch": [], "override": []},
    "scale": {"mode": "uniform", "about": "origin"},
    "prop": {"mesh": "stock", "decl": "clean"},
    "render": {"closeup_submeshes": [], "poses": {}},
    "chapters": [],
}


def _merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst.setdefault(k, copy.deepcopy(v))


def load(path):
    p = Path(path)
    if not p.is_file():
        raise Fail("profile not found: %s" % p)
    d = read_json(p)
    if d.get("schema_version") != SCHEMA:
        raise Fail("%s: schema_version %r, expected %d"
                   % (p, d.get("schema_version"), SCHEMA))
    _merge(d, DEFAULTS)
    if "verdict" not in d:
        d["verdict"] = {}
    _merge(d["verdict"], DEFAULT_VERDICT)
    d["_path"] = str(p)
    return d


def save(path, d):
    d = {k: v for k, v in d.items() if not k.startswith("_")}
    p = Path(path)
    if p.is_file():
        shutil.copy2(p, str(p) + ".bak")
    write_json(p, d)


def validate(d):
    missing = [k for k in ("profile", "source", "target", "submeshes")
               if k not in d]
    if missing:
        raise Fail("profile missing: %s" % ", ".join(missing))
    for sec, keys in (("source", ("package", "mesh_entry")),
                      ("target", ("package", "body_entry"))):
        for k in keys:
            if not d[sec].get(k):
                raise Fail("profile.%s.%s is required" % (sec, k))
    if not d["submeshes"].get("keep"):
        raise Fail("profile.submeshes.keep is empty")
    if not d.get("chapters"):
        raise Fail("profile.chapters is empty")
    return True


def is_minimal(d):
    """A profile that scan can complete (no keep list yet)."""
    return not d["submeshes"].get("keep")
