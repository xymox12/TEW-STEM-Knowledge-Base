#!/usr/bin/env python3
"""Build <IN_DIR>/materials.json from the raw material decls and vmtr atlas listings.

Reads (never modifies) files under IN_DIR (argv[1], default dump/gltf_inputs):
  materials_raw.json                 material name -> decl text (str) or null
  Losing_Grip_on_Ourselves_vmtr.vmtr  chapter atlas entries
  common_vmtr.vmtr                    common atlas entries
"""

import json
import os
import re
import sys
from collections import Counter

import sys
# usage: build_materials.py [IN_DIR] -- IN_DIR holds materials_raw.json and the two
# *_vmtr.vmtr files; writes IN_DIR/materials.json.  Default: dump/gltf_inputs.
IN_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join("dump", "gltf_inputs")
RAW_PATH = os.path.join(IN_DIR, "materials_raw.json")
OUT_PATH = os.path.join(IN_DIR, "materials.json")

# optional argv[2]: folder with the *_vmtr.vmtr files (default IN_DIR, e.g. <game>/virtualtextures)
# optional argv[3]: chapter atlas name (default Losing_Grip_on_Ourselves)
VT_DIR = sys.argv[2] if len(sys.argv) > 2 else IN_DIR
CHAPTER = sys.argv[3] if len(sys.argv) > 3 else "Losing_Grip_on_Ourselves"
COMMON = "common"
VMTR_FILES = [
    (CHAPTER, os.path.join(VT_DIR, CHAPTER + "_vmtr.vmtr")),
    (COMMON, os.path.join(VT_DIR, "common_vmtr.vmtr")),
]

NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
# quoted string | brace | bare word (separators: whitespace, '=', ',', ';' are skipped)
TOK_RE = re.compile(r'"([^"]*)"|([{}])|([^\s{}=",;]+)')
VMTR_DATA_RE = re.compile(
    r'^\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+"([^"]*)"\s*$'
)

# (rgb, keywords) in priority order; first rule with any keyword match wins.
PLACEHOLDER_RULES = [
    ([0.6, 0.75, 0.8], ["glass"]),
    ([0.45, 0.42, 0.40], ["metal", "iron", "steel", "pipe", "rust"]),
    ([0.45, 0.32, 0.2], ["wood", "plank", "board"]),
    ([0.55, 0.3, 0.25], ["brick"]),
    ([0.62, 0.6, 0.56], ["plaster", "wall", "concrete", "stone", "rock", "cliff",
                         "terrain", "ground", "floor", "tile"]),
    ([0.3, 0.45, 0.22], ["plant", "grass", "leaf", "foliage", "ivy", "bush", "tree"]),
    ([0.2, 0.35, 0.45], ["water", "sea", "lake"]),
    ([0.4, 0.05, 0.05], ["blood"]),
    ([0.85, 0.82, 0.72], ["paper", "newsp", "map"]),
    ([0.5, 0.45, 0.4], ["fabric", "cloth", "curtain"]),
]
DEFAULT_RGB = [0.6, 0.6, 0.6]


# ---------------------------------------------------------------- decl parsing

def tokenize(text):
    toks = []
    for m in TOK_RE.finditer(text):
        if m.group(1) is not None:
            toks.append(("s", m.group(1)))
        elif m.group(2) is not None:
            toks.append((m.group(2), None))
        else:
            toks.append(("w", m.group(3)))
    return toks


def scalar(tok):
    kind, val = tok
    if kind == "s":
        return val.replace("\\", "/")
    if NUM_RE.fullmatch(val):
        return float(val)
    return val


def find_close(toks, i):
    """Index of the '}' matching the '{' at toks[i], or None."""
    depth = 0
    for j in range(i, len(toks)):
        k = toks[j][0]
        if k == "{":
            depth += 1
        elif k == "}":
            depth -= 1
            if depth == 0:
                return j
    return None


def parse_brace(toks, i, stats):
    """toks[i] is '{'. Returns (value, next_index). Number lists -> list of floats,
    anything else -> nested dict of key/value pairs."""
    close = find_close(toks, i)
    if close is None:
        stats["problems"].append("unterminated '{' block")
        blk, _ = parse_block(toks, i + 1, stats)
        return blk, len(toks)
    inner = toks[i + 1:close]
    if all(k == "w" and NUM_RE.fullmatch(v) for k, v in inner):
        return [float(v) for _, v in inner], close + 1
    blk, end = parse_block(toks, i + 1, stats)
    return blk, end


def parse_block(toks, i, stats):
    """Parse key/value pairs until the matching '}' (or end of tokens)."""
    result = {}
    while i < len(toks):
        kind, val = toks[i]
        if kind == "}":
            return result, i + 1
        if kind == "{":
            stats["problems"].append("anonymous '{' block skipped")
            _, i = parse_brace(toks, i, stats)
            continue
        key = val
        i += 1
        if i >= len(toks) or toks[i][0] == "}":
            stats["problems"].append(f"key '{key}' has no value")
            continue
        if toks[i][0] == "{":
            value, i = parse_brace(toks, i, stats)
        else:
            value = scalar(toks[i])
            i += 1
        if key in result:
            stats["repeated"] += 1  # keep first occurrence
            continue
        result[key] = value
    return result, i


def parse_decl(text, stats):
    toks = tokenize(text)
    if text.count('"') % 2:
        stats["problems"].append("unbalanced double quote")
    if not toks or toks[0][0] != "{":
        stats["problems"].append("decl does not start with '{'")
        params, end = parse_block(toks, 0, stats)
    else:
        params, end = parse_block(toks, 1, stats)
    if end < len(toks):
        stats["problems"].append("content after closing '}' ignored")
    return params


# ---------------------------------------------------------------- vmtr parsing

def load_vmtr(atlas, path, problems):
    entries = {}
    dup = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            s = line.strip()
            if not s or s.startswith("//"):
                continue
            if lineno <= 3 and re.match(r"\d+\s*//", s):
                continue  # header version / count line
            m = VMTR_DATA_RE.match(line.rstrip("\r\n"))
            if not m:
                problems.append(f"{os.path.basename(path)}:{lineno}: unrecognised line: {s[:80]!r}")
                continue
            x, y, w, h = (int(m.group(i)) for i in (1, 2, 3, 4))
            key = m.group(8).lower().replace("\\", "/")
            if key in entries:
                dup += 1
                continue
            entries[key] = {"atlas": atlas, "x": x, "y": y, "w": w, "h": h}
    if dup:
        problems.append(f"{os.path.basename(path)}: {dup} duplicate name(s), first kept")
    return entries


# ---------------------------------------------------------------- placeholders

def kw_match(kw, tokens):
    # short keywords must match a whole token; longer ones match a token prefix
    if len(kw) <= 3:
        return kw in tokens
    return any(t.startswith(kw) for t in tokens)


def placeholder_rgb(name, params):
    surf = params.get("surfacetype")
    text = name + " " + (surf if isinstance(surf, str) else "")
    tokens = [t for t in re.split(r"[^a-z]+", text.lower()) if t]
    for rgb, kws in PLACEHOLDER_RULES:
        if any(kw_match(kw, tokens) for kw in kws):
            return list(rgb)
    return list(DEFAULT_RGB)


# ---------------------------------------------------------------- main

def as_str(v):
    return v if isinstance(v, str) else None


def as_float(v):
    return float(v) if isinstance(v, float) else None


def main():
    with open(RAW_PATH, encoding="utf-8") as fh:
        raw = json.load(fh)

    parse_problems = []  # (material name, message)
    vmtr_problems = []
    atlas_maps = {}
    for atlas, path in VMTR_FILES:
        atlas_maps[atlas] = load_vmtr(atlas, path, vmtr_problems)
    chapter_map, common_map = atlas_maps[CHAPTER], atlas_maps[COMMON]

    repeated_total = 0
    materials = {}
    for name, text in raw.items():
        stats = {"problems": [], "repeated": 0}
        has_decl = isinstance(text, str) and text.strip() != ""
        if has_decl:
            if "{" not in text:
                stats["problems"].append("decl has no '{' block")
            params = parse_decl(text, stats)
        else:
            params = {}
        repeated_total += stats["repeated"]
        for msg in stats["problems"]:
            parse_problems.append((name, msg))

        key = name.lower().replace("\\", "/")
        if key in chapter_map:
            vm = dict(chapter_map[key])
        elif key in common_map:
            vm = dict(common_map[key])
        else:
            vm = None

        wrap = as_float(params.get("wrap"))
        materials[name] = {
            "has_decl": has_decl,
            "params": params,
            "diffusemap": as_str(params.get("diffusemap")),
            "specularmap": as_str(params.get("specularmap")),
            "bumpmap": as_str(params.get("bumpmap")),
            "materialmap": as_str(params.get("materialmap")),
            "transmap": (as_str(params.get("transmap"))
                         or as_str(params.get("transmissionmap"))),
            "addprogram": as_str(params.get("addprogram")),
            "stageprogram": as_str(params.get("stageprogram")),
            "blendprogram": as_str(params.get("blendprogram")),
            "color": (params.get("color") if isinstance(params.get("color"), list)
                      else None),
            "wrap": wrap,
            "vmtr": vm,
            "placeholder_rgb": placeholder_rgb(name, params),
        }

    atlases = Counter(m["vmtr"]["atlas"] for m in materials.values() if m["vmtr"])
    summary = {
        "total": len(materials),
        "with_decl": sum(1 for m in materials.values() if m["has_decl"]),
        "with_vmtr_chapter": atlases.get(CHAPTER, 0),
        "with_vmtr_common": atlases.get(COMMON, 0),
        "with_neither": sum(1 for m in materials.values() if m["vmtr"] is None),
    }

    out = {"materials": materials, "summary": summary}
    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    changed = True
    try:
        if os.path.isfile(OUT_PATH):
            with open(OUT_PATH, encoding="utf-8") as fh:
                changed = fh.read() != text
    except (OSError, UnicodeDecodeError):
        pass
    if changed:                      # keep mtime stable so the textures step stays cached
        with open(OUT_PATH, "w", encoding="utf-8") as fh:
            fh.write(text)

    print("SUMMARY", json.dumps(summary))
    print(f"vmtr entries: chapter={len(chapter_map)} common={len(common_map)}")
    print(f"repeated decl keys skipped (first kept): {repeated_total}")
    print(f"decl parse problems: {len(parse_problems)} in "
          f"{len({n for n, _ in parse_problems})} material(s)")
    for name, msg in parse_problems[:20]:
        print(f"  [decl] {name}: {msg}")
    print(f"vmtr file problems: {len(vmtr_problems)}")
    for msg in vmtr_problems[:20]:
        print(f"  [vmtr] {msg}")
    print("wrote", OUT_PATH)


if __name__ == "__main__":
    sys.exit(main())
