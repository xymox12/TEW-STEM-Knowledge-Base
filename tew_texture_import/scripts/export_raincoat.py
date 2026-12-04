#!/usr/bin/env python3
"""Export the raincoat outfit's virtual-texture sheets for editing (part A).

Writes, for every sheet, the mip-0 diffuse exactly as the importer reads it
(rect crop, v=0 at the top), the UV island map, per-submesh masks and the
pl0017 sharing map.  The clothes sheet is written once per chapter atlas and
the all-mip identity of the 15 rects is proved.  The unedited round trip
re-imports the exported PNG per rect and reports PSNR inside/outside the mask,
seam steps, the segments-1-6 identity assertion and the coarse-mip neighbour
leak (atlas-aligned masks).

Nothing here writes a game file.

Usage:
    python scripts\\export_raincoat.py
    python scripts\\export_raincoat.py --no-roundtrip
    python scripts\\export_raincoat.py --only clothes
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402
import raincoat as R  # noqa: E402

from PIL import Image  # noqa: E402

DEFAULT_OUT = config.WORK / "raincoat" / "export"
REF_ATLAS = "an_emergency_call"          # chapter 1: where the coat is worn


def psnr(a, b, sel=None):
    d = a.astype(np.float64) - b.astype(np.float64)
    if sel is not None:
        if not sel.any():
            return 99.0, 0
        d = d[sel]
    mse = (d * d).mean()
    mx = int(np.abs(d).max()) if d.size else 0
    return (99.0 if mse == 0 else float(10.0 * np.log10(255.0 * 255.0 / mse))), mx


def seam_steps(rgb, step=120):
    h, w = rgb.shape[:2]
    vmax = vmean = hmax = hmean = 0.0
    for x in range(step, w, step):
        d = np.abs(rgb[:, x - 1].astype(np.int16) - rgb[:, x].astype(np.int16))
        vmax = max(vmax, float(d.max()))
        vmean = max(vmean, float(d.mean()))
    for y in range(step, h, step):
        d = np.abs(rgb[y - 1, :].astype(np.int16) - rgb[y, :].astype(np.int16))
        hmax = max(hmax, float(d.max()))
        hmean = max(hmean, float(d.mean()))
    return {"vertical": {"max": vmax, "mean": round(vmean, 4)},
            "horizontal": {"max": hmax, "mean": round(hmean, 4)}}


def roundtrip(material, short, atlas, rect, source_rgb, mask, qp, out_dir,
              huff, base_tables, emu):
    import patch_vt_pages as P
    mods, masks = M.build_masked_mips(source_rgb, mask, size=(rect[2], rect[3]),
                                      rect=rect)
    edit = {"material": material, "rect": rect, "source": source_rgb,
            "mask": mask, "mods": mods, "masks": masks, "tiles": None}
    repl, recs, stats = M.build_atlas(atlas, [edit], qp, huff, base_tables,
                                      emu=emu)
    original, _miss = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
    patched = M.stitch_from_replacements(atlas, recs, repl, rect, 0, emu=emu)
    inside_psnr, inside_max = psnr(patched, original, mask)
    outside_psnr, outside_max = psnr(patched, original, ~mask)
    seg = P.segment_report(str(config.VT_DIR / (atlas + "_vmtr.pages")),
                           recs, repl, {})
    # coarse-mip neighbour leak: the delta outside this rect's own page area
    by = P.page_map(recs)
    pages = [r for r in recs if r["off"] in repl]
    leak = {"shared_pages": 0, "max_abs": 0, "pages_with_delta": 0,
            "worst": []}
    for r in pages:
        if r["mip"] < 3:
            continue
        orig = M.read_record(atlas, r)
        patched_rec = repl[r["off"]]
        mx, changed = R.outside_rect_delta(orig, patched_rec, r["mip"], rect,
                                           r["x"], r["y"], emu)
        if mx or changed:
            leak["shared_pages"] += 1
            if mx:
                leak["pages_with_delta"] += 1
                leak["worst"].append({"mip": r["mip"], "page": [r["x"], r["y"]],
                                      "max_abs_outside": mx})
        leak["max_abs"] = max(leak["max_abs"], mx)
    leak["worst"] = sorted(leak["worst"], key=lambda x: -x["max_abs_outside"])[:8]
    tag = "%s@%s" % (short, atlas)
    Image.fromarray(patched).save(Path(out_dir) / ("roundtrip_%s.png" % tag))
    d = np.abs(patched.astype(np.int16) - original.astype(np.int16)).max(2)
    Image.fromarray((np.clip(d * 8, 0, 255)).astype(np.uint8)).save(
        Path(out_dir) / ("roundtrip_%s_diff8.png" % tag))
    return {
        "atlas": atlas, "rect": list(rect), "qp": qp,
        "pages": stats["pages"], "encoded": stats["encoded"],
        "skipped_no_segment": stats["skipped_no_segment"],
        "shared_pages": stats["shared_pages"],
        "masked_pixels": stats["masked_pixels"],
        "inside_mask": {"psnr": round(inside_psnr, 3), "max_abs": inside_max},
        "outside_mask": {"psnr": round(outside_psnr, 3), "max_abs": outside_max},
        "seams_patched": seam_steps(patched),
        "seams_original": seam_steps(original),
        "segments": seg,
        "coarse_mips": leak,
    }


def identity(atlas_rects, emu, out_dir, mips=range(7)):
    """Decode every clothes rect at every mip and compare with REF_ATLAS."""
    ref_atlas = REF_ATLAS if REF_ATLAS in atlas_rects else sorted(atlas_rects)[0]
    result = {"reference": ref_atlas, "mips": {}, "identical_all_mips": True}
    for mip in mips:
        ref, _ = M.decode_rect_rgb(ref_atlas, atlas_rects[ref_atlas], mip,
                                   emu=emu)
        rows = {}
        for atlas in sorted(atlas_rects):
            rect = atlas_rects[atlas]
            img, missing = M.decode_rect_rgb(atlas, rect, mip, emu=emu)
            if img.shape != ref.shape:
                rows[atlas] = {"rect": list(rect), "size": list(img.shape[1::-1]),
                               "shape_mismatch": True, "identical": False}
                result["identical_all_mips"] = False
                continue
            d = np.abs(img.astype(np.int16) - ref.astype(np.int16))
            p, _ = psnr(img, ref)
            rows[atlas] = {"rect": list(rect), "missing_pages": missing,
                           "max_abs": int(d.max()), "mean_abs": round(float(d.mean()), 6),
                           "psnr": round(p, 3),
                           "identical": bool(d.max() == 0 and missing == 0)}
            if not rows[atlas]["identical"]:
                result["identical_all_mips"] = False
        result["mips"][str(mip)] = rows
        print("  identity mip %d: %s" % (
            mip, "identical" if all(v.get("identical") for v in rows.values())
            else "DIFFERS (%d atlas(es))" % sum(
                1 for v in rows.values() if not v.get("identical"))), flush=True)
    (Path(out_dir) / "sheet_identity.json").write_text(
        json.dumps(result, indent=1), encoding="utf-8")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--qp", type=int, default=100)
    ap.add_argument("--no-roundtrip", action="store_true")
    ap.add_argument("--no-identity", action="store_true")
    ap.add_argument("--only", choices=["coat", "head", "clothes"], default=None)
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "masks").mkdir(parents=True, exist_ok=True)
    (out / "clothes_chapters").mkdir(parents=True, exist_ok=True)
    rt_dir = out / "roundtrip"
    rt_dir.mkdir(parents=True, exist_ok=True)

    subs20 = R.character_mesh("pl0020")
    manifest = {"materials": {}, "roundtrip": {}, "created": None,
                "second_layer": {
                    "found": "coat rect pages carry 7 non-zero segments; slot 3 "
                             "(segment 4) is a second albedo (corr 0.80-0.98 with "
                             "the slot-1 dry albedo); clothes/head extra planes are "
                             "flat fills",
                    "decl": {
                        "pl0020_coat_c_ng": {
                            "program": "lppalbedocharacterwithspec_wetblend",
                            "diffusemap": "pl0020_Coat_dry_C_NG",
                            "diffusemap2": "pl0020_Coat_C_NG (wet/second layer)",
                            "bumpmap2": "pl0020_Coat_N_NG",
                            "specularmap2": "pl0020_Coat_S_NG",
                            "sparebumpmap2": "pl0020_coat_detail_dt (shipped .bimage, "
                                             "detailscale 45,45,8)",
                            "rainwetcolorscale": [0.9, 0.8, 0.7, 10.0],
                        },
                        "bimage_only": ["pl0020_coat_detail_dt", "pl0020_coat_p_ng",
                                        "pl0020_head_s_ng"],
                    },
                }}

    import tew_page_emu
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    import tew_page_encoder as enc
    huff, base_tables = enc.load_game_tables(str(config.EXE))

    todo = [R.COAT, R.HEAD, R.CLOTHES]
    if a.only:
        todo = [m for m in todo if R.SHEETS[m]["short"].endswith("_%s_c_ng" % a.only)
                or (a.only == "clothes" and m == R.CLOTHES)
                or (a.only == "coat" and m == R.COAT)
                or (a.only == "head" and m == R.HEAD)]

    for mat in todo:
        info = R.SHEETS[mat]
        short = info["short"]
        rects = R.rects_of(mat)
        if not rects:
            raise SystemExit("no .vmtr record for %s" % mat)
        ref_atlas = REF_ATLAS if REF_ATLAS in rects else info["atlas"]
        ref_rect = rects[ref_atlas]
        W, H = ref_rect[2], ref_rect[3]
        print("%s: %d atlas(es), reference %s %s" % (
            short, len(rects), ref_atlas, ref_rect), flush=True)
        rgb, missing = M.decode_rect_rgb(ref_atlas, ref_rect, 0, emu=emu)
        Image.fromarray(rgb).save(out / (short + ".png"))
        mask, masks, label, id_to_name = R.union_mask(mat, W, H, subs=subs20)
        Image.fromarray(R.colourise_labels(label, id_to_name)).save(
            out / ("island_%s.png" % short))
        R.save_island(R.colourise_labels(label, id_to_name),
                      info["categories"], out / ("island_%s_key.png" % short))
        Image.fromarray((mask.astype(np.uint8) * 255)).save(
            out / "masks" / (short + "_all.png"))
        per_cat = {}
        for c, m in masks.items():
            Image.fromarray((m.astype(np.uint8) * 255)).save(
                out / "masks" / ("%s_%s.png" % (short, c)))
            per_cat[c] = int(m.sum())
        entry = {
            "material": mat, "short": short, "label": info["label"],
            "reference_atlas": ref_atlas, "reference_rect": list(ref_rect),
            "size": [W, H],
            "png": str((out / (short + ".png")).resolve()),
            "png_sha256": M.sha256_file(out / (short + ".png")),
            "missing_pages": missing,
            "mask_pixels": int(mask.sum()),
            "per_category": per_cat,
            "categories": info["categories"],
            "atlases": {},
        }
        # sharing with pl0017 (head and clothes only)
        if mat in (R.HEAD, R.CLOTHES):
            both, own_only, other_only, per_user, _ = R.sharing(mat, W, H)
            share = np.zeros((H, W, 3), np.uint8)
            share[own_only] = R.CATEGORY_COLOURS["pl0020_only"]
            share[other_only] = R.CATEGORY_COLOURS["pl0017_only"]
            share[both] = R.CATEGORY_COLOURS["both"]
            Image.fromarray(share).save(out / ("share_%s.png" % short))
            entry["sharing"] = {
                "pl0020_only": int(own_only.sum()),
                "pl0017_only": int(other_only.sum()),
                "both": int(both.sum()),
                "pl0017_submeshes": per_user,
                "other_ids": [u["id"] for u in A.users_of_material(mat)
                              if u["id"] != "pl0020"],
            }
        # per-chapter copies and the all-mip identity proof
        if len(rects) > 1:
            chapter = {}
            for atlas in sorted(rects):
                rect = rects[atlas]
                img, miss = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
                p = out / "clothes_chapters" / (atlas + ".png")
                Image.fromarray(img).save(p)
                chapter[atlas] = {"rect": list(rect), "png": str(p.resolve()),
                                  "sha256": M.sha256_file(p),
                                  "missing_pages": miss,
                                  "mip0_identical_to_reference": bool(
                                      img.shape == rgb.shape and
                                      np.array_equal(img, rgb))}
            entry["chapters"] = chapter
            if not a.no_identity:
                print("  all-mip identity across %d atlases ..." % len(rects),
                      flush=True)
                ident = identity(rects, emu, out)
                entry["sheet_identity"] = str((out / "sheet_identity.json").resolve())
                entry["identical_all_mips"] = ident["identical_all_mips"]
        manifest["materials"][short] = entry
        print("  mask %d px  %s" % (int(mask.sum()), per_cat), flush=True)

        if not a.no_roundtrip:
            print("  round trip %s ..." % ref_atlas, flush=True)
            manifest["roundtrip"][short] = [roundtrip(
                mat, short, ref_atlas, ref_rect, rgb, mask, a.qp, rt_dir,
                huff, base_tables, emu)]
            print("    in  %s" % json.dumps(manifest["roundtrip"][short][0]["inside_mask"]),
                  flush=True)
            print("    out %s  leak %d" % (
                json.dumps(manifest["roundtrip"][short][0]["outside_mask"]),
                manifest["roundtrip"][short][0]["coarse_mips"]["max_abs"]),
                flush=True)
            if mat == R.CLOTHES:
                for atlas in sorted(rects):
                    if atlas == ref_atlas:
                        continue
                    rect = rects[atlas]
                    img, _ = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
                    print("  round trip %s ..." % atlas, flush=True)
                    row = roundtrip(mat, short, atlas, rect, img, mask, a.qp,
                                    rt_dir, huff, base_tables, emu)
                    manifest["roundtrip"][short].append(row)
                    print("    in %s out %s leak %d" % (
                        json.dumps(row["inside_mask"]),
                        json.dumps(row["outside_mask"]),
                        row["coarse_mips"]["max_abs"]), flush=True)

    manifest["created"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1),
                                      encoding="utf-8")
    print("wrote", out / "manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
