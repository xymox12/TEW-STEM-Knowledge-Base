#!/usr/bin/env python3
"""Format-code histogram over every ``.bimage`` entry in the game (task D2).

Reads the cached ``bimages.json`` index (``scripts/index_game.py``) and writes
``<work>/survey/format_histogram.json`` and ``.md``:

* one row per (format code, bytes per 4x4 block, codec) with entry count,
  distinct payload count and total stored bytes, plus one example path;
* one row per format code with the header-word values it occurs with;
* a separate list of records whose size matches neither BC1 nor BC3 (nothing
  is skipped silently).

No payload is decoded here; the codec comes from the record size, which the
reference notes identify as the reliable signal.

Usage:
    python scripts/format_histogram.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


def alpha_class(s):
    """Strip the per-file block count: 'BC1 1-bit alpha (12/4096 ...)' -> 'BC1 1-bit alpha'."""
    return s.split(" (")[0] if s else s


def main():
    with open(str(config.INDEX / "bimages.json"), encoding="utf-8") as f:
        rows = json.load(f)
    by_fmt_codec = {}
    by_fmt = {}
    odd = []
    for b in rows:
        h = b["header"]
        codec = h["top_codec"] or "other"
        bpb = h["top_bytes_per_block"]
        key = (h["fmt"], codec, bpb)
        g = by_fmt_codec.setdefault(key, {"entries": 0, "names": set(), "payloads": set(),
                                          "stored": 0, "example": b["name"],
                                          "widths": set(), "mips": set(), "alpha": set()})
        g["entries"] += 1
        g["names"].add(b["name"].lower())
        g["payloads"].add(b["payload_sha256"])
        g["stored"] += b["comp_size"]
        g["widths"].add("%dx%d" % (h["width"], h["height"]))
        g["mips"].add(h["mip_count"])
        g["alpha"].add(alpha_class(h["alpha"]))
        f = by_fmt.setdefault(h["fmt"], {"entries": 0, "payloads": set(),
                                         "b20": set(), "f21": set(), "f25": set(),
                                         "f29": set(), "depth": set(),
                                         "faces": set(), "version": set(),
                                         "example": b["name"]})
        f["entries"] += 1
        f["payloads"].add(b["payload_sha256"])
        for k in ("b20", "f21", "f25", "f29", "depth", "version"):
            f[k].add(h[k])
        f["faces"].add(h["face_count"])
        if codec == "other":
            odd.append({"name": b["name"], "package": b["package"], "entry": b["entry"],
                        "bytes_per_pixel": h.get("top_bytes_per_pixel"),
                        "record_size": h["top_record"]["size"] if h["top_record"] else None,
                        "width": h["width"], "height": h["height"]})
    out = {
        "entries": len(rows),
        "distinct_payloads": len({b["payload_sha256"] for b in rows}),
        "by_fmt_codec": [
            {"fmt": k[0], "codec": k[1], "bytes_per_block": k[2],
             "entries": v["entries"], "distinct_names": len(v["names"]),
             "distinct_payloads": len(v["payloads"]), "stored_bytes": v["stored"],
             "example": v["example"], "widths": sorted(v["widths"]),
             "mips": sorted(v["mips"]), "alpha": sorted(v["alpha"])}
            for k, v in sorted(by_fmt_codec.items(), key=lambda kv: (kv[0][0], kv[0][1]))],
        "by_fmt": [
            {"fmt": k, "entries": v["entries"], "distinct_payloads": len(v["payloads"]),
             "b20": sorted(v["b20"]), "f21": sorted(v["f21"]), "f25": sorted(v["f25"]),
             "f29": sorted(v["f29"]), "depth": sorted(v["depth"]),
             "faces": sorted(v["faces"]), "version": sorted(v["version"]),
             "example": v["example"]}
            for k, v in sorted(by_fmt.items())],
        "neither_bc1_nor_bc3": odd,
    }
    with open(str(config.SURVEY / "format_histogram.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)

    L = ["# .bimage format-code histogram (generated)\n",
         "From %d entries, %d distinct payloads.\n" % (out["entries"], out["distinct_payloads"]),
         "Codec is taken from the top-mip record size (8 B/block = BC1, 16 B/block = BC3/BC2/BC7,",
         "w*h*4 = uncompressed RGBA8) -- the format code alone does not choose it.\n",
         "| fmt | codec | B/block | entries | distinct names | distinct payloads | stored (MB) | widths | mips | alpha | example |",
         "|---:|---|---:|---:|---:|---:|---:|---|---:|---|---|"]
    for r in out["by_fmt_codec"]:
        L.append("| %d | %s | %s | %d | %d | %d | %.1f | %s | %s | %s | `%s` |"
                 % (r["fmt"], r["codec"], "%.0f" % r["bytes_per_block"] if r["bytes_per_block"] else "-",
                    r["entries"], r["distinct_names"], r["distinct_payloads"],
                    r["stored_bytes"] / 1e6, ", ".join(r["widths"][:4]),
                    ", ".join(map(str, r["mips"])), "; ".join(r["alpha"]), r["example"]))
    L += ["", "## Header words per format code", "",
          "| fmt | entries | b20 | f21 | f25 | f29 | depth | faces | version |",
          "|---:|---:|---|---|---|---|---:|---:|---|"]
    for r in out["by_fmt"]:
        L.append("| %d | %d | %s | %s | %s | %s | %s | %s | %s |"
                 % (r["fmt"], r["entries"], r["b20"], r["f21"], r["f25"], r["f29"],
                    r["depth"], r["faces"], r["version"]))
    L += ["", "## Records that are neither BC1 nor BC3", ""]
    if not odd:
        L.append("None: every top-mip record is 8 or 16 bytes per 4x4 block.")
    for r in odd:
        L.append("- `%s` (%s#%d) %dx%d, %.2f B/px, record %s"
                 % (r["name"], r["package"], r["entry"], r["width"], r["height"],
                    r["bytes_per_pixel"] or 0, r["record_size"]))
    with open(str(config.SURVEY / "format_histogram.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("formats: %d  (fmt,codec) groups: %d  odd records: %d"
          % (len(out["by_fmt"]), len(out["by_fmt_codec"]), len(odd)))
    print("wrote", config.SURVEY / "format_histogram.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
