"""map: write the proposed joint map and kit into the profile, print review."""
from pathlib import Path

import numpy as np

from . import inputs, mapping, rig, profile as prof_mod
from .formats import mp
from .util import Fail, out_dir, read_bytes, read_json, write_json

HEAD_SET = {"head", "jaw"}


def head_submeshes(src_rig, subs, jmap, override, target_names):
    """Source submeshes weighted to a joint that ends up on head/jaw or a face
    joint (after the map, so e.g. a glasses bone mapped to head counts)."""
    face_targets = {n for n in target_names
                    if n in HEAD_SET or mapping.category(n) == "face"}
    out = set()
    for s in subs:
        hits = 0
        for k in range(len(s.verts)):
            w = rig.decode_weights(s.skin_raw[k])
            if any(wt > 0 and mapping.resolve(
                       src_rig["id2name"].get(int(j)),
                       jmap, override, target_names) in face_targets
                   for j, wt in zip(s.joints[k], w)):
                hits += 1
        if len(s.verts) and hits / len(s.verts) > 0.5:
            out.add(s.name)
    return out


def kit_proposal(src_rig, subs, keep, rename, jmap, override, target_names):
    renamed = [rename.get(n, n) for n in keep]
    heady = head_submeshes(src_rig, subs, jmap, override, target_names)
    headless = [n for n in keep if n not in heady]
    headless = [rename.get(n, n) for n in headless]
    normal = " ".join(renamed)
    return {"normal": normal,
            "headless": " ".join(headless),
            "headdamage": " ".join(headless),
            "bodydamage": normal, "Crash": normal, "armless_lr": normal,
            "dismembered": normal, "bodyless": ""}


def run(profile, args):
    scan_path = out_dir(profile["profile"]) / "scan.json"
    if not scan_path.is_file():
        raise Fail("no scan report; run `scan` first (%s)" % scan_path)
    scan = read_json(scan_path)
    paths = inputs.ensure(profile, args)
    src = read_bytes(paths["src"])
    src_rig = rig.read_layout(src)
    _, subs = mp.parse(str(paths["src"]))
    keep = profile["submeshes"].get("keep") or [s.name for s in subs]
    rename = dict(profile["submeshes"].get("rename") or {})
    prop = scan["proposal"]
    tgt_rig = rig.read_layout(read_bytes(paths["body"]))
    target_names = set(tgt_rig["pivots"])
    # only entries that differ from the source name, and are not already an
    # override, need to live in a profile
    prop["map"] = {k: v for k, v in prop["map"].items()
                   if k != v and k not in prop["override"]}
    kits = kit_proposal(src_rig, subs, keep, rename, prop["map"],
                        prop["override"], target_names)
    # keep an existing reviewed kit string when it names the same submeshes, so
    # `map --write` does not churn a decl that already matches
    old_kits = profile["decl"].get("kits") or {}
    for k, v in list(kits.items()):
        old = old_kits.get(k)
        if old is not None and set(old.split()) == set(v.split()):
            kits[k] = old

    review = prop["review"]
    print("proposed map: %d entries (non-identity)" % len(prop["map"]))
    print("  by rule:", prop["stats"]["by_rule"])
    via = [v for v in prop.get("via_parent", []) if v.get("weighted")]
    if via:
        print("  resolved via parent chain, deforming at least one vertex: %d"
              % len(via))
        for v in via[:12]:
            print("    %-18s -> %-14s (parent %s, %d verts)"
                  % (v["joint"], v["target"], v["parent"], v["weighted"]))
        if len(via) > 12:
            print("    ... and %d more in scan.json" % (len(via) - 12))
    print("kit:")
    for k, v in kits.items():
        print("  %-11s %s" % (k, v or "(empty)"))
    if review:
        print("\nREVIEW (%d):" % len(review))
        for r in review:
            s = r.get("suggest")
            extra = ""
            if isinstance(s, dict):
                extra = "-> %s (%.2f%s)" % (s["joint"], s["distance"],
                                            ", same parent" if s["same_parent"]
                                            else "")
            elif isinstance(s, str):
                extra = "-> " + s
            print("  %-10s %-18s %-14s %s" % (r["kind"], r["joint"],
                                              r["category"], extra))
            print("      %s (current %r, %.2f)" % (r["problem"], r["current"],
                                                   r["distance"]))
    else:
        print("\nno review items")

    # coverage of the weighted slots with the *profile's* map if it exists
    jmap = profile["joints"].get("map") or prop["map"]
    override = profile["joints"].get("override") or prop["override"]
    total = bad = 0
    for s in subs:
        for k in range(len(s.verts)):
            w = rig.decode_weights(s.skin_raw[k])
            for jid, wt in zip(s.joints[k], w):
                if wt <= 0:
                    continue
                total += 1
                nm = src_rig["id2name"].get(int(jid))
                if nm is None or mapping.resolve(nm, jmap, override,
                                                 target_names) is None:
                    bad += 1
    print("\nweighted slots %d, unmapped with this map: %d" % (total, bad))
    if bad:
        print("WARNING: build will abort on those slots")

    if args.write:
        d = dict(profile)
        d["joints"] = {"map": prop["map"], "override": prop["override"],
                       "why": profile["joints"].get("why", {})}
        d["decl"] = dict(profile["decl"])
        d["decl"]["kits"] = kits
        d["submeshes"] = dict(profile["submeshes"])
        d["submeshes"]["keep"] = keep
        if profile["submeshes"].get("face"):
            d["submeshes"]["face"] = profile["submeshes"]["face"]
        prof_mod.save(profile["_path"], d)
        print("wrote map + kit into", profile["_path"], "(previous kept as .bak)")
    else:
        write_json(out_dir(profile["profile"]) / "map_proposal.json",
                   {"map": prop["map"], "override": prop["override"],
                    "kits": kits, "review": review})
        print("proposal only; use `map --write` to merge it into the profile")
    return {"review": review, "kits": kits, "unmapped": bad}
