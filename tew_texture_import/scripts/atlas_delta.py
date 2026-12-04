#!/usr/bin/env python3
"""Reverse-delta backup for a repacked ``.pages`` atlas.

A repack moves every record after the first changed one, so a full copy is the
safe but expensive option.  The delta stores:

* the original 0x80-byte header;
* the original record layout (key, old offset/size, new offset/size);
* the full original bytes of every replaced record.

Every other record's content is unchanged; only its four child links and child
sizes moved, and those are recomputed from the layout on restore.  The result
is byte-identical to the original file.

File format is a zip:
    meta.json     shas, sizes, header, replaced-record table
    layout.bin    n * '<BHHIIII' (mip,x,y,old_off,old_size,new_off,new_size)
    records.bin   concatenated original record bytes for the replaced records
"""
import hashlib
import json
import os
import struct
import zipfile

LAYOUT = struct.Struct("<BHHIIII")
HEADER = 0x80
ALIGN = 0x40


def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def make_delta(atlas, recs, new_off, new_size, replacements, delta_path,
               original_sha=None, patched_sha=None):
    original_sha = original_sha or sha256_file(atlas)
    with open(atlas, "rb") as f:
        header = f.read(HEADER)
        replaced = []
        for r in recs:
            off = r["off"]
            if off in replacements:
                f.seek(off)
                data = f.read(r["size"])
                replaced.append((off, data))
    records_blob = bytearray()
    replaced_meta = []
    for off, data in replaced:
        replaced_meta.append([off, len(records_blob), len(data)])
        records_blob += data
    layout = bytearray()
    for r in recs:
        off = r["off"]
        layout += LAYOUT.pack(r["mip"], r["x"], r["y"], off, r["size"],
                              new_off[off], new_size[off])
    meta = {
        "version": 1,
        "atlas": os.path.abspath(atlas),
        "original_sha256": original_sha,
        "original_size": os.path.getsize(atlas),
        "patched_sha256": patched_sha,
        "patched_size": sum(new_size.values()),
        "header_hex": header.hex(),
        "records": len(recs),
        "replaced": replaced_meta,
    }
    tmp = delta_path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        z.writestr("meta.json", json.dumps(meta, indent=1))
        z.writestr("layout.bin", bytes(layout))
        z.writestr("records.bin", bytes(records_blob))
    os.replace(tmp, delta_path)
    return {"delta_bytes": os.path.getsize(delta_path),
            "replaced_records": len(replaced),
            "replaced_bytes": len(records_blob),
            "layout_bytes": len(layout),
            "full_bytes": os.path.getsize(atlas)}


def _read_meta(delta_path):
    with zipfile.ZipFile(delta_path) as z:
        meta = json.loads(z.read("meta.json"))
        layout = LAYOUT.iter_unpack(z.read("layout.bin"))
        layout = [dict(zip(("mip", "x", "y", "old_off", "old_size",
                            "new_off", "new_size"), row)) for row in layout]
        return meta, layout


def restore_delta(atlas, delta_path, tmp_path, expect_patched=True):
    meta, layout = _read_meta(delta_path)
    cur_sha = sha256_file(atlas)
    if expect_patched and meta.get("patched_sha256") and \
            cur_sha != meta["patched_sha256"]:
        raise ValueError("atlas is not the patched file (%s)" % cur_sha)
    new_to_old = {r["new_off"]: r["old_off"] for r in layout}
    old_size = {r["old_off"]: r["old_size"] for r in layout}
    with zipfile.ZipFile(delta_path) as z:
        blob = z.read("records.bin")
    replaced = {}
    for old_off, start, length in meta["replaced"]:
        replaced[old_off] = blob[start:start + length]
    total = 0
    with open(atlas, "rb") as fin, open(tmp_path, "wb") as fout:
        fout.write(bytes.fromhex(meta["header_hex"]))
        for r in sorted(layout, key=lambda x: x["old_off"]):
            old_off = r["old_off"]
            if old_off in replaced:
                data = replaced[old_off]
            else:
                fin.seek(r["new_off"])
                data = bytearray(fin.read(r["new_size"]))
                if len(data) != r["new_size"]:
                    raise ValueError("short record at 0x%x" % r["new_off"])
                for i in range(4):
                    lo = 0x08 + 4 * i
                    so = 0x18 + 2 * i
                    link = struct.unpack_from("<I", data, lo)[0]
                    if link:
                        target_new = link * ALIGN
                        target_old = new_to_old.get(target_new)
                        if target_old is None:
                            raise ValueError("link 0x%x not in the old layout"
                                             % target_new)
                        struct.pack_into("<I", data, lo, target_old // ALIGN)
                        units = old_size[target_old] // ALIGN
                        if units > 0xFFFF:
                            raise ValueError("child size too large")
                        struct.pack_into("<H", data, so, units)
                    else:
                        struct.pack_into("<H", data, so, 0)
                data = bytes(data)
            if len(data) != r["old_size"]:
                raise ValueError("record 0x%x size %d != old %d"
                                 % (old_off, len(data), r["old_size"]))
            fout.write(data)
            total += len(data)
    if total + HEADER != os.path.getsize(tmp_path):
        raise ValueError("restored size mismatch")
    got = sha256_file(tmp_path)
    if got != meta["original_sha256"]:
        raise ValueError("restored sha256 %s != original %s"
                         % (got, meta["original_sha256"]))
    return {"original_sha256": got, "original_size": os.path.getsize(tmp_path)}
