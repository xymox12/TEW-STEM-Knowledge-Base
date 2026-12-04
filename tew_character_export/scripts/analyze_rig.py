#!/usr/bin/env python3
"""analyze_rig.py -- stage-6 rigging inventory (report only, no exporter).

Collects the hard facts the rigging report needs:

  * .md6mesh skeleton: joint count, name/slot table, IBM count and identity
    slots, 8t-1 permutation length, padding;
  * vertex weights: rigid / 2-bone / 3-bone / 4-bone counts, the proven
    2-bone levels, and the 3/4 nibble patterns;
  * where the hierarchy is *not*: the pl/pl0000 morpheme network, Morpheme
    NetworkDef and a representative .bma animation header.

Writes `mesh/rig_report.json` and prints a summary.

Usage:
    python analyze_rig.py
"""
import json
import os
import struct
import sys
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402
import tango_extract  # noqa: E402

MESH = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
PACKAGE = "losing_grip_on_ourselves"


def package_entry(package, name):
    pkg = tango_extract.Package(str(config.BASE / (package + ".tangoresource")))
    hits = [i for i, e in enumerate(pkg.entries) if pkg.name_of(e[0]).lower() == name.lower()]
    if not hits:
        return None
    return pkg, hits[0]


def main():
    path = str(config.EXTRACT / PACKAGE / MESH)
    sk = md6skin.load(path)
    h = sk.header
    names = h["joint_names"]

    identities = []
    for j, m in enumerate(h["inverse_bind"]):
        if all(abs(m[i] - (1.0 if i in (0, 5, 10) else 0.0)) < 1e-6 for i in range(12)):
            identities.append((j, names[j] if j < len(names) else "?"))

    distinct = Counter()
    w2 = Counter()
    nibble_high = Counter()
    nibble_low = Counter()
    j3_eq_j0 = 0
    j3_unique = 0
    n34 = 0
    for s in sk.subs:
        for j, b in zip(s.joints, s.skin_raw):
            d = len(set(j))
            distinct[d] += 1
            if d == 2:
                w2[b] += 1
            elif d >= 3:
                n34 += 1
                nibble_high[b >> 4] += 1
                nibble_low[b & 15] += 1
                if d == 3 and j[3] == j[0]:
                    j3_eq_j0 += 1
                if d == 4:
                    j3_unique += 1

    # morpheme network (text)
    morpheme = {"network": None, "network_text_parents": None,
                "network_text_joint_lines": None, "bmn": None}
    hit = package_entry("an_evil_within", "pl/pl0000.md6")
    if hit:
        pkg, i = hit
        blob = pkg.payload(i)
        text = blob.decode("latin-1", "replace")
        lines = text.splitlines()
        morpheme["network"] = {"package": "an_evil_within", "resource": "pl/pl0000.md6",
                               "bytes": len(blob),
                               "parent_lines": sum(1 for l in lines if "parent " in l),
                               "joint_lines": sum(1 for l in lines if l.strip().startswith("joint ")),
                               "sections": [l.strip() for l in lines
                                            if l.strip() in ("props", "physics", "expressions",
                                                             "meshKits", "cloth", "events")][:10]}
    hit = package_entry("a_planted_seed_will_grow", "morpheme/binary/le64ng/pl/pl0000/pl0000.bmn")
    if hit:
        pkg, i = hit
        blob = pkg.payload(i)
        morpheme["bmn"] = {"package": "a_planted_seed_will_grow",
                           "resource": "morpheme/binary/le64ng/pl/pl0000/pl0000.bmn",
                           "bytes": len(blob), "text": blob[:2] == b"{\r" or blob[:1] == b"{"}
    hit = package_entry("an_evil_within", "MorphemeNetworkDef")
    if hit:
        pkg, i = hit
        blob = pkg.payload(i)
        morpheme["networkdef"] = {"package": "an_evil_within",
                                  "resource": "MorphemeNetworkDef",
                                  "bytes": len(blob), "text": blob[:1] == b"{"}

    # representative animation header
    anim = {}
    hit = package_entry("a_planted_seed_will_grow", "pl0000/pl0000_700_040.bma")
    if hit:
        pkg, i = hit
        blob = pkg.payload(i)
        anim = {"package": "a_planted_seed_will_grow",
                "resource": "pl0000/pl0000_700_040.bma", "bytes": len(blob),
                "u32_at_0x30": struct.unpack_from("<I", blob, 0x30)[0],
                "text": blob[:1] == b"{"}
        # the 161-entry map after the header (u16 BE) is a track/joint map,
        # not a parent table: it contains 0xffff for unmapped entries.
        vals = list(struct.unpack_from(">161H", blob, 477))
        anim["map_len"] = len(vals)
        anim["map_max"] = max(vals)
        anim["map_unmapped_ffff"] = sum(1 for v in vals if v == 65535)
        anim["map_unique"] = len(set(vals))

    report = {
        "mesh": path,
        "joints": len(names),
        "slots": len(sk.slots),
        "permutation_len": len(sk.perm),
        "permutation_is_padded_identity": sorted(sk.perm) == list(range(1, len(sk.perm) + 1)),
        "padding_bytes": 32 * h["joint_tier"] - 4 * len(names) + 1,
        "ibm_count": len(h["inverse_bind"]),
        "ibm_identity_slots": identities,
        "weight_classes": dict(sorted(distinct.items())),
        "two_bone_levels": dict(sorted(w2.items())),
        "three_four_vertices": n34,
        "nibble_high": dict(sorted(nibble_high.items())),
        "nibble_low": dict(sorted(nibble_low.items())),
        "three_bone_j3_equals_j0": j3_eq_j0,
        "four_bone_j3_unique": j3_unique,
        "morpheme": morpheme,
        "animation": anim,
    }
    out = config.WORK / "mesh" / "rig_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)

    print("joints %d  slots %d  permutation %d  IBM %d  identity %d"
          % (report["joints"], report["slots"], report["permutation_len"],
             report["ibm_count"], len(identities)))
    print("identity slots:", identities)
    print("weight classes:", report["weight_classes"])
    print("2-bone levels: %d  %s" % (len(w2), sorted(w2)))
    print("3/4 vertices: %d  j3=j0 (3-bone): %d  j3 unique (4-bone): %d"
          % (n34, j3_eq_j0, j3_unique))
    print("morpheme network:", morpheme.get("network"))
    print("morpheme bmn:", morpheme.get("bmn"))
    print("MorphemeNetworkDef:", morpheme.get("networkdef"))
    print("animation:", anim)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
