#!/usr/bin/env python3
"""Collect and hash-deduplicate the bounded binary corpus for hierarchy search.

Payloads are read from the existing character extract tree and from exact
player asset paths recorded in the CP1 archive inventory.  No package-wide
extraction is performed.
"""
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config


KINDS = {".md6mesh", ".md6", ".bmn", ".md6anim", ".bmd6anim", ".bma"}
TARGET_IDS = ("pl0000", "pl0010")
SHARED_REFERENCES = {
    "generated/nextgen/md6/cinematics/1103/anim/1103_000_pl0220_dlc_sebas.bmd6anim",
    "generated/nextgen/md6/cinematics/1106/anim/1106_006_pl0220_00.bmd6anim",
    "generated/decls/projectileimpacteffect/footsteps/player_floating.decl",
}


def _is_target(name, typ):
    n = name.lower().replace("\\", "/")
    if n in SHARED_REFERENCES:
        return True
    if typ == ".md6mesh":
        return any(x in n for x in TARGET_IDS)
    return any(x in n for x in TARGET_IDS)


def collect(out_path=None):
    work = config.WORK / "hierarchy_search"
    work.mkdir(parents=True, exist_ok=True)
    inv_path = work / "package_inventory.json"
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    archive_refs = defaultdict(list)
    for package, details in inv["packages"].items():
        for entry in details.get("entries", []):
            typ = entry.get("type")
            name = entry.get("name", "")
            if typ in KINDS and _is_target(name, typ):
                archive_refs[(package, entry["index"])] .append({
                    "package": package, "entry_index": entry["index"],
                    "resource": name, "type": typ,
                    "uncompressed_bytes": entry.get("uncompressed_bytes", 0),
                })

    # Read local candidates first; identical bytes in packages accumulate provenance.
    by_hash = {}
    file_count = 0
    total_bytes = 0
    extract_root = config.EXTRACT
    for path in sorted(extract_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in KINDS:
            continue
        data = path.read_bytes()
        file_count += 1
        total_bytes += len(data)
        digest = hashlib.sha256(data).hexdigest()
        rec = by_hash.setdefault(digest, {"sha256": digest, "size": len(data),
                                          "provenance": [], "_data": data})
        rec["provenance"].append({"source": "extract", "path": str(path.relative_to(extract_root)).replace("\\", "/"),
                                  "type": path.suffix.lower()})

    # Package reader imports from the sibling map pipeline (through config).
    config.add_map_scripts_to_path()
    import tango_extract

    packages_read = 0
    package_entries_read = 0
    package_bytes = 0
    timings = []
    for package in sorted(inv["packages"]):
        archive_path = config.BASE / (package + ".tangoresource")
        if not archive_path.is_file():
            continue
        started = time.perf_counter()
        pkg = tango_extract.Package(str(archive_path))
        packages_read += 1
        wanted = [(idx, refs) for (pkgname, idx), refs in archive_refs.items() if pkgname == package]
        already = {idx for idx, _ in wanted}
        for idx, entry in enumerate(pkg.entries):
            resource = pkg.name_of(entry[0]).lower().replace("\\", "/")
            resource_type = Path(resource).suffix.lower()
            if (resource in SHARED_REFERENCES or
                    (resource_type in KINDS and any(x in resource for x in TARGET_IDS))) and idx not in already:
                wanted.append((idx, [{"package": package, "entry_index": idx,
                                      "resource": resource, "type": resource_type,
                                      "uncompressed_bytes": entry[3],
                                      "reference_kind": "decl-linked shared reference" if resource in SHARED_REFERENCES else "all-package filename match"}]))
        for idx, refs in wanted:
            data = pkg.payload(idx)
            package_entries_read += 1
            package_bytes += len(data)
            digest = hashlib.sha256(data).hexdigest()
            rec = by_hash.setdefault(digest, {"sha256": digest, "size": len(data),
                                              "provenance": [], "_data": data})
            for ref in refs:
                rec["provenance"].append({"source": "package", **ref})
        timings.append({"package": package, "selected_entries": len(wanted),
                        "archive_read_seconds": round(time.perf_counter() - started, 3)})

    records = []
    payload_dir = work / "candidate_payloads"
    payload_dir.mkdir(parents=True, exist_ok=True)
    for rec in by_hash.values():
        data = rec.pop("_data")
        rec["provenance"].sort(key=lambda x: (x["source"], x.get("package", ""), x.get("path", ""), x.get("resource", "")))
        rec["types"] = sorted({p.get("type", "") for p in rec["provenance"]})
        payload_path = payload_dir / (rec["sha256"] + ".bin")
        if not payload_path.is_file():
            payload_path.write_bytes(data)
        rec["payload_file"] = payload_path.name
        records.append(rec)
    result = {
        "scope": "bounded player binary candidate corpus; payloads deduplicated by SHA-256",
        "unique_payloads": len(records), "extracted_files_read": file_count,
        "extracted_bytes_read": total_bytes, "package_files_read": packages_read,
        "package_entries_read": package_entries_read, "package_bytes_read": package_bytes,
        "package_timings": timings, "payloads": records,
    }
    out = Path(out_path) if out_path else work / "binary_candidates.json"
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "payloads"}, indent=2))
    return result


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out")
    args = ap.parse_args()
    collect(args.out)
