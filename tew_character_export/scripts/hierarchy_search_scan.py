#!/usr/bin/env python3
"""Search the CP2 binary corpus for alternate preorder hierarchy encodings.

The NumPy sieve finds every byte-aligned window that can satisfy necessary
structural constraints for an arbitrary tree. `hierarchy_validators` then
checks each surviving window and scores it against CP1's inferred tree and
frozen anatomical anchors. Source payloads are SHA-256 deduplicated by the
collector; no game formats or animation bitstreams are decoded here.
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
import hierarchy_validators as hv
import hierarchy_prefilter as hp


FAMILIES = (
    "parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward",
    "depth", "subtree_size", "descendant_count",
    "subtree_end_inclusive", "subtree_end_exclusive",
)
WIDTHS = (1, 2, 4)
ENDIANS = ("little", "big")
SIGNED = (True, False)


def _ordered_tree(hierarchy, set_name):
    joints = hierarchy["joints"]
    links = {x["joint"]: x["parent"] for x in hierarchy["links"]}
    # The final pose-test tie-break moves these two helpers to the hand, which
    # is after each helper in mesh slot order. For scanning a stored preorder
    # table, retain CP1's slot-order parent supported by the tree traversal.
    slot_order_parent = {"r_sup_forearm_01": "r_forearm",
                         "l_sup_forearm_01": "l_forearm"}
    names = []
    for name, rec in joints.items():
        if set_name not in rec.get("sets", []):
            continue
        if name == "origin":
            continue
        slot = rec.get("head_slot", rec.get("slot")) if set_name == "head" else rec.get("slot")
        if slot is not None:
            names.append((int(slot), name))
    names.sort()
    ordered = ["origin"] + [name for _, name in names]
    indices = {name: i for i, name in enumerate(ordered)}
    parents = [None]
    for child in ordered[1:]:
        parent = slot_order_parent.get(child, links[child])
        # The head prop is a subgraph: shared joints such as spine_02 whose
        # actual body parent is outside its 79-slot skeleton attach to the
        # implicit root for this local scan.
        parents.append(indices[parent] if parent in indices else 0)
    # The validator's supported arrays require preorder indices.
    for i, p in enumerate(parents[1:], 1):
        if p is None or p >= i:
            raise ValueError(f"{set_name}: CP1 order is not preorder at {ordered[i]}")
    return ordered, parents


def _anchors_for(anchor_doc, indices, parents):
    names_by_idx = {v: k for k, v in indices.items()}
    pairs = []
    for edge in anchor_doc["anchors"]:
        parent, child = edge["parent"], edge["child"]
        if parent not in indices or child not in indices:
            continue
        # Anchor denominators include only edges proven to be direct in this
        # CP1 local ordering; head uses its own head_slot for shared names.
        if parents[indices[child]] != indices[parent]:
            continue
        pairs.append((indices[parent], indices[child], parent, child))
    return pairs


def _relevant(record, set_name):
    refs = record["provenance"]
    if any(p.get("reference_kind") == "decl-linked shared reference" for p in refs):
        return True
    if ".md6mesh" in record.get("types", []) and any(p.get("source") == "extract" for p in refs):
        return True
    if set_name == "body":
        keys = ("pl0000", "pl0220")
    else:
        keys = ("pl0010", "pl0220")
    return any(any(k in p.get("resource", "").lower() or k in p.get("path", "").lower() for k in keys)
               for p in refs)


def _anchor_score(decoded, anchor_pairs):
    hits = [f"{parent}>{child}" for p, c, parent, child in anchor_pairs
            if decoded[c] == p]
    return len(hits), hits


def _scan_one(data, expected, n, source, anchors, start=0, stop=None, keep_best=5,
              preorder=True):
    t0 = time.perf_counter()
    sieve = hp.prefilter_scalar_windows(
        data, n, families=FAMILIES, widths=WIDTHS, endians=ENDIANS,
        signed_options=SIGNED, start=start, stop=stop)
    sieve_seconds = time.perf_counter() - t0
    records = []
    validator_calls = 0
    candidate_formats = 0
    for row in sieve["by_encoding"]:
        if not row["offsets"]:
            continue
        candidate_formats += 1
        family = row["family"]
        spec = {"family": family, "root_sentinels": (-1, 0, 1)}
        # The sieve enumerates windows compatible with the specific numeric
        # format, including prefix/suffix pad starts; validation is definitive.
        scanned = hv.scan_bytes(
            data, expected, encodings=(spec,), lengths=(n, n + 1),
            widths=(row["width"],), endians=(row["endian"],),
            signed_options=(row["signed"],), candidate_offsets=row["offsets"],
            keep_best=keep_best, provenance=source, expected_preorder=False,
            candidate_preorder=preorder,
            anchor_pairs=[(child, parent) for parent, child, _pn, _cn in anchors])
        validator_calls += len(row["offsets"])
        for rec in scanned:
            rec["sieve_family"] = family
            records.append(rec)
    return records, {
        "sieve_seconds": round(sieve_seconds, 4),
        "formats_with_candidate_offsets": candidate_formats,
        "necessary_candidate_offsets": sieve["stats"]["candidate_offsets_total"],
        "validator_windows": validator_calls,
        "families": FAMILIES,
    }


def scan(out_path=None, include_related=True):
    work = config.WORK / "hierarchy_search"
    manifest = json.loads((work / "binary_candidates.json").read_text(encoding="utf-8"))
    hierarchy = json.loads((config.WORK / "rig" / "hierarchy.json").read_text(encoding="utf-8"))
    anchor_doc = json.loads((work / "anchors_frozen.json").read_text(encoding="utf-8"))
    trees = {}
    anchor_pairs = {}
    for set_name in ("body", "head"):
        ordered, parents = _ordered_tree(hierarchy, set_name)
        idx = {name: i for i, name in enumerate(ordered)}
        trees[set_name] = {"ordered_names": ordered, "parents": parents, "indices": idx}
        anchor_pairs[set_name] = _anchors_for(anchor_doc, idx, parents)

    run_started = time.perf_counter()
    source_stats = []
    best = {}
    valid_record_count = 0
    input_count = 0
    scanned_bytes = 0
    target_scan_bytes = 0
    target_scan_count = 0
    mesh_header_counts = Counter()
    mesh_joint_count_skips = 0
    for payload in manifest["payloads"]:
        types = set(payload["types"])
        candidates = []
        for set_name in ("body", "head"):
            if _relevant(payload, set_name):
                candidates.append(set_name)
        if not candidates:
            continue
        data = (work / "candidate_payloads" / payload["payload_file"]).read_bytes()
        if ".md6mesh" in types:
            joint_count = data[0x30] if len(data) > 0x30 else -1
            mesh_header_counts[str(joint_count)] += 1
            candidates = [name for name in candidates if len(trees[name]["parents"]) == joint_count]
            if not candidates:
                mesh_joint_count_skips += 1
                continue
        input_count += 1
        scanned_bytes += len(data)
        for set_name in candidates:
            target_scan_count += 1
            target_scan_bytes += len(data)
            tree = trees[set_name]
            size = len(tree["parents"])
            provenance = payload["provenance"]
            # Keep resource provenance, including every archive copy of a hash.
            source = "; ".join(sorted({
                p.get("resource", p.get("path", "?")) + "@" + p.get("package", p.get("source", "extract"))
                for p in provenance
            }))
            if any("pl0000_ng.md6mesh" in p.get("resource", p.get("path", "")).lower() for p in provenance):
                candidate_class = "primary_body_mesh"
            elif any("pl0010_ng.md6mesh" in p.get("resource", p.get("path", "")).lower() for p in provenance):
                candidate_class = "primary_head_mesh"
            elif any(p.get("reference_kind") == "decl-linked shared reference" for p in provenance):
                candidate_class = "decl_linked_shared_reference"
            elif any("pl0220" in p.get("resource", "").lower() for p in provenance):
                candidate_class = "non_id_shared_control"
            elif types == {".md6mesh"}:
                candidate_class = "unrelated_or_alternate_extracted_mesh"
            else:
                candidate_class = "player_related_binary"
            t0 = time.perf_counter()
            records, stats = _scan_one(data, tree["parents"], size, source,
                                       anchor_pairs[set_name])
            elapsed = time.perf_counter() - t0
            for rec in records:
                valid_record_count += 1
                decoded = rec.get("decoded_parent_indices") or []
                hits, hit_edges = _anchor_score(decoded, anchor_pairs[set_name])
                rec["target_set"] = set_name
                rec["anchor_hits"] = hits
                rec["anchor_total"] = len(anchor_pairs[set_name])
                rec["anchor_edges_hit"] = hit_edges
                rec["payload_sha256"] = payload["sha256"]
                rec["payload_bytes"] = len(data)
                rec["provenance"] = source
                key = (set_name, rec["encoding"])
                rank = (rec["anchor_hits"], rec["hits"], rec["score"], -rec["byte_offset"])
                old = best.get(key)
                if old is None or rank > old[0]:
                    best[key] = (rank, rec)
            source_stats.append({
                "sha256": payload["sha256"], "bytes": len(data),
                "types": sorted(types), "target_set": set_name,
                "candidate_class": candidate_class,
                "source_provenance": source, "scan_seconds": round(elapsed, 4),
                **stats,
            })
        if input_count % 100 == 0:
            print(f"scanned unique payloads: {input_count}; valid records: {valid_record_count}", flush=True)

    # Preserve per-validator maxima and all candidates scoring at least one
    # frozen anchor edge, with stable source offsets and evidence.
    top = [v[1] for _, v in sorted(best.items())]
    result = {
        "scope": "byte-aligned scalar encodings; arbitrary valid preorder candidates sieved then validator-checked",
        "candidate_payload_count": input_count,
        "candidate_target_scans": target_scan_count,
        "mesh_header_joint_counts": dict(mesh_header_counts),
        "mesh_candidate_count_mismatches": mesh_joint_count_skips,
        "deduplicated_scanned_bytes": scanned_bytes,
        "target_scan_bytes": target_scan_bytes,
        "retained_valid_candidate_records": valid_record_count,
        "anchor_edges_frozen": len(anchor_doc["anchors"]),
        "anchor_denominators": {k: len(v) for k, v in anchor_pairs.items()},
        "scan_seconds": round(time.perf_counter() - run_started, 3),
        "per_input": source_stats,
        "best_by_validator": top,
    }
    out = Path(out_path) if out_path else work / "binary_scan_results.json"
    # Keep the output compact; exact candidate windows are preserved separately
    # when they warrant detailed inspection.
    for rec in result["best_by_validator"]:
        for field in ("decoded_parent_indices", "candidate_values", "offsets", "problems"):
            rec.pop(field, None)
    result["sieve_metrics"] = {
        "total_sieved_window_offsets": sum(row["validator_windows"] for row in source_stats),
        "candidate_format_rows": sum(row["formats_with_candidate_offsets"] for row in source_stats),
        "retention": "top 5 valid trees per source/encoding row, ranked by anchor hits then full-tree score",
    }
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k == "scope" or k.startswith("candidate_") or k.startswith("deduplicated_") or k.startswith("anchor_") or k == "scan_seconds"}, indent=2))
    print(json.dumps(result["best_by_validator"], indent=2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out")
    args = ap.parse_args()
    scan(args.out)
