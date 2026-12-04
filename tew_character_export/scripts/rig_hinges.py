#!/usr/bin/env python3
"""rig_hinges.py -- which of a joint's own bind-frame axes is its hinge?

The pose presets must rotate a joint about its anatomical hinge, and the hinge
has to be an axis of the joint's own frame (the frame the game animates), not a
world axis and not a hand-picked direction.  The joint's frame is the rotation
part of `inverse(IBM)`; its local axes are the columns of that matrix.

For every preset joint this script tries the six candidates `+/-X, +/-Y, +/-Z`
of the joint's own frame, rotates the subtree by 30 deg about each (converted to
world with `R_bind . e`, i.e. exactly what `bone.rotateOnAxis(e, angle)` does in
three.js) and keeps the axis whose movement of a target point does the joint's
job:

    jaw        chin tip moves down              (jaw_tip, -y)
    elbow      hand moves toward the shoulder   (hand)
    knee       foot moves backward and up       (foot, -x +y)
    finger     tip moves toward the palm        (next segment)
    arm down   hand moves down, angle <= 50 deg (hand, -y)

The report prints the axis letter and sign per joint and checks that the
mirrored side uses the same axis.  `rig/hinges.json` holds the table the viewer
uses; the degeneration is reproducible with `python scripts/rig_hinges.py`.

Usage:
    python scripts/rig_hinges.py
    python scripts/rig_hinges.py --glb out/sebastian_rigged_stored.glb \
        --out rig/hinges_stored.json
    python scripts/rig_hinges.py out/sebastian_rigged.glb  # legacy positional form
"""
import argparse
import json
import math
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import validate_character_glb as V  # noqa: E402

TRIAL = 30.0
AXES = ("X", "Y", "Z")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Derive local anatomical hinge presets from a rigged GLB.")
    parser.add_argument("glb_positional", nargs="?",
                        help="GLB path (legacy positional form; relative to the configured work folder)")
    parser.add_argument("--glb", dest="glb_option",
                        help="rigged GLB path (relative to the configured work folder unless absolute)")
    parser.add_argument("--out", dest="out_option",
                        help="hinge JSON output path (default: rig/hinges.json in the configured work folder)")
    args = parser.parse_args(argv)
    if args.glb_positional and args.glb_option:
        parser.error("pass the GLB either positionally or with --glb, not both")
    path = args.glb_option or args.glb_positional or "out/sebastian_rigged.glb"
    path = path if os.path.isabs(path) else str(config.WORK / path)
    j, b = V.load(path)
    node = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    bind = V.node_globals(j)
    pos = {k: bind[i][:3, 3] for k, i in node.items()}

    def kids(root):
        out, stack = [], [root]
        while stack:
            n = stack.pop()
            out.append(n)
            stack.extend(j["nodes"][n].get("children", []))
        return out

    def rotate_about(joint, world_axis, deg):
        g = dict(bind)
        ni = node[joint]
        a = np.asarray(world_axis, float)
        a /= np.linalg.norm(a)
        t = math.radians(deg)
        K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
        R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
        W = np.eye(4)
        W[:3, :3] = R
        piv = bind[ni][:3, 3]
        W[:3, 3] = piv - R @ piv
        for k in kids(ni):
            g[k] = W @ g[k]
        return {k: g[i][:3, 3] for k, i in node.items()}

    def pick(joint, target, desired, deg=TRIAL):
        """best of the joint's own six signed axes for this movement"""
        ni = node[joint]
        R = bind[ni][:3, :3]
        p0 = pos[target]
        best = None
        for k in range(3):
            e = np.zeros(3)
            e[k] = 1.0
            for sgn in (+1, -1):
                world = R @ (e * sgn)
                d = rotate_about(joint, world, deg)[target] - p0
                along = float(np.dot(d, desired))
                side = float(np.linalg.norm(d - along * desired))
                score = along - 0.35 * side
                if best is None or score > best[0]:
                    best = (score, k, sgn, d)
        _, k, sgn, d = best
        local = np.zeros(3)
        local[k] = sgn
        return {"axis": AXES[k], "sign": sgn, "local": [float(x) for x in local],
                "deg": deg, "moved": float(np.linalg.norm(d))}

    out = {"source": os.path.basename(path), "trial_deg": TRIAL, "joints": {}}
    J = out["joints"]

    J["jaw"] = pick("jaw", "jaw_tip", np.array([0, -1.0, 0]))

    for s in ("l", "r"):
        d = pos["%s_shoulder" % s] - pos["%s_hand" % s]
        J["%s_forearm" % s] = pick("%s_forearm" % s, "%s_hand" % s,
                                   d / np.linalg.norm(d))
    for s in ("l", "r"):
        d = np.array([-1.0, 0.35, 0.0])
        J["%s_shin" % s] = pick("%s_shin" % s, "%s_foot" % s, d / np.linalg.norm(d))
    # fingers: the hinge is the knuckle line; pick the joint axis closest to it
    # and the sign that moves the tip toward the palm
    for s in ("l", "r"):
        k = pos["%s_index_00" % s] - pos["%s_pinky_00" % s]
        k /= np.linalg.norm(k)
        f = pos["%s_middle_01" % s] - pos["%s_middle_00" % s]
        f /= np.linalg.norm(f)
        palm_n = np.cross(k, f)
        palm_n /= np.linalg.norm(palm_n)
        # The right-hand skeleton mirrors the left across world Z. A cross
        # product reverses orientation under reflection, so correct chirality
        # before choosing the physical palm-facing curl direction.
        if s == "r":
            palm_n *= -1.0
        for fs in ("thumb", "index", "middle", "ring", "pinky"):
            for seg in (1, 2):
                joint = "%s_%s_%02d" % (s, fs, seg)
                tip = "%s_%s_%02d" % (s, fs, seg + 1)
                if joint not in node or tip not in node:
                    continue
                ni = node[joint]
                R = bind[ni][:3, :3]
                p0 = pos[tip]
                best = None
                for kk in range(3):
                    e = np.zeros(3)
                    e[kk] = 1.0
                    for sgn in (+1, -1):
                        world = R @ (e * sgn)
                        align = abs(float(world @ k))
                        d = rotate_about(joint, world, 28.0)[tip] - p0
                        curl = -float(d @ palm_n)          # toward the palm
                        score = align + 2.0 * curl
                        if best is None or score > best[0]:
                            best = (score, kk, sgn, d, curl)
                _, kk, sgn, d, curl = best
                local = np.zeros(3)
                local[kk] = sgn
                J[joint] = {"axis": AXES[kk], "sign": sgn,
                            "local": [float(x) for x in local],
                            "deg": 28.0, "moved": float(np.linalg.norm(d)),
                            "toward_palm": float(curl)}

    for s in ("l", "r"):
        up, hand = "%s_upperarm" % s, "%s_hand" % s
        arm = pos[hand] - pos[up]
        arm /= np.linalg.norm(arm)
        need = math.degrees(math.acos(max(-1.0, min(1.0, float(arm[1] * -1.0)))))
        deg = max(30.0, min(50.0, 0.85 * need))
        J["%s_upperarm" % s] = pick("%s_upperarm" % s, hand,
                                    np.array([0.0, -1.0, 0.0]), deg=deg)

    hier = json.load(open(config.WORK / "rig" / "hierarchy.json", encoding="utf-8"))
    # head turn: the nose swings sideways (+z), i.e. yaw in the head frame
    J["head"] = pick("head", "nose_center", np.array([0.0, 0.0, 1.0]))

    dest = args.out_option or str(config.WORK / "rig" / "hinges.json")
    dest = dest if os.path.isabs(dest) else str(config.WORK / dest)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print("%-18s %-6s %-6s %8s" % ("joint", "axis", "sign", "moved"))
    for k, v in J.items():
        print("%-18s %-6s %+d %8.4f" % (k, v["axis"], v["sign"], v["moved"]))
    print("\nmirror check (same axis letter on both sides):")
    for grp in ("forearm", "shin", "upperarm"):
        a, c = "l_" + grp, "r_" + grp
        print("  %-10s L %s%+d   R %s%+d   %s"
              % (grp, J[a]["axis"], J[a]["sign"], J[c]["axis"], J[c]["sign"],
                 "same axis" if J[a]["axis"] == J[c]["axis"] else "DIFFERENT"))
    fingers = [k for k in J if "_0" in k]
    letters = sorted({J[k]["axis"] for k in fingers})
    print("  fingers    axes used: %s (%d joints)" % (", ".join(letters), len(fingers)))
    print("\nwrote", dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
