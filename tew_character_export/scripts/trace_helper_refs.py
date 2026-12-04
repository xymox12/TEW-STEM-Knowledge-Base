#!/usr/bin/env python3
"""trace_helper_refs.py -- find every helper / limb-joint reference in the data.

Sources (read-only, package payloads through the map pipeline's reader):

1. `pl/pl0000.md6`, the player's text scene/network asset.  Its brace blocks
   are parsed and every occurrence of a target joint name is reported with the
   whole innermost enclosing record (an `expression`, an `event`, a `body`, a
   `meshKit` entry, ...).
2. `morpheme/binary/le64ng/pl/pl0000/pl0000.bmn`, the coat-outfit variant of
   the same network, as a secondary source.
3. Every unique `.decl` payload that the CP1 declaration search marked as
   containing `pl0000` or `sebastian` (`hierarchy_search/decl_broad_search.json`,
   `interesting_payloads`).  The scan keeps the enclosing brace block for text
   declarations and a printable byte window for compiled ones.

Outputs (git-ignored):
    config.WORK/helper_drivers/md6_refs.json
    config.WORK/helper_drivers/decl_refs.json
    config.WORK/helper_drivers/pl0000.md6   (extracted copy for inspection)
    config.WORK/helper_drivers/pl0000.bmn

Usage:
    python scripts/trace_helper_refs.py
"""
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config

HELPERS = [
    "l_sup_upperarm_00", "l_sup_upperarm_01", "l_sup_elbow", "l_sup_knee",
    "l_sup_forearm_00", "l_sup_forearm_01", "l_sleeve",
    "r_sup_upperarm_00", "r_sup_upperarm_01", "r_sup_elbow", "r_sup_knee",
    "r_sup_forearm_00", "r_sup_forearm_01", "r_sleeve",
]
LIMBS = [
    "l_hand", "r_hand", "l_forearm", "r_forearm", "l_upperarm", "r_upperarm",
    "l_shoulder", "r_shoulder", "l_thigh", "r_thigh", "l_shin", "r_shin",
]
TARGETS = HELPERS + LIMBS
TARGET_RE = re.compile(r"(?<![A-Za-z0-9_])(%s)(?![A-Za-z0-9_])"
                       % "|".join(sorted(map(re.escape, TARGETS), key=len, reverse=True)))
NAME_SET = set(TARGETS)


# --------------------------------------------------------------------- text
def _read_string(src, i):
    """Return (value, end_index) for a quoted string starting at src[i]."""
    j = i + 1
    while j < len(src) and src[j] != '"':
        j += 2 if src[j] == "\\" else 1
    return src[i + 1:j], min(j + 1, len(src))


def parse_blocks(src):
    """Split the id Tech text format into nested brace blocks.

    Returns a list of dicts with start/end offsets, header tokens, the parent
    index and the line number of the opening brace.  The two-byte CRLF line
    endings are handled by counting on '\n'.
    """
    blocks = []
    stack = []
    pending = []
    i = 0
    line = 1
    line_start = 0
    while i < len(src):
        c = src[i]
        if c == '"':
            value, end = _read_string(src, i)
            pending.append(value)
            line += src.count("\n", i, end)
            i = end
            continue
        if c == "\n":
            pending = []
            line += 1
            line_start = i + 1
            i += 1
            continue
        if c == "{":
            rec = {
                "start": i,
                "header": list(pending),
                "parent": stack[-1] if stack else None,
                "line": line,
                "path": [b["header"] for b in stack] + [list(pending)],
            }
            blocks.append(rec)
            stack.append(rec)
            pending = []
            i += 1
            continue
        if c == "}":
            if stack:
                rec = stack.pop()
                rec["end"] = i
            pending = []
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if c in "(),":
            i += 1
            continue
        j = i
        while j < len(src) and not src[j].isspace() and src[j] not in '{}()"':
            j += 1
        pending.append(src[i:j])
        i = j
    for rec in blocks:
        rec.setdefault("end", len(src))
    return blocks


def _header_text(rec):
    return " ".join('"%s"' % h if (" " in h or not h) else h for h in rec["header"])


def _path_text(rec):
    return " > ".join(_header_text({"header": h}) for h in rec["path"] if h)


def _line_of(src, pos):
    return src.count("\n", 0, pos) + 1


def _line_text(src, pos):
    a = src.rfind("\n", 0, pos) + 1
    b = src.find("\n", pos)
    return src[a:b if b >= 0 else len(src)].strip()


def _block_key(src, rec):
    """The first token on the block's header line (event, expression, body...)."""
    return rec["header"][0] if rec["header"] else ""


def block_records(src):
    blocks = parse_blocks(src)
    # smallest enclosing block for each match
    hits = defaultdict(list)
    for m in TARGET_RE.finditer(src):
        name = m.group(1)
        best = None
        for rec in blocks:
            if rec["start"] < m.start() < rec["end"]:
                if best is None or (rec["end"] - rec["start"]) < (best["end"] - best["start"]):
                    best = rec
        if best is not None:
            hits[id(best)].append({
                "name": name,
                "line": _line_of(src, m.start()),
                "field": _line_text(src, m.start()),
            })
    out = []
    for rec in blocks:
        ms = hits.get(id(rec))
        if not ms:
            continue
        text = src[rec["start"]:rec["end"] + 1]
        out.append({
            "section": _path_text(rec),
            "block": _header_text(rec) + " {",
            "line": rec["line"],
            "matches": ms,
            "names": sorted({m["name"] for m in ms}),
            "text": text if len(text) <= 8000 else text[:8000] + "...[truncated]",
        })
    return out


# ------------------------------------------------------------------ packages
def load_inventory():
    path = config.WORK / "hierarchy_search" / "package_inventory.json"
    if not path.is_file():
        raise SystemExit("missing %s (CP1 package inventory)" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def entry_lookup(inv):
    """(package, resource) -> first entry index."""
    lut = {}
    for package, details in inv["packages"].items():
        for e in details.get("entries", []):
            lut.setdefault((package, e["name"]), e["index"])
    return lut


def payloads_named(inv, name):
    out = []
    for package, details in inv["packages"].items():
        for e in details.get("entries", []):
            if e["name"] == name:
                out.append((package, e["index"]))
    return out


def extract_named(inv, name, out_path):
    config.add_map_scripts_to_path()
    from tango_extract import Package
    seen = set()
    for package, index in payloads_named(inv, name):
        pkg = Package(str(config.BASE / (package + ".tangoresource")))
        data = pkg.payload(index)
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        out_path.write_bytes(data)
        return {"name": name, "package": package, "entry_index": index,
                "bytes": len(data), "sha256": digest, "path": str(out_path)}
    return None


def payload_kind(data):
    if data[:4] == b"\x1a6MM":
        return "md6mesh_payload"
    if data[:1] in (b"{", b"\r", b"\n") or b"{\r\n" in data[:8]:
        return "text"
    return "binary"


def expression_table(src):
    """All expression records in a text asset, as (scale, joint, joint_ref)."""
    out = []
    blocks = parse_blocks(src)
    for rec in blocks:
        if not rec["path"] or [h.lower() for h in rec["path"][-1][:1]] != ["expression"]:
            continue
        text = src[rec["start"]:rec["end"] + 1]
        m = re.search(r"scale\s*\(\s*([^)]*)\)", text)
        j = re.search(r'joint\s+"([^"]+)"', text)
        jr = re.search(r'joint_ref\s+"([^"]+)"', text)
        if m and j and jr:
            out.append({"scale": " ".join(m.group(1).split()),
                        "joint": j.group(1), "joint_ref": jr.group(1)})
    return out


def scan_text_asset(path, label):
    src = path.read_bytes().decode("latin-1", "replace")
    records = block_records(src)
    summary = Counter()
    for r in records:
        summary[(r["section"].split(" > ")[0], r["block"].split()[0] if r["block"] else "")] += 1
    return records, {("%s/%s" % k): v for k, v in summary.items()}, expression_table(src)


def scan_decls(inv, out):
    broad = json.loads((config.WORK / "hierarchy_search" / "decl_broad_search.json")
                       .read_text(encoding="utf-8"))
    lut = entry_lookup(inv)
    config.add_map_scripts_to_path()
    from tango_extract import Package

    by_package = defaultdict(list)
    for rec in broad["interesting_payloads"]:
        loc = rec["locations"][0]
        key = (loc["package"], loc["resource"])
        index = lut.get(key)
        if index is None:
            continue
        by_package[loc["package"]].append((rec, index, loc["resource"]))

    results = []
    scanned = 0
    missing = 0
    for package in sorted(by_package):
        pkg = Package(str(config.BASE / (package + ".tangoresource")))
        for rec, index, resource in by_package[package]:
            try:
                data = pkg.payload(index)
            except Exception:                                  # noqa: BLE001
                missing += 1
                continue
            scanned += 1
            text = data.decode("latin-1", "replace")
            matches = []
            for m in TARGET_RE.finditer(text):
                name = m.group(1)
                matches.append({
                    "name": name,
                    "offset": m.start(),
                    "snippet": text[max(0, m.start() - 90):m.start() + len(name) + 90]
                    .replace("\r", " ").replace("\n", " "),
                })
            if not matches:
                continue
            kind = payload_kind(data)
            blocks = []
            exprs = []
            if kind == "text":
                try:
                    blocks = block_records(text)
                    exprs = expression_table(text)
                except Exception:                              # noqa: BLE001
                    blocks = []
            results.append({
                "resource": resource,
                "package": package,
                "sha256": rec["sha256"],
                "bytes": rec["bytes"],
                "content_kind": rec.get("content_kind"),
                "payload_kind": kind,
                "header_hex": data[:16].hex(" "),
                "has_joint_ref": "joint_ref" in text,
                "has_expression": "expression" in text,
                "has_event": "event " in text,
                "has_scale": "scale (" in text,
                "target_identifiers": rec.get("target_identifiers", []),
                "matches": matches,
                "blocks": blocks,
                "expressions": exprs,
            })
        del pkg
    out.write_text(json.dumps({
        "scope": "unique decl payloads flagged with pl0000 or sebastian by the CP1 "
                 "declaration search; all target joint names searched as ASCII tokens",
        "payloads_in_candidate_index": sum(len(v) for v in by_package.values()),
        "payloads_scanned": scanned,
        "payload_errors": missing,
        "resources_with_matches": len(results),
        "resources": results,
    }, indent=1), encoding="utf-8")
    return results, scanned


def main():
    config.ensure_work_dirs()
    out = config.WORK / "helper_drivers"
    out.mkdir(parents=True, exist_ok=True)
    inv = load_inventory()

    md6 = extract_named(inv, "pl/pl0000.md6", out / "pl0000.md6")
    bmn = extract_named(inv, "morpheme/binary/le64ng/pl/pl0000/pl0000.bmn",
                        out / "pl0000.bmn")
    print("pl0000.md6:", md6)
    print("pl0000.bmn:", bmn)

    md6_records, md6_summary, md6_exprs = scan_text_asset(out / "pl0000.md6", "pl0000.md6")
    bmn_records, bmn_summary, bmn_exprs = scan_text_asset(out / "pl0000.bmn", "pl0000.bmn")
    (out / "md6_refs.json").write_text(json.dumps({
        "sources": [x for x in (md6, bmn) if x],
        "pl0000_md6": {"summary": md6_summary, "records": md6_records,
                       "expressions": md6_exprs},
        "pl0000_bmn": {"summary": bmn_summary, "records": bmn_records,
                       "expressions": bmn_exprs},
    }, indent=1), encoding="utf-8")

    decls, scanned = scan_decls(inv, out / "decl_refs.json")

    # Compare every expression table found in the text declarations.
    tables = Counter()
    examples = {}
    for r in decls:
        if r["expressions"]:
            key = tuple((e["scale"], e["joint"], e["joint_ref"]) for e in r["expressions"])
            tables[key] += 1
            examples.setdefault(key, (r["resource"], r["sha256"]))
    for key, label in ((tuple((e["scale"], e["joint"], e["joint_ref"]) for e in md6_exprs),
                        "pl0000.md6"),
                       (tuple((e["scale"], e["joint"], e["joint_ref"]) for e in bmn_exprs),
                        "pl0000.bmn")):
        tables[key] += 1
        examples.setdefault(key, (label, ""))

    print("pl0000.md6 records with target names: %d" % len(md6_records))
    for key, count in sorted(md6_summary.items(), key=lambda kv: -kv[1]):
        print("  %-60s %d" % (key, count))
    print("pl0000.bmn records with target names: %d" % len(bmn_records))
    for key, count in sorted(bmn_summary.items(), key=lambda kv: -kv[1]):
        print("  %-60s %d" % (key, count))
    print("decl payloads scanned: %d; resources with a target name: %d"
          % (scanned, len(decls)))
    print("payload kinds with matches:", dict(Counter(r["payload_kind"] for r in decls)))
    print("payloads containing the word joint_ref:", sum(r["has_joint_ref"] for r in decls))
    print("unique expression tables: %d" % len(tables))
    for key, count in tables.most_common():
        print("  x%-3d %s (%d records)" % (count, examples[key][0], len(key)))
        for scale, joint, ref in key:
            print("        scale ( %s )  %-22s <- %s" % (scale, joint, ref))
    print("written:", out / "md6_refs.json", out / "decl_refs.json")


if __name__ == "__main__":
    main()
