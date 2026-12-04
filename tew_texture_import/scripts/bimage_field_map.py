#!/usr/bin/env python3
"""Field map for The Evil Within plain ``.bimage`` files.

Reads the indexes written by ``index_game.py`` (``index/bimages.json`` and,
when present, ``index/decl_texture_keys.json``) and produces

    <work>/survey/bimage_field_map.json
    <work>/survey/bimage_field_map.md

The point is to separate the fields that actually drive the loader from the
ones that only look like a format code.  The codec is selected by the header
word at 0x21 (``f21``), not by the old "format code" at 0x1c, which is the mip
count (``numLevels``).  Cross-tabs against the material decl key and the file
name suffix show which values go with which role.

No game files are modified.  This module only reads the generated indexes.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


# f21 -> payload kind.  Verified against every entry: 27,018/27,018 fit, and
# the exe's D3DFMT_FromOpts maps 3/4 -> 28 (RGBA8), 8/9 -> 61 (R8),
# 10 -> 71 (BC1), 11 -> 77 (BC3).  See docs/bimage_format.md.
F21_KIND = {3: "RGBA8", 4: "RGBA8", 8: "R8", 9: "R8", 10: "BC1", 11: "BC3"}
KIND_BYTES = {"RGBA8": 4.0, "R8": 1.0, "BC1": 0.5, "BC3": 1.0}

TEXTURE_TYPE = {0: "2D", 1: "3D", 2: "cubemap"}
FILTER = {0: "?", 1: "?", 2: "?", 3: "?", 4: "?", 5: "default"}
REPEAT = {0: "repeat", 1: "clamp", 2: "?", 3: "?", 4: "?", 5: "?"}

ROLE_KEYS = (
    "diffusemap", "bumpmap", "specularmap", "powermap", "powermapfullres",
    "diffusemap2", "bumpmap2", "transmap", "transmissionmap", "sparebumpmap",
    "sparespecularmap", "ssssscattermask", "translucencymask", "materialmap",
    "covermap", "spare1map", "spare2map", "specularcolormap", "detailnormalmap",
)


def load_indexes(work=None):
    work = work or config.WORK
    with open(os.path.join(work, "index", "bimages.json"), encoding="utf-8") as f:
        bimages = json.load(f)
    keys_path = os.path.join(work, "index", "decl_texture_keys.json")
    by_ref = {}
    if os.path.isfile(keys_path):
        with open(keys_path, encoding="utf-8") as f:
            by_ref = json.load(f).get("by_ref", {})
    return bimages, by_ref


def internal_name(name):
    n = name.replace("\\", "/")
    prefix = "generated/textures/"
    if n.startswith(prefix):
        n = n[len(prefix):]
    return n.rsplit(".", 1)[0].lower()


def decl_keys(entry, by_ref):
    if not by_ref:
        return ()
    return tuple(sorted(by_ref.get(internal_name(entry["name"]), ())))


def name_suffix(name):
    stem = os.path.splitext(os.path.basename(name))[0].lower()
    # Keep the last two underscore-separated tokens when the last one is a
    # platform/build suffix; otherwise keep the last token.
    toks = stem.split("_")
    for n in (4, 3, 2, 1):
        if len(toks) >= n:
            cand = "_" + "_".join(toks[-n:])
            if n == 1 or re.match(r"^(mask|dt|ht|plx|add|burn|wet|damage|c|n|s|p|m|i)$", toks[-1]):
                return cand if n > 1 else "_" + toks[-1]
    return "_" + toks[-1] if toks else ""


def classify(header):
    """Return the payload kind from the header word f21, cross-checked with size."""
    kind = F21_KIND.get(header.get("f21"))
    rec = header.get("top_record")
    if rec is None:
        return kind or "empty", None
    blocks = max(1, (rec["w"] + 3) // 4) * max(1, (rec["h"] + 3) // 4)
    px = rec["w"] * rec["h"]
    expected = {"RGBA8": px * 4, "R8": px, "BC1": blocks * 8, "BC3": blocks * 16}
    size_ok = kind is not None and rec["size"] == expected[kind]
    return kind or "unknown", size_ok


def build(work=None):
    bimages, by_ref = load_indexes(work)
    out = {
        "entries": len(bimages),
        "payload_kind": collections.Counter(),
        "size_conflicts": [],
        "f21": collections.Counter(),
        "texture_type": collections.Counter(),
        "b20": collections.Counter(),
        "filter": collections.Counter(),
        "repeat": collections.Counter(),
        "num_levels": collections.Counter(),
        "f21_by_key": collections.defaultdict(collections.Counter),
        "kind_by_key": collections.defaultdict(collections.Counter),
        "sig_by_key": collections.defaultdict(collections.Counter),
        "kind_by_suffix": collections.defaultdict(collections.Counter),
        "f21_by_suffix": collections.defaultdict(collections.Counter),
        "unreferenced": 0,
    }
    examples = collections.defaultdict(list)
    for e in bimages:
        h = e["header"]
        kind, size_ok = classify(h)
        out["payload_kind"][kind] += 1
        if not size_ok:
            out["size_conflicts"].append(
                {"name": e["name"], "f21": h.get("f21"), "size": h.get("top_record", {}).get("size")})
        out["f21"][h.get("f21")] += 1
        # 0x08 is the high half of the parsed flags_u64; 0x0c (textureType)
        # is its low half.  The old parser calls 0x1c "fmt"; it is numLevels.
        out["texture_type"][h.get("flags_u64", 0) & 0xffffffff] += 1
        out["b20"][h.get("b20")] += 1
        out["filter"][h.get("f25")] += 1
        out["repeat"][h.get("f29")] += 1
        out["num_levels"][h.get("fmt")] += 1
        suf = name_suffix(e["name"])
        out["kind_by_suffix"][suf][kind] += 1
        out["f21_by_suffix"][suf][h.get("f21")] += 1
        ks = decl_keys(e, by_ref)
        if not ks:
            out["unreferenced"] += 1
            ks = ("<unreferenced>",)
        for k in ks:
            out["f21_by_key"][k][h.get("f21")] += 1
            out["kind_by_key"][k][kind] += 1
            out["sig_by_key"][k][(h.get("b20"), h.get("f21"), h.get("f25"),
                                  h.get("f29"), h.get("fmt"))] += 1
            if len(examples[k]) < 3:
                examples[k].append(os.path.basename(e["name"]))
    # JSON-friendly
    res = {
        "entries": out["entries"],
        "payload_kind": dict(out["payload_kind"]),
        "size_conflicts": out["size_conflicts"][:50],
        "f21": {str(k): v for k, v in sorted(out["f21"].items())},
        "texture_type": {str(k): v for k, v in sorted(out["texture_type"].items())},
        "b20": {str(k): v for k, v in sorted(out["b20"].items())},
        "filter": {str(k): v for k, v in sorted(out["filter"].items())},
        "repeat": {str(k): v for k, v in sorted(out["repeat"].items())},
        "num_levels": {str(k): v for k, v in sorted(out["num_levels"].items())},
        "unreferenced": out["unreferenced"],
        "f21_by_key": {k: dict(v) for k, v in out["f21_by_key"].items()},
        "kind_by_key": {k: dict(v) for k, v in out["kind_by_key"].items()},
        "sig_by_key": {k: {str(sig): n for sig, n in v.items()}
                       for k, v in out["sig_by_key"].items()},
        "kind_by_suffix": {k: dict(v) for k, v in out["kind_by_suffix"].items()},
        "f21_by_suffix": {k: dict(v) for k, v in out["f21_by_suffix"].items()},
    }
    return res, examples


def render_md(res, examples):
    L = []
    L.append("# `.bimage` field map (generated)\n")
    L.append("Source: `%d` package entries; `%d` have no material-decl reference "
             "in the parsed decl text.\n" % (res["entries"], res["unreferenced"]))
    L.append("The codec is selected by the header word at `0x21` (`f21`), "
             "not by the word at `0x1c` (which is `numLevels`).\n")
    L.append("## Payload kind\n")
    L.append("| f21 | payload kind | bytes / pixel | entries |")
    L.append("|---:|---|---:|---:|")
    for f, kind in sorted(F21_KIND.items()):
        n = res["f21"].get(str(f), 0)
        if n:
            L.append("| %d | %s | %.1f | %d |" % (f, kind, KIND_BYTES[kind], n))
    L.append("")
    L.append("Total: " + ", ".join("%s %d" % (k, v) for k, v in sorted(res["payload_kind"].items())) + ".\n")
    if res["size_conflicts"]:
        L.append("Size conflicts between `f21` and the top-mip record: **%d** "
                 "(first: `%s`).\n" % (len(res["size_conflicts"]), res["size_conflicts"][0]))
    else:
        L.append("Every top-mip record size matches the kind implied by `f21`.\n")

    L.append("## Header words\n")
    L.append("| field | values seen | entries |")
    L.append("|---|---|---:|")
    for name, key in (("texture type (`0x0c`)", "texture_type"),
                      ("`b20` (`0x20`)", "b20"),
                      ("`f25` (`0x25`)", "filter"),
                      ("`f29` (`0x29`)", "repeat"),
                      ("`numLevels` (`0x1c`)", "num_levels")):
        vals = ", ".join("%s:%d" % (k, v) for k, v in sorted(res[key].items(), key=lambda kv: int(kv[0])))
        L.append("| %s | %s | %d |" % (name, vals, sum(res[key].values())))
    L.append("")

    L.append("## Role (decl key) vs codec\n")
    L.append("| decl key | entries | codec counts | f21 counts | example |")
    L.append("|---|---:|---|---|---|")
    keys = sorted(res["kind_by_key"], key=lambda k: -sum(res["kind_by_key"][k].values()))
    for k in keys:
        n = sum(res["kind_by_key"][k].values())
        if k == "<unreferenced>":
            continue
        L.append("| `%s` | %d | %s | %s | `%s` |" % (
            k, n,
            ", ".join("%s:%d" % (a, b) for a, b in sorted(res["kind_by_key"][k].items())),
            ", ".join("%s:%d" % (a, b) for a, b in sorted(res["f21_by_key"][k].items(), key=lambda kv: int(kv[0]))),
            examples[k][0] if examples.get(k) else ""))
    L.append("")

    L.append("## Name suffix vs codec\n")
    L.append("| suffix | entries | codec counts |")
    L.append("|---|---:|---|")
    for k in sorted(res["kind_by_suffix"], key=lambda k: -sum(res["kind_by_suffix"][k].values()))[:60]:
        L.append("| `%s` | %d | %s |" % (
            k, sum(res["kind_by_suffix"][k].values()),
            ", ".join("%s:%d" % (a, b) for a, b in sorted(res["kind_by_suffix"][k].items()))))
    L.append("")

    L.append("## Header signatures per role\n")
    L.append("Signature = `(b20, f21, f25, f29, numLevels)`.\n")
    for k in ROLE_KEYS:
        rows = res["sig_by_key"].get(k)
        if not rows:
            continue
        L.append("### `%s`\n" % k)
        L.append("| count | b20 | f21 | f25 | f29 | numLevels |")
        L.append("|---:|---:|---:|---:|---:|---:|")
        for sig, n in sorted(rows.items(), key=lambda kv: -kv[1])[:12]:
            b20, f21, f25, f29, lv = eval(sig) if isinstance(sig, str) else sig
            L.append("| %d | %d | %d | %d | %d | %d |" % (n, b20, f21, f25, f29, lv))
        L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", default=None, help="work folder (default: config.WORK)")
    a = ap.parse_args(argv)
    work = a.work or config.WORK
    config.ensure_work_dirs()
    res, examples = build(work)
    jp = os.path.join(work, "survey", "bimage_field_map.json")
    mp = os.path.join(work, "survey", "bimage_field_map.md")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    md = render_md(res, examples)
    with open(mp, "w", encoding="utf-8") as f:
        f.write(md)
    print(md[:4000])
    print("\nwrote", jp)
    print("wrote", mp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
