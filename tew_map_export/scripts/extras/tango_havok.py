#!/usr/bin/env python3
"""
tango_havok.py -- inspect the Havok binary tagfiles inside a TEW collision
resource (the "world" resource extracted by tango_extract.py).

Decoded from EvilWithin.exe:
  * tagfile magic + file header
  * the metadata type table (classes, parents, members, member types)
  * the value encoding (signed LEB128 varints)

Value encoding (readers at 0x590190 / 0x590300 / 0x590BA0):
    byte0 = (value << 1) | bit0      bit0 = sign (or string "reference" flag)
           bit7 = continuation
    value = (byte0 >> 1) & 0x3F | (byte1 & 0x7F) << 6 | ...
    strings: varint byte count, then raw bytes (no NUL)

Tags: TAG_FILE_INFO=1 TAG_METADATA=2 TAG_OBJECT=3 TAG_OBJECT_REMEMBER=4
      TAG_OBJECT_BACKREF=5 TAG_OBJECT_NULL=6 TAG_FILE_END=7

Metadata class record:
    string  className
    varint  classVersion
    varint  parentIndex + 1          (0 = root)
    varint  numMembers
    repeat numMembers:
        string memberName
        varint memberType
        varint extra                 (member types 33 and 35)
        string typeName              (member types 9 and 25)
        [name may be a reference: bit0 of its length byte set]

Usage:
    python tango_havok.py <world_file> [--hex]
"""

import sys

MAGIC = bytes.fromhex("1e0db0cacefa11d0")
TAG_NAMES = {1: "FILE_INFO", 2: "METADATA", 3: "OBJECT", 4: "OBJECT_REMEMBER",
             5: "OBJECT_BACKREF", 6: "OBJECT_NULL", 7: "FILE_END"}
NAME_TYPES = {9, 25}
COUNT_TYPES = {33, 35}


def rd(buf, pos):
    b = buf[pos]
    pos += 1
    flag = b & 1
    mag = (b >> 1) & 0x3F
    shift = 6
    while b & 0x80:
        b = buf[pos]
        pos += 1
        mag |= (b & 0x7F) << shift
        shift += 7
    return mag, flag, pos


def rv(buf, pos):
    mag, flag, pos = rd(buf, pos)
    return (-mag if flag else mag), pos


def rs(buf, pos):
    mag, ref, pos = rd(buf, pos)
    if ref:
        return "<ref %d>" % mag, pos
    return buf[pos:pos + mag].decode("latin-1", "replace"), pos + mag


def parse_tagfile(buf):
    assert buf[:8] == MAGIC, "not a binary tagfile"
    pos = 8
    tag, pos = rv(buf, pos)
    assert tag == 1, "expected TAG_FILE_INFO"
    version, pos = rv(buf, pos)
    contents, pos = rs(buf, pos)
    extras = []
    for _ in range(4):
        v, pos = rv(buf, pos)
        extras.append(v)

    classes = []
    tag, pos = rv(buf, pos)
    guard = 0
    while tag == 2 and guard < 200:
        guard += 1
        name, pos = rs(buf, pos)
        cver, pos = rv(buf, pos)
        parent, pos = rv(buf, pos)
        nmemb, pos = rv(buf, pos)
        members = []
        for _ in range(nmemb):
            mn, pos = rs(buf, pos)
            mt, pos = rv(buf, pos)
            extra = None
            if mt in NAME_TYPES:
                extra, pos = rs(buf, pos)
            elif mt in COUNT_TYPES:
                extra, pos = rv(buf, pos)
            members.append((mn, mt, extra))
        classes.append((name, cver, parent, members))
        tag, pos = rv(buf, pos)
    return dict(version=version, contents=contents, extras=extras,
                classes=classes, next_tag=tag, object_pos=pos)


def split_blocks(d):
    idx = []
    s = 0
    while True:
        i = d.find(MAGIC, s)
        if i < 0:
            break
        idx.append(i)
        s = i + 1
    return [(idx[k], idx[k + 1] if k + 1 < len(idx) else len(d)) for k in range(len(idx))]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    d = open(argv[1], "rb").read()
    spans = split_blocks(d)
    print("%d tagfile blocks" % len(spans))
    for i, (a, b) in enumerate(spans):
        blk = d[a:b]
        tf = parse_tagfile(blk)
        print("\n=== block %d @ 0x%x: %d bytes, tagfile v%d, contents %s ==="
              % (i, a, len(blk), tf["version"], tf["contents"]))
        print("    header extras:", tf["extras"])
        print("    %d classes, next %s at 0x%x (%d bytes of object data)"
              % (len(tf["classes"]),
                 TAG_NAMES.get(tf["next_tag"], tf["next_tag"]),
                 tf["object_pos"], len(blk) - tf["object_pos"]))
        for k, (name, ver, parent, members) in enumerate(tf["classes"]):
            par = parent - 1 if parent else -1
            print("      [%2d] %-62s v%d parent=%d (%d members)"
                  % (k, name, ver, par, len(members)))
            for mn, mt, extra in members:
                print("            %-40s type=%-3d %s"
                      % (mn, mt, "" if extra is None else extra))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
