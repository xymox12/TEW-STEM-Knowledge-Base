#!/usr/bin/env python3
"""bimage.py -- decoder for The Evil Within (id Tech 5 "idTech5/6 hybrid") .bimage / env cubemap files.

File layout (all integers big-endian, verified on the 22 env maps shipped in the package):

  0x00  u32  timestamp / source hash (0x545c12xx = Nov 2014 build time; differs per file)
  0x04  u8   0x09 = file version
  0x05  3B   'MIB'            (magic "BIM" stored byte-reversed after the version byte)
  0x08  u64  0x0000000000000002   (flags / version2; 2 in all files)
  0x10  u32  width of top mip
  0x14  u32  height of top mip
  0x18  u32  0 (depth/slices?)
  0x1c  u32  numLevels per face (exposed as 'fmt'; it is NOT the codec)
  0x20  u8   0x01 (cubemap? / bool)
  0x21  u32  f21 = the codec: 3 RGBA8, 8 R8, 10 BC1, 11 BC3 (formats/bimage.md s.3). Read by parse().
  0x25  u32  5
  0x29  u32  1
  0x2d  ...  (zeros)   then the image records start at 0x2e

Image record (repeated mip-major, face-minor, 6 faces per mip level):
    u32 mip   u32 face   u32 w   u32 h   u32 size   <size bytes of block-compressed data>
`size` = bytes of one face at that mip.
"""
import struct, sys, os, warnings
import numpy as np

# 2D textures (package entries such as foliage `transmap`s, character hair) use the same header and records with
# face = 0 and one record per mip.
#
# The codec is header f21 at 0x21: 3 RGBA8, 8 R8, 10 BC1, 11 BC3 (formats/bimage.md s.3). The record size is a
# check only: it must equal expected_size(codec, w, h). The old rule chose BC1/BC3 from the size alone, so a
# 4-aligned R8 record (w*h bytes) was decoded as BC3 with no error (MAPF-OI-46). The format code at 0x1c is not
# the codec.
#
FMT = {5: 'BC1', 9: 'BC1', 11: 'BC1'}   # kept for old callers; prefer block_codec()
F21_CODEC = {3: 'RGBA8', 8: 'R8', 10: 'BC1', 11: 'BC3'}   # header f21 at 0x21


def expected_size(codec, w, h):
    """Payload bytes of one record of this codec (formats/bimage.md s.2); None for an unknown codec."""
    if codec == 'RGBA8':
        return 4 * w * h
    if codec == 'R8':
        return w * h
    blocks = max(1, (w + 3) // 4) * max(1, (h + 3) // 4)
    return {'BC1': 8 * blocks, 'BC3': 16 * blocks}.get(codec)


def size_codec(rec):
    """Size-only rule (bytes per 4x4 block): 'BC1' or 'BC3', or None. Used only when f21 is not a known code."""
    blocks = max(1, (rec['w'] + 3) // 4) * max(1, (rec['h'] + 3) // 4)
    return {8 * blocks: 'BC1', 16 * blocks: 'BC3'}.get(rec['size'])


def block_codec(rec):
    """Codec of a record from f21 (set by parse()): 'BC1', 'BC3', 'R8' or 'RGBA8'. None if the record size does
    not equal that codec's size. A record without a known f21 falls back to size_codec()."""
    codec = rec.get('codec')
    if codec is None:
        return size_codec(rec)
    return codec if rec['size'] == expected_size(codec, rec['w'], rec['h']) else None


def decode_record(b, rec):
    """Decode one record of a parsed file (b = file bytes) to RGBA uint8 (h, w, 4), codec from f21.
    R8 is written as grey (R = G = B = texel, A = 255): the emission path keeps RGB only and reads one channel."""
    codec = block_codec(rec)
    if codec is None:
        raise ValueError('record %dx%d size %d does not match f21 %s (%s, expected %s bytes)' % (
            rec['w'], rec['h'], rec['size'], rec.get('f21'), F21_CODEC.get(rec.get('f21')),
            expected_size(F21_CODEC.get(rec.get('f21')), rec['w'], rec['h'])))
    w, h = rec['w'], rec['h']
    data = b[rec['off']:rec['off'] + rec['size']]
    if codec == 'BC1':
        return decode_bc1(data, w, h)
    if codec == 'BC3':
        return decode_bc3(data, w, h)
    if codec == 'R8':
        v = np.frombuffer(data, np.uint8)[:w * h].reshape(h, w)
        out = np.empty((h, w, 4), np.uint8)
        out[:, :, :3] = v[:, :, None]
        out[:, :, 3] = 255
        return out
    return np.frombuffer(data, np.uint8)[:w * h * 4].reshape(h, w, 4).copy()   # RGBA8

def parse(path):
    b = open(path, 'rb').read()
    h = dict(stamp=struct.unpack_from('>I', b, 0)[0], version=b[4], magic=b[5:8], flags=struct.unpack_from('>Q', b, 8)[0],
             width=struct.unpack_from('>I', b, 0x10)[0], height=struct.unpack_from('>I', b, 0x14)[0],
             fmt=struct.unpack_from('>I', b, 0x1c)[0], b20=b[0x20], f21=struct.unpack_from('>I', b, 0x21)[0],
             f25=struct.unpack_from('>I', b, 0x25)[0], f29=struct.unpack_from('>I', b, 0x29)[0])
    p = 0x2e
    imgs = []
    while p + 20 <= len(b):
        mip, face, w, hh, sz = struct.unpack_from('>5I', b, p)
        if face > 5 or w == 0 or w > 8192 or p + 20 + sz > len(b):
            break
        imgs.append(dict(mip=mip, face=face, w=w, h=hh, size=sz, off=p + 20))
        p += 20 + sz
    h['records'] = imgs
    h['trailing'] = len(b) - p
    codec = F21_CODEC.get(h['f21'])
    if codec is None:
        warnings.warn('%s: f21 %d is not a known codec; codec taken from record size' % (path, h['f21']))
    for r in imgs:
        r['f21'] = h['f21']
        r['codec'] = codec
    return h, b

def _rgb565(c):
    r = (c >> 11) & 31; g = (c >> 5) & 63; bb = c & 31
    return np.stack([(r * 255 + 15) // 31, (g * 255 + 31) // 63, (bb * 255 + 15) // 31], -1).astype(np.float32)

def decode_bc1(data, w, h):
    """BC1 -> uint8 RGBA (h,w,4). 4-colour mode when c0>c1 else 3-colour+transparent."""
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    a = np.frombuffer(data, np.uint8)[:bw * bh * 8].reshape(bh * bw, 8)
    c0 = a[:, 0].astype(np.uint16) | (a[:, 1].astype(np.uint16) << 8)
    c1 = a[:, 2].astype(np.uint16) | (a[:, 3].astype(np.uint16) << 8)
    idx = a[:, 4:8].copy().view('<u4')[:, 0]
    e0, e1 = _rgb565(c0), _rgb565(c1)
    four = (c0 > c1)[:, None]
    pal = np.zeros((len(c0), 4, 4), np.float32)
    pal[:, 0, :3] = e0; pal[:, 1, :3] = e1
    pal[:, 2, :3] = np.where(four, (2 * e0 + e1) / 3, (e0 + e1) / 2)
    pal[:, 3, :3] = np.where(four, (e0 + 2 * e1) / 3, 0)
    pal[:, :, 3] = 255
    pal[:, 3, 3] = np.where(four[:, 0], 255, 0)
    out = np.zeros((bh, bw, 4, 4, 4), np.uint8)
    for k in range(16):
        sel = ((idx >> (2 * k)) & 3).astype(np.int64)
        px = pal[np.arange(len(c0)), sel]
        out[:, :, k // 4, k % 4, :] = np.round(px).reshape(bh, bw, 4).astype(np.uint8)
    img = out.transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return img[:h, :w]

def decode_bc3(data, w, h):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    a = np.frombuffer(data, np.uint8)[:bw * bh * 16].reshape(bh * bw, 16)
    rgb = decode_bc1(a[:, 8:].tobytes(), w, h)
    a0 = a[:, 0].astype(np.float32); a1 = a[:, 1].astype(np.float32)
    bits = np.zeros(len(a), np.uint64)
    for i in range(6):
        bits |= a[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
    pal = np.zeros((len(a), 8), np.float32)
    pal[:, 0] = a0; pal[:, 1] = a1
    gt = (a0 > a1)
    for i in range(1, 7):
        pal[:, i + 1] = np.where(gt, ((7 - i) * a0 + i * a1) / 7, np.where(i <= 4, ((5 - i) * a0 + i * a1) / 5, 0))
    pal[:, 7] = np.where(gt, pal[:, 7], 255)
    out = np.zeros((bh, bw, 4, 4), np.uint8)
    for k in range(16):
        sel = ((bits >> np.uint64(3 * k)) & np.uint64(7)).astype(np.int64)
        out[:, :, k // 4, k % 4] = np.round(pal[np.arange(len(a)), sel]).reshape(bh, bw).astype(np.uint8)
    al = out.transpose(0, 2, 1, 3).reshape(bh * 4, bw * 4)[:h, :w]
    rgb[:, :, 3] = al
    return rgb

def faces(path, mip=0):
    """Return (header, [6 RGBA arrays]) for the given mip level."""
    h, b = parse(path)
    out = {}
    for r in h['records']:
        if r['mip'] == mip:
            out[r['face']] = decode_record(b, r) if block_codec(r) else None
    return h, [out.get(i) for i in range(6)]

if __name__ == '__main__':
    for p in sys.argv[1:]:
        h, b = parse(p)
        rec = h['records']
        print(os.path.basename(p), len(b), {k: v for k, v in h.items() if k != 'records'}, 'nrec', len(rec))
        lv = {}
        for r in rec:
            lv.setdefault(r['mip'], []).append((r['face'], r['w'], r['h'], r['size']))
        print('   ', [(m, len(v), v[0][1:]) for m, v in lv.items()])

# ---------------------------------------------------------------------------------------------------------------
# Face convention (derived by edge-continuity search over all 8^6 dihedral orientations; unique minimum on all 22 maps):
#   stored face i = game-space axis  0:+X 1:-X 2:+Y 3:-Y 4:+Z 5:-Z  (game space = Z up, right-handed)
#   canonical "inside view" of face i (viewer at centre looking along the axis, Z up (for +-Z faces: +X is image-up),
#   image right = forward x up) is  np.rot90(stored, k%4) then horizontal flip if k>=4, with k = FACE_K[i].
FACE_K = (7, 5, 6, 4, 5, 7)
FACE_NAMES = ('+X', '-X', '+Y', '-Y', '+Z', '-Z')
def canon_faces(path, mip=0):
    """6 uint8 RGB arrays (h,w,3) in canonical game-space inside views, order +X,-X,+Y,-Y,+Z,-Z."""
    h, fs = faces(path, mip)
    out = []
    for i, f in enumerate(fs):
        k = FACE_K[i]
        r = np.rot90(f[:, :, :3], k % 4)
        if k >= 4:
            r = r[:, ::-1]
        out.append(np.ascontiguousarray(r))
    return h, out

def cross(fs, pad=0):
    """Horizontal cross, game Z-up.  columns: [+Y(left), +X(front), -Y(right), -X(back)]; +Z above the front cell, -Z below.
    +-Z cells use +X as image-up, so +Z sits above '+X' seamlessly."""
    S = fs[0].shape[0]
    W = np.zeros((3 * S, 4 * S, 3), np.uint8)
    pos = {2: (1, 0), 0: (1, 1), 3: (1, 2), 1: (1, 3), 4: (0, 1), 5: (2, 1)}
    for i, (r, c) in pos.items():
        W[r * S:(r + 1) * S, c * S:(c + 1) * S] = fs[i]
    return W
