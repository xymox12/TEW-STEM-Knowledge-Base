#!/usr/bin/env python3
"""Write The Evil Within plain ``.bimage`` files from PNG/TGA images.

The header is built from fields, never copied from a donor.  Field meanings and
the per-role conventions are in ``docs/bimage_format.md``:

    0x00 u32 sourceFileTime       (accepted but not validated by the loader)
    0x04 u8  9 + "MIB"            (magic 0x094D4942)
    0x08 u32 reserved             (0)
    0x0c u32 textureType          (0 = 2D, 2 = cubemap)
    0x10 u32 width                (low 16 bits used)
    0x14 u32 height
    0x18 u32 depth                (0 for 2D)
    0x1c u32 numLevels
    0x20 u8  b20                  (cube/source flag; 0 for 2D)
    0x21 u32 format               (10 BC1, 11 BC3, 8 R8, 3 RGBA8)
    0x25 u32 filter               (sampler)
    0x29 u32 repeat               (sampler)
    0x2d u8  reserved             (0)
    0x2e ... 20-byte records: level, face, w, h, dataSize, payload

Usage:
    # build
    python scripts/bimage_writer.py --in diffuse.png --out diffuse.bimage ^
        --role diffuse --mips auto

    # inspect any .bimage, field by field
    python scripts/bimage_writer.py --inspect file.bimage
    python scripts/bimage_writer.py --inspect file.bimage --json

The BC1/BC3 encoder is ``etcpak`` (installed in the project venv).  It encodes
real BC1 (8 B/block) and BC3 (16 B/block); see the validation report for a
quality comparison.  Mips are the game's 2x2 box average in 8-bit space.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

try:
    import etcpak
except ImportError:  # pragma: no cover
    etcpak = None

HEADER_SIZE = 0x2E
RECORD_SIZE = 20
MAGIC = 0x094D4942
VERSION = 9

FORMAT_BY_CODEC = {"BC1": 10, "BC3": 11, "R8": 8, "RGBA8": 3}
CODEC_BY_FORMAT = {v: k for k, v in FORMAT_BY_CODEC.items()}
BLOCK_CODECS = ("BC1", "BC3")

# Defaults observed on the shipped character maps.  ``filter`` and ``repeat``
# are sampler states, not colour formats (docs/bimage_format.md section 4).
ROLE_DEFAULTS = {
    "diffuse":     {"codec": "BC1", "filter": 5, "repeat": 0},
    "normal":      {"codec": "BC1", "filter": 5, "repeat": 0},
    "spec":        {"codec": "BC1", "filter": 5, "repeat": 0},
    "power":       {"codec": "BC1", "filter": 5, "repeat": 0},
    "mask":        {"codec": "BC1", "filter": 5, "repeat": 0},
    "materialmap": {"codec": "R8",  "filter": 1, "repeat": 0, "mips": "none"},
    "detailnormal": {"codec": "BC3", "filter": 4, "repeat": 0},
    "raw":         {"codec": "RGBA8", "filter": 5, "repeat": 0},
}


def load_image(path):
    im = Image.open(path)
    if im.mode not in ("RGBA", "RGB", "L", "LA"):
        im = im.convert("RGBA")
    return im


def to_rgba(im):
    if im.mode == "RGBA":
        return np.asarray(im, dtype=np.uint8).copy()
    if im.mode == "RGB":
        a = np.asarray(im, dtype=np.uint8)
        return np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
    if im.mode == "L":
        a = np.asarray(im, dtype=np.uint8)
        return np.dstack([a, a, a, np.full(a.shape[:2], 255, np.uint8)])
    if im.mode == "LA":
        a = np.asarray(im, dtype=np.uint8)
        return np.dstack([a[..., 0], a[..., 0], a[..., 0], a[..., 1]])
    raise ValueError("unsupported image mode %s" % im.mode)


def to_gray(rgba):
    # The shipped single-channel maps use the red channel; for a grey source
    # R=G=B, so this is the same thing.  Avoid a luminance matrix that would
    # change authored values.
    return rgba[..., 0].copy()


def box_downsample(a):
    """2x2 box average, dropping an odd last row/column (the game's filter)."""
    h, w = a.shape[:2]
    nh, nw = max(1, h // 2), max(1, w // 2)
    b = a[:nh * 2, :nw * 2].astype(np.float32)
    d = b.reshape(nh, 2, nw, 2, -1).mean((1, 3))
    return np.clip(np.round(d), 0, 255).astype(np.uint8)


def make_mips(rgba, mode="auto", codec="BC1", top_size=None):
    """Return a list of RGBA arrays, top level first.

    mode:
      none    one level
      engine  the engine's source rule: one level for a non-power-of-two top
              size; for block formats stop before a level whose width or height
              is not a multiple of 4
      auto    full chain down to the last level whose width and height are
              multiples of 4 (same as engine for POT and for 1920/3840, but it
              still mips a power-of-two top)
      full    continue to 1x1 (pads sub-4 levels at encode time)
    """
    if top_size is not None:
        rgba = np.asarray(Image.fromarray(rgba).resize(top_size, Image.LANCZOS))
    levels = [rgba]
    if mode == "none":
        return levels
    h, w = rgba.shape[:2]
    if mode == "engine" and (w & (w - 1) or h & (h - 1)):
        return levels
    block = codec in BLOCK_CODECS
    while True:
        h, w = levels[-1].shape[:2]
        if w <= 1 and h <= 1:
            break
        if mode == "full":
            if w == 1 and h == 1:
                break
        else:
            if block and (w < 8 or h < 8):
                break
            nw, nh = max(1, w // 2), max(1, h // 2)
            if block and ((nw & 3) or (nh & 3)):
                break
        levels.append(box_downsample(levels[-1]))
        if levels[-1].shape[0] == 1 and levels[-1].shape[1] == 1:
            break
    return levels


def pad_to_4(rgba):
    h, w = rgba.shape[:2]
    ph, pw = (h + 3) & ~3, (w + 3) & ~3
    if ph == h and pw == w:
        return np.ascontiguousarray(rgba)
    out = np.empty((ph, pw, 4), np.uint8)
    out[:h, :w] = rgba
    out[h:, :w] = rgba[h - 1:h, :w]
    out[:, w:] = out[:, w - 1:w]
    return np.ascontiguousarray(out)


def encode_record(rgba, codec):
    """Return the payload bytes for one mip and the record width/height."""
    h, w = rgba.shape[:2]
    if codec == "BC1":
        p = pad_to_4(rgba)
        if etcpak is None:
            raise RuntimeError("etcpak is not installed in this venv")
        return etcpak.compress_bc1(p, p.shape[1], p.shape[0])
    if codec == "BC3":
        p = pad_to_4(rgba)
        if etcpak is None:
            raise RuntimeError("etcpak is not installed in this venv")
        return etcpak.compress_bc3(p, p.shape[1], p.shape[0])
    if codec == "R8":
        return to_gray(rgba).tobytes()
    if codec == "RGBA8":
        return np.ascontiguousarray(rgba).tobytes()
    raise ValueError("unknown codec %s" % codec)


def build_bimage(mips=None, codec="BC1", stamp=0, texture_type=0, depth=0, filter=5,
                 repeat=0, b20=0, payloads=None, records=None, num_levels=None):
    """Build a complete .bimage.

    ``mips`` is a list of RGBA arrays for a 2D texture.  ``records`` can be
    supplied instead for a cubemap or for an exact header round trip; each
    record is ``{"level", "face", "rgba", "payload"?}``.  ``payloads`` may
    supply pre-encoded bytes for the ``mips`` form.
    """
    if records is None:
        if not mips:
            raise ValueError("no mips")
        if payloads is not None and len(payloads) != len(mips):
            raise ValueError("payload count does not match mip count")
        records = []
        for i, rgba in enumerate(mips):
            records.append({"level": i, "face": 0, "rgba": rgba,
                            "payload": payloads[i] if payloads is not None else None})
    if not records:
        raise ValueError("no records")
    top = records[0]
    top_h, top_w = top["rgba"].shape[:2]
    if num_levels is None:
        num_levels = max(r["level"] for r in records) + 1
    f21 = FORMAT_BY_CODEC[codec]
    out = bytearray()
    out += struct.pack(">I", stamp & 0xffffffff)
    out += bytes([VERSION]) + b"MIB"
    out += struct.pack(">I", 0)                  # 0x08 reserved
    out += struct.pack(">I", texture_type & 0xffffffff)  # 0x0c
    out += struct.pack(">I", top_w & 0xffffffff)  # 0x10
    out += struct.pack(">I", top_h & 0xffffffff)  # 0x14
    out += struct.pack(">I", depth & 0xffffffff)  # 0x18
    out += struct.pack(">I", num_levels & 0xffffffff)  # 0x1c
    out += bytes([b20 & 0xff])                   # 0x20
    out += struct.pack(">I", f21)                # 0x21
    out += struct.pack(">I", filter & 0xffffffff)  # 0x25
    out += struct.pack(">I", repeat & 0xffffffff)  # 0x29
    out += bytes([0])                            # 0x2d
    assert len(out) == HEADER_SIZE, len(out)
    written = []
    for rec in records:
        rgba = rec["rgba"]
        h, w = rgba.shape[:2]
        data = rec.get("payload")
        if data is None:
            data = encode_record(rgba, codec)
        blocks = max(1, (w + 3) // 4) * max(1, (h + 3) // 4)
        expected = {"BC1": blocks * 8, "BC3": blocks * 16,
                    "R8": w * h, "RGBA8": w * h * 4}[codec]
        if len(data) != expected:
            raise ValueError("level %d face %d: %d bytes, expected %d for %s %dx%d"
                             % (rec["level"], rec["face"], len(data), expected,
                                codec, w, h))
        out += struct.pack(">5I", rec["level"], rec["face"], w, h, len(data))
        out += data
        written.append({"level": rec["level"], "face": rec["face"], "w": w, "h": h,
                        "offset": len(out) - len(data), "size": len(data)})
    return bytes(out), {
        "stamp": stamp & 0xffffffff, "version": VERSION, "texture_type": texture_type,
        "width": top_w, "height": top_h, "depth": depth, "num_levels": num_levels,
        "b20": b20, "format": f21, "codec": codec, "filter": filter,
        "repeat": repeat, "records": written, "bytes": len(out),
    }


def encode_image(img, role="diffuse", codec=None, alpha="auto", mips="auto",
                 normal_convention="gl", top_size=None, stamp=0,
                 filter=None, repeat=None, b20=0):
    """Load/convert one image and return (bimage_bytes, metadata)."""
    rgba = to_rgba(img)
    defaults = dict(ROLE_DEFAULTS.get(role, ROLE_DEFAULTS["raw"]))
    if codec is None:
        codec = defaults["codec"]
    codec = codec.upper()
    if role == "diffuse" and codec == "BC1" and alpha != "bc1":
        if alpha == "bc3" or (alpha == "auto" and np.any(rgba[..., 3] != 255)):
            codec = "BC3"
    if role == "normal" and normal_convention in ("gl", "opengl"):
        rgba = rgba.copy()
        rgba[..., 1] = 255 - rgba[..., 1]
    if filter is None:
        filter = defaults.get("filter", 5)
    if repeat is None:
        repeat = defaults.get("repeat", 0)
    if mips == "default":
        mips = defaults.get("mips", "auto")
    levels = make_mips(rgba, mode=mips, codec=codec, top_size=top_size)
    raw, meta = build_bimage(levels, codec, stamp=stamp, filter=filter,
                             repeat=repeat, b20=b20)
    meta.update({
        "role": role,
        "source_size": [int(rgba.shape[1]), int(rgba.shape[0])],
        "mip_sizes": [[int(a.shape[1]), int(a.shape[0])] for a in levels],
        "sha256": hashlib.sha256(raw).hexdigest(),
    })
    return raw, meta


def inspect_bytes(data):
    """Return a dict with every header field and record, using the A/B names."""
    if len(data) < HEADER_SIZE:
        raise ValueError("too short for a .bimage header")
    h = {
        "stamp": struct.unpack_from(">I", data, 0x00)[0],
        "version": data[0x04],
        "magic": data[0x05:0x08].decode("latin-1"),
        "magic_word": struct.unpack_from(">I", data, 0x04)[0],
        "reserved_08": struct.unpack_from(">I", data, 0x08)[0],
        "texture_type": struct.unpack_from(">I", data, 0x0c)[0],
        "width": struct.unpack_from(">I", data, 0x10)[0],
        "height": struct.unpack_from(">I", data, 0x14)[0],
        "depth": struct.unpack_from(">I", data, 0x18)[0],
        "num_levels": struct.unpack_from(">I", data, 0x1c)[0],
        "b20": data[0x20],
        "format": struct.unpack_from(">I", data, 0x21)[0],
        "filter": struct.unpack_from(">I", data, 0x25)[0],
        "repeat": struct.unpack_from(">I", data, 0x29)[0],
        "reserved_2d": data[0x2d],
    }
    h["codec"] = CODEC_BY_FORMAT.get(h["format"], "unknown")
    h["texture_type_name"] = {0: "2D", 1: "3D", 2: "cubemap"}.get(
        h["texture_type"], "unknown")
    p = HEADER_SIZE
    recs = []
    while p + RECORD_SIZE <= len(data):
        level, face, w, hh, sz = struct.unpack_from(">5I", data, p)
        if face > 5 or w == 0 or w > 8192 or p + RECORD_SIZE + sz > len(data):
            break
        recs.append({"level": level, "face": face, "width": w, "height": hh,
                     "size": sz, "header_offset": p, "data_offset": p + RECORD_SIZE})
        p += RECORD_SIZE + sz
    h["records"] = recs
    h["records_end"] = p
    h["trailing"] = len(data) - p
    return h


def format_inspection(h, name=None):
    lines = []
    if name:
        lines.append("file: %s" % name)
    lines.append("header (0x00..0x2d)")
    lines.append("  0x00 stamp          0x%08x (%d)" % (h["stamp"], h["stamp"]))
    lines.append("  0x04 version/magic  %d / '%s' (word 0x%08x)"
                 % (h["version"], h["magic"], h["magic_word"]))
    lines.append("  0x08 reserved       %d" % h["reserved_08"])
    lines.append("  0x0c texture_type   %d (%s)" % (h["texture_type"], h["texture_type_name"]))
    lines.append("  0x10 width          %d" % h["width"])
    lines.append("  0x14 height         %d" % h["height"])
    lines.append("  0x18 depth          %d" % h["depth"])
    lines.append("  0x1c num_levels     %d" % h["num_levels"])
    lines.append("  0x20 b20            %d" % h["b20"])
    lines.append("  0x21 format         %d (%s)" % (h["format"], h["codec"]))
    lines.append("  0x25 filter         %d" % h["filter"])
    lines.append("  0x29 repeat         %d" % h["repeat"])
    lines.append("  0x2d reserved       %d" % h["reserved_2d"])
    lines.append("records: %d" % len(h["records"]))
    for r in h["records"]:
        lines.append("  level %2d face %d  %4dx%-4d  %8d B  hdr 0x%x  data 0x%x"
                     % (r["level"], r["face"], r["width"], r["height"],
                        r["size"], r["header_offset"], r["data_offset"]))
    lines.append("trailing bytes: %d" % h["trailing"])
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="src", help="PNG/TGA input, or .bimage with --inspect")
    ap.add_argument("--out", help="output .bimage")
    ap.add_argument("--role", default="diffuse",
                    choices=sorted(ROLE_DEFAULTS))
    ap.add_argument("--codec", default=None, choices=["bc1", "bc3", "r8", "rgba8"])
    ap.add_argument("--alpha", default="auto", choices=["auto", "bc1", "bc3"])
    ap.add_argument("--mips", default="default",
                    choices=["default", "auto", "engine", "full", "none"])
    ap.add_argument("--normal-convention", default="gl",
                    choices=["gl", "opengl", "dx", "directx", "none"])
    ap.add_argument("--stamp", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--filter", type=int, default=None)
    ap.add_argument("--repeat", type=int, default=None)
    ap.add_argument("--b20", type=int, default=0)
    ap.add_argument("--top-size", default=None,
                    help="WxH, resample the top level before mips (e.g. 2048x2048)")
    ap.add_argument("--inspect", nargs="?", const="", default=None,
                    help="inspect a .bimage (optionally give the path here)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if a.inspect is not None:
        src = a.inspect or a.src
        if not src:
            ap.error("--inspect needs a .bimage path")
        data = open(src, "rb").read()
        h = inspect_bytes(data)
        if a.json:
            print(json.dumps(h, indent=1, sort_keys=True))
        else:
            print(format_inspection(h, src))
        return 0

    if not a.src or not a.out:
        ap.error("need --in and --out (or --inspect)")
    top = None
    if a.top_size:
        w, h = a.top_size.lower().split("x")
        top = (int(w), int(h))
    img = load_image(a.src)
    raw, meta = encode_image(img, role=a.role, codec=a.codec, alpha=a.alpha,
                             mips=a.mips, normal_convention=a.normal_convention,
                             top_size=top, stamp=a.stamp, filter=a.filter,
                             repeat=a.repeat, b20=a.b20)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(raw)
    meta["path"] = a.out
    print(json.dumps(meta, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
