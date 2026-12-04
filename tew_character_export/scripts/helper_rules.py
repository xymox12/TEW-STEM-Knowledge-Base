#!/usr/bin/env python3
"""helper_rules.py -- parse and apply the game's helper-joint expression table.

The table lives in the `expressions` block of `pl/pl0000.md6` (161-joint body)
and `morpheme/.../pl/pl0000/pl0000.bmn` (the 156-joint coat outfit).  Each
record is

    expression {
        scale ( s0 s1 )
        joint     "helper"
        joint_ref "driver"
    }

The numbers are never hard-coded here.  The rule implemented for a helper h
and reference f is

    helper_local = bind_local(h) . Q
    Q = C . delta . C^T
    C = R_h_bind^T . R_parent(f)_bind
    delta = L_f(t) . L_f_bind^T          (in f's parent frame)

Q is split into a twist about f's incoming bone axis (parent(f) -> f) and the
remaining swing.  The proposal is s0 = twist share, s1 = swing/bend share;
`mapping="swing_twist"` tests the opposite assignment.  `compose="tw_sw"`
(default, matching the brief's `twist^s0 . swing^s1`) applies swing first and
twist second; `sw_tw` is kept for the older order.  The helper's bind
translation is left unchanged:
the reference joint's origin is at a fixed local offset from the helper's
parent in the stored hierarchy, so no world-position correction is needed.

The module is used by `retarget_bvh.py`, by `check_helper_rules.py`, and (via
the JSON spec it writes) by `viewer/index.html`.

Usage:
    python scripts/helper_rules.py [--md6 PATH] [--bmn PATH]
        [--json PATH] [--mapping twist_swing|swing_twist]
        [--compose sw_tw|tw_sw]
"""
import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402


@dataclass(frozen=True)
class HelperRule:
    helper: str
    joint_ref: str
    s0: float
    s1: float
    source: str = ""

    def as_dict(self):
        return asdict(self)


# --------------------------------------------------------------- text parser
def _match_brace(text, open_idx):
    """Index just after the closing brace matching text[open_idx] == '{'."""
    depth = 0
    for i in range(open_idx, len(text)):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError("unbalanced braces")


def _block(text, keyword):
    m = re.search(r"\b%s\s*\{" % re.escape(keyword), text)
    if not m:
        return None
    return text[m.start():_match_brace(text, text.index("{", m.start()))]


def parse_expressions_text(text, source=""):
    """Return every (helper, joint_ref, s0, s1) record in a text asset."""
    block = _block(text, "expressions")
    if block is None:
        return []
    rows, pos = [], 0
    while True:
        m = re.search(r"\bexpression\s*\{", block[pos:])
        if not m:
            break
        start = pos + m.start()
        open_idx = block.index("{", start)
        end = _match_brace(block, open_idx)
        rec = block[open_idx:end]
        sm = re.search(r"scale\s*\(\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s*\)", rec)
        jm = re.search(r'\bjoint\s+"([^"]+)"', rec)
        rm = re.search(r'\bjoint_ref\s+"([^"]+)"', rec)
        if sm and jm and rm:
            rows.append(HelperRule(jm.group(1), rm.group(1),
                                   float(sm.group(1)), float(sm.group(2)),
                                   source))
        pos = end
    return rows


def mesh_declared(text):
    m = re.search(r'\bmesh\s+"([^"]+)"', text)
    return m.group(1) if m else ""


def parse_table(path):
    text = Path(path).read_text(encoding="latin-1")
    return parse_expressions_text(text, os.path.basename(str(path))), mesh_declared(text)


# ------------------------------------------------------------- source files
def _ensure_sources():
    """Return (md6_path, bmn_path), extracting them through CP1's reader if needed."""
    work = config.WORK / "helper_drivers"
    work.mkdir(parents=True, exist_ok=True)
    md6 = work / "pl0000.md6"
    bmn = work / "pl0000.bmn"
    if md6.is_file() and bmn.is_file():
        return md6, bmn
    import trace_helper_refs as T
    inv = T.load_inventory()
    if not md6.is_file():
        T.extract_named(inv, "pl/pl0000.md6", md6)
    if not bmn.is_file():
        T.extract_named(inv, "morpheme/binary/le64ng/pl/pl0000/pl0000.bmn", bmn)
    return md6, bmn


def load_tables(md6_path=None, bmn_path=None):
    """Parse both assets and label the tables by their declared mesh."""
    if md6_path is None or bmn_path is None:
        d, b = _ensure_sources()
        md6_path = md6_path or d
        bmn_path = bmn_path or b
    out = {}
    for label, path in (("body", md6_path), ("coat", bmn_path)):
        rows, mesh = parse_table(path)
        key = label
        low = mesh.lower()
        if "pl0000" in low:
            key = "body"
        elif "pl0020" in low:
            key = "coat"
        out[key] = {"source": os.path.basename(str(path)), "mesh": mesh,
                    "rules": rows}
    return out


def spec(tables=None, mapping="twist_swing", compose="tw_sw"):
    tables = tables or load_tables()
    return {
        "schema": 1,
        "mapping": mapping,
        "compose": compose,
        "tables": {
            key: {"source": tab["source"], "mesh": tab["mesh"],
                  "rules": [r.as_dict() for r in tab["rules"]]}
            for key, tab in tables.items()
        },
    }


# --------------------------------------------------------------------- math
def quat_to_mat(q):
    x, y, z, w = np.moveaxis(np.asarray(q), -1, 0)
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1),
    ], -2)


def mat_to_quat(m):
    m = np.asarray(m, dtype=np.float64)
    shp = m.shape[:-2]
    m = m.reshape(-1, 3, 3)
    q = np.empty((len(m), 4))
    for n, r in enumerate(m):
        t = np.trace(r)
        if t > 0:
            s = np.sqrt(t + 1.0) * 2
            q[n] = [(r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s,
                    (r[1, 0] - r[0, 1]) / s, 0.25 * s]
        elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
            s = np.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2]) * 2
            q[n] = [0.25 * s, (r[0, 1] + r[1, 0]) / s, (r[0, 2] + r[2, 0]) / s,
                    (r[2, 1] - r[1, 2]) / s]
        elif r[1, 1] > r[2, 2]:
            s = np.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2]) * 2
            q[n] = [(r[0, 1] + r[1, 0]) / s, 0.25 * s, (r[1, 2] + r[2, 1]) / s,
                    (r[0, 2] - r[2, 0]) / s]
        else:
            s = np.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1]) * 2
            q[n] = [(r[0, 2] + r[2, 0]) / s, (r[1, 2] + r[2, 1]) / s,
                    0.25 * s, (r[1, 0] - r[0, 1]) / s]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return q.reshape(shp + (4,))


def quat_mul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ], -1)


def quat_conj(q):
    out = np.array(q, dtype=np.float64, copy=True)
    out[..., :3] *= -1
    return out


def quat_pow(q, power):
    """q ** power along the same axis (power may be negative)."""
    q = np.asarray(q, dtype=np.float64)
    q = np.where(q[..., 3:] < 0, -q, q)
    xyz = q[..., :3]
    w = q[..., 3:]
    n = np.linalg.norm(xyz, axis=-1, keepdims=True)
    angle = 2 * np.arctan2(n, w) * power
    axis = xyz / np.maximum(n, 1e-12)
    return np.concatenate([np.sin(angle / 2) * axis,
                           np.cos(angle / 2)], axis=-1)


def twist_swing(q, axis):
    """(twist, swing) with q = swing . twist about the unit axis."""
    q = np.asarray(q, dtype=np.float64)
    q = np.where(q[..., 3:] < 0, -q, q)
    axis = np.asarray(axis, dtype=np.float64)
    axis = axis / np.linalg.norm(axis)
    p = np.einsum("...i,i->...", q[..., :3], axis)[..., None] * axis
    tw = np.concatenate([p, q[..., 3:]], axis=-1)
    tw = tw / np.maximum(np.linalg.norm(tw, axis=-1, keepdims=True), 1e-12)
    tw = np.where(tw[..., 3:] < 0, -tw, tw)
    sw = quat_mul(q, quat_conj(tw))
    return tw, sw


def scale_rule(delta, c, axis_h, s0, s1, mapping="twist_swing", compose="tw_sw"):
    """Return Q (F,3,3) for a local rotation delta in the reference parent frame.

    delta: (F,3,3) or (3,3); c: (3,3) change-of-basis; axis_h: unit axis in the
    helper's bind frame.
    """
    delta = np.asarray(delta, dtype=np.float64)
    if delta.ndim == 2:
        delta = delta[None]
    c = np.asarray(c, dtype=np.float64)
    q = mat_to_quat(np.einsum("ij,fjk,kl->fil", c, delta, c.T))
    tw, sw = twist_swing(q, axis_h)
    a_tw, a_sw = (s0, s1) if mapping == "twist_swing" else (s1, s0)
    tw_s, sw_s = quat_pow(tw, a_tw), quat_pow(sw, a_sw)
    q_out = quat_mul(sw_s, tw_s) if compose == "sw_tw" else quat_mul(tw_s, sw_s)
    return quat_to_mat(q_out), q_out


def rotation_angle(q):
    """Angle in degrees of a quaternion (or array of quaternions)."""
    q = np.asarray(q, dtype=np.float64)
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    return np.degrees(2 * np.arctan2(np.linalg.norm(q[..., :3], axis=-1),
                                     np.abs(q[..., 3])))


# --------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--md6", default=None)
    ap.add_argument("--bmn", default=None)
    ap.add_argument("--json", default=str(config.WORK / "rig" / "helper_rules.json"))
    ap.add_argument("--mapping", choices=["twist_swing", "swing_twist"],
                    default="twist_swing")
    ap.add_argument("--compose", choices=["sw_tw", "tw_sw"], default="tw_sw")
    a = ap.parse_args()
    tables = load_tables(a.md6, a.bmn)
    doc = spec(tables, a.mapping, a.compose)
    out = Path(a.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    for key, tab in doc["tables"].items():
        print("%s: %s (%s), %d records" % (key, tab["source"], tab["mesh"],
                                           len(tab["rules"])))
        for r in tab["rules"]:
            print("  %-22s <- %-16s scale ( %g %g )"
                  % (r["helper"], r["joint_ref"], r["s0"], r["s1"]))
    print("written:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
