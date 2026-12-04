#!/usr/bin/env python3
"""Compare shared joint ancestry in the stored primary body and head meshes."""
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


def _mesh_by_resource(manifest, work, suffix, preferred_package):
    choices = []
    for payload in manifest["payloads"]:
        matches = [r for r in payload["provenance"]
                   if r.get("resource", "").endswith(suffix)]
        if matches:
            preferred = next((r for r in matches if r.get("package") == preferred_package), matches[0])
            choices.append((payload, preferred))
    if not choices:
        raise RuntimeError(f"No payload found for {suffix}")
    return choices


def _decode(payload, resource, work):
    path = work / "candidate_payloads" / payload["payload_file"]
    raw = path.read_bytes()
    header, _submeshes = md6mesh_parse.parse(str(path))
    names = list(header["joint_names"])
    n = raw[0x30]
    if n != len(names):
        raise ValueError(f"joint count mismatch for {resource}: {n} vs {len(names)}")
    offset = LOCATOR_PREFIX + LOCATOR_STRIDE * (8 * ((n + 7) // 8))
    parents = struct.unpack_from(f">{n}h", raw, offset)
    if parents[0] != -1 or any(p < 0 or p >= i for i, p in enumerate(parents[1:], 1)):
        raise ValueError(f"invalid parent map at {offset} for {resource}")
    by_name = {name: i for i, name in enumerate(names)}
    parent_name = {name: (None if i == 0 else names[parents[i]]) for i, name in enumerate(names)}
    return {
        "resource": resource,
        "package": resource.get("package"),
        "payload_sha256": payload["sha256"],
        "payload_bytes": len(raw),
        "node_count": n,
        "parent_array_offset": offset,
        "parent_array_encoding": "signed i16 big-endian, root -1",
        "names": names,
        "parent_name": parent_name,
        "parent_index": {name: (None if i == 0 else parents[i]) for i, name in enumerate(names)},
    }


def _ancestry(tree, name):
    path = []
    current = name
    while current is not None:
        path.append(current)
        current = tree["parent_name"][current]
    return path


def _nearest_shared_ancestor(tree, name, shared):
    path = _ancestry(tree, name)
    for ancestor in path[1:]:
        if ancestor in shared:
            return ancestor
    return None


def _compare(body, head):
    body_names, head_names = set(body["names"]), set(head["names"])
    shared = body_names & head_names
    body_only, head_only = body_names - head_names, head_names - body_names
    rows = []
    counts = {"same_immediate_parent": 0, "body_omitted_from_head": 0,
              "head_omitted_from_body": 0, "genuine_divergence": 0}
    for name in sorted(shared, key=lambda n: (n != "origin", n)):
        bp = body["parent_name"][name]
        hp = head["parent_name"][name]
        bnear = _nearest_shared_ancestor(body, name, shared)
        hnear = _nearest_shared_ancestor(head, name, shared)
        if bp == hp:
            group = "same_immediate_parent"
        elif bp in body_only and hp == bnear:
            group = "body_omitted_from_head"
        elif hp in head_only and bp == hnear:
            group = "head_omitted_from_body"
        else:
            group = "genuine_divergence"
        counts[group] += 1
        row = {
            "joint": name,
            "body_parent": bp,
            "head_parent": hp,
            "body_nearest_shared_ancestor": bnear,
            "head_nearest_shared_ancestor": hnear,
            "classification": group,
        }
        if group != "same_immediate_parent":
            row["body_path_to_shared_ancestor"] = _ancestry(body, name)
            row["head_path_to_shared_ancestor"] = _ancestry(head, name)
        rows.append(row)
    return {
        "shared_name_count_including_root": len(shared),
        "body_only_name_count": len(body_only),
        "head_only_name_count": len(head_only),
        "counts": counts,
        "comparisons": rows,
        "discrepancies": [r for r in rows if r["classification"] != "same_immediate_parent"],
    }


def run():
    work = config.WORK / "hierarchy_search"
    manifest = json.loads((work / "binary_candidates.json").read_text(encoding="utf-8"))
    body_choices = _mesh_by_resource(manifest, work, "pl0000_ng.md6mesh", "an_evil_within")
    head_choices = _mesh_by_resource(manifest, work, "pl0010_ng.md6mesh", "an_evil_within")
    body_payload, body_resource = body_choices[0]
    head_payload, head_resource = head_choices[0]
    body = _decode(body_payload, body_resource, work)
    head = _decode(head_payload, head_resource, work)
    primary = _compare(body, head)

    # Preserve the second distinct pl0010 mesh payload as a replication check.
    variants = []
    for payload, resource in head_choices:
        if payload["sha256"] == head_payload["sha256"]:
            continue
        variant = _decode(payload, resource, work)
        variants.append({"resource": resource, "sha256": payload["sha256"],
                         "comparison_to_body": _compare(body, variant),
                         "same_names_and_parents_as_primary_head":
                         variant["names"] == head["names"] and variant["parent_name"] == head["parent_name"]})

    result = {
        "method": "decode the locator-derived signed-i16-BE parent arrays; align nodes by exact mesh joint name",
        "locator": "0x5D + 40 * (8 * ceil(N/8))",
        "classification_rules": {
            "body_omitted_from_head": "body's immediate parent is absent from head, and head's nearest shared ancestor equals body's nearest shared ancestor",
            "head_omitted_from_body": "head's immediate parent is absent from body, and body's nearest shared ancestor equals head's nearest shared ancestor",
            "genuine_divergence": "immediate parents differ and neither missing-side explanation accounts for the difference",
        },
        "body": {k: body[k] for k in ("resource", "package", "payload_sha256", "payload_bytes", "node_count", "parent_array_offset", "parent_array_encoding")},
        "head": {k: head[k] for k in ("resource", "package", "payload_sha256", "payload_bytes", "node_count", "parent_array_offset", "parent_array_encoding")},
        "primary_comparison": primary,
        "additional_head_payload_variants": variants,
        "interpretation_limit": "Stored bind-pose hierarchy comparison only; no runtime assembly, animation evaluation, or engine behavior is inferred.",
    }
    out = work / "shared_hierarchy_comparison.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"body": result["body"], "head": result["head"],
                      "counts": primary["counts"],
                      "shared": primary["shared_name_count_including_root"],
                      "discrepancies": primary["discrepancies"],
                      "head_variants": [{"sha256": v["sha256"],
                                         "same": v["same_names_and_parents_as_primary_head"],
                                         "counts": v["comparison_to_body"]["counts"]} for v in variants]}, indent=2))
    return result


if __name__ == "__main__":
    run()
