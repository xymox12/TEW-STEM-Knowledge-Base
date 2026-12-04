#!/usr/bin/env python3
"""Accessory mod plumbing: masks, mip chains, page slots, atlas decode.

This module is used by ``export_accessories.py`` and ``install_mod.py``.  It
implements the 2026-11-22 decisions:

* a mask is built from Sebastian's UV islands and, by default, pixels also
  sampled by a non-Sebastian character are removed;
* masked mips are filtered per layer (premultiplied), so the mod colour cannot
  bleed outside the mask at lower mips;
* a page is always rebuilt on top of the decoded original page: only pixels
  inside the rect *and* the mask change, everything else (including the 4-texel
  border and a co-tenant rect on a shared page) keeps the original value.

Nothing here writes a game file.
"""
import json
import math
import os
import struct
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import vt_extract  # noqa: E402
import tew_page_emu  # noqa: E402
import vt_page_builder as vb  # noqa: E402

# Characters whose use of the shared record is accepted (Sebastian variants).
# pl0003-pl0005 are Sebastian's own gore/damage pieces, not another character;
# pl0003 samples the holster ring.  Anything else is excluded from the mask by
# default (decision 2).
SEBASTIAN_IDS = {"pl0000", "pl0003", "pl0004", "pl0005", "pl0006", "pl0007",
                 "pl0009", "pl0017", "pl0018", "pl0020", "pl0220", "pl0301"}
# DLC2 ghost decls set virtualmaterial to the clean records; they are listed in
# the manifest but have no separate mesh coverage.
GHOST_ALIAS_MATERIALS = {
    "characters/pl/pl0000/model/texture/pl0000_tools_ghost_c_ng":
        A.TOOLS_C,
    "characters/pl/pl0000/model/texture/pl0000_tools_metal_ghost_c_ng":
        A.TOOLS_METAL,
}

MIPS = 7


# ---------------------------------------------------------------------------
def sha256_file(path, chunk=1 << 22):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def user_groups(material, report=None):
    """(allowed, excluded) user rows for a material."""
    users = A.users_of_material(material, report)
    allowed, excluded = [], []
    for u in users:
        cid = (u.get("id") or "").lower()
        if cid in SEBASTIAN_IDS:
            allowed.append(u)
        else:
            excluded.append(u)
    return allowed, excluded


def _coverage_of_user(material, W, H, user):
    subs = A.load_mesh_for_user(user)
    if subs is None:
        return None, 0
    cov = np.zeros((H, W), bool)
    used = 0
    for sub in subs:
        if A.norm(sub.material) != A.norm(material):
            continue
        used += 1
        tris = list(sub.triangles())
        part, _ids = A.rasterise_labels(tris, sub, ["x"] * len(tris), W, H)
        cov |= part > 0
    return cov, used


def accessory_mask_for_rect(material, rect, categories, include_other=False,
                            report=None, subs=None):
    material = A.norm(material)
    W, H = int(rect[2]), int(rect[3])
    masks, _label, _ids = A.accessory_masks(material, W, H, subs=subs)
    selected = np.zeros((H, W), bool)
    per_category = {}
    for c in categories:
        if c not in masks:
            raise ValueError("no mask for category %r on %s" % (c, material))
        per_category[c] = int(masks[c].sum())
        selected |= masks[c]
    info = {
        "material": material,
        "rect": list(rect),
        "categories": list(categories),
        "selected_pixels": int(selected.sum()),
        "per_category": per_category,
        "include_other": bool(include_other),
        "excluded": {},
        "excluded_total": 0,
    }
    if not include_other:
        allowed, excluded_users = user_groups(material, report)
        info["allowed_users"] = [u["id"] + "/" + u["mesh"] for u in allowed]
        union = np.zeros((H, W), bool)
        for u in excluded_users:
            cov, used = _coverage_of_user(material, W, H, u)
            if cov is None:
                info["excluded"][u["id"] + "/" + u["mesh"]] = {
                    "pixels": None, "reason": "mesh not loaded"}
                continue
            n = int((selected & cov).sum())
            info["excluded"][u["id"] + "/" + u["mesh"]] = {
                "pixels": n, "coverage_pixels": int(cov.sum()),
                "submeshes": used}
            union |= cov
        removed = selected & union
        info["excluded_total"] = int(removed.sum())
        selected &= ~union
    info["mask_pixels"] = int(selected.sum())
    return selected, info


# ---------------------------------------------------------------------------
def _down2(a):
    h, w = a.shape[:2]
    h2, w2 = max(1, h // 2), max(1, w // 2)
    a = a[:h2 * 2, :w2 * 2]
    return a.reshape(h2, 2, w2, 2, -1).mean(axis=(1, 3))


def build_masked_mips(source_rgb, mask, size=None, mips=MIPS, rect=None):
    """Atlas-aligned layered mip chain for a mod layer and a mask.

    The page geometry addresses mip texel ``i`` at atlas coordinate
    ``(rect[0] >> mip) + i`` (``vt_page_builder.page_range_mip``), so the mask
    and mod average must be taken over blocks aligned to the atlas, not to the
    rect origin.  When the rect origin is not a multiple of ``2**mip`` (the
    metal rect starts at y=10080, so mip 6 is shifted by 32 full-res texels)
    the old rect-aligned chain was offset by up to half a texel; that let the
    edit reach the texel shared with a neighbour rect and made the page mask
    placement wrong.

    Every block is padded with mask 0 outside the rect, and a mip texel is
    edited only when its whole block is inside the mask (conservative), so no
    partially covered block can carry an edited colour into a shared texel.
    """
    from PIL import Image
    W, H = size if size else (mask.shape[1], mask.shape[0])
    rx, ry = (int(rect[0]), int(rect[1])) if rect else (0, 0)
    src = Image.fromarray(np.ascontiguousarray(source_rgb, dtype=np.uint8),
                          "RGB")
    if src.size != (W, H):
        src = src.resize((W, H), Image.LANCZOS)
    rgb = np.array(src, dtype=np.float64)
    m = np.asarray(mask, dtype=np.float64)[..., None]
    if m.shape[:2] != (H, W):
        raise ValueError("mask %s does not match rect %s" % (m.shape[:2], (W, H)))
    mod = rgb * m
    rgbs, masks = [], []
    for mip in range(mips):
        step = 1 << mip
        ow, oh = -(-W // step), -(-H // step)
        # atlas-aligned block origin, in rect-local full-res texels
        ox = (rx >> mip) * step - rx
        oy = (ry >> mip) * step - ry
        left, top = max(0, -ox), max(0, -oy)
        end_x, end_y = ox + ow * step, oy + oh * step
        right, bottom = max(0, end_x - W), max(0, end_y - H)
        pad = ((top, bottom), (left, right), (0, 0))
        mp = np.pad(mod, pad)
        mm = np.pad(m, pad)
        x0, y0 = ox + left, oy + top
        mb = mm[y0:y0 + oh * step, x0:x0 + ow * step]
        modb = mp[y0:y0 + oh * step, x0:x0 + ow * step]
        mb = mb.reshape(oh, step, ow, step, 1).mean(axis=(1, 3))
        modb = modb.reshape(oh, step, ow, step, 3).mean(axis=(1, 3))
        part = modb / np.maximum(mb, 1e-6)
        rgbs.append(np.clip(np.rint(part), 0, 255).astype(np.uint8))
        # mip 0 is the exact mask; coarser mips need the whole block inside
        masks.append(mb[..., 0] >= (0.999 if mip else 0.5))
    return rgbs, masks


def build_source_mips(source_rgb, size, mips=MIPS):
    from PIL import Image
    W, H = size
    src = Image.fromarray(np.ascontiguousarray(source_rgb, dtype=np.uint8), "RGB")
    if src.size != (W, H):
        src = src.resize((W, H), Image.LANCZOS)
    out = [np.array(src, dtype=np.uint8)]
    for _ in range(1, mips):
        w = max(1, -(-out[-1].shape[1] // 2))
        h = max(1, -(-out[-1].shape[0] // 2))
        out.append(np.array(Image.fromarray(out[-1]).resize((w, h), Image.BOX),
                            dtype=np.uint8))
    return out


# ---------------------------------------------------------------------------
_INDEX_CACHE = {}


def atlas_index(atlas):
    if atlas not in _INDEX_CACHE:
        pages = str(config.VT_DIR / (atlas + "_vmtr.pages"))
        idx, _ = vt_extract.load_or_build_index(pages, str(config.VT_INDEX),
                                               atlas, progress=False)
        _INDEX_CACHE[atlas] = idx
    return _INDEX_CACHE[atlas]


def decode_rect_rgb(atlas, rect, mip, emu=None):
    """Decode one rect's diffuse plane (slot 1) at ``mip``."""
    rx, ry, rw, rh = [int(v) for v in rect]
    idx = atlas_index(atlas)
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
                core = a[1, vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER,
                         vt_extract.BORDER:vt_extract.PAGE_PX - vt_extract.BORDER]
                Y0, X0 = (py - py0) * n, (px - px0) * n
                mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    sl = mosaic[cy:cy + oh, cx:cx + ow]
    return vt_extract.make_diffuse(sl), missing


# ---------------------------------------------------------------------------
def _page_window(rect, mip, px, py):
    """(x0,y0) top-left of the 128 page window in rect-local mip coords."""
    x0 = px * vb.CORE - vb.BORDER - (rect[0] >> mip)
    y0 = py * vb.CORE - vb.BORDER - (rect[1] >> mip)
    return x0, y0


def page_from_source(src_mip, mip, px, py, rect):
    """Full 128x128 slot from the source art at this mip (rect-edge clamp)."""
    x0, y0 = _page_window(rect, mip, px, py)
    H, W = src_mip.shape[:2]
    xs = np.arange(vb.PAGE)
    ys = np.arange(vb.PAGE)
    lx = np.clip(x0 + xs, 0, W - 1)
    ly = np.clip(y0 + ys, 0, H - 1)
    slot = np.zeros((vb.PAGE, vb.PAGE, 4), np.uint8)
    yc = vb.rgb_to_ycocg(src_mip[np.ix_(ly, lx)])
    slot[...] = yc
    return slot


def page_slot_from_source(orig_slot1, mod_rgb_mip, mask_mip, mip, px, py,
                          rect):
    """Copy ``orig_slot1`` and replace masked pixels inside the rect."""
    slot = np.array(orig_slot1, dtype=np.uint8, copy=True)
    x0, y0 = _page_window(rect, mip, px, py)
    H, W = mask_mip.shape
    xs = np.arange(vb.PAGE)
    ys = np.arange(vb.PAGE)
    lx = x0 + xs
    ly = y0 + ys
    vx = (lx >= 0) & (lx < W)
    vy = (ly >= 0) & (ly < H)
    if not vx.any() or not vy.any():
        return slot, 0
    sub_mask = mask_mip[np.ix_(ly[vy], lx[vx])]
    if not sub_mask.any():
        return slot, 0
    sub_rgb = mod_rgb_mip[np.ix_(ly[vy], lx[vx])]
    sub_yc = vb.rgb_to_ycocg(sub_rgb)
    target = slot[np.ix_(ys[vy], xs[vx])]
    target[sub_mask] = sub_yc[sub_mask]
    slot[np.ix_(ys[vy], xs[vx])] = target
    return slot, int(sub_mask.sum())


def page_slot3_from_source(orig_rgb, mod_rgb_mip, mask_mip, mip, px, py, rect):
    """Copy the decoded slot 3 RGB page and replace masked pixels."""
    slot = np.array(orig_rgb, dtype=np.uint8, copy=True)
    x0, y0 = _page_window(rect, mip, px, py)
    H, W = mask_mip.shape
    xs = np.arange(vb.PAGE)
    ys = np.arange(vb.PAGE)
    lx = x0 + xs
    ly = y0 + ys
    vx = (lx >= 0) & (lx < W)
    vy = (ly >= 0) & (ly < H)
    if not vx.any() or not vy.any():
        return slot, 0
    sub_mask = mask_mip[np.ix_(ly[vy], lx[vx])]
    if not sub_mask.any():
        return slot, 0
    sub_rgb = mod_rgb_mip[np.ix_(ly[vy], lx[vx])]
    target = slot[np.ix_(ys[vy], xs[vx])]
    target[sub_mask] = sub_rgb[sub_mask]
    slot[np.ix_(ys[vy], xs[vx])] = target
    return slot, int(sub_mask.sum())


def page_slot_from_tile(atlas, rec, tile, qp, emu):
    """Decode a record whose diffuse segment has been replaced by ``tile``."""
    import patch_vt_pages as P
    body = P.rebuild_diffuse_record(rec, tile, qp)
    out = emu.decode_page(body)
    return np.frombuffer(out, np.uint8).reshape(
        6, vb.PAGE, vb.PAGE, 4)[1]


def encode_slot(slot, qp, huff, base_tables):
    import tew_page_encoder as enc
    seg, _bits = enc.encode_slot(slot, qp, huff, base_tables)
    return seg


def encode_slot3(rgb, qp, huff, base_tables):
    import tew_page_encoder as enc
    seg, _bits = enc.encode_slot3(rgb, qp, huff, base_tables)
    return seg


def load_tile(tile_dir, mip, px, py):
    path = os.path.join(tile_dir, "mip%d_x%d_y%d.jxr" % (mip, px, py))
    if not os.path.isfile(path):
        return None
    data = open(path, "rb").read()
    return data or None


def build_edit(mat, rect, source_rgb, mask, categories=None, tiles=None,
               report=None, source2=None, mask2=None, promote_constant=False):
    """Prepare one edit: rect, masked mip chain and optional prebuilt tiles.

    ``source2`` is the second albedo layer (segment 4 / decoder slot 3, the
    coat's wet layer).  It is a plain RGB target and uses the same rect; its
    mask defaults to ``mask``.
    """
    W, H = int(rect[2]), int(rect[3])
    if source_rgb is not None:
        mods, masks = build_masked_mips(source_rgb, mask, size=(W, H),
                                        rect=rect)
    else:
        mods, masks = None, None
    if source2 is not None:
        mask2 = mask if mask2 is None else mask2
        mods2, masks2 = build_masked_mips(source2, mask2, size=(W, H),
                                          rect=rect)
    else:
        mods2, masks2 = None, None
    srcs = build_source_mips(source_rgb, (W, H)) if source_rgb is not None else None
    return {
        "material": A.norm(mat), "rect": tuple(int(v) for v in rect),
        "categories": list(categories or []), "source": source_rgb,
        "mask": mask, "mods": mods, "masks": masks, "tiles": tiles,
        "report": report or {},
        "source2": source2, "mask2": mask2, "mods2": mods2, "masks2": masks2,
        "srcs": srcs, "promote_constant": bool(promote_constant),
    }


def build_atlas(atlas, edits, qp, huff, base_tables, emu=None,
                allow_overlap=False, overlap_pages=None):
    """Return (replacements, recs, stats) for one atlas.

    ``replacements`` maps old record offset -> new full record bytes.  A page
    covered by exactly one prebuilt tile keeps that tile byte-for-byte; every
    other page starts from the decoded original slot and changes only masked
    pixels inside each edit's rect.

    ``overlap_pages`` lists specific ``(mip, px, py)`` pages that must keep the
    neighbour instead of a composite: a single prebuilt tile is used directly
    (so the co-tenant stays byte-identical to its tile) and otherwise the
    original record is left untouched.  ``allow_overlap`` applies the same rule
    to every page shared by more than one edit.  Neither is the default.
    """
    import patch_vt_pages as P
    recs, by = page_records(atlas)
    own = emu is None
    emu = emu or tew_page_emu.Emu(str(config.EXE))
    if own:
        emu.init_statics()
    overlap = set(overlap_pages or ())
    by_key = {}
    for e in edits:
        for key in vb.pages(e["rect"]):
            by_key.setdefault(key, []).append(e)
    replacements = {}
    stats = {"atlas": atlas, "pages": 0, "direct_tiles": 0, "encoded": 0,
             "skipped_no_segment": 0, "shared_pages": 0, "masked_pixels": 0,
             "overlap_pages": 0, "overlap_skipped": 0, "second_pages": 0,
             "second_pixels": 0, "promoted_pages": 0,
             "rects": sorted({tuple(e["rect"]) for e in edits})}
    for key in sorted(by_key):
        eds = by_key[key]
        rec = by.get(key)
        if rec is None:
            continue
        rec_bytes = read_record(atlas, rec)
        if struct.unpack_from(">H", rec_bytes, 0x28 + 0x0A)[0] == 0:
            promoter = next((e for e in eds if e.get("promote_constant")
                             and e.get("srcs") is not None), None)
            if promoter is None:
                stats["skipped_no_segment"] += 1
                continue
            # constant page: fill the whole 128x128 slot from the source art
            # (rect-edge clamped) and add segment 0 to the record
            mip, px, py = key
            slot = page_from_source(promoter["srcs"][mip], mip, px, py,
                                    promoter["rect"])
            seg0 = encode_slot(slot, qp, huff, base_tables)
            replacements[rec["off"]] = P.rebuild_segments_record(
                rec_bytes, {0: seg0}, qp=qp, qp_bytes=(0, 1))
            stats["promoted_pages"] += 1
            stats["encoded"] += 1
            continue
        mip, px, py = key
        if len(eds) > 1:
            stats["shared_pages"] += 1
        if key in overlap or (allow_overlap and len(eds) > 1):
            stats["overlap_pages"] += 1
            tiles = [e for e in eds if e.get("tiles")]
            tile = None
            if len(tiles) == 1:
                tile = load_tile(tiles[0]["tiles"], mip, px, py)
            if tile is not None:
                replacements[rec["off"]] = P.rebuild_diffuse_record(
                    rec_bytes, tile, qp)
                stats["direct_tiles"] += 1
            else:
                stats["overlap_skipped"] += 1
            continue
        if len(eds) == 1 and eds[0].get("tiles"):
            tile = load_tile(eds[0]["tiles"], mip, px, py)
            if tile is None:
                stats["skipped_no_segment"] += 1
                continue
            replacements[rec["off"]] = P.rebuild_diffuse_record(
                rec_bytes, tile, qp)
            stats["direct_tiles"] += 1
            continue
        # Start from the original decoded slot; prebuilt tiles replace it,
        # source edits overlay their masked pixels.
        page = np.frombuffer(emu.decode_page(rec_bytes), np.uint8).reshape(
            6, vb.PAGE, vb.PAGE, 4)
        slot = np.array(page[1], dtype=np.uint8, copy=True)
        for e in eds:
            if not e.get("tiles"):
                continue
            tile = load_tile(e["tiles"], mip, px, py)
            if tile is None:
                continue
            slot = page_slot_from_tile(atlas, rec_bytes, tile, qp, emu)
        for e in eds:
            if e.get("source") is None:
                continue
            slot, n = page_slot_from_source(slot, e["mods"][mip],
                                            e["masks"][mip], mip, px, py,
                                            e["rect"])
            stats["masked_pixels"] += n
        seg0 = encode_slot(slot, qp, huff, base_tables)
        layer2 = [e for e in eds if e.get("source2") is not None]
        if not layer2:
            replacements[rec["off"]] = P.rebuild_diffuse_record(
                rec_bytes, seg0, qp)
            stats["encoded"] += 1
            continue
        # second albedo (segment 4 / decoder slot 3): compose in RGB, then
        # re-encode with the slot-3 colour convention and set QP byte 5
        slot3 = np.array(page[3][..., :3], dtype=np.uint8, copy=True)
        for e in layer2:
            slot3, n3 = page_slot3_from_source(
                slot3, e["mods2"][mip], e["masks2"][mip], mip, px, py,
                e["rect"])
            stats["second_pixels"] += n3
        seg4 = encode_slot3(slot3, qp, huff, base_tables)
        replacements[rec["off"]] = P.rebuild_segments_record(
            rec_bytes, {0: seg0, 4: seg4}, qp=qp, qp_bytes=(0, 1, 4))
        stats["encoded"] += 1
        stats["second_pages"] += 1
    stats["pages"] = len(replacements)
    return replacements, recs, stats


def stitch_from_replacements(atlas, recs, replacements, rect, mip, emu=None):
    """Decode a rect at ``mip`` using replacement records where present."""
    import patch_vt_pages as P
    by = P.page_map(recs)
    rx, ry, rw, rh = rect
    px0, px1, py0, py1 = vb.page_range_mip(mip, rect)
    n = vb.CORE
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    mosaic = np.zeros((npy * n, npx * n, 4), np.uint8)
    own = emu is None
    emu = emu or tew_page_emu.Emu(str(config.EXE))
    if own:
        emu.init_statics()
    for py in range(py0, py1 + 1):
        for px in range(px0, px1 + 1):
            r = by.get((mip, px, py))
            if r is None:
                continue
            data = replacements.get(r["off"])
            if data is None:
                data = read_record(atlas, r)
            out = emu.decode_page(data)
            a = np.frombuffer(out, np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)
            core = a[1, vb.BORDER:vb.PAGE - vb.BORDER,
                     vb.BORDER:vb.PAGE - vb.BORDER]
            Y0, X0 = (py - py0) * n, (px - px0) * n
            mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    return vt_extract.make_diffuse(mosaic[cy:cy + oh, cx:cx + ow])


def stitch_slot3_from_replacements(atlas, recs, replacements, rect, mip,
                                   emu=None):
    """Decode a rect's segment-4/second-albedo slot 3 RGB at ``mip``."""
    import patch_vt_pages as P
    by = P.page_map(recs)
    rx, ry, rw, rh = rect
    px0, px1, py0, py1 = vb.page_range_mip(mip, rect)
    n = vb.CORE
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    mosaic = np.zeros((npy * n, npx * n, 3), np.uint8)
    own = emu is None
    emu = emu or tew_page_emu.Emu(str(config.EXE))
    if own:
        emu.init_statics()
    for py in range(py0, py1 + 1):
        for px in range(px0, px1 + 1):
            r = by.get((mip, px, py))
            if r is None:
                continue
            data = replacements.get(r["off"])
            if data is None:
                data = read_record(atlas, r)
            out = emu.decode_page(data)
            a = np.frombuffer(out, np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)
            core = a[3, vb.BORDER:vb.PAGE - vb.BORDER,
                     vb.BORDER:vb.PAGE - vb.BORDER, :3]
            Y0, X0 = (py - py0) * n, (px - px0) * n
            mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    return mosaic[cy:cy + oh, cx:cx + ow]


# ---------------------------------------------------------------------------
def page_keys(rect, allow_partial=True):
    return vb.pages(rect)


def page_records(atlas):
    import patch_vt_pages as P
    recs = P.load_records(str(config.VT_DIR / (atlas + "_vmtr.pages")))
    return recs, P.page_map(recs)


def read_record(atlas, rec):
    with open(str(config.VT_DIR / (atlas + "_vmtr.pages")), "rb") as f:
        f.seek(rec["off"])
        return f.read(rec["size"])


# ---------------------------------------------------------------------------
def page_owner_rects(rects, mip, px, py):
    """Rects whose page range includes (mip,px,py)."""
    out = []
    for r in rects:
        x0, x1, y0, y1 = vb.page_range_mip(mip, r)
        if x0 <= px <= x1 and y0 <= py <= y1:
            out.append(tuple(r))
    return out


def rect_local_bbox(rect, mip):
    return (rect[0] >> mip, rect[1] >> mip,
            -(-rect[2] // (1 << mip)), -(-rect[3] // (1 << mip)))
