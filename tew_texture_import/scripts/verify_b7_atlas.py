#!/usr/bin/env python3
"""Verify a repacked B7 atlas (one or more rects) against the original atlas.

Checks all 242,414 records (keys, contiguity, child links and child sizes), then
decodes every page of every patched rect from both files:

* pages with a diffuse segment: slots 0/2/3/4/5 (including the slot-0 alpha that
  carries the damage cut-out) must be byte-identical; slot 1 is scored against
  the target built the same way the tile builder built it;
* pages without a diffuse segment: the whole record decode must match;
* a sample of unrelated records elsewhere in the atlas must decode identically.

Seam metric: the stitched slot-1 image of each rect is checked at every internal
page boundary (max |left - right|), and the target's own seam is printed for
comparison.

Usage:
    python scripts\\verify_b7_atlas.py --patched <copy> [--unrelated 20]
    python scripts\\verify_b7_atlas.py --patched <copy> ^
        --pair 26880,26880,3840,3840=<clothes tiles> ^
        --pair 23040,19200,3840,3840=<damage tiles>
"""
import argparse
import json
import os
import struct
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import patch_vt_pages as P  # noqa: E402
import vt_page_builder as vb  # noqa: E402
import make_b7_tiles as MB  # noqa: E402

DEFAULT_SOURCE = os.path.join(
    config.WORK, "clothes", "tinted", "generated", "textures", "characters",
    "pl", "pl0000", "model", "texture", "pl0000_Clothes_C_NG.bimage")
DEFAULT_ATLAS = os.path.join(str(config.LIVE_GAME),
                             "virtualtextures", "common_vmtr.pages")
DEFAULT_INDEX = os.path.join(config.WORK, "..", "pages_index",
                             "common_vmtr.index.json")
SLOT = 0x10000
BORDER = vb.BORDER
CORE = vb.CORE


def psnr(a, b):
    import numpy as np
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = float((d * d).mean())
    return 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse)


def read_record(path, off, size):
    with open(path, "rb") as f:
        f.seek(off)
        return f.read(size)


def tile_spec(tile_dir):
    path = os.path.join(tile_dir, "tiles_build.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


def mips_for(rect, spec, fallback_source):
    """Rebuild the mip chain exactly as make_b7_tiles built it."""
    import numpy as np
    from PIL import Image
    top = rect[2]
    if spec and spec.get("mask") and spec.get("base"):
        mask = np.array(Image.open(spec["mask"]).convert("L"))
        return MB.build_layered_mips(vb.load_source(spec["source"]),
                                     vb.load_source(spec["base"]), mask, top=top)
    src = (spec or {}).get("source") or fallback_source
    return vb.build_mips(vb.load_source(src), top=top)


def seam_max(img):
    """Largest absolute step across any internal page boundary of a stitched rect."""
    import numpy as np
    h, w = img.shape[:2]
    out = {"vertical": 0, "horizontal": 0}
    for b in range(CORE, w, CORE):
        if b < w:
            out["vertical"] = max(out["vertical"],
                                  int(np.abs(img[:, b].astype(int)
                                             - img[:, b - 1].astype(int)).max()))
    for b in range(CORE, h, CORE):
        if b < h:
            out["horizontal"] = max(out["horizontal"],
                                    int(np.abs(img[b].astype(int)
                                               - img[b - 1].astype(int)).max()))
    return out


def stitch(emu, fh, by, rect, mip):
    """Stitch one rect's slot 1 into an RGB image at that mip."""
    import numpy as np
    rx, ry, rw, rh = rect
    px0, px1, py0, py1 = vb.page_range_mip(mip, rect)
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    mos = np.zeros((npy * CORE, npx * CORE, 4), np.uint8)  # YCoCg in RGBA
    for py in range(py0, py1 + 1):
        for px in range(px0, px1 + 1):
            r = by[(mip, px, py)]
            fh.seek(r["off"])
            rec = fh.read(r["size"])
            a = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(
                6, vb.PAGE, vb.PAGE, 4)[1]
            core = a[BORDER:vb.PAGE - BORDER, BORDER:vb.PAGE - BORDER]
            y0, x0 = (py - py0) * CORE, (px - px0) * CORE
            mos[y0:y0 + CORE, x0:x0 + CORE] = core
    ow, oh = rw >> mip, rh >> mip
    cx, cy = (rx >> mip) - px0 * CORE, (ry >> mip) - py0 * CORE
    return vb.ycocg_to_rgb(mos[cy:cy + oh, cx:cx + ow])


def verify_rect(args, emu, orig_by, patched_by, rect, spec, qp):
    import numpy as np
    rx, ry, rw, rh = rect
    assert rw == rh, "only square rects are supported"
    mips = mips_for(rect, spec, args.source)
    print("\nrect      : %d,%d,%d,%d  (%s)"
          % (rx, ry, rw, rh, "layered" if (spec or {}).get("mask") else "single source"))
    per_mip = {}
    changed = same = size_delta = checks = 0
    max_diff = 0
    slot_ok = 0
    no_seg = 0
    for key in vb.pages(rect):
        mip, px, py = key
        o = orig_by[key]
        p = patched_by[key]
        oa = read_record(args.original, o["off"], o["size"])
        ob = read_record(args.patched, p["off"], p["size"])
        old_len = struct.unpack_from(">H", oa, 0x28 + 0x0A)[0]
        new_len = struct.unpack_from(">H", ob, 0x28 + 0x0A)[0]
        size_delta += p["size"] - o["size"]
        da = emu.decode_page(oa)
        db = emu.decode_page(ob)
        if old_len == 0:
            if da != db:
                raise SystemExit("no-diffuse page %s changed" % (key,))
            same += 1
            no_seg += 1
            continue
        for i in (0, 2, 3, 4, 5):
            if da[i * SLOT:(i + 1) * SLOT] != db[i * SLOT:(i + 1) * SLOT]:
                raise SystemExit("page %s slot %d changed" % (key, i))
        # slot 0 alpha = the cut-out mask; checked explicitly as well
        a0 = np.frombuffer(da, np.uint8)[0:SLOT].reshape(vb.PAGE, vb.PAGE, 4)
        b0 = np.frombuffer(db, np.uint8)[0:SLOT].reshape(vb.PAGE, vb.PAGE, 4)
        if not np.array_equal(a0[..., 3], b0[..., 3]):
            raise SystemExit("page %s slot-0 alpha changed" % (key,))
        slot_ok += 1
        if ob[0x28] != qp or ob[0x29] != qp:
            raise SystemExit("page %s QP bytes are %d,%d"
                             % (key, ob[0x28], ob[0x29]))
        h0 = bytearray(oa[0x28:0x68])
        h1 = bytearray(ob[0x28:0x68])
        struct.pack_into(">H", h0, 0x0A, 0)
        struct.pack_into(">H", h1, 0x0A, 0)
        h0[0] = h0[1] = h1[0] = h1[1] = 0
        if h0 != h1:
            raise SystemExit("page %s header changed outside QP/length" % (key,))
        rest_a = oa[0x68 + old_len:]
        rest_b = ob[0x68 + new_len:0x68 + new_len + len(rest_a)]
        if rest_a != rest_b:
            raise SystemExit("page %s non-diffuse segments changed" % (key,))
        if any(ob[0x68 + new_len + len(rest_a):]):
            raise SystemExit("page %s new padding is not zero" % (key,))
        orig_slot = np.frombuffer(da, np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)[1]
        new_slot = np.frombuffer(db, np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)[1]
        ref = vb.reference_for(mips, mip)
        target = vb.target_slot(orig_slot, ref, mip, px, py, rect)
        pv = psnr(new_slot, target)
        md = int(np.abs(new_slot.astype(int) - target.astype(int)).max())
        max_diff = max(max_diff, md)
        st = per_mip.setdefault(mip, [0, 99.0, 0.0, 0.0, 0])
        st[0] += 1
        st[1] = min(st[1], pv)
        st[2] = max(st[2], pv)
        st[3] += pv
        st[4] += md
        changed += 1
        checks += 1

    total_pages = sum(v[0] for v in per_mip.values())
    mean = sum(v[3] for v in per_mip.values()) / max(1, total_pages)
    print("pages     : %d replaced, %d without a diffuse segment (whole decode equal)"
          % (changed, same))
    print("slot 1    : mean %.2f dB, max diff %d" % (mean, max_diff))
    for mip in sorted(per_mip):
        st = per_mip[mip]
        print("  mip %d  pages %4d  PSNR min/mean/max %.2f / %.2f / %.2f dB  max diff %d"
              % (mip, st[0], st[1], st[3] / st[0], st[2], st[4] // st[0]))
    print("other slots: %d pages, slots 0 (with alpha),2,3,4,5 byte-identical"
          % slot_ok)

    # seam, mip 0 only: the largest step across any internal page boundary
    with open(args.patched, "rb") as fh:
        got = stitch(emu, fh, patched_by, rect, 0)
    tgt = mips[0][:got.shape[0], :got.shape[1]]
    seam_got = seam_max(got)
    seam_tgt = seam_max(tgt)
    pv0 = psnr(got, tgt)
    print("mip 0 img : PSNR %.2f dB, max |diff| %d, seam patched v/h %d/%d "
          "(target %d/%d)"
          % (pv0, int(np.abs(got.astype(int) - tgt.astype(int)).max()),
             seam_got["vertical"], seam_got["horizontal"],
             seam_tgt["vertical"], seam_tgt["horizontal"]))
    return {
        "rect": list(rect),
        "pages_replaced": changed, "pages_without_diffuse": same,
        "mean_psnr": mean, "max_diff": max_diff,
        "per_mip": {str(k): v for k, v in per_mip.items()},
        "slot_checks": slot_ok, "no_diffuse_pages": no_seg,
        "mip0_psnr": pv0,
        "seam": {"patched": seam_got, "target": seam_tgt},
        "size_delta": size_delta,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--original", default=DEFAULT_ATLAS)
    ap.add_argument("--patched", required=True)
    ap.add_argument("--index", default=os.path.abspath(DEFAULT_INDEX))
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--qp", type=int, default=100)
    ap.add_argument("--unrelated", type=int, default=20)
    ap.add_argument("--pair", action="append", default=[], metavar="X,Y,W,H=DIR",
                    help="rect and its tile directory (tiles_build.json is read "
                         "for the source layers); repeatable")
    ap.add_argument("--manifest", default=None)
    args = ap.parse_args(argv)

    import tew_page_emu

    t0 = time.time()
    idx = json.load(open(args.index, encoding="utf-8"))
    orig = sorted(idx, key=lambda r: r["off"])
    orig_by = {(r["mip"], r["x"], r["y"]): r for r in orig}

    patched = P.load_records(args.patched)
    patched_by = P.page_map(patched)
    if len(patched) != len(orig):
        raise SystemExit("record count %d != %d" % (len(patched), len(orig)))
    print("records   : %d (original and patched)" % len(patched))

    if patched[0]["off"] != P.HEADER_SIZE:
        raise SystemExit("first record is not at 0x80")
    if patched[-1]["off"] + patched[-1]["size"] != os.path.getsize(args.patched):
        raise SystemExit("last record does not end at EOF")
    by_off = {r["off"]: r for r in patched}
    for a, b in zip(patched, patched[1:]):
        if a["off"] + a["size"] != b["off"]:
            raise SystemExit("records not contiguous at 0x%x" % a["off"])
    with open(args.patched, "rb") as f:
        head = f.read(0x20)
        if struct.unpack_from("<I", head, 0x18)[0] != os.path.getsize(args.patched):
            raise SystemExit("header file size not updated")
        for r in patched:
            f.seek(r["off"])
            h = f.read(0x20)
            for i in range(4):
                link = struct.unpack_from("<I", h, 0x08 + 4 * i)[0]
                units = struct.unpack_from("<H", h, 0x18 + 2 * i)[0]
                if link:
                    target = link * P.ALIGN
                    if target not in by_off:
                        raise SystemExit("dangling link 0x%x at 0x%x"
                                         % (target, r["off"]))
                    if by_off[target]["size"] // P.ALIGN != units:
                        raise SystemExit("child size mismatch at 0x%x" % r["off"])
                elif units:
                    raise SystemExit("size without link at 0x%x" % r["off"])
    if set(patched_by) != set(orig_by):
        raise SystemExit("page keys changed")
    print("links     : all 4 child links/sizes valid")

    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    print("emulator  : ready (%.1fs)" % (time.time() - t0))

    pairs = []
    for text in args.pair:
        rect, tile_dir = P.parse_pair(text)
        pairs.append((rect, tile_dir))
    if not pairs:
        pairs = [(vb.RECT, os.path.dirname(args.source))]

    rects = []
    results = {}
    for rect, tile_dir in pairs:
        spec = tile_spec(tile_dir)
        key = "%d,%d,%d,%d" % rect
        results[key] = verify_rect(args, emu, orig_by, patched_by,
                                   rect, spec, args.qp)
        rects.extend(vb.pages(rect))

    # Unrelated records elsewhere in the atlas.
    rect_set = set(rects)
    others = [r for r in orig if (r["mip"], r["x"], r["y"]) not in rect_set]
    step = max(1, len(others) // args.unrelated)
    sample = others[::step][:args.unrelated]
    with open(args.original, "rb") as fo, open(args.patched, "rb") as fp:
        for o in sample:
            p = patched_by[(o["mip"], o["x"], o["y"])]
            fo.seek(o["off"])
            oa = fo.read(o["size"])
            fp.seek(p["off"])
            ob = fp.read(p["size"])
            if oa != ob and emu.decode_page(oa) != emu.decode_page(ob):
                raise SystemExit("unrelated page %s changed"
                                 % ((o["mip"], o["x"], o["y"]),))
    print("\nunrelated : %d records decode identically" % len(sample))

    print("size      : %d -> %d bytes (%+d)"
          % (os.path.getsize(args.original), os.path.getsize(args.patched),
             os.path.getsize(args.patched) - os.path.getsize(args.original)))
    print("sha256    : %s" % P.sha256_file(args.patched))
    print("elapsed   : %.1f s" % (time.time() - t0))
    if args.manifest:
        out = {"records": len(patched), "unrelated": len(sample), "qp": args.qp,
               "size_original": os.path.getsize(args.original),
               "size_patched": os.path.getsize(args.patched),
               "rects": results,
               "sha256": P.sha256_file(args.patched)}
        with open(args.manifest, "w", encoding="ascii") as f:
            json.dump(out, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
