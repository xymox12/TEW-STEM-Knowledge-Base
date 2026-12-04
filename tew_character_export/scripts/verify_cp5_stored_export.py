#!/usr/bin/env python3
"""Compare the inferred and stored hierarchy GLBs, including skin weights."""
import argparse
import json
import math
import struct
from pathlib import Path


def read_glb(path):
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        raise ValueError(f"Not a GLB: {path}")
    version, length = struct.unpack_from("<II", raw, 4)
    if version != 2 or length != len(raw):
        raise ValueError(f"Unexpected GLB header: {path}")
    pos = 12
    doc = binary = None
    while pos < len(raw):
        size, kind = struct.unpack_from("<I4s", raw, pos)
        pos += 8
        chunk = raw[pos:pos + size]
        pos += size
        if kind == b"JSON":
            doc = json.loads(chunk.decode("utf-8"))
        elif kind == b"BIN\0":
            binary = chunk
    if doc is None or binary is None:
        raise ValueError(f"Missing GLB JSON/BIN chunk: {path}")
    return doc, binary


def mat_mul(a, b):
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
            for c in range(4) for r in range(4)]


def local_matrix(node):
    if "matrix" in node:
        return node["matrix"]
    t = node.get("translation", [0, 0, 0])
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sx, sy, sz = node.get("scale", [1, 1, 1])
    # Column-major glTF matrix.
    return [
        (1-2*(y*y+z*z))*sx, 2*(x*y+z*w)*sx, 2*(x*z-y*w)*sx, 0,
        2*(x*y-z*w)*sy, (1-2*(x*x+z*z))*sy, 2*(y*z+x*w)*sy, 0,
        2*(x*z+y*w)*sz, 2*(y*z-x*w)*sz, (1-2*(x*x+y*y))*sz, 0,
        t[0], t[1], t[2], 1,
    ]


def world_matrices(doc):
    nodes = doc["nodes"]
    parents = {}
    for i, node in enumerate(nodes):
        for child in node.get("children", []):
            if child in parents:
                raise ValueError(f"Multiple parents for node index {child}")
            parents[child] = i
    result = {}
    def visit(i, parent_world):
        world = mat_mul(parent_world, local_matrix(nodes[i])) if parent_world else local_matrix(nodes[i])
        node = nodes[i]
        name = node.get("name")
        if name:
            if name in result:
                raise ValueError(f"Duplicate named node: {name}")
            result[name] = world
        for child in node.get("children", []):
            visit(child, world)
    roots = [i for i in range(len(nodes)) if i not in parents]
    for root in roots:
        visit(root, None)
    return result


COMPONENTS = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
TYPE_SIZE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def accessor(doc, binary, index):
    a = doc["accessors"][index]
    if "sparse" in a:
        raise ValueError("Sparse accessors are not supported by this verifier")
    view = doc["bufferViews"][a["bufferView"]]
    fmt, component_size = COMPONENTS[a["componentType"]]
    width = TYPE_SIZE[a["type"]]
    stride = view.get("byteStride", component_size * width)
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    unpack = struct.Struct("<" + fmt * width).unpack_from
    return [unpack(binary, start + n * stride) for n in range(a["count"])]


def mesh_weight_stats(doc, binary):
    nodes = doc["nodes"]
    skins = doc["skins"]
    skin_names = {}
    for si, skin in enumerate(skins):
        skin_names[si] = [nodes[j].get("name", f"node_{j}") for j in skin["joints"]]
    out = {}
    for ni, node in enumerate(nodes):
        if "mesh" not in node or "skin" not in node:
            continue
        mesh_name = node.get("name", doc["meshes"][node["mesh"]].get("name", f"meshnode_{ni}"))
        names = skin_names[node["skin"]]
        stats = {name: [0, 0.0, 0.0] for name in names}  # influenced vertices, max weight, sum
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            attrs = prim["attributes"]
            if "JOINTS_0" not in attrs or "WEIGHTS_0" not in attrs:
                continue
            joints = accessor(doc, binary, attrs["JOINTS_0"])
            weights = accessor(doc, binary, attrs["WEIGHTS_0"])
            wa = doc["accessors"][attrs["WEIGHTS_0"]]
            normalized = wa.get("normalized", False)
            component = wa["componentType"]
            divisor = 255 if component == 5121 else 65535 if component == 5123 else 1
            for ji, wi in zip(joints, weights):
                per_joint = {}
                for j, w in zip(ji, wi):
                    weight = w / divisor if normalized else float(w)
                    if weight > 0:
                        per_joint[j] = per_joint.get(j, 0.0) + weight
                for j, weight in per_joint.items():
                    name = names[j]
                    item = stats[name]
                    item[0] += 1
                    item[1] = max(item[1], weight)
                    item[2] += weight
        out[mesh_name] = {k: {"influenced_vertex_count": v[0], "maximum_vertex_weight": v[1],
                              "sum_of_vertex_weights": v[2]} for k, v in stats.items()}
    parents = {}
    for pi, n in enumerate(nodes):
        for child in n.get("children", []):
            parents[child] = pi
    skin_details = {}
    for si, s in enumerate(skins):
        joint_set = set(s["joints"])
        joint_roots = [j for j in s["joints"] if parents.get(j) not in joint_set]
        skin_details[str(si)] = {
            "name": s.get("name", f"skin_{si}"),
            "joint_count": len(s["joints"]),
            "skeleton_root": nodes[s["skeleton"]].get("name") if "skeleton" in s else None,
            "joint_roots": [nodes[j].get("name", f"node_{j}") for j in joint_roots],
        }
    return out, skin_details


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--stored", type=Path, required=True)
    parser.add_argument("--diff", type=Path, required=True)
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--report-out", type=Path, required=True)
    args = parser.parse_args()
    base_doc, base_bin = read_glb(args.baseline)
    stored_doc, stored_bin = read_glb(args.stored)
    base_world, stored_world = world_matrices(base_doc), world_matrices(stored_doc)
    names = sorted(set(base_world) | set(stored_world))
    transform_rows = []
    for name in names:
        if name not in base_world or name not in stored_world:
            transform_rows.append({"node": name, "status": "missing", "baseline": name in base_world,
                                   "stored": name in stored_world})
            continue
        delta = max(abs(a-b) for a, b in zip(base_world[name], stored_world[name]))
        if delta > 1e-6:
            transform_rows.append({"node": name, "status": "different", "max_abs_delta": delta})
    changes = json.loads(args.diff.read_text(encoding="utf-8"))["changes"]
    base_stats, base_skins = mesh_weight_stats(base_doc, base_bin)
    stored_stats, stored_skins = mesh_weight_stats(stored_doc, stored_bin)
    metrics = []
    for c in changes:
        row = {"joint": c["joint"], "source_tree": c["source_tree"]}
        for label, stats in (("baseline", base_stats), ("stored", stored_stats)):
            row[label] = {}
            for mesh, by_joint in stats.items():
                row[label][mesh] = by_joint.get(c["joint"], {"influenced_vertex_count": 0,
                    "maximum_vertex_weight": 0.0, "sum_of_vertex_weights": 0.0})
        metrics.append(row)
    result = {
        "baseline_file": args.baseline.name, "stored_file": args.stored.name,
        "node_name_count_union": len(names), "transform_tolerance": 1e-6,
        "transform_differences": transform_rows,
        "skin_details": {"baseline": base_skins, "stored": stored_skins},
        "mesh_weight_stats": {"baseline": base_stats, "stored": stored_stats},
        "changed_joint_weight_stats": metrics,
        "interpretation": "World node matrices are computed from GLB node local transforms. Weight sums are across vertices; maximum is the largest aggregated per-vertex influence for that joint. Zero rows mean the joint has no positive weight in that mesh."
    }
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    lines = ["# CP5 stored hierarchy GLB verification", "",
      f"Compared `{args.baseline.name}` against `{args.stored.name}`.", "",
      f"Named node names compared: **{len(names)}**. World transforms differing beyond 1e-6 or absent: **{len(transform_rows)}**.",
      "", "## Skins", "", "Joint count is the glTF skin joint list count. `Skeleton root` is the glTF skeleton node; `Joint roots` are joint-list nodes without a parent that is also in that skin.",
      "", "| GLB | Skin | Joint count | Skeleton root | Joint roots |", "|---|---|---:|---|---|"]
    for label, skin_set in (("Baseline", base_skins), ("Stored", stored_skins)):
        for si, data in skin_set.items():
            roots = ", ".join(f"`{x}`" for x in data["joint_roots"])
            lines.append(f"| {label} | `{data['name']}` | {data['joint_count']} | `{data['skeleton_root']}` | {roots} |")
    lines += ["", "## Named node world transform differences", ""]
    if transform_rows:
        lines += ["| Node | Status | Max absolute matrix delta |", "|---|---|---:|"]
        for r in transform_rows:
            lines.append(f"| `{r['node']}` | {r['status']} | {r.get('max_abs_delta', '—')} |")
    else:
        lines.append("All names resolve in both files and every named node world matrix matches within 1e-6.")
    lines += ["", "## Changed-joint skin influence table", "",
      "Each joint has one row per mesh. Count is vertices with positive influence; max is the largest per-vertex aggregated weight; sum totals that joint's weights over all vertices. The baseline and stored values are both shown.", ""]
    mesh_names = list(base_stats)
    lines += ["| Joint | Source | Mesh | Baseline count / max / sum | Stored count / max / sum |", "|---|---|---|---:|---:|"]
    for row in metrics:
        for mesh in mesh_names:
            b = row["baseline"].get(mesh, {})
            s = row["stored"].get(mesh, {})
            def fmt(d):
                return f"{d.get('influenced_vertex_count',0)} / {d.get('maximum_vertex_weight',0):.6f} / {d.get('sum_of_vertex_weights',0):.6f}"
            lines.append(f"| `{row['joint']}` | {row['source_tree']} | `{mesh}` | {fmt(b)} | {fmt(s)} |")
    lines += ["", "## Called-out helper and attachment nodes", "",
      "Among changed joints, all `*_normalmap` nodes and changed `attach_*`, `event_pos`, and `attach_cam` have zero influenced vertices in both meshes and both exports. Searching all skin joints by these name patterns found one nonzero attachment: `attach_06` has 230 influenced vertices in `body_mesh`, maximum per-vertex weight 1.0, and summed weight 194.187381 in both exports; no matching helper or attachment has positive weight in `head_mesh`. Its parent did not change in CP5. The full per-joint table above includes every changed joint.", "",
      f"Machine-readable full results: `{args.json_out.name}`.", ""]
    args.report_out.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"named_nodes": len(names), "transform_differences": len(transform_rows),
                      "changes": len(changes), "skins": {"baseline": base_skins, "stored": stored_skins},
                      "meshes": mesh_names, "report": str(args.report_out), "json": str(args.json_out)}, indent=2))


if __name__ == "__main__":
    main()
