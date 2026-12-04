#!/usr/bin/env python3
"""Build replacement slot-1 (diffuse) tiles for the clothes virtual texture.

The clothes rect in ``common_vmtr.vmtr`` is ``(26880, 26880, 3840, 3840)``.
Its mip chain is 3840, 1920, 960, 480, 240, 120, 60 (mips 0-6), which maps to
1024 + 256 + 64 + 16 + 4 + 1 + 1 = 1366 page records.

Page geometry (verified against shipped pages):

* 128 x 128 decoder slot, 120 x 120 page core, 4-texel border;
* the slot is the 128 x 128 atlas window whose top-left is the core origin
  minus 4, so the border is the neighbouring atlas content;
* mips 0-5 are page aligned; the mip-6 rect is 60 x 60 inside the bottom-right
  quadrant of its page core.

The game's decoder writes six 128x128 slots.  Slot 1 (``out + 0x10000``) is
the YCoCg diffuse: R = Co, G = Cg, A = Y, B = 0.  ``FUN_1402dd2c0`` builds it
from the **first** codestream segment (page-header field ``+0x0a``), not from
field ``+0x10``: the field +0x10 plane is decoded first and then expanded into
slot 2, and the first segment is decoded last into slot 1.  A replacement must
therefore replace ``record[0x68 : 0x68 + field_0x0a]`` and set field +0x0a.

The target YCoCg arrays in this module are validated against the source by
``patch_vt_pages.py validate`` (PSNR ~54 dB, max diff 1).  The **bitstream
encoder** is not solved: stock jxrlib/imagecodecs output is not accepted by the
game's decoder (see ``docs/b7_status.md``), so no page tiles are produced here.

Nothing here writes files.
"""
import struct

import numpy as np
from PIL import Image

RECT = (26880, 26880, 3840, 3840)
MIPS = 7
PAGE = 128
CORE = 120
BORDER = 4

# The first codestream segment is the diffuse plane.  Its length is at +0x0a;
# the other field values are lengths of the following plane segments.
FIELD_DIFFUSE = 0x0A

MAX_DIFFUSE = 0xFFFF


def page_range_mip(mip, rect=RECT):
    """Inclusive page range (px0, px1, py0, py1) for ``rect``."""
    rx, ry, rw, rh = rect
    return ((rx >> mip) // CORE, ((rx + rw - 1) >> mip) // CORE,
            (ry >> mip) // CORE, ((ry + rh - 1) >> mip) // CORE)


def pages(rect=RECT):
    """All (mip, px, py) that ``rect`` needs, mips 0-6."""
    out = []
    for mip in range(MIPS):
        px0, px1, py0, py1 = page_range_mip(mip, rect)
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                out.append((mip, px, py))
    return out


def load_source(path):
    """Load a source image as H x W x 3 uint8.  Supports .bimage and images."""
    path = str(path)
    if path.lower().endswith(".bimage"):
        import config
        config.add_reference_scripts_to_path()
        import bimage_header
        data = open(path, "rb").read()
        h = bimage_header.parse_bytes(data)
        rgba = bimage_header.decode_rgba(data, h, face=0, mip=0)
        return np.ascontiguousarray(rgba[..., :3])
    im = Image.open(path).convert("RGB")
    return np.array(im, dtype=np.uint8)


def build_mips(rgb, top=3840):
    """Resample the source to the rect top mip, then box-filter the chain."""
    im = Image.fromarray(np.ascontiguousarray(rgb, dtype=np.uint8), "RGB")
    if im.size != (top, top):
        im = im.resize((top, top), Image.LANCZOS)
    mips = [np.array(im, dtype=np.uint8)]
    while len(mips) < MIPS:
        w = max(1, mips[-1].shape[1] // 2)
        h = max(1, mips[-1].shape[0] // 2)
        mips.append(np.array(Image.fromarray(mips[-1]).resize((w, h), Image.BOX),
                             dtype=np.uint8))
    return mips


def rgb_to_ycocg(rgb):
    """R = Co, G = Cg, A = Y, B = 0 (the inverse used by vt_extract)."""
    q = rgb.astype(np.float32)
    r, g, b = q[..., 0], q[..., 1], q[..., 2]
    out = np.empty(rgb.shape[:2] + (4,), np.uint8)
    out[..., 0] = np.clip(np.rint(0.5 * (r - b) + 128.0), 0, 255)
    out[..., 1] = np.clip(np.rint(0.25 * (2.0 * g - r - b) + 128.0), 0, 255)
    out[..., 2] = 0
    out[..., 3] = np.clip(np.rint(0.25 * r + 0.5 * g + 0.25 * b), 0, 255)
    return out


def ycocg_to_rgb(yc):
    co = yc[..., 0].astype(np.int16) - 128
    cg = yc[..., 1].astype(np.int16) - 128
    y = yc[..., 3].astype(np.int16)
    t = y - cg
    out = np.empty(yc.shape[:2] + (3,), np.uint8)
    out[..., 0] = np.clip(t + co, 0, 255)
    out[..., 1] = np.clip(y + cg, 0, 255)
    out[..., 2] = np.clip(t - co, 0, 255)
    return out


def patch_slot1(orig_slot1, ref_yc, mip, px, py, rect=RECT):
    """Return a 128 x 128 slot with the ref content where it is inside the rect.

    ``orig_slot1`` is the game-decoded original slot (border included), so the
    pixels outside the rect (the outer border and, at mip 6, most of the page)
    stay byte-identical.
    """
    slot = np.array(orig_slot1, dtype=np.uint8, copy=True)
    cx, cy = px * CORE, py * CORE
    ox, oy = rect[0] >> mip, rect[1] >> mip
    lx0, ly0 = cx - BORDER - ox, cy - BORDER - oy
    rh, rw = ref_yc.shape[:2]
    rx0, rx1 = max(0, lx0), min(rw, lx0 + PAGE)
    ry0, ry1 = max(0, ly0), min(rh, ly0 + PAGE)
    if rx0 < rx1 and ry0 < ry1:
        slot[ry0 - ly0:ry1 - ly0, rx0 - lx0:rx1 - lx0] = \
            ref_yc[ry0:ry1, rx0:rx1]
    return slot


def target_slot(orig_slot1, ref_yc, mip, px, py, rect=RECT):
    """Build the 128 x 128 slot used for encoding.

    ``patch_slot1`` fills the core and the 4-texel border from the source
    wherever the rect has a neighbouring page.  For mips 0-5 this function also
    fills the outermost border ring at the rect boundary by clamping to the
    source edge, so modded pages share their borders instead of keeping the
    unmodded atlas border.  Mip 6 is a single page whose rect is a 60 x 60
    corner of the core; it keeps the ``patch_slot1`` result.
    """
    slot = patch_slot1(orig_slot1, ref_yc, mip, px, py, rect)
    if mip >= MIPS - 1:
        return slot
    ox, oy = rect[0] >> mip, rect[1] >> mip
    lx0 = px * CORE - BORDER - ox
    ly0 = py * CORE - BORDER - oy
    rh, rw = ref_yc.shape[:2]
    ring = list(range(BORDER)) + list(range(PAGE - BORDER, PAGE))
    for j in ring:
        sy = min(max(ly0 + j, 0), rh - 1)
        for i in range(PAGE):
            sx = min(max(lx0 + i, 0), rw - 1)
            slot[j, i] = ref_yc[sy, sx]
    for i in ring:
        sx = min(max(lx0 + i, 0), rw - 1)
        for j in range(PAGE):
            sy = min(max(ly0 + j, 0), rh - 1)
            slot[j, i] = ref_yc[sy, sx]
    return slot


def _be16(buf, off):
    return struct.unpack_from(">H", buf, off)[0]


def record_diffuse_length(rec):
    return _be16(rec, 0x28 + FIELD_DIFFUSE)


def rebuild_record(rec, tile):
    """Replace the first (diffuse) segment and pad to the 0x40 alignment.

    ``tile`` must be a raw codestream segment produced by an encoder that the
    game's decoder accepts.  Stock jxrlib output is not accepted; see
    ``docs/b7_status.md``.  Keeping the rest of the record byte-exact keeps the
    other five planes, the fallback colours and the engine links untouched.
    """
    if not tile:
        raise ValueError("empty diffuse tile")
    if len(tile) > MAX_DIFFUSE:
        raise ValueError("diffuse tile %d > %d bytes" % (len(tile), MAX_DIFFUSE))
    old = _be16(rec, 0x28 + FIELD_DIFFUSE)
    if 0x68 + old > len(rec):
        raise ValueError("diffuse segment exceeds the record")
    body = bytearray(rec[:0x68] + tile + rec[0x68 + old:])
    struct.pack_into(">H", body, 0x28 + FIELD_DIFFUSE, len(tile))
    pad = (-len(body)) % 0x40
    if pad:
        body += b"\x00" * pad
    return bytes(body), len(tile)


def reference_for(mips, mip):
    return rgb_to_ycocg(mips[mip])
