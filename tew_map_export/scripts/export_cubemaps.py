#!/usr/bin/env python3
"""Decode every env cubemap in the package: <name>_cross.png (mip0 horizontal cross, game Z-up inside views) and
<name>/face_{px,nx,py,ny,pz,nz}.png (game-space +X,-X,+Y,-Y,+Z,-Z, canonical orientation)."""
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bimage
from PIL import Image
# usage: export_cubemaps.py [PKG_DIR] [OUT_DIR]
#   PKG_DIR: folder of extracted env/*_px resources named env__<path>  (default dump/envarea_re/pkg)
#   OUT_DIR: default ./cubemaps next to this script
#   PKG may also be a .tangoresource: its env/*_px* resources are first extracted
#   (flat env__<path> names) into OUT_DIR/_pkg.
PKG = sys.argv[1] if len(sys.argv) > 1 else os.path.join('dump', 'envarea_re', 'pkg')
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cubemaps')
if PKG.lower().endswith('.tangoresource'):
    import re, tango_extract
    pk = tango_extract.Package(PKG)
    PKG = os.path.join(OUT, '_pkg')
    os.makedirs(PKG, exist_ok=True)
    for i, (a, _o, _c, _u) in enumerate(pk.entries):
        nm = pk.name_of(a).replace('\\', '/')
        low = nm.lower()
        # under the fixed name pool the textures are generated/textures/env/*.bimage;
        # keep the old env/ form working too
        if 'env/' in low and '_px' in low:
            key = nm.split('/env/', 1)[-1] if '/env/' in nm else nm[4:]
            open(os.path.join(PKG, 'env__' + re.sub(r'[^A-Za-z0-9._-]+', '__', key)),
                 'wb').write(pk.payload(i))
for p in sorted(glob.glob(PKG + '/env__*px*')):
    n = os.path.basename(p).replace('env__', '').replace('.tga', '')
    h, fs = bimage.canon_faces(p)
    os.makedirs(os.path.join(OUT, n), exist_ok=True)
    for nm, f in zip(('px', 'nx', 'py', 'ny', 'pz', 'nz'), fs):
        Image.fromarray(f).save(os.path.join(OUT, n, 'face_%s.png' % nm))
    Image.fromarray(bimage.cross(fs)).save(os.path.join(OUT, n + '_cross.png'))
    print(n, h['width'])
