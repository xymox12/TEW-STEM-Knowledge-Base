#!/usr/bin/env python3
"""Build diffuse tile segments for every clothes VT page.

Reads the original atlas (never writes it), decodes each existing page to get
the border/outside-rect content, builds the tinted target slot, encodes it with
``tew_page_encoder``, and writes one raw first-segment ``.jxr`` per page into
``--out``.  The 16 pages whose record has no diffuse segment (field +0x0a == 0)
are skipped, so ``patch_vt_pages.py`` leaves them untouched.

Usage:
    python scripts\\make_b7_tiles.py --out <tile_dir> [--qp 100]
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
import tew_page_encoder as enc  # noqa: E402
import vt_page_builder as vb  # noqa: E402

DEFAULT_SOURCE = os.path.join(
    config.WORK, "clothes", "tinted", "generated", "textures", "characters",
    "pl", "pl0000", "model", "texture", "pl0000_Clothes_C_NG.bimage")
DEFAULT_ATLAS = os.path.join(str(config.LIVE_GAME),
                             "virtualtextures", "common_vmtr.pages")
DEFAULT_INDEX = os.path.join(config.WORK, "..", "pages_index",
                             "common_vmtr.index.json")


def align(x):
    return (x + 0x3F) & ~0x3F


def parse_rect(text):
    parts = [int(x) for x in str(text).replace(" ", "").split(",")]
    if len(parts) != 4:
        raise SystemExit("--rect needs x,y,w,h")
    return tuple(parts)


def _down2(a):
    h, w = a.shape[:2]
    return a.reshape(h // 2, 2, w // 2, 2, -1).mean(axis=(1, 3))


def build_layered_mips(mod_rgb, base_rgb, mask, top=3840):
    """Masked mip chain: each layer is filtered only over its own texels.

    ``mask`` is 255 where the modded layer applies.  Premultiplied sums and the
    mask itself are box-filtered down the chain, so a mip texel near the mask
    boundary averages only the layer it belongs to - the mod colour cannot bleed
    into the shipped art (or back) at lower mips.  The composite at every mip
    switches where the mask fraction is >= 0.5.
    """
    from PIL import Image
    import numpy as np

    def to_top(a, resample=Image.LANCZOS):
        im = Image.fromarray(np.ascontiguousarray(a, dtype=np.uint8), "RGB")
        if im.size != (top, top):
            im = im.resize((top, top), resample)
        return np.array(im, dtype=np.float64)

    m = Image.fromarray(np.ascontiguousarray(mask, dtype=np.uint8), "L")
    if m.size != (top, top):
        m = m.resize((top, top), Image.BILINEAR)
    m = (np.array(m, dtype=np.float64) / 255.0)[..., None]

    mod = to_top(mod_rgb) * m
    base = to_top(base_rgb) * (1.0 - m)
    out = []
    for mip in range(vb.MIPS):
        if mip:
            mod = _down2(mod)
            base = _down2(base)
            m = _down2(m)
        dm = np.maximum(m, 1e-6)
        do = np.maximum(1.0 - m, 1e-6)
        layer_m = mod / dm
        layer_o = base / do
        comp = np.where(m >= 0.5, layer_m, layer_o)
        out.append(np.clip(np.rint(comp), 0, 255).astype(np.uint8))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--atlas", default=DEFAULT_ATLAS)
    ap.add_argument("--index", default=os.path.abspath(DEFAULT_INDEX))
    ap.add_argument("--out", required=True)
    ap.add_argument("--qp", type=int, default=100)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--rect", default="26880,26880,3840,3840",
                    help="atlas rect x,y,w,h (default: the clothes rect)")
    ap.add_argument("--mask", default=None,
                    help="mask PNG (255 = modded layer); needs --base")
    ap.add_argument("--base", default=None,
                    help="shipped-art layer PNG used where --mask is 0")
    args = ap.parse_args(argv)
    rect = parse_rect(args.rect)

    import numpy as np
    import tew_page_emu
    from PIL import Image

    os.makedirs(args.out, exist_ok=True)
    idx = json.load(open(args.index, encoding="utf-8"))
    by = {(r["mip"], r["x"], r["y"]): r for r in idx}
    size = os.path.getsize(args.atlas)
    last = max(idx, key=lambda r: r["off"])
    if last["off"] + last["size"] != size:
        raise SystemExit("index does not cover the atlas")

    mips = vb.build_mips(vb.load_source(args.source), top=rect[2])
    if args.mask:
        if not args.base:
            raise SystemExit("--mask needs --base")
        import numpy as _np
        mask = _np.array(Image.open(args.mask).convert("L"))
        mips = build_layered_mips(vb.load_source(args.source),
                                  vb.load_source(args.base), mask,
                                  top=rect[2])
    huff, base = enc.load_game_tables(str(config.EXE))
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()

    stats = {"pages": 0, "skipped": 0, "segment_bytes": 0, "growth": 0,
             "max_segment": 0, "max_page": None, "qp": args.qp}
    t0 = time.time()
    with open(args.atlas, "rb") as f:
        for n, key in enumerate(vb.pages(rect)):
            mip, px, py = key
            r = by[key]
            f.seek(r["off"])
            rec = f.read(r["size"])
            old_len = struct.unpack_from(">H", rec, 0x28 + 0x0A)[0]
            if old_len == 0:
                stats["skipped"] += 1
                continue
            orig = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(
                6, vb.PAGE, vb.PAGE, 4)[1]
            ref = vb.reference_for(mips, mip)
            target = vb.target_slot(orig, ref, mip, px, py, rect)
            seg, bits = enc.encode_slot(target, args.qp, huff, base)
            name = "mip%d_x%d_y%d.jxr" % (mip, px, py)
            with open(os.path.join(args.out, name), "wb") as g:
                g.write(seg)
            new_size = align(r["size"] - old_len + len(seg))
            stats["pages"] += 1
            stats["segment_bytes"] += len(seg)
            stats["growth"] += new_size - r["size"]
            if len(seg) > stats["max_segment"]:
                stats["max_segment"] = len(seg)
                stats["max_page"] = key
            if (n + 1) % 100 == 0:
                print("  %d/%d  %.1fs" % (n + 1, len(vb.pages(rect)),
                                          time.time() - t0), flush=True)
    stats["seconds"] = round(time.time() - t0, 1)
    stats["source"] = os.path.abspath(args.source)
    stats["atlas"] = os.path.abspath(args.atlas)
    stats["rect"] = list(rect)
    if args.mask:
        stats["mask"] = os.path.abspath(args.mask)
        stats["base"] = os.path.abspath(args.base)
        stats["mip_mode"] = "layered (masked filter, composite at 0.5)"
    if args.manifest:
        with open(args.manifest, "w", encoding="ascii") as f:
            json.dump(stats, f, indent=1, sort_keys=True)
    # self-describing: verify_b7_atlas rebuilds the exact mip chain from this
    with open(os.path.join(args.out, "tiles_build.json"), "w",
              encoding="utf-8") as f:
        json.dump(stats, f, indent=1, sort_keys=True)
    print("pages %d  skipped %d  segment bytes %d  atlas growth %+d  max %d at %s  %.1fs"
          % (stats["pages"], stats["skipped"], stats["segment_bytes"],
             stats["growth"], stats["max_segment"], stats["max_page"],
             stats["seconds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
