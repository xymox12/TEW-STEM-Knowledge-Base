#!/usr/bin/env python3
"""validate_character_glb.py -- structural and texture checks for an exported character .glb.

The map pipeline's `validate_glb.py` checks accessors/buffer views.  This adds the
character-specific parts: every material texture index resolves, every image
payload is a real PNG/JPEG, embedded buffer views are inside the BIN chunk, and
the cut-out/glass materials carry the expected alpha settings.

Usage:
    python validate_character_glb.py out/sebastian.glb
    python validate_character_glb.py out/sebastian.glb --allow-untextured
"""
import argparse
import json
import os
import struct
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

COMP = {5120: ("i1", 1), 5121: ("u1", 1), 5122: ("i2", 2), 5123: ("u2", 2),
        5125: ("u4", 4), 5126: ("f4", 4)}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

# Same legacy set as prepare_export_textures.py: those ids keep the cornea as
# a flat glass shell without a base-colour texture.
LEGACY_IDS = {"pl0000", "pl0010", "pl0020"}


def read_accessor(j, b, idx):
    acc = j["accessors"][idx]
    bv = j["bufferViews"][acc["bufferView"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    dtype, size = COMP[acc["componentType"]]
    n = acc["count"]
    ncomp = NCOMP[acc["type"]]
    return np.frombuffer(b, dtype=np.dtype("<" + dtype), count=n * ncomp,
                         offset=start).reshape(n, ncomp)


def node_globals(j):
    """{node index: 4x4 global matrix} for the whole scene graph."""
    out = {}

    def walk(i, parent):
        nd = j["nodes"][i]
        if "matrix" in nd:
            m = np.array(nd["matrix"], dtype=np.float64).reshape(4, 4).T
        else:
            m = np.eye(4)
            if "translation" in nd:
                m[:3, 3] = nd["translation"]
            if "rotation" in nd:
                x, y, z, w = nd["rotation"]
                m[:3, :3] = np.array([
                    [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            if "scale" in nd:
                m[:3, :3] = m[:3, :3] @ np.diag(nd["scale"])
        out[i] = parent @ m
        for c in nd.get("children", []):
            walk(c, out[i])

    for scene in j.get("scenes", []):
        for r in scene.get("nodes", []):
            walk(r, np.eye(4))
    return out


def skin_checks(j, b, errors, warnings, unrigged=None):
    """Skin structure, weights and the bind pose."""
    if not j.get("skins"):
        return
    G = node_globals(j)
    print("\nskins:")
    print("%-6s %6s %6s %8s %12s" % ("name", "joints", "ibms", "prims", "bind-pose max err"))
    prims_by_skin = {}
    for mi, m in enumerate(j.get("meshes", [])):
        for p in m["primitives"]:
            if "skin" in p or True:
                pass
    for n, nd in enumerate(j["nodes"]):
        if "skin" in nd and "mesh" in nd:
            prims_by_skin.setdefault(nd["skin"], []).append((nd["mesh"], nd))
    for si, sk in enumerate(j["skins"]):
        joints = sk.get("joints", [])
        ibm_acc = sk.get("inverseBindMatrices")
        if ibm_acc is None:
            errors.append("skin %d has no inverseBindMatrices" % si)
            continue
        ibms = read_accessor(j, b, ibm_acc)
        if ibms.shape[0] != len(joints):
            errors.append("skin %d: %d IBMs for %d joints"
                          % (si, ibms.shape[0], len(joints)))
        if j["accessors"][ibm_acc]["type"] != "MAT4":
            errors.append("skin %d: inverseBindMatrices is not MAT4" % si)
        # bind pose: pose_global * IBM must be identity
        err = 0.0
        I = np.eye(4)
        for k, ni in enumerate(joints):
            m = ibms[k].reshape(4, 4).T
            err = max(err, float(np.abs(G.get(ni, I) @ m - I).max()))
        # primitives
        nprims = 0
        for mesh_i, nd in prims_by_skin.get(si, []):
            for p in j["meshes"][mesh_i]["primitives"]:
                nprims += 1
                at = p["attributes"]
                for need in ("POSITION", "NORMAL", "JOINTS_0", "WEIGHTS_0"):
                    if need not in at:
                        errors.append("skin %d primitive missing %s" % (si, need))
                if "JOINTS_0" in at:
                    jj = read_accessor(j, b, at["JOINTS_0"])
                    if jj.max() >= len(joints):
                        errors.append("skin %d: JOINTS_0 index %d >= %d joints"
                                      % (si, int(jj.max()), len(joints)))
                if "WEIGHTS_0" in at:
                    wt = read_accessor(j, b, at["WEIGHTS_0"]).astype(np.int64)
                    s = wt.sum(axis=1)
                    acc = j["accessors"][at["WEIGHTS_0"]]
                    scale = 65535.0 if acc["componentType"] == 5123 else 255.0
                    if acc["componentType"] not in (5121, 5123):
                        errors.append("skin %d: WEIGHTS_0 is componentType %d "
                                      "(expected unsigned byte/short)"
                                      % (si, acc["componentType"]))
                    bad = np.abs(s - scale) > 1.0
                    if bad.any():
                        errors.append("skin %d: %d vertices whose weights do not "
                                      "sum to %d (max deviation %.1f)"
                                      % (si, int(bad.sum()), scale,
                                         float(np.abs(s - scale).max())))
                    if not acc.get("normalized", False):
                        warnings.append("skin %d: WEIGHTS_0 is not marked normalized" % si)
                # skinned bind-pose check for every primitive
                pos = read_accessor(j, b, at["POSITION"]).astype(np.float64)
                jj = read_accessor(j, b, at["JOINTS_0"]).astype(np.int64)
                wt = read_accessor(j, b, at["WEIGHTS_0"]).astype(np.float64)
                wt /= 65535.0 if j["accessors"][at["WEIGHTS_0"]]["componentType"] == 5123 else 255.0
                S = np.zeros((len(joints), 4, 4))
                for k, ni in enumerate(joints):
                    m = ibms[k].reshape(4, 4).T
                    S[k] = G.get(ni, I) @ m
                ph = np.concatenate([pos, np.ones((len(pos), 1))], axis=1)
                out = np.zeros((len(pos), 4))
                for c in range(4):
                    out += wt[:, c:c + 1] * np.einsum("nij,nj->ni", S[jj[:, c]], ph)
                err = max(err, float(np.abs(out[:, :3] - pos).max()))
        print("%-6s %6d %6d %8d %12.2e"
              % (sk.get("name", str(si)), len(joints), ibms.shape[0], nprims, err))
        if err > 1e-4:
            errors.append("skin %s: bind pose error %.2e > 1e-4"
                          % (sk.get("name", si), err))
        if not nprims:
            warnings.append("skin %s has no primitives" % sk.get("name", si))
    # the *_normalmap helpers must stay out of every skin (no weights, not
    # part of the armature); the attach/event helpers are real skin joints
    in_skin = set()
    for sk in j["skins"]:
        in_skin.update(sk.get("joints", []))
    helpers = [i for i, nd in enumerate(j["nodes"])
               if nd.get("extras", {}).get("tew_role") == "helper:normalmap"]
    leaked = [j["nodes"][i].get("name") for i in helpers if i in in_skin]
    print("normalmap helper joints: %d, in a skin: %d%s"
          % (len(helpers), len(leaked),
             "" if not leaked else " (LEAKED: %s)" % leaked[:6]))
    if leaked:
        errors.append("%d normalmap helpers are skin joints: %s"
                      % (len(leaked), leaked[:6]))


def compare_unrigged(j, b, ref_path, errors):
    """Rigged bind pose vs the unrigged .glb, both in glTF (Y-up) space."""
    if not os.path.isfile(ref_path):
        return
    rj, rb = load(ref_path)
    if len(rj.get("meshes", [])) != len(j.get("meshes", [])):
        errors.append("unrigged comparison: %d vs %d meshes"
                      % (len(rj.get("meshes", [])), len(j.get("meshes", []))))
        return
    G = node_globals(rj)
    worst = 0.0
    nvert = 0
    for mi, m in enumerate(j["meshes"]):
        rm = rj["meshes"][mi]
        if len(m["primitives"]) != len(rm["primitives"]):
            errors.append("unrigged comparison: mesh %d has %d vs %d primitives"
                          % (mi, len(m["primitives"]), len(rm["primitives"])))
            return
        # the unrigged mesh node carries the Y-up matrix
        rnode = next(n for n in rj["nodes"] if n.get("mesh") == mi)
        M = G[next(i for i, n in enumerate(rj["nodes"]) if n is rnode)]
        for pi, (p, rp) in enumerate(zip(m["primitives"], rm["primitives"])):
            a = read_accessor(j, b, p["attributes"]["POSITION"]).astype(np.float64)
            c = read_accessor(rj, rb, rp["attributes"]["POSITION"]).astype(np.float64)
            if a.shape != c.shape:
                errors.append("unrigged comparison: mesh %d prim %d has %d vs %d verts"
                              % (mi, pi, a.shape[0], c.shape[0]))
                return
            ch = np.concatenate([c, np.ones((len(c), 1))], axis=1) @ M.T
            worst = max(worst, float(np.abs(ch[:, :3] - a).max()))
            nvert += len(a)
    print("\nrigged vs unrigged bind pose: %d vertices, max deviation %.2e"
          % (nvert, worst))
    if worst > 1e-4:
        errors.append("bind pose differs from the unrigged model by %.2e > 1e-4"
                      % worst)


def load(path):
    data = open(path, "rb").read()
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and version == 2, "not a glTF 2.0 binary"
    off = 12
    j = b = None
    while off < total:
        n, typ = struct.unpack_from("<I4s", data, off)
        chunk = data[off + 8:off + 8 + n]
        if typ == b"JSON":
            j = json.loads(chunk.decode("utf-8"))
        elif typ == b"BIN\0":
            b = chunk
        off += 8 + n
    assert j is not None, "missing JSON chunk"
    return j, b or b""


def expected_textured(table, glb_names, character=None, include_damage=False):
    """Materials that material_table.json says should carry a base-colour map.

    Only materials actually present in the glb are considered: the table also
    lists assemblies and other ids' materials that this glb does not use.  A
    placeholder, the unused eye-screen card and (for the legacy ids) the cornea
    are intentionally untextured; everything else with a decodable source is
    expected to have a base-colour texture.
    """
    legacy = (not character) or (character.lower() in LEGACY_IDS)
    out = []
    for name, rec in table.items():
        if name not in glb_names:
            continue
        if rec.get("storage") == "missing":
            continue
        if (rec.get("placeholder") or {}).get("is_placeholder"):
            continue
        key = name.split("/")[-1].lower()
        if key == "pl0010_eye_screen_ng":
            continue
        if "damage" in key and not include_damage:
            continue
        if legacy and "cornea" in key:
            continue
        out.append(name)
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb")
    ap.add_argument("--allow-untextured", action="store_true")
    ap.add_argument("--unrigged", default=None,
                    help="compare the bind pose against this unrigged .glb")
    ap.add_argument("--material-table", default=None,
                    help="material_table.json to check the textured-material count "
                         "against (CHR-O30; omitted by the standalone command)")
    ap.add_argument("--character", default=None,
                    help="character id, for the legacy cornea rule")
    ap.add_argument("--include-damage", action="store_true",
                    help="also expect damage-shell materials to be textured")
    a = ap.parse_args(argv)
    path = a.glb if os.path.isabs(a.glb) else str(config.WORK / a.glb)
    j, b = load(path)
    errors, warnings = [], []

    if j.get("buffers", [{}])[0].get("byteLength", 0) > len(b):
        errors.append("buffer byteLength %d > BIN chunk %d"
                      % (j["buffers"][0]["byteLength"], len(b)))

    images = j.get("images", [])
    textures = j.get("textures", [])
    for i, im in enumerate(images):
        if "bufferView" in im:
            bv = j["bufferViews"][im["bufferView"]]
            start = bv.get("byteOffset", 0)
            end = start + bv["byteLength"]
            if end > len(b):
                errors.append("image %d bufferView out of range" % i)
                continue
            blob = b[start:end]
            if blob[:8] != b"\x89PNG\r\n\x1a\n" and blob[:2] != b"\xff\xd8":
                errors.append("image %d is not PNG/JPEG" % i)
        elif "uri" in im:
            uri = im["uri"].replace("/", os.sep)
            p = os.path.join(os.path.dirname(os.path.abspath(path)), uri)
            if not os.path.isfile(p):
                errors.append("image %d uri missing: %s" % (i, im["uri"]))
        else:
            errors.append("image %d has neither bufferView nor uri" % i)

    for i, t in enumerate(textures):
        src = t.get("source")
        if src is not None and not (0 <= src < len(images)):
            errors.append("texture %d source %s out of range" % (i, src))

    def tex_ok(ref, where):
        if not isinstance(ref, dict) or "index" not in ref:
            errors.append("%s: bad texture reference" % where)
            return
        if not (0 <= ref["index"] < len(textures)):
            errors.append("%s: texture index %s out of range" % (where, ref["index"]))

    print("%-34s %-6s %-5s %-9s %s" % ("material", "alpha", "cut", "textures", "maps"))
    for mi, m in enumerate(j.get("materials", [])):
        pbr = m.get("pbrMetallicRoughness", {})
        maps = []
        for key, label in (("baseColorTexture", "base"),):
            if key in pbr:
                tex_ok(pbr[key], "%s.%s" % (mi, key)); maps.append(label)
        if "normalTexture" in m:
            tex_ok(m["normalTexture"], "%s.normal" % mi); maps.append("normal")
        if "metallicRoughnessTexture" in pbr:
            tex_ok(pbr["metallicRoughnessTexture"], "%s.mr" % mi); maps.append("rough")
        ext = m.get("extensions", {})
        if "KHR_materials_specular" in ext:
            st = ext["KHR_materials_specular"].get("specularTexture")
            if st:
                tex_ok(st, "%s.specular" % mi)
            maps.append("spec")
        if "KHR_materials_anisotropy" in ext:
            maps.append("aniso")
        mode = m.get("alphaMode", "OPAQUE")
        cut = m.get("alphaCutoff", "")
        print("%-34s %-6s %-5s %-9d %s"
              % (m.get("name", "?").split("/")[-1], mode, cut, len(maps), "+".join(maps)))
        if not maps and mode != "OPAQUE" and "cornea" not in m.get("name", "").lower():
            warnings.append("%s: transparent but no texture" % m.get("name"))

    # CHR-O30: a full export can lose every VT material's base-colour map while
    # still passing the structural checks.  Compare with material_table.json.
    if a.material_table and images:
        table_path = a.material_table if os.path.isabs(a.material_table) \
            else str(config.WORK / a.material_table)
        if os.path.isfile(table_path):
            with open(table_path, encoding="utf-8") as fh:
                table = json.load(fh)
            glb_names = {m.get("name") for m in j.get("materials", [])}
            textured = {m.get("name") for m in j.get("materials", [])
                        if "baseColorTexture" in m.get("pbrMetallicRoughness", {})}
            expected = expected_textured(table, glb_names, a.character,
                                         a.include_damage)
            missing = [n for n in expected if n not in textured]
            print("textured materials: %d/%d expected" %
                  (len(expected) - len(missing), len(expected)))
            if missing:
                print("materials missing their texture:")
                for n in missing:
                    print("  MISSING:", n)
                errors.append("%d of %d expected textured materials have no "
                              "baseColorTexture: %s"
                              % (len(missing), len(expected),
                                 ", ".join(n.split("/")[-1] for n in missing[:8])))

    if not images and not a.allow_untextured:
        errors.append("no images (use --allow-untextured for the stage-3 files)")
    if images and len(textures) != len(images):
        warnings.append("%d images but %d textures" % (len(images), len(textures)))

    skin_checks(j, b, errors, warnings)
    if a.unrigged:
        ref = a.unrigged
        if not os.path.isabs(ref):
            ref = str(config.WORK / ref)
        compare_unrigged(j, b, ref, errors)

    print("\n%s: %d materials, %d images, %d textures, %d accessors, %.2f MB"
          % (os.path.basename(path), len(j.get("materials", [])), len(images),
             len(textures), len(j.get("accessors", [])), os.path.getsize(path) / 1e6))
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
