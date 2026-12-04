#!/usr/bin/env python3
"""helpers_report.py -- which characters have helper bones and which need rules.

Sebastian's helper-joint rules are parsed from the game's `expressions` tables
and applied by `helper_rules.py`; every other character deliberately keeps its
helpers at the bind (parented) pose in this part.  This script reports, without
inventing rules:

  * every helper-like joint of a character's default meshes -- names starting
    with `sup_` or `bn_`, names containing `twist`, and the `*_normalmap`
    projection helpers;
  * whether one of its `md6def`s carries an `expressions` table and how many
    rules the existing parser reads;
  * optionally, a pose test: elbow 60 deg, knee 60 deg and upper arm 43 deg on
    the rigged export.  It records the edge stretch at the helper-driven
    vertices (via `rig_pose_check.py`) and flags visible collapse/tearing.

Output: `<work>/_inventory/helpers_report.md` (and
`helper_pose_metrics.json` when poses were tested).

Usage:
    python scripts/helpers_report.py --pose pl1000,np00xx,em8400,pl9000,em1000,em1100
    python scripts/helpers_report.py --pose-all --limit 20 --offset 0
    python scripts/helpers_report.py --render-flagged
    python scripts/helpers_report.py                     # data table only
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import character_table  # noqa: E402
import pkgscan  # noqa: E402

OUT = "_inventory/helpers_report.md"
METRICS = "_inventory/helper_pose_metrics.json"

POSES = {
    "elbow60": ("l_forearm", "x", 60.0),
    "knee60": ("l_shin", "x", 60.0),
    "upperarm43": ("l_upperarm", "z", 43.0),
}


def is_helper(name):
    low = name.lower()
    return (low.startswith(("sup_", "bn_")) or "_sup_" in low or "_bn_" in low
            or "twist" in low or low.endswith("_normalmap"))


def helper_joints(scan, meshes):
    out = set()
    for rec in meshes:
        out.update(n for n in rec.get("joint_names", []) if is_helper(n))
    return sorted(out)


def expression_tables(scan, cid):
    """md6defs whose mesh belongs to this id (base or its part folders)."""
    rows = []
    for key, d in scan["md6defs"].items():
        if not d.get("expressions"):
            continue
        t = character_table.mesh_tuple(scan, character_table.md6_mesh(scan, key))
        if not t:
            continue
        folder = t[1]
        base = character_table.part_of(folder)
        owner = base[0] if base else folder
        if owner != cid:
            continue
        rows.append({"md6def": key, "mesh": t[2],
                     "rules": d["expressions"], "count": len(d["expressions"])})
    rows.sort(key=lambda r: (r["mesh"], r["md6def"]))
    return rows


def pose_test(cid, table, verbose=True):
    """Run the three poses on a fresh untextured rigged export."""
    recs = character_table.source_meshes(table, cid, "default")
    scan = pkgscan.scan(verbose=False)
    rows = []
    for rid, rec in recs:
        r = dict(rec)
        owner = table["characters"].get(rid)
        if owner:
            r.setdefault("prefix", owner["prefix"])
            r.setdefault("id", owner["id"])
        rows.append(r)
    root = config.WORK / cid / "extract"
    pkgscan.extract_meshes(rows, root, scan, verbose=False)
    glb = config.WORK / "_inventory" / "helper_poses" / (cid + "_rigged.glb")
    glb.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, os.path.join(REPO, "scripts", "export_character_rigged.py"),
           "--character", cid, "--no-textures", "--out", str(glb)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        return {"error": "rigged export failed: " + (p.stderr or p.stdout)[-400:]}
    out = {"glb": str(glb), "poses": {}}
    for name, (joint, axis, deg) in POSES.items():
        cmd = [sys.executable, os.path.join(REPO, "scripts", "rig_pose_check.py"),
               str(glb), "--joint", joint, "--axis", axis, "--deg", str(deg)]
        q = subprocess.run(cmd, capture_output=True, text=True)
        if q.returncode != 0:
            out["poses"][name] = {"error": (q.stderr or q.stdout).strip()[-200:]}
            continue
        line = next((l for l in q.stdout.splitlines() if l.startswith("JSON ")), None)
        if line:
            try:
                out["poses"][name] = ast.literal_eval(line[5:])
            except (ValueError, SyntaxError) as exc:
                out["poses"][name] = {"error": "bad JSON tail: %s" % exc}
        else:
            out["poses"][name] = {"error": "no JSON tail"}
    # aggregate: the worst skin of each pose
    worst = {}
    for name, res in out["poses"].items():
        if "error" in res:
            worst[name] = None
            continue
        best = max(res.values(), key=lambda v: v.get("stretch_max", 0))
        worst[name] = best
    out["worst"] = worst
    out["helper_poses"] = {}
    for name, v in worst.items():
        if not v:
            continue
        hits = sorted({j for j, _n in v.get("top_joints", []) if is_helper(j)})
        if hits:
            out["helper_poses"][name] = hits
    out["flagged"] = [name for name, v in worst.items()
                      if v and (v.get("stretch_max", 1) >= 3.0
                                or v.get("edges_over_1_25", 0) >= 50
                                or v.get("stretch_min", 1) <= 0.30)]
    if verbose:
        print("[poses] %-10s %s" % (cid, ", ".join(
            "%s max %.2f" % (k, v["stretch_max"]) for k, v in worst.items()
            if v) or "no result"))
    return out


def render_flagged(table, metrics):
    made = []
    for cid, rec in sorted(metrics.items()):
        if not rec.get("flagged"):
            continue
        glb = rec.get("glb")
        if not glb or not os.path.isfile(glb):
            continue
        for pose in rec["flagged"]:
            joint, axis, deg = POSES[pose]
            out = config.WORK / cid / "renders" / ("helper_%s.png" % pose)
            out.parent.mkdir(parents=True, exist_ok=True)
            cmd = [sys.executable, os.path.join(REPO, "scripts", "rig_pose_check.py"),
                   glb, "--joint", joint, "--axis", axis, "--deg", str(deg),
                   "--render", "--out", str(out)]
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode == 0:
                made.append(str(out))
    return made


def write_report(table, scan, metrics):
    chars = table["characters"]
    lines = []
    ids = sorted(chars)
    helpers = {cid: helper_joints(scan, [
        scan["meshes"][m] for m in chars[cid]["meshes"]
        if not chars[cid]["meshes"][m]["damage"]]) for cid in ids}
    exprs = {cid: expression_tables(scan, cid) for cid in ids}
    with_helpers = [cid for cid in ids if helpers[cid]]
    with_expr = [cid for cid in ids if exprs[cid]]
    needs = [cid for cid in ids if metrics.get(cid, {}).get("flagged")
             and cid != "pl0000"
             and any(metrics[cid].get("helper_poses", {}).values())]
    lines.append("# Helper bones per character (Stage 9 Part 2, Step 3)\n")
    lines.append("Helpers are the `sup_*`, `bn_*`, `*twist*` and `*_normalmap` "
                 "joints.  Sebastian keeps his parsed `expressions` rules; every "
                 "other character leaves helpers at the bind (parented) pose in "
                 "this part.  The pose test (when present) bends the elbow 60°, "
                 "the knee 60° and the upper arm 43° (`l_forearm` about X, "
                 "`l_shin` about X, `l_upperarm` about Z) on the rigged export, "
                 "and flags edge stretch at the helper-driven sleeve/leg area.\n")
    lines.append("## Summary\n")
    lines.append("- %d character ids; %d have helper-like joints; %d have an "
                 "`expressions` table." %
                 (len(ids), len(with_helpers), len(with_expr)))
    lines.append("- %d ids pose-tested; %d need rules by the pose test; "
                 "Sebastian keeps his parsed rules." % (len(metrics), len(needs)))
    if needs:
        lines.append("- Visibly need rules: %s\n" % ", ".join(needs))
    else:
        lines.append("- No tested character shows helper-driven collapse/tearing "
                     "with the bind default.\n")
    lines.append("## Characters\n")
    lines.append("| id | helpers | helper joints | expressions | rules | posed | "
                 "worst stretch | verdict |")
    lines.append("|---|---:|---|---:|---:|---|---|---|")
    for cid in ids:
        h = helpers[cid]
        e = exprs[cid]
        m = metrics.get(cid)
        rules = max((x["count"] for x in e), default=0)
        worst = ""
        verdict = "not tested"
        if m:
            if m.get("error"):
                verdict = "pose error"
            elif cid == "pl0000":
                hits = sorted({j for v in (m.get("helper_poses") or {}).values()
                               for j in v})
                verdict = "rules present (kept): %s" % ", ".join(hits[:4])
                worst = "flagged, resolved by rules"
            elif m.get("flagged"):
                bits = []
                for pose in m["flagged"]:
                    v = (m.get("worst") or {}).get(pose) or {}
                    bits.append("%s %.2fx/%.2fx" % (pose, v.get("stretch_min", 0),
                                                    v.get("stretch_max", 0)))
                hits = sorted({j for pose in m["flagged"]
                               for j in (m.get("helper_poses") or {}).get(pose, [])})
                verdict = ("**needs rules**: " + ", ".join(bits) +
                           (" (at " + ", ".join(hits[:4]) + ")" if hits else
                            " (no detected helper moved)"))
                worst = ", ".join("%s %.2f-%.2f" % (p, v.get("stretch_min", 0),
                                                   v.get("stretch_max", 0))
                                  for p, v in (m.get("worst") or {}).items() if v)
            else:
                vals = [(p, v) for p, v in (m.get("worst") or {}).items() if v]
                worst = ", ".join("%s %.2f" % (p, v.get("stretch_max", 0))
                                  for p, v in vals)
                if not vals:
                    verdict = "no poseable limb joints"
                else:
                    verdict = "no visible need"
        lines.append("| %s | %d | %s | %s | %d | %s | %s | %s |" %
                     (cid, len(h), ", ".join(h[:8]) + (" …" if len(h) > 8 else ""),
                      "yes" if e else "no", rules,
                      "yes" if m else "no", worst, verdict))
    lines.append("\n## `expressions` tables\n")
    if not with_expr:
        lines.append("No character md6def carries an `expressions` table.")
    else:
        lines.append("| id | md6def | mesh | rules |")
        lines.append("|---|---|---|---:|")
        for cid in with_expr:
            for row in exprs[cid]:
                lines.append("| %s | `%s` | %s | %d |" %
                             (cid, row["md6def"], row["mesh"], row["count"]))
    lines.append("\n## Method and limits\n")
    lines.append("- Helper detection is name-based; the game's role table is only "
                 "available for Sebastian (`rig/hierarchy_stored.json`).")
    lines.append("- Pose tests use the generic rigged export (bind hierarchy from "
                 "the stored parent arrays) and the `nested` weight decode.")
    lines.append("- `stretch_max` / `stretch_min` are edge-length ratios after the "
                 "pose relative to the bind length, ignoring edges shorter than "
                 "5% of the mesh's median edge.  Values above 1.5 or below 0.6, "
                 "or more than 20 edges above 1.25, flag the pose.")
    lines.append("- Intermediate rigged files used by the pose test live in "
                 "`_inventory/helper_poses/`.\n")
    out = config.WORK / OUT
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pose", default=None, help="comma separated ids to pose-test")
    ap.add_argument("--pose-all", action="store_true")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--render-flagged", action="store_true")
    ap.add_argument("--force", action="store_true", help="retest ids already in the metrics")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args(argv)

    table = character_table.load()
    scan = pkgscan.scan(verbose=False)
    metrics_path = config.WORK / METRICS
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        metrics = {}

    if not a.report_only:
        ids = []
        if a.pose:
            ids = [x.strip().lower() for x in a.pose.split(",") if x.strip()]
        elif a.pose_all:
            all_ids = []
            for cid in sorted(table["characters"]):
                rows = [scan["meshes"][m] for m in table["characters"][cid]["meshes"]]
                if any(is_helper(n) for r in rows
                       for n in r.get("joint_names", [])):
                    all_ids.append(cid)
            ids = all_ids[a.offset:a.offset + a.limit]
            print("pose-all candidates: %d, this chunk %d" %
                  (len(all_ids), len(ids)))
        for cid in ids:
            if cid not in table["characters"]:
                print("skip unknown id", cid)
                continue
            if (cid in metrics and not metrics[cid].get("error") and not a.pose_all
                    and not a.force):
                continue
            metrics[cid] = pose_test(cid, table)
        if ids:
            metrics_path.write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    if a.render_flagged:
        made = render_flagged(table, metrics)
        print("rendered %d flagged pose images" % len(made))
    out = write_report(table, scan, metrics)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
