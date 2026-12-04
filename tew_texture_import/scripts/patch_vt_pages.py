#!/usr/bin/env python3
"""Repack ``virtualtextures/common_vmtr.pages`` with replacement diffuse pages.

The clothes rect (``26880,26880,3840,3840``) needs 1366 page records at mips
0-6.  A page record stores its four child records as offsets (``+0x08`` ..
``+0x14``, in 0x40 units) and their sizes (``+0x18`` .. ``+0x1e``, also in
0x40 units), so a repack that moves records **must rewrite every link and every
child size**.  ``.vmtr`` field 7 is ``mtrCheck`` (a name hash), and
``FileCache000.bin``/``FileCacheHeader.bin`` are zero-filled; neither stores
page offsets.

The diffuse plane is the **first** codestream segment (header field ``+0x0a``).
The game decodes it into output plane 0 (``tew_page_emu`` slot 1).  Replacement
tiles are raw segment bitstreams produced by a compatible encoder; ``--tiles``
is the hand-off for those files.  Stock jxrlib/imagecodecs cannot produce a
bitstream this decoder accepts (see ``docs/b7_status.md``), so ``--source``
reports that blocker instead of guessing.

Usage:
    python scripts/patch_vt_pages.py validate --source <bimage|png>
    python scripts/patch_vt_pages.py install --tiles <dir> --dry-run
    python scripts/patch_vt_pages.py install --tiles <dir>
    python scripts/patch_vt_pages.py status
    python scripts/patch_vt_pages.py uninstall
    python scripts/patch_vt_pages.py self-test

Safety:
    * only the retail install named in ALLOWED_GAME_ROOTS is written;
    * ``EvilWithin.exe`` must match EXPECTED_EXE_SHA256;
    * the atlas is copied to a backup and hashed before the swap;
    * the new file is written to a temp name, verified (record set, links,
      sizes, header size, sample page decode) and then swapped in;
    * ``uninstall`` refuses unless the atlas hashes to what install wrote, then
      restores the backup and checks the original hash byte-for-byte.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import vt_extract  # noqa: E402
import vt_page_builder as vb  # noqa: E402

ALLOWED_GAME_ROOTS = [str(config.LIVE_GAME)]  # from TEW_LIVE_GAME, not hardcoded
EXPECTED_EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"
ATLAS_REL = os.path.join("virtualtextures", "common_vmtr.pages")
ATLAS_MAGIC = 0x77339904
RECORD_MAGIC = 0xCABFED04
HEADER_SIZE = 0x80
ALIGN = 0x40

WORK = config.WORK / "vt_patch"
MANIFEST = WORK / "manifest.json"
TOOL_VERSION = 1


class PatchError(RuntimeError):
    pass


class EncoderUnavailable(PatchError):
    pass


# ---------------------------------------------------------------------------
def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def check_game_root(game_root):
    root = os.path.realpath(game_root)
    allowed = {os.path.realpath(p) for p in ALLOWED_GAME_ROOTS}
    if root not in allowed:
        raise PatchError("refusing game root %s (allowed: %s)"
                         % (game_root, ", ".join(sorted(allowed))))
    exe = os.path.join(root, "EvilWithin.exe")
    if not os.path.isfile(exe):
        raise PatchError("EvilWithin.exe not found under %s" % root)
    h = sha256_file(exe)
    if h != EXPECTED_EXE_SHA256:
        raise PatchError("unexpected EvilWithin.exe build: %s (expected %s)"
                         % (h, EXPECTED_EXE_SHA256))
    return root, h


def check_atlas(atlas):
    if not os.path.isfile(atlas):
        raise PatchError("atlas not found: %s" % atlas)
    size = os.path.getsize(atlas)
    with open(atlas, "rb") as f:
        h = f.read(0x20)
    if len(h) < 0x20:
        raise PatchError("short atlas header")
    magic, hsize, _z, mips, fmt, gran, fsize, _z2 = struct.unpack_from("<8I", h, 0)
    if magic != ATLAS_MAGIC:
        raise PatchError("bad atlas magic 0x%08x" % magic)
    if fsize != size:
        raise PatchError("header file size %d != actual %d" % (fsize, size))
    if gran != ALIGN:
        raise PatchError("unexpected record granularity %d" % gran)
    return {"size": size, "mips": mips, "format": fmt}


def load_records(atlas, progress=False):
    idx = vt_extract.scan_pages(atlas, progress=progress)
    offs = idx["off"].tolist()
    sizes = idx["size"].tolist()
    xs = idx["x"].tolist()
    ys = idx["y"].tolist()
    mips = idx["mip"].tolist()
    recs = [{"off": o, "size": s, "x": x, "y": y, "mip": m}
            for o, s, x, y, m in zip(offs, sizes, xs, ys, mips)]
    recs.sort(key=lambda r: r["off"])
    if not recs or recs[0]["off"] != HEADER_SIZE:
        raise PatchError("first record is not at 0x80")
    if recs[-1]["off"] + recs[-1]["size"] != os.path.getsize(atlas):
        raise PatchError("last record does not end at EOF")
    for a, b in zip(recs, recs[1:]):
        if a["off"] + a["size"] != b["off"]:
            raise PatchError("records are not contiguous at 0x%x" % a["off"])
    return recs


def page_map(recs):
    return {(r["mip"], r["x"], r["y"]): r for r in recs}


# ---------------------------------------------------------------------------
def build_plan(recs, replacements=None, grow=None):
    """Return (new_off, new_size, total_size).

    ``replacements`` maps old offset -> full replacement record bytes.
    ``grow`` is a set of old offsets whose record gains 0x40 zero bytes
    (self-test only; the decoder ignores trailing padding).
    """
    replacements = replacements or {}
    grow = grow or set()
    new_off, new_size = {}, {}
    pos = HEADER_SIZE
    for r in recs:
        old = r["off"]
        new_off[old] = pos
        if old in replacements:
            size = len(replacements[old])
            if size % ALIGN:
                raise PatchError("replacement 0x%x is not 0x40-aligned" % old)
        else:
            size = r["size"] + (ALIGN if old in grow else 0)
        new_size[old] = size
        pos += size
    if pos >= 1 << 32:
        raise PatchError("repacked atlas would exceed 4 GiB")
    return new_off, new_size, pos


def rebuild_diffuse_record(rec, tile, qp=None):
    """Replace the first codestream segment (the diffuse plane) with ``tile``.

    An empty tile keeps the original record.  Sixteen clothes pages have no
    diffuse segment (the decoder uses the page's fallback colour); ``load_tiles``
    skips them.  If ``qp`` is given, header bytes 0/1 are set to it: the page
    decoder uses those two bytes only for the diffuse segment (see E3 notes).
    """
    if not tile:
        return rec
    l0 = struct.unpack_from(">H", rec, 0x28 + 0x0A)[0]
    if 0x68 + l0 > len(rec):
        raise PatchError("diffuse segment exceeds the record")
    body = bytearray(rec[:0x68] + tile + rec[0x68 + l0:])
    struct.pack_into(">H", body, 0x28 + 0x0A, len(tile))
    if len(tile) > 0xFFFF:
        raise PatchError("diffuse tile %d > 65535 bytes" % len(tile))
    if qp is not None:
        body[0x28] = qp & 0xFF
        body[0x29] = qp & 0xFF
    pad = (-len(body)) % ALIGN
    if pad:
        body += b"\x00" * pad
    return bytes(body)


def qp_byte_for_segment(index):
    """Page-header byte that holds the QP of plane segment ``index``.

    Bytes 0/1 are the diffuse Y / chroma QP; byte 5 drives segment 4 (proved on
    a coat page: encoding at QP 100 with byte 5 set reproduces slot 3 at
    58.26 dB, every other candidate byte fails).  Segments 1-3 and 5-6 use the
    other bytes and are never rewritten by these tools.
    """
    return {0: 0, 1: 1, 4: 5}.get(index)


def rebuild_segments_record(rec, segments, qp=None, qp_bytes=None):
    """Replace one or more plane segments and re-pack the page record.

    ``segments`` maps segment index -> new segment bytes (only 0 and 4 are used
    by the raincoat tools).  ``qp`` sets the QP byte of every segment in
    ``qp_bytes`` (default: the segment indexes themselves).  All other segments,
    header bytes and the fallback colours stay byte-identical.
    """
    lens, segs = record_segments(rec)
    for idx, data in segments.items():
        if not 0 <= idx <= 6:
            raise PatchError("segment index out of range: %d" % idx)
        segs[idx] = data
        lens[idx] = len(data)
    if lens[0] > 0xFFFF or lens[1] > 0xFFFF or lens[2] > 0xFFFF or lens[3] > 0xFFFF:
        raise PatchError("u16 segment length overflow")
    head = bytearray(rec[0x28:0x68])
    for idx in range(4):
        struct.pack_into(">H", head, 0x0A + 2 * idx, lens[idx])
    for idx in range(4, 7):
        struct.pack_into(">I", head, 0x14 + 4 * (idx - 4), lens[idx])
    if qp is not None:
        for idx in (qp_bytes if qp_bytes is not None else segments.keys()):
            byte = qp_byte_for_segment(idx)
            if byte is not None:
                head[byte] = qp & 0xFF
    body = bytearray(rec[:0x28]) + head + b"".join(segs)
    pad = (-len(body)) % ALIGN
    if pad:
        body += b"\x00" * pad
    return bytes(body)


def load_tiles(tile_dir, recs, qp=None, rect=None, meta=None):
    """Load raw first-segment tiles named mip<m>_x<x>_y<y>.jxr for ``rect``.

    Pages whose existing record has no diffuse segment (field +0x0a == 0) are
    left untouched and do not need a tile file.  ``meta`` (dict) is filled with
    old offset -> rect so the segment report can split by rect.
    """
    rect = tuple(rect or vb.RECT)
    by = page_map(recs)
    repl = {}
    missing = []
    for mip, px, py in vb.pages(rect):
        r = by.get((mip, px, py))
        if r is None:
            raise PatchError("page missing for rect %s: mip %d (%d,%d)"
                             % (rect, mip, px, py))
        rec = open_atlas_record(ATLAS_CACHE, r)
        l0 = struct.unpack_from(">H", rec, 0x28 + 0x0A)[0]
        if l0 == 0:
            continue
        name = "mip%d_x%d_y%d.jxr" % (mip, px, py)
        path = os.path.join(tile_dir, name)
        if not os.path.isfile(path):
            missing.append(name)
            continue
        tile = open(path, "rb").read()
        if not tile:
            raise PatchError("empty tile for page with a diffuse segment: %s" % name)
        if r["off"] in repl:
            raise PatchError("page mip %d (%d,%d) claimed by two tile sets"
                             % (mip, px, py))
        repl[r["off"]] = rebuild_diffuse_record(rec, tile, qp)
        if meta is not None:
            meta[r["off"]] = rect
    if missing:
        raise PatchError("%d tile(s) missing from %s, first: %s"
                         % (len(missing), tile_dir, missing[0]))
    return repl


ATLAS_CACHE = None


def _be16(buf, off):
    return struct.unpack_from(">H", buf, off)[0]


def _be32(buf, off):
    return struct.unpack_from(">I", buf, off)[0]


def record_segments(rec):
    """(lengths, segments) for the seven plane segments of one page record."""
    lens = [_be16(rec, 0x28 + 0x0A), _be16(rec, 0x28 + 0x0C),
            _be16(rec, 0x28 + 0x0E), _be16(rec, 0x28 + 0x10),
            _be32(rec, 0x28 + 0x14), _be32(rec, 0x28 + 0x18),
            _be32(rec, 0x28 + 0x1C)]
    segs, p = [], 0x68
    for n in lens:
        segs.append(rec[p:p + n])
        p += n
    return lens, segs


def segment_report(atlas, recs, replacements, meta=None, allow_changed=()):
    """Count, per segment and per record class, which segments stayed identical.

    Raises if any segment other than 0 changed, or if a header byte outside
    QP (0/1) and the segment-0 length (+0x0a) moved.  ``meta`` maps old offset
    -> rect so the report is split per patched rect.  ``allow_changed`` lists
    further segment indexes that may legitimately be rewritten (the raincoat
    second albedo is segment 4).
    """
    allow_changed = set(allow_changed) | {0}
    meta = meta or {}
    by_off = {r["off"]: r for r in recs}
    groups = {}
    counts = {}
    for off, new in replacements.items():
        r = by_off[off]
        old = open_atlas_record(atlas, r)
        flags = old[0x28 + 6]
        lens_o, segs_o = record_segments(old)
        lens_n, segs_n = record_segments(new)
        if flags & 0x08:
            cls = "flags=0x%02X" % flags
        elif lens_o[4] == 0:
            cls = "seg4 missing"
        else:
            cls = "other"
        rect = meta.get(off)
        g = ("%s %s" % (",".join(str(v) for v in rect), cls)) if rect else cls
        counts[g] = counts.get(g, 0) + 1
        bucket = groups.setdefault(g, {})
        for i in range(7):
            same, total = bucket.get(i, (0, 0))
            bucket[i] = (same + (1 if segs_o[i] == segs_n[i] else 0), total + 1)
        for i in range(1, 7):
            if i not in allow_changed and segs_o[i] != segs_n[i]:
                raise PatchError("page %s (offset 0x%x) segment %d changed"
                                 % ((r["mip"], r["x"], r["y"]), off, i))
        h0 = bytearray(old[0x28:0x68])
        h1 = bytearray(new[0x28:0x68])
        for h in (h0, h1):
            h[0] = h[1] = 0
            h[0x0A:0x0C] = b"\x00\x00"
            if 4 in allow_changed:
                h[0x14:0x18] = b"\x00\x00\x00\x00"
                h[5] = 0
        if h0 != h1:
            raise PatchError("page %s header changed outside QP/length"
                             % ((r["mip"], r["x"], r["y"]),))
    total = len(replacements)
    print("segments  : %d replaced record(s)" % total)
    for g in sorted(counts):
        n = counts[g]
        parts = []
        for i in range(7):
            same, tot = groups[g].get(i, (0, 0))
            parts.append("s%d %d/%d" % (i, same, tot))
        print("  %-32s %5d recs: %s" % (g, n, "  ".join(parts)))
    return {"replaced": total, "groups": {g: counts[g] for g in counts},
            "per_segment": {g: {str(k): list(v) for k, v in groups[g].items()}
                            for g in groups}}


def open_atlas_record(atlas, r):
    with open(atlas, "rb") as f:
        f.seek(r["off"])
        return f.read(r["size"])


def parse_pair(text):
    """'x,y,w,h=<tiles dir>' -> ((x,y,w,h), dir)."""
    if "=" not in text:
        raise PatchError("--pair needs x,y,w,h=<tiles dir>: %s" % text)
    rect_s, tile_dir = text.split("=", 1)
    parts = [int(v) for v in rect_s.replace(" ", "").split(",")]
    if len(parts) != 4:
        raise PatchError("--pair rect must be x,y,w,h: %s" % rect_s)
    return tuple(parts), os.path.abspath(tile_dir)


def prepare_replacements(args, recs):
    if args.identity:
        return {}, set(), {}
    if args.grow:
        # internal self-test: grow the first clothes mip-6 record by 0x40
        by = page_map(recs)
        r = by.get((6, 3, 3))
        if r is None:
            raise PatchError("self-test page mip 6 (3,3) not found")
        return {}, {r["off"]}, {}
    pairs = [parse_pair(p) for p in getattr(args, "pair", None) or []]
    if args.tiles:
        pairs.insert(0, (vb.RECT, os.path.abspath(args.tiles)))
    if pairs:
        global ATLAS_CACHE
        ATLAS_CACHE = args.atlas
        merged, meta = {}, {}
        for rect, tile_dir in pairs:
            if not os.path.isdir(tile_dir):
                raise PatchError("tile dir not found: %s" % tile_dir)
            part = load_tiles(tile_dir, recs, getattr(args, "qp", None), rect,
                              meta)
            overlap = set(merged) & set(part)
            if overlap:
                if getattr(args, "allow_overlap", False):
                    for off in overlap:
                        part.pop(off, None)
                    print("skip      : %d record(s) already claimed by an "
                          "earlier pair" % len(overlap))
                else:
                    raise PatchError("rect %s overlaps another set on %d "
                                     "record(s)" % (rect, len(overlap)))
            merged.update(part)
            print("tiles     : rect %s  %d record(s) from %s"
                  % (rect, len(part), tile_dir))
        return merged, set(), meta
    if args.source:
        raise EncoderUnavailable(
            "the page diffuse bitstream is not JPEG-XR/HD-Photo as produced by "
            "stock jxrlib (imagecodecs).  The game decodes the first record "
            "segment with its own ISO-style bitstream; jxrlib output is "
            "rejected or decodes to noise.  No in-exe encoder was found.  "
            "Provide prebuilt raw tiles with --tiles/--pair, or see "
            "docs/b7_status.md.")
    raise PatchError("install needs --tiles, --pair or --identity")


# ---------------------------------------------------------------------------
def write_repacked(src, dst, recs, new_off, new_size, replacements, grow):
    with open(src, "rb") as fin:
        header = bytearray(fin.read(HEADER_SIZE))
        with open(dst, "wb") as fout:
            fout.write(b"\x00" * HEADER_SIZE)
            for r in recs:
                old = r["off"]
                if old in replacements:
                    rec = bytearray(replacements[old])
                else:
                    fin.seek(old)
                    rec = bytearray(fin.read(r["size"]))
                    if old in grow:
                        rec += b"\x00" * ALIGN
                if len(rec) != new_size[old]:
                    raise PatchError("record 0x%x size %d != planned %d"
                                     % (old, len(rec), new_size[old]))
                for i in range(4):
                    lo = 0x08 + 4 * i
                    so = 0x18 + 2 * i
                    link = struct.unpack_from("<I", rec, lo)[0]
                    if link:
                        target = link * ALIGN
                        if target not in new_off:
                            raise PatchError("record 0x%x links to unknown 0x%x"
                                             % (old, target))
                        struct.pack_into("<I", rec, lo, new_off[target] // ALIGN)
                        units = new_size[target] // ALIGN
                        if units > 0xFFFF:
                            raise PatchError("child size %d too large" % units)
                        struct.pack_into("<H", rec, so, units)
                    else:
                        struct.pack_into("<H", rec, so, 0)
                fout.write(rec)
            total = fout.tell()
            struct.pack_into("<I", header, 0x18, total)
            fout.seek(0)
            fout.write(header)
    if os.path.getsize(dst) != total:
        raise PatchError("temp file size mismatch")


def verify_repacked(path, recs, new_off, new_size):
    idx = vt_extract.scan_pages(path, progress=False)
    got = [{"off": int(o), "size": int(s), "x": int(x), "y": int(y), "mip": int(m)}
           for o, s, x, y, m in zip(idx["off"], idx["size"], idx["x"],
                                    idx["y"], idx["mip"])]
    got.sort(key=lambda r: r["off"])
    if len(got) != len(recs):
        raise PatchError("record count changed: %d -> %d" % (len(recs), len(got)))
    new_to_old = {v: k for k, v in new_off.items()}
    for a, b in zip(recs, got):
        if (a["x"], a["y"], a["mip"]) != (b["x"], b["y"], b["mip"]):
            raise PatchError("record key changed at 0x%x" % a["off"])
        if b["off"] != new_off[a["off"]]:
            raise PatchError("record 0x%x landed at 0x%x, expected 0x%x"
                             % (a["off"], b["off"], new_off[a["off"]]))
        if b["size"] != new_size[a["off"]]:
            raise PatchError("record 0x%x size %d, expected %d"
                             % (a["off"], b["size"], new_size[a["off"]]))
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        h = f.read(0x20)
        if struct.unpack_from("<I", h, 0x18)[0] != size:
            raise PatchError("header file size not updated")
        # one sequential pass over the contiguous records
        f.seek(HEADER_SIZE)
        for b in got:
            head = f.read(0x20)
            if len(head) != 0x20:
                raise PatchError("short record header at 0x%x" % b["off"])
            for i in range(4):
                link = struct.unpack_from("<I", head, 0x08 + 4 * i)[0]
                units = struct.unpack_from("<H", head, 0x18 + 2 * i)[0]
                if link:
                    target = link * ALIGN
                    old = new_to_old.get(target)
                    if old is None:
                        raise PatchError("dangling link 0x%x at 0x%x"
                                         % (target, b["off"]))
                    if new_size[old] // ALIGN != units:
                        raise PatchError("child size mismatch at 0x%x" % b["off"])
                elif units:
                    raise PatchError("size without a link at 0x%x" % b["off"])
            f.seek(b["size"] - 0x20, os.SEEK_CUR)
    return got


# ---------------------------------------------------------------------------
def load_manifest(path=MANIFEST):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"installed": False}


def save_manifest(m, path=MANIFEST):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
def cmd_install(args):
    sandbox = getattr(args, "sandbox", False)
    atlas = os.path.abspath(args.atlas)
    if not sandbox:
        root, exe_sha = check_game_root(args.game_root)
        expected = os.path.join(root, ATLAS_REL)
        if os.path.realpath(atlas) != os.path.realpath(expected):
            raise PatchError("atlas must be %s" % expected)
    else:
        exe_sha = "sandbox"
    info = check_atlas(atlas)
    print("atlas     : %s" % atlas)
    print("size      : %d bytes" % info["size"])
    print("exe sha   : %s" % exe_sha)
    t0 = time.time()
    recs = load_records(atlas)
    print("records   : %d" % len(recs))
    replacements, grow, rect_meta = prepare_replacements(args, recs)
    seg_stats = None
    if replacements:
        seg_stats = segment_report(atlas, recs, replacements, rect_meta)
    new_off, new_size, total = build_plan(recs, replacements, grow)
    print("mode      : %s" % ("identity" if not replacements and not grow
                              else "tiles" if replacements else "self-test-grow"))
    print("new size  : %d bytes (%+d)" % (total, total - info["size"]))
    print("changed   : %d record(s)" % (len(replacements) + len(grow)))
    if args.dry_run:
        print("DRY RUN: nothing written")
        return 0

    manifest_path = os.path.abspath(args.manifest)
    m = load_manifest(manifest_path)
    if m.get("installed") and os.path.realpath(m.get("atlas", "")) == os.path.realpath(atlas):
        raise PatchError("already installed; run status/uninstall first")

    backup = atlas + ".b7.bak"
    if os.path.exists(backup):
        raise PatchError("backup already exists: %s" % backup)
    tmp = atlas + ".b7.tmp"
    if os.path.exists(tmp):
        print("cleanup   : removed stale %s" % tmp)
        os.remove(tmp)
    orig_sha = sha256_file(atlas)
    orig_size = info["size"]
    swapped = False
    try:
        print("backup    : %s" % backup)
        shutil.copy2(atlas, backup)
        if sha256_file(backup) != orig_sha:
            raise PatchError("backup hash mismatch")

        print("writing   : %s" % tmp)
        write_repacked(atlas, tmp, recs, new_off, new_size, replacements, grow)
        tmp_sha = sha256_file(tmp)
        print("verifying : %d records" % len(recs))
        verify_repacked(tmp, recs, new_off, new_size)
        if not replacements and not grow and tmp_sha != orig_sha:
            raise PatchError("identity repack is not byte-identical")
        if replacements or grow:
            # a grown record must still decode exactly; identity is byte-equal
            sample = []
            seen_rects = set()
            for off, rect in (rect_meta or {}).items():
                if rect not in seen_rects:
                    seen_rects.add(rect)
                    sample.append(off)
            sample = sample[:2] or list(replacements)[:2]
            verify_sample_decode(atlas, tmp, recs, new_off, new_size,
                                 replacements, grow, sample)
        os.replace(tmp, atlas)
        swapped = True
        if sha256_file(atlas) != tmp_sha:
            raise PatchError("swap did not land")
        m = {
            "installed": True,
            "tool_version": TOOL_VERSION,
            "atlas": atlas,
            "backup": backup,
            "mode": ("identity" if not replacements and not grow
                     else "tiles" if replacements else "self-test-grow"),
            "original_size": orig_size,
            "original_sha256": orig_sha,
            "patched_size": total,
            "patched_sha256": tmp_sha,
            "exe_sha256": exe_sha,
            "changed_records": len(replacements),
            "grown_records": len(grow),
            "pairs": [[list(rect), d] for rect, d in
                      ([parse_pair(p) for p in (getattr(args, "pair", None) or [])]
                       + ([(vb.RECT, os.path.abspath(args.tiles))] if args.tiles else []))],
            "segments": seg_stats,
            "qp": getattr(args, "qp", None),
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        save_manifest(m, manifest_path)
        print("installed : %s" % atlas)
        print("sha256    : %s" % tmp_sha)
        print("time      : %.1f s" % (time.time() - t0))
        return 0
    finally:
        if not swapped:
            for path in (tmp, backup):
                if os.path.exists(path):
                    print("cleanup   : removed %s" % path)
                    os.remove(path)


def verify_sample_decode(orig_atlas, new_atlas, recs, new_off, new_size,
                         replacements, grow, sample=None):
    """Decode changed pages from both files and compare all six slots."""
    import tew_page_emu
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    keys = set()
    by = page_map(recs)
    for off in (sample if sample else list(replacements)[:2]):
        r = next(x for x in recs if x["off"] == off)
        keys.add((r["mip"], r["x"], r["y"]))
    for off in list(grow)[:2]:
        r = next(x for x in recs if x["off"] == off)
        keys.add((r["mip"], r["x"], r["y"]))
    for key in keys:
        r = by[key]
        with open(orig_atlas, "rb") as f:
            f.seek(r["off"])
            a = f.read(r["size"])
        with open(new_atlas, "rb") as f:
            f.seek(new_off[r["off"]])
            b = f.read(new_size[r["off"]])
        oa = emu.decode_page(a)
        ob = emu.decode_page(b)
        if replacements:
            # Slot 1 is the diffuse we deliberately replaced.  Every other
            # plane must be byte-identical.
            for i in (0, 2, 3, 4, 5):
                if oa[i * 0x10000:(i + 1) * 0x10000] != \
                        ob[i * 0x10000:(i + 1) * 0x10000]:
                    raise PatchError("page %s slot %d changed after repack"
                                     % (key, i))
            print("  decode %s: slots 0,2-5 identical (slot 1 replaced)" % (key,))
        elif oa != ob:
            raise PatchError("page %s changed after repack" % (key,))
        else:
            print("  decode %s: identical" % (key,))


# ---------------------------------------------------------------------------
def cmd_status(args):
    m = load_manifest(os.path.abspath(args.manifest))
    if not m.get("installed"):
        print("status: not installed")
        return 0
    atlas = m["atlas"]
    print("status    : installed")
    print("atlas     : %s" % atlas)
    print("backup    : %s" % m["backup"])
    print("mode      : %s" % m["mode"])
    print("changed   : %d record(s)" % (m.get("changed_records", 0)
                                        + m.get("grown_records", 0)))
    ok = True
    if not os.path.isfile(atlas):
        print("  MISSING atlas")
        ok = False
    else:
        cur = sha256_file(atlas)
        print("  atlas sha256  %s (%s)" % (cur, "ok" if cur == m["patched_sha256"] else "MISMATCH"))
        ok = ok and cur == m["patched_sha256"]
        print("  atlas size    %d (%s)" % (os.path.getsize(atlas),
              "ok" if os.path.getsize(atlas) == m["patched_size"] else "MISMATCH"))
    if not os.path.isfile(m["backup"]):
        print("  MISSING backup")
        ok = False
    else:
        cur = sha256_file(m["backup"])
        print("  backup sha256 %s (%s)" % (cur, "ok" if cur == m["original_sha256"] else "MISMATCH"))
        ok = ok and cur == m["original_sha256"]
    print("result    : %s" % ("ok" if ok else "BROKEN"))
    return 0 if ok else 1


def cmd_uninstall(args):
    manifest_path = os.path.abspath(args.manifest)
    m = load_manifest(manifest_path)
    if not m.get("installed"):
        print("uninstall: not installed")
        return 0
    atlas = m["atlas"]
    if not os.path.isfile(atlas):
        raise PatchError("atlas missing: %s" % atlas)
    cur = sha256_file(atlas)
    if cur != m["patched_sha256"]:
        raise PatchError("atlas is not the file this tool wrote (%s); refusing" % cur)
    if not os.path.isfile(m["backup"]):
        raise PatchError("backup missing: %s" % m["backup"])
    if sha256_file(m["backup"]) != m["original_sha256"]:
        raise PatchError("backup hash mismatch; refusing")
    tmp = atlas + ".b7.restore.tmp"
    shutil.copy2(m["backup"], tmp)
    if sha256_file(tmp) != m["original_sha256"]:
        os.remove(tmp)
        raise PatchError("restore temp hash mismatch")
    os.replace(tmp, atlas)
    if sha256_file(atlas) != m["original_sha256"]:
        raise PatchError("restore did not land")
    print("restored  : %s" % atlas)
    print("sha256    : %s" % m["original_sha256"])
    if not args.keep_backup:
        os.remove(m["backup"])
        print("backup    : removed")
    m["installed"] = False
    save_manifest(m, manifest_path)
    if not args.keep_backup:
        try:
            os.remove(manifest_path)
        except OSError:
            pass
    return 0


# ---------------------------------------------------------------------------
def cmd_self_test(args):
    root = config.WORK / "vt_selftest"
    sandbox = root / "virtualtextures"
    sandbox.mkdir(parents=True, exist_ok=True)
    atlas = sandbox / "common_vmtr.pages"
    src = os.path.join(ALLOWED_GAME_ROOTS[0], ATLAS_REL)
    if not os.path.isfile(src):
        raise PatchError("source atlas not found: %s" % src)
    print("self-test : copy %s -> %s" % (src, atlas))
    if atlas.exists():
        atlas.unlink()
    t0 = time.time()
    shutil.copy2(src, atlas)
    orig_sha = sha256_file(atlas)
    print("  size %d sha %s (%.1f s)" % (os.path.getsize(atlas), orig_sha, time.time() - t0))
    ns = argparse.Namespace(
        game_root=ALLOWED_GAME_ROOTS[0], atlas=str(atlas), manifest=str(root / "manifest.json"),
        identity=False, grow=True, tiles=None, source=None, dry_run=False, sandbox=True,
    )
    try:
        cmd_install(ns)
        m = load_manifest(ns.manifest)
        if not m.get("installed"):
            raise PatchError("self-test install did not write a manifest")
        print("self-test : status")
        rc = cmd_status(argparse.Namespace(manifest=ns.manifest))
        if rc:
            raise PatchError("self-test status failed")
        print("self-test : uninstall")
        cmd_uninstall(argparse.Namespace(manifest=ns.manifest, keep_backup=False))
        cur = sha256_file(atlas)
        if cur != orig_sha:
            raise PatchError("self-test restore hash mismatch: %s" % cur)
        print("self-test : PASS (byte-exact restore)")
        return 0
    finally:
        if not args.keep:
            shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
def cmd_validate(args):
    """Build the target slot-1 planes and compare them with the source."""
    import numpy as np
    from PIL import Image
    import tew_page_emu

    source = vb.load_source(args.source)
    mips = vb.build_mips(source)
    atlas = os.path.abspath(args.atlas)
    info = check_atlas(atlas)
    recs = load_records(atlas)
    by = page_map(recs)
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    out_dir = os.path.join(str(config.WORK), "vt_validate")
    os.makedirs(out_dir, exist_ok=True)
    totals = {}
    samples = {(0, 224, 224), (0, 243, 225), (6, 3, 3)}
    with open(atlas, "rb") as f:
        for mip, px, py in vb.pages():
            r = by[(mip, px, py)]
            f.seek(r["off"])
            rec = f.read(r["size"])
            orig = np.frombuffer(emu.decode_page(rec), np.uint8).reshape(
                6, vb.PAGE, vb.PAGE, 4)
            ref = vb.reference_for(mips, mip)
            slot = vb.patch_slot1(orig[1], ref, mip, px, py)
            ox, oy = vb.RECT[0] >> mip, vb.RECT[1] >> mip
            lx0 = px * vb.CORE - vb.BORDER - ox
            ly0 = py * vb.CORE - vb.BORDER - oy
            rh, rw = ref.shape[:2]
            rx0, rx1 = max(0, lx0), min(rw, lx0 + vb.PAGE)
            ry0, ry1 = max(0, ly0), min(rh, ly0 + vb.PAGE)
            got = vb.ycocg_to_rgb(slot[ry0 - ly0:ry1 - ly0,
                                       rx0 - lx0:rx1 - lx0])
            exp = mips[mip][ry0:ry1, rx0:rx1]
            d = got.astype(np.float64) - exp.astype(np.float64)
            mse = float((d * d).mean())
            psnr = 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse)
            t = totals.setdefault(mip, [0.0, 0.0, 0.0, 0, 0])
            t[0] += mse * d.size
            t[1] += float(np.abs(d).sum())
            t[2] = max(t[2], float(np.abs(d).max()))
            t[3] += 1
            t[4] += int(d.size)
            if (mip, px, py) in samples:
                tag = "mip%d_%d_%d" % (mip, px, py)
                Image.fromarray(exp).save(os.path.join(out_dir, tag + "_src.png"))
                Image.fromarray(got).save(os.path.join(out_dir, tag + "_slot.png"))
                diff = np.abs(d).clip(0, 255).astype(np.uint8)
                Image.fromarray(diff).save(os.path.join(out_dir, tag + "_diff.png"))
    print("source    : %s  %s" % (args.source, source.shape))
    print("atlas     : %s  %d bytes" % (atlas, info["size"]))
    for mip in sorted(totals):
        mse, abs_sum, mx, pages, px = totals[mip]
        psnr = 99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / (mse / px))
        print("mip %d  pages %4d  PSNR %6.2f dB  MAE %5.2f  max %3.0f"
              % (mip, pages, psnr, abs_sum / px, mx))
    print("diff png  : %s" % out_dir)
    return 0


# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", default=ALLOWED_GAME_ROOTS[0])
    ap.add_argument("--atlas", default=os.path.join(ALLOWED_GAME_ROOTS[0], ATLAS_REL))
    ap.add_argument("--manifest", default=str(MANIFEST))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("install")
    p.add_argument("--source", help="modded diffuse (.bimage/.png); encoder blocker")
    p.add_argument("--tiles", help="directory of raw first-segment .jxr tiles "
                                   "(clothes rect)")
    p.add_argument("--pair", action="append", default=[], metavar="X,Y,W,H=DIR",
                   help="one rect and its tile directory; repeatable, applied "
                        "in the same repack")
    p.add_argument("--qp", type=int, default=None,
                   help="QP written into header bytes 0/1 for the diffuse")
    p.add_argument("--identity", action="store_true", help="repack with no page changes")
    p.add_argument("--grow", action="store_true", help="self-test: grow one record")
    p.add_argument("--allow-overlap", action="store_true",
                   help="skip records already claimed by an earlier pair "
                        "(keeps the earlier tile; for adjacent rects that share "
                        "a coarse mip page)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--sandbox", action="store_true",
                   help="build a copy without the game-root check")

    sub.add_parser("status")
    p = sub.add_parser("uninstall")
    p.add_argument("--keep-backup", action="store_true")
    p = sub.add_parser("self-test")
    p.add_argument("--keep", action="store_true")
    p = sub.add_parser("validate")
    p.add_argument("--source", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "install":
        return cmd_install(args)
    if args.cmd == "status":
        return cmd_status(args)
    if args.cmd == "uninstall":
        return cmd_uninstall(args)
    if args.cmd == "self-test":
        return cmd_self_test(args)
    if args.cmd == "validate":
        return cmd_validate(args)
    raise SystemExit("unknown command")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (PatchError, EncoderUnavailable) as e:
        sys.stderr.write("%s: %s\n" % (type(e).__name__, e))
        sys.exit(2)
