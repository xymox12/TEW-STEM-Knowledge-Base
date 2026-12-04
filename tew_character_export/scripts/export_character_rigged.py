#!/usr/bin/env python3
"""export_character_rigged.py -- skinned glTF for any shipped character.

The generic path (`--character <id>`) builds the skeleton from the parent array
each `.md6mesh` stores (`char_rig.stored_parents`).  Several meshes (base +
head prop, base + entity parts) are merged by joint name: shared names become
one node, the base/body mesh's parent wins on a conflict (the same rule as
Sebastian's `spine_02`), and the conflict is printed.

The file contains:

  * an armature root `<id>_rig` (Sebastian keeps `sebastian_rig`);
  * one skin per source mesh over that mesh's own joints, sharing the merged
    joint nodes;
  * inverse bind matrices and joint node transforms in the same Z-up -> Y-up /
    128-unit space as the unrigged export, so the bind pose is identical to it;
  * JOINTS_0 (4 x unsigned byte) and WEIGHTS_0 (4 x normalised unsigned short)
    with the `nested` 3/4-bone decode (`--weights nibble` for A/B);
  * helper joints as plain nodes (`extras.tew_role`); `*_normalmap` helpers are
    left out of every skin when no vertex references them;
  * assembly parts: the base submeshes they replace are dropped;
  * attachments (`--attachments`): weapon submeshes and `AttachingItemList`
    items are moved to their target joint and skinned 100% to it.

Sebastian (`pl0000`) names the armature `sebastian_rig`.  He reads the generated
`rig/hierarchy_stored.json` when it is in the work folder; without it, the tree
comes from the stored parent arrays (the generic merge reproduces that file
joint-for-joint, only the known `spine_02` conflict is recorded) and the joint
roles from `stored_roles` (CHR-O45).

Usage:
    python scripts/export_character_rigged.py --character pl1000
    python scripts/export_character_rigged.py --character em8400 --out out/em8400_rigged.glb
    python scripts/export_character_rigged.py --character np00xx \
        --assembly np00xx__0053_0150_0250 --out out/haunted_rigged.glb
    python scripts/export_character_rigged.py --out out/sebastian_rigged_stored.glb
"""
import argparse
import hashlib
import json
import os
import struct
import sys
from collections import defaultdict

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402
import build_character_glb as ec  # noqa: E402
import character_table  # noqa: E402
import char_rig  # noqa: E402
import material_resolver  # noqa: E402
import pkgscan  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
BODY_MESH = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
HEAD_MESH = "characters/pl/pl0010/model/pl0010_ng.md6mesh"

HEADLESS = ("m_ring__rm,m_vest_metal__nvm,m_holster__lt,m_botton__nv,m_hand_l,"
            "m_metal5,m_vest__nv,m_boots2__bt,m_metal__mt,m_r_shrit_arm__na,"
            "m_pants_leg__np,m_r_sholder,m_shirt__nn").split(",")

C4 = np.eye(4)
C4[:3, :3] = ec.YUP[:3, :3]          # (x, y, z) -> (x, z, -y)


# ---------------------------------------------------------------------------
def decode(js, b, scheme):
    d = len(set(js))
    h = (b >> 4) / 16.0
    l = (b & 15) / 16.0
    if d == 1:
        return [(js[0], 1.0)]
    if d == 2:
        return [(js[0], 1.0 - h), (js[1], h)]
    if scheme == "nested":
        pairs = [(js[0], (1.0 - l) * (1.0 - h)), (js[1], (1.0 - l) * h),
                 (js[2], l * (1.0 - h)), (js[3], l * h)]
    elif scheme == "nibble":
        pairs = [(js[0], 1.0 - h - l), (js[1], h), (js[2], l)]
    else:
        raise SystemExit("unknown weight scheme %r" % scheme)
    acc = {}
    for k, w in pairs:
        if w > 1e-9:
            acc[k] = acc.get(k, 0.0) + w
    s = sum(acc.values())
    return [(k, v / s) for k, v in sorted(acc.items(), key=lambda x: -x[1])]


def quantize(ws):
    q = [int(round(w * 65535.0)) for _, w in ws]
    q += [0] * (4 - len(q))
    q = q[:4]
    q[0] += 65535 - sum(q)
    return q


def ec_mat(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def mesh_name(role, mesh):
    if role == "body":
        return "body_mesh"
    if role in ("head", "head_prop"):
        return "head_mesh"
    if role == "attachment":
        return mesh + "_attachment"
    return mesh + "_mesh"


def helper_role(name):
    low = name.lower()
    if low.endswith("_normalmap"):
        return "helper:normalmap"
    if (low.startswith(("sup_", "bn_")) or "_sup_" in low or "_bn_" in low
            or "twist" in low):
        return "helper:other"
    return None


def stored_roles(parents, skins):
    """Joint roles as rig/hierarchy_stored.json records them (rig_hierarchy.py).

    A joint is `deform` when any vertex of any source skin references it;
    otherwise `helper:attach` for attach/origin/trajectory/event_pos joints and
    `helper:unused` for the rest.  `*_normalmap` joints are always
    `helper:normalmap`.
    """
    verts = defaultdict(int)
    for sk in skins:
        for sub in sk.subs:
            for js in sub.joints:
                for j in {j for j in js if j}:
                    verts[sk.name(j)] += 1
    role = {}
    for n in parents:
        if n.endswith("_normalmap"):
            role[n] = "helper:normalmap"
        elif verts[n] == 0 and (n.startswith("attach")
                                or n in ("origin", "trajectory", "event_pos")):
            role[n] = "helper:attach"
        elif verts[n] == 0:
            role[n] = "helper:unused"
        else:
            role[n] = "deform"
    return role


# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None)
    ap.add_argument("--id", default=None, help="legacy alias for --character")
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--table-mesh", default=None,
                    help="with --character: one table mesh by name (variant/LOD)")
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--include-damage", action="store_true",
                    help="keep the damage-shell submeshes (off by default)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--weights", choices=["nested", "nibble"], default="nested")
    ap.add_argument("--texture-mode", choices=["uri", "embed"], default="embed")
    ap.add_argument("--material-config", default=None)
    ap.add_argument("--hierarchy", default=None,
                    help="legacy hierarchy JSON (default for pl0000: rig/hierarchy_stored.json)")
    ap.add_argument("--no-textures", action="store_true")
    a = ap.parse_args(argv)

    cid = (a.character or a.id or "").lower()
    char_mode = bool(cid)
    table = None
    scan = None
    records = None
    attach_indices = set()
    roles = []
    if char_mode:
        table = character_table.load()
        entry = character_table.get(table, cid)
        if a.table_mesh:
            rec = entry["meshes"].get(a.table_mesh.lower())
            if not rec:
                raise SystemExit("unknown mesh %r for %s" % (a.table_mesh, cid))
            records = [(cid, rec)]
            roles = ["body"]
        elif a.assembly:
            records = character_table.assembly_meshes(table, cid, a.assembly)
        else:
            records = character_table.source_meshes(table, cid, "default")
        if a.assembly == "builtin" and cid == "pl0000":
            records = records[:1]
        roles = ["body"] + ["other"] * (len(records) - 1)
        if a.assembly:
            slot_role = {0: "head", 1: "upper", 2: "lower"}
            for i, (rid, _rec) in enumerate(records[1:], 1):
                p = character_table.part_of(rid)
                roles[i] = slot_role.get(p[1] if p else None, "extra")
        elif cid == "pl0000" and len(records) > 1:
            roles[1] = "head"
        if a.attachments and not a.table_mesh:
            scan = pkgscan.scan(verbose=False)
            for att in entry["attachments"]:
                rec = scan["meshes"].get(att["mesh"])
                if rec:
                    records.append((rec["id"], rec))
                    roles.append("attachment")
        root = config.WORK / cid / "extract"
        rows = []
        for rid, rec in records:
            r = dict(rec)
            o = table["characters"].get(rid)
            if o:
                r.setdefault("prefix", o["prefix"])
                r.setdefault("id", o["id"])
            rows.append(r)
        pkgscan.extract_meshes(rows, root, verbose=False)
        paths = [str(pkgscan.mesh_file(root, r)) for r in rows]
        attach_indices = set(range(len(rows) - len(entry["attachments"]),
                                   len(rows))) if (a.attachments and not a.table_mesh) else set()
    else:
        if not a.id and not a.out:
            ap.error("give --character, --id or --out")
        if a.id:
            paths = [str(ec.mesh_path(PACKAGE, a.id))]
            if a.id.lower() == "pl0000":
                paths.append(str(ec.mesh_path(PACKAGE, "pl0010")))
        else:
            paths = [str(config.EXTRACT / PACKAGE / BODY_MESH),
                     str(config.EXTRACT / PACKAGE / HEAD_MESH)]
        roles = ["body", "head"] if len(paths) == 2 else ["body"]
        cid = (a.id or "pl0000").lower()

    legacy = cid == "pl0000" and not a.assembly and not a.table_mesh
    root_name = "sebastian_rig" if legacy else (cid + "_rig")

    # ---- 1. skeleton: stored parent arrays, merged by joint name ----------
    parents = role = None
    conflicts = []
    labels = [os.path.basename(p) for p in paths]
    # Sebastian: the generated rig/hierarchy_stored.json is used when present (its
    # output is unchanged); without it, the same tree and roles are rebuilt from
    # the stored parent arrays below (CHR-O45).  An explicit --hierarchy must exist.
    use_json = bool(a.hierarchy) and (legacy or not char_mode)
    if legacy and not a.hierarchy:
        use_json = (config.WORK / "rig" / "hierarchy_stored.json").is_file()
        if not use_json:
            print("rig/hierarchy_stored.json not found: building Sebastian's skeleton "
                  "from the stored parent arrays")
    if use_json:
        hier_path = a.hierarchy or "rig/hierarchy_stored.json"
        hp = config.WORK / hier_path if not os.path.isabs(hier_path) else hier_path
        if not os.path.isfile(str(hp)):
            raise SystemExit("hierarchy JSON is missing: %s" % hp)
        hier = json.load(open(hp, encoding="utf-8"))
        parents = {n: j["parent"] for n, j in hier["joints"].items()}
        role = {n: j["role"] for n, j in hier["joints"].items()}
        label = os.path.basename(str(hp))
    else:
        trees = []
        for p in paths:
            t, _off = char_rig.stored_parents(p)
            trees.append(t)
        parents, conflicts = char_rig.merge_parents(trees, labels=labels)
        role = {}
        label = "stored parent arrays (%d mesh%s)" % (len(trees),
                                                     "" if len(trees) == 1 else "es")

    skins_src = []
    binds = []
    for p in paths:
        b, sk = char_rig.bind_globals(p)
        binds.append(b)
        skins_src.append(sk)
    if legacy and not use_json:
        role = stored_roles(parents, skins_src)

    root_joint = next(n for n, p in parents.items() if p is None)

    def bind_of(name):
        if name == root_joint:
            return np.eye(4)
        for b in binds:
            if name in b:
                return b[name]
        raise SystemExit("joint %s has no bind matrix" % name)

    common = set(binds[0])
    bind_conflicts = []
    for b in binds[1:]:
        for name in common & set(b):
            if np.abs(b[name] - binds[0][name]).max() > 1e-4:
                bind_conflicts.append(name)
    # master joint slots for a stable child order
    master_names = [sk.name(j) for sk in [skins_src[0]] for j in sk.real_ids()]
    body_slot = {n: i for i, n in enumerate(master_names)}
    order = char_rig.tree_order(parents, body_slot)
    node = {n: i for i, n in enumerate(order)}
    B = {n: bind_of(n) for n in order}
    D = np.eye(4)
    D[0, 0] = D[1, 1] = D[2, 2] = 1.0 / ec.SCALE
    BP = {n: C4 @ D @ B[n] for n in order}
    IBM = {n: np.linalg.inv(BP[n]) for n in order}
    local = {}
    for n in order:
        p = parents[n]
        local[n] = (np.linalg.inv(BP[p]) @ BP[n]) if p else BP[n]

    # ---- 2. part replacement and attachment plan --------------------------
    ex_mat = [] if a.include_damage else ["damage"]
    ex_sub = [] if a.include_damage else ["damage"]
    keep = None
    if legacy or (char_mode and cid == "pl0000" and a.assembly is None
                  and not a.table_mesh):
        keep = {s.lower() for s in HEADLESS}
        if cid == "pl0000":
            ex_sub.append("m_eye_screen")
    covered = set()
    if char_mode and a.assembly and records:
        for rid, _rec in records[1:]:
            p = character_table.part_of(rid)
            if p and p[1] is not None:
                covered.add(p[1])
    body_slots = {}
    if covered:
        body_id = records[0][0]
        for sub in table["characters"][body_id]["meshes"][records[0][1]["mesh"]]["submeshes"]:
            slot, _why = character_table.slot_of_submesh(body_id, sub)
            body_slots[(sub["name"].lower(), sub["material"].lower())] = slot
    resolver = None
    weapon_plans = {}
    external_plans = {}
    if a.attachments and char_mode and paths:
        resolver = material_resolver.MaterialResolver(scan or pkgscan.scan(verbose=False))
        base_bind = binds[0]
        for pi, path in enumerate(paths):
            if pi in attach_indices:
                external_plans[pi] = char_rig.plan_external(path, base_bind)
            else:
                weapon_plans[pi] = char_rig.plan_weapons(path, resolver, cid, base_bind)

    # ---- 3. materials (same as export_character.py) -----------------------
    Bld = ec.Builder()
    if a.out is None:
        if not char_mode:
            out = config.WORK / "out" / "sebastian_rigged_stored.glb"
        elif a.assembly:
            out = (config.WORK / cid / "assemblies" / a.assembly / "out" /
                   (a.assembly + "_rigged.glb"))
        elif a.table_mesh:
            out = config.WORK / cid / "out" / (a.table_mesh + "_rigged.glb")
        else:
            suffix = "_attachments" if a.attachments else ""
            out = config.WORK / cid / "out" / (cid + "_rigged" + suffix + ".glb")
    else:
        out = config.WORK / a.out if not os.path.isabs(a.out) else a.out
    outdir = os.path.dirname(os.path.abspath(out))
    cfg_path = a.material_config
    if cfg_path is None:
        cfg_path = str(config.WORK / "textures/export/material_config.json")
        if char_mode:
            cfg_path = str(config.WORK / cid / "textures/export/material_config.json")
    elif not os.path.isabs(cfg_path):
        cfg_path = str(config.WORK / cfg_path)
    if not a.no_textures and not os.path.isfile(cfg_path):
        raise SystemExit("material config not found: %s\n"
                         "run prepare_export_textures.py first, or pass --no-textures"
                         % cfg_path)
    mcfg = {} if a.no_textures else ec.load_material_config(cfg_path)
    texdir = os.path.dirname(cfg_path) if mcfg else None

    images, textures, samplers = [], [], []
    image_cache = {}
    tex_bytes = 0
    if mcfg:
        samplers.append({"magFilter": 9729, "minFilter": 9987,
                         "wrapS": 10497, "wrapT": 10497})

    def get_texture(filename):
        nonlocal tex_bytes
        path = os.path.join(texdir, filename)
        data = open(path, "rb").read()
        key = hashlib.sha256(data).hexdigest()
        if key in image_cache:
            return image_cache[key]
        ext = os.path.splitext(filename)[1].lower()
        mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
        if a.texture_mode == "embed":
            img = {"bufferView": Bld.add(data, None), "mimeType": mime}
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
            return {"name": name,
                    "pbrMetallicRoughness": {"baseColorFactor": [0.62, 0.60, 0.57, 1.0],
                                             "metallicFactor": 0.0,
                                             "roughnessFactor": 0.75},
                    "doubleSided": True,
                    "extras": {"source_material": name, "textured": False}}
        pbr = {"baseColorFactor": [float(x) for x in e.get("baseColorFactor", [1, 1, 1, 1])],
               "metallicFactor": float(e.get("metallicFactor", 0.0)),
               "roughnessFactor": float(e.get("roughnessFactor", 1.0))}
        if e.get("base"):
            pbr["baseColorTexture"] = {"index": get_texture(e["base"]), "texCoord": 0}
        if e.get("occlusion"):
            pbr["baseColorTexture"] = {"index": get_texture(e["occlusion"]), "texCoord": 0}
        if e.get("roughness"):
            pbr["metallicRoughnessTexture"] = {"index": get_texture(e["roughness"]),
                                               "texCoord": 0}
        mat = {"name": name, "pbrMetallicRoughness": pbr,
               "doubleSided": bool(e.get("doubleSided", True)),
               "extras": {"source_material": name, "role": e.get("role", "opaque"),
                          "render_order": int(e.get("renderOrder", 0)),
                          "textured": any(e.get(k) for k in
                                          ("base", "occlusion", "normal", "roughness")),
                          "normal_convention": "OpenGL (green up); keep GLTFLoader "
                                               "normalScale.y = -1"}}
        if e.get("normal"):
            mat["normalTexture"] = {"index": get_texture(e["normal"]), "texCoord": 0}
        if e.get("specular") or e.get("specularFactor") is not None:
            ext = {"specularFactor": float(e.get("specularFactor", 1.0))}
            if e.get("specular"):
                ext["specularTexture"] = {"index": get_texture(e["specular"]),
                                          "texCoord": 0}
            if e.get("specularColorFactor"):
                ext["specularColorFactor"] = [float(x) for x in e["specularColorFactor"]]
            mat.setdefault("extensions", {})["KHR_materials_specular"] = ext
        if e.get("anisotropy") is not None:
            mat.setdefault("extensions", {})["KHR_materials_anisotropy"] = {
                "anisotropyStrength": float(e["anisotropy"]),
                "anisotropyRotation": float(e.get("anisotropyRotation", 0.0))}
        mode = e.get("alphaMode", "OPAQUE")
        if mode != "OPAQUE":
            mat["alphaMode"] = mode
            if mode == "MASK":
                mat["alphaCutoff"] = float(e.get("alphaCutoff", 0.5))
        if e.get("notes"):
            mat["extras"]["notes"] = e["notes"]
        return mat

    materials, matmap = [], {}

    # ---- 4. skins ---------------------------------------------------------
    def referenced_joints(sk):
        out = set()
        for sub in sk.subs:
            for js in sub.joints:
                for j in set(js):
                    if j:
                        out.add(sk.name(j))
        return out

    def skin_joint_names(index, sk):
        refs = referenced_joints(sk)
        names = []
        for j in sk.real_ids():
            n = sk.name(j)
            if n == root_joint:
                continue
            if role and role.get(n) == "helper:normalmap":
                continue
            if not role and helper_role(n) == "helper:normalmap" and n not in refs:
                continue
            names.append(n)
        names = [root_joint] + names
        return sorted(names, key=lambda n: node[n])

    skin_names = [skin_joint_names(i, sk) for i, sk in enumerate(skins_src)]
    # external attachments are skinned to their target joint only
    for pi in attach_indices:
        plan = external_plans.get(pi)
        if plan:
            skin_names[pi] = sorted({root_joint, plan["target"]},
                                    key=lambda n: node[n])
    skins = []
    for label_name, names in zip([n for n in roles], skin_names):
        acc = Bld.accessor(np.array([IBM[n].T.reshape(-1) for n in names],
                                    dtype=np.float32), 5126, "MAT4", None)
        skins.append({"name": label_name,
                      "joints": [node[n] for n in names],
                      "inverseBindMatrices": acc,
                      "skeleton": node[root_joint]})
    skin_index = {i: i for i in range(len(skins))}
    skin_pos = [{n: i for i, n in enumerate(names)} for names in skin_names]

    # ---- 5. primitives ----------------------------------------------------
    meshes, nodes_out, stats = [], [], {"prims": 0, "verts": 0, "tris": 0,
                                        "max_influences": 0}
    lo = np.array([1e30] * 3)
    hi = np.array([-1e30] * 3)

    def emit_mesh(sk, label, pi):
        nonlocal lo, hi
        prims = []
        for s in sk.subs:
            name, mat = s.name.lower(), s.material.lower()
            if covered and pi == 0:
                if body_slots.get((name, mat)) in covered:
                    continue
            if (char_mode and not a.attachments and pi not in attach_indices
                    and material_resolver.is_attachment_material(s.material, cid)):
                continue
            if any(x in mat for x in ex_mat) or any(x in name for x in ex_sub):
                continue
            if keep is not None and pi == 0 and name not in keep:
                if not (a.include_damage and "damage" in name):
                    continue
            if not s.verts:
                continue
            P = np.asarray([v[:3] for v in s.verts], dtype=np.float64)
            T = np.asarray(list(s.triangles()), dtype=np.int64)
            if len(T) == 0:
                continue
            T = T[:, [0, 2, 1]]
            nrm = np.asarray(s.normals, dtype=np.float64)
            ln = np.linalg.norm(nrm, axis=1, keepdims=True)
            bad = ln[:, 0] < 1e-6
            nrm = nrm / np.maximum(ln, 1e-6)
            nrm[bad] = (0.0, 0.0, 1.0)
            plan = external_plans.get(pi) or weapon_plans.get(pi, {}).get(name)
            if plan and plan.get("T") is not None:
                M = plan["T"]
                P = P @ M[:3, :3].T + M[:3, 3]
                nrm = nrm @ M[:3, :3].T
            pos = (P @ C4[:3, :3].T / ec.SCALE).astype(np.float32)
            uv = np.asarray([v[3:5] for v in s.verts], dtype=np.float32)
            nrm = (nrm @ C4[:3, :3].T).astype(np.float32)
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)

            pos_map = skin_pos[pi]
            JI = np.zeros((len(P), 4), dtype=np.uint8)
            WT = np.zeros((len(P), 4), dtype=np.uint16)
            if plan and plan.get("target"):
                if plan["target"] not in pos_map:
                    raise SystemExit("%s: attach target %s is not in the skin"
                                     % (s.name, plan["target"]))
                JI[:, 0] = pos_map[plan["target"]]
                WT[:, 0] = 65535
            else:
                for i, (js, b) in enumerate(zip(s.joints, s.skin_raw)):
                    ws = decode(js, b, a.weights)
                    stats["max_influences"] = max(stats["max_influences"], len(ws))
                    idx = []
                    for jid, _w in ws[:4]:
                        jn = root_joint if not jid else sk.name(jid)
                        if jn.startswith("?id") or jn.startswith("?slot"):
                            jn = root_joint
                        if jn not in pos_map:
                            raise SystemExit("%s: joint %s is not in skin %s"
                                             % (s.name, jn, label))
                        idx.append(pos_map[jn])
                    q = quantize(ws[:4])
                    JI[i, :len(idx)] = idx
                    WT[i] = q
            attrs = {"POSITION": Bld.accessor(pos, 5126, "VEC3", 34962, True),
                     "NORMAL": Bld.accessor(nrm, 5126, "VEC3", 34962),
                     "TEXCOORD_0": Bld.accessor(uv, 5126, "VEC2", 34962),
                     "JOINTS_0": Bld.accessor(JI, 5121, "VEC4", 34962),
                     "WEIGHTS_0": None}
            wacc = Bld.add(WT.tobytes(), 34962)
            Bld.accs.append({"bufferView": wacc, "componentType": 5123,
                             "normalized": True, "count": int(WT.shape[0]),
                             "type": "VEC4"})
            attrs["WEIGHTS_0"] = len(Bld.accs) - 1
            if len(P) <= 65535:
                idx_arr = T.reshape(-1).astype(np.uint16)
                ct = 5123
            else:
                idx_arr = T.reshape(-1).astype(np.uint32)
                ct = 5125
            bv = Bld.add(idx_arr, 34963)
            Bld.accs.append({"bufferView": bv, "componentType": ct,
                             "count": int(idx_arr.shape[0]), "type": "SCALAR"})
            if mat not in matmap:
                matmap[mat] = len(materials)
                materials.append(make_material(s.material))
            prims.append({"attributes": attrs, "indices": len(Bld.accs) - 1,
                          "mode": 4, "material": matmap[mat]})
            stats["prims"] += 1
            stats["verts"] += len(P)
            stats["tris"] += len(T)
            lo = np.minimum(lo, P.min(axis=0))
            hi = np.maximum(hi, P.max(axis=0))
        return prims

    for pi, sk in enumerate(skins_src):
        prims = emit_mesh(sk, roles[pi], pi)
        if prims:
            meshes.append({"name": os.path.basename(paths[pi]), "primitives": prims})
            nodes_out.append({"name": mesh_name(roles[pi], os.path.basename(paths[pi])),
                              "mesh": len(meshes) - 1, "skin": skin_index[pi],
                              "matrix": [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                                         0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]})

    # ---- 6. joint nodes ---------------------------------------------------
    used_skins = sorted({nd["skin"] for nd in nodes_out})
    if used_skins != list(range(len(skins))):
        remap = {old: new for new, old in enumerate(used_skins)}
        skins = [skins[i] for i in used_skins]
        skin_names = [skin_names[i] for i in used_skins]
        for nd in nodes_out:
            nd["skin"] = remap[nd["skin"]]
    gltf_nodes = []
    for n in order:
        nd = {"name": n}
        nd["matrix"] = [float(x) for x in local[n].T.reshape(-1)]
        if parents[n] is not None:
            nd.setdefault("children", [])
        r = (role or {}).get(n) or helper_role(n)
        if r and r.startswith("helper"):
            nd["extras"] = {"tew_role": r,
                            "skin_joint": any(n in names for names in skin_names)}
        gltf_nodes.append(nd)
    for n in order:
        p = parents[n]
        if p is not None:
            gltf_nodes[node[p]].setdefault("children", []).append(node[n])

    root_index = len(gltf_nodes) + len(nodes_out)
    for s in skins:
        s["skeleton"] = root_index
    root = {"name": root_name,
            "children": [node[root_joint]] + [len(order) + i for i in range(len(nodes_out))],
            "matrix": [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                       0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]}
    all_nodes = gltf_nodes + nodes_out + [root]

    gltf = {
        "asset": {"version": "2.0", "generator": "export_character_rigged.py"},
        "scene": 0,
        "scenes": [{"name": "TEW character (rigged)", "nodes": [root_index]}],
        "nodes": all_nodes,
        "meshes": meshes,
        "materials": materials,
        "skins": skins,
        "accessors": Bld.accs,
        "bufferViews": Bld.views,
        "buffers": [{"byteLength": len(Bld.bin)}],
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
    binb = bytes(Bld.bin) + b"\0" * (-len(Bld.bin) % 4)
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
    print("skeleton: %s (%d nodes), %d mesh%s, %d skin%s, %d shared-bind conflicts"
          % (label, len(order), len(meshes), "" if len(meshes) == 1 else "",
             len(skins), "" if len(skins) == 1 else "",
             len(bind_conflicts)))
    if conflicts:
        for c in conflicts[:8]:
            print("  parent conflict %-24s master %-18s %s %s"
                  % (c["joint"], c["master"], c["tree"], c["other"]))
    if covered:
        print("assembly parts replace base slot(s): %s"
              % ", ".join(str(s) for s in sorted(covered)))
    print("joints: %d nodes, %d skin joints (%s)" %
          (len(order), sum(len(s) for s in skin_names),
           ", ".join("%s %d" % (sk.get("name", "?"), len(n))
                     for sk, n in zip(skins, skin_names))))
    print("armature root: %s (node %d) -> %s" % (root_name, root_index,
                                                  root_joint))
    print("primitives: %d, vertices: %d, triangles: %d, materials: %d"
          % (stats["prims"], stats["verts"], stats["tris"], len(materials)))
    print("max influences per vertex: %d" % stats["max_influences"])
    if images:
        print("textures: %d images, %.2f MB, mode %s"
              % (len(images), tex_bytes / 1e6, a.texture_mode))
    print("bind size: %.3f x %.3f x %.3f map units" % tuple(size / ec.SCALE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
