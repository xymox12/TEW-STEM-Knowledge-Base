#!/usr/bin/env python3
"""prepare_export_textures.py -- turn the decoded character maps into glTF-ready images.

Inputs (from stage 4):

    textures/material_table.json
    textures/char/<safe material>_{d,n,s}.png

Outputs:

    textures/export/<safe material>_base.{jpg,png}   base colour (sRGB)
    textures/export/<safe material>_normal.png       tangent-space normal (OpenGL, green up)
    textures/export/<safe material>_rough.png        roughness (R=G=B; read from G by glTF)
    textures/export/<safe material>_occlusion.png    dark RGBA card, alpha = eye-occlusion mask
    textures/export/material_config.json             alpha modes, factors, roles

The normal maps are already OpenGL (green up): `decode_bimage.py --mode normal`
flips the source's DirectX green.  The hair normal is plain RGB (the BC3 alpha
channel is constant 255), not DXT5nm/swizzled like the virtual textures.

Roughness comes from the single-channel `_s` map (the same tentative
specular/gloss channel the map pipeline documents): rougher where the spec map
is darker.  Hair and eyelash `_s` maps are thin-strand masks rather than flat
gloss values: they are normalised and mapped to roughness 0.70→0.55 (hair) and
0.62→0.52 (eyelash), while the same mask's alpha becomes a
KHR_materials_specular intensity.  Beard has no `_s` map and uses a constant.

Hair/beard/eyelash also get KHR_materials_anisotropy (rotated to the V strand
axis) and a specular colour tint from the hair family (`0.48, 0.43, 0.31`).

`--character <id>` reads `<work>/<id>/textures/` and writes
`<work>/<id>/textures/export/`.  Alpha mode and cut-out then come from the
material table (which took them from each decl); Sebastian's exact values are
kept by the legacy branch.

Usage:
    python prepare_export_textures.py --character pl1000
    python prepare_export_textures.py
    python prepare_export_textures.py --max-base 1024 --max-normal 1024
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

LEGACY_IDS = {"pl0000", "pl0010", "pl0020"}

# Materials whose base colour needs alpha and an alpha mode/cutoff.
CUTOUTS = {
    "pl0010_hair_c_ng": 0.5,
    "pl0010_beard_c_ng": 0.5,
    "pl0010_eyelash_c_ng": 0.9,
}

# Hair-family spec maps: roughness and specular intensity from the strand mask.
# base = roughness at a black spec texel, span = how much brighter texels lower it.
HAIR_SPEC = {
    "pl0010_hair_c_ng": {
        "base_rough": 0.70, "span": 0.15,
        "spec_min": 0.15, "spec_max": 1.00,
        "anisotropy": 0.75, "spec_factor": 1.0,
    },
    "pl0010_eyelash_c_ng": {
        "base_rough": 0.62, "span": 0.10,
        "spec_min": 0.20, "spec_max": 0.90,
        "anisotropy": 0.50, "spec_factor": 0.8,
    },
}
# The same tuning selected by token for other characters.
GENERIC_HAIR = {
    "hair": {"base_rough": 0.70, "span": 0.15, "spec_min": 0.15,
             "spec_max": 1.00, "anisotropy": 0.75, "spec_factor": 1.0},
    "lash": {"base_rough": 0.62, "span": 0.10, "spec_min": 0.20,
             "spec_max": 0.90, "anisotropy": 0.50, "spec_factor": 0.8},
}
HAIR_COLOR = [0.48, 0.43, 0.31]
HAIR_ANISO_ROT = 1.5707963267948966     # strands run along V, not U

# Fallback constant roughness (beard/eye; hair/eyelash use HAIR_SPEC maps).
CONST_ROUGH = {
    "pl0010_hair_c_ng": 0.65,
    "pl0010_beard_c_ng": 0.60,
    "pl0010_eyelash_c_ng": 0.55,
    "pl00_eye_c_ng": 0.18,
}

# Materials that keep the spec-derived roughness map.
ROUGH_FROM_SPEC = (
    "clothes", "coat", "head", "face", "teethtongue", "hand", "tools",
)

METAL = {
    "pl0000_tools_metal_c_ng": 0.55,
}


def safe(name):
    return name.replace("\\", "/").strip("/").replace("/", "__")


def short(name):
    return name.split("/")[-1].lower()


def fit(im, max_size):
    if max_size and max(im.size) > max_size:
        s = max_size / max(im.size)
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))),
                       Image.Resampling.LANCZOS)
    return im


def write_base(src, dst, cutout, max_size):
    im = Image.open(src)
    if cutout:
        im = fit(im.convert("RGBA"), max_size)
        im.save(dst + ".png", optimize=True)
        return dst + ".png"
    im = fit(im.convert("RGB"), max_size)
    im.save(dst + ".jpg", "JPEG", quality=91, optimize=True, progressive=True)
    return dst + ".jpg"


def write_base_coverage(src, alpha_src, dst, max_size):
    """Base colour with the decl's coverage plane as alpha (cut-out cards)."""
    im = fit(Image.open(src).convert("RGB"), max_size)
    a = fit(Image.open(alpha_src).convert("L"), max_size)
    if a.size != im.size:
        a = a.resize(im.size, Image.Resampling.LANCZOS)
    rgba = im.convert("RGBA")
    rgba.putalpha(a)
    rgba.save(dst + ".png", optimize=True)
    return dst + ".png"


def write_normal(src, dst, max_size):
    im = fit(Image.open(src).convert("RGB"), max_size)
    a = np.asarray(im).astype(np.float32) / 127.5 - 1.0
    x, y, z = a[..., 0], a[..., 1], a[..., 2]
    n = np.sqrt(x * x + y * y + z * z)
    n[n < 1e-6] = 1.0
    a = np.stack([(x / n + 1.0) * 127.5,
                  (y / n + 1.0) * 127.5,
                  (z / n + 1.0) * 127.5], axis=-1)
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").save(dst, optimize=True)
    return dst


def write_rough(src, dst, max_size):
    im = fit(Image.open(src).convert("L"), max_size)
    s = np.asarray(im).astype(np.float32) / 255.0
    # dark spec map = rough surface; keep a little sheen everywhere
    r = np.clip(1.0 - s, 0.10, 0.96)
    g = np.round(r * 255.0).astype(np.uint8)
    # glTF metallic-roughness: G = roughness, B = metallic.  The material's
    # metallicFactor multiplies B, so keep B = 1 and let the factor decide
    # (0 for cloth/skin, 0.55 for tools-metal).
    red = np.full_like(g, 255)
    blue = np.full_like(g, 255)
    Image.fromarray(np.stack([red, g, blue], axis=-1), "RGB").save(dst, optimize=True)
    return dst


def write_hair_maps(src, spec_dst, rough_dst, max_size, base_rough, span,
                    spec_min, spec_max):
    """Hair strand mask -> roughness (G) and specular intensity (A).

    The `_s` map is a thin-strand mask (black background, bright strand cores),
    not a flat gloss value.  Normalise by its 99.5th percentile, then put the
    strand cores at `base_rough - span` and the black gaps at `base_rough`.
    The RGBA specular map stores intensity in A (KHR_materials_specular reads A).
    """
    im = fit(Image.open(src).convert("L"), max_size)
    s = np.asarray(im).astype(np.float32) / 255.0
    hi = max(float(np.percentile(s, 99.5)), 0.02)
    n = np.clip((s / hi) ** 0.7, 0.0, 1.0)
    rough = np.clip(base_rough - span * n, 0.0, 1.0)
    spec = np.clip(spec_min + (spec_max - spec_min) * n, 0.0, 1.0)

    g = np.round(rough * 255.0).astype(np.uint8)
    red = np.full_like(g, 255)
    blue = np.full_like(g, 255)
    Image.fromarray(np.stack([red, g, blue], axis=-1), "RGB").save(rough_dst, optimize=True)

    a = np.round(spec * 255.0).astype(np.uint8)
    rgba = np.stack([np.full_like(a, 255), np.full_like(a, 255),
                     np.full_like(a, 255), a], axis=-1)
    Image.fromarray(rgba, "RGBA").save(spec_dst, optimize=True)
    return {
        "roughness_min": float(rough.min()), "roughness_max": float(rough.max()),
        "roughness_mean": float(rough.mean()),
        "spec_min": float(spec.min()), "spec_max": float(spec.max()),
        "spec_mean": float(spec.mean()),
    }


def write_occlusion(src, dst):
    mask = np.asarray(Image.open(src).convert("L"))
    rgba = np.empty(mask.shape + (4,), dtype=np.uint8)
    rgba[..., 0:3] = (16, 18, 16)          # nearly black tint
    rgba[..., 3] = mask                    # white eye mask = most opaque
    Image.fromarray(rgba, "RGBA").save(dst, optimize=True)
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=None, help="work folder (default config.WORK)")
    ap.add_argument("--character", default=None,
                    help="use <work>/<id>/textures and write <work>/<id>/textures/export")
    ap.add_argument("--max-base", type=int, default=1024)
    ap.add_argument("--max-normal", type=int, default=1024)
    ap.add_argument("--max-rough", type=int, default=512)
    ap.add_argument("--include-damage", action="store_true",
                    help="also emit the damage-shell materials (off by default)")
    a = ap.parse_args(argv)

    cid = (a.character or "").lower()
    legacy = (not cid) or (cid in LEGACY_IDS)
    if cid:
        work = str(config.WORK / cid) if a.work is None else os.path.abspath(a.work)
    else:
        work = config.WORK if a.work is None else os.path.abspath(a.work)
    tex = os.path.join(work, "textures")
    char = os.path.join(tex, "char")
    out = os.path.join(tex, "export")
    os.makedirs(out, exist_ok=True)
    table = json.load(open(os.path.join(tex, "material_table.json"), encoding="utf-8"))
    usage_path = os.path.join(tex, "coverage_usage.json")
    usage = {}
    if os.path.isfile(usage_path):
        usage = json.load(open(usage_path, encoding="utf-8"))

    cfg = {
        "generated_by": "prepare_export_textures.py",
        "source": "textures/char (stage 4), glTF-ready copies",
        "normal_convention": "OpenGL tangent-space (green up); raw bimage is DirectX, "
                             "green flipped by decode_bimage --mode normal. "
                             "The glb has no TANGENT: keep GLTFLoader's normalScale.y = -1.",
        "materials": {},
    }

    counts = {"base": 0, "normal": 0, "rough": 0, "spec": 0, "occlusion": 0}
    total = 0
    for name, rec in sorted(table.items()):
        if rec.get("storage") == "missing":
            continue
        key = short(name)
        if key == "pl0010_eye_screen_ng":
            continue
        if "damage" in key and not a.include_damage:
            continue
        damage_shell = "damage" in key
        mode_hint = rec.get("alphaMode") or "OPAQUE"
        cutoff_hint = rec.get("alphaCutoff")
        is_hair = "hair" in key
        is_lash = "lash" in key
        base = safe(name)
        entry = {
            "source_name": name,
            "role": "opaque",
            "doubleSided": True,
            "alphaMode": "OPAQUE",
            "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
            "metallicFactor": METAL.get(key, 0.0),
            "roughnessFactor": CONST_ROUGH.get(key, 1.0),
            "renderOrder": 0,
        }

        if "cornea" in key:
            entry.update({
                "role": "cornea",
                "alphaMode": "BLEND",
                "baseColorFactor": [0.80, 0.88, 1.0, 0.16],
                "metallicFactor": 0.35,
                "roughnessFactor": 0.05,
                "renderOrder": 3,
                "notes": ("flat-white glass shell; alpha-blended, drawn after the "
                          "opaque eye" if legacy else
                          "glass shell, alpha-blended, drawn after the opaque eye"),
            })
            if not legacy:
                src = os.path.join(char, base + "_d.png")
                if os.path.isfile(src):
                    p = write_base(src, os.path.join(out, base + "_base"),
                                   True, a.max_base)
                    entry["base"] = os.path.basename(p)
                    entry["baseColorFactor"] = [0.92, 0.96, 1.0, 0.22]
                    counts["base"] += 1
                    total += os.path.getsize(p)
            cfg["materials"][name] = entry
            continue

        occlusion = "eye_occlusion" in key or (
            not legacy and ("eye_oc" in key or "eyeoc" in key))
        if occlusion:
            src = os.path.join(char, base + "_d.png")
            if os.path.isfile(src):
                dst = os.path.join(out, base + "_occlusion.png")
                write_occlusion(src, dst)
                entry.update({
                    "role": "eye_occlusion",
                    "alphaMode": "BLEND",
                    "baseColorFactor": [1.0, 1.0, 1.0, 0.42],
                    "roughnessFactor": 1.0,
                    "renderOrder": 2,
                    "occlusion": base + "_occlusion.png",
                    "notes": "dark RGBA card, alpha = decoded mask, ~0.42 strength",
                })
                counts["occlusion"] += 1
                total += os.path.getsize(dst)
            cfg["materials"][name] = entry
            continue

        if legacy:
            cut = CUTOUTS.get(key)
        elif mode_hint == "MASK":
            cut = float(cutoff_hint) if cutoff_hint is not None else 0.5
            if is_lash and cutoff_hint is None:
                cut = 0.9
        elif mode_hint == "BLEND":
            cut = True                     # keep any source alpha
        else:
            cut = None
        # Opaque body materials can still carry cut-out cards (the Sadist's
        # shoelaces): the decl's `covermap` is slot 0 alpha of the same VT.
        cov = rec.get("coverage") or {}
        cov_src = os.path.join(tex, "coverage", base + "_a.png")
        cov_stats = None
        cov_used = False
        if cut is None and cov.get("storage", {}).get("kind") == "virtual_texture" \
                and os.path.isfile(cov_src) \
                and (usage.get(name) or {}).get("use_coverage"):
            ca = np.asarray(Image.open(cov_src).convert("L"))
            frac = float((ca < 128).mean())
            if ca.min() < 128 and ca.max() >= 128 and frac < 0.98:
                cut = 0.5
                cov_used = True
                cov_stats = {"min": int(ca.min()), "max": int(ca.max()),
                             "cut_frac": round(frac, 4), "cutoff": 0.5,
                             "source": "decl.covermap (VT slot 0 alpha)"}
        src = os.path.join(char, base + "_d.png")
        if os.path.isfile(src):
            if cov_used:
                p = write_base_coverage(src, cov_src,
                                        os.path.join(out, base + "_base"),
                                        a.max_base)
            else:
                p = write_base(src, os.path.join(out, base + "_base"),
                               bool(cut), a.max_base)
            entry["base"] = os.path.basename(p)
            counts["base"] += 1
            total += os.path.getsize(p)
            if cov_used:
                entry.update({
                    "role": "cutout",
                    "alphaMode": "MASK",
                    "alphaCutoff": 0.5,
                    "coverage": cov_stats,
                    "notes": "alpha cut-out from the decl's covermap "
                             "(VT slot 0 alpha)",
                })
            elif cut is not None:
                upd = {
                    "role": "cutout" if mode_hint == "MASK" else "translucent",
                    "alphaMode": "MASK" if mode_hint == "MASK" else
                                 ("BLEND" if mode_hint == "BLEND" else "MASK"),
                }
                if upd["alphaMode"] == "MASK":
                    upd["alphaCutoff"] = cut if cut is not True else 0.5
                upd["notes"] = ("alpha cut-out (hair/beard colour alpha; eyelash "
                                "transmap alpha)" if legacy else
                                "alpha from the decl/transmap/shader tokens")
                entry.update(upd)

        src = os.path.join(char, base + "_n.png")
        if os.path.isfile(src):
            p = write_normal(src, os.path.join(out, base + "_normal.png"), a.max_normal)
            entry["normal"] = os.path.basename(p)
            counts["normal"] += 1
            total += os.path.getsize(p)

        src = os.path.join(char, base + "_s.png")
        hair_cfg = None
        if legacy and key in HAIR_SPEC:
            hair_cfg = HAIR_SPEC[key]
        elif not legacy and (is_hair or is_lash):
            hair_cfg = GENERIC_HAIR["lash" if is_lash else "hair"]
        if hair_cfg and os.path.isfile(src):
            h = hair_cfg
            spec_name = base + "_spec.png"
            rough_name = base + "_rough.png"
            stats = write_hair_maps(
                src, os.path.join(out, spec_name), os.path.join(out, rough_name),
                a.max_rough, h["base_rough"], h["span"],
                h["spec_min"], h["spec_max"])
            entry.update({
                "specular": spec_name,
                "specularFactor": h["spec_factor"],
                "specularColorFactor": HAIR_COLOR,
                "anisotropy": h["anisotropy"],
                "anisotropyRotation": HAIR_ANISO_ROT,
                "roughness": rough_name,
                "roughnessFactor": 1.0,
                "hair_stats": stats,
            })
            counts["spec"] += 1
            counts["rough"] += 1
            total += os.path.getsize(os.path.join(out, spec_name))
            total += os.path.getsize(os.path.join(out, rough_name))
        elif "hair" in key or "beard" in key or "eyelash" in key or is_lash:
            entry.update({
                "specularFactor": 0.25 if "beard" in key else 0.5,
                "specularColorFactor": HAIR_COLOR,
                "anisotropy": 0.5,
                "anisotropyRotation": HAIR_ANISO_ROT,
                "roughnessFactor": CONST_ROUGH.get(key, 0.6),
            })
        elif os.path.isfile(src) and any(t in key for t in ROUGH_FROM_SPEC):
            p = write_rough(src, os.path.join(out, base + "_rough.png"), a.max_rough)
            entry["roughness"] = os.path.basename(p)
            entry["roughnessFactor"] = 1.0
            counts["rough"] += 1
            total += os.path.getsize(p)
        else:
            entry["roughnessFactor"] = CONST_ROUGH.get(key, entry["roughnessFactor"])

        cfg["materials"][name] = entry

    cfg_path = os.path.join(out, "material_config.json")
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=1)

    print("wrote %s" % cfg_path)
    print("materials: %d, images: %s, image bytes: %.2f MB"
          % (len(cfg["materials"]), counts, total / 1e6))
    for name, e in sorted(cfg["materials"].items()):
        bits = []
        if e.get("base"):
            bits.append("base")
        if e.get("normal"):
            bits.append("normal")
        if e.get("roughness"):
            bits.append("rough")
        if e.get("specular"):
            bits.append("spec")
        if e.get("occlusion"):
            bits.append("occlusion")
        print("  %-34s %-11s %-8s %s"
              % (short(name), e["role"], e["alphaMode"], "+".join(bits) or "(factors only)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
