#!/usr/bin/env python3
"""Raincoat (long coat) outfit ``pl0020``: sheets, masks and round trip.

The outfit's own sheets are virtual textures:

    pl0020_coat_c_ng      common                     28800,17280 1920^2
    pl0020_head_c_ng      common                     26880,19200 1920^2
    pl0020_clothes_c_ng   every chapter atlas +       15 different rects,
                          modelviewer               1920^2 each

The coat sheet carries a **second albedo plane**: every page has seven non-zero
segment lengths (segments 0-6), and slot 3 (segment 4) decodes to an albedo that
correlates 0.80-0.98 with the dry albedo in slot 1.  The decl names it as the
second layer:

    diffusemap   pl0020_Coat_dry_C_NG     (dry)
    diffusemap2  pl0020_Coat_C_NG         (the wet/second layer)
    bumpmap2     pl0020_Coat_N_NG
    specularmap2 pl0020_Coat_S_NG
    sparebumpmap2 pl0020_coat_detail_dt   (a real .bimage, tiled detail)

with ``lppalbedocharacterwithspec_wetblend`` and ``rainwetcolorscale``.  The
clothes and head sheets have flat extra planes (slot 3 is a constant fill), so
their atlas diffuse is the whole albedo.

Masks are built from the pl0020 mesh only (the outfit's own submeshes); the
pl0017 mesh samples the head and clothes sheets too, and its coverage is
reported separately so an edit can exclude the pixels it shares.
"""
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402

from PIL import Image  # noqa: E402

COAT = "characters/pl/pl0020/model/texture/pl0020_coat_c_ng"
HEAD = "characters/pl/pl0020/model/texture/pl0020_head_c_ng"
CLOTHES = "characters/pl/pl0020/model/texture/pl0020_clothes_c_ng"
CORNEAC = "characters/pl/pl0020/model/texture/pl0020_eye_cornea_c_ng"

# sheet -> display order of categories and the submesh each category covers
SHEETS = {
    COAT: {
        "short": "pl0020_coat_c_ng",
        "label": "long coat",
        "categories": ["coat_body", "coat_sym", "coat_front", "coat_buttons"],
        "submeshes": {
            "m_coatb__clt01": "coat_body",
            "m_sym_coat__clt02": "coat_sym",
            # m_coat_button is the buttoned front panel (one 5,972-triangle
            # part, 14.8 x 63.9 x 29.3 units) plus 19 small parts (the
            # buttons, loops and keepers); split by 3D part.
            "m_coat_button": "coat_buttons",
        },
        # submeshes split by 3D-connected part: large part -> coat_front,
        # small parts -> coat_buttons
        "split_parts": {"m_coat_button": ("coat_front", "coat_buttons", 6.0)},
        "atlas": "common",
    },
    HEAD: {
        "short": "pl0020_head_c_ng",
        "label": "long-coat head",
        "categories": ["head"],
        "submeshes": {"m_mouth3": "head"},
        "atlas": "common",
    },
    CLOTHES: {
        "short": "pl0020_clothes_c_ng",
        "label": "trousers",
        "categories": ["pants"],
        "submeshes": {"m_pants": "pants"},
        "atlas": "Losing_Grip_on_Ourselves",
    },
}

CATEGORY_COLOURS = {
    "coat_body": (56, 108, 220),
    "coat_sym": (220, 64, 48),
    "coat_front": (232, 120, 32),
    "coat_buttons": (240, 196, 48),
    "head": (60, 190, 90),
    "pants": (176, 72, 200),
    "pl0017_shirt": (232, 120, 32),
    "pl0017_pants": (150, 158, 170),
    "pl0017_arm": (200, 96, 220),
    "pl0017_face": (255, 150, 40),
    "both": (240, 196, 48),
    "pl0020_only": (60, 190, 90),
    "pl0017_only": (220, 64, 48),
}

# pl0017 submesh -> sharing label, per sheet
PL0017_SHARE = {
    CLOTHES: {
        "m_shirt": "pl0017_shirt",
        "m_pants__nv": "pl0017_pants",
        "m_r_shrit_arm__na": "pl0017_arm",
    },
    HEAD: {"m_face": "pl0017_face"},
}


def norm(name):
    return A.norm(name)


@lru_cache(maxsize=None)
def character_mesh(cid):
    """Parsed submeshes of a character's default mesh (packages, cached)."""
    res = "generated/nextgen/characters/pl/%s/model/%s_ng.bmd6model" % (cid, cid)
    return A.load_mesh(resource=res)


def submeshes_for(material, subs):
    return [s for s in subs if norm(s.material) == norm(material)]


def sheet_masks(material, width, height, subs=None):
    """{category: bool mask}, label image and id->name for one sheet.

    Only the pl0020 mesh is used.  Triangles are labelled by their submesh's
    category; a submesh listed in ``split_parts`` is first split into its
    3D-connected parts and the large parts and small parts get separate
    categories (the coat front panel vs the buttons on it).
    """
    material = norm(material)
    info = SHEETS[material]
    subs = subs if subs is not None else character_mesh("pl0020")
    labels_img = np.zeros((height, width), np.uint8)
    key_to_id = {}
    nxt = 1

    def cat_id(cat):
        nonlocal nxt
        if cat not in key_to_id:
            key_to_id[cat] = nxt
            nxt += 1
        return key_to_id[cat]

    for sub in submeshes_for(material, subs):
        name = (sub.name or "").lower()
        cat = info["submeshes"].get(name, "other")
        split = info.get("split_parts", {}).get(name)
        if split:
            big_cat, small_cat, threshold = split
            tris, tri_comp, stats = A.components_3d(sub)
            labels = []
            for ti in range(len(tris)):
                st = stats[tri_comp[ti]]
                labels.append(big_cat if max(st["dims"]) >= threshold
                              else small_cat)
        else:
            tris = list(sub.triangles())
            labels = [cat] * len(tris)
        part, part_ids = A.rasterise_labels(tris, sub, labels, width, height)
        for pid, part_name in part_ids.items():
            labels_img[part == pid] = cat_id(part_name)
    masks = {name: labels_img == cid for name, cid in key_to_id.items()}
    return masks, labels_img, {v: k for k, v in key_to_id.items()}


def union_mask(material, width, height, categories=None, subs=None):
    masks, label, ids = sheet_masks(material, width, height, subs=subs)
    cats = categories or SHEETS[norm(material)]["categories"]
    out = np.zeros((height, width), bool)
    for c in cats:
        if c not in masks:
            raise KeyError("no %s island on %s (have %s)" % (
                c, material, sorted(masks)))
        out |= masks[c]
    return out, masks, label, ids


def mask_for_rect(material, rect, categories, subs=None):
    """Installer-shaped mask: (bool mask, info) for one raincoat sheet."""
    material = norm(material)
    W, H = int(rect[2]), int(rect[3])
    mask, masks, _label, _ids = union_mask(material, W, H, categories,
                                           subs=subs)
    per = {c: int(masks[c].sum()) for c in categories if c in masks}
    info = {"material": material, "rect": list(rect),
            "categories": list(categories),
            "selected_pixels": int(mask.sum()),
            "per_category": per, "mask_pixels": int(mask.sum()),
            "family": "raincoat"}
    return mask, info


def sharing(material, width, height):
    """pl0020 vs pl0017 coverage on one sheet.

    Returns (both, pl0020_only, pl0017_only, per-submesh masks).
    """
    material = norm(material)
    own, masks, _label, _ids = union_mask(material, width, height)
    other = np.zeros((height, width), bool)
    per_user = {}
    subs17 = submeshes_for(material, character_mesh("pl0017"))
    for sub in subs17:
        label = PL0017_SHARE.get(material, {}).get((sub.name or "").lower(),
                                                  "pl0017_other")
        tris = list(sub.triangles())
        part, _ids = A.rasterise_labels(tris, sub, ["x"] * len(tris),
                                        width, height)
        cov = part > 0
        per_user[sub.name] = int(cov.sum())
        other |= cov
    return own & other, own & ~other, other & ~own, per_user, masks


def colourise_labels(label, id_to_name, palette=None):
    palette = palette or CATEGORY_COLOURS
    rgb = np.zeros(label.shape + (3,), np.uint8)
    for cid, name in id_to_name.items():
        rgb[label == cid] = palette.get(name, (110, 110, 110))
    return rgb


def save_island(rgb, categories, path, row=26, palette=None):
    """Category map with a colour key underneath."""
    palette = palette or CATEGORY_COLOURS
    from PIL import ImageDraw
    img = Image.fromarray(rgb)
    rows = max(1, (len(categories) + 3) // 4)
    out = Image.new("RGB", (img.width, img.height + row * rows), (0, 0, 0))
    out.paste(img, (0, 0))
    draw = ImageDraw.Draw(out)
    y, x = img.height + 4, 4
    for cat in categories:
        col = palette.get(cat, (255, 255, 255))
        if x + 300 > out.width:
            x, y = 4, y + row
        draw.rectangle([x, y, x + 18, y + 18], fill=col)
        draw.text((x + 24, y + 3), cat, fill=(235, 235, 235))
        x += 300
    out.save(path)


def rects_of(material):
    """{atlas: rect} for every atlas that holds the material."""
    vmtr = A.load_vmtr()
    material = norm(material)
    return {atlas: (r[material]["x"], r[material]["y"],
                    r[material]["w"], r[material]["h"])
            for atlas, r in vmtr.items() if material in r}


def page_rect_area(mip, rect, px, py):
    """Page-local box [x0,x1)x[y0,y1) covered by the rect at this mip.

    ``M._page_window`` gives the slot's top-left in rect-local mip texels, so
    the rect occupies page-local columns ``max(0, -x0) .. min(PAGE, W - x0)``.
    """
    x0, y0 = M._page_window(rect, mip, px, py)
    w = -(-rect[2] // (1 << mip))
    h = -(-rect[3] // (1 << mip))
    return (max(0, -x0), min(M.vb.PAGE, w - x0),
            max(0, -y0), min(M.vb.PAGE, h - y0))


def decode_rect_slot(atlas, rect, mip, slot, emu=None):
    """Decode one rect's chosen decoder slot (0-5) at ``mip``.

    Slot 1 is the YCoCg diffuse (use ``acc_mod.decode_rect_rgb`` for RGB); slot 3
    is the coat's second albedo plane.
    """
    import vt_extract
    import tew_page_emu
    rx, ry, rw, rh = [int(v) for v in rect]
    idx = M.atlas_index(atlas)
    lookup = vt_extract.mip_lookup(idx, mip)
    px0, px1, py0, py1 = vt_extract.page_range(rx, ry, rw, rh, mip)
    n = vt_extract.PAGE_PX - 2 * vt_extract.BORDER
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    mosaic = np.zeros((npy * n, npx * n, 4), np.uint8)
    missing = 0
    own = emu is None
    emu = emu or tew_page_emu.Emu(str(config.EXE))
    if own:
        emu.init_statics()
    pages = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    with open(pages, "rb") as fh:
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                ent = lookup.get((px, py))
                if ent is None:
                    missing += 1
                    continue
                off, size = ent
                fh.seek(off)
                out = emu.decode_page(fh.read(size))
                a = np.frombuffer(out, np.uint8).reshape(
                    6, vt_extract.PAGE_PX, vt_extract.PAGE_PX, 4)
                core = a[slot,
                         vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER,
                         vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER]
                Y0, X0 = (py - py0) * n, (px - px0) * n
                mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    return mosaic[cy:cy + oh, cx:cx + ow], missing


def outside_rect_delta(orig_rec, patched_rec, mip, rect, px, py, emu):
    """max |slot-1 delta| outside the rect's own page area (0 if none)."""
    a = np.frombuffer(emu.decode_page(orig_rec), np.uint8).reshape(
        6, M.vb.PAGE, M.vb.PAGE, 4)[1]
    b = np.frombuffer(emu.decode_page(patched_rec), np.uint8).reshape(
        6, M.vb.PAGE, M.vb.PAGE, 4)[1]
    x0, x1, y0, y1 = page_rect_area(mip, rect, px, py)
    inside = np.zeros((M.vb.PAGE, M.vb.PAGE), bool)
    inside[y0:y1, x0:x1] = True
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    outside = d[~inside]
    return (int(outside.max()) if outside.size else 0,
            int((d.max(2) > 0).sum()))
