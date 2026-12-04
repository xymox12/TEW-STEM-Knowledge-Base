#!/usr/bin/env python3
"""Metal evidence for pl0000_tools_metal_c_ng on Inner_Recesses (chapter 5).

Writes a labelled mask map (category islands, the pl0003 ring outline and the
excluded em1300/np00xx pixels), a diffuse-vs-spec pair, and a JSON report with
the tint recipe, mask counts, decoded slot statistics and the material decl
(program/specular/metalness).  Read-only.

Usage:
    python scripts\\metal_mask_report.py
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402
import vt_rect_planes  # noqa: E402
from tango_extract import Package  # noqa: E402

MAT = A.TOOLS_METAL
ATLAS = "Inner_Recesses"
TINT = {
    "fittings": {"colour": [80, 200, 230], "alpha": 0.75},
    "belt_buckle": {"colour": [230, 60, 200], "alpha": 0.75},
    "holster_ring": {"colour": [255, 150, 30], "alpha": 0.75},
}
CAT_COLOURS = {
    "fittings": (60, 210, 235),
    "belt_buckle": (245, 70, 210),
    "holster_ring": (255, 165, 40),
}


def decompress_decl(package, name):
    index = json.load(open(str(config.WORK / "index" / "decls.json"),
                           encoding="utf-8"))
    hit = next(r for r in index
               if r["package"] == package and r["name"] == name)
    pkg = Package(str(config.BASE / (package + ".tangoresource")))
    return pkg.payload(hit["entry"]).decode("latin-1")


def parse_decl(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("{") or line.startswith("}"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            out[parts[0].lower()] = parts[1].strip()
    return out


def boundary(mask):
    m = np.asarray(mask, bool)
    er = m.copy()
    er[1:, :] &= m[:-1, :]
    er[:-1, :] &= m[1:, :]
    er[:, 1:] &= m[:, :-1]
    er[:, :-1] &= m[:, 1:]
    return m & ~er


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(config.WORK / "accessory_install" /
                                         "metal_check"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    vmtr = A.load_vmtr()
    rec = vmtr[ATLAS][MAT]
    rect = (rec["x"], rec["y"], rec["w"], rec["h"])
    W, H = rect[2], rect[3]
    print("rect", rect)

    # decode all slots once (also writes slot previews)
    vt_rect_planes.decode_rect(ATLAS, rect, 0, str(out), progress=False)
    diffuse = np.asarray(Image.open(out / "slot1_diffuse.png").convert("RGB"))
    spec = np.asarray(Image.open(out / "slot0_r_spec.png"))
    power = np.asarray(Image.open(out / "slot0_g_power.png"))
    normal = np.asarray(Image.open(out / "slot2_normal_gl.png").convert("RGB"))

    masks, label, ids = A.accessory_masks(MAT, W, H)
    selected = np.zeros((H, W), bool)
    per_cat = {}
    for cat, m in masks.items():
        selected |= m
        per_cat[cat] = int(m.sum())

    report = A.load_mesh_report()
    allowed, excluded_users = M.user_groups(MAT, report)
    excl_union = np.zeros((H, W), bool)
    excl_rows = {}
    for u in excluded_users:
        cov, used = M._coverage_of_user(MAT, W, H, u)
        if cov is None:
            continue
        excl_union |= cov
        n = int((selected & cov).sum())
        if n:
            excl_rows[u["id"] + "/" + u["mesh"]] = n
    excluded = selected & excl_union

    pl3 = np.zeros((H, W), bool)
    for u in allowed:
        if (u.get("id") or "").lower() == "pl0003":
            cov, _used = M._coverage_of_user(MAT, W, H, u)
            if cov is not None:
                pl3 |= cov

    # labelled map over a dimmed diffuse backdrop
    rgb = diffuse.astype(np.float64) * 0.32
    for cat, m in masks.items():
        col = np.array(CAT_COLOURS.get(cat, (255, 255, 255)), np.float64)
        rgb[m] = rgb[m] * 0.25 + col * 0.75
    # excluded pixels: red, with a white outline so they read as "not edited"
    rgb[excluded] = rgb[excluded] * 0.20 + np.array([230, 40, 40]) * 0.80
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)
    # ring outline (pl0003 pixels are now included)
    ring = boundary(selected & pl3)
    ys, xs = np.nonzero(ring)
    for y, x in zip(ys[::2], xs[::2]):
        draw.point((int(x), int(y)), fill=(80, 160, 255))

    def label_at(mask, text, colour):
        if not mask.any():
            return
        ys, xs = np.nonzero(mask)
        x, y = int(np.median(xs)), int(np.median(ys))
        box = draw.textbbox((x, y), text)
        draw.rectangle([box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2],
                       fill=(0, 0, 0))
        draw.text((x, y), text, fill=colour)

    label_at(masks.get("fittings"), "fittings: buckle frame / hooks / badge",
             (200, 250, 255))
    label_at(masks.get("belt_buckle"), "belt buckle plate", (255, 200, 250))
    label_at(masks.get("holster_ring"), "holster ring", (255, 220, 160))
    if pl3.any() and (selected & pl3).any():
        label_at(selected & pl3, "pl0003 ring (now included)", (150, 200, 255))
    if excluded.any():
        label_at(excluded, "EXCLUDED em1300 / np00xx", (255, 90, 90))

    # legend strip
    legend_h = 118
    canvas = Image.new("RGB", (W, H + legend_h), (18, 19, 24))
    canvas.paste(img, (0, 0))
    d = ImageDraw.Draw(canvas)
    d.text((10, H + 6),
           "pl0000_tools_metal_c_ng  Inner_Recesses %d,%d %dx%d  "
           "mask %d px  excluded %d px"
           % (rect[0], rect[1], W, H, int(selected.sum()), int(excluded.sum())),
           fill=(235, 235, 235))
    x = 10
    for cat in ("fittings", "belt_buckle", "holster_ring"):
        col = CAT_COLOURS[cat]
        d.rectangle([x, H + 30, x + 16, H + 46], fill=col)
        d.text((x + 22, H + 32), "%s %d px" % (cat, per_cat.get(cat, 0)),
               fill=(220, 220, 220))
        x += 300
    d.rectangle([x, H + 30, x + 16, H + 46], fill=(230, 40, 40))
    d.text((x + 22, H + 32), "excluded %d px" % int(excluded.sum()),
           fill=(255, 150, 150))
    d.text((10, H + 58),
           "fittings = m_metal5 + m_metal__mt (buckle frame, clasp hooks, badge); "
           "belt_buckle = m_vest_metal*, holster_ring = m_ring__rm.",
           fill=(190, 190, 190))
    d.text((10, H + 76),
           "Tint: fittings (80,200,230), belt_buckle (230,60,200), "
           "holster_ring (255,150,30), alpha 0.75 over the original.",
           fill=(190, 190, 190))
    d.text((10, H + 94),
           "Red = pixels sampled by em1300/np00xx; they stay stock. "
           "Blue outline = pl0003 ring, now in the default mask.",
           fill=(190, 190, 190))
    canvas.save(out / "metal_mask_labelled.png")

    # diffuse vs spec side by side
    pair = Image.new("RGB", (W, H * 2 + 24), (18, 19, 24))
    pair.paste(Image.fromarray(diffuse), (0, 0))
    pair.paste(Image.fromarray(np.repeat(spec[..., None], 3, 2)), (0, H + 24))
    pd = ImageDraw.Draw(pair)
    pd.text((8, 6), "diffuse (slot 1)", fill=(255, 255, 255))
    pd.text((8, H + 30), "specular R (slot 0)  mean %.1f/255" % spec.mean(),
            fill=(255, 255, 255))
    pair.save(out / "metal_diffuse_vs_spec.png")

    decl_text = decompress_decl(
        "inner_recesses",
        "generated/decls/material/characters/pl/pl0000/model/texture/"
        "pl0000_tools_metal_c_ng.decl")
    decl = parse_decl(decl_text)
    keys = ["lppalbedoprogram", "diffusemap", "bumpmap", "specularmap",
            "powergloss", "newspecularscale", "specularfresnel",
            "envmapstrength", "envmapcharacterambientstrength",
            "envmapspecularstrength", "fresnel_reflection", "speculartint",
            "metalness", "usepowerfrommaterialmap", "materialtype"]
    decl_sub = {k: decl.get(k) for k in keys if k in decl}

    slot_stats = json.load(open(out / "summary.json"))["slot_stats"]
    # means over the selected mask
    def mean_rgb(arr):
        v = arr[selected]
        return [round(float(x), 2) for x in v.reshape(-1, v.shape[-1]).mean(0)] \
            if v.size else []

    rep = {
        "material": MAT, "atlas": ATLAS, "rect": list(rect),
        "categories": {c: per_cat.get(c, 0) for c in CAT_COLOURS},
        "mask_pixels": int(selected.sum()),
        "excluded_pixels": int(excluded.sum()),
        "excluded_by_user": excl_rows,
        "pl0003_ring_pixels": int((selected & pl3).sum()),
        "tint": TINT,
        "decl": decl_sub,
        "decl_full": decl_text,
        "slot_means_selected": {
            "diffuse_rgb": mean_rgb(diffuse),
            "spec_r": round(float(spec[selected].mean()), 2),
            "power_g": round(float(power[selected].mean()), 2),
            "normal_rgb": mean_rgb(normal),
        },
        "slot_stats": slot_stats,
    }
    (out / "metal_mask_report.json").write_text(json.dumps(rep, indent=1),
                                                encoding="utf-8")
    print(json.dumps({k: rep[k] for k in (
        "rect", "categories", "mask_pixels", "excluded_pixels",
        "pl0003_ring_pixels", "tint", "decl", "slot_means_selected")},
        indent=1))
    print("wrote", out / "metal_mask_labelled.png")
    print("wrote", out / "metal_diffuse_vs_spec.png")
    print("wrote", out / "metal_mask_report.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
