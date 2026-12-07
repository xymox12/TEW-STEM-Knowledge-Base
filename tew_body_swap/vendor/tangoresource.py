"""Vendored .tangoresource reader and deflate helper.

Provenance (copied 2026-12-07):
  repo  TEW_LookKit / tew_texture_import (master)
  file  scripts/patch_packages.py
  sha256 6fda516e46b205a410d116e2239f29bf63e37c464818b9b6055b5e97405e76ea
  parts PackageView (verbatim), deflate (verbatim)

Local change: none.  The tool's own writer lives in bodyswap/installer.py.
Licence: MIT, "The TEW Knowledge authors" (same terms as the source repo).
"""

import struct
import zlib

MAGIC = b"\x23\x94\xab\xcd"   # from the source module (patch_packages.py)


class PackageView:
    def __init__(self, path):
        self.path = path
        self._f = open(path, "rb")
        head = self._f.read(4)
        if head != MAGIC:
            raise ValueError("%s: not a .tangoresource (bad magic)" % path)
        name_count = struct.unpack(">I", self._f.read(4))[0]
        pos = 8
        for _ in range(name_count):
            la = struct.unpack("<I", self._f.read(4))[0]
            self._f.read(la)
            lb = struct.unpack("<I", self._f.read(4))[0]
            self._f.read(lb)
            self._f.read(4)
            pos += 4 + la + 4 + lb + 4
        self.dir_end = pos
        self._f.seek(pos)
        self.dir_off, self.dir_size = struct.unpack(">II", self._f.read(8))
        self._f.seek(self.dir_off)
        self.dir = self._f.read(self.dir_size)
        if len(self.dir) != self.dir_size:
            raise ValueError("%s: short directory" % path)
        self.counts = [struct.unpack_from(">I", self.dir, i * 4)[0] for i in range(6)]
        self.u16_end = 24 + (self.counts[3] + self.counts[4]) * 2
        self.dir_field_off = self.dir_end
        self.payload_start = self.dir_end + 8
        try:
            self.entry_off = self._compute_entry_off()
        except ValueError:
            # Fallback for a directory that does not follow the pool layout.
            self.entry_off, self.entries = self._find_entries()
        else:
            self.entries = [struct.unpack_from(">IIII", self.dir,
                                               self.entry_off + i * 16)
                            for i in range(self.counts[0])]
        pool = self.dir[self.u16_end:self.entry_off]
        n = struct.unpack_from(">I", pool, 0)[0]
        pos = 4
        self.strings = []
        for _ in range(n):
            e = pool.find(b"\0", pos)
            if e < 0:
                raise ValueError("%s: unterminated string pool" % path)
            self.strings.append(pool[pos:e].decode("latin-1"))
            pos = e + 1

    def _compute_entry_off(self):
        """Entry table offset from the string-pool layout (no gap heuristic)."""
        n = self.counts[0]
        if n <= 0 or self.u16_end + 4 > len(self.dir):
            raise ValueError("%s: no entry table" % self.path)
        cnt = struct.unpack_from(">I", self.dir, self.u16_end)[0]
        pos = self.u16_end + 4
        for _ in range(cnt):
            e = self.dir.find(b"\0", pos)
            if e < 0:
                raise ValueError("%s: unterminated string pool" % self.path)
            pos = e + 1
        if pos + n * 16 > len(self.dir):
            raise ValueError("%s: entry table past directory" % self.path)
        lo = self.payload_start
        hi = self.dir_off
        prev = None
        for i in range(n):
            a, b, c, e = struct.unpack_from(">IIII", self.dir, pos + i * 16)
            if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                raise ValueError("%s: bad entry %d" % (self.path, i))
            if b < lo or b + c > hi:
                raise ValueError("%s: entry %d offset out of range"
                                 % (self.path, i))
            if prev is not None and b < prev:
                raise ValueError("%s: entry table not sorted at %d"
                                 % (self.path, i))
            prev = b + c
        return pos

    def _find_entries(self):
        blk = self.dir
        n = self.counts[0]
        lo = self.dir_end + 8
        hi = self.dir_off
        if n <= 0 or n * 16 > len(blk):
            return 0, []
        last = len(blk) - n * 16
        for off in range(0, last + 1):
            prev = None
            ok = True
            for i in range(n):
                a, b, c, e = struct.unpack_from(">IIII", blk, off + i * 16)
                if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                    ok = False
                    break
                if not (lo <= b < hi) or b + c > hi + 0x1000:
                    ok = False
                    break
                if prev is not None and (b < prev or b - prev > 0x1000):
                    ok = False
                    break
                prev = b + c
            if ok:
                return off, [struct.unpack_from(">IIII", blk, off + i * 16)
                             for i in range(n)]
        raise ValueError("%s: entry table not found" % self.path)

    def name_of(self, index):
        a = self.entries[index][0]
        return self.strings[a] if a < len(self.strings) else ""

    def find(self, name):
        want = name.lower()
        for i in range(len(self.entries)):
            if self.name_of(i).lower().replace("\\", "/") == want:
                return i
        return -1

    def read_payload(self, index):
        _, off, comp, uncomp = self.entries[index]
        self._f.seek(off)
        raw = self._f.read(comp)
        if len(raw) != comp:
            raise ValueError("short read at 0x%x" % off)
        if comp == uncomp:
            return raw
        out = zlib.decompressobj(-15).decompress(raw)
        if len(out) != uncomp:
            raise ValueError("entry %d: decompressed %d, expected %d"
                             % (index, len(out), uncomp))
        return out

    def close(self):
        self._f.close()


def deflate(data):
    # The shipped package streams end with a Z_SYNC_FLUSH empty stored block
    # (0000ffff), not Z_FINISH.  The background loader reuses one inflate
    # state across files; a Z_FINISH stream leaves it in Z_STREAM_END
    # (status 1) and the next entry stalls.  Match the shipped flush.
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_SYNC_FLUSH)
