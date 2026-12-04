#!/usr/bin/env python3
"""Deterministic CPU z-buffer renders for old/stored CP5 bind and pose checks.

Uses the GLBs' actual vertices, indices, skin weights and inverse bind matrices.
Textures are intentionally replaced with material base colors and fixed diffuse
lighting so pixel differences come from geometry/pose only.
"""
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import config
config.add_map_scripts_to_path()
import validate_character_glb as V

WORK = config.WORK
OLD = WORK / "out" / "sebastian_rigged.glb"
NEW = WORK / "out" / "sebastian_rigged_stored.glb"
OUT = WORK / "renders" / "stored" / "cpu_fallback"
W = H = 680
BG = np.array([21, 23, 27], dtype=np.uint8)
LIGHT = np.array([0.72, 0.26, 0.55], dtype=np.float64)
LIGHT /= np.linalg.norm(LIGHT)


def descendants(doc, root):
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(doc["nodes"][n].get("children", []))
    return out


def pose_globals(doc, name, preset):
    bind = V.node_globals(doc)
    if preset == "bind":
        return bind
    node_ids = {n.get("name"): i for i, n in enumerate(doc["nodes"]) if n.get("name")}
    joint, axis, degrees = preset["joint"], np.asarray(preset["world_axis"], dtype=float), preset["degrees"]
    root = node_ids[joint]
    axis /= np.linalg.norm(axis)
    t = math.radians(degrees)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
    Wm = np.eye(4)
    Wm[:3, :3] = R
    p = bind[root][:3, 3]
    Wm[:3, 3] = p - R @ p
    out = dict(bind)
    for n in descendants(doc, root):
        out[n] = Wm @ bind[n]
    return out


def posed_meshes(doc, binary, globals_):
    ibms = [V.read_accessor(doc, binary, s["inverseBindMatrices"]).astype(np.float64)
            for s in doc["skins"]]
    mesh_nodes = [(i, n) for i, n in enumerate(doc["nodes"]) if "skin" in n and "mesh" in n]
    result = []
    for node_index, node in mesh_nodes:
        mi, si = node["mesh"], node["skin"]
        skin = doc["skins"][si]
        skin_mats = np.stack([globals_[ji] @ ibms[si][k].reshape(4, 4).T
                              for k, ji in enumerate(skin["joints"])])
        for prim in doc["meshes"][mi]["primitives"]:
            attrs = prim["attributes"]
            pos = V.read_accessor(doc, binary, attrs["POSITION"]).astype(np.float64)
            jj = V.read_accessor(doc, binary, attrs["JOINTS_0"]).astype(np.int64)
            ww = V.read_accessor(doc, binary, attrs["WEIGHTS_0"]).astype(np.float64)
            comp = doc["accessors"][attrs["WEIGHTS_0"]]["componentType"]
            ww /= 65535.0 if comp == 5123 else 255.0
            ph = np.column_stack([pos, np.ones(len(pos))])
            skinned = np.zeros((len(pos), 4), dtype=np.float64)
            for c in range(4):
                skinned += ww[:, c:c+1] * np.einsum("nij,nj->ni", skin_mats[jj[:, c]], ph)
            tri = V.read_accessor(doc, binary, prim["indices"]).astype(np.int64).reshape(-1, 3)
            material = doc.get("materials", [])[prim.get("material", 0)] if doc.get("materials") else {}
            pbr = material.get("pbrMetallicRoughness", {})
            factor = pbr.get("baseColorFactor", [0.65, 0.66, 0.7, 1.0])
            color = np.clip(np.asarray(factor[:3]) * 255, 45, 230).astype(np.uint8)
            result.append({"positions": skinned[:, :3], "triangles": tri, "color": color,
                           "node_name": node.get("name", f"meshnode_{node_index}"),
                           "material": material.get("name", "default")})
    return result


def raster(meshes, center, span, size=W):
    image = np.empty((size, size, 3), dtype=np.uint8)
    image[:] = BG
    zbuf = np.full((size, size), -np.inf, dtype=np.float64)
    scale = (size - 40) / span
    faces = 0
    # Front orthographic projection: camera is on +X; world Z is screen-right,
    # world Y is up, and larger world X is nearer the camera.
    for mesh in meshes:
        P, T = mesh["positions"], mesh["triangles"]
        for tri in T:
            q = P[tri]
            x = (q[:, 2] - center[0]) * scale + size / 2
            y = size / 2 - (q[:, 1] - center[1]) * scale
            z = q[:, 0]
            xmin = max(0, int(math.ceil(x.min() - 0.5)))
            xmax = min(size - 1, int(math.floor(x.max() - 0.5)))
            ymin = max(0, int(math.ceil(y.min() - 0.5)))
            ymax = min(size - 1, int(math.floor(y.max() - 0.5)))
            if xmin > xmax or ymin > ymax:
                continue
            v0x, v0y = x[2] - x[0], y[2] - y[0]
            v1x, v1y = x[1] - x[0], y[1] - y[0]
            denom = v0x * v1y - v1x * v0y
            if abs(denom) < 1e-9:
                continue
            xx, yy = np.meshgrid(np.arange(xmin, xmax + 1) + 0.5,
                                 np.arange(ymin, ymax + 1) + 0.5)
            v2x, v2y = xx - x[0], yy - y[0]
            a = (v2x * v1y - v1x * v2y) / denom
            b = (v0x * v2y - v2x * v0y) / denom
            c = 1 - a - b
            inside = (a >= -1e-7) & (b >= -1e-7) & (c >= -1e-7)
            if not inside.any():
                continue
            depth = c * z[0] + b * z[1] + a * z[2]
            view = zbuf[ymin:ymax + 1, xmin:xmax + 1]
            update = inside & (depth >= view)
            if not update.any():
                continue
            # Fixed face diffuse shade, two-sided to support the extracted winding.
            normal = np.cross(q[1] - q[0], q[2] - q[0])
            normal /= max(np.linalg.norm(normal), 1e-12)
            shade = 0.34 + 0.66 * abs(float(normal @ LIGHT))
            col = np.clip(mesh["color"].astype(float) * shade, 0, 255).astype(np.uint8)
            view[update] = depth[update]
            target = image[ymin:ymax + 1, xmin:xmax + 1]
            target[update] = col
            faces += 1
    mask = np.isfinite(zbuf)
    return Image.fromarray(image), int(mask.sum()), faces


def all_points(meshes):
    return np.concatenate([m["positions"] for m in meshes])


def region_center(globals_, names):
    nodes = {n.get("name"): i for i, n in enumerate(globals_)}
    return globals_[nodes[names]][:3, 3]


def render_pose(label, preset, crop_kind, old_pack, new_pack):
    old_doc, old_bin = old_pack
    new_doc, new_bin = new_pack
    old_g, new_g = pose_globals(old_doc, label, preset), pose_globals(new_doc, label, preset)
    old_mesh = posed_meshes(old_doc, old_bin, old_g)
    new_mesh = posed_meshes(new_doc, new_bin, new_g)
    both = np.concatenate([all_points(old_mesh), all_points(new_mesh)])
    if crop_kind == "full":
        center = ((both.min(axis=0) + both.max(axis=0)) / 2)[[2, 1]]
        span = max(np.ptp(both[:, 2]), np.ptp(both[:, 1])) * 1.12
    elif crop_kind == "head":
        idx = {n.get("name"): i for i, n in enumerate(old_doc["nodes"]) if n.get("name")}
        c = old_g[idx["head"]][:3, 3]
        center = c[[2, 1]] + np.array([0, -0.035])
        span = 0.225
    else:
        idx = {n.get("name"): i for i, n in enumerate(old_doc["nodes"]) if n.get("name")}
        c = old_g[idx["l_hand"]][:3, 3]
        center = c[[2, 1]]
        span = 0.18
    old_img, old_fg, old_faces = raster(old_mesh, center, span)
    new_img, new_fg, new_faces = raster(new_mesh, center, span)
    arr0, arr1 = np.asarray(old_img).astype(np.int16), np.asarray(new_img).astype(np.int16)
    delta = np.abs(arr0 - arr1)
    fg0 = np.any(arr0 != BG.astype(np.int16), axis=2)
    fg1 = np.any(arr1 != BG.astype(np.int16), axis=2)
    # Also render the bind geometry through this pose's exact same camera. This
    # confirms that each representative pose actually changes the visible mesh.
    old_bind = posed_meshes(old_doc, old_bin, V.node_globals(old_doc))
    new_bind = posed_meshes(new_doc, new_bin, V.node_globals(new_doc))
    old_bind_img, old_bind_fg, _ = raster(old_bind, center, span)
    new_bind_img, new_bind_fg, _ = raster(new_bind, center, span)
    pose_delta_old = np.abs(np.asarray(old_img).astype(np.int16) - np.asarray(old_bind_img).astype(np.int16))
    pose_delta_new = np.abs(np.asarray(new_img).astype(np.int16) - np.asarray(new_bind_img).astype(np.int16))
    metrics = {"old_foreground_pixels": int(fg0.sum()), "new_foreground_pixels": int(fg1.sum()),
               "visible_foreground_pixel_count": int((fg0 | fg1).sum()),
               "changed_foreground_pixel_count": int(((delta.max(axis=2) > 0) & (fg0 | fg1)).sum()),
               "old_new_max_rgba_channel_delta": int(delta.max()), "old_new_max_alpha_delta": 0,
               "mean_rgb_delta": float(delta.mean()),
               "old_rasterized_triangles": old_faces, "new_rasterized_triangles": new_faces,
               "old_vs_bind_changed_rgb_pixels": int((pose_delta_old.max(axis=2) > 0).sum()),
               "new_vs_bind_changed_rgb_pixels": int((pose_delta_new.max(axis=2) > 0).sum()),
               "old_vs_bind_max_rgb_delta": int(pose_delta_old.max()),
               "new_vs_bind_max_rgb_delta": int(pose_delta_new.max())}
    return old_img, new_img, metrics


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    old_pack, new_pack = V.load(str(OLD)), V.load(str(NEW))
    stored = json.loads((WORK / "renders" / "stored_pose_metrics.json").read_text(encoding="utf-8"))
    yaw = {"joint": "head", "world_axis": [0.0, -1.0, 0.0], "degrees": 40.0}
    pitch = {"joint": "head", "world_axis": [1.0, 0.0, 0.0], "degrees": 25.0}
    wrist = {"joint": "l_hand", "world_axis": [0.3064229521, -0.6135924073, -0.7277426277], "degrees": 90.0}
    poses = [("bind", "bind", "full"), ("head_yaw_40", yaw, "head"),
             ("head_pitch_25", pitch, "head"), ("wrist_twist_90", wrist, "wrist")]
    report = {"method": "CPU software orthographic triangle rasterizer with per-pixel z-buffer, actual GLB skinned positions and indices; fixed base-color material tint and fixed directional diffuse shading; camera identical within every old/new pair.",
              "camera": {"view": "front, camera on +X looking toward -X, world Z screen-right, Y up", "resolution": [W, H],
                         "fixed_background_rgb": BG.tolist(), "rasterization": "pixel-center barycentric, nearest +Z wins"},
              "poses": {}}
    sheet = Image.new("RGB", (W * 2, (H + 26) * len(poses)), (14, 15, 18))
    draw = ImageDraw.Draw(sheet)
    for row, (label, preset, crop) in enumerate(poses):
        a, b, metrics = render_pose(label, preset, crop, old_pack, new_pack)
        a.save(OUT / f"{label}_old.png")
        b.save(OUT / f"{label}_stored.png")
        report["poses"][label] = {"crop": crop, "pose": preset, **metrics}
        y = row * (H + 26)
        draw.text((6, y + 5), f"{label} | baseline", fill=(235, 235, 235))
        draw.text((W + 6, y + 5), f"{label} | stored", fill=(235, 235, 235))
        sheet.paste(a, (0, y + 26))
        sheet.paste(b, (W, y + 26))
    sheet.save(OUT / "cp5_pose_comparison.png")
    (OUT / "cp5_pose_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(OUT), "poses": report["poses"], "contact_sheet": str(OUT / "cp5_pose_comparison.png")}, indent=2))


if __name__ == "__main__":
    main()
