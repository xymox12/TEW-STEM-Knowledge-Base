#!/usr/bin/env python3
"""parse_save_entities.py -- extract entity placements from a TEW instance*.zwei save.

The `instanceNNNN.zwei` file in a TEW save slot is a bare RFC1951 deflate stream.
Once decompressed it is an idTech/serialized entity snapshot: for every entity it
stores the class name, origin, 3x3 axis matrix, entity name, entityDef, model
paths and active layer names.

This tool does not need the game running.  Point it at a `.zwei` (or an already
decompressed `.bin`) and it writes JSON/CSV placement rows.

Example:
    python parse_save_entities.py --in "C:\\Users\\...\\QUICKSAVE\\instance8598.zwei" \
        --json dump\\saves\\QUICKSAVE_entities.json --csv dump\\saves\\QUICKSAVE_entities.csv

    # only the opening save-room layers
    python parse_save_entities.py --in ... --layer saveroom_fileroom

Coordinates are reported both in render units (as stored) and local map units
(render / 128, the frame used by the OBJ exporter and ew_layer_log --where).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import struct
import sys
import zlib

SCALE = 128.0


def decompress_save(data: bytes) -> tuple[bytes, str]:
    """Return (payload, how).  Recognises a decompressed snapshot too."""
    if data[:4] == b"\x08\x00\x00\x00" and b"root/" in data[:64]:
        return data, "raw"
    try:
        out = zlib.decompressobj(-15).decompress(data)
    except Exception:
        out = b""
    if out and (b"root/" in out[:128] or out[:4] == b"\x08\x00\x00\x00"):
        return out, "deflate"
    # zlib/gzip variants
    for wbits in (15, 31):
        try:
            out = zlib.decompressobj(wbits).decompress(data)
            if out and b"root/" in out[:256]:
                return out, "zlib%d" % wbits
        except Exception:
            pass
    return data, "raw"


def le32(d: bytes, o: int) -> int:
    return struct.unpack_from("<I", d, o)[0]


def bef(d: bytes, o: int) -> float:
    return struct.unpack_from(">f", d, o)[0]


def scan_candidates(d: bytes) -> list[dict]:
    """Find [u32 len][class][origin 3f][axis 9f][u32 nameLen][name] records."""
    out = []
    n = len(d)
    for o in range(0, n - 80):
        l = le32(d, o)
        if not (3 <= l <= 64):
            continue
        raw = d[o + 4:o + 4 + l]
        if not all(32 <= c < 127 for c in raw):
            continue
        cls = raw.decode("latin-1")
        if not (cls.startswith("id") or cls.startswith("AI_") or
                cls.startswith("Target") or cls.startswith("func")):
            continue
        base = o + 4 + l
        origin = (bef(d, base), bef(d, base + 4), bef(d, base + 8))
        if any(not math.isfinite(v) or abs(v) > 1e6 for v in origin):
            continue
        axis = tuple(bef(d, base + 12 + 4 * i) for i in range(9))
        rows = [math.sqrt(sum(axis[r * 3 + c] ** 2 for c in range(3)))
                for r in range(3)]
        if not all(0.5 < r < 1.5 for r in rows):
            continue
        nl = le32(d, base + 48)
        if not (1 <= nl <= 128):
            continue
        nm = d[base + 52:base + 52 + nl]
        # The snapshot's strings are occasionally damaged by a back-reference
        # layer (e.g. "item_box_1x1_7\xbd" for "..._70"). Accept up to 3
        # non-printable bytes after a printable first byte and replace them
        # with '?'; class + origin + axis checks above already validated the
        # record. Strict (all printable) dropped 1,281 of 8,786 records.
        bad = sum(1 for c in nm if not (32 <= c < 127))
        if bad > 3 or not (32 <= nm[0] < 127):
            continue
        if bad:
            nm = bytes(c if 32 <= c < 127 else 0x3F for c in nm).rstrip(b"?")
        out.append({
            "offset": o,
            "class": cls,
            "origin_render": origin,
            "axis": axis,
            "name": nm.decode("latin-1"),
            "record_end": base + 52 + nl,
        })
    return out


_STR_START = re.compile(rb"[\x21-\x7e]")


def length_prefixed_strings(d: bytes, start: int, end: int) -> list[tuple[int, str]]:
    """Collect plausible u32-LE-length + ASCII strings in a window."""
    out = []
    p = start
    while p + 5 <= end:
        l = le32(d, p)
        if 1 <= l <= 256 and p + 4 + l <= end:
            raw = d[p + 4:p + 4 + l]
            if all(32 <= c < 127 for c in raw):
                out.append((p, raw.decode("latin-1")))
                p += 4 + l
                continue
        p += 1
    return out


def clean_model(s: str) -> str | None:
    """Cut the trailing byte/type junk from a snapshot string."""
    low = s.lower()
    for ext in (".lwo", ".md6mesh", ".md6", ".bmd6model"):
        k = low.find(ext)
        if k >= 0:
            return s[:k + len(ext)]
    return None


def clean_layer(s: str) -> str | None:
    if s.startswith("mapcontrol/"):
        m = re.match(r"mapcontrol/[A-Za-z0-9_./-]+", s)
        return m.group(0) if m else None
    return None


def build_rows(d: bytes) -> list[dict]:
    cands = scan_candidates(d)
    rows = []
    for i, c in enumerate(cands):
        start = c["record_end"]
        end = cands[i + 1]["offset"] if i + 1 < len(cands) else min(len(d), start + 4096)
        strings = length_prefixed_strings(d, start, end)
        texts = [s for _, s in strings]
        entity_def = None
        for j, s in enumerate(texts):
            if s == "entityDef" and j + 1 < len(texts):
                entity_def = texts[j + 1]
                break
        models = []
        layers = []
        for s in texts:
            m = clean_model(s)
            if m and m not in models:
                models.append(m)
            lay = clean_layer(s)
            if lay and lay not in layers:
                layers.append(lay)
        row = {
            "name": c["name"],
            "class": c["class"],
            "entity_def": entity_def,
            "models": models,
            "layers": layers,
            "origin_render": [round(v, 4) for v in c["origin_render"]],
            "origin_local": [round(v / SCALE, 5) for v in c["origin_render"]],
            "axis": [round(v, 6) for v in c["axis"]],
            "offset": c["offset"],
        }
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--in", dest="inp", required=True, help="instance*.zwei or decompressed .bin")
    ap.add_argument("--out-bin", default="", help="write the decompressed snapshot here")
    ap.add_argument("--json", default="", help="write placement rows as JSON")
    ap.add_argument("--csv", default="", help="write placement rows as CSV")
    ap.add_argument("--layer", default="", help="only rows with a layer containing this substring")
    ap.add_argument("--name", default="", help="only rows whose name contains this substring")
    ap.add_argument("--model", default="", help="only rows whose model contains this substring")
    ap.add_argument("--min-origin", default="", help="filter x,y,z,radius around x,y,z")
    args = ap.parse_args(argv)

    data = open(args.inp, "rb").read()
    payload, how = decompress_save(data)
    print("input %d bytes -> %d bytes (%s), %d entities"
          % (len(data), len(payload), how, 0))
    if args.out_bin:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_bin)) or ".", exist_ok=True)
        with open(args.out_bin, "wb") as fh:
            fh.write(payload)
        print("wrote", args.out_bin)

    rows = build_rows(payload)
    print("entities:", len(rows))

    if args.layer:
        needle = args.layer.lower()
        rows = [r for r in rows if any(needle in l.lower() for l in r["layers"])]
    if args.name:
        needle = args.name.lower()
        rows = [r for r in rows if needle in r["name"].lower()]
    if args.model:
        needle = args.model.lower()
        rows = [r for r in rows if any(needle in m.lower() for m in r["models"])]
    if args.min_origin:
        vals = [float(v) for v in args.min_origin.split(",")]
        if len(vals) != 4:
            raise SystemExit("--min-origin needs x,y,z,radius in local units")
        cx, cy, cz, radius = vals
        keep = []
        for r in rows:
            p = r["origin_local"]
            if ((p[0]-cx)**2 + (p[1]-cy)**2 + (p[2]-cz)**2) <= radius*radius:
                keep.append(r)
        rows = keep
        print("after radius filter:", len(rows))

    print("reported:", len(rows))
    with_models = [r for r in rows if r["models"]]
    print("with model:", len(with_models), " without:", len(rows) - len(with_models))

    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)) or ".", exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
            fh.write("\n")
        print("wrote", args.json)
    if args.csv:
        os.makedirs(os.path.dirname(os.path.abspath(args.csv)) or ".", exist_ok=True)
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["name", "class", "entity_def", "model", "layer",
                        "x_local", "y_local", "z_local",
                        "x_render", "y_render", "z_render"])
            for r in rows:
                w.writerow([
                    r["name"], r["class"], r["entity_def"] or "",
                    ";".join(r["models"]), ";".join(r["layers"]),
                    r["origin_local"][0], r["origin_local"][1], r["origin_local"][2],
                    r["origin_render"][0], r["origin_render"][1], r["origin_render"][2],
                ])
        print("wrote", args.csv)

    # small console sample
    for r in rows[:15]:
        print("  %-64s %-28s %s %s" % (
            r["name"][:64], (r["class"] or "")[:28],
            r["origin_local"], (r["models"][0] if r["models"] else "")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
