#!/usr/bin/env python3
"""pkg_entities.py -- decode the entity table that ships inside a TEW chapter package.

Every story chapter `base\\<chapter>.tangoresource` contains one resource whose
decompressed payload is the complete entity table of the map.  It is found by
content signature (`00 00 00 05` and `idWorldspawn` in the first 64 bytes), not
by its package name -- the package index labels it wrongly.

The output rows use the same schema as `parse_save_entities.py`
(name, class, entity_def, models, layers, origin_render, origin_local, axis,
offset), so every downstream step can take either source unchanged.

Format summary (verified, see docs/pkg_entities_format.md):

    payload header:
        u32 BE version (5)
        u32 BE header_count      (NOT the record count; meaning unknown)
        record 0 prefix block starts at 0x08

    record:
        [prefix] 01 xx xx 00 00 00 nLayers
                 nLayers x ( u32 LE len ; layer )
                 C0 C4 7B BD
                 u32 BE size1        (= size2 + 16)
                 u32 BE size2        (= bytes from class start to the end mark)
        [body]   u32 LE classLen ; class ; f32 BE origin[3] ; f32 BE axis[9]
                 u32 LE nameLen ; name ; 0x00
                 u32 LE 9 "entityDef" ; u32 LE n ; value
                 ... spawnargs / model list ...
        [end]    D7 BD C4 7D
        (after an idLightProbeArea / idEnvArea body an extra u16 array may follow
         the end mark, before the next prefix block)

Usage:
    python pkg_entities.py --pkg <chapter>.tangoresource --json out.json
    python pkg_entities.py --pkg <chapter>.tangoresource --stats
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tango_extract  # noqa: E402

SCALE = 128.0
VERSION = 5
HASH_END = b"\xd7\xbd\xc4\x7d"      # record end mark, follows the body
HASH_PREFIX = b"\xc0\xc4\x7b\xbd"   # precedes size1/size2 in every prefix block
MODEL_EXTS = (".lwo", ".md6mesh", ".md6", ".bmd6model")
MAX_LAYERS = 8
# second (spawn/initial) transform follows the entityDef value when the u32
# before it is 2; the other 62 values in chapter 6 are a different layout.
SECOND_TRANSFORM_TAG = 2


def _u32le(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _u32be(d, o):
    return struct.unpack_from(">I", d, o)[0]


def _f32be(d, o):
    return struct.unpack_from(">f", d, o)[0]


def _printable(raw: bytes) -> bool:
    return all(32 <= c < 127 for c in raw)


def _peek(raw, comp, uncomp, n=64):
    """First n bytes of a payload without decompressing all of it."""
    if comp == uncomp:
        return raw[:n]
    try:
        return zlib.decompressobj(-15).decompress(raw[:8192], n)
    except zlib.error:
        return b""


def find_entity_entry(pkg):
    """Return (entry_index, payload) of the entity table, by content signature."""
    for i, (name_idx, off, comp, uncomp) in enumerate(pkg.entries):
        if uncomp < 1024 or off + comp > len(pkg.data):
            continue
        head = _peek(pkg.data[off:off + comp], comp, uncomp, 64)
        if head[:4] == struct.pack(">I", VERSION) and b"idWorldspawn" in head:
            return i, pkg.payload(i)
    raise ValueError("no entity table found in %s" % getattr(pkg, "path", "package"))


def _parse_header(d, o):
    """Fixed part of a record.  Returns None if it does not validate."""
    n = len(d)
    if o + 4 > n:
        return None
    clen = _u32le(d, o)
    if not (1 <= clen <= 128):
        return None
    cls_raw = d[o + 4:o + 4 + clen]
    if not _printable(cls_raw) or not chr(cls_raw[0]).isalpha():
        return None
    base = o + 4 + clen
    if base + 52 > n:
        return None
    origin = [_f32be(d, base + 4 * i) for i in range(3)]
    if any(not math.isfinite(v) or abs(v) > 1e6 for v in origin):
        return None
    axis = [_f32be(d, base + 12 + 4 * i) for i in range(9)]
    if any(not math.isfinite(v) for v in axis):
        return None
    nlen = _u32le(d, base + 48)
    if not (0 <= nlen <= 1024):
        return None
    name_raw = d[base + 52:base + 52 + nlen]
    if len(name_raw) != nlen or not _printable(name_raw):
        return None
    if d[base + 52 + nlen:base + 53 + nlen] != b"\0":
        return None
    return {
        "offset": o,
        "class": cls_raw.decode("latin-1"),
        "origin": origin,
        "axis": axis,
        "name": name_raw.decode("latin-1"),
        "header_end": base + 52 + nlen + 1,
    }


def _parse_prefix(d, q, require_class=True):
    """Parse a prefix block at q (the '<u8 flag> xx xx 00 00 00 nLayers' group).

    The first byte is 0x01/0x02 in chapter packages and 0x03/0x04 in save
    snapshots; its meaning is unknown, so only require a small value.
    """
    n = len(d)
    if q + 11 > n:
        return None
    if not (1 <= d[q] <= 15) or d[q + 3:q + 6] != b"\x00\x00\x00":
        return None
    count = d[q + 6]
    if count > MAX_LAYERS:
        return None
    p = q + 7
    layers = []
    for _ in range(count):
        if p + 4 > n:
            return None
        length = _u32le(d, p)
        if not (1 <= length <= 512) or p + 4 + length > n:
            return None
        raw = d[p + 4:p + 4 + length]
        if not _printable(raw):
            return None
        layers.append(raw.decode("latin-1"))
        p += 4 + length
    if p + 12 > n or d[p:p + 4] != HASH_PREFIX:
        return None
    size1 = _u32be(d, p + 4)
    size2 = _u32be(d, p + 8)
    if size1 != size2 + 16 or size2 == 0:
        return None
    class_off = p + 12
    if class_off >= n:
        return None
    if require_class and _parse_header(d, class_off) is None:
        return None
    return {"group": q, "layers": layers, "size1": size1, "size2": size2,
            "class_off": class_off}


def _find_prefix(d, start, limit=600):
    """Locate the next prefix block at/after start.

    Usually it is exactly at `start` (the end mark is followed by the prefix);
    a few idLightProbeArea/idEnvArea records insert a u16 array after the end
    mark, so widen the search when needed.
    """
    end = min(len(d), start + limit)
    for q in range(start, end):
        if d[q] != 1:
            continue
        got = _parse_prefix(d, q)
        if got is not None:
            return got
    return None


def _strings(d, a, b):
    """Length-prefixed printable strings in [a, b)."""
    out = []
    p = a
    while p + 5 <= b:
        length = _u32le(d, p)
        if 1 <= length <= 300 and p + 4 + length <= b:
            raw = d[p + 4:p + 4 + length]
            if _printable(raw):
                out.append((p, raw.decode("latin-1")))
                p += 4 + length
                continue
        p += 1
    return out


def _clean_model(s):
    low = s.lower()
    for ext in MODEL_EXTS:
        k = low.find(ext)
        if k >= 0:
            return s[:k + len(ext)]
    return None


def _row_scale(axis):
    return [math.sqrt(axis[r * 3] ** 2 + axis[r * 3 + 1] ** 2 + axis[r * 3 + 2] ** 2)
            for r in range(3)]


def _max_shear(axis):
    """Largest |cos| between two axis rows (0 for orthogonal rows)."""
    rows = [axis[r * 3:r * 3 + 3] for r in range(3)]
    norms = [math.sqrt(sum(v * v for v in row)) for row in rows]
    worst = 0.0
    for i, j in ((0, 1), (0, 2), (1, 2)):
        if norms[i] * norms[j] > 0:
            worst = max(worst, abs(sum(rows[i][k] * rows[j][k] for k in range(3))
                                   / (norms[i] * norms[j])))
    return worst


def _resync(d, start):
    """Find the next plausible record after a decode failure."""
    n = len(d)
    for q in range(start + 1, min(n - 64, start + 0x10000)):
        h = _parse_header(d, q)
        if h is None:
            continue
        size2 = _u32be(d, q - 4)
        end = q + size2
        if 0 < size2 < 0x10000 and end + 4 <= n and d[end:end + 4] == HASH_END:
            return q
    return None


def decode_payload(d, keep_second_transform=True):
    """Decode a decompressed entity-table payload.

    Returns (rows, stats).  Rows use the parse_save_entities schema; records
    that cannot be decoded are listed in stats["undecoded"] instead of being
    dropped silently.
    """
    if len(d) < 32 or _u32be(d, 0) != VERSION:
        raise ValueError("not an entity table (version %r)" % (d[:4],))
    stats = {
        "payload_bytes": len(d),
        "header_version": _u32be(d, 0),
        "header_count": _u32be(d, 4),
        "records": 0,
        "undecoded": [],
        "no_entity_def": 0,
        "no_model": 0,
        "no_layer": 0,
        "non_unit_axis": 0,
        "shear_axis": 0,
        "second_transform_tag": collections.Counter(),
        "second_transform_differs": 0,
        "trailing_bytes": 0,
    }
    rows = []
    first = _parse_prefix(d, 0x08)
    if first is None:
        raise ValueError("cannot parse the first prefix block at 0x08")
    if first["class_off"] != 0x1b:
        # keep the chained value, but record the discrepancy
        stats["first_class_offset"] = first["class_off"]
    prefix = first
    class_off = first["class_off"]
    while class_off < len(d):
        h = _parse_header(d, class_off)
        if h is None:
            nxt = _resync(d, class_off)
            stats["undecoded"].append({"offset": class_off, "class": None,
                                       "resync": nxt})
            if nxt is None:
                stats["trailing_bytes"] = len(d) - class_off
                break
            got = None
            for q in range(max(0, nxt - 0x10000), nxt):
                if d[q] == 1:
                    cand = _parse_prefix(d, q)
                    if cand is not None and cand["class_off"] == nxt:
                        got = cand
                        break
            if got is None:
                stats["trailing_bytes"] = len(d) - nxt
                break
            prefix = got
            class_off = nxt
            continue

        end_mark = class_off + prefix["size2"]
        if end_mark + 4 > len(d) or d[end_mark:end_mark + 4] != HASH_END:
            stats["undecoded"].append({"offset": class_off, "class": h["class"],
                                       "reason": "end mark missing"})
        h["size2"] = prefix["size2"]
        h["end_mark"] = end_mark
        h["layers"] = prefix["layers"]
        h["layer_count"] = len(prefix["layers"])

        # entity_def is always the first key/value pair
        e = h["header_end"]
        entity_def = None
        if e + 13 <= len(d) and _u32le(d, e) == 9 and d[e + 4:e + 13] == b"entityDef":
            vlen = _u32le(d, e + 13)
            if vlen <= 300 and e + 17 + vlen <= len(d):
                entity_def = d[e + 17:e + 17 + vlen].decode("latin-1")
                pair_end = e + 17 + vlen
            else:
                pair_end = e + 13
        else:
            pair_end = e
            stats["no_entity_def"] += 1

        # body ends at the end mark; models and other strings live in between
        body_end = min(end_mark, len(d))
        texts = [s for _, s in _strings(d, h["header_end"], body_end)]
        models = []
        for s in texts:
            m = _clean_model(s)
            if m and m not in models:
                models.append(m)

        # second (spawn/initial) transform, only when tagged 2
        second = None
        if pair_end + 4 <= body_end:
            tag = _u32be(d, pair_end)
            stats["second_transform_tag"][tag] += 1
            if tag == SECOND_TRANSFORM_TAG and pair_end + 52 <= body_end:
                o2 = [_f32be(d, pair_end + 4 + 4 * i) for i in range(3)]
                a2 = [_f32be(d, pair_end + 16 + 4 * i) for i in range(9)]
                if all(math.isfinite(v) for v in o2 + a2):
                    second = (o2, a2)
        differs = False
        if second is not None:
            do = max(abs(second[0][i] - h["origin"][i]) for i in range(3))
            da = max(abs(second[1][i] - h["axis"][i]) for i in range(9))
            differs = do > 1e-4 or da > 1e-4
            if differs:
                stats["second_transform_differs"] += 1

        scale = _row_scale(h["axis"])
        if not all(0.99 < v < 1.01 for v in scale):
            stats["non_unit_axis"] += 1
        if _max_shear(h["axis"]) > 1e-4:
            stats["shear_axis"] += 1

        row = {
            "name": h["name"],
            "class": h["class"],
            "entity_def": entity_def,
            "models": models,
            "layers": h["layers"],
            "origin_render": [round(v, 4) for v in h["origin"]],
            "origin_local": [round(v / SCALE, 5) for v in h["origin"]],
            "axis": [round(v, 6) for v in h["axis"]],
            "offset": h["offset"],
        }
        if keep_second_transform and differs:
            row["spawn_origin_render"] = [round(v, 4) for v in second[0]]
            row["spawn_axis"] = [round(v, 6) for v in second[1]]
        rows.append(row)
        if not models:
            stats["no_model"] += 1
        if not h["layers"]:
            stats["no_layer"] += 1
        stats["records"] += 1

        # next prefix follows the end mark (optionally after a u16 array)
        if end_mark + 4 >= len(d):
            stats["trailing_bytes"] = len(d) - end_mark
            break
        got = _find_prefix(d, end_mark + 4, 600)
        if got is None:
            got = _find_prefix(d, end_mark + 4, 0x20000)
        if got is None:
            stats["trailing_bytes"] = len(d) - end_mark
            stats["undecoded"].append({"offset": class_off, "class": h["class"],
                                       "reason": "no next prefix"})
            break
        prefix = got
        class_off = prefix["class_off"]
    return rows, stats


def decode_package(path, keep_second_transform=True):
    """Open a .tangoresource and decode its entity table."""
    pkg = tango_extract.Package(path)
    idx, payload = find_entity_entry(pkg)
    rows, stats = decode_payload(payload, keep_second_transform)
    stats["entry_index"] = idx
    stats["entry_name"] = pkg.name_of(pkg.entries[idx][0])
    stats["package"] = os.path.basename(path)
    stats["classes"] = dict(collections.Counter(r["class"] for r in rows).most_common())
    stats["layers"] = dict(collections.Counter(
        l for r in rows for l in r["layers"]).most_common())
    return rows, stats


def write_json(rows, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
        fh.write("\n")


def write_csv(rows, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "class", "entity_def", "model", "layer",
                    "x_local", "y_local", "z_local",
                    "x_render", "y_render", "z_render"])
        for r in rows:
            w.writerow([r["name"], r["class"], r["entity_def"] or "",
                        ";".join(r["models"]), ";".join(r["layers"]),
                        r["origin_local"][0], r["origin_local"][1], r["origin_local"][2],
                        r["origin_render"][0], r["origin_render"][1], r["origin_render"][2]])


def report(stats):
    print("package %s, entity entry %s [%s]" % (
        stats.get("package"), stats.get("entry_index"), stats.get("entry_name")))
    print("payload %d bytes, header version %d, header count %d (not the record count)"
          % (stats["payload_bytes"], stats["header_version"], stats["header_count"]))
    print("records %d, undecoded %d, trailing bytes %d"
          % (stats["records"], len(stats["undecoded"]), stats["trailing_bytes"]))
    print("no entityDef %d, no model %d, no layer %d"
          % (stats["no_entity_def"], stats["no_model"], stats["no_layer"]))
    print("non-unit axis %d (shear %d), second transform differs %d %s"
          % (stats["non_unit_axis"], stats["shear_axis"],
             stats["second_transform_differs"],
             dict(stats["second_transform_tag"])))
    print("classes %d, layers %d" % (len(stats["classes"]), len(stats["layers"])))
    for rec in stats["undecoded"][:20]:
        print("  undecoded", rec)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pkg", required=True, help="chapter .tangoresource")
    ap.add_argument("--json", default="", help="write rows as JSON")
    ap.add_argument("--csv", default="", help="write rows as CSV")
    ap.add_argument("--stats", action="store_true", help="print statistics")
    ap.add_argument("--stats-json", default="", help="write statistics as JSON")
    ap.add_argument("--layer", default="", help="only rows with a layer containing this substring")
    ap.add_argument("--name", default="", help="only rows whose name contains this substring")
    ap.add_argument("--model", default="", help="only rows whose model contains this substring")
    a = ap.parse_args(argv)

    rows, stats = decode_package(a.pkg)
    if a.stats or not (a.json or a.csv or a.stats_json):
        report(stats)
    if a.layer:
        needle = a.layer.lower()
        rows = [r for r in rows if any(needle in l.lower() for l in r["layers"])]
    if a.name:
        needle = a.name.lower()
        rows = [r for r in rows if needle in r["name"].lower()]
    if a.model:
        needle = a.model.lower()
        rows = [r for r in rows if any(needle in m.lower() for m in r["models"])]
    if a.json:
        write_json(rows, a.json)
        print("wrote", a.json, "(%d rows)" % len(rows))
    if a.csv:
        write_csv(rows, a.csv)
        print("wrote", a.csv, "(%d rows)" % len(rows))
    if a.stats_json:
        with open(a.stats_json, "w", encoding="utf-8") as fh:
            json.dump(stats, fh, indent=1)
        print("wrote", a.stats_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
