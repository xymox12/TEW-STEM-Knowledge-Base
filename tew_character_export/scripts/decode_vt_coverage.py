#!/usr/bin/env python3
"""decode_vt_coverage.py -- decode the game's coverage (alpha) plane for a character.

The material decl's `covermap` is the coverage texture the shader uses for
cut-outs.  For virtual-textured characters it points at the same atlas rect as
the diffuse map; the coverage is the **alpha channel of slot 0** of the page
decoder output (the same six-slot texture `vt_extract.py` reads).  Evidence:
`em1100_body_c_ng.decl` has `covermap = diffusemap`, `usematerialmap = 1`,
`twosided = 1`; the VT manifest for that rect shows slot 0 channel 3 with
std 33.4 while slots 3-5 are flat; the decoded channel is black around the
shoelace drawing and white on the lace, matching the card's UVs.

Outputs, under `<work>/<id>/textures/`:

    char/<safe material>_a.png      coverage mask (8-bit)
    coverage.json                   per-material stats and cache key

Decoded masks are cached under `<work>/_textures/coverage/` keyed by the atlas
content stamp and rect, so `--all` decodes each shared texture once.

Usage:
    python decode_vt_coverage.py --character em1100
    python decode_vt_coverage.py --all --mip 1
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()

DECODER_VERSION = 1
CACHE = config.WORK / "_textures" / "coverage"
INDEX_DIR = config.WORK.parent / "textures" / "_index"


def safe(name):
    return name.replace("\\", "/").strip("/").replace("/", "__")


def cache_key(atlas, rect, mip):
    pages = config.VT_DIR / (atlas + "_vmtr.pages")
    st = pages.stat() if pages.is_file() else None
    h = hashlib.sha1()
    h.update(json.dumps({"v": DECODER_VERSION, "atlas": atlas, "rect": list(rect),
                         "mip": mip,
                         "pages": [st.st_size if st else 0,
                                   int(st.st_mtime) if st else 0]},
                        sort_keys=True).encode())
    return h.hexdigest()


def decode_alpha(atlas, rect, mip):
    """Decode slot 0 alpha for one atlas rect -> (H, W) uint8."""
    import vt_extract as V
    from tew_page_emu import Emu
    pages = str(config.VT_DIR / (atlas + "_vmtr.pages"))
    idx, _built = V.load_or_build_index(pages, str(INDEX_DIR), atlas, progress=False)
    lk = V.mip_lookup(idx, mip)
    rx, ry, rw, rh = rect
    px0, px1, py0, py1 = V.page_range(rx, ry, rw, rh, mip)
    n = V.PAGE_PX - 2 * V.BORDER
    npx, npy = px1 - px0 + 1, py1 - py0 + 1
    mosaic = np.zeros((npy * n, npx * n, 4), np.uint8)
    emu = Emu(str(config.EXE))
    with open(pages, "rb") as fh:
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                ent = lk.get((px, py))
                if ent is None:
                    mosaic[(py - py0) * n:(py - py0 + 1) * n,
                           (px - px0) * n:(px - px0 + 1) * n, 3] = 0
                    continue
                off, size = ent
                fh.seek(off)
                rec = fh.read(size)
                a = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(
                    6, V.PAGE_PX, V.PAGE_PX, 4)
                core = a[0, V.BORDER:V.PAGE_PX - V.BORDER,
                         V.BORDER:V.PAGE_PX - V.BORDER]
                Y0, X0 = (py - py0) * n, (px - px0) * n
                mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    return mosaic[cy:cy + oh, cx:cx + ow, 3]


def process(material, cov, mip, force=False):
    st = cov.get("storage") or {}
    if st.get("kind") != "virtual_texture":
        return None
    atlas = st["atlas"]
    rect = (st["x"], st["y"], st["w"], st["h"])
    key = cache_key(atlas, rect, mip)
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / (key + ".png")
    if cached.is_file() and not force:
        img = Image.open(cached)
        arr = np.asarray(img)
    else:
        arr = decode_alpha(atlas, rect, mip)
        Image.fromarray(arr, "L").save(cached, optimize=True)
    stat = {
        "material": material,
        "image": cov["name"],
        "atlas": atlas,
        "rect": list(rect),
        "same_as_diffuse": bool(cov.get("same_as_diffuse")),
        "min": int(arr.min()), "max": int(arr.max()),
        "mean": round(float(arr.mean()) / 255.0, 4),
        "cut_frac": round(float((arr < 128).mean()), 4),
        "opaque_frac": round(float((arr >= 128).mean()), 4),
        "key": key,
        "cache": str(cached),
    }
    return arr, stat


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None)
    ap.add_argument("--all", action="store_true",
                    help="every character folder in the character table")
    ap.add_argument("--mip", type=int, default=1, choices=[0, 1])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if not a.character and not a.all:
        ap.error("give --character <id> or --all")

    ids = []
    if a.character:
        ids = [a.character.lower()]
    else:
        import character_table
        ids = sorted(character_table.load(verbose=False)["characters"])

    rows = []
    for cid in ids:
        tex = config.WORK / cid / "textures"
        table_path = tex / "material_table.json"
        if not table_path.is_file():
            continue
        table = json.loads(table_path.read_text(encoding="utf-8"))
        char = tex / "coverage"
        char.mkdir(parents=True, exist_ok=True)
        out = {"version": DECODER_VERSION, "mip": a.mip, "materials": {}}
        done = 0
        for name, rec in sorted(table.items()):
            cov = rec.get("coverage")
            if not cov:
                continue
            res = process(name, cov, a.mip, a.force)
            if not res:
                continue
            arr, stat = res
            Image.fromarray(arr, "L").save(char / (safe(name) + "_a.png"),
                                           optimize=True)
            out["materials"][name] = stat
            done += 1
            rows.append((cid, name, stat["cut_frac"]))
            print("  %-8s %-46s cut %.2f%%  mean %.3f" %
                  (cid, name.rsplit("/", 1)[-1], stat["cut_frac"] * 100,
                   stat["mean"]), flush=True)
        (tex / "coverage.json").write_text(json.dumps(out, indent=1),
                                           encoding="utf-8")
        if done:
            print("[coverage] %s: %d mask(s)" % (cid, done), flush=True)
    if rows:
        print("\n%d coverage mask(s) decoded" % len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
