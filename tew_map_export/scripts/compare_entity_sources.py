#!/usr/bin/env python3
"""compare_entity_sources.py -- compare two entity/placement tables.

Used to validate the save-free (package) route against the save route:

* placements mode: two placements.json files (dict with "placements"); rows are
  matched by mesh (lmb), position (render units) and rotation (axis).
* entities mode: two entity-row lists (parse_save_entities.py / pkg_entities.py
  schema); rows are matched by name (or class+position fallback), position and
  rotation.  Use this when the meshes cannot be resolved (e.g. chapters whose
  shipped .lwo resources are collision, not LMB).

Reports the unmatched rows by class and layer, so differences can be explained.

Usage:
    python compare_entity_sources.py --base dump\\gltf_inputs\\placements.json \
        --test dump\\gltf_inputs_pkg\\placements.json [--tol 1e-3] [--axis-tol 1e-3]
    python compare_entity_sources.py --base saves\\SLOT1_entities.json \
        --test pkg\\remnants.json --mode entities --json report.json
"""
import argparse
import collections
import json
import os


def load(path):
    data = json.load(open(path))
    if isinstance(data, dict):
        return data, data.get("placements", []), "placements"
    return {}, data, "entities"


def label(pj, path, mode):
    if mode == "placements":
        return pj.get("source") or pj.get("save") or os.path.basename(path)
    return os.path.basename(path)


def mesh_key(p):
    """Mesh identity: basename without the container extension (.lwo/.bmodel).

    The 2026-11-14 name fix moved visual meshes from `.lwo` labels to the real
    `.bmodel` resources; the stem is the same mesh and stays comparable.
    """
    base = (p.get("lmb") or "").rsplit("/", 1)[-1].lower()
    return base.rsplit(".", 1)[0]


def point(p):
    return p.get("origin_render") or p.get("origin_local") or [0.0, 0.0, 0.0]


def dist(a, b):
    return max(abs(a[i] - b[i]) for i in range(3))


def axis_same(a, b, tol):
    if len(a) != 9 or len(b) != 9:
        return False
    return max(abs(a[i] - b[i]) for i in range(9)) <= tol


def match(base, test, mode, tol, axis_tol):
    """Greedy 1:1 match; placements by mesh, entities by name then position."""
    if mode == "placements":
        buckets = collections.defaultdict(list)
        for i, p in enumerate(test):
            buckets[mesh_key(p)].append(i)
        name_of = lambda p: [p]
    else:
        buckets = collections.defaultdict(list)
        by_pos = collections.defaultdict(list)
        for i, p in enumerate(test):
            buckets[p.get("name", "")].append(i)
            by_pos[(p.get("class"), tuple(round(v, 2) for v in point(p)))].append(i)
        name_of = None

    def candidates(p):
        if mode == "placements":
            return buckets.get(mesh_key(p), ())
        out = list(buckets.get(p.get("name", ""), ()))
        out += by_pos.get((p.get("class"), tuple(round(v, 2) for v in point(p))), [])
        return out

    used = set()
    pairs, unmatched = [], []
    for p in base:
        best = None
        for i in candidates(p):
            if i in used:
                continue
            q = test[i]
            d = dist(point(p), point(q))
            if d <= tol:
                rot = axis_same(p.get("axis", []), q.get("axis", []), axis_tol)
                score = (0 if rot else 1, d)
                if best is None or score < best[0]:
                    best = (score, i)
        if best is None:
            unmatched.append(p)
        else:
            used.add(best[1])
            pairs.append((p, test[best[1]],
                          axis_same(p.get("axis", []), test[best[1]].get("axis", []), axis_tol)))
    extras = [test[i] for i in range(len(test)) if i not in used]
    return pairs, unmatched, extras


def summarize(rows, label, show=5):
    print("  %s: %d" % (label, len(rows)))
    if not rows:
        return
    for k, v in collections.Counter(r.get("class", "?") for r in rows).most_common(20):
        print("    %5d %s" % (v, k))
    layers = collections.Counter(l for r in rows for l in (r.get("layers") or []))
    if layers:
        print("    layers:", ", ".join("%s=%d" % kv for kv in layers.most_common(8)))
    models = collections.Counter((r.get("lmb") or ";".join(r.get("models") or [])).lower() for r in rows)
    print("    distinct models: %d" % len(models))
    for r in rows[:show]:
        print("      %-56s %-26s %s %s" % (
            r.get("name", "")[:56], r.get("class", ""),
            [round(v, 2) for v in point(r)], (r.get("layers") or [""])[0]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="reference table (save route)")
    ap.add_argument("--test", required=True, help="table to check (package route)")
    ap.add_argument("--mode", choices=("auto", "placements", "entities"), default="auto")
    ap.add_argument("--tol", type=float, default=1e-3, help="position tolerance (render units)")
    ap.add_argument("--axis-tol", type=float, default=1e-3, help="axis element tolerance")
    ap.add_argument("--json", default="", help="write the full report here")
    ap.add_argument("--show", type=int, default=5, help="examples per group")
    a = ap.parse_args(argv)

    bpj, base, bmode = load(a.base)
    tpj, test, tmode = load(a.test)
    mode = a.mode if a.mode != "auto" else bmode
    if bmode != tmode:
        ap.error("base and test are different kinds (%s vs %s)" % (bmode, tmode))
    pairs, unmatched, extras = match(base, test, mode, a.tol, a.axis_tol)
    rot_ok = sum(1 for _, _, ok in pairs if ok)
    print("mode: %s" % mode)
    print("base %s: %d rows (%s)" % (a.base, len(base), label(bpj, a.base, mode)))
    print("test %s: %d rows (%s)" % (a.test, len(test), label(tpj, a.test, mode)))
    print("matched: %d / %d = %.2f%% (rotation agrees for %d)"
          % (len(pairs), len(base), 100.0 * len(pairs) / max(1, len(base)), rot_ok))
    print("base rows with no equivalent in test:", len(unmatched))
    summarize(unmatched, "unmatched base", a.show)
    print("test rows not in base:", len(extras))
    summarize(extras, "extra in test", a.show)

    def slim(p):
        return {"name": p.get("name"), "class": p.get("class"),
                "model": p.get("model"), "lmb": p.get("lmb"),
                "models": p.get("models"), "origin_render": point(p),
                "axis": p.get("axis"), "layers": p.get("layers")}

    report = {
        "mode": mode, "base": a.base, "test": a.test,
        "tol": a.tol, "axis_tol": a.axis_tol,
        "base_count": len(base), "test_count": len(test),
        "matched": len(pairs), "rotation_agrees": rot_ok,
        "match_pct": round(100.0 * len(pairs) / max(1, len(base)), 3),
        "unmatched": [slim(p) for p in unmatched],
        "extras": [slim(p) for p in extras],
    }
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
        print("wrote", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
