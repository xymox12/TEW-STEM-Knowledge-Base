#!/usr/bin/env python3
"""Export Sebastian's accessory sheets for editing and verify the round trip.

For each accessory material this writes the rect's diffuse at mip 0 exactly as
the importer reads it (rect crop, v=0 at the top), the island map and one mask
per accessory.  The metal sheet is written per chapter; decision 3 requires the
all-mip identity proof, which ``check_accessory_sheets.py`` performs.

The round trip rebuilds the masked pages from the exported (unedited) PNG,
decodes the patched rect again and reports PSNR / max error / seam steps inside
and outside the mask, plus the segment/neighbour checks.  Nothing is written to
the game.

Usage:
    python scripts\\export_accessories.py
    python scripts\\export_accessories.py --no-roundtrip
"""
import argparse
import json
import os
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

from PIL import Image  # noqa: E402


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
    vmax = vmean = 0.0
    hmax = hmean = 0.0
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


def roundtrip(material, atlas, rect, source_rgb, mask, qp, out_dir,
              huff, base_tables, emu):
    import patch_vt_pages as P
    mods, masks = M.build_masked_mips(source_rgb, mask,
                                      size=(rect[2], rect[3]), rect=rect)
    edit = {"material": material, "rect": rect, "source": source_rgb,
            "mask": mask, "mods": mods, "masks": masks, "tiles": None}
    repl, recs, stats = M.build_atlas(atlas, [edit], qp, huff, base_tables,
                                      emu=emu)
    original, _miss = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
    patched = M.stitch_from_replacements(atlas, recs, repl, rect, 0, emu=emu)
    inside_psnr, inside_max = psnr(patched, original, mask)
    outside_psnr, outside_max = psnr(patched, original, ~mask)
    # slot check for replaced records
    seg = P.segment_report(str(config.VT_DIR / (atlas + "_vmtr.pages")),
                           recs, repl, {})
    Image.fromarray(patched).save(Path(out_dir) / ("roundtrip_%s.png" % material))
    d = np.abs(patched.astype(np.int16) - original.astype(np.int16)).max(2)
    Image.fromarray((np.clip(d * 8, 0, 255)).astype(np.uint8)).save(
        Path(out_dir) / ("roundtrip_%s_diff8.png" % material))
    return {
        "atlas": atlas, "rect": list(rect), "qp": qp,
        "pages": stats["pages"], "encoded": stats["encoded"],
        "direct_tiles": stats["direct_tiles"],
        "shared_pages": stats["shared_pages"],
        "masked_pixels": stats["masked_pixels"],
        "inside_mask": {"psnr": round(inside_psnr, 3), "max_abs": inside_max},
        "outside_mask": {"psnr": round(outside_psnr, 3), "max_abs": outside_max},
        "seams_patched": seam_steps(patched),
        "seams_original": seam_steps(original),
        "segments": seg,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(config.WORK / "accessories" / "export"))
    ap.add_argument("--qp", type=int, default=100)
    ap.add_argument("--no-roundtrip", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    (out / "masks").mkdir(parents=True, exist_ok=True)
    vmtr = A.load_vmtr()
    report = A.load_mesh_report()
    manifest = {"materials": {}, "roundtrip": {}, "created": None}

    # reference atlas per material: common where present, ch5 for the metal
    ref_atlas = {}
    for mat in A.ACCESSORY_MATERIALS:
        recs = {atlas: r[mat] for atlas, r in vmtr.items() if mat in r}
        ref_atlas[mat] = ("common" if "common" in recs else
                          "Inner_Recesses" if "Inner_Recesses" in recs else
                          sorted(recs)[0])

    import tew_page_emu
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    import tew_page_encoder as enc
    huff, base_tables = enc.load_game_tables(str(config.EXE))

    for mat, info in A.ACCESSORY_MATERIALS.items():
        name = A.norm(mat)
        atlas = ref_atlas[mat]
        r0 = vmtr[atlas][name]
        rect = (r0["x"], r0["y"], r0["w"], r0["h"])
        rgb, missing = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
        short = info["short"]
        Image.fromarray(rgb).save(out / (short + ".png"))
        mask, minfo = M.accessory_mask_for_rect(
            name, rect, info["categories"], report=report)
        masks, label_img, id_to_name = A.accessory_masks(
            name, rect[2], rect[3])
        A.save_island(A.colourise(label_img, id_to_name, info["categories"]),
                      info["categories"], out / ("island_%s.png" % short))
        Image.fromarray((mask.astype(np.uint8) * 255)).save(
            out / "masks" / (short + "_all.png"))
        # per-category masks (raw islands, not non-Sebastian filtered)
        for c, m in masks.items():
            Image.fromarray((m.astype(np.uint8) * 255)).save(
                out / "masks" / ("%s_%s.png" % (short, c)))
        entry = {
            "material": name, "short": short, "atlas": atlas,
            "rect": list(rect), "size": [rect[2], rect[3]],
            "png": str((out / (short + ".png")).resolve()),
            "png_sha256": M.sha256_file(out / (short + ".png")),
            "missing_pages": missing,
            "mask": minfo,
            "categories": info["categories"],
        }
        # metal: per-chapter copies (mip 0) and the all-mip check summary
        if len([1 for r in vmtr.values() if name in r]) > 1:
            chapter = {}
            chk_path = (config.SURVEY / "accessories" / "sheet_check" / short /
                        "check.json")
            chk = json.loads(chk_path.read_text()) if chk_path.is_file() else None
            for atlas2, recs2 in sorted(vmtr.items()):
                if name not in recs2:
                    continue
                r2 = recs2[name]
                rect2 = (r2["x"], r2["y"], r2["w"], r2["h"])
                img, miss = M.decode_rect_rgb(atlas2, rect2, 0, emu=emu)
                p = out / (short + "_chapters") / (atlas2 + ".png")
                p.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(img).save(p)
                same = bool(img.shape == rgb.shape and
                            np.array_equal(img, rgb))
                chapter[atlas2] = {
                    "rect": list(rect2), "png": str(p.resolve()),
                    "sha256": M.sha256_file(p), "mip0_identical": same,
                    "all_mips_identical": bool(
                        chk and chk["mips"] and
                        all(v[atlas2]["identical"] for v in chk["mips"].values()))
                    if chk else None,
                }
            entry["chapters"] = chapter
            entry["sheet_check"] = str(chk_path.resolve()) if chk else None
            entry["sheet_check_all_mips"] = bool(
                chk and chk.get("identical_all_mips"))
        manifest["materials"][name] = entry
        print("%-32s %s %dx%d  mask %d px  excluded %d" % (
            short, atlas, rect[2], rect[3], minfo["mask_pixels"],
            minfo["excluded_total"]))

        if not a.no_roundtrip:
            print("  round trip ...", flush=True)
            manifest["roundtrip"][name] = roundtrip(
                short, atlas, rect, rgb, mask, a.qp, out, huff, base_tables, emu)
            print("  %s" % json.dumps(manifest["roundtrip"][name]["inside_mask"]))
            print("  %s" % json.dumps(manifest["roundtrip"][name]["outside_mask"]))

    import time
    manifest["created"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1),
                                       encoding="utf-8")
    print("wrote", out / "manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
