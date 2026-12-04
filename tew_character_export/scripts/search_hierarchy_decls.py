#!/usr/bin/env python3
"""Inspect package declarations for model and hierarchy references.

Uses the read-only package inventory produced by hierarchy-search checkpoint 1
to select target-related `.decl` resources or, with ``--full``, scan every
`.decl` payload copy and every package directory name for AF/IK-related
resources. Payloads are hashed one at a time; the output preserves only
high-signal strings, reference names, and aggregate counts under config.WORK.

No game executable is run. No package payload is extracted to the repository.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import config  # noqa: E402

config.add_map_scripts_to_path()
import tango_extract  # noqa: E402

OUT = config.WORK / "hierarchy_search" / "decl_investigation.json"
FULL_OUT = config.WORK / "hierarchy_search" / "decl_broad_search.json"
ANIM_HASH_OUT = config.WORK / "hierarchy_search" / "pl0010_animation_hashes.json"
INDEX = config.WORK / "hierarchy_search" / "package_inventory.json"
KEY_TERMS = re.compile(
    r"(?i)\b(model|mesh|skeleton|joint|anim(?:ation)?|motion|morpheme|"
    r"af|articulated|ik|inverse.?kinematic|constraint|group|channel|"
    r"remap|inherit|parent|bind|retarget|root)\b"
)
PATH_REF = re.compile(
    r"(?i)(?:[a-z0-9_@.-]+/)*[a-z0-9_@.-]+\.(?:decl|md6mesh|"
    r"md6anim|bmd6anim|bma|bmn|md6|bmd6model|af|afm|afg|anm)\b"
)
DECL_WORDS = re.compile(
    r"(?i)(?:^|/)(?:skeleton|jointgroup|ik|afdef|morpheme|"
    r"constraint|channel|remap|inherit|rig)(?:/|[._-])"
)
ASCII_RUNS = re.compile(rb"[\x20-\x7e]{4,}")
CONTROL_BYTES = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
QUICK_SCAN = re.compile(
    rb"pl0000|pl0010|sebastian|articulated|idaf|ragdoll|skeleton|joint|"
    rb"constraint|channel|remap|retarget|morpheme|inverse.?kinematic|"
    rb"\bik\b|\baf\b|parent|bind|inherit"
)
ANCHORS = {
    "af_articulated": re.compile(rb"(?i)\barticulated[ _-]*figure\b|\bidaf(?:entity)?\b"),
    "af_standalone": re.compile(rb"(?i)\baf\b"),
    "ik": re.compile(rb"(?i)\bik\b|inverse[ _-]*kinematic"),
    "ragdoll": re.compile(rb"(?i)\bragdoll\b"),
    "skeleton": re.compile(rb"(?i)\bskeleton\b"),
    "joint_or_group": re.compile(rb"(?i)\bjoint(?:s)?\b|joint[ _-]*group"),
    "constraint": re.compile(rb"(?i)\bconstraints?\b"),
    "channel": re.compile(rb"(?i)\bchannels?\b"),
    "remap": re.compile(rb"(?i)\bremap(?:ping)?\b"),
    "parent_or_bind": re.compile(rb"(?i)\bparent\b|\bbind(?:pose|frame|matrix)?\b"),
    "inherit": re.compile(rb"(?i)\binherit(?:ance)?\b"),
    "morpheme": re.compile(rb"(?i)\bmorpheme[a-z_]*\b"),
}
TARGET_MARKERS = {
    "pl0000": re.compile(rb"(?i)\bpl0000\b"),
    "pl0010": re.compile(rb"(?i)\bpl0010\b"),
    "sebastian": re.compile(rb"(?i)\bsebastian\b"),
}
HIGH_SIGNAL = {"af_articulated", "ik", "ragdoll", "skeleton", "joint_or_group",
               "constraint", "channel", "remap", "parent_or_bind"}
PATH_REF = re.compile(
    r"(?i)(?:[a-z0-9_@.-]+/)*[a-z0-9_@.-]+\.(?:decl|md6mesh|"
    r"md6anim|bmd6anim|bma|bmn|md6|bmd6model|af|afm|afg|anm|ik|skel)\b"
)
NON_DECL_SUFFIXES = (".af", ".afm", ".afg", ".ik", ".ikdef", ".ragdoll",
                     ".skel", ".skeleton", ".jointgroup", ".bmd6anim", ".md6anim")
NON_DECL_PATH = re.compile(r"(?i)(?:^|/)(?:af|afdef|ik|ikdef|ragdoll|skeleton|jointgroup)(?:/|$)")


def rank_path(name):
    """Return an inclusion rank and reason; higher priority is read first."""
    n = name.lower().replace("\\", "/")
    if not n.endswith(".decl"):
        return None
    if n.startswith("generated/decls/md6def/pl/"):
        return (0, "player_model_decl_family")
    if (n.startswith("generated/decls/entitydef/player") or
            "/entitydef/ai/npc/pl/" in n or "sebastian" in n):
        return (1, "player_or_sebastian_entity_decl")
    if DECL_WORDS.search(n):
        return (2, "hierarchy_token_in_decl_path")
    return None


def display_text(blob):
    return blob.decode("utf-8", errors="replace").replace("\x00", " ")


def printable_strings(blob):
    """Extract ASCII runs from compiled declaration payloads."""
    return [(m.start(), m.group(0).decode("ascii", errors="ignore"))
            for m in ASCII_RUNS.finditer(blob)]


def put_out(out, result):
    out = Path(out)
    if not out.is_absolute():
        out = config.WORK / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out), **result["counts"]}, indent=2), flush=True)


def scan_full(index, out):
    """Stream every declaration copy and index high-signal names/strings."""
    all_decl_copies = 0
    total_bytes = 0
    package_stats = {}
    payload_hashes = set()
    analysis_by_hash = {}
    path_hashes = defaultdict(set)
    copy_kind_counts = Counter()
    unique_kind_by_hash = {}
    marker_copy_counts = Counter()
    marker_hashes = defaultdict(set)
    marker_kind_copy_counts = Counter()
    marker_kind_hashes = defaultdict(set)
    target_copy_counts = Counter()
    target_hashes = defaultdict(set)
    cooccurrence_copies = Counter()
    cooccurrence_hashes = defaultdict(set)
    interesting = {}
    ref_rows = {}
    all_resource_names = set()
    non_decl_rows = {}
    package_names = sorted(index["packages"])

    for package_no, package in enumerate(package_names, 1):
        package_path = config.BASE / (package + ".tangoresource")
        if not package_path.is_file():
            package_stats[package] = {"error": "package_missing"}
            print("[%d/%d] %s missing" % (package_no, len(package_names), package), flush=True)
            continue
        pkg = tango_extract.Package(str(package_path))
        p_count = 0
        p_bytes = 0
        p_hashes = set()
        for entry_no, entry in enumerate(pkg.entries):
            name = pkg.name_of(entry[0]).replace("\\", "/")
            nlow = name.lower()
            all_resource_names.add(nlow)
            comp_size, uncomp_size = entry[2], entry[3]
            if not nlow.endswith(".decl") and (
                    nlow.endswith(NON_DECL_SUFFIXES) or NON_DECL_PATH.search(nlow)):
                non_decl_rows.setdefault((package, nlow), {
                    "package": package, "name": name,
                    "compressed_bytes": comp_size, "uncompressed_bytes": uncomp_size,
                })
            if not nlow.endswith(".decl"):
                continue

            p_count += 1
            p_bytes += uncomp_size
            all_decl_copies += 1
            try:
                blob = pkg.payload(entry_no)
            except Exception as exc:
                copy_kind_counts["decode_error"] += 1
                continue
            digest = hashlib.sha256(blob).hexdigest()
            payload_hashes.add(digest)
            p_hashes.add(digest)
            path_hashes[nlow].add(digest)
            is_text = CONTROL_BYTES.search(blob) is None
            kind = "text" if is_text else "compiled_or_mixed"
            copy_kind_counts[kind] += 1
            if digest not in unique_kind_by_hash:
                unique_kind_by_hash[digest] = kind
            cached = analysis_by_hash.get(digest)
            if cached is None:
                low_blob = blob.lower()
                if not QUICK_SCAN.search(low_blob):
                    cached = {"content_kind": kind, "anchors": [], "targets": [],
                              "snippets": [], "path_refs": []}
                else:
                    # Text payloads are searched directly. For compiled data,
                    # only printable ASCII runs are examined after this cheap
                    # prefilter to reduce binary false positives.
                    if is_text:
                        scan_blob = blob
                        strings = [(m.start(), m.group(0)) for m in ASCII_RUNS.finditer(blob)]
                    else:
                        strings = [(m.start(), m.group(0)) for m in ASCII_RUNS.finditer(blob)]
                        scan_blob = b"\n".join(value for _, value in strings)
                    found = {key for key, pat in ANCHORS.items() if pat.search(scan_blob)}
                    targets = {key for key, pat in TARGET_MARKERS.items() if pat.search(scan_blob)}
                    snippets = []
                    ref_set = set()
                    if targets or (found & HIGH_SIGNAL):
                        for offset, raw_string in strings:
                            if len(snippets) < 12 and (
                                    any(pat.search(raw_string) for pat in ANCHORS.values()) or
                                    any(pat.search(raw_string) for pat in TARGET_MARKERS.values())):
                                snippets.append({
                                    "byte_offset": offset,
                                    "text": raw_string.decode("ascii", errors="replace")[:400],
                                })
                            ascii_string = raw_string.decode("ascii", errors="ignore")
                            for match in PATH_REF.finditer(ascii_string):
                                ref = match.group(0).replace("\\", "/")
                                rlow = ref.lower()
                                if (rlow.endswith(NON_DECL_SUFFIXES) or
                                        rlow.endswith((".bma", ".md6mesh", ".md6", ".bmn")) or
                                        any(t in rlow for t in ("pl0000", "pl0010", "sebastian", "ragdoll", "skeleton", "joint", "/ik/", "/af/"))):
                                    ref_set.add(ref)
                    cached = {
                        "content_kind": kind,
                        "anchors": sorted(found),
                        "targets": sorted(targets),
                        "snippets": snippets,
                        "path_refs": sorted(ref_set),
                    }
                analysis_by_hash[digest] = cached

            found = set(cached["anchors"])
            targets = set(cached["targets"])
            # Keep resource-name identifiers separate from identifiers in data.
            for key in TARGET_MARKERS:
                if key in nlow:
                    target_copy_counts["path:" + key] += 1
                    target_hashes["path:" + key].add(digest)
            for key in targets:
                target_copy_counts["content:" + key] += 1
                target_hashes["content:" + key].add(digest)
            for key in found:
                marker_copy_counts[key] += 1
                marker_hashes[key].add(digest)
                marker_kind_copy_counts[(kind, key)] += 1
                marker_kind_hashes[(kind, key)].add(digest)
            if targets and found:
                combo = "+".join(sorted(targets)) + " x " + "+".join(sorted(found))
                cooccurrence_copies[combo] += 1
                cooccurrence_hashes[combo].add(digest)

            if targets or (found & HIGH_SIGNAL):
                meta = interesting.setdefault(digest, {
                    "sha256": digest, "bytes": len(blob), "content_kind": kind,
                    "anchors": sorted(found), "target_identifiers": sorted(targets),
                    "locations": [], "snippets": [],
                })
                location = {"package": package, "resource": name}
                if location not in meta["locations"] and len(meta["locations"]) < 100:
                    meta["locations"].append(location)
                if not meta["snippets"]:
                    meta["snippets"] = list(cached["snippets"])

            for ref in cached["path_refs"]:
                rlow = ref.lower()
                row = ref_rows.setdefault(rlow, {"reference": ref, "copies": 0,
                                                 "sources": []})
                row["copies"] += 1
                src = {"package": package, "resource": name, "sha256": digest}
                if src not in row["sources"] and len(row["sources"]) < 30:
                    row["sources"].append(src)

            if (entry_no + 1) % 5000 == 0:
                print("[%d/%d] %s entries %d/%d decls %d" %
                      (package_no, len(package_names), package, entry_no + 1,
                       len(pkg.entries), p_count), flush=True)

        package_stats[package] = {
            "decl_copies": p_count,
            "uncompressed_decl_bytes": p_bytes,
            "unique_payload_hashes": len(p_hashes),
            "package_entry_count": len(pkg.entries),
        }
        total_bytes += p_bytes
        del pkg
        print("[%d/%d] %s: %d decl copies, %.1f MiB" %
              (package_no, len(package_names), package, p_count, p_bytes / 1048576), flush=True)

    name_path_counts = Counter()
    for name in path_hashes:
        for key in TARGET_MARKERS:
            if key in name:
                name_path_counts[key] += 1
    multi_hash_paths = [
        {"resource": name, "payload_variant_count": len(hashes),
         "sha256": sorted(hashes)}
        for name, hashes in path_hashes.items() if len(hashes) > 1
    ]

    # Build suffix lookup once so reference resolution stays linear in the
    # number of package paths, rather than rescanning the full catalog per ref.
    suffix_index = defaultdict(list)
    for path_name in all_resource_names:
        parts = path_name.split("/")
        for cut in range(1, len(parts)):
            suffix_index["/".join(parts[cut:])].append(path_name)
    resolved_refs = []
    for ref, row in sorted(ref_rows.items()):
        if ref in all_resource_names:
            status, matches = "exact", [ref]
        else:
            matches = sorted(suffix_index.get(ref, []))
            status = "unique_suffix" if len(matches) == 1 else (
                "ambiguous_suffix" if matches else "unresolved")
        resolved_refs.append({**row, "status": status, "matched_resources": matches[:20]})

    anchor_summary = {
        name: {"payload_copies": marker_copy_counts[name],
               "unique_payload_hashes": len(marker_hashes[name]),
               "text_payload_copies": marker_kind_copy_counts[("text", name)],
               "text_unique_hashes": len(marker_kind_hashes[("text", name)]),
               "compiled_or_mixed_payload_copies": marker_kind_copy_counts[("compiled_or_mixed", name)],
               "compiled_or_mixed_unique_hashes": len(marker_kind_hashes[("compiled_or_mixed", name)])}
        for name in ANCHORS
    }
    target_summary = {
        name: {"unique_resource_paths": name_path_counts[name],
               "copies_with_path_marker": target_copy_counts["path:" + name],
               "payload_copies_with_content_marker": target_copy_counts["content:" + name],
               "unique_hashes_with_content_marker": len(target_hashes["content:" + name])}
        for name in TARGET_MARKERS
    }
    result = {
        "scope": "all `.decl` package payload copies in the 29 package inventory, searched one payload at a time; package directories also checked for AF/IK/ragdoll/skeleton resource names",
        "limits": {"decl_payload_size_cap_bytes": None,
                   "string_method": "plain text scanned directly; compiled/mixed payloads searched through printable ASCII runs",
                   "sample_location_cap_per_hash": 100,
                   "sample_snippet_cap_per_hash": 12},
        "counts": {
            "package_count": len(package_names),
            "decl_package_copies": all_decl_copies,
            "decl_uncompressed_bytes_read": total_bytes,
            "unique_resource_paths": len(path_hashes),
            "unique_payload_hashes": len(payload_hashes),
            "text_payload_copies": copy_kind_counts["text"],
            "compiled_or_mixed_payload_copies": copy_kind_counts["compiled_or_mixed"],
            "decode_errors": copy_kind_counts["decode_error"],
            "resource_paths_with_multiple_payload_hashes": len(multi_hash_paths),
            "non_decl_af_ik_name_candidates": len(non_decl_rows),
            "decl_reference_paths_filtered": len(resolved_refs),
            "target_anchor_cooccurrence_combinations": len(cooccurrence_copies),
        },
        "anchor_summary": anchor_summary,
        "target_identifier_summary": target_summary,
        "target_anchor_cooccurrence": {
            key: {"payload_copies": cooccurrence_copies[key],
                  "unique_payload_hashes": len(cooccurrence_hashes[key])}
            for key in sorted(cooccurrence_copies)
        },
        "multi_hash_resource_paths": sorted(multi_hash_paths, key=lambda x: x["resource"].lower()),
        "interesting_payloads": sorted(interesting.values(), key=lambda x: (x["target_identifiers"] == [], x["sha256"])),
        "decl_references": resolved_refs,
        "non_decl_af_ik_resource_names": sorted(non_decl_rows.values(), key=lambda x: (x["name"].lower(), x["package"])),
        "package_stats": package_stats,
    }
    put_out(out, result)
    return 0


def hash_pl0010_animation_names(inventory_path, out):
    """Hash full-directory-table matches for pl0010 animation resources."""
    source = Path(inventory_path)
    if not source.is_absolute():
        source = config.WORK / source
    if not source.is_file():
        raise FileNotFoundError(source)
    data = json.loads(source.read_text(encoding="utf-8"))
    candidates = {}
    for row in data.get("non_decl_af_ik_resource_names", []):
        name = row["name"].replace("\\", "/")
        low = name.lower()
        if "_pl0010_" in low and low.endswith((".md6anim", ".bmd6anim")):
            candidates.setdefault(row["package"], set()).add(low)

    rows = []
    for package in sorted(candidates):
        path = config.BASE / (package + ".tangoresource")
        if not path.is_file():
            continue
        pkg = tango_extract.Package(str(path))
        wanted = candidates[package]
        for i, entry in enumerate(pkg.entries):
            name = pkg.name_of(entry[0]).replace("\\", "/")
            if name.lower() not in wanted:
                continue
            blob = pkg.payload(i)
            rows.append({
                "package": package,
                "resource": name,
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
            })
        del pkg

    by_ext = defaultdict(list)
    for row in rows:
        by_ext[Path(row["resource"]).suffix.lower()].append(row)
    summary = {}
    for ext, ext_rows in sorted(by_ext.items()):
        summary[ext] = {
            "package_copies": len(ext_rows),
            "unique_paths": len({r["resource"].lower() for r in ext_rows}),
            "uncompressed_bytes": sum(r["bytes"] for r in ext_rows),
            "unique_payload_hashes": len({r["sha256"] for r in ext_rows}),
            "packages": sorted({r["package"] for r in ext_rows}),
        }
    result = {
        "scope": "directory-table hits named *_pl0010_*.md6anim or *.bmd6anim; payloads hashed after selection",
        "source": str(source.relative_to(config.WORK)).replace("\\", "/")
                  if source.is_relative_to(config.WORK) else source.name,
        "counts": {"package_copies": len(rows),
                   "unique_paths": len({r["resource"].lower() for r in rows}),
                   "unique_payload_hashes": len({r["sha256"] for r in rows})},
        "by_extension": summary,
        "resources": sorted(rows, key=lambda r: (r["resource"].lower(), r["package"])),
    }
    put_out(out, result)
    return 0


def select_candidates(index, max_files):
    rows = []
    for package, pdata in index["packages"].items():
        for ent in pdata["entries"]:
            rank = rank_path(ent["name"])
            if rank is None:
                continue
            rows.append({
                "package": package,
                "index": ent["index"],
                "name": ent["name"].replace("\\", "/"),
                "compressed_bytes": ent["compressed_bytes"],
                "uncompressed_bytes": ent["uncompressed_bytes"],
                "rank": rank[0],
                "reason": rank[1],
            })
    rows.sort(key=lambda r: (r["rank"], r["name"].lower(), r["package"]))
    selected = rows[:max_files]
    return rows, selected


def inspect_package(package, rows, max_payload_bytes):
    path = config.BASE / (package + ".tangoresource")
    if not path.is_file():
        return [], [{"package": package, "error": "package_missing"}]
    pkg = tango_extract.Package(str(path))
    docs, skipped = [], []
    for ent in rows:
        if ent["uncompressed_bytes"] > max_payload_bytes:
            skipped.append({
                "package": package,
                "name": ent["name"],
                "reason": "payload_limit",
                "uncompressed_bytes": ent["uncompressed_bytes"],
            })
            continue
        try:
            blob = pkg.payload(ent["index"])
        except Exception as exc:  # keep the audit useful if one candidate is malformed
            skipped.append({"package": package, "name": ent["name"],
                            "reason": "decode_error", "detail": str(exc)[:200]})
            continue
        text = display_text(blob)
        printable_ratio = sum((b in (9, 10, 13) or 32 <= b < 127) for b in blob) / max(1, len(blob))
        if printable_ratio >= 0.80:
            scan_lines = [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1)]
            content_kind = "text"
        else:
            scan_lines = [(offset, value) for offset, value in printable_strings(blob)]
            content_kind = "compiled_or_mixed"
        hits = []
        ref_set = set()
        for lineno, line in scan_lines:
            if KEY_TERMS.search(line) and len(hits) < 60:
                hits.append({"line_or_byte_offset": lineno, "text": line[:300]})
            ref_set.update(m.group(0).replace("\\", "/") for m in PATH_REF.finditer(line))
        refs = sorted(ref_set)
        docs.append({
            "package": package,
            "name": ent["name"],
            "sha256": hashlib.sha256(blob).hexdigest(),
            "bytes": len(blob),
            "content_kind": content_kind,
            "printable_ratio": round(printable_ratio, 4),
            "reason": ent["reason"],
            "keyword_line_count_capped": len(hits),
            "keyword_lines": hits,
            "path_refs": refs,
        })
    del pkg
    return docs, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--full", action="store_true",
                    help="scan every .decl payload copy plus AF/IK-related resource names in all package directory tables")
    ap.add_argument("--hash-pl0010-animations", action="store_true",
                    help="hash all pl0010-named md6anim/bmd6anim entries found by a prior full scan")
    ap.add_argument("--max-files", type=int, default=1000,
                    help="maximum candidate package entries to read (default 1000)")
    ap.add_argument("--max-payload-bytes", type=int, default=3 * 1024 * 1024,
                    help="skip larger uncompressed decls (default 3 MiB)")
    ap.add_argument("--out", default=None,
                    help="JSON result path (default under configured work folder)")
    args = ap.parse_args(argv)

    if not INDEX.is_file():
        ap.error("missing hierarchy-search package inventory: %s" % INDEX)
    if args.hash_pl0010_animations:
        return hash_pl0010_animation_names(FULL_OUT, ANIM_HASH_OUT)
    index = json.loads(INDEX.read_text(encoding="utf-8"))
    if args.full:
        return scan_full(index, args.out or FULL_OUT)
    args.out = args.out or OUT
    candidates, selected = select_candidates(index, max(0, args.max_files))
    by_pkg = defaultdict(list)
    for row in selected:
        by_pkg[row["package"]].append(row)

    docs, skipped = [], []
    for package in sorted(by_pkg):
        got, skip = inspect_package(package, by_pkg[package], args.max_payload_bytes)
        docs.extend(got)
        skipped.extend(skip)

    # Count copies and content identities without folding different declarations
    # that merely share a basename.
    by_name = defaultdict(list)
    for doc in docs:
        by_name[doc["name"].lower()].append(doc)
    copy_summary = []
    for name, copies in sorted(by_name.items()):
        copy_summary.append({
            "name": name,
            "package_copies": len(copies),
            "unique_sha256": sorted({x["sha256"] for x in copies}),
            "packages": sorted(x["package"] for x in copies),
        })

    present_paths = set(by_name)
    resource_paths = {
        entry["name"].replace("\\", "/").lower()
        for pdata in index["packages"].values() for entry in pdata["entries"]
    }
    edges = []
    for doc in docs:
        for ref in doc["path_refs"]:
            target = ref.lower()
            if target in resource_paths:
                status, matched = "exact_resource_path", [target]
            else:
                matches = sorted(p for p in resource_paths if p.endswith("/" + target))
                if len(matches) == 1:
                    status, matched = "unique_suffix_match", matches
                elif matches:
                    status, matched = "ambiguous_suffix_match", matches[:12]
                else:
                    status, matched = "no_inventory_path_match", []
            if target.endswith(".decl") and target in present_paths:
                status = "candidate_decl_present"
            edges.append({"from": doc["name"], "package": doc["package"],
                          "to": ref, "status": status, "matched_resource_paths": matched})
    # Duplicate identical text copies do not multiply evidence edges.
    edge_map = {(e["from"].lower(), e["to"].lower(), e["status"]): e for e in edges}

    result = {
        "scope": "bounded `.decl` text inspection from package inventory; no game execution",
        "source_inventory": str(INDEX.relative_to(config.WORK)).replace("\\", "/"),
        "limits": {"max_candidate_package_entries": args.max_files,
                   "max_uncompressed_payload_bytes": args.max_payload_bytes},
        "counts": {
            "package_count_indexed": len(index["packages"]),
            "candidate_package_entries_before_cap": len(candidates),
            "candidate_entries_read_selected": len(selected),
            "decl_payloads_read": len(docs),
            "unique_decl_paths_read": len(by_name),
            "decl_package_copies_read": len(docs),
            "unique_sha256_payloads": len({d["sha256"] for d in docs}),
            "text_payloads": sum(d["content_kind"] == "text" for d in docs),
            "compiled_or_mixed_payloads": sum(d["content_kind"] != "text" for d in docs),
            "skipped_candidates": len(skipped),
            "named_edges_unique": len(edge_map),
            "candidate_reasons": dict(Counter(r["reason"] for r in selected)),
            "read_reasons": dict(Counter(d["reason"] for d in docs)),
        },
        "candidate_path_counts": dict(Counter(r["reason"] for r in candidates)),
        "decl_copy_summary": copy_summary,
        "named_edges": sorted(edge_map.values(), key=lambda e: (e["from"].lower(), e["to"].lower())),
        "declarations": sorted(docs, key=lambda d: (d["name"].lower(), d["package"])),
        "skipped": skipped,
    }
    put_out(args.out, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
