# Copy-only package rebuilder, v2. Fixes the layout: five BE u32 counts (c0..c4),
# then u16 A[c3] and B[c4] starting at byte 20, then u32 poolSize (= total name bytes
# including NULs), u32 poolCount, NUL-terminated names, then the file (16 B),
# object (12 B) and group (10 B) tables. poolSize is recomputed on every write.
# Writes a NEW file only. Usage:
#   python add_p1_entry_v2.py <src> <dst> --roundtrip
#   python add_p1_entry_v2.py <src> <dst> [--group NAME] [--deflate] --add ENTRY OBJECT TYPE PAYLOAD ...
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
    c0, c1, c2, c3, c4 = [struct.unpack_from(">I", dr, i * 4)[0] for i in range(5)]
    base = 20
    nU = c3 + c4
    u16 = [struct.unpack_from(">H", dr, base + i * 2)[0] for i in range(nU)]
    p = base + nU * 2
    pool_size = struct.unpack_from(">I", dr, p)[0]
    cnt = struct.unpack_from(">I", dr, p + 4)[0]
    p += 8
    pool = []
    start = p
    for _ in range(cnt):
        e = dr.find(b"\0", p)
        pool.append(dr[p:e])
        p = e + 1
    if p - start != pool_size:
        raise SystemExit("pool size field %d does not match name bytes %d" % (pool_size, p - start))
    ent = [list(struct.unpack_from(">IIII", dr, p + i * 16)) for i in range(c0)]
    p += c0 * 16
    objs = [list(struct.unpack_from(">IIHH", dr, p + i * 12)) for i in range(c1)]
    p += c1 * 12
    grps = [list(struct.unpack_from(">IHHH", dr, p + i * 10)) for i in range(c2)]
    p += c2 * 10
    if p != len(dr):
        raise SystemExit("directory length mismatch: parsed %d of %d" % (p, len(dr)))
    return {"A": u16[:c3], "B": u16[c3:], "pool": pool, "ent": ent, "objs": objs, "grps": grps}


def build_dir(P):
    out = bytearray()
    out += struct.pack(">5I", len(P["ent"]), len(P["objs"]), len(P["grps"]),
                       len(P["A"]), len(P["B"]))
    for v in P["A"] + P["B"]:
        out += struct.pack(">H", v)
    body = b"".join(s + b"\0" for s in P["pool"])
    out += struct.pack(">I", len(body))
    out += struct.pack(">I", len(P["pool"]))
    out += body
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
    ap.add_argument("--deflate", action="store_true")
    ap.add_argument("--group", default=None, help="add the new objects to this group (e.g. _PATCH_COMMON_)")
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
        return
    payload_area = d[dir_field + 8:dir_off]
    new_payloads = bytearray()
    cur = dir_off
    added = []
    new_obj_idx = []
    for entry, obj, typ, path in a.add:
        blob = open(path, "rb").read()
        ni = pool_index(P, entry)
        oi = pool_index(P, obj)
        ti = pool_index(P, typ)
        stored = blob
        if a.deflate:
            co = zlib.compressobj(9, zlib.DEFLATED, -15)
            stored = co.compress(blob) + co.flush(zlib.Z_SYNC_FLUSH)
        P["ent"].append([ni, cur, len(stored), len(blob)])
        new_payloads += stored
        cur += len(stored)
        first = len(P["A"])
        P["A"].append(len(P["ent"]) - 1)
        P["objs"].append([oi, ti, 1, first])
        new_obj_idx.append(len(P["objs"]) - 1)
        added.append((entry, cur - len(stored), len(stored)))
    if a.group:
        gi = [i for i, g in enumerate(P["grps"]) if P["pool"][g[0]] == a.group.encode("latin-1")]
        if len(gi) != 1:
            raise SystemExit("group %s not found" % a.group)
        g = P["grps"][gi[0]]
        members = P["B"][g[3]:g[3] + g[1]]
        newfirst = len(P["B"])
        P["B"] = P["B"] + members + new_obj_idx
        P["grps"][gi[0]] = [g[0], g[1] + len(new_obj_idx), g[2], newfirst]
    newdir = build_dir(P)
    head = bytearray(d[:dir_field])
    head += struct.pack(">II", dir_off + len(new_payloads), len(newdir))
    out = bytes(head) + payload_area + bytes(new_payloads) + newdir
    open(a.dst, "wb").write(out)
    d3 = open(a.dst, "rb").read()
    f3, o3, s3 = parse_header(d3)
    if o3 + s3 != len(d3):
        raise SystemExit("self-check: directory not at end")
    P3 = parse_dir(d3[o3:o3 + s3])
    for entry, off, size in added:
        found = [e for e in P3["ent"] if P3["pool"][e[0]] == entry.encode("latin-1")]
        if not found or found[0][1] != off or found[0][2] != size:
            raise SystemExit("self-check failed for " + entry)
    print("wrote %s: entries %d, objects %d, groups %d, pool bytes %d (self-check ok)"
          % (a.dst, len(P3["ent"]), len(P3["objs"]), len(P3["grps"]),
             sum(len(s) + 1 for s in P3["pool"])))


if __name__ == "__main__":
    main()
