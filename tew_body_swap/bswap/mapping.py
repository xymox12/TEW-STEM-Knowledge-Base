"""Joint-map proposal rules and resolution (builder/map side).

The checker does not import this module: it re-derives expected weights from the
profile on its own.
"""
import json
import re
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "counterparts.json"
RULES = json.loads(DATA.read_text(encoding="utf-8"))
CATEGORY = RULES["category"]
HEAD_SET = set(CATEGORY["head_names"])
_ANATOMY = [(re.compile(r["pattern"]), r["targets"])
            for r in RULES["counterparts"]]


def category(name):
    """Classify a joint name from the data file (attach/cloth/helper/face/body)."""
    if name in CATEGORY["attach_names"]:
        return "attach"
    if any(name.startswith(p) for p in CATEGORY["attach_prefixes"]):
        return "attach"
    if any(m in name for m in CATEGORY["cloth_markers"]):
        return "cloth"
    if any(name.startswith(p) for p in CATEGORY["helper_prefixes"]):
        return "helper"
    if any(i in name for i in CATEGORY["helper_infixes"]):
        return "helper"
    if any(name.endswith(s) for s in CATEGORY["helper_suffixes"]):
        return "helper"
    if name in CATEGORY["helper_names"]:
        return "helper"
    t = name[2:] if name[:2] in ("l_", "r_") else name
    if t.split("_")[0] in CATEGORY["face_tokens"]:
        return "face"
    if t in CATEGORY["face_names"]:
        return "face"
    return "body"


def is_body_bone(name):
    return category(name) == "body"


def parent_chain(name, layout):
    """Ancestor names of a joint in its own stored parent array."""
    jid = layout["name2id"].get(name)
    slot = layout["slot_of"].get(jid)
    if slot is None:
        return []
    out, seen = [], set()
    p = layout["parents"][slot]
    while 0 <= p < len(layout["names"]) and p not in seen:
        seen.add(p)
        out.append(layout["names"][p])
        p = layout["parents"][p]
    return out


def resolve(name, jmap, override, target_names):
    if name in override:
        return override[name]
    if name in target_names:
        return name
    return jmap.get(name)


def candidates(name):
    out = []
    for pat, targets in _ANATOMY:
        m = pat.match(name)
        if not m:
            continue
        args = [None] + list(m.groups())
        for t in targets:
            out.append(t.format(*args))
    seen, uniq = set(), []
    for c in out:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq


def propose(src_layout, tgt_layout, factor, profile, weighted=None):
    """Return {map, override, review, stats} for the source skeleton.

    `weighted` is the set of source joint names that deform at least one vertex;
    only those are audited as false friends (event anchors with no vertices are
    noise).
    """
    tgt_names = set(tgt_layout["pivots"])
    tnames = tgt_names
    s = factor
    src_names = [n for n in src_layout["names"][1:] if n in src_layout["pivots"]]
    override = dict(profile["joints"].get("override") or {})
    jmap, review, via_parent = {}, [], []
    prio_count = {"override": 0, "same": 0, "counterpart": 0, "parent": 0}

    def dist(a, b):
        return float(np.linalg.norm(s * src_layout["pivots"][a]
                                    - tgt_layout["pivots"][b]))

    for nm in src_names:
        if nm in override:
            jmap[nm] = override[nm]
            prio_count["override"] += 1
            continue
        if nm in tnames:
            jmap[nm] = nm
            prio_count["same"] += 1
            d = dist(nm, nm)
            if d > profile["verdict"]["false_friend_units"] and \
                    (weighted is None or nm in weighted):
                review.append({
                    "joint": nm, "category": category(nm), "kind": "false_friend",
                    "problem": "same name but %.2f units from the target's joint"
                               % d,
                    "current": nm,
                    "suggest": nearest_compatible(nm, src_layout, tgt_layout, s),
                    "distance": round(d, 2)})
            continue
        cands = [c for c in candidates(nm) if c in tnames]
        if cands:
            best = min(cands, key=lambda c: dist(nm, c))
            d = dist(nm, best)
            if d <= profile["verdict"]["counterpart_units"]:
                jmap[nm] = best
                prio_count["counterpart"] += 1
                continue
        chain = parent_chain(nm, src_layout)
        tgt = next((c for c in chain if c in tnames), None)
        if tgt is None:
            review.append({
                "joint": nm, "category": category(nm), "kind": "unmapped",
                "problem": "no same-name, counterpart or parent-chain target",
                "current": None, "suggest": None,
                "distance": round(dist(nm, min(cands, key=lambda c: dist(nm, c)))
                                  if cands else 0.0, 2)})
            continue
        jmap[nm] = tgt
        prio_count["parent"] += 1
        nverts = (weighted or {}).get(nm, 0)
        via_parent.append({"joint": nm, "target": tgt,
                           "parent": chain[0] if chain else None,
                           "weighted": nverts})
        d = dist(nm, tgt)
        accepted = (profile["joints"].get("map") or {}).get(nm) == tgt
        if nverts and d > profile["verdict"]["parent_review_units"] \
                and not accepted:
            review.append({
                "joint": nm, "category": category(nm), "kind": "parent_far",
                "problem": "parent-chain target %r is %.2f units away"
                           % (tgt, d),
                "current": tgt,
                "suggest": nearest_compatible(nm, src_layout, tgt_layout, s),
                "distance": round(d, 2)})

    stats = {"source_joints": len(src_names),
             "mapped": len(jmap), "by_rule": prio_count,
             "review_items": len(review),
             "via_parent": len(via_parent)}
    return {"map": jmap, "override": override, "review": review,
            "via_parent": via_parent, "stats": stats}


def nearest_compatible(name, src_layout, tgt_layout, factor):
    """Nearest target joint that shares the source joint's parent name, else
    the overall nearest.  Used to suggest a replacement for a false friend."""
    src = src_layout["pivots"][name] * factor
    chain = parent_chain(name, src_layout)
    parent = chain[0] if chain else None
    best = None
    for t, p in tgt_layout["pivots"].items():
        tp = parent_chain(t, tgt_layout)
        same_parent = bool(parent and tp and tp[0] == parent)
        d = float(np.linalg.norm(src - p))
        key = (0 if same_parent else 1, d)
        if best is None or key < best[0]:
            best = (key, t, d)
    if best is None:
        return None
    return {"joint": best[1], "distance": round(best[2], 2),
            "same_parent": best[0][0] == 0}
