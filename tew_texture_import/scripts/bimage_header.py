"""Big-endian ``.bimage`` header reader, on top of the map pipeline's decoder.

The layout is documented in ``tew_map_export/scripts/bimage.py`` and repeated
here in field names only; the block codecs themselves are imported from that
module, never copied.  This file adds what the survey needs and the reference
decoder does not expose:

* parsing from a bytes object (package payloads are decompressed in memory),
* the header words named: ``texture_type`` at 0x0c, ``num_levels`` at 0x1c,
  ``b20`` at 0x20, ``format`` at 0x21, ``filter`` at 0x25, ``repeat`` at 0x29,
* the mip/face table summarised into ``mip_count`` / ``face_count`` /
  ``faces_per_mip``,
* the codec from the header format word (the record size alone cannot separate
  BC3 from R8 at 1 byte/pixel; 10 = BC1, 11 = BC3, 8 = R8, 3 = RGBA8),
* alpha capability from the codec and the BC1 3-colour mode.

Nothing here writes files.
"""
import struct

import numpy as np

import bimage  # tew_map_export/scripts/bimage.py (appended to sys.path by config)

HEADER_SIZE = 0x2E
RECORD_SIZE = 20

# Header word 0x21.  Verified against all 27,018 package entries and the exe's
# D3DFMT_FromOpts switch; see docs/bimage_format.md.
FORMAT_CODEC = {3: "RGBA8", 4: "RGBA8", 8: "R8", 9: "R8", 10: "BC1", 11: "BC3"}


def parse_bytes(b):
    """Parse one ``.bimage`` payload.  Returns a dict (no pixel decoding)."""
    if len(b) < HEADER_SIZE:
        raise ValueError("payload too short: %d bytes" % len(b))
    h = {
        "stamp": struct.unpack_from(">I", b, 0x00)[0],
        "version": b[0x04],
        "magic": b[0x05:0x08].decode("latin-1"),
        "flags_u64": struct.unpack_from(">Q", b, 0x08)[0],
        "texture_type": struct.unpack_from(">I", b, 0x0c)[0],
        "width": struct.unpack_from(">I", b, 0x10)[0],
        "height": struct.unpack_from(">I", b, 0x14)[0],
        "depth": struct.unpack_from(">I", b, 0x18)[0],
        # Historical name: 0x1c is numLevels, not a format code.
        "fmt": struct.unpack_from(">I", b, 0x1C)[0],
        "num_levels": struct.unpack_from(">I", b, 0x1C)[0],
        "b20": b[0x20],
        "format": struct.unpack_from(">I", b, 0x21)[0],
        "f21": struct.unpack_from(">I", b, 0x21)[0],
        "filter": struct.unpack_from(">I", b, 0x25)[0],
        "f25": struct.unpack_from(">I", b, 0x25)[0],
        "repeat": struct.unpack_from(">I", b, 0x29)[0],
        "f29": struct.unpack_from(">I", b, 0x29)[0],
        "reserved_2d": b[0x2d],
    }

    p = HEADER_SIZE
    recs = []
    while p + RECORD_SIZE <= len(b):
        mip, face, w, hh, sz = struct.unpack_from(">5I", b, p)
        if face > 5 or w == 0 or w > 8192 or p + RECORD_SIZE + sz > len(b):
            break
        recs.append({"mip": mip, "face": face, "w": w, "h": hh,
                     "size": sz, "off": p + RECORD_SIZE})
        p += RECORD_SIZE + sz
    h["records"] = recs
    h["records_end"] = p
    h["trailing"] = len(b) - p
    h["mip_count"] = (max((r["mip"] for r in recs), default=-1) + 1)
    h["face_count"] = len({r["face"] for r in recs})
    per_mip = {}
    for r in recs:
        per_mip.setdefault(r["mip"], set()).add(r["face"])
    h["faces_per_mip"] = sorted({len(v) for v in per_mip.values()})
    top = min(recs, key=lambda r: r["mip"]) if recs else None
    if top:
        h["top_mip"] = top["mip"]
        h["top_record"] = dict(top)
        blocks = max(1, (top["w"] + 3) // 4) * max(1, (top["h"] + 3) // 4)
        h["top_blocks"] = blocks
        codec = FORMAT_CODEC.get(h.get("format"))
        bpb = top["size"] / float(blocks)
        if codec is None:
            # Fallback for a malformed/unknown format word: use the record size.
            codec = bimage.block_codec(top)
            if codec is None:
                pixels = top["w"] * top["h"]
                if top["size"] == pixels * 4:
                    codec = "RGBA8"
                elif top["size"] == pixels * 2:
                    codec = "RG16"
                elif top["size"] == pixels:
                    codec = "R8"
                else:
                    codec = "other"
        h["top_codec"] = codec
        h["top_bytes_per_block"] = bpb if codec in ("BC1", "BC3") else None
        h["top_bytes_per_pixel"] = top["size"] / float(top["w"] * top["h"])
    else:
        h.update(top_mip=None, top_record=None, top_codec=None,
                 top_bytes_per_block=None, top_blocks=None, top_bytes_per_pixel=None)
    # Codec histogram over all records.  The header format word decides; the
    # size-only fallback cannot separate BC3 from R8.
    codec = FORMAT_CODEC.get(h.get("format"))
    codecs = {codec: len(recs)} if codec else {}
    if not codecs:
        for r in recs:
            c = bimage.block_codec(r)
            codecs[c or "other"] = codecs.get(c or "other", 0) + 1
    h["codecs"] = codecs

    h["alpha"] = _alpha(h, b)
    return h


def _alpha(h, b):
    """Best-effort alpha statement from the codec and the BC1 endpoint order."""
    codec = h.get("top_codec")
    if codec == "BC3":
        return "BC3 8-bit alpha"
    if codec == "RGBA8":
        return "uncompressed RGBA8 (8-bit alpha)"
    if codec == "BC1":
        # BC1 has 1-bit alpha only in 3-colour mode (c0 <= c1 in some blocks).
        rec = h.get("top_record")
        if not rec:
            return "BC1"
        data = b[rec["off"]:rec["off"] + rec["size"]]
        three = 0
        blocks = max(1, (rec["w"] + 3) // 4) * max(1, (rec["h"] + 3) // 4)
        for i in range(blocks):
            o = i * 8
            if o + 4 > len(data):
                break
            c0, c1 = struct.unpack_from("<HH", data, o)
            if c0 <= c1:
                three += 1
        if three == 0:
            return "BC1 opaque (4-colour only)"
        return "BC1 1-bit alpha (%d/%d blocks 3-colour)" % (three, blocks)
    if codec in ("R8", "RG16"):
        return "no alpha (%s)" % codec
    return "unknown"


def decode_rgba(b, h, face=0, mip=0):
    """Decode one record to RGBA uint8.  Handles BC1/BC3/R8/RGBA8."""
    for r in h["records"]:
        if r["face"] == face and r["mip"] == mip:
            return decode_record_rgba(b, r, h.get("format"))
    raise KeyError("no record for face=%d mip=%d" % (face, mip))


def decode_record_rgba(b, rec, format_word=None):
    """Decode one record to (h, w, 4) uint8 using the header format word."""
    codec = FORMAT_CODEC.get(format_word)
    data = b[rec["off"]:rec["off"] + rec["size"]]
    if codec == "BC1":
        return bimage.decode_bc1(data, rec["w"], rec["h"])
    if codec == "BC3":
        return bimage.decode_bc3(data, rec["w"], rec["h"])
    if codec == "R8":
        a = np.frombuffer(data, np.uint8)[:rec["w"] * rec["h"]].reshape(rec["h"], rec["w"])
        return np.stack([a, a, a, np.full_like(a, 255)], -1)
    if codec == "RGBA8":
        return np.frombuffer(data, np.uint8)[:rec["w"] * rec["h"] * 4].reshape(
            rec["h"], rec["w"], 4).copy()
    # Fallback: the record size can still separate BC1/BC3.
    return bimage.decode_record(b, rec)

