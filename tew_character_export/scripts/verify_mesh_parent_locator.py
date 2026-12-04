#!/usr/bin/env python3
"""Recheck the candidate md6mesh parent-table locator over the corpus.

This is a schema/structure check, not a format decoder. It reads only the
identified joint count and 2*N bytes at the formula-derived candidate offset.
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config


def check():
    work = config.WORK / "hierarchy_search"
    manifest = json.loads((work / "binary_candidates.json").read_text(encoding="utf-8"))
    meshes = [p for p in manifest["payloads"] if ".md6mesh" in p["types"]]
    results = []
    for p in meshes:
        raw = (work / "candidate_payloads" / p["payload_file"]).read_bytes()
        if len(raw) <= 0x30:
            results.append({"sha256": p["sha256"], "valid": False, "reason": "short header"})
            continue
        n = raw[0x30]
        start = 0x5D + 40 * (8 * ((n + 7) // 8))
        if n < 2 or start + 2 * n > len(raw):
            results.append({"sha256": p["sha256"], "nodes": n, "offset": start,
                            "valid": False, "reason": "candidate outside payload"})
            continue
        parents = struct.unpack_from(f">{n}h", raw, start)
        problems = []
        if parents[0] != -1:
            problems.append("root sentinel is not -1")
        if any(parent < 0 or parent >= child for child, parent in enumerate(parents[1:], 1)):
            problems.append("non-root parent is not an earlier slot")
        # Reconstruct the canonical child traversal and require exact slot order.
        children = [[] for _ in range(n)]
        for child, parent in enumerate(parents[1:], 1):
            if 0 <= parent < child:
                children[parent].append(child)
        order, stack = [], [0]
        while stack:
            node = stack.pop()
            order.append(node)
            stack.extend(reversed(children[node]))
        if order != list(range(n)):
            problems.append("parent map does not reconstruct slot-order DFS preorder")
        results.append({"sha256": p["sha256"], "nodes": n, "offset": start,
                        "root_sentinel": parents[0], "valid": not problems,
                        "problems": problems})
    summary = {
        "locator": "0x5D + 40 * (8 * ceil(N/8))",
        "field_interpretation": "candidate signed i16 big-endian parent slots; root -1",
        "mesh_payloads": len(meshes),
        "valid": sum(r["valid"] for r in results),
        "invalid": sum(not r["valid"] for r in results),
        "node_count_range": [min(r["nodes"] for r in results if "nodes" in r),
                             max(r["nodes"] for r in results if "nodes" in r)],
        "results": results,
    }
    out = work / "mesh_parent_locator_verification.json"
    out.write_text(json.dumps(summary, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return summary


if __name__ == "__main__":
    check()
