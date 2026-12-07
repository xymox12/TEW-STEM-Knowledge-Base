"""scan: extract, report, fit, texture coverage, verdict, draft profile."""
import json
import re
from pathlib import Path

import numpy as np

from . import inputs, mapping, rig
from .formats import mp, tr
from .util import Fail, out_dir, read_bytes, sha16, write_json

FACE_NAME = "m_face"      # engine surface name the face path pairs on
FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def finger_ratios(src_piv, tgt_piv):
    out = {}
    for side in ("l", "r"):
        for f in FINGERS:
            src_len = tgt_len = 0.0
            for i in range(1, 4):
                a = "%s_%s_%02d" % (side, f, i)
                b = "%s_%s_%02d" % (side, f, i - 1)
                if not all(k in src_piv for k in (a, b)):
                    continue
                if not all(k in tgt_piv for k in (a, b)):
                    continue
                src_len += float(np.linalg.norm(src_piv[a] - src_piv[b]))
                tgt_len += float(np.linalg.norm(tgt_piv[a] - tgt_piv[b]))
            if src_len > 1e-9 and tgt_len > 1e-9:
                out["%s_%s" % (side, f)] = round(100.0 * src_len / tgt_len, 1)
    return out


def vmtr_records(path):
    out = {}
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="latin-1",
                                     errors="replace").splitlines():
        if '"' not in line:
            continue
        parts = line.split()
        if len(parts) < 4 or not parts[0].lstrip("-").isdigit():
            continue
        name = line[line.index('"') + 1:line.rindex('"')]
        out[name.rsplit("/", 1)[-1].lower()] = {
            "rect": [int(x) for x in parts[:4]], "line": line.strip()}
    return out


def material_target(decl_text):
    for line in decl_text.replace("\r", "\n").split("\n"):
        parts = line.split()
        if len(parts) >= 2 and parts[0].lower() in (
                "transmap", "diffusemap", "albedomap", "basecolormap"):
            t = parts[1].strip('"').rsplit("/", 1)[-1].lower()
            return t if t.endswith(".bimage") else t + ".bimage"
    return None


def coverage(root, profile, mats, chapters):
    vt = Path(root) / "virtualtextures"
    chapter_recs, common = {}, vmtr_records(vt / "common_vmtr.vmtr")
    for ch in chapters:
        chapter_recs[ch] = vmtr_records(vt / (ch + "_vmtr.vmtr"))
    bimages, decls = set(), {}
    pkg = Path(root) / "base" / (profile["target"]["package"] + ".tangoresource")
    v = tr.PackageView(str(pkg))
    try:
        names = [v.name_of(i) for i in range(len(v.entries))]
        for i, n in enumerate(names):
            low = n.lower()
            if low.endswith(".bimage"):
                bimages.add(low.rsplit("/", 1)[-1])
            elif low.startswith("generated/decls/material/") and \
                    low.endswith(".decl"):
                decls[low] = i
    finally:
        v.close()
    rows, missing = [], {}
    for mat in mats:
        short = mat.rsplit("/", 1)[-1]
        row = {"material": short, "resolved": None, "chapters": {}}
        for ch in chapters:
            if short.lower() in chapter_recs[ch]:
                row["chapters"][ch] = "chapter"
            elif short.lower() in common:
                row["chapters"][ch] = "common"
            else:
                key = "generated/decls/material/" + mat.lower() + ".decl"
                hint = None
                if key in decls:
                    v = tr.PackageView(str(pkg))
                    try:
                        hint = material_target(
                            v.read_payload(decls[key]).decode("latin-1",
                                                              "replace"))
                    finally:
                        v.close()
                hint = hint or (short.lower() + ".bimage")
                row["chapters"][ch] = "bimage" if hint in bimages else "MISSING"
        missing[short] = [c for c, s in row["chapters"].items()
                          if s == "MISSING"]
        row["resolved"] = all(s != "MISSING" for s in row["chapters"].values())
        rows.append(row)
    return rows, missing


def verdict(fit, fingers, cloth, unmapped_pct, shared_body, prof):
    v = prof["verdict"]
    reasons = []
    if shared_body < v["min_shared_bone_joints"]:
        reasons.append("only %d shared body bones (min %d)"
                       % (shared_body, v["min_shared_bone_joints"]))
    if unmapped_pct > v["max_unmapped_slots_pct"]:
        reasons.append("%.2f%% of weighted slots unmapped (max %.2f%%)"
                       % (unmapped_pct, v["max_unmapped_slots_pct"]))
    if fit["residual_median"] > 1.5 or fit["residual_p90"] > 2.5 \
            or fit["residual_max"] > 10:
        reasons.append("fit residual median %.2f p90 %.2f max %.2f"
                       % (fit["residual_median"], fit["residual_p90"],
                          fit["residual_max"]))
    minf = min(fingers.values()) if fingers else 100.0
    if minf < v["risky_finger_chain_pct"]:
        reasons.append("shortest finger chain %.0f%% of the target" % minf)
    if reasons:
        return "poor", reasons
    notes = []
    if fit["residual_median"] > v["good_residual_median"] or \
            fit["residual_p90"] > v["good_residual_p90"] or \
            fit["residual_max"] > v["good_residual_max"]:
        notes.append("residual median %.2f p90 %.2f (good limits %.2f/%.2f)"
                     % (fit["residual_median"], fit["residual_p90"],
                        v["good_residual_median"], v["good_residual_p90"]))
    if fit["shift_median"] <= v["risky_shift_median"] and \
            fit["residual_median"] > v["good_residual_median"]:
        notes.append("a rigid global shift would bring the median to %.2f"
                     % fit["shift_median"])
    if minf < v["good_finger_chain_pct"]:
        notes.append("shortest finger chain %.0f%% (< %.0f%%)"
                     % (minf, v["good_finger_chain_pct"]))
    if cloth:
        notes.append("cloth/skirt present: keep or drop it deliberately")
    if notes:
        return "risky", notes
    return "good", ["uniform scale leaves sub-unit residual; no cloth; "
                    "finger chains within 10%"]


def run(profile, args):
    paths = inputs.ensure(profile, args)
    src = read_bytes(paths["src"])
    body = read_bytes(paths["body"])
    src_rig = rig.read_layout(src)
    tgt_rig = rig.read_layout(body)
    hdr, subs = mp.parse(str(paths["src"]))

    shared = [n for n in src_rig["names"][1:]
              if n in src_rig["pivots"] and n in tgt_rig["pivots"]]
    body_bones = [n for n in shared if mapping.is_body_bone(n)]
    if len(body_bones) < 5:
        raise Fail("too few shared body bones to fit a scale (%d)"
                   % len(body_bones))
    fit = rig.fit_scale(src_rig["pivots"], tgt_rig["pivots"], body_bones)
    pinned = profile["scale"].get("factor")
    weighted = {}
    total_slots = 0
    for s in subs:
        for k in range(len(s.verts)):
            w = rig.decode_weights(s.skin_raw[k])
            for jid, wt in zip(s.joints[k], w):
                if wt <= 0:
                    continue
                total_slots += 1
                nm = src_rig["id2name"].get(int(jid))
                if nm is not None:
                    weighted[nm] = weighted.get(nm, 0) + 1
    flagged = sorted(
        ({"joint": n, "category": mapping.category(n),
          "offset": round(float(np.linalg.norm(src_rig["pivots"][n]
                                              - tgt_rig["pivots"][n])), 2),
          "weighted": weighted.get(n, 0)}
         for n in shared if not mapping.is_body_bone(n)),
        key=lambda r: -r["offset"])

    prop = mapping.propose(src_rig, tgt_rig, fit["factor"], profile,
                           weighted=weighted)
    unmapped = 0
    for s in subs:
        for k in range(len(s.verts)):
            w = rig.decode_weights(s.skin_raw[k])
            for jid, wt in zip(s.joints[k], w):
                if wt <= 0:
                    continue
                nm = src_rig["id2name"].get(int(jid))
                if nm is None or mapping.resolve(
                        nm, prop["map"], prop["override"], tgt_rig["pivots"]) \
                        is None:
                    unmapped += 1
    unmapped_pct = 100.0 * unmapped / max(1, total_slots)

    fingers = finger_ratios(src_rig["pivots"], tgt_rig["pivots"])
    cloth_subs = [s.name for s in subs
                  if "__clt" in s.name.lower() or "_clt" in s.name.lower()]
    cloth_decl = False
    if paths["decl"].is_file():
        cloth_decl = "cloth {" in read_bytes(paths["decl"]).decode(
            "latin-1", "replace")
    cloth = bool(cloth_subs or cloth_decl)

    materials = []
    for s in subs:
        if s.material not in materials:
            materials.append(s.material)
    cov, missing = coverage(paths["root"], profile, materials,
                            profile["chapters"])

    v, why = verdict(fit, fingers, cloth, unmapped_pct, len(body_bones), profile)
    if v == "poor" and cloth:
        why.append("cloth/skirt: %s"
                   % (", ".join(cloth_subs) or "decl cloth block"))
    report = {
        "profile": profile["profile"],
        "source": {"package": profile["source"]["package"],
                   "entry": profile["source"]["mesh_entry"],
                   "size": len(src), "sha256_16": sha16(src),
                   "joints": src_rig["n"], "submeshes": len(subs),
                   "vertices": sum(len(s.verts) for s in subs),
                   "triangles": sum(len(s.indices) // 3 for s in subs)},
        "submeshes": [{"name": s.name, "verts": len(s.verts),
                       "tris": len(s.indices) // 3, "material": s.material}
                      for s in subs],
        "joints": {"shared": len(shared), "body_bones": len(body_bones),
                   "flagged": flagged,
                   "unmapped_slots": unmapped, "weighted_slots": total_slots,
                   "unmapped_pct": round(unmapped_pct, 3)},
        "fit": fit,
        "scale": {"pinned": pinned,
                  "fitted": fit["factor"],
                  "diff": (fit["factor"] - float(pinned)) if pinned else None},
        "finger_chains_pct": fingers,
        "cloth": {"submeshes": cloth_subs, "decl_block": cloth_decl},
        "texture_coverage": {"rows": cov, "missing_per_chapter": missing},
        "proposal": {"map": prop["map"], "override": prop["override"],
                     "review": prop["review"], "via_parent": prop["via_parent"],
                     "stats": prop["stats"]},
        "verdict": {"value": v, "reasons": why},
    }

    out = out_dir(profile["profile"])
    write_json(out / "scan.json", report)
    print("source %s  %d joints  %d submeshes  %d verts"
          % (report["source"]["entry"].rsplit("/", 1)[-1],
             src_rig["n"], len(subs), report["source"]["vertices"]))
    print("shared joints %d (body bones %d), weighted slots %d, unmapped %d"
          % (len(shared), len(body_bones), total_slots, unmapped))
    print("fit %.6f  residual med %.3f p90 %.3f max %.3f | after shift %.3f"
          % (fit["factor"], fit["residual_median"], fit["residual_p90"],
             fit["residual_max"], fit["shift_median"]))
    if pinned:
        rel = (fit["factor"] / float(pinned) - 1.0) * 100.0
        print("scale: build uses the pinned %.6f; the body-bone fit is %.6f "
              "(diff %+.6f, %+.3f%%) - informational, the pin is the tested "
              "transform" % (float(pinned), fit["factor"],
                             fit["factor"] - float(pinned), rel))
    else:
        exp = (profile["scale"].get("fit") or {}).get("expect_factor")
        tol = (profile["scale"].get("fit") or {}).get("expect_tolerance", 1e-6)
        if exp is not None and abs(fit["factor"] - exp) > tol:
            print("WARNING: scale drift: fit %.6f vs the profile's recorded "
                  "%.6f" % (fit["factor"], exp))
    print("finger chains:", ", ".join("%s %.0f%%" % (k, x)
                                      for k, x in sorted(fingers.items())))
    print("cloth:", cloth_subs or "-", "| decl block:", cloth_decl)
    for row in cov:
        bad = missing.get(row["material"]) or []
        print("  material %-32s %s" % (row["material"],
                                       "ok" if not bad else
                                       "MISSING in " + ",".join(bad)))
    print("flagged joints (excluded from the fit): %d" % len(flagged))
    for r in flagged[:6]:
        print("   %-18s %-7s %.2f" % (r["joint"], r["category"], r["offset"]))
    print("verdict: %s" % v.upper())
    for r in why:
        print("   -", r)
    print("scan:", out / "scan.json")

    if not profile["submeshes"].get("keep"):
        draft = draft_profile(profile, src_rig, subs, report)
        write_json(out / "profile.draft.json", draft)
        print("draft profile:", out / "profile.draft.json")
    return report


def draft_profile(profile, src_rig, subs, report):
    import copy
    d = copy.deepcopy({k: v for k, v in profile.items()
                       if not k.startswith("_")})
    d["submeshes"] = {"keep": [s.name for s in subs], "drop": [],
                      "rename": {}, "face": None,
                      "draws": profile["submeshes"].get("draws", "flat")}
    head = src_rig["name2id"].get("head")
    best = None
    for s in subs:
        low = s.name.lower()
        if any(t in low for t in ("hair", "eye", "lash", "beard", "megane",
                                  "glass", "hair1", "oc")):
            continue
        if head is None:
            continue
        w = rig.decode_weights(s.skin_raw[0])
        del w
        score = 0
        for k in range(len(s.verts)):
            w = rig.decode_weights(s.skin_raw[k])
            for jid, wt in zip(s.joints[k], w):
                if wt > 0 and src_rig["id2name"].get(int(jid)) == "head":
                    score += wt
        if best is None or score > best[0]:
            best = (score, s.name)
    if best and best[0] > 0:
        d["submeshes"]["face"] = best[1]
        d["submeshes"]["rename"] = {best[1]: FACE_NAME}
    d["scale"] = {"mode": "uniform", "about": "origin",
                  "factor": round(report["fit"]["factor"], 6),
                  "fit": {k: report["fit"][k] for k in
                          ("residual_median", "residual_p90", "residual_max",
                           "shift_median", "ratio_p10", "ratio_p50",
                           "ratio_p90")}}
    # leave the map empty: `map` reviews it and `map --write` persists it, so
    # the proposal is not mistaken for a reviewed decision
    d["joints"] = {"map": {}, "override": report["proposal"]["override"]}
    d["decl"] = {"newlines": "preserve", "cloth": "strip", "kits": {}}
    return d
