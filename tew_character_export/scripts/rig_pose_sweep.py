#!/usr/bin/env python3
"""Run the viewer's standard hinge poses through rig_pose_check.py.

Each local hinge axis from rig/hinges.json is transformed by the target GLB's
bind frame into a world axis and passed to the existing checker. This preserves
the checker's skinning, displacement and edge-stretch calculations.
"""
import argparse
import ast
import contextlib
import io
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config
config.add_map_scripts_to_path()
import rig_pose_check as P
import validate_character_glb as V


CASES = [
    ("arms_l", "l_upperarm", 43.0), ("arms_r", "r_upperarm", 43.0),
    ("head_30", "head", 30.0), ("jaw_open_18", "jaw", 18.0),
    ("elbow_l_60", "l_forearm", 60.0), ("elbow_r_60", "r_forearm", 60.0),
    ("knee_l_60", "l_shin", 60.0), ("knee_r_60", "r_shin", 60.0),
    ("finger_l_index_40", "l_index_01", 40.0),
    # Historical numeric checks documented in rigging_report.md.
    ("arm_l_55_legacy", "l_upperarm", 55.0), ("jaw_12_legacy", "jaw", 12.0),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("glb", nargs="?", default="out/sebastian_rigged_stored.glb")
    ap.add_argument("--out", default="renders/stored/rig_pose_sweep.json")
    a = ap.parse_args()
    path = a.glb if os.path.isabs(a.glb) else str(config.WORK / a.glb)
    j, _ = V.load(path)
    G = V.node_globals(j)
    names = {node.get("name"): i for i, node in enumerate(j["nodes"])}
    hinges_path = config.WORK / "rig" / "hinges.json"
    hinges = json.loads(hinges_path.read_text(encoding="utf-8"))["joints"]
    result = {"file": os.path.basename(path), "pose_axis_source": "rig/hinges.json local axis transformed by target GLB bind frame",
              "moved_threshold": 1e-4, "cases": {}}
    for label, joint, deg in CASES:
        local = np.asarray(hinges[joint]["local"], float)
        axis = G[names[joint]][:3, :3] @ local
        axis /= np.linalg.norm(axis)
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            P.main([path, "--joint", joint, "--deg", str(deg),
                    "--axis-vector=" + ",".join("%.12g" % x for x in axis)])
        lines = capture.getvalue().splitlines()
        machine = next(line[5:] for line in lines if line.startswith("JSON "))
        row = ast.literal_eval(machine)
        result["cases"][label] = {"joint": joint, "degrees": deg,
                                   "world_axis": axis.tolist(), "metrics": row}
        skins = "; ".join("%s %d/%d, p99 %.5f, edge p99 %.3f, max %.2f" %
                           (skin, m["moved"], m["verts"], m["disp_p99"],
                            m["stretch_p99"], m["stretch_max"])
                           for skin, m in row.items())
        print("%-24s joint=%-14s %5.1f deg axis=%s | %s" %
              (label, joint, deg, ",".join("%.4f" % x for x in axis), skins))
    out = str(config.WORK / a.out) if not os.path.isabs(a.out) else a.out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
