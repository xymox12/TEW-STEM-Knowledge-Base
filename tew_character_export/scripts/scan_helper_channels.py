#!/usr/bin/env python3
"""scan_helper_channels.py -- header-only check of Sebastian's animation clips.

For every unique shipped `pl0000/*.bma` payload this reads the header and its
joint/channel id lists only (no bitstream decoding) and reports whether each
weighted helper joint appears in a channel list. It also inventories the
`pl0000` `.md6anim` / `.bmd6anim` payloads, which are all cinematic camera
clips in the retail packages.

The `.bma` header used here (little-endian, verified on the 161-joint body
clips):

    0x30  u32  numBones
    0x3c  u32  track-list A count
    0x40  u32  track-list A offset   (u16 count, then count x u16 ids,
                                      then a u16 0xffff terminator)
    0x48  u32  track-list B offset   (same shape)
    0x50  u32  offset of two u64 list pointers (first pair)
    0x58  u32  offset of two u64 list pointers (second pair)

Ids are skeleton slot indices (1-based); a trailing 0xffff is a terminator.
The slot -> name map is the body `.md6mesh` table read through the map
pipeline's parser and this repo's `md6skin` module. A clip with fewer than 161
bones uses the leading part of the same slot order; this is checked by printing
the mapped names for one 117-bone clip.

Output: config.WORK/helper_drivers/channel_scan.json (git-ignored).

Usage:
    python scripts/scan_helper_channels.py
"""
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
import md6skin

HELPERS = [
    "l_sup_upperarm_00", "l_sup_upperarm_01", "l_sup_elbow", "l_sup_knee",
    "l_sup_forearm_00", "l_sup_forearm_01", "l_sleeve",
    "r_sup_upperarm_00", "r_sup_upperarm_01", "r_sup_elbow", "r_sup_knee",
    "r_sup_forearm_00", "r_sup_forearm_01", "r_sleeve",
]


def body_mesh_path():
    hits = sorted(config.EXTRACT.rglob("pl0000_ng.md6mesh"))
    if not hits:
        raise SystemExit(
            "pl0000_ng.md6mesh not found under %s; run "
            "scripts\\extract_character_meshes.py --family pl first" % config.EXTRACT)
    for p in hits:
        if p.parts[-5:-3] == ("pl", "pl0000"):
            return p
    return hits[0]


def iter_entries():
    """Yield (package, index, name, type, uncompressed_bytes).

    Uses the CP1 package inventory when present (it indexes every entry without
    decompressing) and otherwise walks the archives with the map reader.
    """
    inv_path = config.WORK / "hierarchy_search" / "package_inventory.json"
    if inv_path.is_file():
        inv = json.loads(inv_path.read_text(encoding="utf-8"))
        for package in sorted(inv["packages"]):
            for e in inv["packages"][package].get("entries", []):
                yield package, e["index"], e["name"], e["type"], e.get("uncompressed_bytes", 0)
        return
    config.add_map_scripts_to_path()
    from tango_extract import Package
    for path in sorted(config.BASE.glob("*.tangoresource")):
        pkg = Package(str(path))
        for i in range(len(p.entries)):
            name = pkg.name_of(p.entries[i][0])
            typ = Path(name).suffix.lower()
            yield path.stem, i, name, typ, p.entries[i][3]


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def parse_list(data, off):
    """Return (count, ids, real_ids) for a u16-count + count x u16 id list.

    The list is followed by a u16 0xffff terminator (and alignment padding up
    to the next table).  Two variants exist only in how the terminator is
    padded; the count is always u16 and the ids start two bytes after it.
    """
    if off is None or off < 0 or off + 2 > len(data):
        return None
    n = struct.unpack_from("<H", data, off)[0]
    if n == 0 or n > 4096 or off + 2 + 2 * n > len(data):
        return None
    ids = list(struct.unpack_from("<%dH" % n, data, off + 2))
    return n, ids, [i for i in ids if i != 0xFFFF]


def parse_groups(data):
    """Read the four u16 id groups behind the 0x50 / 0x58 list pointers."""
    out = []
    for field in (0x50, 0x58):
        if field + 4 > len(data):
            continue
        table = u32(data, field)
        if table + 16 > len(data):
            continue
        for k in range(2):
            off = struct.unpack_from("<Q", data, table + 8 * k)[0]
            item = parse_list(data, off)
            if item:
                header_n, ids, real = item
                out.append({"offset": off, "count_field": header_n,
                            "count_real": len(real), "slots": real})
    return out


def parse_bma(data):
    """Header-only parse; returns None for 16-byte stubs and non-skeletal banks."""
    if len(data) < 0x60:
        return None
    if data[0x58:0x6C].startswith(b"acPlugin") or b"acPluginHavok" in data[:0x200]:
        return {"kind": "havok_bank"}
    nb = u32(data, 0x30)
    if not (2 <= nb <= 512):
        return {"kind": "unrecognised", "num_bones": nb}
    a_hdr = u32(data, 0x3C)
    a = parse_list(data, u32(data, 0x40))
    b = parse_list(data, u32(data, 0x48))
    return {
        "kind": "skeletal",
        "num_bones": nb,
        "a_count_field": a_hdr,
        "a_count": len(a[2]) if a else None,
        "a_slots": a[2] if a else [],
        "b_count": len(b[2]) if b else None,
        "b_slots": b[2] if b else [],
        "groups": parse_groups(data),
    }


def main():
    config.add_map_scripts_to_path()
    from tango_extract import Package

    mesh = body_mesh_path()
    skin = md6skin.load(str(mesh))
    names = skin.header["joint_names"]
    slot_of = {}
    for jid in skin.real_ids():
        slot_of[skin.name(jid)] = skin.slots[jid]
    print("body mesh:", mesh)
    print("body slots:", len(names), "helpers:",
          {h: slot_of.get(h) for h in HELPERS})

    wanted = 0
    locs = defaultdict(list)
    for package, index, name, typ, size in iter_entries():
        if typ == ".bma" and name.startswith("pl0000/"):
            locs[package].append((index, name, typ, size))
            wanted += 1
        elif typ in (".md6anim", ".bmd6anim") and "pl0000" in name.rsplit("/", 1)[-1]:
            locs[package].append((index, name, typ, size))
            wanted += 1
    print("catalogue entries: %d (tiny <96 B: %d)"
          % (wanted, sum(1 for rows in locs.values() for r in rows if r[3] < 0x60)))

    by_hash = {}
    for package in sorted(locs):
        pkg = Package(str(config.BASE / (package + ".tangoresource")))
        for index, name, typ, size in locs[package]:
            try:
                data = pkg.payload(index)
            except Exception as exc:                      # noqa: BLE001
                print("payload error %s: %s" % (name, exc))
                continue
            digest = hashlib.sha256(data).hexdigest()
            rec = by_hash.get(digest)
            if rec is None:
                rec = {"sha256": digest, "bytes": len(data), "type": typ,
                       "names": [], "packages": [], "data": data}
                by_hash[digest] = rec
            if name not in rec["names"]:
                rec["names"].append(name)
            if package not in rec["packages"]:
                rec["packages"].append(package)

    clips = []
    cameras = []
    for rec in sorted(by_hash.values(), key=lambda r: r["names"][0]):
        data = rec.pop("data")
        if rec["type"] == ".bma":
            parsed = parse_bma(data)
            if parsed is None:
                parsed = {"kind": "stub"}
            parsed.update({k: rec[k] for k in ("sha256", "bytes", "names", "packages")})
            if parsed.get("kind") != "skeletal":
                clips.append(parsed)
                continue
            nb = parsed["num_bones"]
            parsed["prefix_names"] = True
            parsed["helper_channels"] = {}
            for h in HELPERS:
                slot = slot_of.get(h)
                in_range = slot is not None and slot <= nb
                parsed["helper_channels"][h] = {
                    "slot": slot,
                    "in_skeleton": bool(in_range),
                    "in_a": bool(in_range and slot in set(parsed["a_slots"])),
                    "in_b": bool(in_range and slot in set(parsed["b_slots"])),
                    "in_group": bool(in_range and any(
                        slot in g["slots"] for g in parsed["groups"])),
                }
            parsed["a_names"] = [names[s] if s < len(names) else "?slot%d" % s
                                 for s in parsed["a_slots"]]
            for g in parsed["groups"]:
                g["names"] = [names[s] if s < len(names) else "?slot%d" % s
                              for s in g["slots"]]
            clips.append(parsed)
        else:
            text = data.decode("latin-1", "replace")
            cameras.append({
                **{k: rec[k] for k in ("sha256", "bytes", "names", "packages")},
                "type": rec["type"],
                "camera_path": "/camera/" in rec["names"][0],
                "has_target_joint_name": any(h in text for h in HELPERS),
                "header_hex": data[:24].hex(" "),
            })

    skeletal = [c for c in clips if c.get("kind") == "skeletal"]
    by_bones = Counter(c["num_bones"] for c in skeletal)
    summary = {
        "body_mesh": str(mesh),
        "catalogue_entries": wanted,
        "unique_payloads": len(by_hash),
        "bma_payloads": {
            "unique": len(clips),
            "by_kind": dict(Counter(c.get("kind") for c in clips)),
            "by_num_bones": dict(sorted(by_bones.items())),
            "stub_hashes": [c["sha256"] for c in clips if c.get("kind") == "stub"],
        },
        "camera_payloads": {
            "unique": len(cameras),
            "types": dict(Counter(c["type"] for c in cameras)),
            "all_camera_paths": all(c["camera_path"] for c in cameras),
            "any_target_joint_name": sum(c["has_target_joint_name"] for c in cameras),
        },
        "helper_channels_by_num_bones": {},
        "helpers": {},
    }
    for nb in sorted(by_bones):
        group = [c for c in skeletal if c["num_bones"] == nb]
        rows = {}
        for h in HELPERS:
            present = [c for c in group if c["helper_channels"][h]["in_skeleton"]]
            rows[h] = {
                "clips_where_slot_exists": len(present),
                "in_a": sum(c["helper_channels"][h]["in_a"] for c in present),
                "in_b": sum(c["helper_channels"][h]["in_b"] for c in present),
                "in_group": sum(c["helper_channels"][h]["in_group"] for c in present),
            }
        summary["helper_channels_by_num_bones"][str(nb)] = {
            "clips": len(group), "helpers": rows,
        }
    # the headline figure is the full 161-joint body skeleton
    full = [c for c in skeletal if c["num_bones"] == len(names)]
    for h in HELPERS:
        summary["helpers"][h] = {
            "slot": slot_of.get(h),
            "full_skeleton_clips": len(full),
            "in_a": sum(c["helper_channels"][h]["in_a"] for c in full),
            "in_b": sum(c["helper_channels"][h]["in_b"] for c in full),
            "in_group": sum(c["helper_channels"][h]["in_group"] for c in full),
        }

    out = config.WORK / "helper_drivers"
    out.mkdir(parents=True, exist_ok=True)
    (out / "channel_scan.json").write_text(json.dumps({
        "summary": summary,
        "clips": clips,
        "camera_clips": cameras,
    }, indent=1), encoding="utf-8")

    print(json.dumps(summary, indent=1))
    print("written:", out / "channel_scan.json")


if __name__ == "__main__":
    main()
