#!/usr/bin/env python3
"""Offline reader for TEW1 virtual-texture `.pages` files.

Format was reverse engineered from EvilWithin.exe (see pages_format.md).
Image base 0x140000000; RVAs referenced below.

Usage
-----
  # list the pages needed by one material at mip 0
  python pages_index.py <atlas>.pages <atlas>.vmtr hg_plaster_colored_02_ng

  # all mips, as JSON
  python pages_index.py <atlas>.pages <atlas>.vmtr hg_plaster_colored_02_ng --mips 0-4 --json

  # (re)build a cache of the record index (JSON, ~15 MB per 250k pages)
  python pages_index.py <atlas>.pages --build

The page grid is indexed at mip 0 by 512 x 512 cells of 120 x 120 texels
(61440 / 120 = 512).  A mip `m` grid is 512 >> m cells.  Every record in the
file is one page and carries its (mip, x, y), so no page table is needed.

Record layout (0x40-byte aligned):

    +0x00 u32  magic 0xcabfed04
    +0x04 u32  version/codec (=4 observed for every page in these atlases)
    +0x08 u32  link[0]  hash-chain index (slot = byte_offset / 0x40)
    +0x0c u32  link[1]
    +0x10 u32  link[2]
    +0x14 u32  link[3]
    +0x18 u16  link_size[0]  (in 0x40-byte units)
    +0x1a u16  link_size[1]
    +0x1c u16  link_size[2]
    +0x1e u16  link_size[3]
    +0x20 u16  page_x   (page-table cell at this mip)
    +0x22 u16  page_y
    +0x24 u16  mip      (0..11, 0 = highest resolution)
    +0x26 u16  0
    +0x28 .. 0x67   JPEG-XR page header (64 bytes, multi-byte fields BIG ENDIAN)
    +0x68 ..        JPEG-XR codestream (record_size - 0x68 bytes)

The payload size is the distance to the next record (records are stored
back to back, 0x40-byte aligned).  Multi-byte fields inside the JXR page
header are byte-swapped by the loader (0x1402d9060), so read them big-endian.
"""
import argparse
import json
import os
import struct
import sys

MAGIC = 0xCABFED04
FILE_MAGIC = 0x77339904
RECORD_MAGIC = MAGIC
PAGE_CORE = 120          # 128 px page, 4 px border
PAGE_TABLE = 512         # cells per row at mip 0
HEADER_SIZE = 0x80       # 0x48-byte header, padded to 0x80
JXR_HEADER_OFF = 0x28
JXR_HEADER_SIZE = 0x40
JXR_STREAM_OFF = 0x68
CHUNK = 64 * 1024 * 1024


def read_file_header(f):
    f.seek(0)
    raw = f.read(0x48)
    if len(raw) < 0x48:
        raise ValueError("short .pages header")
    vals = struct.unpack("<18I", raw)
    (magic, table, unknown8, mips, unknown10, unknown14, data_end,
     unknown1c, record_magic, unknown24, unknown28, unknown2c,
     z30, z34, a38, z3c, z40, z44) = vals
    if magic != FILE_MAGIC:
        raise ValueError("bad .pages magic 0x%08x" % magic)
    return {
        "magic": magic,
        "page_table_dim": table,
        "mips": mips,
        "unknown_0x10": unknown10,
        "unknown_0x14": unknown14,
        "data_end": data_end,
        "record_magic": record_magic,
        "unknown_0x28": unknown28,
        "unknown_0x38": a38,
        "header_size": HEADER_SIZE,
    }


def scan(path, progress=True):
    """Return a list of page records sorted by file offset."""
    size = os.path.getsize(path)
    out = []
    pat = struct.pack("<I", RECORD_MAGIC)
    with open(path, "rb") as f:
        pos = 0
        carry = b""
        while pos < size:
            blob = f.read(CHUNK)
            if not blob:
                break
            data = carry + blob
            base = pos - len(carry)
            i = 0
            while True:
                i = data.find(pat, i)
                if i < 0:
                    break
                off = base + i
                if off >= HEADER_SIZE and i + 0x30 <= len(data):
                    ver = struct.unpack_from("<I", data, i + 4)[0]
                    x, y, mip, zero = struct.unpack_from("<4H", data, i + 0x20)
                    if ver == 4 and mip < 16 and x < 4096 and y < 4096:
                        out.append((off, x, y, mip))
                i += 1
            carry = data[-8:]
            pos += len(blob)
    out.sort()
    recs = []
    for k, (off, x, y, mip) in enumerate(out):
        end = out[k + 1][0] if k + 1 < len(out) else size
        recs.append({
            "off": off,
            "size": end - off,
            "mip": mip,
            "x": x,
            "y": y,
        })
    return recs


def build_or_load(pages_path, cache_path=None, rebuild=False):
    if cache_path is None:
        base = os.path.splitext(os.path.basename(pages_path))[0]
        cache_path = os.path.join("dump", "pages_index", base + ".index.json")
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    if not rebuild and os.path.exists(cache_path):
        with open(cache_path) as f:
            return json.load(f)
    recs = scan(pages_path)
    with open(cache_path, "w") as f:
        json.dump(recs, f)
    return recs


def page_size(mip):
    return PAGE_CORE << mip


def pages_for_rect(recs, x, y, w, h, mip):
    """Pages of a vmtr rect at one mip, in atlxs order, with file location."""
    by_key = {(r["mip"], r["x"], r["y"]): r for r in recs if r["mip"] == mip}
    s = page_size(mip)
    out = []
    for py in range(y // s, (y + h - 1) // s + 1):
        for px in range(x // s, (x + w - 1) // s + 1):
            r = by_key.get((mip, px, py))
            out.append({
                "mip": mip, "px": px, "py": py,
                "present": r is not None,
                "offset": None if r is None else r["off"],
                "size": None if r is None else r["size"],
                "jxr_header": None if r is None else r["off"] + JXR_HEADER_OFF,
                "jxr_stream": None if r is None else r["off"] + JXR_STREAM_OFF,
            })
    return out


def read_vmtr(path):
    rows = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            p = line.split()
            if len(p) < 7 or not p[0].lstrip("-").isdigit():
                continue
            x, y, w, h = map(int, p[:4])
            flags = int(p[4])
            name = line[line.index('"') + 1:line.rindex('"')] if '"' in line else p[6]
            rows.append({"x": x, "y": y, "w": w, "h": h,
                         "flags": flags, "name": name})
    return rows


def jxr_header(pages_path, rec):
    with open(pages_path, "rb") as f:
        f.seek(rec["off"] + JXR_HEADER_OFF)
        raw = f.read(JXR_HEADER_SIZE)
    be16 = [struct.unpack_from(">H", raw, 8 + 2 * i)[0] for i in range(5)]
    return {
        "raw": raw.hex(),
        "bytes_0_7": raw[:8].hex(),
        "flags": raw[6],
        "channel_bit_offsets": be16,
        "u32_be_0x14": struct.unpack_from(">I", raw, 0x14)[0],
        "u32_be_0x18": struct.unpack_from(">I", raw, 0x18)[0],
        "u32_be_0x1c": struct.unpack_from(">I", raw, 0x1c)[0],
        "colors_0x30": raw[0x30:0x3e].hex(),
    }


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages")
    ap.add_argument("vmtr", nargs="?")
    ap.add_argument("material", nargs="?")
    ap.add_argument("--build", action="store_true", help="rebuild the index cache")
    ap.add_argument("--cache", default=None)
    ap.add_argument("--mips", default="0", help="e.g. 0 or 0-3")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--header", action="store_true", help="dump the .pages header")
    args = ap.parse_args(argv)

    if args.header or not args.vmtr:
        with open(args.pages, "rb") as f:
            print(json.dumps(read_file_header(f), indent=1))

    if not args.vmtr:
        return 0

    recs = build_or_load(args.pages, args.cache, args.build)
    if args.build:
        return 0

    if args.material:
        mats = [r for r in read_vmtr(args.vmtr) if args.material.lower() in r["name"].lower()]
    else:
        mats = read_vmtr(args.vmtr)

    lo, _, hi = args.mips.partition("-")
    mips = range(int(lo), int(hi or lo) + 1)

    result = {}
    for m in mats:
        per_mip = {}
        for mip in mips:
            pages = pages_for_rect(recs, m["x"], m["y"], m["w"], m["h"], mip)
            per_mip[mip] = pages
        result[m["name"]] = {"rect": [m["x"], m["y"], m["w"], m["h"]],
                             "flags": m["flags"], "mips": per_mip}
        if not args.json:
            print("%s  rect=(%d,%d %dx%d) flags=%d" %
                  (m["name"], m["x"], m["y"], m["w"], m["h"], m["flags"]))
            for mip, pages in per_mip.items():
                present = sum(1 for p in pages if p["present"])
                print("  mip %-2d %d/%d pages" % (mip, present, len(pages)))
                for p in pages:
                    if not p["present"]:
                        print("    (%d,%d) MISSING" % (p["px"], p["py"]))
                    else:
                        print("    (%3d,%3d) off=0x%08x size=%-6d hdr=0x%08x stream=0x%08x" %
                              (p["px"], p["py"], p["offset"], p["size"],
                               p["jxr_header"], p["jxr_stream"]))
    if args.json:
        print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.stderr.close()
        sys.exit(0)
