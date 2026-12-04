# Read-only: print the header and directory layout of one .tangoresource.
# Usage: python dump_dir.py <path-to-copy.tangoresource>
# Use a COPY, not the live game file. Writes nothing.
import struct
import sys

MAGIC = b"\x23\x94\xab\xcd"


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    print("file size", len(d))
    if d[:4] != MAGIC:
        raise SystemExit("bad magic")
    n_names = struct.unpack(">I", d[4:8])[0]
    pos = 8
    for i in range(n_names):
        la = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4
        a = d[pos:pos + la]
        pos += la
        lb = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4
        b = d[pos:pos + lb]
        pos += lb
        x = d[pos:pos + 4]
        pos += 4
        if i < 3:
            print("name record", i, a, b, x.hex())
    print("name records", n_names, "header end", pos)
    dir_off, dir_size = struct.unpack(">II", d[pos:pos + 8])
    print("dir_off", hex(dir_off), "dir_size", dir_size,
          "dir ends at EOF", dir_off + dir_size == len(d))
    dr = d[dir_off:dir_off + dir_size]
    counts = [struct.unpack_from(">I", dr, i * 4)[0] for i in range(6)]
    print("counts[0..5]", counts)
    u16_end = 24 + (counts[3] + counts[4]) * 2
    print("u16 section 24..%d, hex head %s" % (u16_end, dr[24:56].hex()))
    cnt = struct.unpack_from(">I", dr, u16_end)[0]
    print("string-pool count", cnt)
    p = u16_end + 4
    for _ in range(cnt):
        e = dr.find(b"\0", p)
        p = e + 1
    print("pool ends at", p)
    n = counts[0]
    print("entry table at", p, "entries", n,
          "bytes after entry table", len(dr) - (p + n * 16))
    tail = dr[p + n * 16:]
    print("tail hex (first 64)", tail[:64].hex())
    print("first 2 entries", [struct.unpack_from(">IIII", dr, p + i * 16)
                             for i in range(min(2, n))])


if __name__ == "__main__":
    main()
