#!/usr/bin/env python3
"""lmb_preview.py -- top-down PNG preview of LMB level meshes."""
import sys
from PIL import Image, ImageDraw
import lmb_parse


def triangles(indices):
    """Split a u16 index buffer with 0xFFFF restarts into triangles."""
    strip = []
    for i in indices:
        if i == 0xFFFF:
            strip = []
            continue
        strip.append(i)
        if len(strip) >= 3:
            a, b, c = strip[-3], strip[-2], strip[-1]
            if (len(strip) & 1) == 0:  # alternate winding
                yield a, b, c
            else:
                yield a, c, b


def main(argv):
    path, out = argv[1], argv[2]
    x0, y0, x1, y1 = (float(v) for v in argv[3].split(",")) if len(argv) > 3 else (None,)*4
    scale = float(argv[4]) if len(argv) > 4 else 8.0
    _, subs, _, _ = lmb_parse.parse(path)

    tris = []
    for s in subs:
        if s.name.startswith("textures/common/") or "clip" in s.name:
            continue
        for a, b, c in s.triangles():
            p = (s.verts[a], s.verts[b], s.verts[c])
            # keep only triangles that overlap the crop
            if x0 is not None:
                if max(v[0] for v in p) < x0 * 128 or min(v[0] for v in p) > x1 * 128:
                    continue
                if max(v[1] for v in p) < y0 * 128 or min(v[1] for v in p) > y1 * 128:
                    continue
            tris.append((s.name, p))

    if not tris:
        print("no triangles in crop")
        return
    xs = [v[0] / 128 for _, p in tris for v in p]
    ys = [v[1] / 128 for _, p in tris for v in p]
    zs = [v[2] / 128 for _, p in tris for v in p]
    if x0 is None:
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    print("tris", len(tris), "x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f"
          % (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
    W = int((x1 - x0) * scale) + 2
    H = int((y1 - y0) * scale) + 2
    im = Image.new("RGB", (W, H), (8, 10, 12))
    d = ImageDraw.Draw(im)

    def px(x, y):
        return (1 + (x / 128 - x0) * scale, 1 + (y1 - y / 128) * scale)

    # painter: low z first
    tris.sort(key=lambda t: (t[1][0][2] + t[1][1][2] + t[1][2][2]) / 3)
    for name, p in tris:
        z = (p[0][2] + p[1][2] + p[2][2]) / 3 / 128
        t = max(0, min(1, (z - min(zs)) / (max(zs) - min(zs) + 1e-6)))
        col = (int(60 + 170 * t), int(120 + 80 * (1 - abs(t - .5) * 2)), int(200 - 120 * t))
        d.polygon([px(v[0], v[1]) for v in p], fill=col, outline=(225, 235, 240))
    im.save(out)
    print("wrote", out, W, H)


if __name__ == "__main__":
    main(sys.argv)
