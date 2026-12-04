#!/usr/bin/env python3
"""extract_foliage_tex.py -- decode a foliage "transmap" texture from a chapter package to an RGBA PNG.

Foliage materials (e.g. models/envobjects/plant/grass/ns_foliage00_ng) keep their colour texture under the decl key
`transmap`, not `diffusemap`, so build_materials.py / the VT pipeline leave them untextured. The images are ordinary
.bimage files inside the .tangoresource (not virtual textures):

    <name>        transmap   colour atlas (BC1 or BC3, chosen by record size; ns_foliage00 is BC1)
    <base>_s_ng   spare spec R = specular, G = cut-out mask (used as alpha here), B ~ constant
    <base>_n_ng   spare bump (normal map, not used here)

usage:
    python extract_foliage_tex.py PACKAGE.tangoresource MATERIAL_NAME OUT.png [SIZE]
e.g.
    python extract_foliage_tex.py "$G\\base\\losing_grip_on_ourselves.tangoresource" ^
        models/envobjects/plant/grass/ns_foliage00_ng ..\\flythrough\\tex\\ns_foliage00.png 1024
SIZE = mip width to write (default 1024; top mip is 4096).
"""
import os, sys, tempfile
import numpy as np
from PIL import Image
import tango_extract, bimage


def find(pkg, name):
    """Find a texture resource by material name.

    The fixed name pool stores textures at `generated/textures/<material>.bimage`;
    fall back to the exact name and then to a basename match.
    """
    want = name.replace("\\", "/").lower()
    cands = [want, "generated/textures/" + want + ".bimage",
             "generated/textures/" + want + "_ng.bimage",
             "generated/textures/" + want + "_NG.bimage"]
    for i, e in enumerate(pkg.entries):
        nm = pkg.name_of(e[0]).replace("\\", "/")
        if nm.lower() in cands:
            return pkg.payload(i)
    base = want.rsplit("/", 1)[-1]
    for i, e in enumerate(pkg.entries):
        nm = pkg.name_of(e[0]).replace("\\", "/").lower()
        if nm.endswith("/" + base + ".bimage") or nm == base + ".bimage":
            return pkg.payload(i)
    raise SystemExit('not in package: ' + name)


def decode(blob, size):
    with tempfile.NamedTemporaryFile(suffix='.bimage', delete=False) as f:
        f.write(blob); path = f.name
    try:
        h, b = bimage.parse(path)
    finally:
        os.unlink(path)
    recs = [r for r in h['records'] if r['w'] == size] or [min(h['records'], key=lambda r: abs(r['w'] - size))]
    r = recs[0]
    if not bimage.block_codec(r):   # BC1 or BC3, chosen by record size (the format code doesn't say)
        raise SystemExit('record %dx%d size %d is neither BC1 nor BC3 (format code %d)' % (r['w'], r['h'], r['size'], h['fmt']))
    return bimage.decode_record(b, r)


def main(argv):
    if len(argv) < 4:
        print(__doc__); return 2
    pkg = tango_extract.Package(argv[1])
    name, out = argv[2], argv[3]
    size = int(argv[4]) if len(argv) > 4 else 1024
    base = name[:-3] if name.lower().endswith('_ng') else name
    col = decode(find(pkg, name), size)
    msk = decode(find(pkg, base + '_s_ng'), size)
    rgba = np.dstack([col[..., :3], msk[..., 1]])
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    Image.fromarray(rgba, 'RGBA').save(out, optimize=True)
    print('wrote', out, rgba.shape, 'alpha>127: %.1f%%' % (100 * (rgba[..., 3] > 127).mean()))


if __name__ == '__main__':
    sys.exit(main(sys.argv))
