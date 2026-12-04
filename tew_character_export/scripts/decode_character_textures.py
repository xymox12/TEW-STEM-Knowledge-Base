#!/usr/bin/env python3
"""decode_character_textures.py -- decode the stand-alone `.bimage` character textures and assemble sheets.

Complements `vt_extract.py` (virtual textures, emulated page decoder) for the
materials that are ordinary `.bimage` payloads: hair, beard, eyelashes, cornea,
eye-occlusion.  Card materials (`transmap`) are decoded from the image their
decl names, and alias materials (teeth/face use the head textures) copy the
target's maps.

Hair and eyelash normal/spec maps come from `bimage_jobs.json`:
`build_texture_jobs.py` resolves them through each material's decl
(`sparebumpmap`/`sparespecularmap`) or the `_c_` -> `_n_`/`_s_` sibling.  That
reproduces Sebastian's four fixed extra maps and gives other characters their
own (`pl1010_hair_n_ng`, ...).  Sebastian's legacy entries are still decoded in
legacy mode so his 43-file set is unchanged.

Inputs:  <textures>/material_table.json, <textures>/bimage_jobs.json,
         <textures>/vt_mip1/*.png  (from vt_extract)
Outputs: <textures>/char/<material safe name>_{d,n,s}.png
         <renders>/texture_contact_sheet.png, hair_cutout.png

Usage:
    python decode_character_textures.py --character pl1000
    python decode_character_textures.py
    python decode_character_textures.py --no-sheet
"""
import argparse
import json
import os
import shutil
import sys

from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

# Sebastian's fixed extra maps (the decl now resolves to the same resources).
LEGACY_IDS = {"pl0000", "pl0010", "pl0020"}


def tex_resource(name):
    """Material/image name -> the package's stand-alone `.bimage` resource."""
    return "generated/textures/" + name.replace("\\", "/").strip("/") + ".bimage"


# (material, source resource, mode, suffix)
BIMAGE_EXTRA = [
    ("characters/pl/pl0010/model/texture/pl0010_hair_c_ng",
     tex_resource("characters/pl/pl0010/model/texture/pl0010_hair_n_ng"), "normal", "_n"),
    ("characters/pl/pl0010/model/texture/pl0010_hair_c_ng",
     tex_resource("characters/pl/pl0010/model/texture/pl0010_hair_s_ng"), "spec", "_s"),
    ("characters/pl/pl0010/model/texture/pl0010_eyelash_c_ng",
     tex_resource("characters/pl/pl0000/model/texture/pl00_hair_n_ng"), "normal", "_n"),
    ("characters/pl/pl0010/model/texture/pl0010_eyelash_c_ng",
     tex_resource("characters/pl/pl0010/model/texture/pl0010_beard_c_ng"), "spec", "_s"),
]

def safe(name):
    return name.replace("\\", "/").strip("/").replace("/", "__")


def run_decode(pkg, resource, mode, out):
    """Decode one .bimage through the shared cache, then link it into `out`."""
    import subprocess
    import shared_textures as S
    pkg = pkg or "losing_grip_on_ourselves"
    key = S.bimage_key(pkg, resource, mode)
    cached = S.BIMAGE / (key + ".png")
    if not cached.is_file():
        S.BIMAGE.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_suffix(".tmp.png")
        cmd = [sys.executable, os.path.join(REPO, "scripts", "decode_bimage.py"),
               "--package", pkg, "--name", resource, "--mode", mode,
               "--out", str(tmp)]
        subprocess.run(cmd, check=True)
        os.replace(tmp, cached)
    S.link_or_copy(cached, out)
    return out


def copy_material(src_dir, src_mat, dst_dir, dst_mat):
    made = []
    for sfx in ("_d", "_n", "_s"):
        a = os.path.join(src_dir, safe(src_mat) + sfx + ".png")
        b = os.path.join(dst_dir, safe(dst_mat) + sfx + ".png")
        if os.path.isfile(a):
            shutil.copyfile(a, b)
            made.append(b)
    return made


def tile(path, size):
    im = Image.open(path).convert("RGBA")
    im.thumbnail((size, size))
    cell = Image.new("RGBA", (size, size), (28, 29, 34, 255))
    cell.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
    return cell


def build_sheet(char_dir, out_path, size=200):
    rows = []
    files = sorted(os.listdir(char_dir))
    mats = sorted({f[:-6] for f in files if f.endswith("_d.png")})
    cols = ["_d", "_n", "_s"]
    sheet = Image.new("RGBA", (size * (len(cols) + 1) + 220, (size + 26) * len(mats) + 26),
                      (18, 19, 23, 255))
    dr = ImageDraw.Draw(sheet)
    for c, sfx in enumerate(cols):
        dr.text((220 + c * size + 6, 6), sfx, fill=(235, 235, 235))
    for r, mat in enumerate(mats):
        y = 26 + r * (size + 26)
        short = mat.split("__")[-1]
        dr.text((6, y + 6), short[:34], fill=(235, 235, 235))
        for c, sfx in enumerate(cols):
            p = os.path.join(char_dir, mat + sfx + ".png")
            if os.path.isfile(p):
                sheet.paste(tile(p, size), (220 + c * size, y))
    sheet.save(out_path)
    print("wrote", out_path, sheet.size)


def build_cutout(char_dir, out_path, size=420):
    files = sorted(f for f in os.listdir(char_dir) if f.endswith("_d.png"))
    hair = [f for f in files if "hair" in f or "lash" in f]
    if not files:
        print("no textured material for the cut-out sheet")
        return
    p = os.path.join(char_dir, (hair or files)[0])
    im = Image.open(p).convert("RGBA")
    im.thumbnail((size, size))
    # composite over magenta to make the alpha visible
    bg = Image.new("RGBA", im.size, (220, 40, 200, 255))
    comp = Image.alpha_composite(bg, im)
    alpha = im.getchannel("A").convert("RGB")
    out = Image.new("RGBA", (size * 3 + 20, size + 26), (18, 19, 23, 255))
    dr = ImageDraw.Draw(out)
    for i, (label, img) in enumerate((("RGB", im), ("alpha", alpha), ("over magenta", comp))):
        dr.text((i * (size + 10) + 4, 6), label, fill=(235, 235, 235))
        out.paste(img.convert("RGBA"), (i * (size + 10), 26))
    out.save(out_path)
    print("wrote", out_path, out.size)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None)
    ap.add_argument("--package", default="losing_grip_on_ourselves",
                    help="legacy fallback package for jobs without one")
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--vt-mip", type=int, default=1,
                    help="virtual-texture mip folder to copy from (default 1; "
                         "the full-texture export writes vt_mip0)")
    a = ap.parse_args(argv)

    cid = (a.character or "").lower()
    tex = (config.WORK / cid / "textures") if cid else (config.WORK / "textures")
    char_dir = tex / "char"
    char_dir.mkdir(parents=True, exist_ok=True)
    jobs = json.load(open(tex / "bimage_jobs.json", encoding="utf-8"))
    table = json.load(open(tex / "material_table.json", encoding="utf-8"))

    # 1. ordinary bimage materials and card images (colour only)
    done = set()
    for j in jobs["bimage"]:
        mat = j["material"]
        out = os.path.join(char_dir, safe(mat) + "_d.png")
        run_decode(j.get("package") or a.package, j["resource"], "color", out)
        done.add(mat)

    # 2. normal/spec maps for the hair and eyelash cards
    legacy = (not cid) or (cid in LEGACY_IDS)
    extras = []
    if legacy:
        extras = [(m, r, mode, sfx, a.package) for m, r, mode, sfx in BIMAGE_EXTRA]
    for j in jobs.get("extra_maps", []):
        if legacy and any(j["material"] == m and j["suffix"] == sfx
                          for m, _r, _mode, sfx, _p in extras):
            continue
        extras.append((j["material"], j["resource"], j["mode"], j["suffix"],
                       j.get("package") or a.package))
    for mat, res, mode, sfx, pkg in extras:
        out = os.path.join(char_dir, safe(mat) + sfx + ".png")
        run_decode(pkg, res, mode, out)

    # 3. make sure every VT material has files in textures/char.  Always copy
    #    the current mip over an existing file: a half -> full switch in the
    #    same work folder must replace the half-res PNGs, and a full -> half
    #    switch must replace them again (CHR-O29).
    for name, rec in table.items():
        if rec.get("storage") != "vt":
            continue
        base = safe(name)
        for sfx in ("_d", "_n", "_s"):
            src = tex / ("vt_mip%d" % a.vt_mip) / (base + sfx + ".png")
            dst = char_dir / (base + sfx + ".png")
            if not src.is_file():
                continue
            try:
                shutil.copyfile(src, dst)
            except shutil.SameFileError:
                pass

    # 4. alias materials: copy the target's maps under the alias name.  This
    #    runs after the VT copy so an alias also follows the current mip.
    for alias, target in jobs.get("aliases", {}).items():
        made = copy_material(char_dir, target, char_dir, alias)
        # target may be a VT material whose files live in vt_mip<mode>
        if not made:
            made = copy_material(tex / ("vt_mip%d" % a.vt_mip), target,
                                 char_dir, alias)
        print("alias %s -> %s (%d files)" % (alias.split("/")[-1], target.split("/")[-1], len(made)))

    # 5. optional sheets
    if not a.no_sheet:
        renders = (config.WORK / cid / "renders") if cid else (config.WORK / "renders")
        renders.mkdir(parents=True, exist_ok=True)
        build_sheet(str(char_dir), str(renders / "texture_contact_sheet.png"))
        build_cutout(str(char_dir), str(renders / "hair_cutout.png"))
    print("done:", char_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
