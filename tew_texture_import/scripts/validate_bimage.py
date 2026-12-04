#!/usr/bin/env python3
"""Validate the .bimage writer against shipped textures.

D1  Header round trip: decode a shipped texture, rebuild the header and every
    mip record with the writer using the original payload bytes, and require a
    byte-identical result.  The stamp is copied for this test.
D2  Image round trip: decode a shipped texture, re-encode every mip with the
    writer's BC1/BC3 encoder, decode again, and report PSNR per channel and for
    the whole image.  The worst record gets a diff image.
D3  Inspect the hand-built magenta hair file and a writer-built equivalent and
    compare every header field and record.

Outputs go under <work>/bimage/validation/.  The game is only read; no install
or save folder is touched.
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
config.add_reference_scripts_to_path()
import bimage_header  # noqa: E402
import bimage_writer  # noqa: E402
from tango_extract import Package  # noqa: E402

# 20 entries covering BC1/BC3/R8/RGBA8, 2D/cubemap, powers of two and
# non-power-of-two, 1 mip and full chains, and the main material roles.
SELECTION = [
    "pl0010_hair_c_ng", "pl0010_hair_n_ng", "pl0010_hair_s_ng",
    "pl0000_head_p_ng", "pl0000_head_s_ng", "pl0000_clothes_sss_mask_ng",
    "pl0000_head_t_mask_ng", "pl0010_face_m", "pl0000_clothes_i_ng",
    "pl00_clothes_m", "pl00_eye_cornea_c_ng", "pl0000_eye_occlusion_c_ng",
    "textures/clut/default", "lights/gauslight", "materials/etc/mlaa_areas32d",
    "materials/etc/smaa_searchtex", "env/default_px",
    "textures/uitng/loading/saveload/needle",
    "characters/it/it0103/model/texture/it0103_glass_c",
    "lights_blended/nofalloff",
]


def find_entry(bimages, stem):
    want = stem.lower() + ".bimage"
    for e in bimages:
        if e["name"].lower().endswith(want):
            return e
    raise KeyError(stem)


def payload_of(e, cache):
    pkg = cache.get(e["package"])
    if pkg is None:
        pkg = Package(str(config.BASE / (e["package"] + ".tangoresource")))
        cache[e["package"]] = pkg
    return pkg.payload(e["entry"])


def records_of(data, h):
    out = []
    for r in h["records"]:
        rgba = bimage_header.decode_rgba(data, h, face=r["face"], mip=r["mip"])
        out.append({"level": r["mip"], "face": r["face"], "rgba": rgba,
                    "payload": data[r["off"]:r["off"] + r["size"]]})
    return out


def psnr(a, b):
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    mse = ((a - b) ** 2).mean()
    return 99.0 if mse == 0 else 10.0 * math.log10(255.0 * 255.0 / mse)


def validate_header(bimages, cache):
    rows = []
    for stem in SELECTION:
        e = find_entry(bimages, stem)
        data = payload_of(e, cache)
        h = bimage_header.parse_bytes(data)
        recs = records_of(data, h)
        rebuilt, meta = bimage_writer.build_bimage(
            records=recs, codec=h["top_codec"], stamp=h["stamp"],
            texture_type=h["texture_type"], depth=h["depth"], filter=h["filter"],
            repeat=h["repeat"], b20=h["b20"], num_levels=h["num_levels"])
        same = rebuilt == data
        first = None
        if not same:
            for i, (a, b) in enumerate(zip(data, rebuilt)):
                if a != b:
                    first = i
                    break
        rows.append({
            "stem": stem, "resource": e["name"], "codec": h["top_codec"],
            "texture_type": h["texture_type"], "records": len(h["records"]),
            "bytes": len(data), "identical": bool(same), "first_diff": first,
        })
        print("D1 %-50s %-4s %s" % (stem, h["top_codec"],
                                    "IDENTICAL" if same else "DIFF at %s" % first))
    return rows


def validate_image(bimages, cache, out_dir):
    rows = []
    worst = None
    for stem in SELECTION:
        e = find_entry(bimages, stem)
        data = payload_of(e, cache)
        h = bimage_header.parse_bytes(data)
        recs = records_of(data, h)
        # Re-encode every record with the writer; no payload override.
        rebuilt, _ = bimage_writer.build_bimage(
            records=[{k: v for k, v in r.items() if k != "payload"} for r in recs],
            codec=h["top_codec"], stamp=h["stamp"], texture_type=h["texture_type"],
            depth=h["depth"], filter=h["filter"], repeat=h["repeat"], b20=h["b20"],
            num_levels=h["num_levels"])
        h2 = bimage_header.parse_bytes(rebuilt)
        for r, r2 in zip(h["records"], h2["records"]):
            a = bimage_header.decode_rgba(data, h, face=r["face"], mip=r["mip"])
            b = bimage_header.decode_rgba(rebuilt, h2, face=r2["face"], mip=r2["mip"])
            p = psnr(a, b)
            per = [round(psnr(a[..., i], b[..., i]), 2) for i in range(4)]
            row = {"stem": stem, "codec": h["top_codec"], "level": r["mip"],
                   "face": r["face"], "psnr": round(p, 2), "psnr_rgba": per}
            rows.append(row)
            if worst is None or p < worst["row"]["psnr"]:
                diff = np.abs(a.astype(np.int16) - b.astype(np.int16)).clip(0, 255).astype(np.uint8)
                worst = {"row": row, "diff": diff, "a": a, "b": b}
        print("D2 %-50s %-4s top=%6.2f dB" % (stem, h["top_codec"], rows[-len(h["records"])]["psnr"]))
    # worst diff image
    if worst:
        d = worst["diff"]
        # amplify for visibility
        amp = np.clip(d.astype(np.float32) * 4, 0, 255).astype(np.uint8)
        Image.fromarray(amp[..., :3]).save(os.path.join(out_dir, "worst_diff.png"))
        Image.fromarray(worst["a"][..., :3]).save(os.path.join(out_dir, "worst_original.png"))
        Image.fromarray(worst["b"][..., :3]).save(os.path.join(out_dir, "worst_reencoded.png"))
    return rows, (worst["row"] if worst else None)


def inspect_compare(out_dir):
    src = str(config.SESSION / "swap" / "pl0010_hair_c_ng_magenta.bimage")
    if not os.path.isfile(src):
        return {"skipped": "magenta file not found: %s" % src}
    data = open(src, "rb").read()
    h = bimage_header.parse_bytes(data)
    recs = records_of(data, h)
    # Writer-built equivalent: same fields, same mip dimensions, re-encoded.
    rebuilt, _ = bimage_writer.build_bimage(
        records=[{k: v for k, v in r.items() if k != "payload"} for r in recs],
        codec=h["top_codec"], stamp=h["stamp"], texture_type=h["texture_type"],
        depth=h["depth"], filter=h["filter"], repeat=h["repeat"], b20=h["b20"],
        num_levels=h["num_levels"])
    h1 = bimage_writer.inspect_bytes(data)
    h2 = bimage_writer.inspect_bytes(rebuilt)
    fields = ["stamp", "version", "magic", "magic_word", "reserved_08",
              "texture_type", "width", "height", "depth", "num_levels", "b20",
              "format", "filter", "repeat", "reserved_2d", "codec"]
    field_match = {k: h1[k] == h2[k] for k in fields}
    rec_match = []
    for a, b in zip(h1["records"], h2["records"]):
        rec_match.append({k: a[k] == b[k] for k in ("level", "face", "width", "height", "size")})
    p = os.path.join(out_dir, "inspect_magenta.txt")
    q = os.path.join(out_dir, "inspect_writer.txt")
    open(p, "w", encoding="utf-8").write(bimage_writer.format_inspection(h1, src))
    open(q, "w", encoding="utf-8").write(bimage_writer.format_inspection(h2, "writer-built equivalent"))
    return {"source": src, "fields": field_match, "records": rec_match,
            "all_fields_match": all(field_match.values()),
            "all_records_match": all(all(x.values()) for x in rec_match),
            "inspect_magenta": p, "inspect_writer": q}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=None)
    a = ap.parse_args(argv)
    work = a.work or str(config.WORK)
    out_dir = os.path.join(work, "bimage", "validation")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(work, "index", "bimages.json"), encoding="utf-8") as f:
        bimages = json.load(f)
    cache = {}
    d1 = validate_header(bimages, cache)
    d2, worst = validate_image(bimages, cache, out_dir)
    d3 = inspect_compare(out_dir)
    result = {"header_roundtrip": d1, "image_roundtrip": d2, "worst": worst,
              "inspect_compare": d3}
    with open(os.path.join(out_dir, "validation.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    print("\nD1 all identical:", all(r["identical"] for r in d1))
    print("D2 mean PSNR: %.2f dB, min: %.2f dB" % (
        np.mean([r["psnr"] for r in d2]), min(r["psnr"] for r in d2)))
    print("D3 fields match:", d3.get("all_fields_match"), "records:", d3.get("all_records_match"))
    print("wrote", os.path.join(out_dir, "validation.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
