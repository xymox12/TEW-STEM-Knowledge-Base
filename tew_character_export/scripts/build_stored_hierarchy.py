#!/usr/bin/env python3
"""Build a separate named hierarchy from the stored primary mesh parent maps."""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

config.add_map_scripts_to_path()
import md6mesh_parse


LOCATOR_PREFIX = 0x5D
LOCATOR_STRIDE = 40
PRIMARY_PACKAGE = "an_evil_within"


def _resource_payload(manifest, suffix):
    choices = []
    for payload in manifest["payloads"]:
        for resource in payload["provenance"]:
            if resource.get("resource", "").endswith(suffix):
                choices.append((payload, resource))
    if not choices:
        raise RuntimeError(f"Primary resource not found: {suffix}")
    return next((row for row in choices if row[1].get("package") == PRIMARY_PACKAGE), choices[0])


def _decode(payload, resource, work):
    path = work / "candidate_payloads" / payload["payload_file"]
    raw = path.read_bytes()
    header, _ = md6mesh_parse.parse(str(path))
    names = list(header["joint_names"])
    n = raw[0x30]
    if n != len(names):
        raise ValueError(f"joint count mismatch in {resource['resource']}: {n} != {len(names)}")
    offset = LOCATOR_PREFIX + LOCATOR_STRIDE * (8 * ((n + 7) // 8))
    parents = struct.unpack_from(f">{n}h", raw, offset)
    if parents[0] != -1 or any(parent < 0 or parent >= child
                               for child, parent in enumerate(parents[1:], 1)):
        raise ValueError(f"invalid rooted parent map in {resource['resource']}")
    # Require exact slot-order DFS preorder, independent of the inferred rig.
    children = [[] for _ in range(n)]
    for child, parent in enumerate(parents[1:], 1):
        children[parent].append(child)
    order, stack = [], [0]
    while stack:
        node = stack.pop()
        order.append(node)
        stack.extend(reversed(children[node]))
    if order != list(range(n)):
        raise ValueError(f"parent map is not slot-order DFS preorder: {resource['resource']}")
    return {
        "payload": payload,
        "resource": resource,
        "raw": raw,
        "names": names,
        "parents": parents,
        "offset": offset,
        "parent_by_name": {name: (None if i == 0 else names[parents[i]])
                            for i, name in enumerate(names)},
    }


def _contracted_parent(name, source_names, unified_parent):
    parent = unified_parent[name]
    visited = set()
    while parent is not None and parent not in source_names:
        if parent in visited:
            raise ValueError(f"cycle while contracting {name}")
        visited.add(parent)
        parent = unified_parent[parent]
    return parent


def build():
    work = config.WORK / "hierarchy_search"
    manifest = json.loads((work / "binary_candidates.json").read_text(encoding="utf-8"))
    source_hierarchy_path = config.WORK / "rig" / "hierarchy.json"
    original = json.loads(source_hierarchy_path.read_text(encoding="utf-8"))
    body_payload, body_resource = _resource_payload(
        manifest, "characters/pl/pl0000/model/pl0000_ng.md6mesh")
    head_payload, head_resource = _resource_payload(
        manifest, "characters/pl/pl0010/model/pl0010_ng.md6mesh")
    body = _decode(body_payload, body_resource, work)
    head = _decode(head_payload, head_resource, work)
    body_names, head_names = set(body["names"]), set(head["names"])
    shared = body_names & head_names
    original_names = set(original["joints"])
    union_names = body_names | head_names
    if body_names != {n for n, j in original["joints"].items() if "body" in j.get("sets", [])}:
        raise ValueError("body source names differ from hierarchy.json body set")
    if head_names != {n for n, j in original["joints"].items() if "head" in j.get("sets", [])}:
        raise ValueError("head source names differ from hierarchy.json head set")
    if union_names != original_names:
        raise ValueError(f"source-tree union differs from hierarchy.json: {len(union_names)} vs {len(original_names)}")

    # The exporter has one name-merged skeleton. Body is the shared-joint bind
    # master there; head-only nodes retain their exact head-mesh parent links.
    unified_parent = dict(body["parent_by_name"])
    for name in head_names - body_names:
        unified_parent[name] = head["parent_by_name"][name]
    if set(unified_parent) != union_names or unified_parent.get("origin", "missing") is not None:
        raise ValueError("unified source does not have the expected node set and single root")
    children = {name: [] for name in union_names}
    for name, parent in unified_parent.items():
        if name == "origin":
            continue
        if parent not in children:
            raise ValueError(f"missing unified parent {parent!r} for {name}")
        children[parent].append(name)
    visited, stack = set(), ["origin"]
    while stack:
        node = stack.pop()
        if node in visited:
            raise ValueError(f"cycle or repeated child in unified hierarchy at {node}")
        visited.add(node)
        stack.extend(children[node])
    if visited != union_names:
        raise ValueError(f"unified hierarchy is disconnected or cyclic: visited {len(visited)} of {len(union_names)}")
    body_slot = {name: i for i, name in enumerate(body["names"])}
    head_slot = {name: i for i, name in enumerate(head["names"])}
    stable_key = lambda name: (0, body_slot[name], name) if name in body_slot else (1, head_slot[name], name)
    for kids in children.values():
        kids.sort(key=stable_key)
    tree_order, stack = [], ["origin"]
    while stack:
        node = stack.pop()
        tree_order.append(node)
        stack.extend(reversed(children[node]))
    if len(tree_order) != len(union_names):
        raise ValueError("parent-first hierarchy walk did not include every joint exactly once")
    leaves = sum(not children[name] for name in union_names)

    def restriction(source_names, source_parent):
        exact = []
        contracted = []
        for name in source_names:
            if name == "origin":
                exact.append((name, unified_parent[name] is None))
                contracted.append((name, unified_parent[name] is None))
                continue
            exact.append((name, unified_parent[name] == source_parent[name]))
            contracted.append((name, _contracted_parent(name, source_names, unified_parent)
                               == source_parent[name]))
        return {
            "nodes": len(source_names), "non_root_edges": len(source_names) - 1,
            "direct_parent_matches_in_unified_tree": sum(v for n, v in exact if n != "origin"),
            "contracted_parent_matches": sum(v for n, v in contracted if n != "origin"),
            "contracted_root_matches": next(v for n, v in contracted if n == "origin"),
            "contracted_restriction_exact": all(v for _, v in contracted),
        }

    body_restriction = restriction(body_names, body["parent_by_name"])
    head_restriction = restriction(head_names, head["parent_by_name"])
    if not body_restriction["contracted_restriction_exact"] or not head_restriction["contracted_restriction_exact"]:
        raise ValueError("merged hierarchy fails a contracted source-tree restriction")

    stored = json.loads(json.dumps(original))
    diffs = []
    for name in sorted(union_names):
        joint = stored["joints"][name]
        old_parent = joint.get("parent")
        new_parent = unified_parent[name]
        source_tree = "body" if name in body_names else "head"
        if old_parent != new_parent:
            diffs.append({"joint": name, "old_parent": old_parent,
                          "new_parent": new_parent, "source_tree": source_tree})
        joint["parent"] = new_parent
        joint["source"] = "stored_mesh_parent_table"
        joint["evidence"] = "verified md6mesh locator; body-master merge for shared joints"
    links = {}
    for name in union_names:
        source_tree = "body" if name in body_names else "head"
        source = body if source_tree == "body" else head
        evidence = {
            "resource": source["resource"]["resource"],
            "payload_sha256": source["payload"]["sha256"],
            "parent_array_byte_offset": source["offset"],
            "encoding": "signed i16 big-endian; root -1; parent slots are 0-based",
        }
        joint = stored["joints"][name]
        joint["parent"] = unified_parent[name]
        joint["source"] = "stored_mesh_parent_table"
        joint["evidence"] = "verified stored parent array; see stored_parent_evidence"
        joint["stored_parent_source_tree"] = source_tree
        joint["stored_parent_evidence"] = evidence
        # Keep edge rows free of CP1 parent-dependent length, weight and order
        # statistics. Those remain available only in the untouched inferred file.
        links[name] = {
            "joint": name, "parent": unified_parent[name],
            "source": "stored_mesh_parent_table", "evidence": evidence,
            "sets": list(joint.get("sets", [])),
            "stored_parent_source_tree": source_tree,
        }
    stored["links"] = [links[name] for name in tree_order]
    stored["counts"]["leaves"] = leaves
    stored["problems"] = []
    stored["notes"] = [
        "Alternative hierarchy generated from verified primary md6mesh parent tables; original hierarchy.json was not modified.",
        "The unified named tree takes shared parents from the body source map and head-only parents from the head source map.",
        "Source-tree restrictions are exact; the head restriction contracts body-only spine_01, spine_00, and pelvis between spine_02 and origin.",
        "Earlier CP1 scan conclusions that no md6mesh parent table was found are superseded by the locator-verified array; the full BMA animation stream remains undecoded.",
        "Old inferred edge metrics (bone lengths, blend adjacency, and preorder flags) are omitted here; consult the untouched hierarchy.json for CP1 evidence.",
    ]
    stored["stored_source_trees"] = {
        "body": {"resource": body_resource["resource"], "package": body_resource.get("package"),
                 "payload_sha256": body_payload["sha256"], "nodes": len(body["names"]),
                 "parent_array_byte_offset": body["offset"],
                 "encoding": "signed i16 big-endian; root -1; parent indices are 0-based slots",
                 "parents_by_name": body["parent_by_name"]},
        "head": {"resource": head_resource["resource"], "package": head_resource.get("package"),
                 "payload_sha256": head_payload["sha256"], "nodes": len(head["names"]),
                 "parent_array_byte_offset": head["offset"],
                 "encoding": "signed i16 big-endian; root -1; parent indices are 0-based slots",
                 "parents_by_name": head["parent_by_name"]},
    }
    stored["stored_hierarchy_merge"] = {
        "shared_joint_count": len(shared),
        "rule": "body parent wins for shared names; head parent is used for head-only names",
        "known_direct_parent_difference": {
            "joint": "spine_02", "body_parent": body["parent_by_name"]["spine_02"],
            "head_parent": head["parent_by_name"]["spine_02"],
            "unified_parent": unified_parent["spine_02"],
            "head_contracted_parent": _contracted_parent("spine_02", head_names, unified_parent),
        },
        "body_restriction": body_restriction,
        "head_restriction": head_restriction,
    }
    out_rig = config.WORK / "rig" / "hierarchy_stored.json"
    out_rig.parent.mkdir(parents=True, exist_ok=True)
    out_rig.write_text(json.dumps(stored, indent=2), encoding="utf-8")
    diff_doc = {
        "source": str(source_hierarchy_path.name),
        "generated": str(out_rig.name),
        "changed_parent_count": len(diffs),
        "changes": diffs,
    }
    diff_path = work / "hierarchy_stored_full_diff.json"
    diff_path.write_text(json.dumps(diff_doc, indent=2), encoding="utf-8")
    summary = {
        "generated": str(out_rig), "diff": str(diff_path),
        "joint_count": len(union_names), "shared_count": len(shared),
        "changed_parent_count": len(diffs),
        "body_restriction": body_restriction,
        "head_restriction": head_restriction,
        "changes": diffs,
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    build()
