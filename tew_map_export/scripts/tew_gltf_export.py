#!/usr/bin/env python3
"""tew_gltf_export.py -- export The Evil Within level placements + LMB meshes to a single .glb.

Runtime deps: stdlib + numpy; lmb_parse.py must sit next to this script.

World math (matches the OBJ exporter):  w_zup = (M @ v_render + origin_render) / 128
glTF (Y-up):  (x, y, z)_zup -> (x, z, -y).  Mesh data holds v_render/128 (Z-up local);
the node matrix is  Yup @ [M | origin/128]  (column-major in the file), so meshes are shared.

Normals: bytes 20..22 of each 32-byte LMB vertex, n = (b-128)/127, normalized (verified, see report).
Textures (--textures DIR, repeatable; --texture-mode uri|embed): materials whose safe name
(material path with "/" -> "__") has <safe>_d.png / _n.png / _s.png get baseColorTexture (factor 1,1,1,1) /
normalTexture / extras["specularTexture"] (+ optional KHR_materials_specular with --spec-ext, which writes an
RGBA copy of the L8 map with A=specular, because that extension reads the A channel).  One REPEAT sampler,
linear mag, linear-mipmap-linear min.  Images/textures are shared between materials using the same file.
No TANGENT attribute is written (viewers derive MikkTSpace tangents from UVs when it is absent).

UV convention (verified numerically on fileroom_body_ng.lwo, reproduce with uvcheck.py / nmcheck.py):
  TEXCOORD_0 = raw LMB (u,v) with NO flip is correct for glTF (v=0 is the top row of the PNG).
  Evidence: hg_plaster_colored_02_ng wall vertices (1696 wall triangles / all 7632 verts): sampling the diffuse
  PNG at row=v*H gives corr(blueness B-R, height z) = -0.63 (all verts) / -0.57 (wall-only) = blue band at LOW z
  (correct); row=(1-v)*H gives +0.44 / +0.29 (blue at the top, wrong).  dv/dz fit slope is -0.74, i.e. v grows
  downward.  Also dPu x dPv . n < 0 for 100% of floor triangles (u right, v down seen from the front => no
  mirroring).  So --uv-flip-v (v' = 1-v) defaults to OFF; it exists for viewers/pipelines wanting a v-up flip.
Normal map green channel: the source page slot is DirectX (Y down).  `vt_extract.py`
  inverts G (bug #7, `--normal-dx` keeps the source), so the `_n.png` on disk is
  OpenGL/glTF (Y up).  This script writes the PNG unchanged and does not flip it.
  Viewers apply the standard glTF handling: three.js's GLTFLoader sets
  `normalScale.y = -1` when a mesh has no TANGENT attribute (its derivative
  tangent frame), which is correct for these maps; flipping the green channel
  again would double-invert them.  (Older notes claimed the extracted PNG was
  DirectX -- that was wrong: the extractor had already converted it.)

Winding: strip meshes use the parser's triangles() as-is; "list" meshes are reversed (a,c,b) because
their stored normals oppose the CCW geometric normal for 100% of sampled triangles.
"""
import argparse, io, json, os, struct, sys, time, urllib.parse
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lmb_parse
import tew_lights

SCALE = 128.0
YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float64)

INSTANCING = "EXT_mesh_gpu_instancing"


def quat_from_matrix(R):
    """3x3 rotation -> (x, y, z, w).  Robust for 180-degree rotations."""
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2.0
        q = ((R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s,
             (R[1, 0] - R[0, 1]) / s, 0.25 * s)
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
        q = (0.25 * s, (R[0, 1] + R[1, 0]) / s,
             (R[0, 2] + R[2, 0]) / s, (R[2, 1] - R[1, 2]) / s)
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
        q = ((R[0, 1] + R[1, 0]) / s, 0.25 * s,
             (R[1, 2] + R[2, 1]) / s, (R[0, 2] - R[2, 0]) / s)
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
        q = ((R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s,
             0.25 * s, (R[1, 0] - R[0, 1]) / s)
    q = np.array(q, dtype=np.float64)
    return q / np.linalg.norm(q)


def read_normals(path, subs):
    """Re-walk the file and return per-submesh (vcount,3) float32 raw normals (unnormalised b-128)/127."""
    d = open(path, "rb").read()
    pos = 12
    out = []
    for s in subs:
        ml = struct.unpack_from("<I", d, pos)[0]
        pos += 4 + ml + 16 + lmb_parse.META_SIZE
        nv = len(s.verts)
        raw = np.frombuffer(d, dtype=np.uint8, count=nv * 32, offset=pos).reshape(nv, 32)
        out.append((raw[:, 20:23].astype(np.float32) - 128.0) / 127.0)
        pos += nv * 32 + 2 * len(s.indices) + lmb_parse.FOOTER_SIZE
    return out


def skip_material(name):
    n = name.lower()
    # heathaze: screen-space distortion cards (invisible in game; render as opaque panels,
    # e.g. over the fileroom window)
    # untextured decal overlays (water leaks, paint splatter, blood pool): blended over the wall/floor in game, but
    # their decls give no readable texture, so they rendered as opaque grey/red sheets hiding the real surface
    decal = n.startswith("materials/leaking/") or n.startswith("materials/splatter/") or "bloodshader" in n
    return n.startswith("textures/common/") or "clip" in n or "occluder" in n or "heathaze" in n or decal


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


def build_mesh(path, B, matidx, stats, flip_v=False):
    """Returns glTF mesh dict or None. matidx(name)->material index."""
    with open(path, "rb") as fh:
        magic = fh.read(4)
    if magic == b"\x1a6MM":
        # animated prop (.md6mesh): bind pose, model space, triangle lists,
        # same 32-byte vertex/normal encoding and winding as LMB list meshes
        try:
            import md6mesh_parse
            _, subs = md6mesh_parse.parse(path)
        except Exception:
            stats["bad_lmb"] += 1
            return None
        norms = [np.asarray(sm.normals, dtype=np.float64) if sm.normals else None for sm in subs]
        mats = [sm.material for sm in subs]
        stats["md6_meshes"] = stats.get("md6_meshes", 0) + 1
    else:
        try:
            _, subs, _, _ = lmb_parse.parse(path)
        except (ValueError, struct.error, OSError):
            stats["bad_lmb"] += 1
            return None
        try:
            norms = read_normals(path, subs)
        except Exception:
            norms = [None] * len(subs)
        mats = [sm.name for sm in subs]
    prims = []
    for s, nraw, mname in zip(subs, norms, mats):
        if skip_material(mname) or not s.verts:
            continue
        P = np.asarray(s.verts, dtype=np.float64)
        if not np.isfinite(P).all():
            stats["nonfinite_sub"] += 1
            continue
        tris = np.asarray(list(s.triangles()), dtype=np.int64).reshape(-1, 3)
        if len(tris) == 0:
            continue
        if s.topology == "list":
            tris = tris[:, [0, 2, 1]]
        pos = (P[:, :3] / SCALE).astype(np.float32)
        uv = P[:, 3:5].astype(np.float32)
        if flip_v:
            uv[:, 1] = 1.0 - uv[:, 1]
        attrs = {"POSITION": B.accessor(pos, 5126, "VEC3", 34962, True)}
        if nraw is not None and len(nraw) == len(P):
            n = nraw.astype(np.float64)
            ln = np.linalg.norm(n, axis=1, keepdims=True)
            bad = ln[:, 0] < 1e-6
            n = n / np.maximum(ln, 1e-6)
            n[bad] = (0, 0, 1)
            attrs["NORMAL"] = B.accessor(n.astype(np.float32), 5126, "VEC3", 34962)
        attrs["TEXCOORD_0"] = B.accessor(uv, 5126, "VEC2", 34962)
        # Static bind pose only: no skin, no JOINTS_0/WEIGHTS_0.  A skinned md6
        # is written from its bind-pose vertices so it can be instanced safely.
        for k in ("JOINTS_0", "WEIGHTS_0"):
            if k in attrs:
                attrs.pop(k)
                stats["unskinned"] = stats.get("unskinned", 0) + 1
        if len(P) <= 65535:
            idx = tris.reshape(-1).astype(np.uint16); ct = 5123
        else:
            idx = tris.reshape(-1).astype(np.uint32); ct = 5125
        bv = B.add(idx, 34963)
        B.accs.append({"bufferView": bv, "componentType": ct, "count": int(idx.shape[0]), "type": "SCALAR"})
        prims.append({"attributes": attrs, "indices": len(B.accs) - 1, "mode": 4, "material": matidx(mname)})
        stats["prims"] += 1
        stats["verts"] += len(P)
        stats["tris"] += len(tris)
    if not prims:
        return None
    return {"name": os.path.basename(path), "primitives": prims}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--placements", required=True)
    ap.add_argument("--lmb-dir", required=True)
    ap.add_argument("--materials")
    ap.add_argument("--out", required=True)
    ap.add_argument("--layer", action="append", default=[])
    ap.add_argument("--no-layer", action="store_true")
    ap.add_argument("--exclude-model", default="")
    ap.add_argument("--only-model", default="")
    ap.add_argument("--center")
    ap.add_argument("--radius", type=float)
    ap.add_argument("--xy", action="store_true", help="radius test ignores Z (default: 3D distance)")
    ap.add_argument("--textures", action="append", default=[], help="dir with <safe>_d/_n/_s.png (repeatable, first match wins)")
    ap.add_argument("--texture-mode", choices=["uri", "embed"], default="uri")
    ap.add_argument("--spec-ext", action="store_true", help="also emit KHR_materials_specular (RGBA copy of _s.png with A=spec)")
    ap.add_argument("--axis-mode", choices=("cols", "rows"), default=None,
                    help="how the saved 3x3 axis is applied: cols = M@v, rows = M.T@v (id Tech vec*mat). "
                         "Default: placements.json axis_mode, else rows (verified 2026-11-11: cabinets/lockers face the room only with rows)")
    ap.add_argument("--opaque-glass", action="store_true",
                    help="do not make materials named *glass* alpha-blended")
    ap.add_argument("--uv-flip-v", action="store_true", help="write v' = 1 - v (default off: raw v is correct for glTF, verified)")
    ap.add_argument("--split-by-layer", action="store_true")
    ap.add_argument("--no-instancing", action="store_true",
                    help="write placements flagged 'instanced' as ordinary nodes instead of "
                         "EXT_mesh_gpu_instancing (for viewers/importers without the extension)")
    ap.add_argument("--emission", help="emission.json from emissive_tex.py: add emissiveTexture/factor")
    ap.add_argument("--lights", help="lights.json: also add the selected lights (KHR_lights_punctual), same filters; see tew_lights.py")
    ap.add_argument("--light-scale", type=float, default=None, help="intensity = max(rgb)*S (default tew_lights.DEFAULT_LIGHT_SCALE)")
    ap.add_argument("--range-scale", type=float, default=1.0, help="light range = max(radius)/128 * R")
    ap.add_argument("--light-center-offset", dest="light_center_offset",
                    action="store_true", default=True, help=argparse.SUPPRESS)
    ap.add_argument("--no-light-center", dest="light_center_offset",
                    action="store_false",
                    help="place lights at the entity origin instead of the lightCenter")
    ap.add_argument("--spot-inner-frac", type=float, default=0.6)
    a = ap.parse_args(argv)
    t0 = time.time()

    pj = json.load(open(a.placements))
    scale = float(pj.get("scale_render_to_local", 128))
    if scale != SCALE:
        print("warning: scale_render_to_local=%s (exporter assumes 128)" % scale, file=sys.stderr)
    axis_rows = (a.axis_mode or pj.get("axis_mode", "rows")) == "rows"
    mats = {}
    if a.materials and os.path.exists(a.materials):
        mats = {k.lower(): v for k, v in json.load(open(a.materials)).get("materials", {}).items()}
    elif a.materials:
        print("warning: materials file not found; using default colours", file=sys.stderr)
    emissions = {}
    if a.emission and os.path.exists(a.emission):
        emissions = {k.lower(): v for k, v in
                     json.load(open(a.emission)).get("materials", {}).items()}
    elif a.emission:
        print("warning: emission file not found: %s" % a.emission, file=sys.stderr)

    excl = [s.strip().lower() for s in a.exclude_model.split(",") if s.strip()]
    only = [s.strip().lower() for s in a.only_model.split(",") if s.strip()]
    layers_f = [s.lower() for s in a.layer]
    center = np.array([float(x) for x in a.center.split(",")]) if a.center else None
    if center is not None and a.radius is None:
        ap.error("--center needs --radius")

    sel = []
    for p in pj["placements"]:
        ly = p.get("layers") or []
        if layers_f or a.no_layer:
            ok = (a.no_layer and not ly) or any(f in l.lower() for f in layers_f for l in ly)
            if not ok:
                continue
        key = (p.get("model", "") + "|" + p.get("lmb", "")).lower()
        if only and not any(o in key for o in only):
            continue
        if excl and any(e in key for e in excl):
            continue
        if center is not None:
            o = np.array(p["origin_render"], dtype=np.float64) / SCALE
            dv = o - center
            if a.xy:
                dv = dv[:2]
            if np.linalg.norm(dv) > a.radius:
                continue
        sel.append(p)

    inst = [p for p in sel if p.get("instanced")]
    sel = [p for p in sel if not p.get("instanced")]
    if a.no_instancing:
        sel = sel + inst          # ordinary matrix nodes, same transform
        inst = []

    B = Builder()
    stats = {"prims": 0, "verts": 0, "tris": 0, "bad_lmb": 0, "nonfinite_sub": 0}
    materials, matmap = [], {}

    # Transform diagnostics.  The node matrix is written as YUP @ [M | origin], so
    # a non-unit axis (authored scale) is preserved exactly.  A 3x3 with
    # non-orthogonal rows is a shear: it can be stored in a glTF matrix but not
    # expressed as TRS, so viewers that decompose the node will approximate it.
    n_scale = n_shear = 0
    shear_ex = []
    for p in sel:
        ax = np.array(p["axis"], dtype=np.float64).reshape(3, 3)
        norms = np.linalg.norm(ax, axis=1)
        if not np.allclose(norms, 1.0, atol=1e-3):
            n_scale += 1
        if norms.min() > 0:
            cos = np.abs(ax @ ax.T) / np.outer(norms, norms)
            if max(cos[0, 1], cos[0, 2], cos[1, 2]) > 1e-3:
                n_shear += 1
                if len(shear_ex) < 5:
                    shear_ex.append(p.get("name", ""))

    # ---- textures
    tex_dirs = [d for d in a.textures if os.path.isdir(d)]
    for d in a.textures:
        if not os.path.isdir(d):
            print("warning: texture dir not found: %s" % d, file=sys.stderr)
    out_dir = os.path.dirname(os.path.abspath(a.out))
    images, textures, tex_cache = [], [], {}
    samplers = []
    tstats = {"tex_materials": 0}

    def find_tex(name, suffix):
        safe = name.replace("/", "__")
        fn = (safe + suffix).lower()
        for d in tex_dirs:
            for f in os.listdir(d):
                if f.lower() == fn:
                    return os.path.join(d, f)
        return None

    def get_texture(path, srgb_note=None, rgba_spec=False):
        key = (os.path.abspath(path), rgba_spec)
        if key in tex_cache:
            return tex_cache[key]
        if not samplers:
            samplers.append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
        img = {"name": os.path.basename(path)[:-4] + ("_a.png" if rgba_spec else ".png")}
        if rgba_spec:
            from PIL import Image
            L = np.asarray(Image.open(path).convert("L"))
            rgba = np.empty(L.shape + (4,), np.uint8); rgba[..., :3] = 255; rgba[..., 3] = L
            bio = io.BytesIO(); Image.fromarray(rgba, "RGBA").save(bio, "PNG"); data = bio.getvalue()
            outp = os.path.join(out_dir, os.path.splitext(os.path.basename(a.out))[0] + "_tex",
                                os.path.basename(path)[:-4] + "_a.png")
        else:
            data = None
            outp = path
        if a.texture_mode == "embed":
            if data is None:
                data = open(path, "rb").read()
            img["bufferView"] = B.add(data, None)
            img["mimeType"] = "image/png"
        else:
            if data is not None:
                os.makedirs(os.path.dirname(outp), exist_ok=True)
                open(outp, "wb").write(data)
            rel = os.path.relpath(outp, out_dir).replace(os.sep, "/")
            img["uri"] = urllib.parse.quote(rel)
            img["mimeType"] = "image/png"
        images.append(img)
        textures.append({"sampler": 0, "source": len(images) - 1})
        tex_cache[key] = len(textures) - 1
        return tex_cache[key]

    def matidx(name):
        k = name.lower()
        if k in matmap:
            return matmap[k]
        m = mats.get(k) or {}
        rgb = m.get("placeholder_rgb") or [0.6, 0.6, 0.6]
        extras = {kk: m[kk] for kk in ("diffusemap", "specularmap", "bumpmap", "wrap", "vmtr", "has_decl") if kk in m}
        if m.get("transmap") and not m.get("vmtr"):
            extras["transmap"] = m["transmap"]
        mat = {"name": name,
               "pbrMetallicRoughness": {"baseColorFactor": [float(c) for c in rgb[:3]] + [1.0],
                                        "metallicFactor": 0.0, "roughnessFactor": 0.9},
               "doubleSided": True}
        if tex_dirs:
            pbr = mat["pbrMetallicRoughness"]
            pd, pn, ps = find_tex(name, "_d.png"), find_tex(name, "_n.png"), find_tex(name, "_s.png")
            if pd:
                pbr["baseColorTexture"] = {"index": get_texture(pd), "texCoord": 0}
                pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
            if pn:
                mat["normalTexture"] = {"index": get_texture(pn), "texCoord": 0}
            if ps:
                extras["specularTexture"] = {"index": get_texture(ps), "texCoord": 0, "file": os.path.basename(ps)}
                if a.spec_ext:
                    mat.setdefault("extensions", {})["KHR_materials_specular"] = {
                        "specularTexture": {"index": get_texture(ps, rgba_spec=True), "texCoord": 0}}
            if pd or pn or ps:
                tstats["tex_materials"] += 1
        if not a.opaque_glass and "glass" in k and "frame" not in k:
            # Glass panes: the decl/vmtr carry no usable alpha (sd_glass_00_ng has
            # neither), so a flat placeholder rendered the panes as solid grey.
            # Export them as tinted, glossy, alpha-blended surfaces instead.
            pbr = mat["pbrMetallicRoughness"]
            tint = [0.78, 0.86, 0.9] if "baseColorTexture" not in pbr else [1.0, 1.0, 1.0]
            pbr["baseColorFactor"] = tint + [0.22 if "baseColorTexture" not in pbr else 0.45]
            pbr["roughnessFactor"] = 0.05
            pbr["metallicFactor"] = 0.0
            mat["alphaMode"] = "BLEND"
            extras["transparent"] = "glass heuristic (--opaque-glass to disable)"
        pbr = mat["pbrMetallicRoughness"]
        if "transmap" in extras and "baseColorTexture" in pbr:
            # transmap/transmissionmap decoded to <material>_d.png with real alpha
            if "glass" in k and "frame" not in k and not a.opaque_glass:
                mat["alphaMode"] = "BLEND"
                mat.pop("alphaCutoff", None)
                pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
                pbr["roughnessFactor"] = 0.05
                pbr["metallicFactor"] = 0.0
                extras["transparent"] = "transmap alpha (BLEND)"
            else:
                mat["alphaMode"] = "MASK"
                mat["alphaCutoff"] = 0.5
                extras["alpha"] = "transmap cut-out (MASK)"
        em = emissions.get(k)
        if em:
            pbr = mat["pbrMetallicRoughness"]
            pe = find_tex(name, "_e.png") if tex_dirs else None
            tex_idx = None
            if pe:
                tex_idx = get_texture(pe)
            elif em.get("reuse_base_texture") and "baseColorTexture" in pbr:
                tex_idx = pbr["baseColorTexture"]["index"]
            if tex_idx is not None:
                mat["emissiveTexture"] = {"index": tex_idx, "texCoord": 0}
                factor = [float(x) for x in (em.get("factor") or [1.0, 1.0, 1.0])][:3]
                mat["emissiveFactor"] = [min(1.0, max(0.0, x)) for x in factor]
                strength = float(em.get("strength") or 1.0)
                if strength > 1.0:
                    mat.setdefault("extensions", {})["KHR_materials_emissive_strength"] = {
                        "emissiveStrength": round(strength, 6)}
                extras["emission"] = {
                    "source": em.get("source"),
                    "decl_color_rgb": em.get("color_rgb"),
                    "decl_color_alpha": em.get("color_alpha"),
                    "texture": em.get("texture"),
                    "texture_package": em.get("texture_package"),
                    "strength": strength,
                    "addprogram": em.get("addprogram"),
                    "materialmap": em.get("materialmap"),
                    "transmap": em.get("transmap"),
                }
                tstats["emissive"] = tstats.get("emissive", 0) + 1
                src = em.get("source") or "?"
                tstats.setdefault("emissive_by_source", {})
                tstats["emissive_by_source"][src] = tstats["emissive_by_source"].get(src, 0) + 1
        if extras:
            mat["extras"] = extras
        materials.append(mat)
        matmap[k] = len(materials) - 1
        return matmap[k]

    meshes, meshidx = [], {}  # lmb cache name (lmb_parse.cache_name of the package path) -> index or None
    nodes, scene_nodes = [], []
    groups = {}
    skipped = {"no_file": 0, "bad_lmb": 0, "no_primitives": 0}
    n_mesh_nodes = 0

    def mesh_for(p):
        lmb = p.get("lmb")
        if lmb not in meshidx:
            path = os.path.join(a.lmb_dir, lmb) if lmb else ""
            if not lmb or not os.path.isfile(path):
                meshidx[lmb] = -1
            else:
                before = stats["bad_lmb"]
                m = build_mesh(path, B, matidx, stats, a.uv_flip_v)
                if m is None:
                    meshidx[lmb] = -2 if stats["bad_lmb"] > before else -3
                else:
                    meshes.append(m); meshidx[lmb] = len(meshes) - 1
        return meshidx[lmb]

    def transform(p):
        ax = np.array(p["axis"], dtype=np.float64).reshape(3, 3)
        T = np.eye(4)
        T[:3, :3] = ax.T if axis_rows else ax
        T[:3, 3] = np.array(p["origin_render"], dtype=np.float64) / SCALE
        return YUP @ T

    for p in sel:
        mi = mesh_for(p)
        if mi < 0:
            skipped[{-1: "no_file", -2: "bad_lmb", -3: "no_primitives"}[mi]] += 1
            continue
        node = {"name": p.get("name", ""), "mesh": mi,
                "matrix": [float(x) for x in transform(p).T.reshape(-1)],
                "extras": {"layers": p.get("layers") or [], "model": p.get("model", ""), "class": p.get("class", "")}}
        nodes.append(node)
        ni = len(nodes) - 1
        n_mesh_nodes += 1
        if a.split_by_layer:
            gk = (p.get("layers") or ["(no layer)"])[0]
            groups.setdefault(gk, []).append(ni)
        else:
            scene_nodes.append(ni)

    # ---- vegetation / other instanced groups (EXT_mesh_gpu_instancing)
    # Large counts of one mesh (chapter 9: 10,980 sunflowers) are far cheaper as
    # one node with per-instance TRS accessors than as 10,980 mesh nodes, and
    # the "foliage" parent lets a viewer hide the whole group at once.
    by_lmb = {}
    for p in inst:
        mi = mesh_for(p)
        if mi < 0:
            skipped[{-1: "no_file", -2: "bad_lmb", -3: "no_primitives"}[mi]] += 1
            continue
        by_lmb.setdefault(p.get("lmb"), []).append((p, mi))

    inst_nodes, n_instances, n_fallback = [], 0, 0
    for lmb, rows in sorted(by_lmb.items(), key=lambda kv: str(kv[0])):
        trans, rots, scales = [], [], []
        sheared = False
        for p, _mi in rows:
            M = transform(p)
            R = M[:3, :3]
            sc = np.linalg.norm(R, axis=0)
            Rn = R / sc
            if not np.allclose(Rn @ Rn.T, np.eye(3), atol=1e-3):
                sheared = True
                break
            s = p.get("scale") or [1.0, 1.0, 1.0]
            if isinstance(s, (int, float)):
                s = [s, s, s]
            # placements.json already bakes the entitydef scale into the axis;
            # p["scale"] is informational only, so do not apply it twice.
            trans.append(M[:3, 3])
            rots.append(quat_from_matrix(Rn))
            scales.append([float(sc[i]) for i in range(3)])
        if sheared:
            # TRS cannot represent shear: keep these as ordinary matrix nodes.
            for p, mi in rows:
                nodes.append({"name": p.get("name", ""), "mesh": mi,
                              "matrix": [float(x) for x in transform(p).T.reshape(-1)],
                              "extras": {"layers": p.get("layers") or [],
                                         "model": p.get("model", ""),
                                         "class": p.get("class", "")}})
                scene_nodes.append(len(nodes) - 1)
                n_mesh_nodes += 1
                n_fallback += 1
            continue
        at = B.accessor(np.asarray(trans, np.float32), 5126, "VEC3", 34962)
        ar = B.accessor(np.asarray(rots, np.float32), 5126, "VEC4", 34962)
        asc = B.accessor(np.asarray(scales, np.float32), 5126, "VEC3", 34962)
        nodes.append({"name": "foliage:" + str(lmb), "mesh": rows[0][1],
                      "extensions": {INSTANCING: {"attributes": {
                          "TRANSLATION": at, "ROTATION": ar, "SCALE": asc}}},
                      "extras": {"group": "vegetation", "instances": len(rows),
                                 "model": rows[0][0].get("model", ""),
                                 "class": rows[0][0].get("class", "")}})
        inst_nodes.append(len(nodes) - 1)
        n_instances += len(rows)
    if inst_nodes:
        nodes.append({"name": "foliage", "children": inst_nodes,
                      "extras": {"group": "vegetation",
                                 "instances": n_instances,
                                 "extension": INSTANCING}})
        scene_nodes.append(len(nodes) - 1)

    if a.split_by_layer:
        for gk, kids in groups.items():
            nodes.append({"name": gk, "children": kids})
            scene_nodes.append(len(nodes) - 1)

    gltf = {"asset": {"version": "2.0", "generator": "tew_gltf_export.py"},
            "scene": 0, "scenes": [{"name": "TEW", "nodes": scene_nodes}],
            "nodes": nodes, "meshes": meshes, "materials": materials,
            "accessors": B.accs, "bufferViews": B.views,
            "buffers": [{"byteLength": len(B.bin)}]}
    lstats = None
    if a.lights:
        lrows = json.load(open(a.lights))
        lsel = tew_lights.select_lights(lrows, a.layer, a.no_layer, center, a.radius, a.xy)
        lstats = tew_lights.add_lights(gltf, lsel, tew_lights.DEFAULT_LIGHT_SCALE if a.light_scale is None else a.light_scale,
                                       a.range_scale, a.light_center_offset, a.spot_inner_frac, a.split_by_layer)
    if images:
        gltf["images"], gltf["textures"], gltf["samplers"] = images, textures, samplers
    mat_ext = set()
    for m in materials:
        mat_ext.update((m.get("extensions") or {}).keys())
    for ext_name in ("KHR_materials_specular", "KHR_materials_emissive_strength"):
        if ext_name in mat_ext:
            used = gltf.setdefault("extensionsUsed", [])
            if ext_name not in used:
                used.append(ext_name)
    if inst_nodes:
        gltf.setdefault("extensionsUsed", []).append(INSTANCING)
        gltf["extras"] = {"foliage": {"instances": n_instances,
                                      "groups": len(inst_nodes),
                                      "extension": INSTANCING}}
    if not meshes:
        for k in ("meshes", "accessors", "bufferViews", "buffers"):
            gltf.pop(k)
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binb = bytes(B.bin) + b"\0" * (-len(B.bin) % 4)
    total = 12 + 8 + len(js) + (8 + len(binb) if binb else 0)
    with open(a.out, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON")); f.write(js)
        if binb:
            f.write(struct.pack("<I4s", len(binb), b"BIN\0")); f.write(binb)
    print("placements in file: %d, selected by filters: %d" % (len(pj["placements"]), len(sel)))
    print("node transforms: %d with non-unit scale (written as full matrix, not normalised), "
          "%d with shear (TRS cannot represent it)" % (n_scale, n_shear))
    if shear_ex:
        print("  sheared: " + ", ".join(shear_ex) + (" ..." if n_shear > len(shear_ex) else ""))
    print("placements used: %d, skipped: %d (missing lmb file %d, non-LMB/bad %d, no drawable primitives %d)"
          % (n_mesh_nodes, sum(skipped.values()), skipped["no_file"], skipped["bad_lmb"], skipped["no_primitives"]))
    if inst_nodes:
        print("vegetation: %d instances in %d instanced group(s) via %s, %d sheared row(s) kept as nodes"
              % (n_instances, len(inst_nodes), INSTANCING, n_fallback))
    print("unique meshes: %d, primitives: %d, materials: %d (from materials.json: %d)"
          % (len(meshes), stats["prims"], len(materials), sum(1 for m in materials if "extras" in m)))
    if tex_dirs:
        print("textured materials: %d, images: %d (mode %s)"
              % (tstats["tex_materials"], len(images), a.texture_mode))
    if tstats.get("emissive"):
        print("emissive materials: %d %s"
              % (tstats["emissive"], tstats.get("emissive_by_source", {})))
    if lstats:
        tew_lights.report(lstats)
        probs = tew_lights.check_gltf_lights(gltf)
        if probs:
            raise SystemExit("light check failed: " + "; ".join(probs))
    print("vertices: %d, triangles: %d, glb size: %.2f MB, time %.1fs"
          % (stats["verts"], stats["tris"], total / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
