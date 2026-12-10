"""Offline bind / posed / face renders (needs Pillow; imported lazily)."""
import math
from pathlib import Path

import numpy as np

from . import rig
from .formats import mp
from .util import Fail, out_dir

COLORS = [
    (214, 178, 158), (205, 205, 215), (32, 24, 20), (120, 96, 88),
    (58, 58, 62), (150, 160, 200), (54, 42, 34), (92, 84, 72),
    (66, 80, 106), (58, 68, 54), (140, 140, 146), (170, 140, 140),
]


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        return Image, ImageDraw
    except Exception:
        raise Fail("render needs Pillow (pip install pillow)", code=6)


def _rot(axis, deg):
    a = math.radians(deg)
    x, y, z = np.asarray(axis, float) / (np.linalg.norm(axis) + 1e-12)
    c, s = math.cos(a), math.sin(a)
    out = np.eye(4)
    out[:3, :3] = [[c + x * x * (1 - c), x * y * (1 - c) - z * s,
                    x * z * (1 - c) + y * s],
                   [y * x * (1 - c) + z * s, c + y * y * (1 - c),
                    y * z * (1 - c) - x * s],
                   [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s,
                    c + z * z * (1 - c)]]
    return out


def _ibm4(m):
    out = np.eye(4)
    out[:3, 0] = [m[0], m[4], m[8]]
    out[:3, 1] = [m[1], m[5], m[9]]
    out[:3, 2] = [m[2], m[6], m[10]]
    out[:3, 3] = [m[3], m[7], m[11]]
    return out


def skin_mats(lay, pose):
    ib = [_ibm4(m) for m in lay["ibms"]]
    world = [np.linalg.inv(m) for m in ib]
    local = [None] * lay["n"]
    for i in range(lay["n"]):
        p = lay["parents"][i]
        local[i] = world[i] if p < 0 else np.linalg.inv(world[p]) @ world[i]
    posed = [None] * lay["n"]
    for i in range(lay["n"]):
        nm = lay["names"][i]
        p = lay["parents"][i]
        w = local[i] if p < 0 else posed[p] @ local[i]
        if nm in pose:
            axis, deg = pose[nm]
            rb = world[i][:3, :3]
            rl = np.eye(4)
            rl[:3, :3] = rb.T @ _rot(axis, deg)[:3, :3] @ rb
            w = w @ rl
        posed[i] = w
    return [posed[i] @ ib[i] for i in range(lay["n"])]


def _weights(b):
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    return ((1 - l) * (1 - h), (1 - l) * h, l * (1 - h), l * h)


def _posed(s, lay, mats, id2slot):
    v = np.array([x[:3] for x in s.verts], dtype=float)
    out = np.zeros_like(v)
    for k in range(len(v)):
        acc = np.zeros(4)
        for jid, wt in zip(s.joints[k], _weights(s.skin_raw[k])):
            if wt <= 0:
                continue
            slot = id2slot.get(int(jid))
            if slot is None:
                continue
            acc += wt * (mats[slot] @ np.append(v[k], 1.0))
        out[k] = acc[:3]
    return out


def _project(p, view):
    if view == "front":
        return np.stack([-p[:, 1], p[:, 2]], axis=1), p[:, 0]
    if view == "back":
        return np.stack([p[:, 1], p[:, 2]], axis=1), -p[:, 0]
    return np.stack([p[:, 0], p[:, 2]], axis=1), p[:, 1]


def _collect(subs, lay, mats, id2slot, view):
    xy, dep, sh, col = [], [], [], []
    for i, s in enumerate(subs):
        pos = _posed(s, lay, mats, id2slot)
        idx = np.array(s.indices, dtype=np.int64).reshape(-1, 3)
        if not len(idx):
            continue
        p3 = pos[idx]
        n = np.cross(p3[:, 1] - p3[:, 0], p3[:, 2] - p3[:, 0])
        ln = np.linalg.norm(n, axis=1)
        keep = ln > 1e-9
        n = -n[keep] / ln[keep, None]
        p3 = p3[keep]
        if not len(p3):
            continue
        sh.append(np.clip(n @ np.array([-0.35, -0.55, 0.76]), 0, 1))
        q, d = _project(p3.reshape(-1, 3), view)
        xy.append(q.reshape(-1, 3, 2))
        dep.append(d.reshape(-1, 3).mean(axis=1))
        col.append(np.tile(np.array(COLORS[i % len(COLORS)], float),
                           (len(p3), 1)))
    return (np.concatenate(xy), np.concatenate(dep), np.concatenate(sh),
            np.concatenate(col))


def _paint(data, box, w, label, path):
    Image, ImageDraw = _pil()
    xy, dep, sh, col = data
    x0, x1, y0, y1 = box
    h = max(120, min(int(w * (y1 - y0) / max(1e-6, x1 - x0)), 900))
    img = Image.new("RGB", (w * 2, h * 2), (18, 18, 20))
    dr = ImageDraw.Draw(img)
    for i in np.argsort(dep):
        pts = [((p[0] - x0) / (x1 - x0) * w * 2,
                (y1 - p[1]) / (y1 - y0) * h * 2) for p in xy[i]]
        c = tuple(int(min(255, v * (0.34 + 0.66 * sh[i]))) for v in col[i])
        dr.polygon(pts, fill=c)
    img = img.resize((w, h), Image.LANCZOS)
    out = Image.new("RGB", (w, h + 20), (18, 18, 20))
    out.paste(img, (0, 20))
    ImageDraw.Draw(out).text((6, 4), label, fill=(215, 215, 215))
    out.save(path)


def _box(data, pad=3.0):
    pts = data[0].reshape(-1, 2)
    return (pts[:, 0].min() - pad, pts[:, 0].max() + pad,
            pts[:, 1].min() - pad, pts[:, 1].max() + pad)


def run(profile, mesh_path):
    _pil()
    data = Path(mesh_path).read_bytes()
    _, subs = mp.parse(str(mesh_path))
    lay = rig.read_layout(data)
    id2slot = {lay["perm"][s]: s + 1
               for s in range(len(lay["perm"])) if lay["perm"][s]}
    by = {s.name: s for s in subs}
    rename = profile["submeshes"].get("rename") or {}
    order, renamed = [], {}
    for n in profile["submeshes"]["keep"]:
        # the built mesh already carries the rename (e.g. sw_Mesh4 -> m_face),
        # so accept either the source name or the renamed one
        s = by.get(n) or by.get(rename.get(n, n))
        if s is None:
            continue
        order.append(s)
        renamed[rename.get(n, n)] = s
    out = out_dir(profile["profile"]) / "renders"
    out.mkdir(parents=True, exist_ok=True)
    bind = [np.eye(4)] * lay["n"]
    made = []

    for view in ("front", "side", "back"):
        d = _collect(order, lay, bind, id2slot, view)
        p = out / ("bind_%s.png" % view)
        _paint(d, _box(d), 420, "bind %s" % view, p)
        made.append(p)

    poses = profile["render"].get("poses") or {}
    if poses:
        mats = {}
        pj = {}
        if "elbow" in poses:
            e = poses["elbow"]
            pj["elbow %s" % e["joint"]] = {e["joint"]: (e["axis"], e["deg"])}
        if "knee" in poses:
            e = poses["knee"]
            pj["knee %s" % e["joint"]] = {e["joint"]: (e["axis"], e["deg"])}
        if "jaw" in poses:
            e = poses["jaw"]
            pj["jaw"] = {e["joint"]: (e["axis"], e["deg"])}
        if "fingers" in poses:
            e = poses["fingers"]
            pose = {}
            for side, sign in (e.get("axis_sign") or {"l": 1, "r": -1}).items():
                for f in ("thumb", "index", "middle", "ring", "pinky"):
                    for seg in ("01", "02"):
                        nm = "%s_%s_%s" % (side, f, seg)
                        if nm in lay["names"]:
                            pose[nm] = (e.get("axis", [0, 0, 1]), sign * e["deg"])
            pj["fingers"] = pose
        for label, pose in pj.items():
            for view in ("front", "side"):
                b = _collect(order, lay, bind, id2slot, view)
                m = _collect(order, lay, skin_mats(lay, pose), id2slot, view)
                d = (np.concatenate([b[0], m[0]]), np.concatenate([b[1], m[1]]),
                     np.concatenate([b[2], m[2]]), np.concatenate([b[3], m[3]]))
                box = _box((b[0],))
                p = out / ("%s_%s.png" % (label.replace(" ", "_"), view))
                _paint(d, box, 430, "%s %s" % (label, view), p)
                made.append(p)

    close = profile["render"].get("closeup_submeshes") or []
    if close:
        sel = [renamed[n] for n in close if n in renamed]
        if sel:
            d = _collect(sel, lay, bind, id2slot, "front")
            box = _box(d, pad=1.5)
            p = out / "closeup.png"
            _paint(d, box, 560, "closeup", p)
            made.append(p)
    return made
