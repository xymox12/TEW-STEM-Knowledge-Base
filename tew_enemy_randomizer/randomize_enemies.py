#!/usr/bin/env python3
"""Offline enemy-placement randomiser for The Evil Within (Epic build only).

PROTOTYPE.  Back up the live chapter package before installing anything; the
installer's backup is a convenience, not a substitute.  Close the game before
installing or restoring.

The map's enemy records live in the chapter .entitysource payload.  This tool
reads that payload, selects enemy records, permutes their placement transforms
(origin + axis) between authored records, and validates the result by decoding
the mutated payload again.  It never writes the game package; `dry-run` only
writes a JSON report.

Why transform permutation: each record stays a complete enemy (class,
entityDef, model/sound/weapon block, layers).  Moving the whole record to
another authored enemy position changes which type stands at that position
without needing the undecoded schema block.

Usage:
    python randomize_enemies.py catalog  --pkg <chapter>.tangoresource
    python randomize_enemies.py dry-run  --pkg <chapter>.tangoresource --seed 1
    python randomize_enemies.py dry-run  --pkg <chapter>.tangoresource --seed 1 --cross-layer

Defaults: pool = idNpcEnemy records; excludes scripted play-dead/trap records
and turret variants; permutes within each identical layer set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_map_scripts(start):
    """Find tew_map_export/scripts from this tool's folder or a parent."""
    cur = os.path.abspath(start)
    for _ in range(6):
        candidate = os.path.join(cur, "tew_map_export", "scripts")
        if os.path.isdir(candidate):
            return candidate
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    raise RuntimeError("could not find tew_map_export/scripts above %s" % start)


MAP_SCRIPTS = _find_map_scripts(HERE)
sys.path.insert(0, MAP_SCRIPTS)

import randomizer_config as config  # noqa: E402
import pkg_entities  # noqa: E402
import tango_extract  # noqa: E402

HASH_END = b"\xd7\xbd\xc4\x7d"
SCALE = 128.0


def find_entity_payload(package):
    """Return (entry_index, payload) for the chapter entity table.

    The entry is found by content (version 5 header + idWorldspawn), not by
    its package name: the package index labels it wrongly.  This is the one
    lookup used by the randomiser, the catalog and the package builder.
    """
    try:
        return pkg_entities.find_entity_entry(package)
    except ValueError as exc:
        raise RuntimeError("no .entitysource payload found in package") from exc


def header_info(buf: bytes, class_off: int) -> dict:
    """Parse the class header and optional second transform of one record."""
    clen = struct.unpack_from("<I", buf, class_off)[0]
    base = class_off + 4 + clen          # first byte after the class string
    origin = struct.unpack_from(">3f", buf, base)
    axis = struct.unpack_from(">9f", buf, base + 12)
    nlen = struct.unpack_from("<I", buf, base + 48)[0]
    name = buf[base + 52:base + 52 + nlen].decode("latin-1")
    header_end = base + 53 + nlen

    p = header_end
    klen = struct.unpack_from("<I", buf, p)[0]
    key = buf[p + 4:p + 4 + klen]
    p += 4 + klen
    if key != b"entityDef":
        raise ValueError("record at 0x%x has no entityDef pair" % class_off)
    vlen = struct.unpack_from("<I", buf, p)[0]
    entity_def = buf[p + 4:p + 4 + vlen].decode("latin-1")
    p += 4 + vlen

    tag = struct.unpack_from(">I", buf, p)[0]
    p += 4
    second = None
    if tag == 2:
        second = {
            "origin_off": p,
            "axis_off": p + 12,
            "origin": struct.unpack_from(">3f", buf, p),
            "axis": struct.unpack_from(">9f", buf, p + 12),
            "end_ok": buf[p + 48:p + 52] == HASH_END,
        }
    return {
        "base": base,
        "origin": origin,
        "axis": axis,
        "name": name,
        "entity_def": entity_def,
        "second": second,
        "tag": tag,
    }


def load_chapter(pkg_path: str):
    package = tango_extract.Package(pkg_path)
    entry_index, payload = find_entity_payload(package)
    rows, stats = pkg_entities.decode_payload(payload)
    infos = {}
    for row in rows:
        try:
            infos[row["offset"]] = header_info(payload, row["offset"])
        except Exception as exc:
            infos[row["offset"]] = {"error": str(exc)}
    return package, entry_index, payload, rows, stats, infos


def resolve_pkg(args):
    """Use --pkg if given, otherwise derive it from --chapter + randomizer_config.GAME_ROOT."""
    if args.pkg:
        return args.pkg
    if args.chapter:
        if not config.GAME_ROOT:
            raise SystemExit(
                "no game root: set GAME_ROOT in %s, set TEW_GAME_ROOT, "
                "or pass --pkg." % os.path.join(HERE, "randomizer_config.py"))
        return os.path.join(config.GAME_ROOT, "base",
                            args.chapter + ".tangoresource")
    raise SystemExit("pass --pkg, or --chapter with randomizer_config.GAME_ROOT set.")


def is_enemy_row(row) -> bool:
    return row["class"].startswith("idNpcEnemy") or row["class"].startswith("idEnemy")


def is_scripted(row, info) -> bool:
    name = row["name"].lower()
    layers = " ".join(row.get("layers") or []).lower()
    entity_def = (info.get("entity_def") or row.get("entity_def") or "").lower()
    if "fall_corps_trap" in name:
        return True
    if "play_dead" in layers:
        return True
    if "turret" in entity_def:
        return True
    return False


def candidate_rows(rows, infos, include_scripted=False):
    out = []
    for row in rows:
        if row["class"] != "idNpcEnemy":
            continue
        info = infos.get(row["offset"], {})
        if "error" in info:
            continue
        if not include_scripted and is_scripted(row, info):
            continue
        out.append((row, info))
    return out


def derangement(items, rng):
    """A permutation with no fixed point, when one exists."""
    n = len(items)
    if n < 2:
        return list(items)
    for _ in range(200):
        perm = list(items)
        rng.shuffle(perm)
        if all(perm[i] is not items[i] for i in range(n)):
            return perm
    # Fallback: rotate by one (always a derangement for n > 1).
    return items[1:] + items[:1]


def fmt_vec(v):
    return "(%.3f %.3f %.3f)" % tuple(v)


def cmd_catalog(args):
    pkg = resolve_pkg(args)
    package, entry_index, payload, rows, stats, infos = load_chapter(pkg)
    print("pkg       : %s" % pkg)
    print("entry     : %d %s" % (entry_index, package.name_of(package.entries[entry_index][0])))
    print("payload   : %d bytes, %d records, undecoded %d" %
          (len(payload), stats["records"], len(stats["undecoded"])))
    print("enemies   : %d" % sum(1 for r in rows if is_enemy_row(r)))
    print()
    for row, info in candidate_rows(rows, infos, include_scripted=True):
        second = info.get("second")
        print("%-58s %-42s %-50s %s%s" % (
            row["name"], info.get("entity_def", "?"),
            ",".join(row.get("layers") or []),
            fmt_vec(info["origin"]),
            "  [2nd]" if second else ""))
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        out = []
        for row, info in candidate_rows(rows, infos, include_scripted=True):
            out.append({
                "name": row["name"],
                "class": row["class"],
                "entity_def": info.get("entity_def"),
                "layers": row.get("layers") or [],
                "origin_render": info.get("origin"),
                "origin_local": row.get("origin_local"),
                "axis": info.get("axis"),
                "second_transform": bool(info.get("second")),
                "offset": row["offset"],
            })
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
        print("\nwrote %s" % args.json)
    return 0


def cmd_dry_run(args):
    pkg = resolve_pkg(args)
    package, entry_index, payload, rows, stats, infos = load_chapter(pkg)
    candidates = candidate_rows(rows, infos, include_scripted=False)
    if not candidates:
        print("no candidate idNpcEnemy records", file=sys.stderr)
        return 1

    groups = {}
    for row, info in candidates:
        key = tuple(sorted(row.get("layers") or [])) if not args.cross_layer else ("__all__",)
        groups.setdefault(key, []).append((row, info))

    rng = random.Random(args.seed)
    moves = []
    spots = []
    out = bytearray(payload)
    for key in sorted(groups, key=lambda k: "|".join(k)):
        group = groups[key]
        transforms = [((info["origin"]), (info["axis"])) for _, info in group]
        perm = derangement(transforms, rng)
        for (row, info), (new_origin, new_axis) in zip(group, perm):
            old_origin, old_axis = info["origin"], info["axis"]
            # First (placement) transform.
            struct.pack_into(">3f", out, info["base"], *new_origin)
            struct.pack_into(">9f", out, info["base"] + 12, *new_axis)
            second = info.get("second")
            second_note = None
            second_expected = None
            if second:
                # Keep the authored spawn-pose offset relative to the first
                # transform; the second axis follows the new first axis.
                delta = tuple(second["origin"][i] - old_origin[i] for i in range(3))
                new_second = tuple(new_origin[i] + delta[i] for i in range(3))
                struct.pack_into(">3f", out, second["origin_off"], *new_second)
                struct.pack_into(">9f", out, second["axis_off"], *new_axis)
                second_note = {"old": list(second["origin"]), "new": list(new_second)}
                second_expected = {"origin": list(new_second), "axis": list(new_axis)}
            moves.append({
                "name": row["name"],
                "class": row["class"],
                "entity_def": info["entity_def"],
                "layers": row.get("layers") or [],
                "old_origin": list(old_origin),
                "new_origin": list(new_origin),
                "old_axis": list(old_axis),
                "new_axis": list(new_axis),
                "second_transform": second_note,
                "second_expected": second_expected,
                "offset": row["offset"],
            })
            spot_idx = transforms.index((new_origin, new_axis))
            spot_row, spot_info = group[spot_idx]
            spots.append({
                "spot_record": spot_row["name"],
                "spot_origin": list(new_origin),
                "occupant": row["name"],
                "occupant_entity_def": info["entity_def"],
                "layers": row.get("layers") or [],
            })

    # Validate: decode the mutated payload and check every moved record.
    new_rows, new_stats = pkg_entities.decode_payload(bytes(out))
    errors = []
    if new_stats["records"] != stats["records"]:
        errors.append("record count changed: %d -> %d" %
                      (stats["records"], new_stats["records"]))
    if new_stats["undecoded"]:
        errors.append("undecoded records: %d" % len(new_stats["undecoded"]))
    by_offset = {r["offset"]: r for r in new_rows}
    for m in moves:
        r = by_offset.get(m["offset"])
        if not r:
            errors.append("record missing after patch: %s" % m["name"])
            continue
        want = m["new_origin"]
        got = r["origin_render"]
        if max(abs(want[i] - got[i]) for i in range(3)) > 1e-3:
            errors.append("origin mismatch %s: %s -> %s" %
                          (m["name"], want, got))
        if m["second_expected"]:
            try:
                h2 = header_info(bytes(out), m["offset"])
            except Exception as exc:
                errors.append("second transform parse failed %s: %s" % (m["name"], exc))
                continue
            second = h2.get("second")
            if not second:
                errors.append("second transform missing after patch: %s" % m["name"])
                continue
            want2 = m["second_expected"]["origin"]
            if max(abs(want2[i] - second["origin"][i]) for i in range(3)) > 1e-3:
                errors.append("second origin mismatch %s" % m["name"])
            wanta = m["second_expected"]["axis"]
            if max(abs(wanta[i] - second["axis"][i]) for i in range(9)) > 1e-3:
                errors.append("second axis mismatch %s" % m["name"])

    before = hashlib.sha256(payload).hexdigest()
    after = hashlib.sha256(bytes(out)).hexdigest()
    changed = sum(1 for m in moves if tuple(m["old_origin"]) != tuple(m["new_origin"]))
    print("pkg       : %s" % os.path.basename(pkg))
    print("seed      : %d  (%s)" % (args.seed, "cross-layer" if args.cross_layer else "same-layer"))
    print("candidates: %d in %d layer group(s); moved %d" %
          (len(candidates), len(groups), changed))
    print("payload   : sha256 %s -> %s" % (before[:16], after[:16]))
    print("validate  : %s" % ("OK" if not errors else "; ".join(errors)))
    print()
    for m in moves:
        print("%-52s %-42s %s -> %s" % (
            m["name"], m["entity_def"],
            fmt_vec(m["old_origin"]), fmt_vec(m["new_origin"])))

    payload_path = ""
    if args.write_payload:
        payload_path = os.path.abspath(args.write_payload)
        os.makedirs(os.path.dirname(payload_path), exist_ok=True)
        with open(payload_path, "wb") as f:
            f.write(out)
        print("\nwrote payload %s" % payload_path)

    report = {
        "chapter": os.path.basename(pkg).replace(".tangoresource", ""),
        "package": os.path.abspath(pkg),
        "seed": args.seed,
        "cross_layer": args.cross_layer,
        "payload_bytes": len(payload),
        "payload_sha256_before": before,
        "payload_sha256_after": after,
        "payload_file": payload_path,
        "validation": {"ok": not errors, "errors": errors},
        "moves": moves,
        "spots": spots,
    }
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print("\nwrote %s" % args.json)
    return 0 if not errors else 2


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, func in (("catalog", cmd_catalog), ("dry-run", cmd_dry_run)):
        p = sub.add_parser(name)
        p.add_argument("--pkg", default="",
                       help="chapter .tangoresource (or use --chapter)")
        p.add_argument("--chapter", default="",
                       help="chapter name, resolved under randomizer_config.GAME_ROOT/base/")
        p.add_argument("--json", default="", help="write a JSON report here")
        if name == "dry-run":
            p.add_argument("--seed", type=int, default=1)
            p.add_argument("--cross-layer", action="store_true",
                           help="allow moves between different layer sets")
            p.add_argument("--write-payload", default="",
                           help="write the mutated .entitysource payload here")
        p.set_defaults(func=func)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
