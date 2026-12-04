#!/usr/bin/env python3
"""Decoder evidence for one virtual-textured material and its plain siblings.

What this proves (task A4, and the format table in task A2):

* the ``.pages`` atlas header (magic, page-table dimension, mip count, format id,
  block bytes) and the material's ``.vmtr`` rect;
* which page records a rect needs at a mip, their on-disk sizes, the 64-byte
  JPEG-XR header fields, and the first bytes of the codestream;
* that the emulated decoder (``tew_page_emu.Emu.decode_page``, the game's
  ``FUN_1402DD2C0``) returns 6 x 128 x 128 32-bit planes, with per-block and
  per-channel statistics;
* for each plain ``.bimage`` sibling: header words, codec from the record size,
  alpha statement and a decoded PNG.

Nothing is written outside the work folder.  The exe is mapped into Unicorn,
never executed.

Usage:
    python scripts/probe_decoder.py --material characters/pl/pl0000/model/texture/pl0000_head_c_ng
    python scripts/probe_decoder.py --material ... --bimages pl0000_head_s_ng,pl0000_head_p_ng
"""
import argparse
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

config.add_reference_scripts_to_path()
import bimage_header
import pages_index
import vt_extract
from tango_extract import Package

PAGE_PX = 128
BORDER = 4


def load_index_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_vmtr(rect_name):
    rows = []
    for atlas, mats in load_index_json(str(config.INDEX / "vmtr.json")).items():
        for name, v in mats.items():
            if name.lower() == rect_name.lower():
                rows.append(dict(v, atlas=atlas, name=name))
    return rows


def page_records(atlas, rect, mip):
    """Locate the records of one rect at one mip, with their file offsets."""
    pages_path = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    idx, _ = vt_extract.load_or_build_index(pages_path, str(config.VT_INDEX),
                                            atlas, progress=False)
    lk = vt_extract.mip_lookup(idx, mip)
    px0, px1, py0, py1 = vt_extract.page_range(rect["x"], rect["y"], rect["w"], rect["h"], mip)
    out = []
    with open(pages_path, "rb") as f:
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                ent = lk.get((px, py))
                if not ent:
                    out.append({"x": px, "y": py, "missing": True})
                    continue
                off, size = ent
                f.seek(off)
                rec = f.read(size)
                jh = rec[0x28:0x68]
                cs = rec[0x68:]
                out.append({
                    "x": px, "y": py, "file_offset": off, "record_size": size,
                    "record_version": struct.unpack_from("<I", rec, 4)[0],
                    "jxr_colour_transform": jh[:6].hex(),
                    "jxr_flags": jh[6],
                    "jxr_plane_offsets": [struct.unpack_from(">H", jh, o)[0] for o in (8, 0xA, 0xC, 0xE, 0x10)],
                    "jxr_extra_lens": [struct.unpack_from(">I", jh, o)[0] for o in (0x14, 0x18, 0x1C)],
                    "jxr_fallback_rgba": [jh[0x30 + 4 * i:0x34 + 4 * i].hex() for i in range(4)],
                    "codestream_head": cs[:16].hex(),
                    "codestream_bytes": len(cs),
                })
    return out


def make_emu():
    from tew_page_emu import Emu
    print("  initialising the emulator (maps the exe, runs CRT initialisers)...", flush=True)
    return Emu(str(config.EXE))


def decode_one(emu, atlas, rec_row):
    pages_path = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    with open(pages_path, "rb") as f:
        f.seek(rec_row["file_offset"])
        rec = f.read(rec_row["record_size"])
    out = emu.decode_page(rec)
    a = np.frombuffer(out, np.uint8)
    blocks = []
    for i in range(6):
        b = a[i * 0x10000:(i + 1) * 0x10000].reshape(PAGE_PX, PAGE_PX, 4)
        blocks.append({
            "block": i,
            "channels": [[int(b[..., c].min()), int(b[..., c].max()),
                          round(float(b[..., c].mean()), 2)] for c in range(4)],
        })
    return blocks, rec


def save_page_preview(emu, atlas, rows, out_path):
    """Stitch one mip of pages and write the three channel interpretations."""
    from PIL import Image
    pages_path = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    n = PAGE_PX - 2 * BORDER
    nx = max(r["x"] for r in rows) + 1
    ny = max(r["y"] for r in rows) + 1
    minx = min(r["x"] for r in rows)
    miny = min(r["y"] for r in rows)
    mosaic = np.zeros((3, (ny - miny) * n, (nx - minx) * n, 4), np.uint8)
    with open(pages_path, "rb") as f:
        for k, r in enumerate(rows):
            if r.get("missing"):
                continue
            f.seek(r["file_offset"])
            rec = f.read(r["record_size"])
            a = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(6, PAGE_PX, PAGE_PX, 4)
            core = a[:3, BORDER:PAGE_PX - BORDER, BORDER:PAGE_PX - BORDER]
            y0 = (r["y"] - miny) * n
            x0 = (r["x"] - minx) * n
            mosaic[:, y0:y0 + n, x0:x0 + n] = core
            if k % 8 == 0:
                print("    preview page %d/%d" % (k + 1, len(rows)), flush=True)
    d = vt_extract.make_diffuse(mosaic[1])
    nm = vt_extract.make_normal(mosaic[2])
    s = mosaic[0][..., 0]
    tiles = [np.ascontiguousarray(d), np.ascontiguousarray(nm),
             np.ascontiguousarray(np.stack([s, s, s], -1))]
    h = tiles[0].shape[0]
    sheet = np.zeros((h, sum(t.shape[1] for t in tiles) + 8, 3), np.uint8)
    x = 0
    for t in tiles:
        sheet[:, x:x + t.shape[1]] = t
        x += t.shape[1] + 4
    Image.fromarray(sheet).save(out_path)


def bimage_rows(names):
    """One row per requested stem, preferring the copy in an_emergency_call."""
    want = {n.lower() for n in names}
    out = {}
    for row in load_index_json(str(config.INDEX / "bimages.json")):
        stem = os.path.splitext(os.path.basename(row["name"]))[0]
        if stem.lower() not in want:
            continue
        cur = out.get(stem.lower())
        if cur is None or (row["package"] == "an_emergency_call" and
                           cur["package"] != "an_emergency_call"):
            out[stem.lower()] = row
    return [out[k] for k in sorted(out)]


def extract_bimage(row):
    pkg = Package(str(config.BASE / (row["package"] + ".tangoresource")))
    return pkg.payload(row["entry"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--material", required=True,
                    help="internal material/texture path whose .vmtr rect to probe")
    ap.add_argument("--bimages", default="",
                    help="comma-separated plain .bimage stems to decode as well")
    ap.add_argument("--mip", type=int, default=0)
    ap.add_argument("--pages", type=int, default=4,
                    help="how many page records to decode for the block statistics")
    ap.add_argument("--max-preview-pages", type=int, default=64,
                    help="skip the stitched preview above this many pages")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    config.ensure_work_dirs()
    config.VT_INDEX = config.INDEX / "pages"     # local page-index cache
    config.VT_INDEX.mkdir(parents=True, exist_ok=True)
    out_dir = config.SURVEY
    out_json = a.out or str(out_dir / "decoder_probe.json")

    rows = find_vmtr(a.material)
    if not rows:
        raise SystemExit("no .vmtr rect for %r" % a.material)
    result = {"material": a.material, "vmtr": rows}
    print("vmtr rects:")
    for r in rows:
        print("  %-28s x=%d y=%d w=%d h=%d flags=%d hash=%d"
              % (r["atlas"], r["x"], r["y"], r["w"], r["h"], r["flags"], r["hash"]))

    atlas = rows[0]["atlas"]
    pages_path = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    with open(pages_path, "rb") as f:
        hdr = pages_index.read_file_header(f)
    result["atlas_header"] = hdr
    print("atlas header:", hdr)

    recs = page_records(atlas, rows[0], a.mip)
    sizes = [r["record_size"] for r in recs if not r.get("missing")]
    result["mip"] = a.mip
    result["pages_total"] = len(recs)
    result["pages_missing"] = sum(1 for r in recs if r.get("missing"))
    result["record_size"] = {"min": min(sizes), "max": max(sizes),
                             "median": int(np.median(sizes)),
                             "sum": sum(sizes)}
    # Whole mip chain of this rect, from the index only (no page decoding).
    pages_path = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    idx, _built = vt_extract.load_or_build_index(pages_path, str(config.VT_INDEX),
                                                 atlas, progress=False)
    import numpy as _np
    chain = []
    for m in range(12):
        s = 120 << m
        px0, px1 = rows[0]["x"] // s, (rows[0]["x"] + rows[0]["w"] - 1) // s
        py0, py1 = rows[0]["y"] // s, (rows[0]["y"] + rows[0]["h"] - 1) // s
        sel = ((idx["mip"] == m) & (idx["x"] >= px0) & (idx["x"] <= px1) &
               (idx["y"] >= py0) & (idx["y"] <= py1))
        if not sel.any():
            break
        chain.append({"mip": m, "grid": [int(px1 - px0 + 1), int(py1 - py0 + 1)],
                      "pages": int(sel.sum()), "bytes": int(idx["size"][sel].sum())})
    result["mip_chain"] = chain
    print("mip chain:", [(c["mip"], c["pages"], c["bytes"]) for c in chain])
    print("mip %d: %d pages, %d missing, record bytes min %d median %d max %d sum %d"
          % (a.mip, len(recs), result["pages_missing"], min(sizes),
             int(np.median(sizes)), max(sizes), sum(sizes)))

    sample = [r for r in recs if not r.get("missing")][:a.pages]
    result["page_samples"] = sample
    emu = make_emu()
    if sample:
        s = sample[0]
        print("first page (%d,%d) off=%d size=%d jxr=%s plane_off=%s cs=%s"
              % (s["x"], s["y"], s["file_offset"], s["record_size"],
                 s["jxr_colour_transform"], s["jxr_plane_offsets"], s["codestream_head"]))
        blocks, _ = decode_one(emu, atlas, s)
        result["decoded_page_blocks"] = blocks
        for b in blocks:
            print("  out block %d: %s" % (b["block"], b["channels"]))

    if not a.no_preview and a.mip <= 3 and len(recs) <= a.max_preview_pages:
        prev = str(out_dir / ("vt_page_mip%d.png" % a.mip))
        save_page_preview(emu, atlas, recs, prev)
        result["preview_png"] = prev
        print("preview:", prev)

    b = [x.strip() for x in a.bimages.split(",") if x.strip()]
    if b:
        brows = bimage_rows(b)
        result["bimages"] = []
        for row in brows:
            data = extract_bimage(row)
            h = row["header"]
            row_out = {k: row[k] for k in ("package", "entry", "name", "file_offset",
                                           "comp_size", "uncomp_size", "compression",
                                           "payload_sha256")}
            row_out["header"] = h
            result["bimages"].append(row_out)
            print("%-28s %dx%d mips=%s faces=%s fmt=%d codec=%s alpha=%s"
                  % (os.path.basename(row["name"]), h["width"], h["height"],
                     h["mip_count"], h["face_count"], h["fmt"], h["top_codec"], h["alpha"]))
            try:
                from PIL import Image
                img = bimage_header.decode_rgba(data, h)
                name = os.path.splitext(os.path.basename(row["name"]))[0]
                Image.fromarray(img).save(str(out_dir / ("bimage_%s.png" % name)))
            except Exception as e:  # codec outside BC1/BC3
                print("  decode skipped:", e)

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    print("wrote", out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
