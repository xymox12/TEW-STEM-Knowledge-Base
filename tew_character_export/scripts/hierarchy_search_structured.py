#!/usr/bin/env python3
"""Bounded FCNS and balanced-parentheses scan of hierarchy candidate headers.

Scalar parent/depth/subtree encodings are handled by hierarchy_search_scan.py
over complete raw payloads. This companion tests the two structured families
on format-relevant headers/table prefixes, without decoding animation streams.
"""
import json
import struct
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
import hierarchy_validators as hv
import hierarchy_search_scan as hs


def _header_stop(data, typ):
    if typ == ".md6mesh":
        if len(data) < 0x31:
            return len(data)
        n = data[0x30]
        name_off = struct.unpack_from(">I", data, 0x29)[0] + 0x2D
        p = name_off
        for _ in range(n):
            if p + 4 > len(data):
                return len(data)
            length = struct.unpack_from("<I", data, p)[0]
            p += 4 + length
            if p > len(data):
                return len(data)
        tier = (n + 7) // 8
        mesh_bbox_off = p + 424 * tier - 4 * n
        return min(len(data), mesh_bbox_off + 28)
    if typ == ".bma":
        return min(len(data), 0x400)  # known header and track-map region only
    if typ in (".md6anim", ".bmd6anim"):
        return min(len(data), 0x1000)  # header/table prefix; no packed-stream decode
    if typ in (".md6", ".bmn"):
        return min(len(data), 0x10000)  # text/network or small table payload
    return 0


def _compact(record, family, payload, set_name, scan_end):
    return {
        "family": family,
        "target_set": set_name,
        "byte_offset": record.get("byte_offset", record.get("offset")),
        "encoding": record.get("encoding", family),
        "width": record.get("width"), "endian": record.get("endian"),
        "layout": record.get("layout"), "bitorder": record.get("bitorder"),
        "signed": record.get("signed"), "open_value": record.get("open_value"),
        "hits": record.get("hits"), "edges": record.get("edges"),
        "anchor_hits": record.get("anchor_hits"),
        "anchor_total": record.get("anchor_total"),
        "anchor_edges": record.get("anchor_edges"),
        "payload_sha256": payload["sha256"], "payload_bytes": payload["size"],
        "scan_end_byte_exclusive": scan_end,
        "provenance": "; ".join(sorted({
            p.get("resource", p.get("path", "?")) + "@" + p.get("package", p.get("source", "extract"))
            for p in payload["provenance"]
        })),
    }


def scan(out_path=None):
    work = config.WORK / "hierarchy_search"
    manifest = json.loads((work / "binary_candidates.json").read_text(encoding="utf-8"))
    hierarchy = json.loads((config.WORK / "rig" / "hierarchy.json").read_text(encoding="utf-8"))
    anchor_doc = json.loads((work / "anchors_frozen.json").read_text(encoding="utf-8"))
    trees = {}
    anchor_map = {}
    for set_name in ("body", "head"):
        names, parents = hs._ordered_tree(hierarchy, set_name)
        index = {name: i for i, name in enumerate(names)}
        anchors = hs._anchors_for(anchor_doc, index, parents)
        trees[set_name] = (names, parents)
        anchor_map[set_name] = [(child, parent) for parent, child, _pn, _cn in anchors]

    by_type = Counter()
    source_stats = []
    best = {}
    total_bytes = 0
    scan_count = 0
    started = time.perf_counter()
    for payload in manifest["payloads"]:
        types = set(payload["types"])
        candidates = [s for s in ("body", "head") if hs._relevant(payload, s)]
        if not candidates:
            continue
        data = (work / "candidate_payloads" / payload["payload_file"]).read_bytes()
        main_type = next((t for t in (".md6mesh", ".bma", ".md6anim", ".bmd6anim", ".md6", ".bmn") if t in types), None)
        if main_type is None:
            continue
        stop = _header_stop(data, main_type)
        if stop <= 0:
            continue
        if main_type == ".md6mesh":
            n = data[0x30] if len(data) > 0x30 else -1
            candidates = [s for s in candidates if len(trees[s][1]) == n]
            if not candidates:
                continue
        total_bytes += stop
        for set_name in candidates:
            names, expected = trees[set_name]
            scan_count += 1
            anchor_pairs = anchor_map[set_name]
            fcns = hv.scan_fcns_bytes(
                data, expected, widths=(1, 2, 4), endians=("little", "big"),
                signed_options=(True, False), layouts=("split", "interleaved"),
                index_bases=(0, 1), lengths=(2 * len(expected), 2 * len(expected) + 1),
                start=0, stop=stop, keep_best=5, provenance=payload["sha256"],
                expected_preorder=False, anchor_pairs=anchor_pairs)
            bp = hv.scan_parentheses_flags(
                data, expected, packed=True, bitorders=("little", "big"),
                open_values=(1, 0), start=0, stop=stop, keep_best=5,
                provenance=payload["sha256"], expected_preorder=False,
                anchor_pairs=anchor_pairs)
            by_type[main_type] += 1
            rows = []
            for rec in fcns.get("records", []):
                compact = _compact(rec, "first_child_next_sibling", payload, set_name, stop)
                rows.append(compact)
                key = (set_name, "first_child_next_sibling")
                rank = (rec.get("anchor_hits", 0), rec.get("hits", 0), -rec.get("byte_offset", 0))
                if key not in best or rank > best[key][0]:
                    best[key] = (rank, compact)
            for rec in bp.get("records", []):
                compact = _compact(rec, "preorder_parentheses", payload, set_name, stop)
                rows.append(compact)
                key = (set_name, "preorder_parentheses")
                rank = (rec.get("anchor_hits", 0), rec.get("hits", 0), -rec.get("byte_offset", 0))
                if key not in best or rank > best[key][0]:
                    best[key] = (rank, compact)
            source_stats.append({
                "payload_sha256": payload["sha256"], "payload_bytes": payload["size"],
                "type": main_type, "target_set": set_name,
                "scanned_header_bytes": stop,
                "fcns": fcns.get("stats", {}), "parentheses": bp.get("stats", {}),
                "valid_records": len(rows),
            })

    result = {
        "scope": "FCNS and byte/bit balanced-parentheses encodings over bounded format-relevant headers only",
        "payload_target_scans": scan_count, "payload_types_scanned": dict(by_type),
        "sum_header_bytes_scanned_per_target": total_bytes,
        "valid_records_retained": sum(x["valid_records"] for x in source_stats),
        "scan_seconds": round(time.perf_counter() - started, 3),
        "source_stats": source_stats,
        "best_by_validator": [value[1] for _key, value in sorted(best.items())],
    }
    out = Path(out_path) if out_path else work / "structured_scan_results.json"
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("source_stats", "best_by_validator")}, indent=2))
    print(json.dumps(result["best_by_validator"], indent=2))
    return result


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out")
    args = ap.parse_args()
    scan(args.out)
