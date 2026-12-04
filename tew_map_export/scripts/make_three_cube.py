#!/usr/bin/env python3
"""make_three_cube.py  <bimage env map> <out prefix> [size]
Writes <prefix>_{px,nx,py,ny,pz,nz}.png for THREE.CubeTexture ([px,nx,py,ny,pz,nz] = GL cube slots, r160).

Convention-proof construction: for every texel of every slot we compute the three.js lookup direction exactly as the
shader does (non-render-target CubeTexture: GL dir = (-Dx, Dy, Dz); GL face/uv rules), convert the three direction
(Y-up) to game space (Z-up):  game (x,y,z) = three (x, -z, y),  and sample the game-space cubemap that bimage.canon_faces
produced (continuity-verified).  Verified with a render in three (see out/screens/cube_check_*.png).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import bimage

AX = [np.array(a, float) for a in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]]
def view_axes(i):
    f = AX[i]
    up = np.array([0, 0, 1.]) if abs(f[2]) < .5 else np.array([1., 0, 0])
    return f, up, np.cross(f, up)

def sample_cube(cf, d):
    """cf: 6 canonical RGB faces (+X,-X,+Y,-Y,+Z,-Z); d: (...,3) game-space directions -> float RGB (...,3), bilinear."""
    S = cf[0].shape[0]
    a = np.abs(d)
    major = np.argmax(a, -1)
    sign = np.take_along_axis(d, major[..., None], -1)[..., 0] > 0
    face = major * 2 + (~sign).astype(int)
    out = np.zeros(d.shape, np.float32)
    for i in range(6):
        m = face == i
        if not m.any():
            continue
        f, up, r = view_axes(i)
        dd = d[m]
        den = np.abs(dd @ f)
        x = (dd @ r) / den
        y = -(dd @ up) / den
        px = (x + 1) / 2 * S - 0.5
        py = (y + 1) / 2 * S - 0.5
        x0 = np.floor(px).astype(int); y0 = np.floor(py).astype(int)
        fx = (px - x0)[:, None]; fy = (py - y0)[:, None]
        im = cf[i].astype(np.float32)
        def g(xx, yy):
            return im[np.clip(yy, 0, S - 1), np.clip(xx, 0, S - 1)]
        out[m] = (g(x0, y0) * (1 - fx) * (1 - fy) + g(x0 + 1, y0) * fx * (1 - fy) +
                  g(x0, y0 + 1) * (1 - fx) * fy + g(x0 + 1, y0 + 1) * fx * fy)
    return out

def gl_slot_dirs(slot, n):
    """GL cube direction for pixel centres of slot (rows top->bottom, cols left->right)."""
    s = (np.arange(n) + 0.5) / n * 2 - 1
    sc, tc = np.meshgrid(s, s)      # sc varies with column, tc with row
    one = np.ones_like(sc)
    if slot == 0:   v = (one, -tc, -sc)       # +X : sc=-rz, tc=-ry
    elif slot == 1: v = (-one, -tc, sc)       # -X : sc=+rz, tc=-ry
    elif slot == 2: v = (sc, one, tc)         # +Y : sc=+rx, tc=+rz
    elif slot == 3: v = (sc, -one, -tc)       # -Y : sc=+rx, tc=-rz
    elif slot == 4: v = (sc, -tc, one)        # +Z : sc=+rx, tc=-ry
    else:           v = (-sc, -tc, -one)      # -Z : sc=-rx, tc=-ry
    return np.stack(v, -1)

def three_dirs_game(slot, n):
    G = gl_slot_dirs(slot, n)
    D = G * np.array([-1, 1, 1.])            # three direction (shader flips x)
    game = np.stack([D[..., 0], -D[..., 2], D[..., 1]], -1)
    return game

def main(src, prefix, size=None, mip=0):
    h, cf = bimage.canon_faces(src, mip)
    n = size or cf[0].shape[0]
    for slot, name in enumerate(('px', 'nx', 'py', 'ny', 'pz', 'nz')):
        img = sample_cube(cf, three_dirs_game(slot, n))
        Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8)).save('%s_%s.png' % (prefix, name))
    return cf

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
