#!/usr/bin/env python3
"""export_character.py -- export a `.md6mesh` (or a filtered set of submeshes) as a .glb.

Bind-pose character export.  No skeleton/skin is written to the glTF yet (stage 6
is a rigging report only).  Mesh data stays in game space (Z-up, render units /
128) and the node carries the Y-up conversion, exactly like the map exporter, so
vertices and normals need no per-file rewrite.

Textures come from `prepare_export_textures.py` (textures/export/material_config.json).
They are embedded in the .glb by default (`--texture-mode embed`).  Normal maps
are OpenGL (green up) and the glb has no TANGENT attribute, so GLTFLoader sets
`normalScale.y = -1`; a viewer must keep that value (resetting it flips the
lighting, the map fly-through's old bug).  `--no-textures` reproduces the stage-3
untextured exports.

Submesh filters:
    --exclude-material damage     drop submeshes whose material contains the text
    --exclude-submesh damage      drop submeshes whose name contains the text
    --keep-submesh a,b,c          keep only these exact submesh names
    --attach head.md6mesh         add another mesh's submeshes (e.g. the head prop)

Character table mode (`--character <id>`) resolves the family, package and
source meshes from `character_table.py`, including Sebastian's runtime head prop.
`--assembly <name>` selects one of the entity-record part assemblies (its parts
replace the base model's matching default pieces).  `--attachments` keeps the
attached weapon/prop submeshes and `AttachingItemList` items and moves them to
their target joint instead of leaving them at the origin.

Usage:
    python export_character.py --character pl0000 --out ../characters/pl0000/out/pl0000.glb
    python export_character.py --character np00xx --assembly np00xx__0053_0150_0250 --out out/np00xx.glb
    python export_character.py --character em8400 --attachments --out out/em8400_att.glb
    python export_character.py --id pl0000 --out out/sebastian.glb
    python export_character.py --id pl0000 --assembly builtin --no-textures \
        --out out/sebastian_builtin_head.glb
    python export_character.py --id pl0020 --out out/sebastian_coat_textured.glb
"""
import argparse
import hashlib
import json
import os
import struct
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6mesh_parse  # noqa: E402
import character_table  # noqa: E402
import pkgscan  # noqa: E402
import char_rig  # noqa: E402
import material_resolver  # noqa: E402

SCALE = 128.0
YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float64)


class Builder:
    def __init__(self):
        self.bin = bytearray()
        self.views, self.accs = [], []

    def add(self, arr, target):
        b = arr if isinstance(arr, (bytes, bytearray)) else arr.tobytes()
        off = len(self.bin)
        self.bin += b
        self.bin += b"\0" * (-len(self.bin) % 4)
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(b)}
        if target:
            v["target"] = target
        self.views.append(v)
        return len(self.views) - 1

    def accessor(self, arr, ctype, atype, target, minmax=False):
        bv = self.add(arr, target)
        a = {"bufferView": bv, "componentType": ctype, "count": int(arr.shape[0]), "type": atype}
        if minmax:
            a["min"] = [float(x) for x in arr.min(axis=0)]
            a["max"] = [float(x) for x in arr.max(axis=0)]
        self.accs.append(a)
        return len(self.accs) - 1


def mesh_path(package, cid):
    root = config.EXTRACT / package / "characters" / "pl" / cid / "model"
    files = [p for p in root.iterdir() if p.name.lower().endswith(".md6mesh")]
    # prefer the full LOD: _ng or unsuffixed over _l/_m
    files.sort(key=lambda p: (p.stem.lower().endswith(("_l", "_m")), p.stem.lower()))
    return files[0]


def load_material_config(path):
    """Return {lower-case material name: entry} or {} when textures are off."""
    if not path or not os.path.isfile(path):
        return {}
    data = json.load(open(path, encoding="utf-8"))
    return {k.lower(): v for k, v in data.get("materials", {}).items()}


def _table_rec(doc, rid, rec):
    """Table mesh row plus the owning id/prefix needed by the extractor."""
    row = dict(rec)
    entry = doc["characters"].get(rid)
    if entry:
        row.setdefault("prefix", entry["prefix"])
        row.setdefault("id", entry["id"])
    if "package" not in row and "primary" in row:
        row["package"] = row["primary"]
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", default=None, help="character id (legacy: looks under the extracted package)")
    ap.add_argument("--character", default=None,
                    help="character id resolved through character_table.py")
    ap.add_argument("--table-mesh", default=None,
                    help="with --character: export one table mesh by name (variant/LOD)")
    ap.add_argument("--package", default="losing_grip_on_ourselves")
    ap.add_argument("--mesh", default=None, help="explicit .md6mesh path (overrides --id)")
    ap.add_argument("--attach", action="append", default=[], help="extra .md6mesh to merge")
    ap.add_argument("--exclude-material", action="append", default=[])
    ap.add_argument("--exclude-submesh", action="append", default=[])
    ap.add_argument("--keep-submesh", default=None,
                    help="comma separated exact submesh names")
    ap.add_argument("--assembly", default=None,
                    help="table assembly name, or the legacy runtime|builtin head choice")
    ap.add_argument("--attachments", action="store_true",
                    help="keep attached weapon/prop submeshes and AttachingItemList items "
                         "and move them to their target joint")
    ap.add_argument("--include-damage", action="store_true",
                    help="keep the damage-shell submeshes (off by default)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--texture-mode", choices=["uri", "embed"], default="embed",
                    help="embed textures in the .glb (default) or write relative URI references")
    ap.add_argument("--material-config", default=None,
                    help="JSON from prepare_export_textures.py (default: the work folder's "
                         "textures/export/material_config.json, or <character>/textures/... "
                         "with --character)")
    ap.add_argument("--textures-dir", default=None,
                    help="folder with the glTF-ready images (default: the config's folder)")
    ap.add_argument("--no-textures", action="store_true",
                    help="ignore the material config and write the stage-3 untextured materials")
    a = ap.parse_args(argv)

    # pl0000's body-only submesh set comes from the shipped bmd6model:
    # meshKits { Heads 2 { "headless" = ... } }
    HEADLESS = ("m_ring__rm,m_vest_metal__nvm,m_holster__lt,m_botton__nv,m_hand_l,"
                "m_metal5,m_vest__nv,m_boots2__bt,m_metal__mt,m_r_shrit_arm__na,"
                "m_pants_leg__np,m_r_sholder,m_shirt__nn")

    char_mode = a.character is not None
    cid = (a.character or a.id or "").lower()
    legacy_assembly = a.assembly if a.assembly in ("runtime", "builtin") else None
    named_assembly = None if a.assembly in (None, "runtime", "builtin") else a.assembly
    if not char_mode and a.assembly is None:
        legacy_assembly = "runtime"
    if not char_mode and named_assembly:
        ap.error("--assembly <name> needs --character; legacy choices are runtime|builtin")

    table = records = None
    attach_indices = set()
    if a.mesh:
        paths = [a.mesh]
    elif char_mode:
        table = character_table.load()
        entry = character_table.get(table, cid)
        if a.table_mesh:
            rec = entry["meshes"].get(a.table_mesh.lower())
            if not rec:
                raise SystemExit("unknown mesh %r for %s" % (a.table_mesh, cid))
            records = [(cid, rec)]
            named_assembly = None
        elif named_assembly:
            records = character_table.assembly_meshes(table, cid, named_assembly)
        else:
            records = character_table.source_meshes(table, cid, "default")
        if a.assembly == "builtin" and cid == "pl0000":
            records = records[:1]
        if a.attachments and not a.table_mesh:
            scan = pkgscan.scan(verbose=False)
            for att in entry["attachments"]:
                rec = scan["meshes"].get(att["mesh"])
                if rec:
                    records.append((rec["id"], rec))
        root = config.WORK / cid / "extract"
        extract_rows = [_table_rec(table, rid, rec) for rid, rec in records]
        pkgscan.extract_meshes(extract_rows, root, verbose=False)
        paths = [str(pkgscan.mesh_file(root, r)) for r in extract_rows]
        attach_indices = set(range(len(extract_rows) - len(entry["attachments"]),
                                   len(extract_rows))) if (a.attachments and not a.table_mesh) else set()
    elif a.id:
        paths = [str(mesh_path(a.package, a.id))]
    else:
        ap.error("give --id, --character or --mesh")

    ex_mat = [s.lower() for s in a.exclude_material]
    ex_sub = [s.lower() for s in a.exclude_submesh]
    if not a.include_damage:
        ex_mat.append("damage")
        ex_sub.append("damage")

    keep = None
    if a.keep_submesh:
        keep = {s.strip().lower() for s in a.keep_submesh.split(",") if s.strip()}

    if char_mode:
        if cid == "pl0000" and a.assembly in (None, "runtime") and not a.table_mesh:
            if keep is None:
                keep = {s.strip().lower() for s in HEADLESS.split(",")}
            ex_sub.append("m_eye_screen")      # separate "eye_screen" mesh kit
    elif legacy_assembly == "runtime":
        if (a.id or "").lower() == "pl0000":
            if keep is None:
                keep = {s.strip().lower() for s in HEADLESS.split(",")}
            if not a.attach:
                paths.append(str(mesh_path(a.package, "pl0010")))
            ex_sub.append("m_eye_screen")      # separate "eye_screen" mesh kit
        else:
            print("note: runtime head composition is defined for pl0000; using builtin head")
    paths += [str(x) for x in a.attach]

    # ---- part replacement and attachment plan --------------------------
    covered_slots = set()
    if char_mode and named_assembly and records:
        for rid, rec in records[1:]:
            p = character_table.part_of(rid)
            if p and p[1] is not None:
                covered_slots.add(p[1])
    body_slots = {}
    if covered_slots and char_mode:
        body_id = records[0][0]
        for sub in table["characters"][body_id]["meshes"][records[0][1]["mesh"]]["submeshes"]:
            slot, _why = character_table.slot_of_submesh(body_id, sub)
            body_slots[(sub["name"].lower(), sub["material"].lower())] = slot
    resolver = None
    weapon_plans = {}
    external_plans = {}
    if a.attachments and char_mode and paths:
        scan = pkgscan.scan(verbose=False)
        resolver = material_resolver.MaterialResolver(scan)
        base_bind, _base_skin = char_rig.bind_globals(paths[0])
        for pi, path in enumerate(paths):
            if pi in attach_indices:
                external_plans[pi] = char_rig.plan_external(path, base_bind)
            else:
                weapon_plans[pi] = char_rig.plan_weapons(path, resolver, cid,
                                                       base_bind)

    B = Builder()
    meshes, nodes = [], []
    materials, matmap = [], {}
    stats = {"prims": 0, "verts": 0, "tris": 0, "skipped": []}
    lo = np.array([1e30] * 3)
    hi = np.array([-1e30] * 3)

    out = (config.WORK / a.out if not os.path.isabs(a.out) else a.out) if a.out else None
    if out is None:
        if not char_mode:
            raise SystemExit("--out is required without --character")
        if named_assembly:
            out = (config.WORK / cid / "assemblies" / named_assembly / "out" /
                   (named_assembly + ".glb"))
        elif a.table_mesh:
            out = config.WORK / cid / "out" / (a.table_mesh + ".glb")
        else:
            suffix = "_attachments" if a.attachments else ""
            out = config.WORK / cid / "out" / (cid + suffix + ".glb")
    outdir = os.path.dirname(os.path.abspath(out))
    cfg_path = a.material_config
    if cfg_path is None:
        cfg_path = str(config.WORK / "textures/export/material_config.json")
        if char_mode:
            cfg_path = str(config.WORK / cid / "textures/export/material_config.json")
    elif not os.path.isabs(cfg_path) and not os.path.isfile(cfg_path):
        cfg_path = config.WORK / cfg_path
    if not a.no_textures and not os.path.isfile(str(cfg_path)):
        raise SystemExit("material config not found: %s\n"
                         "run prepare_export_textures.py first, or pass --no-textures"
                         % cfg_path)
    mcfg = {} if a.no_textures else load_material_config(str(cfg_path))
    texdir = a.textures_dir or (os.path.dirname(cfg_path) if mcfg else None)
    if texdir and not os.path.isabs(texdir):
        texdir = config.WORK / texdir
    if mcfg and not os.path.isdir(str(texdir)):
        raise SystemExit("texture folder not found: %s" % texdir)

    images, textures, samplers = [], [], []
    image_cache = {}
    tex_bytes = 0
    if mcfg:
        samplers.append({"magFilter": 9729, "minFilter": 9987,
                         "wrapS": 10497, "wrapT": 10497})

    def get_texture(filename):
        nonlocal tex_bytes
        path = os.path.join(str(texdir), filename)
        data = open(path, "rb").read()
        key = hashlib.sha256(data).hexdigest()
        if key in image_cache:
            return image_cache[key]
        ext = os.path.splitext(filename)[1].lower()
        mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
        if a.texture_mode == "embed":
            img = {"bufferView": B.add(data, None), "mimeType": mime}
        else:
            img = {"uri": os.path.relpath(path, outdir).replace("\\", "/")}
        images.append(img)
        textures.append({"sampler": 0, "source": len(images) - 1})
        image_cache[key] = len(textures) - 1
        tex_bytes += len(data)
        return image_cache[key]

    def make_material(name):
        e = mcfg.get(name.lower())
        if not e:
            return {
                "name": name,
                "pbrMetallicRoughness": {"baseColorFactor": [0.62, 0.60, 0.57, 1.0],
                                         "metallicFactor": 0.0, "roughnessFactor": 0.75},
                "doubleSided": True,
                "extras": {"source_material": name, "textured": False},
            }
        pbr = {
            "baseColorFactor": [float(x) for x in e.get("baseColorFactor", [1, 1, 1, 1])],
            "metallicFactor": float(e.get("metallicFactor", 0.0)),
            "roughnessFactor": float(e.get("roughnessFactor", 1.0)),
        }
        if e.get("base"):
            pbr["baseColorTexture"] = {"index": get_texture(e["base"]), "texCoord": 0}
        if e.get("occlusion"):
            pbr["baseColorTexture"] = {"index": get_texture(e["occlusion"]), "texCoord": 0}
        if e.get("roughness"):
            pbr["metallicRoughnessTexture"] = {"index": get_texture(e["roughness"]),
                                               "texCoord": 0}
        mat = {
            "name": name,
            "pbrMetallicRoughness": pbr,
            "doubleSided": bool(e.get("doubleSided", True)),
            "extras": {
                "source_material": name,
                "role": e.get("role", "opaque"),
                "render_order": int(e.get("renderOrder", 0)),
                "textured": any(e.get(k) for k in ("base", "occlusion", "normal", "roughness")),
                "normal_convention": "OpenGL (green up); keep GLTFLoader normalScale.y = -1",
            },
        }
        if e.get("normal"):
            mat["normalTexture"] = {"index": get_texture(e["normal"]), "texCoord": 0}
        if e.get("specular") or e.get("specularFactor") is not None:
            ext = {
                "specularFactor": float(e.get("specularFactor", 1.0)),
            }
            if e.get("specular"):
                ext["specularTexture"] = {"index": get_texture(e["specular"]), "texCoord": 0}
            if e.get("specularColorFactor"):
                ext["specularColorFactor"] = [float(x) for x in e["specularColorFactor"]]
            mat.setdefault("extensions", {})["KHR_materials_specular"] = ext
        if e.get("anisotropy") is not None:
            mat.setdefault("extensions", {})["KHR_materials_anisotropy"] = {
                "anisotropyStrength": float(e["anisotropy"]),
                "anisotropyRotation": float(e.get("anisotropyRotation", 0.0)),
            }
        mode = e.get("alphaMode", "OPAQUE")
        if mode != "OPAQUE":
            mat["alphaMode"] = mode
            if mode == "MASK":
                mat["alphaCutoff"] = float(e.get("alphaCutoff", 0.5))
        if e.get("notes"):
            mat["extras"]["notes"] = e["notes"]
        return mat

    for pi, path in enumerate(paths):
        h, subs = md6mesh_parse.parse(path)
        prims = []
        for s in subs:
            name, mat = s.name.lower(), s.material.lower()
            if covered_slots and pi == 0:
                slot = body_slots.get((name, mat))
                if slot in covered_slots:
                    stats["skipped"].append((s.name, "replaced by a part"))
                    continue
            if (char_mode and not a.attachments
                    and material_resolver.is_attachment_material(s.material, cid)):
                stats["skipped"].append((s.name, "attachment (off)"))
                continue
            if any(x in mat for x in ex_mat) or any(x in name for x in ex_sub):
                stats["skipped"].append((s.name, "filtered"))
                continue
            if keep is not None and pi == 0 and name not in keep:
                if not (a.include_damage and "damage" in name):
                    stats["skipped"].append((s.name, "not kept"))
                    continue
            if not s.verts:
                continue
            P = np.asarray([v[:3] for v in s.verts], dtype=np.float64)
            T = np.asarray(list(s.triangles()), dtype=np.int64)
            if len(T) == 0:
                continue
            T = T[:, [0, 2, 1]]      # stored clockwise -> CCW outward
            nrm = np.asarray(s.normals, dtype=np.float64)
            ln = np.linalg.norm(nrm, axis=1, keepdims=True)
            badn = ln[:, 0] < 1e-6
            nrm = nrm / np.maximum(ln, 1e-6)
            nrm[badn] = (0.0, 0.0, 1.0)
            plan = external_plans.get(pi) or weapon_plans.get(pi, {}).get(name)
            if plan and plan.get("T") is not None:
                M = plan["T"]
                P = P @ M[:3, :3].T + M[:3, 3]
                nrm = nrm @ M[:3, :3].T
                nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
            pos = (P / SCALE).astype(np.float32)
            uv = np.asarray([v[3:5] for v in s.verts], dtype=np.float32)

            attrs = {"POSITION": B.accessor(pos, 5126, "VEC3", 34962, True),
                     "NORMAL": B.accessor(nrm.astype(np.float32), 5126, "VEC3", 34962),
                     "TEXCOORD_0": B.accessor(uv, 5126, "VEC2", 34962)}
            if len(P) <= 65535:
                idx = T.reshape(-1).astype(np.uint16)
                ct = 5123
            else:
                idx = T.reshape(-1).astype(np.uint32)
                ct = 5125
            bv = B.add(idx, 34963)
            B.accs.append({"bufferView": bv, "componentType": ct,
                           "count": int(idx.shape[0]), "type": "SCALAR"})

            if mat not in matmap:
                matmap[mat] = len(materials)
                materials.append(make_material(s.material))
            prims.append({"attributes": attrs, "indices": len(B.accs) - 1,
                          "mode": 4, "material": matmap[mat]})
            stats["prims"] += 1
            stats["verts"] += len(P)
            stats["tris"] += len(T)
            lo = np.minimum(lo, P.min(axis=0))
            hi = np.maximum(hi, P.max(axis=0))
        if prims:
            meshes.append({"name": os.path.basename(path), "primitives": prims})
            nodes.append({"name": os.path.splitext(os.path.basename(path))[0],
                          "mesh": len(meshes) - 1})

    # one root node carrying the Z-up -> Y-up conversion
    T = YUP.copy()
    for n in nodes:
        n["matrix"] = [float(x) for x in T.T.reshape(-1)]
    gltf = {
        "asset": {"version": "2.0", "generator": "export_character.py"},
        "scene": 0,
        "scenes": [{"name": "TEW character", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": B.accs,
        "bufferViews": B.views,
        "buffers": [{"byteLength": len(B.bin)}],
    }
    if images:
        gltf["images"] = images
        gltf["textures"] = textures
        gltf["samplers"] = samplers
    used_ext = sorted({k for m in materials for k in m.get("extensions", {})})
    if used_ext:
        gltf["extensionsUsed"] = used_ext
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binb = bytes(B.bin) + b"\0" * (-len(B.bin) % 4)
    total = 12 + 8 + len(js) + (8 + len(binb) if binb else 0)
    os.makedirs(outdir, exist_ok=True)
    with open(out, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON"))
        f.write(js)
        if binb:
            f.write(struct.pack("<I4s", len(binb), b"BIN\0"))
            f.write(binb)

    size = hi - lo
    print("wrote %s  (%.2f MB)" % (out, total / 1e6))
    print("files: %s" % ", ".join(os.path.basename(p) for p in paths))
    print("primitives: %d, vertices: %d, triangles: %d, materials: %d"
          % (stats["prims"], stats["verts"], stats["tris"], len(materials)))
    if images:
        print("textures: %d images, %.2f MB, mode %s"
              % (len(images), tex_bytes / 1e6, a.texture_mode))
    else:
        print("textures: none (--no-textures)")
    print("submeshes kept: %d, skipped: %d (%s)"
          % (stats["prims"], len(stats["skipped"]),
             ", ".join("%s:%s" % x for x in stats["skipped"][:6]) +
             (" ..." if len(stats["skipped"]) > 6 else "")))
    print("bounds (render units, Z-up): min (%.1f, %.1f, %.1f)  max (%.1f, %.1f, %.1f)"
          % (lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]))
    print("size: %.3f x %.3f x %.3f map units (%.1f x %.1f x %.1f render units)"
          % (size[0] / SCALE, size[1] / SCALE, size[2] / SCALE, size[0], size[1], size[2]))
    print("proportions: height %.1f, arm span / height %.2f, depth / height %.2f"
          % (size[2], size[1] / max(size[2], 1e-6), size[0] / max(size[2], 1e-6)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
