#!/usr/bin/env python3
"""retarget_bvh.py -- bake a BVH motion onto the rigged Sebastian glb.

Reads a BVH clip (tested with the Bandai Namco Research motion dataset, whose
22-joint skeleton is Y-up, centimetres, 30 fps) and `out/sebastian_rigged.glb`,
and writes a copy with glTF animations:

    <name>          the motion with its root travel
    <name>_inplace  the same motion with the horizontal root travel removed

Method (world-space rotation deltas with a one-off calibration):

1. Forward kinematics of the BVH gives every joint's world rotation W_b(t) and
   position P_b(t).  A fixed rotation G maps the BVH world onto the glb's
   world: it is built from the actor's left (UpperLeg_L - UpperLeg_R) and up in
   the calibration frame and Sebastian's left (l_thigh - r_thigh) and up in
   the bind pose, so it also turns the actor to face Sebastian's bind facing.
   Positions are scaled by leg length (Sebastian / actor).
2. Calibration frame c: the actor's most upright, head-level frame with both
   feet down (`--calib N` overrides).  Sebastian is posed once to match it.
   Walking his hierarchy parent-first, every limb joint (shoulders, upper
   arms, forearms, thighs, shins) is swung by the shortest rotation so the direction to its next
   mapped joint matches the actor's; the swing keeps the joint's bind twist.
   The pelvis, spine, neck and head are not aimed: their BVH segments do not
   match Sebastian's anatomically (his neck leans 17 deg forward in the bind
   pose, the actor's short Neck->Head segment leans back), and aiming them
   tipped his head back by ~22 deg); nor are the hands (the BVH end sites
   have zero length) and feet (the actor's ankle-to-toe segment points
   steeply down, which pushed Sebastian's toes 2 cm into the floor).  They keep the bind pose, which is the
   neutral the upright calibration frame stands for.  This gives each mapped
   joint a calibrated world rotation C_B.
3. Every frame: W_B(t) = D_b(t) . C_B with D_b(t) = G W_b(t) W_b(c)^T G^T, the
   actor's rotation change since frame c in the glb's world.  Joints between
   two mapped joints (spine_01, neck_01) take the halfway slerp of their
   neighbours' deltas.  The arms and legs override this with anatomical frames:
   W_B(t) = G W_b(t) A S^T, where A and S are matching axes in the actor's
   and Sebastian's joint frames (upper arm and forearm: bone direction and
   elbow hinge; hand: long axis and wrist-flexion axis; thigh and shin: bone
   direction and knee hinge; foot: ankle-to-toe direction and the knee's
   lateral axis, with one fixed pitch correction per foot so it is flat at
   the calibration frame), so his elbows and knees bend in their own hinge
   planes and his hands and feet keep the actor's pose relative to the limb.
   The wrist is then soft-limited to a natural range
   (WRIST_LIMITS, TWIST_LIMIT).  The limb helpers are then driven by the parsed
   `expressions` table (`helper_rules.py`): helper_local = bind_local . Q,
   where Q is the reference joint's local change conjugated into the helper's
   bind frame and split into twist/swing with the data's coefficients.  All
   other unmapped joints (fingers, face, helpers not in the table, clothing)
   keep their bind local transform.
4. Local rotation = R_parent(t)^T . W_B(t); the pelvis also gets translation
   from the actor's hips (scaled; the travel path is centred on his spot).
   A per-frame vertical correction puts his lowest sole point on the floor
   (y = 0) while the actor's lowest foot joint is within CONTACT_CM of its
   standing height, and lifts him by the excess (scaled, smoothed over
   ~0.2 s) above that, so jumps survive but planted feet do not hover.

glTF only animates nodes that use translation/rotation/scale, so every joint
node's `matrix` is decomposed into TRS in the output (the joints are rigid;
`origin` holds the uniform 1/128 unit scale).  The meshes and skins are
unchanged.

The BVH and the baked glb are not part of this repository (the motion data has
its own licence; see README "Dance (BVH retarget)").

Usage:
    python scripts/retarget_bvh.py path/to/clip.bvh [--glb out/sebastian_rigged.glb]
        [--out out/sebastian_dance.glb] [--name dance] [--start 0] [--end -1]
        [--twist-limit 100]
"""
import argparse
import json
import os
import re
import struct
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
import helper_rules as HR  # noqa: E402

# Sebastian joint -> (BVH joint, Sebastian joint whose position the bone aims at,
#                     BVH joint/end-site the actor's bone aims at)
MAP = {
    "pelvis":     ("Hips",       None,         None),
    "spine_00":   ("Spine",      None,         None),
    "spine_02":   ("Chest",      None,         None),
    "neck_00":    ("Neck",       None,         None),
    "head":       ("Head",       None,         None),
    "l_shoulder": ("Shoulder_L", "l_upperarm", "UpperArm_L"),
    "l_upperarm": ("UpperArm_L", "l_forearm",  "LowerArm_L"),
    "l_forearm":  ("LowerArm_L", "l_hand",     "Hand_L"),
    "l_hand":     ("Hand_L",     None,         None),
    "r_shoulder": ("Shoulder_R", "r_upperarm", "UpperArm_R"),
    "r_upperarm": ("UpperArm_R", "r_forearm",  "LowerArm_R"),
    "r_forearm":  ("LowerArm_R", "r_hand",     "Hand_R"),
    "r_hand":     ("Hand_R",     None,         None),
    "l_thigh":    ("UpperLeg_L", "l_shin",     "LowerLeg_L"),
    "l_shin":     ("LowerLeg_L", "l_foot",     "Foot_L"),
    "l_foot":     ("Foot_L",     None,         None),
    "l_toe":      ("Toes_L",     None,         None),
    "r_thigh":    ("UpperLeg_R", "r_shin",     "LowerLeg_R"),
    "r_shin":     ("LowerLeg_R", "r_foot",     "Foot_R"),
    "r_foot":     ("Foot_R",     None,         None),
    "r_toe":      ("Toes_R",     None,         None),
}
# joints between two mapped joints: (lower mapped joint, upper mapped joint)
BLEND = {"spine_01": ("spine_00", "spine_02"), "neck_01": ("neck_00", "head")}
# (joint, its parent twist helper, forearm): held rigid on the forearm.  The
# rolled shirt cuff has no expression record, so it stays a direct child of the
# forearm; this block is kept for the older inferred hierarchy.
HOLD = [("l_sleeve", "l_sup_forearm_00", "l_forearm"),
        ("r_sleeve", "r_sup_forearm_00", "r_forearm")]
# The limb helpers are driven by the parsed `expressions` table in
# `pl/pl0000.md6` (and the coat `pl0000.bmn` variant), not by hand-tuned
# FOLLOW/TWIST constants.  `helper_rules.py` supplies the rule and the
# fractional twist/swing decomposition; the table's coefficients are used
# verbatim.
# Soft limit on the hand's twist about the forearm axis, degrees from the bind
# pose (limit * tanh(t / limit)).  The mocap puts all forearm roll on the
# hand (-71 to +80 deg from bind with the anatomical arm mapping); this only
# guards against larger turns in other clips.  0 disables.
TWIST_LIMIT = 100.0
# Actor foot heights (cm above his standing height) treated as floor contact
CONTACT_CM = 2.0
# Natural wrist range (degrees from the bind pose), soft-limited the same way:
# flexion (toward the palm), extension, radial (thumb side), ulnar deviation.
WRIST_LIMITS = {"flex": 75.0, "ext": 65.0, "radial": 20.0, "ulnar": 35.0}


# ----------------------------------------------------------------------- math
def rot_axis(axis, deg):
    """Rotation matrices about a principal axis for an array of angles."""
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    m = np.zeros(a.shape + (3, 3))
    i, j = {"X": (1, 2), "Y": (2, 0), "Z": (0, 1)}[axis]
    k = 3 - i - j
    m[..., k, k] = 1
    m[..., i, i] = c
    m[..., j, j] = c
    m[..., i, j] = -s
    m[..., j, i] = s
    return m


def soft(x, lo, hi):
    """Soft limit to [-lo, hi] degrees: lim * tanh(x / lim) on each side."""
    return np.where(x >= 0, hi * np.tanh(x / hi), lo * np.tanh(x / lo))


def axis_angle_mat(v):
    """Rotation matrices from rotation vectors (F, 3), radians."""
    a = np.linalg.norm(v, axis=1)
    k = v / np.maximum(a, 1e-12)[:, None]
    q = np.concatenate([np.sin(a / 2)[:, None] * k, np.cos(a / 2)[:, None]], axis=1)
    return quat_to_mat(q)


def limit_wrist(Wf, Wh, rel0, long, flex, twist_limit, lim):
    """Hand world rotations with the wrist (hand vs forearm, change since the
    bind pose, in the hand's bind frame) split into swing and twist about the
    hand's long axis; the swing into flexion (about `flex`, the finger-curl
    axis) and deviation (about the palm normal, flex x long, + = radial), each
    soft-limited to WRIST_LIMITS, the twist to twist_limit."""
    nrm = np.cross(flex, long)
    D = np.einsum("fji,fjk->fik", Wf, Wh) @ rel0.T
    Dh = np.einsum("ji,fjk,kl->fil", rel0, D, rel0)
    q = mat_to_quat(Dh)
    q[q[:, 3] < 0] *= -1
    tw = np.concatenate([(q[:, :3] @ long)[:, None] * long, q[:, 3:]], axis=1)
    tw /= np.linalg.norm(tw, axis=1, keepdims=True)
    ta = np.degrees(2 * np.arctan2(tw[:, :3] @ long, tw[:, 3]))
    sw = Dh @ quat_to_mat(tw * [-1, -1, -1, 1])           # Dh = swing . twist
    sq = mat_to_quat(sw)
    sq[sq[:, 3] < 0] *= -1
    n = np.linalg.norm(sq[:, :3], axis=1)
    sv = np.degrees(2 * np.arctan2(n, sq[:, 3]))[:, None] * sq[:, :3] / np.maximum(n, 1e-12)[:, None]
    fl = soft(sv @ flex, lim["ext"], lim["flex"])
    dv = soft(sv @ nrm, lim["ulnar"], lim["radial"])
    if twist_limit > 0:
        ta = twist_limit * np.tanh(ta / twist_limit)
    sw = axis_angle_mat(np.radians(fl[:, None] * flex + dv[:, None] * nrm))
    twm = axis_angle_mat(np.radians(ta)[:, None] * long)
    Dh = sw @ twm
    D = np.einsum("ij,fjk,lk->fil", rel0, Dh, rel0)
    return Wf @ D @ rel0


def swing(a, b):
    """Shortest rotation taking direction a onto direction b."""
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if c < -0.999999:
        p = np.cross(a, [1, 0, 0])
        if np.linalg.norm(p) < 1e-6:
            p = np.cross(a, [0, 1, 0])
        p /= np.linalg.norm(p)
        return 2 * np.outer(p, p) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def frame(left, up):
    """Orthonormal frame (columns left', up, forward) from left and up."""
    u = up / np.linalg.norm(up)
    l = left - np.dot(left, u) * u
    l /= np.linalg.norm(l)
    return np.stack([l, u, np.cross(l, u)], axis=1)


def mat_to_quat(m):
    """Rotation matrices (..., 3, 3) to quaternions (..., 4) as x, y, z, w."""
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
            q[n] = [(r[0, 2] + r[2, 0]) / s, (r[1, 2] + r[2, 1]) / s, 0.25 * s,
                    (r[1, 0] - r[0, 1]) / s]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return q.reshape(shp + (4,))


def quat_to_mat(q):
    x, y, z, w = np.moveaxis(np.asarray(q), -1, 0)
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1),
    ], -2)


def slerp_half(a, b):
    """Halfway rotation between two arrays of rotation matrices."""
    qa, qb = mat_to_quat(a), mat_to_quat(b)
    d = np.sum(qa * qb, axis=-1, keepdims=True)
    qb = np.where(d < 0, -qb, qb)
    q = qa + qb
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    return quat_to_mat(q)


def continuous(q):
    """Flip quaternion signs so consecutive keys take the short way."""
    q = q.copy()
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0:
            q[i] = -q[i]
    return q


# ------------------------------------------------------------------------ BVH
def read_bvh(path):
    """Joints (name, parent, offset, channels), end sites, frames, frame time."""
    text = open(path, encoding="utf-8", errors="replace").read()
    head, motion = re.split(r"\bMOTION\b", text, maxsplit=1)
    tok = head.split()
    joints, ends, stack, i = [], {}, [], 0
    while i < len(tok):
        t = tok[i]
        if t in ("ROOT", "JOINT"):
            joints.append({"name": tok[i + 1], "parent": stack[-1] if stack else -1})
            i += 2
        elif t == "End":
            ends[joints[stack[-1]]["name"] + "/end"] = {"parent": stack[-1]}
            i += 2
            stack.append(None)
            continue
        elif t == "{":
            if not stack or stack[-1] is not None or tok[i - 2] != "End":
                stack.append(len(joints) - 1)
            i += 1
            continue
        elif t == "}":
            stack.pop()
            i += 1
            continue
        elif t == "OFFSET":
            v = np.array(list(map(float, tok[i + 1:i + 4])))
            if stack and stack[-1] is None:
                list(ends.values())[-1]["offset"] = v
            else:
                joints[-1]["offset"] = v
            i += 4
            continue
        elif t == "CHANNELS":
            n = int(tok[i + 1])
            joints[-1]["channels"] = tok[i + 2:i + 2 + n]
            i += 2 + n
            continue
        else:
            i += 1
    lines = motion.strip().splitlines()
    nframes = int(lines[0].split(":")[1])
    ftime = float(lines[1].split(":")[1])
    data = np.array([list(map(float, l.split())) for l in lines[2:2 + nframes]])
    return joints, ends, data, ftime


def bvh_fk(joints, ends, data):
    """World rotations (F, 3, 3) and positions (F, 3) per joint and end site."""
    F = len(data)
    rot, pos, col = {}, {}, 0
    for j in joints:
        ch = j.get("channels", [])
        vals = data[:, col:col + len(ch)]
        col += len(ch)
        t = np.tile(j["offset"], (F, 1))
        r = np.tile(np.eye(3), (F, 1, 1))
        for k, c in enumerate(ch):
            if c.endswith("position"):
                t[:, "XYZ".index(c[0])] = vals[:, k]
        for k, c in enumerate(ch):
            if c.endswith("rotation"):
                r = r @ rot_axis(c[0], vals[:, k])
        if j["parent"] < 0:
            rot[j["name"]], pos[j["name"]] = r, t
        else:
            pn = joints[j["parent"]]["name"]
            pos[j["name"]] = pos[pn] + np.einsum("fij,fj->fi", rot[pn], t)
            rot[j["name"]] = rot[pn] @ r
    for name, e in ends.items():
        pn = joints[e["parent"]]["name"]
        pos[name] = pos[pn] + np.einsum("fij,j->fi", rot[pn], e["offset"])
    return rot, pos


def calibration_frame(brot, bpos):
    """The frame where the actor stands most neutrally.

    The head has nothing to aim at (the BVH end sites have zero length), so
    whatever head angle the actor has in the calibration frame becomes
    Sebastian's neutral.  Pick the frame with the smallest trunk lean plus
    head-to-chest bend, among frames where both feet are near the floor.
    """
    trunk = bpos["Neck"] - bpos["Hips"]
    trunk = trunk / np.linalg.norm(trunk, axis=1, keepdims=True)
    lean = np.degrees(np.arccos(np.clip(trunk[:, 1], -1, 1)))
    hx, cx = brot["Head"][:, :, 0], brot["Chest"][:, :, 0]
    bend = np.degrees(np.arccos(np.clip(np.sum(hx * cx, axis=1), -1, 1)))
    feet = np.maximum(bpos["Foot_L"][:, 1], bpos["Foot_R"][:, 1])
    low = np.minimum(bpos["Foot_L"][:, 1], bpos["Foot_R"][:, 1])
    grounded = feet - np.percentile(low, 5) < 4.0
    score = lean + bend + np.where(grounded, 0.0, 1e3)
    return int(np.argmin(score))


# ------------------------------------------------------------------------ glb
_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16,
       5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_accessor(js, binary, k):
    acc = js["accessors"][k]
    bv = js["bufferViews"][acc["bufferView"]]
    dt = np.dtype(_CT[acc["componentType"]])
    n = _NC[acc["type"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", dt.itemsize * n)
    raw = np.frombuffer(bytes(binary[start:start + stride * acc["count"]]), np.uint8)
    raw = raw.reshape(acc["count"], stride)[:, :dt.itemsize * n]
    out = raw.copy().view(dt).reshape(acc["count"], n).astype(np.float64)
    if acc.get("normalized") and dt.kind == "u":
        out /= np.iinfo(dt).max
    return out


def sole_points(js, binary, idx, R, P, band=0.015, keep=64):
    """Bottom-of-shoe vertices of the body mesh, as offsets in their foot/toe joint's frame.

    A vertex belongs to the joint that carries most of its weight; the sole is
    every such vertex within `band` of that foot's lowest point in the bind
    pose (the skinned mesh's bind pose is its stored positions).
    """
    feet = {idx[n]: n for n in ("l_foot", "l_toe", "r_foot", "r_toe")}
    out = {}
    for n in js["nodes"]:
        if "skin" not in n or "mesh" not in n:
            continue
        sj = js["skins"][n["skin"]]["joints"]
        for prim in js["meshes"][n["mesh"]]["primitives"]:
            at = prim["attributes"]
            if "JOINTS_0" not in at:
                continue
            v = read_accessor(js, binary, at["POSITION"])
            jn = read_accessor(js, binary, at["JOINTS_0"]).astype(int)
            wt = read_accessor(js, binary, at["WEIGHTS_0"])
            dom = np.array(sj)[jn[np.arange(len(jn)), wt.argmax(1)]]
            for node in feet:
                sel = v[dom == node]
                if len(sel):
                    out.setdefault(node, []).append(sel)
    pts = {}
    for side in "lr":
        ids = [idx[f"{side}_foot"], idx[f"{side}_toe"]]
        low = min(np.concatenate(out[i])[:, 1].min() for i in ids if i in out)
        for i in ids:
            if i not in out:
                continue
            sel = np.concatenate(out[i])
            sel = sel[sel[:, 1] < low + band]
            if len(sel) > keep:
                sel = sel[np.linspace(0, len(sel) - 1, keep).astype(int)]
            if len(sel):
                pts[i] = (R(i).T @ (sel - P(i)).T).T
    return pts
def read_glb(path):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[12:16])[0]
    js = json.loads(d[20:20 + n])
    off = 20 + n
    blen = struct.unpack("<I", d[off:off + 4])[0]
    return js, bytearray(d[off + 8:off + 8 + blen])


def write_glb(path, js, binary):
    while len(binary) % 4:
        binary += b"\0"
    js["buffers"][0]["byteLength"] = len(binary)
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * ((4 - len(j) % 4) % 4)
    total = 12 + 8 + len(j) + 8 + len(binary)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(j), 0x4E4F534A) + j)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def node_local(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    if "rotation" in n:
        m[:3, :3] = quat_to_mat(np.array(n["rotation"]))
    if "scale" in n:
        m[:3, :3] = m[:3, :3] @ np.diag(n["scale"])
    if "translation" in n:
        m[:3, 3] = n["translation"]
    return m


def decompose(m):
    t = m[:3, 3].copy()
    s = np.linalg.norm(m[:3, :3], axis=0)
    r = m[:3, :3] / s
    if np.linalg.det(r) < 0:
        s[0], r[:, 0] = -s[0], -r[:, 0]
    return t, mat_to_quat(r), s


# ----------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("bvh")
    stored = config.OUT / "sebastian_rigged_stored.glb"   # the exporter's default (game's stored hierarchy)
    ap.add_argument("--glb", default=str(stored if stored.exists() else config.OUT / "sebastian_rigged.glb"),
                    help="rigged model (default: out/sebastian_rigged_stored.glb, else out/sebastian_rigged.glb)")
    ap.add_argument("--out", default=str(config.OUT / "sebastian_dance.glb"))
    ap.add_argument("--name", default="dance")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=-1)
    ap.add_argument("--twist-limit", type=float, default=TWIST_LIMIT,
                    help=f"soft limit on the hand's twist in degrees, 0 = off (default {TWIST_LIMIT:g})")
    ap.add_argument("--rule-mapping", choices=["twist_swing", "swing_twist"],
                    default="twist_swing",
                    help="helper scale reading: s0 = twist (default) or s0 = swing")
    ap.add_argument("--rule-compose", choices=["sw_tw", "tw_sw"], default="tw_sw",
                    help="helper rotation composition: twist*swing (default) or swing*twist")
    ap.add_argument("--calib", type=int, default=-1,
                    help="calibration frame (default: the most upright, head-level frame)")
    a = ap.parse_args()

    joints, ends, data, ftime = read_bvh(a.bvh)
    data = data[a.start:(a.end if a.end > 0 else None)]
    F = len(data)
    brot, bpos = bvh_fk(joints, ends, data)
    print(f"BVH: {len(joints)} joints, {F} frames, {1 / ftime:.1f} fps, {F * ftime:.1f} s")
    c0 = a.calib if a.calib >= 0 else calibration_frame(brot, bpos)
    print(f"calibration frame {c0} ({c0 * ftime:.2f} s)")

    js, binary = read_glb(a.glb)
    nodes = js["nodes"]
    idx = {n.get("name"): i for i, n in enumerate(nodes)}
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    local = [node_local(n) for n in nodes]
    world = [None] * len(nodes)

    def wm(i):
        if world[i] is None:
            world[i] = (wm(parent[i]) if i in parent else np.eye(4)) @ local[i]
        return world[i]

    def R(i):
        m = wm(i)[:3, :3]
        return m / np.linalg.norm(m, axis=0)

    def P(i):
        return wm(i)[:3, 3]

    up = np.array([0.0, 1.0, 0.0])
    # --- global alignment BVH world -> glb world
    left_b = bpos["UpperLeg_L"][c0] - bpos["UpperLeg_R"][c0]
    left_s = P(idx["l_thigh"]) - P(idx["r_thigh"])
    G = frame(left_s, up) @ frame(left_b, up).T

    def legb(side):
        return sum(np.linalg.norm(bpos[b][c0] - bpos[c][c0]) for b, c in
                   ((f"UpperLeg_{side}", f"LowerLeg_{side}"), (f"LowerLeg_{side}", f"Foot_{side}")))

    def legs(side):
        return sum(np.linalg.norm(P(idx[b]) - P(idx[c])) for b, c in
                   ((f"{side}_thigh", f"{side}_shin"), (f"{side}_shin", f"{side}_foot")))

    scale = (legs("l") + legs("r")) / (legb("L") + legb("R"))
    print(f"scale {scale:.5f} glb units per cm (actor leg {legb('L'):.1f} cm)")
    gpos = {k: scale * (v @ G.T) for k, v in bpos.items()}
    grot = {k: G @ v @ G.T for k, v in brot.items()}

    # --- calibration: pose Sebastian to match frame c0 (parent first)
    calib = {}          # node index -> calibrated world rotation (3x3)
    cpos = {}           # node index -> calibrated world position

    def calibrate(i, Rp, Pp):
        # position of this node under the calibrated parent
        bind_off = R(parent[i]).T @ (P(i) - P(parent[i])) if i in parent else P(i)
        p = Pp + Rp @ bind_off if i in parent else P(i)
        r = Rp @ (R(parent[i]).T @ R(i)) if i in parent else R(i)
        name = nodes[i].get("name")
        if name in MAP and MAP[name][1]:
            tgt_s, tgt_b = MAP[name][1], MAP[name][2]
            v_bind = R(i).T @ (P(idx[tgt_s]) - P(i))
            cur = r @ v_bind
            want = gpos[tgt_b][c0] - gpos[MAP[name][0]][c0]
            r = swing(cur, want) @ r
        calib[i], cpos[i] = r, p
        for c in nodes[i].get("children", []):
            if "mesh" not in nodes[c]:
                calibrate(c, r, p)

    root = idx["sebastian_rig"]
    calibrate(root, np.eye(3), np.zeros(3))

    # --- per-frame world rotations of mapped and blended joints
    delta = {}
    for sname, (bname, _, _) in MAP.items():
        delta[sname] = grot[bname] @ grot[bname][c0].T
    for sname, (lo, hi) in BLEND.items():
        delta[sname] = slerp_half(delta[lo], delta[hi])
    wrot = {idx[s]: delta[s] @ calib[idx[s]] for s in delta}
    # Arms by anatomical frames.  The BVH elbow is a pure hinge about the
    # LowerArm's -Y (rest pose: arms along +-X, palms down), Sebastian's about
    # his forearm's +Y (+ = flexion).  Upper arm and forearm are mapped by
    # (bone direction, elbow hinge), so the elbow bends in his own hinge plane
    # (aiming the bones alone left the roll at bind and bent the left elbow up
    # to 38 deg out of plane).  The hand is mapped by (long axis, wrist flexion
    # axis): the actor's flexion axis is long x palm normal (-Y); Sebastian's is
    # the finger-curl axis (middle_00 local +Z, toward the palm).  In both
    # rests that axis sits ~90 deg (88-92) round the forearm from the elbow
    # hinge, so the actor's rest pronation matches his bind.  This replaces
    # copying the hand's change since the calibration frame, which carried the
    # actor's 11-18 deg bend and 50-70 deg turn at that frame and swapped
    # flexion into sideways bending.  The wrist is then soft-limited to a
    # natural range (WRIST_LIMITS, --twist-limit).
    names = [j["name"] for j in joints]

    def frame3(d, h):
        d = d / np.linalg.norm(d)
        h = h - d * (d @ h)
        h /= np.linalg.norm(h)
        return np.stack([d, h, np.cross(d, h)], 1)

    for sd, S in (("l", "L"), ("r", "R")):
        xs = np.sign(joints[names.index(f"Hand_{S}")]["offset"][0])
        ua, fa, hd = idx[f"{sd}_upperarm"], idx[f"{sd}_forearm"], idx[f"{sd}_hand"]
        hinge_w = R(fa)[:, 1]
        A = frame3(np.array([xs, 0.0, 0.0]), np.array([0.0, -1.0, 0.0]))
        for i, b, tgt in ((ua, f"UpperArm_{S}", fa), (fa, f"LowerArm_{S}", hd)):
            Sf = frame3(R(i).T @ (P(tgt) - P(i)), R(i).T @ hinge_w)
            wrot[i] = grot[b] @ G @ A @ Sf.T
        long = R(hd).T @ (P(idx[f"{sd}_middle_00"]) - P(hd))
        long /= np.linalg.norm(long)
        flex = R(hd).T @ R(idx[f"{sd}_middle_00"])[:, 2]
        Sh = frame3(long, flex)
        La = np.array([xs, 0.0, 0.0])
        Ah = frame3(La, np.cross(La, [0.0, -1.0, 0.0]))
        wrot[hd] = grot[f"Hand_{S}"] @ G @ Ah @ Sh.T
        wrot[hd] = limit_wrist(wrot[fa], wrot[hd], R(fa).T @ R(hd), Sh[:, 0], Sh[:, 1],
                               a.twist_limit, WRIST_LIMITS)

    # Legs by anatomical frames as well.  The BVH knee is a pure hinge about
    # the LowerLeg's +Y (+ = flexion; rest pose: legs along +-X), Sebastian's
    # about his shin's +Y.  Thigh and shin are mapped by (bone direction, knee
    # hinge), the foot by (ankle-to-toe direction, the same lateral axis).
    # Aim-only calibration left the leg roll at bind, and the feet kept the
    # bind pose at the calibration frame although the actor's right foot is
    # turned ~26 deg there, so Sebastian's right foot pointed inwards for the
    # whole clip.  The actor's ankle-to-toe segment slopes down more steeply
    # than Sebastian's foot -> toe, so each foot gets one fixed pitch
    # correction about the lateral axis, chosen so the foot is as flat as in
    # the bind pose at the calibration frame (the actor stands flat there).
    # The toes follow the actor's toe bend relative to the foot.
    for sd, S in (("l", "L"), ("r", "R")):
        xs = np.sign(joints[names.index(f"LowerLeg_{S}")]["offset"][0])
        th, sh, ft, to = (idx[f"{sd}_thigh"], idx[f"{sd}_shin"], idx[f"{sd}_foot"],
                          idx[f"{sd}_toe"])
        hinge_w = R(sh)[:, 1]
        A = frame3(np.array([xs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]))
        for i, b, tgt in ((th, f"UpperLeg_{S}", sh), (sh, f"LowerLeg_{S}", ft)):
            Sf = frame3(R(i).T @ (P(tgt) - P(i)), R(i).T @ hinge_w)
            wrot[i] = grot[b] @ G @ A @ Sf.T
        Sft = frame3(R(ft).T @ (P(to) - P(ft)), R(ft).T @ hinge_w)
        Wft = grot[f"Foot_{S}"] @ G @ A @ Sft.T
        # pitch correction about the foot's lateral axis (its local Sft[:, 1])
        lat = Sft[:, 1]
        toe_l = R(ft).T @ (P(to) - P(ft))
        def elev(W):
            v = W @ toe_l
            return np.degrees(np.arcsin(v[..., 1] / np.linalg.norm(v, axis=-1)))
        want = elev(R(ft))
        phis = np.radians(np.arange(-90.0, 90.01, 0.25))
        cand = [elev(Wft[c0] @ axis_angle_mat((p * lat)[None])[0]) for p in phis]
        phi = phis[int(np.argmin(np.abs(np.array(cand) - want)))]
        Rphi = axis_angle_mat((phi * lat)[None])[0]
        wrot[ft] = Wft @ Rphi
        print(f"{sd}_foot: pitch correction {np.degrees(phi):+.1f} deg")
        # toes: the actor's toe bend since the calibration frame, in the foot's axes
        Lt = np.einsum("fji,fjk->fik", brot[f"Foot_{S}"], brot[f"Toes_{S}"])
        Dt = Lt @ Lt[c0].T
        Mfa = Rphi.T @ Sft @ A.T            # actor foot-local axes -> Sebastian foot-local
        Ds = np.einsum("ij,fjk,lk->fil", Mfa, Dt, Mfa)
        wrot[to] = wrot[ft] @ Ds @ (R(ft).T @ R(to))

    # Animated set: mapped/blended joints plus every joint on the path from
    # them to the root (their world rotation must be known per frame).
    def wrot_of(i):
        if i in wrot:
            return wrot[i]
        rp = wrot_of(parent[i]) if i in parent else np.tile(np.eye(3), (F, 1, 1))
        lr = R(parent[i]).T @ R(i) if i in parent else R(i)
        wrot[i] = rp @ lr
        return wrot[i]

    animated = [idx[s] for s in delta]
    local_q = {}
    for i in animated:
        rp = wrot_of(parent[i])
        local_q[i] = continuous(mat_to_quat(np.einsum("fji,fjk->fik", rp, wrot[i])))

    # --- helpers driven by the parsed `expressions` table
    rel_pos = {}

    def pos_rel(i):
        """World position per frame with the pelvis held at its bind position."""
        if i in rel_pos:
            return rel_pos[i]
        if i == idx["pelvis"] or i not in parent:
            rel_pos[i] = np.tile(P(i), (F, 1))
        else:
            pa = parent[i]
            off = R(pa).T @ (P(i) - P(pa))
            rel_pos[i] = pos_rel(pa) + np.einsum("fij,j->fi", wrot_of(pa), off)
        return rel_pos[i]

    local_t = {}
    tables = HR.load_tables()
    by_helper = {r.helper: r for r in tables.get("coat", {}).get("rules", [])}
    by_helper.update({r.helper: r for r in tables.get("body", {}).get("rules", [])})
    applied = 0
    for rule in by_helper.values():
        if rule.helper not in idx or rule.joint_ref not in idx:
            continue
        h, f = idx[rule.helper], idx[rule.joint_ref]
        pf, ph = parent[f], parent[h]
        Lf_bind = R(pf).T @ R(f)
        Lf_now = np.einsum("fji,fjk->fik", wrot_of(pf), wrot_of(f))
        delta = Lf_now @ Lf_bind.T
        C = R(h).T @ R(pf)
        axis_world = P(f) - P(pf)
        axis_world /= np.linalg.norm(axis_world)
        axis_h = R(h).T @ axis_world
        Q, _q = HR.scale_rule(delta, C, axis_h, rule.s0, rule.s1,
                               a.rule_mapping, a.rule_compose)
        B = R(ph).T @ R(h)
        Wh = np.einsum("fij,fjk->fik", wrot_of(ph), B @ Q)
        wrot[h] = Wh
        local_q[h] = continuous(mat_to_quat(np.einsum("fji,fjk->fik", wrot_of(ph), Wh)))
        applied += 1
    print("helper table: %d parsed rules, %d applied to this rig"
          % (len(by_helper), applied))

    # The rolled shirt cuff has no expression record.  In the stored hierarchy
    # it is already a direct child of the forearm; the old HOLD path is kept for
    # the inferred hierarchy, where it hung off sup_forearm_00.
    def on_forearm(i, f):
        """Position of joint i held at its bind placement on joint f."""
        return pos_rel(f) + np.einsum("fij,j->fi", wrot_of(f), R(f).T @ (P(i) - P(f)))

    for cname, pname, fname in HOLD:
        c, f = idx[cname], idx[fname]
        pa = parent[c]
        if pa == f:
            continue        # stored hierarchy: already rigid with the forearm
        Wf, Wp = wrot_of(f), wrot_of(pa)
        Wc = Wf @ (R(f).T @ R(c))
        wrot[c] = Wc
        local_q[c] = continuous(mat_to_quat(np.einsum("fji,fjk->fik", Wp, Wc)))
        sc = np.linalg.norm(wm(pa)[:3, :3], axis=0)[0]
        local_t[c] = np.einsum("fji,fj->fi", Wp, on_forearm(c, f) - on_forearm(pa, f)) / sc

    # --- pelvis translation (world delta since calibration -> parent local)
    pel = idx["pelvis"]
    hips = gpos["Hips"] - gpos["Hips"][c0]
    hips[:, [0, 2]] = gpos["Hips"][:, [0, 2]] - gpos["Hips"][:, [0, 2]].mean(0)  # path centred on his spot
    pinv = np.linalg.inv(wm(parent[pel]))

    def pelvis_track(world_delta):
        wp = P(pel) + world_delta
        return (np.c_[wp, np.ones(F)] @ pinv.T)[:, :3]

    # --- floor contact: Sebastian's sole points vs the actor's lowest foot point
    soles = sole_points(js, binary, idx, R, P)          # node -> (k, 3) local offsets

    def sole_height(world_delta):
        lows = []
        for i, pts in soles.items():
            pw_ = pos_rel(i) + world_delta
            w_ = wrot_of(i)
            lows.append((pw_[:, 1:2] + np.einsum("fj,kj->fk", w_[:, 1, :], pts)).min(1))
        return np.min(np.stack(lows), axis=0)

    act = np.min(np.stack([bpos[n][:, 1] for n in ("Foot_L", "Foot_R", "Toes_L", "Toes_R")]), axis=0)
    # The actor's lowest foot *joint* (ankle or ball, not the sole) rises a
    # little whenever he rolls a planted foot; following it made Sebastian
    # hover ~1 cm.  Heights within CONTACT_CM of standing count as contact
    # (0); above that he lifts by the excess, so jumps survive.  The target is
    # smoothed (~0.2 s), not the correction, so a planted sole stays on y = 0
    # (the mesh's floor, where the viewer puts the room floor).
    act_cm = act - np.percentile(act, 5)
    lift = scale * np.maximum(act_cm - CONTACT_CM, 0.0)
    w = max(1, int(round(0.1 / ftime)))
    ker = np.ones(2 * w + 1) / (2 * w + 1)
    lift = np.convolve(np.pad(lift, w, mode="edge"), ker, mode="valid")

    def ground(world_delta):
        """Shift vertically so Sebastian's lower sole is on the floor, or lifted with the actor."""
        fix = lift - sole_height(world_delta)
        d = world_delta.copy()
        d[:, 1] += fix
        return d, float(np.max(np.abs(fix)))

    travel, fix_t = ground(hips)
    inplace = hips.copy()
    inplace[:, [0, 2]] = 0.0
    inplace, fix_i = ground(inplace)
    print(f"root travel {np.ptp(hips[:, 0]):.2f} x {np.ptp(hips[:, 2]):.2f} glb units; "
          f"floor correction up to {fix_t:.3f}")

    # --- decompose every joint node into TRS (animated nodes must not use matrix)
    for i, n in enumerate(nodes):
        if "matrix" in n:
            t, q, s = decompose(local[i])
            del n["matrix"]
            n["translation"] = [float(x) for x in t]
            n["rotation"] = [float(x) for x in q]
            n["scale"] = [float(x) for x in s]

    # --- write animation data
    def add(arr, typ, minmax=False):
        arr = np.ascontiguousarray(arr, dtype=np.float32)
        while len(binary) % 4:
            binary.append(0)
        js["bufferViews"].append({"buffer": 0, "byteOffset": len(binary),
                                  "byteLength": arr.nbytes})
        binary.extend(arr.tobytes())
        acc = {"bufferView": len(js["bufferViews"]) - 1, "componentType": 5126,
               "count": len(arr), "type": typ}
        if minmax:
            acc["min"] = [float(x) for x in np.atleast_1d(arr.min(0))]
            acc["max"] = [float(x) for x in np.atleast_1d(arr.max(0))]
        js["accessors"].append(acc)
        return len(js["accessors"]) - 1

    times = add(np.arange(F) * ftime, "SCALAR", minmax=True)
    rot_acc = {i: add(q, "VEC4") for i, q in local_q.items()}
    tr_acc = {i: add(t, "VEC3") for i, t in local_t.items()}
    js["animations"] = []
    for name, track in ((a.name, travel), (a.name + "_inplace", inplace)):
        samplers, channels = [], []
        for i, acc in rot_acc.items():
            samplers.append({"input": times, "output": acc, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1,
                             "target": {"node": i, "path": "rotation"}})
        for i, acc in tr_acc.items():
            samplers.append({"input": times, "output": acc, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1,
                             "target": {"node": i, "path": "translation"}})
        samplers.append({"input": times, "output": add(pelvis_track(track), "VEC3"),
                         "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1,
                         "target": {"node": pel, "path": "translation"}})
        js["animations"].append({"name": name, "samplers": samplers, "channels": channels})
    js.setdefault("extras", {})["tew_motion"] = {
        "source": os.path.basename(a.bvh), "frames": F, "fps": round(1 / ftime, 3),
        "clips": [a.name, a.name + "_inplace"]}
    write_glb(a.out, js, binary)
    print(f"wrote {a.out}: {len(rot_acc)} rotation tracks + pelvis translation, "
          f"clips {a.name!r} and {a.name + '_inplace'!r}")


if __name__ == "__main__":
    main()
