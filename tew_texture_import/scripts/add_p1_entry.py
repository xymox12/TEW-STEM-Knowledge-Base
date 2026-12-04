# Copy-only package rebuilder. Reads a .tangoresource, optionally appends stored
# (uncompressed) file entries + object records, and writes a NEW file.
# It never touches the input. Layout follows the verified directory format:
#   header (magic, name records, dir_off, dir_size), payload area,
#   directory = 6 BE u32 counts, u16 A[c3] + u16 B[c4], u32 pool count + NUL strings,
#   c0 x 16-byte file entries, c1 x 12-byte object records, c2 x 10-byte group records.
# Usage:
#   python add_p1_entry.py <src> <dst> --roundtrip
#   python add_p1_entry.py <src> <dst> --add <file_entry_name> <object_name> <type> <payload_file>
import argparse
import struct
import zlib

MAGIC = b"\x23\x94\xab\xcd"


def parse_header(d):
    if d[:4] != MAGIC:
        raise SystemExit("bad magic")
    n = struct.unpack(">I", d[4:8])[0]
    pos = 8
    for _ in range(n):
        la = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4 + la
        lb = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4 + lb + 4
    dir_field = pos
    dir_off, dir_size = struct.unpack(">II", d[pos:pos + 8])
    return dir_field, dir_off, dir_size


def parse_dir(dr):
    c = [struct.unpack_from(">I", dr, i * 4)[0] for i in range(6)]
    c0, c1, c2, c3, c4 = c[:5]
    u16_end = 24 + (c3 + c4) * 2
    u16 = [struct.unpack_from(">H", dr, 24 + i * 2)[0] for i in range(c3 + c4)]
    cnt = struct.unpack_from(">I", dr, u16_end)[0]
    p = u16_end + 4
    pool = []
    for _ in range(cnt):
        e = dr.find(b"\0", p)
        pool.append(dr[p:e])
        p = e + 1
    ent = [list(struct.unpack_from(">IIII", dr, p + i * 16)) for i in range(c0)]
    p += c0 * 16
    objs = [list(struct.unpack_from(">IIHH", dr, p + i * 12)) for i in range(c1)]
    p += c1 * 12
    grps = [list(struct.unpack_from(">IHHH", dr, p + i * 10)) for i in range(c2)]
    p += c2 * 10
    if p != len(dr):
        raise SystemExit("directory length mismatch: parsed %d of %d" % (p, len(dr)))
    return {"c5": c[5], "A": u16[:c3], "B": u16[c3:], "pool": pool,
            "ent": ent, "objs": objs, "grps": grps}


def build_dir(P):
    out = bytearray()
    out += struct.pack(">6I", len(P["ent"]), len(P["objs"]), len(P["grps"]),
                       len(P["A"]), len(P["B"]), P["c5"])
    for v in P["A"] + P["B"]:
        out += struct.pack(">H", v)
    out += struct.pack(">I", len(P["pool"]))
    for s in P["pool"]:
        out += s + b"\0"
    for e in P["ent"]:
        out += struct.pack(">IIII", *e)
    for o in P["objs"]:
        out += struct.pack(">IIHH", *o)
    for g in P["grps"]:
        out += struct.pack(">IHHH", *g)
    return bytes(out)


def pool_index(P, text):
    b = text.encode("latin-1")
    if b in P["pool"]:
        return P["pool"].index(b)
    P["pool"].append(b)
    return len(P["pool"]) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--roundtrip", action="store_true")
    ap.add_argument("--deflate", action="store_true",
                    help="store new payloads raw-deflated (as the stock packages do)")
    ap.add_argument("--add", nargs=4, action="append", default=[],
                    metavar=("ENTRY", "OBJECT", "TYPE", "PAYLOAD"))
    a = ap.parse_args()
    d = open(a.src, "rb").read()
    dir_field, dir_off, dir_size = parse_header(d)
    if dir_off + dir_size != len(d):
        raise SystemExit("directory is not at end of file; stop")
    dr = d[dir_off:dir_off + dir_size]
    P = parse_dir(dr)
    if build_dir(P) != dr:
        raise SystemExit("directory rebuild does not match the original bytes; stop")
    print("directory rebuild matches original bytes (%d entries, %d objects, %d groups)"
          % (len(P["ent"]), len(P["objs"]), len(P["grps"])))
    if not a.add:
        if a.roundtrip:
            d2 = d[:dir_field] + struct.pack(">II", dir_off, dir_size) + d[dir_field + 8:]
            print("whole-file round trip identical:", d2 == d)
        return
    payload_area = d[dir_field + 8:dir_off]
    new_payloads = bytearray()
    cur = dir_off
    added = []
    for entry, obj, typ, path in a.add:
        blob = open(path, "rb").read()
        ni = pool_index(P, entry)
        oi = pool_index(P, obj)
        ti = pool_index(P, typ)
        stored = blob
        if a.deflate:
            co = zlib.compressobj(9, zlib.DEFLATED, -15)
            # Match the shipped streams: end with Z_SYNC_FLUSH, not Z_FINISH.
            # A Z_FINISH stream stalls the background loader (see patch_packages.deflate).
            stored = co.compress(blob) + co.flush(zlib.Z_SYNC_FLUSH)
        P["ent"].append([ni, cur, len(stored), len(blob)])
        new_payloads += stored
        cur += len(stored)
        first = len(P["A"])
        P["A"].append(len(P["ent"]) - 1)
        P["objs"].append([oi, ti, 1, first])
        added.append((entry, cur - len(stored), len(stored)))
    newdir = build_dir(P)
    head = bytearray(d[:dir_field])
    head += struct.pack(">II", dir_off + len(new_payloads), len(newdir))
    out = bytes(head) + payload_area + bytes(new_payloads) + newdir
    open(a.dst, "wb").write(out)
    # self-check: re-parse the output and confirm each added entry
    d3 = open(a.dst, "rb").read()
    f3, o3, s3 = parse_header(d3)
    if o3 + s3 != len(d3):
        raise SystemExit("self-check: directory not at end")
    P3 = parse_dir(d3[o3:o3 + s3])
    for entry, off, size in added:
        found = [e for e in P3["ent"] if P3["pool"][e[0]] == entry.encode("latin-1")]
        if not found or found[0][1] != off or found[0][2] != size:
            raise SystemExit("self-check failed for " + entry)
        if d3[off:off + size] != open(a.src, "rb").read()[0:0] + d3[off:off + size]:
            pass
    print("wrote", a.dst, "entries", len(P3["ent"]), "objects", len(P3["objs"]),
          "added", len(added))


if __name__ == "__main__":
    main()
