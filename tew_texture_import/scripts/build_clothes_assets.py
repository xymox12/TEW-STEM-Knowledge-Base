#!/usr/bin/env python3
"""Build the loose clothes `.bimage` assets from the modded source set.

Inputs (all under the work folder, never the repository):

    bimage/modded_src/attached_0.png      diffuse 1254^2 RGBA (alpha 255)
    bimage/modded_src/attached_2.png      normal 1024^2 RGB (identical to the export)
    bimage/bake/diffuse_baked.png         diffuse resampled to 2048^2 + flat materials
    bimage/vt_clothes_mip0/slot0_r_spec.png    VT specular plane (R)
    bimage/vt_clothes_mip0/slot0_g_power.png   VT power plane (G)
    bimage/vt_clothes_mip0/slot2_normal_dx.png VT normal, DirectX green

Outputs:

    clothes/loose/generated/textures/characters/pl/pl0000/model/texture/*.bimage
    clothes/tinted/generated/textures/characters/pl/pl0000/model/texture/*.bimage
    clothes/manifest.json

The diffuse is BC1, 2048^2, full 10-level chain.  Spec/power are the original
VT planes at 2048^2, BC1.  The main normal is the VT plane (the provided normal
is pixel-identical to the export), stored as plain RGB in DirectX convention,
BC1.  N2/N3 are flat normals because the sampled second plane set is not a
distinct pair (block 3 is the main normal with green inverted).
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import bimage_writer  # noqa: E402

INTERNAL_DIR = "generated/textures/characters/pl/pl0000/model/texture"
NAMES = {
    "diffuse": "pl0000_Clothes_C_NG",
    "normal": "pl0000_Clothes_N_NG",
    "spec": "pl0000_Clothes_S_NG",
    "power": "pl0000_Clothes_P_ng",
    "n2": "pl00_Clothes_N2",
    "n3": "pl00_Clothes_N3",
}


def tint_red(rgba):
    a = rgba.astype(np.float32)
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255.0
    out = np.empty_like(a)
    out[..., 0] = 255.0 * np.clip(0.30 + 0.70 * lum, 0, 1)
    out[..., 1] = 255.0 * np.clip(0.05 * lum, 0, 1)
    out[..., 2] = 255.0 * np.clip(0.05 * lum, 0, 1)
    out[..., 3] = 255
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def flat_normal(size):
    a = np.empty((size, size, 3), np.uint8)
    a[..., 0] = 128
    a[..., 1] = 128
    a[..., 2] = 255
    return Image.fromarray(a)


def build_one(role, img, out_dir, top_size=None, normal_convention="none",
              mips="auto", codec=None, alpha="bc1", name=None):
    raw, meta = bimage_writer.encode_image(
        img, role=role, codec=codec, alpha=alpha, mips=mips,
        normal_convention=normal_convention, top_size=top_size, stamp=0)
    name = name or NAMES[role]
    path = os.path.join(out_dir, INTERNAL_DIR, name + ".bimage")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    meta["path"] = path
    meta["internal_path"] = (INTERNAL_DIR + "/" + name + ".bimage")
    meta["name"] = name
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=None)
    ap.add_argument("--size", type=int, default=2048)
    a = ap.parse_args(argv)
    work = a.work or str(config.WORK)
    src = os.path.join(work, "bimage", "modded_src")
    bake = os.path.join(work, "bimage", "bake")
    vt = os.path.join(work, "bimage", "vt_clothes_mip0")
    out_root = os.path.join(work, "clothes")
    loose = os.path.join(out_root, "loose")
    tinted = os.path.join(out_root, "tinted")
    os.makedirs(loose, exist_ok=True)
    os.makedirs(tinted, exist_ok=True)

    diffuse_path = os.path.join(bake, "diffuse_baked.png")
    normal_path = os.path.join(vt, "slot2_normal_dx.png")
    spec_path = os.path.join(vt, "slot0_r_spec.png")
    power_path = os.path.join(vt, "slot0_g_power.png")

    diffuse = Image.open(diffuse_path)
    normal = Image.open(normal_path)
    spec = Image.open(spec_path)
    power = Image.open(power_path)
    size = (a.size, a.size)
    flat = flat_normal(a.size)

    def rel(p):
        return os.path.relpath(p, work).replace("\\", "/")

    entries = []
    for variant, root, dif in (
        ("normal", loose, diffuse),
        ("tinted", tinted, Image.fromarray(tint_red(bimage_writer.to_rgba(diffuse)))),
    ):
        built = {}
        built["diffuse"] = build_one("diffuse", dif, root, top_size=size,
                                     mips="auto", codec="BC1", alpha="bc1")
        built["normal"] = build_one("normal", normal, root, top_size=size,
                                    normal_convention="none", mips="auto", codec="BC1")
        built["spec"] = build_one("spec", spec, root, top_size=size,
                                  mips="auto", codec="BC1")
        built["power"] = build_one("power", power, root, top_size=size,
                                   mips="auto", codec="BC1")
        built["n2"] = build_one("normal", flat, root, top_size=size,
                                normal_convention="none", mips="auto", codec="BC1",
                                name=NAMES["n2"])
        built["n3"] = build_one("normal", flat, root, top_size=size,
                                normal_convention="none", mips="auto", codec="BC1",
                                name=NAMES["n3"])
        for role, m in built.items():
            m["variant"] = variant
            m["role"] = role
            m["source"] = {
                "diffuse": rel(diffuse_path) if variant == "normal" else "tinted from " + rel(diffuse_path),
                "normal": rel(normal_path),
                "spec": rel(spec_path),
                "power": rel(power_path),
                "n2": "flat normal (128,128,255)",
                "n3": "flat normal (128,128,255)",
            }[role]
            entries.append(m)

    bake_report_path = os.path.join(bake, "bake_report.json")
    bake_report = json.load(open(bake_report_path, encoding="utf-8")) if os.path.isfile(bake_report_path) else None

    for m in entries:
        if "path" in m:
            m["path"] = rel(m["path"])
    manifest = {
        "material": "characters/pl/pl0000/model/texture/pl00_clothes_c_ng",
        "internal_dir": INTERNAL_DIR,
        "note": "loose root = <sandbox>\\base\\ + the internal path; do not copy into the sandbox here",
        "sources": {
            "diffuse": rel(diffuse_path),
            "diffuse_original": rel(os.path.join(src, "sebastian_clothing.png")),
            "normal_provided": rel(os.path.join(src, "sebastian_clothing_normal.png")),
            "normal_vt": rel(normal_path),
            "spec_vt": rel(spec_path),
            "power_vt": rel(power_path),
            "metallic_roughness_ignored": rel(os.path.join(src, "sebastian_clothing_metallic_roughness.png")),
        },
        "decisions": {
            "diffuse": "1254^2 RGBA, alpha 255 -> baked flat materials -> resampled 2048^2 -> BC1, 10 mips",
            "normal": "provided 1024^2 is pixel-identical to the export normal (PSNR 99, MAE 0); "
                      "built from the original VT plane instead, plain RGB DirectX, 2048^2, BC1, 10 mips",
            "spec": "original VT slot 0 R, 2048^2, BC1, 10 mips",
            "power": "original VT slot 0 G, 2048^2, BC1, 10 mips",
            "n2_n3": "flat normal fallback: block 3 is the main normal with green inverted, not a distinct pair; "
                     "both written as (128,128,255), 2048^2, BC1, 10 mips",
            "metallic_roughness": "ignored: exporter's own conversion, clothes metallicFactor = 0",
            "bake": bake_report,
        },
        "entries": entries,
    }
    mpath = os.path.join(out_root, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    print(json.dumps({k: v for k, v in manifest.items() if k != "entries"}, indent=1, sort_keys=True)[:4000])
    print("entries:", len(entries))
    for e in entries:
        print("%-7s %-8s %-24s %5dx%-5d mips=%2d %-4s %s"
              % (e["variant"], e["role"], e["name"], e["width"], e["height"],
                 e["num_levels"], e["codec"], e["path"]))
    print("wrote", mpath)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
