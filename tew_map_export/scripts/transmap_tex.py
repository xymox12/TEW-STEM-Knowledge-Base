#!/usr/bin/env python3
"""transmap_tex.py -- decode a material's transmap/transmissionmap to RGBA PNG.

Materials with no virtual-texture rect (glass, blood/leak decal cards, foliage)
keep their colour and cut-out in a standalone `.bimage` named by the decl's
`transmap` or `transmissionmap` key:

    generated/textures/materials/glass/sd_glass_00_ng.bimage   (BC3, real alpha)

This writes `<safe>_d.png` (safe = material name with "/" -> "__") next to the
VMTR textures so tew_gltf_export.py picks it up as baseColorTexture, and records
what it wrote in `<out>/transmap.json`.

usage:
    python transmap_tex.py --pkg CHAPTER.tangoresource --materials materials.json
        --out textures [--mip 1]
"""
import argparse
import json
import os
import tempfile

import numpy as np
from PIL import Image

import bimage
import tango_extract


def find_entry(pkg, by_name, name):
    """Return the entry index for `generated/textures/<name>.bimage`."""
    want = name.replace("\\", "/").strip().lower()
    if want.endswith(".bimage"):
        want = want[:-len(".bimage")]
    cands = ["generated/textures/" + want + ".bimage"]
    if want.endswith("_ng"):
        cands.append("generated/textures/" + want[:-3] + ".bimage")
    else:
        cands.append("generated/textures/" + want + "_ng.bimage")
    for c in cands:
        if c in by_name:
            return by_name[c][0]
    base = want.rsplit("/", 1)[-1]
    for nm, ids in by_name.items():
        if nm.endswith("/" + base + ".bimage"):
            return ids[0]
    return None


def decode(blob, mip):
    with tempfile.NamedTemporaryFile(suffix=".bimage", delete=False) as fh:
        fh.write(blob)
        path = fh.name
    try:
        head, body = bimage.parse(path)
    finally:
        os.unlink(path)
    recs = sorted(head["records"], key=lambda r: -r["w"])
    target = max(recs[0]["w"] >> mip, 1)
    rec = min(recs, key=lambda r: abs(r["w"] - target))
    if not bimage.block_codec(rec):
        raise ValueError("record %dx%d is not BC1/BC3" % (rec["w"], rec["h"]))
    return bimage.decode_record(body, rec)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pkg", required=True)
    ap.add_argument("--materials", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mip", type=int, default=1)
    args = ap.parse_args(argv)

    pkg = tango_extract.Package(args.pkg)
    by_name = {}
    for i, (a, _o, _c, _u) in enumerate(pkg.entries):
        by_name.setdefault(pkg.name_of(a).replace("\\", "/").lower(), []).append(i)
    mats = json.load(open(args.materials, encoding="utf-8")).get("materials", {})
    os.makedirs(args.out, exist_ok=True)

    written, skipped, failed = [], 0, []
    cleaned = 0
    for name, m in sorted(mats.items()):
        params = m.get("params") or {}
        tex = params.get("transmap") or params.get("transmissionmap")
        if not tex or m.get("vmtr"):
            continue
        safe = name.replace("/", "__")
        target = os.path.join(args.out, safe + "_d.png")
        if params.get("diffusemap"):
            # the decl names a real diffuse map: the transmap is only the
            # transmission/cut-out mask, never the base colour.  Remove a PNG a
            # previous run wrote for this material and leave it to the VMTR /
            # placeholder path.
            if os.path.isfile(target):
                os.unlink(target)
                cleaned += 1
            skipped += 1
            continue
        if os.path.isfile(target):
            skipped += 1
            continue
        i = find_entry(pkg, by_name, tex)
        if i is None:
            failed.append({"material": name, "texture": tex, "reason": "not in package"})
            continue
        try:
            rgba = decode(pkg.payload(i), args.mip)
        except Exception as exc:
            failed.append({"material": name, "texture": tex, "reason": str(exc)})
            continue
        Image.fromarray(rgba, "RGBA").save(target, optimize=True)
        written.append({"material": name, "texture": tex,
                        "size": [int(rgba.shape[1]), int(rgba.shape[0])],
                        "alpha_below_half": round(float((rgba[..., 3] < 128).mean()), 4)})

    out = {"package": os.path.basename(args.pkg), "mip": args.mip,
           "written": len(written), "already": skipped, "cleaned": cleaned,
           "failed": failed, "textures": written}
    with open(os.path.join(args.out, "transmap.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("transmap: %d PNG written, %d skipped (diffuse/VMTR or present), %d stale removed, %d failed"
          % (len(written), skipped, cleaned, len(failed)))
    for f in failed[:8]:
        print("  [transmap] %s: %s" % (f["material"], f["reason"]))


if __name__ == "__main__":
    main()
