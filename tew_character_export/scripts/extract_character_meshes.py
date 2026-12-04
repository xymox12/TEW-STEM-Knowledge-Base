#!/usr/bin/env python3
"""extract_character_meshes.py -- copy character meshes out of the retail packages.

Scans `.tangoresource` packages for the compiled character meshes and writes
them to the work folder.  Two shipped spellings exist and both are accepted:

  * `generated/nextgen/characters/<family>/<id>/model/*.bmd6model` (retail cook;
    this is what the fixed string-pool reader exposes after README bug #20);
  * `characters/<family>/<id>/model/*.md6mesh` (older layout / work caches).

The payload is the same `\\x1a6MM` mesh either way.  Files are written under the
work folder in the stable `characters/<family>/<id>/model/<name>.md6mesh` layout
so every downstream script and every hand-written path keeps working.  Nothing
next to the game is modified.

With `--character <id>` the character table (`character_table.py`) selects the
meshes: the id's own meshes, the models composed into its default export
(Sebastian's head prop), every assembly part, and any `AttachingItemList` item.
They are written under `<work>/<id>/extract/`.

Usage:
    python extract_character_meshes.py --character np00xx
    python extract_character_meshes.py --character pl0000
    python extract_character_meshes.py                     # every package
    python extract_character_meshes.py --packages common,losing_grip_on_ourselves
    python extract_character_meshes.py --family pl --dry-run

The manifest printed at the end (and optionally written with --manifest) lists,
per mesh: package, resource name, byte size and a content hash, so duplicate
copies shipped in several chapters can be recognised.
"""
import argparse
import hashlib
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import tango_extract  # noqa: E402
import pkgscan  # noqa: E402
import character_table  # noqa: E402


def packages(all_packages):
    if all_packages:
        return sorted(p[:-len(".tangoresource")] for p in os.listdir(config.BASE)
                      if p.lower().endswith(".tangoresource"))
    return None


def is_character_mesh(name):
    low = name.lower()
    if "/model/" not in low:
        return False
    if not low.endswith((".md6mesh", ".bmd6model")):
        return False
    return "/characters/" in "/" + low or low.startswith("characters/")


def work_relpath(name):
    """Package resource name -> stable work-folder path ending in .md6mesh.

    `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`
    becomes `characters/pl/pl0000/model/pl0000_ng.md6mesh`, which is the layout
    the rest of the pipeline (and its hard-coded fixture paths) expects.
    """
    rel = name.replace("\\", "/")
    low = rel.lower()
    cut = low.find("characters/")
    if cut > 0:
        rel = rel[cut:]
    if rel.lower().endswith(".bmd6model"):
        rel = rel[:-len(".bmd6model")] + ".md6mesh"
    return rel


def character_rows(table_doc, scan_doc, cid, all_meshes=True):
    """Mesh records the character export can use (own, composed, parts, items)."""
    entry = character_table.get(table_doc, cid)

    def norm_rec(rec, owner=None):
        r = dict(rec)
        r.setdefault("prefix", (owner or {}).get("prefix"))
        r.setdefault("id", (owner or {}).get("id"))
        if "package" not in r and "primary" in r:
            r["package"] = r["primary"]
        return r

    rows = {k: norm_rec(v, entry) for k, v in entry["meshes"].items()}
    for src in entry["default_sources"] + entry["material_sources"]:
        other = table_doc["characters"][src["id"]]
        rows.update({k: norm_rec(v, other) for k, v in other["meshes"].items()})
    if all_meshes:
        for a in entry["assemblies"]:
            for mesh in a.get("parts") or []:
                owner, rec = character_table._find_mesh(table_doc, mesh)
                if rec:
                    rows[mesh] = norm_rec(rec, owner)
        for att in entry["attachments"]:
            rec = scan_doc["meshes"].get(att["mesh"])
            if rec:
                rows[rec["mesh"]] = norm_rec(rec)
    return [dict(r) for r in rows.values()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None,
                    help="character id; writes under <work>/<id>/extract")
    ap.add_argument("--packages", default=None,
                    help="comma separated package names (default: all packages)")
    ap.add_argument("--family", default=None,
                    help="only IDs starting with this prefix, e.g. pl")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--manifest", default="mesh/manifest.json")
    a = ap.parse_args(argv)

    if a.character:
        table = character_table.load()
        scan_doc = pkgscan.scan(verbose=False)
        rows = character_rows(table, scan_doc, a.character)
        root = config.WORK / a.character.lower() / "extract"
        if a.dry_run:
            for r in rows:
                print("%-8s %-28s %8d  %s" %
                      (r["id"], r["mesh"], r["bytes"], r["package"]))
            return 0
        pkgscan.extract_meshes(rows, root, scan_doc)
        if a.manifest:
            mpath = config.WORK / a.character.lower() / a.manifest
            mpath.parent.mkdir(parents=True, exist_ok=True)
            with open(mpath, "w", encoding="utf-8") as fh:
                json.dump([{
                    "package": r["package"], "resource": pkgscan.mesh_resource(r),
                    "bytes": r["bytes"], "sha1": r["sha1"],
                } for r in rows], fh, indent=1)
            print("wrote", mpath)
        print("%s: %d meshes under %s" % (a.character, len(rows), root))
        return 0

    if a.packages:
        pkgs = [p.strip() for p in a.packages.split(",") if p.strip()]
    else:
        pkgs = packages(True)

    out_root = config.EXTRACT
    rows = []
    for p in pkgs:
        path = config.BASE / (p + ".tangoresource")
        if not path.is_file():
            print("missing:", path, file=sys.stderr)
            continue
        pkg = tango_extract.Package(str(path))
        hits = 0
        for i, entry in enumerate(pkg.entries):
            nm = pkg.name_of(entry[0])
            if not is_character_mesh(nm):
                continue
            if a.family and ("/%s/" % a.family) not in nm.lower():
                continue
            blob = pkg.payload(i)
            hits += 1
            rows.append({
                "package": p,
                "resource": nm,
                "bytes": len(blob),
                "sha1": hashlib.sha1(blob).hexdigest()[:16],
            })
            if not a.dry_run:
                dst = out_root / p / work_relpath(nm).replace("/", os.sep)
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    with open(dst, "wb") as fh:
                        fh.write(blob)
        print("%-32s %4d character meshes" % (p, hits))
        del pkg

    # per-ID summary, deduplicated by content hash
    by_id = {}
    for r in rows:
        rel = work_relpath(r["resource"])
        cid = rel.split("/")[2].lower()
        key = (cid, r["sha1"])
        by_id.setdefault(cid, {}).setdefault(r["sha1"], set()).add(
            rel.split("/")[-1])
    print("\n%-8s %5s  %s" % ("id", "files", "file names (unique content)"))
    for cid in sorted(by_id):
        files = sorted({n for names in by_id[cid].values() for n in names})
        print("%-8s %5d  %s" % (cid, len(files), ", ".join(files)))

    if a.manifest and not a.dry_run:
        mpath = config.WORK / a.manifest
        mpath.parent.mkdir(parents=True, exist_ok=True)
        with open(mpath, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
        print("\nwrote", mpath)
    print("total mesh resources: %d, unique (id, content): %d" %
          (len(rows), sum(len(v) for v in by_id.values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
