#!/usr/bin/env python3
"""Locate the shared-page neighbour differences and separate tint from encoder error.

For every neighbour rect that shares a page with an accessory edit this decodes
the patched atlas and the original atlas at each shared mip, finds the largest
difference, and maps that pixel back to the accessory mask:

* ``inside_mip_mask`` / ``mask_edge_dist`` -- is the pixel inside the accessory
  mask at that mip, and how far is it from the mask edge (texels);
* ``rect_edge_dist`` -- distance from the accessory rect border, i.e. the edge
  that faces the neighbour on a shared page;
* ``fullres_block_any`` / ``fullres_block_all`` -- whether the corresponding
  full-resolution block is partly / fully inside the accessory mask.

The same measurement is repeated on an unedited build (the accessory sources
are the unedited rect exports) so a large tinted delta can be attributed to
tint bleed or to the page re-encode.

The clothes co-tenant on the shared tools/clothes page is handled separately:
the patched page is compared with the clothes-tile-only page outside the tools
mask, exactly as ``install_mod.verify_rects`` does.

Read-only.  Usage:
    python scripts\\diagnose_neighbours.py --profile profiles\\accessories_tint.example.json ^
        --build <work>\\accessory_install\\build ^
        --compare-profile profiles\\accessories_roundtrip.example.json ^
        --compare-build <work>\\accessory_install\\roundtrip_build
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402
import install_mod as I  # noqa: E402
import patch_vt_pages as P  # noqa: E402
import tew_page_emu  # noqa: E402
import vt_page_builder as vb  # noqa: E402


def decode_rect_file(path, by, rect, mip, emu):
    """Decode a rect at ``mip`` from a ``.pages`` file and its page map."""
    px0, px1, py0, py1 = vb.page_range_mip(mip, rect)
    n = vb.CORE
    mosaic = np.zeros(((py1 - py0 + 1) * n, (px1 - px0 + 1) * n, 4), np.uint8)
    with open(path, "rb") as f:
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                r = by.get((mip, px, py))
                if r is None:
                    continue
                f.seek(r["off"])
                out = emu.decode_page(f.read(r["size"]))
                a = np.frombuffer(out, np.uint8).reshape(
                    6, vb.PAGE, vb.PAGE, 4)
                core = a[1, vb.BORDER:vb.PAGE - vb.BORDER,
                         vb.BORDER:vb.PAGE - vb.BORDER]
                Y0, X0 = (py - py0) * n, (px - px0) * n
                mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rect[2] // (1 << mip)), -(-rect[3] // (1 << mip))
    cx, cy = (rect[0] >> mip) - px0 * n, (rect[1] >> mip) - py0 * n
    import vt_extract
    return vt_extract.make_diffuse(mosaic[cy:cy + oh, cx:cx + ow])


def edge_distance(mask, y, x, radius=96):
    """(inside, distance to nearest opposite mask pixel) around (y, x)."""
    h, w = mask.shape
    if not (0 <= y < h and 0 <= x < w):
        return None, None
    y0, y1 = max(0, y - radius), min(h, y + radius + 1)
    x0, x1 = max(0, x - radius), min(w, x + radius + 1)
    sub = mask[y0:y1, x0:x1]
    inside = bool(sub[y - y0, x - x0])
    target = np.argwhere(~sub) if inside else np.argwhere(sub)
    if not len(target):
        return inside, float(radius)
    d = np.sqrt(((target[:, 0] - (y - y0)) ** 2 +
                 (target[:, 1] - (x - x0)) ** 2).min())
    return inside, float(d)


def block_stats(full_mask, mip, my, mx):
    """How much of the full-res block behind a mip texel is in the mask."""
    step = 1 << mip
    y0, x0 = my * step, mx * step
    h, w = full_mask.shape
    if y0 < 0 or x0 < 0 or y0 + step > h or x0 + step > w:
        return None, None
    b = full_mask[y0:y0 + step, x0:x0 + step]
    return bool(b.any()), bool(b.all())


def analyse_neighbours(atlas, orig_path, patched_path, edits, emu):
    """Per-neighbour per-mip max and where it sits."""
    recs_o = P.load_records(str(orig_path))
    by_o = P.page_map(recs_o)
    recs_p = P.load_records(str(patched_path))
    by_p = P.page_map(recs_p)
    edited_rects = {tuple(e["rect"]) for e in edits}
    vmtr = A.load_vmtr()
    out = {}
    for name, r in vmtr.get(atlas, {}).items():
        nrect = (r["x"], r["y"], r["w"], r["h"])
        if nrect in edited_rects:
            continue
        for e in edits:
            if e.get("source") is None:
                continue
            orect = tuple(e["rect"])
            shared_mips = []
            for mip in range(7):
                for key in vb.pages(orect):
                    if key[0] != mip:
                        continue
                    x0, x1, y0, y1 = vb.page_range_mip(mip, nrect)
                    if x0 <= key[1] <= x1 and y0 <= key[2] <= y1:
                        shared_mips.append(mip)
                        break
            if not shared_mips:
                continue
            rows = {}
            for mip in sorted(set(shared_mips)):
                a = decode_rect_file(str(patched_path), by_p, nrect, mip, emu)
                b = decode_rect_file(str(orig_path), by_o, nrect, mip, emu)
                if a.shape != b.shape:
                    rows[str(mip)] = {"error": "shape %s != %s" % (
                        a.shape, b.shape)}
                    continue
                d = np.abs(a.astype(np.int16) - b.astype(np.int16))
                flat = d.reshape(-1, 3).max(1)
                idx = int(flat.argmax())
                v, u = divmod(idx, d.shape[1])
                mxv = int(d[v, u].max())
                ny, nx = nrect[1] >> mip, nrect[0] >> mip
                oy, ox = orect[1] >> mip, orect[0] >> mip
                my, mx = (ny + v) - oy, (nx + u) - ox
                rh = -(-orect[3] // (1 << mip))
                rw = -(-orect[2] // (1 << mip))
                # neighbour pixels that map outside our rect are its own art;
                # pixels that map inside share this mip's texels with us.
                yy, xx = np.mgrid[0:d.shape[0], 0:d.shape[1]]
                in_rect = (((ny + yy) - oy >= 0) & ((ny + yy) - oy < rh) &
                           ((nx + xx) - ox >= 0) & ((nx + xx) - ox < rw))
                own_vals = d[~in_rect]
                shared_vals = d[in_rect]
                own_max = int(own_vals.max()) if own_vals.size else 0
                shared_max = int(shared_vals.max()) if shared_vals.size else 0
                own_at = None
                if own_vals.size:
                    own_y, own_x = np.nonzero(~in_rect)
                    oi = int(own_vals.max(1).argmax())
                    own_at = [int(own_x[oi]), int(own_y[oi])]
                mask_mip = e["masks"][mip]
                inside, mdist = edge_distance(mask_mip, my, mx)
                anyb, allb = block_stats(e["mask"], mip, my, mx)
                # distance from the max pixel to the accessory rect border
                rect_edge = min(my, mx, rh - 1 - my, rw - 1 - mx)
                rows[str(mip)] = {
                    "page": [nx // vb.CORE, ny // vb.CORE],
                    "max_abs": mxv,
                    "max_abs_own_art": own_max,
                    "max_abs_shared": shared_max,
                    "own_art_at": own_at,
                    "max_at_neighbour": [int(u), int(v)],
                    "max_at_accessory_local": [int(mx), int(my)],
                    "rgb_patched": [int(x) for x in a[v, u]],
                    "rgb_original": [int(x) for x in b[v, u]],
                    "inside_mip_mask": inside,
                    "mask_edge_dist": None if mdist is None else round(mdist, 3),
                    "rect_edge_dist": int(rect_edge),
                    "fullres_block_any": anyb,
                    "fullres_block_all": allb,
                    "mean_abs": round(float(d.mean()), 4),
                    "changed_pixels": int((flat > 0).sum()),
                }
            out.setdefault(name, {"rect": list(nrect), "mips": rows,
                                  "max_abs": max(v.get("max_abs", 0)
                                                 for v in rows.values())})
    return out


def analyse_co_tenant(atlas, orig_path, patched_path, edits, emu, qp=100):
    """Tools/clothes shared page: patched vs clothes-tile page outside mask."""
    out = {}
    recs_o = P.load_records(str(orig_path))
    by_o = P.page_map(recs_o)
    recs_p = P.load_records(str(patched_path))
    by_p = P.page_map(recs_p)
    for e in edits:
        if e.get("source") is None:
            continue
        for e2 in edits:
            if e2.get("tiles") is None:
                continue
            for key in vb.pages(e["rect"]):
                if key[0] != 6:
                    continue
                x0, x1, y0, y1 = vb.page_range_mip(key[0], e2["rect"])
                if not (x0 <= key[1] <= x1 and y0 <= key[2] <= y1):
                    continue
                rec_o = by_o.get(key)
                rec_p = by_p.get(key)
                if rec_o is None or rec_p is None:
                    continue
                tile = M.load_tile(e2["tiles"], key[0], key[1], key[2])
                if tile is None:
                    continue
                base = M.page_slot_from_tile(
                    atlas, M.read_record(atlas, rec_o), tile, qp, emu)
                with open(patched_path, "rb") as f:
                    f.seek(rec_p["off"])
                    pat_slot = np.frombuffer(
                        emu.decode_page(f.read(rec_p["size"])),
                        np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)[1]
                orig_slot = np.frombuffer(emu.decode_page(
                    M.read_record(atlas, rec_o)), np.uint8).reshape(
                        6, vb.PAGE, vb.PAGE, 4)[1]
                x0w, y0w = M._page_window(e["rect"], key[0], key[1], key[2])
                H, W = e["masks"][key[0]].shape
                xs, ys = np.arange(vb.PAGE), np.arange(vb.PAGE)
                lx, ly = x0w + xs, y0w + ys
                vx = (lx >= 0) & (lx < W)
                vy = (ly >= 0) & (ly < H)
                m = np.zeros((vb.PAGE, vb.PAGE), bool)
                if vx.any() and vy.any():
                    m[np.ix_(ys[vy], xs[vx])] = e["masks"][key[0]][
                        np.ix_(ly[vy], lx[vx])]
                d = np.abs(pat_slot.astype(np.int16) -
                           base.astype(np.int16))
                do = np.abs(base.astype(np.int16) - orig_slot.astype(np.int16))
                dp = np.abs(pat_slot.astype(np.int16) -
                            orig_slot.astype(np.int16))
                sel = ~m
                dm = d[sel]
                if not dm.size:
                    continue
                idx = int(dm.max(1).argmax())
                yy, xx = np.argwhere(sel)[idx]
                inside, mdist = edge_distance(m, yy, xx)
                # split the page: the co-tenant's own rect vs the tools rect
                # outside its mask (encoder lapping next to the edit) vs rest
                x0c, y0c = M._page_window(e2["rect"], key[0], key[1], key[2])
                rwc = -(-e2["rect"][2] // (1 << key[0]))
                rhc = -(-e2["rect"][3] // (1 << key[0]))
                cl = np.zeros((vb.PAGE, vb.PAGE), bool)
                cl[np.clip(-y0c, 0, vb.PAGE):np.clip(-y0c + rhc, 0, vb.PAGE),
                   np.clip(-x0c, 0, vb.PAGE):np.clip(-x0c + rwc, 0, vb.PAGE)] = True
                x0t, y0t = M._page_window(e["rect"], key[0], key[1], key[2])
                rwt = -(-e["rect"][2] // (1 << key[0]))
                rht = -(-e["rect"][3] // (1 << key[0]))
                tr = np.zeros((vb.PAGE, vb.PAGE), bool)
                tr[np.clip(-y0t, 0, vb.PAGE):np.clip(-y0t + rht, 0, vb.PAGE),
                   np.clip(-x0t, 0, vb.PAGE):np.clip(-x0t + rwt, 0, vb.PAGE)] = True

                def _mx(region):
                    v = d[region & sel]
                    return (int(v.max()) if v.size else 0,
                            round(float(v.mean()), 4) if v.size else 0.0,
                            int(v.size))

                own_max, own_mean, own_n = _mx(cl)
                near_max, near_mean, near_n = _mx(tr & ~cl)
                rest_max, rest_mean, rest_n = _mx(~tr & ~cl)
                out["%s+%s@%s" % (e["material"], e2["material"], key)] = {
                    "mip": key[0], "page": [key[1], key[2]],
                    "max_at_page": [int(xx), int(yy)],
                    "double_encode_max": int(dm.max()),
                    "double_encode_mean": round(float(dm.mean()), 4),
                    "own_art_max": own_max,
                    "own_art_mean": own_mean,
                    "own_art_pixels": own_n,
                    "tools_near_edit_max": near_max,
                    "tools_near_edit_mean": near_mean,
                    "tools_near_edit_pixels": near_n,
                    "page_other_max": rest_max,
                    "page_other_mean": rest_mean,
                    "page_other_pixels": rest_n,
                    "clothes_edit_max": int(do[sel].max()),
                    "clothes_edit_mean": round(float(do[sel].mean()), 4),
                    "patched_vs_original_max": int(dp[sel].max()),
                    "rgb_patched": [int(x) for x in pat_slot[yy, xx]],
                    "rgb_base": [int(x) for x in base[yy, xx]],
                    "rgb_original": [int(x) for x in orig_slot[yy, xx]],
                    "inside_tools_mask": inside,
                    "tools_mask_edge_dist": None if mdist is None else round(mdist, 3),
                    "tools_mask_pixels_on_page": int(m.sum()),
                }
    return out


def run(profile, build):
    prof = I.load_profile(profile)
    report = A.load_mesh_report()
    chapters, edits_by_atlas, _masks = I.expand_edits(prof, report=report)
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    result = {"profile": prof.get("name"), "build": str(build), "atlases": {}}
    for atlas in chapters:
        if atlas not in edits_by_atlas:
            continue
        orig = Path(config.VT_DIR) / (atlas + "_vmtr.pages")
        patched = Path(build) / (atlas + "_vmtr.pages")
        if not patched.is_file():
            continue
        print("[%s] neighbours ..." % atlas, flush=True)
        neigh = analyse_neighbours(atlas, orig, patched,
                                   edits_by_atlas[atlas], emu)
        shared = analyse_co_tenant(atlas, orig, patched,
                                   edits_by_atlas[atlas], emu,
                                   qp=int(prof.get("qp", 100)))
        result["atlases"][atlas] = {"neighbours": neigh, "shared": shared,
                                    "masks": _masks}
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--compare-profile", default=None)
    ap.add_argument("--compare-build", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    main_res = run(a.profile, a.build)
    if a.compare_profile and a.compare_build:
        main_res["unedited"] = run(a.compare_profile, a.compare_build)
    out = Path(a.out) if a.out else Path(a.build) / "neighbour_diagnosis.json"
    out.write_text(json.dumps(main_res, indent=1), encoding="utf-8")
    print("wrote", out)

    for label in ("", "unedited"):
        src = main_res if not label else main_res.get(label, {})
        if not src:
            continue
        print("\n== %s ==" % (label or "tinted"))
        for atlas, entry in src.get("atlases", {}).items():
            print("--", atlas)
            for name, row in sorted(entry["neighbours"].items(),
                                    key=lambda kv: -kv[1]["max_abs"]):
                if row["max_abs"] <= 0:
                    continue
                worst = max(row["mips"].items(),
                            key=lambda kv: kv[1].get("max_abs_own_art", 0))
                mip, v = worst
                print("  %-42s all %3d own %3d shared %3d mip %s page %s "
                      "own_at %s inside_mask=%s mask_edge=%s rect_edge=%s "
                      "block(any/all)=%s/%s" % (
                          name.split("/")[-1], row["max_abs"],
                          v.get("max_abs_own_art"), v.get("max_abs_shared"),
                          mip, v.get("page"), v.get("own_art_at"),
                          v.get("inside_mip_mask"), v.get("mask_edge_dist"),
                          v.get("rect_edge_dist"),
                          v.get("fullres_block_any"),
                          v.get("fullres_block_all")))
            for key, row in entry["shared"].items():
                print("  CO-TENANT %s mip %s page %s: clothes-art max %d "
                      "mean %.4f | near tools edit max %d | page other max %d | "
                      "clothes edit max %d | max at %s" % (
                          key.split("@")[-1], row["mip"], row["page"],
                          row["own_art_max"], row["own_art_mean"],
                          row["tools_near_edit_max"], row["page_other_max"],
                          row["clothes_edit_max"], row["max_at_page"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
