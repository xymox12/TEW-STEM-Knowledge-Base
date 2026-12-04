#!/usr/bin/env python3
"""
tango_extract.py -- unpack Tango Gameworks ".tangoresource" packages
(The Evil Within, PC).

Format (reverse engineered from EvilWithin.exe and verified across all
28 packages in base/):

    u32  magic            0xCDAB9423  (big-endian on disk: 23 94 AB CD)
    u32  nameCount        big-endian
    nameCount x {
        u32   lenA        little-endian
        char  nameA[lenA]
        u32   lenB        little-endian
        char  nameB[lenB]
        u32   hash        little-endian
    }
    -> dirEnd
    u32  dataDirOffset    big-endian, absolute file offset
    u32  dataDirSize      big-endian
    ...  payload region from dirEnd+8 up to dataDirOffset ...

At dataDirOffset:
    u32  c0..c4           big-endian counts (five; a sixth follows)
    u16  (c3+c4)          big-endian, offset tables
    string pool: u32 BE count, then exactly `count` NUL-terminated names
    c0 x {
        u32  nameIdx      big-endian, index into that name list
        u32  offset       big-endian, absolute file offset
        u32  compSize     big-endian
        u32  uncompSize   big-endian
    }

If compSize == uncompSize the payload is stored verbatim, otherwise it is
a bare RFC1951 deflate stream (zlib windowBits = -15, no zlib/gzip header).

Usage:
    python tango_extract.py list  <pkg> [substring ...]
    python tango_extract.py extract <pkg> <outdir> [substring ...]
"""

import os
import struct
import sys
import zlib


class Package:
    def __init__(self, path):
        self.path = path
        self.data = open(path, "rb").read()
        d = self.data
        if d[:4] != b"\x23\x94\xab\xcd":
            raise ValueError("not a .tangoresource file (bad magic)")

        self.name_count = struct.unpack_from(">I", d, 4)[0]
        pos = 8
        self.names = []
        for _ in range(self.name_count):
            la = struct.unpack_from("<I", d, pos)[0]
            pos += 4
            a = d[pos:pos + la].decode("latin-1")
            pos += la
            lb = struct.unpack_from("<I", d, pos)[0]
            pos += 4
            b = d[pos:pos + lb].decode("latin-1")
            pos += lb
            h = struct.unpack_from("<I", d, pos)[0]
            pos += 4
            self.names.append((h, a, b))

        self.dir_end = pos
        self.dir_off, self.dir_size = struct.unpack_from(">II", d, pos)
        self.dir = d[self.dir_off:self.dir_off + self.dir_size]
        self.counts = [struct.unpack_from(">I", self.dir, i * 4)[0] for i in range(6)]

        self.entry_off, self.entries = self._find_entries()
        pool = self.dir[self.u16_end:self.entry_off]
        self.strings = self._parse_string_pool(pool)

    def _parse_string_pool(self, pool):
        """Read the resource-name pool.

        Layout: u32 BE count, then exactly `count` NUL-terminated names, then
        nothing but optional NUL padding.  Reading it from offset 0 (and thus
        keeping the count's zero bytes as empty names) shifted every name by
        1-2 entries and was the root cause of the 2014-2026 mesh-resolution
        confusion -- see docs/resource_format.md and README bug #8.
        """
        if len(pool) < 4:
            raise ValueError("string pool too short: %d bytes" % len(pool))
        count = struct.unpack_from(">I", pool, 0)[0]
        names = []
        pos = 4
        for i in range(count):
            end = pool.find(b"\0", pos)
            if end < 0:
                raise ValueError("string pool: name %d/%d is not NUL-terminated"
                                 % (i, count))
            names.append(pool[pos:end].decode("latin-1"))
            pos = end + 1
        rest = pool[pos:]
        if rest.strip(b"\0"):
            raise ValueError("string pool: %d bytes left after %d names"
                             % (len(rest), count))
        return names

    @property
    def u16_end(self):
        return 24 + (self.counts[3] + self.counts[4]) * 2

    def _find_entries(self):
        """Locate the entry table.

        c0 in the header is the number of payload records.  Each record is
        16 bytes big-endian: {nameIdx, offset, compSize, uncompSize}.  The
        payloads tile the region between dir_end+8 and dir_off, usually
        exactly, occasionally with alignment padding, so gaps are allowed.
        """
        blk = self.dir
        n = self.counts[0]
        lo = self.dir_end + 8
        hi = self.dir_off
        if n <= 0 or n * 16 > len(blk):
            return 0, []
        last_start = len(blk) - n * 16
        # step 1 byte, not 2: some packages put the table at an odd offset
        # (an_evil_within: 0x4EFCC3); stepping by 2 fell back to a bogus 232-record table
        for off in range(0, last_start + 1, 1):
            prev_end = None
            ok = True
            for i in range(n):
                a, b, c, e = struct.unpack_from(">IIII", blk, off + i * 16)
                if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                    ok = False
                    break
                if not (lo <= b < hi) or b + c > hi + 0x1000:
                    ok = False
                    break
                if prev_end is not None:
                    if b < prev_end or b - prev_end > 0x1000:
                        ok = False
                        break
                prev_end = b + c
            if ok:
                return off, [struct.unpack_from(">IIII", blk, off + i * 16)
                             for i in range(n)]
        # Fallback: a few packages (title/modelviewer/...) use a different
        # directory variant; recover whatever contiguous run we can and
        # report it, so at least the payloads can still be located.
        best_n, best_off = 0, None
        for off in range(0, max(0, len(blk) - 32), 1):
            run = 0
            o = off
            prev_end = None
            while o + 16 <= len(blk):
                a, b, c, e = struct.unpack_from(">IIII", blk, o)
                if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                    break
                if not (lo <= b < hi):
                    break
                if prev_end is not None and b != prev_end:
                    break
                prev_end = b + c
                run += 1
                o += 16
            if run > best_n:
                best_n, best_off = run, off
        if best_off is None:
            return 0, []
        return best_off, [struct.unpack_from(">IIII", blk, best_off + i * 16)
                          for i in range(best_n)]

    def name_of(self, idx):
        if 0 <= idx < len(self.strings):
            return self.strings[idx]
        return ""

    def payload(self, index):
        name_idx, off, comp, uncomp = self.entries[index]
        raw = self.data[off:off + comp]
        if comp == uncomp:
            return raw
        out = zlib.decompressobj(-15).decompress(raw)
        if len(out) != uncomp:
            raise ValueError(
                "short decompress: got %d want %d" % (len(out), uncomp))
        return out


def package_signature(path):
    """Cheap content key for a package: size + header + directory/entry table.

    Reads only the header and the directory block (a few MB), not the payloads.
    A copied install therefore gets the same key even when its path and mtimes
    differ.  The key identifies the resource directory; payload bytes are
    covered by the per-resource sizes in the entry table, not hashed here.
    """
    import hashlib
    from types import SimpleNamespace

    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = bytearray(f.read(1 << 20))
        if data[:4] != b"\x23\x94\xab\xcd":
            raise ValueError("not a .tangoresource file (bad magic)")

        def need(n):
            while len(data) < n:
                f.seek(len(data))
                chunk = f.read(max(n - len(data), 1 << 20))
                if not chunk:
                    break
                data.extend(chunk)

        need(8)
        name_count = struct.unpack_from(">I", data, 4)[0]
        pos = 8
        for _ in range(name_count):
            need(pos + 4)
            la = struct.unpack_from("<I", data, pos)[0]
            need(pos + 8 + la)
            lb = struct.unpack_from("<I", data, pos + 4 + la)[0]
            need(pos + 12 + la + lb)
            pos += 4 + la + 4 + lb + 4
        dir_end = pos
        need(dir_end + 8)
        dir_off, dir_size = struct.unpack_from(">II", data, dir_end)
        head = bytes(data[:dir_end])
        f.seek(dir_off)
        dir_data = f.read(dir_size)

    counts = [struct.unpack_from(">I", dir_data, i * 4)[0] for i in range(6)]
    view = SimpleNamespace(dir=dir_data, dir_end=dir_end, dir_off=dir_off, counts=counts)
    entry_off, entries = Package._find_entries(view)

    h = hashlib.sha256()
    h.update(struct.pack(">Q", size))
    h.update(head)
    h.update(struct.pack(">II", dir_off, dir_size))
    h.update(dir_data)
    h.update(struct.pack(">I", entry_off))
    h.update(struct.pack(">I", len(entries)))
    return {"size": size, "sha256": h.hexdigest(), "entries": len(entries),
            "names": name_count, "entry_offset": entry_off,
            "path": os.path.abspath(path)}


def main(argv):
    if len(argv) < 3 or argv[1] not in ("list", "extract"):
        print(__doc__)
        return 2
    mode = argv[1]
    pkg = Package(argv[2])
    if mode == "list":
        pats = [p.lower() for p in argv[3:]]
        print("%s: %d names, %d payloads, dir 0x%x+0x%x"
              % (os.path.basename(pkg.path), pkg.name_count,
                 len(pkg.entries), pkg.dir_off, pkg.dir_size))
        for i, (a, o, c, u) in enumerate(pkg.entries):
            nm = pkg.name_of(a)
            if pats and not any(p in nm.lower() for p in pats):
                continue
            print("  [%6d] off=0x%08x comp=%-9d uncomp=%-9d %s"
                  % (i, o, c, u, nm))
        return 0

    outdir = argv[3]
    pats = [p.lower() for p in argv[4:]]
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for i, (a, o, c, u) in enumerate(pkg.entries):
        nm = pkg.name_of(a)
        if pats and not any(p in nm.lower() for p in pats):
            continue
        data = pkg.payload(i)
        safe = nm.strip("/\\") or ("resource_%d" % i)
        safe = safe.replace("/", os.sep).replace("\\", os.sep).replace(":", "_")
        path = os.path.join(outdir, safe)
        os.makedirs(os.path.dirname(path) or outdir, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        print("  wrote %-70s %9d bytes" % (nm, len(data)))
        n += 1
    print("extracted %d resource(s) -> %s" % (n, outdir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
