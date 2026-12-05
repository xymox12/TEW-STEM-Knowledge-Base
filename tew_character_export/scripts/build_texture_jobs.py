#!/usr/bin/env python3
"""build_texture_jobs.py -- classify the exported materials and prepare decode jobs.

The material set is exactly the materials of the meshes being exported (plus the
`AttachingItemList` items with `--attachments`), never an id-prefix match.
Classification comes from `material_resolver.py`, which reads the cached package
scan: virtual texture, `.bimage`, card, alias or missing.

Writes, under `<work>/textures/` (legacy) or `<work>/<id>/textures/`
(`--character`):

  * `vt_materials.json` -- in the format `vt_extract.py` reads
    (`{"materials": {name: {"vmtr": {atlas,x,y,w,h}}}}`), for virtual textures;
  * `bimage_jobs.json`  -- stand-alone `.bimage` payloads (and hair/eyelash
    normal/spec maps) to decode;
  * `material_table.json` -- the full decl/shader inventory with alpha mode,
    placeholder cause and storage class.

Usage:
    python build_texture_jobs.py --character np00xx
    python build_texture_jobs.py --character em8400 --attachments
    python build_texture_jobs.py --id pl0000 --id pl0010 --id pl0020 --exclude-material damage
"""
import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

config.add_map_scripts_to_path()
import character_table  # noqa: E402
import material_resolver  # noqa: E402
import pkgscan  # noqa: E402


def legacy_materials(ids, package):
    """Materials of the selected ids' mesh rows in one package (legacy mode)."""
    report = json.load(open(config.WORK / "mesh" / "report.json", encoding="utf-8"))
    rows = [r for r in report if r["package"] == package
            and r["id"].lower() in ids and "error" not in r]
    mats = {}
    for r in rows:
        for s in r["submeshes"]:
            mats.setdefault(s["material"].lower(), s["material"])
    return mats


def character_materials(cid, attachments, assembly=None, include_damage=False,
                        all_materials=False):
    table = character_table.load()
    entry = character_table.get(table, cid)
    scan = pkgscan.scan(verbose=False)
    mats = {}
    for m in entry["export_materials"]:
        if not include_damage and "damage" in m.lower():
            continue
        mats[m] = m
    if all_materials:
        for m in entry.get("materials") or []:
            if not include_damage and "damage" in m.lower():
                continue
            mats.setdefault(m.lower(), m)
        for row in entry.get("assemblies", []):
            for mesh in row.get("parts") or []:
                _owner, rec = character_table._find_mesh(table, mesh)
                if not rec:
                    continue
                for sub in rec["submeshes"]:
                    m = sub["material"]
                    if not include_damage and "damage" in m.lower():
                        continue
                    mats.setdefault(m.lower(), m)
    if assembly:
        for rid, rec in character_table.assembly_meshes(table, cid, assembly):
            for sub in rec["submeshes"]:
                if not include_damage and "damage" in sub["material"].lower():
                    continue
                mats.setdefault(sub["material"].lower(), sub["material"])
    if attachments:
        for att in entry["attachments"]:
            rec = scan["meshes"].get(att["mesh"])
            if not rec:
                continue
            for sub in rec["submeshes"]:
                mats.setdefault(sub["material"].lower(), sub["material"])
    return mats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=None)
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--id", action="append", default=[],
                    help="character ids (legacy mode; default pl0000 pl0010 pl0020)")
    ap.add_argument("--package", default="losing_grip_on_ourselves",
                    help="legacy package that ships the decls/bimages")
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--all-materials", action="store_true",
                    help="also include every own mesh's materials (variants/LODs)")
    ap.add_argument("--include-damage", action="store_true",
                    help="keep damage-shell materials (off by default, as in the export)")
    ap.add_argument("--out-dir", default=None,
                    help="textures folder (default <work>/textures or <work>/<id>/textures)")
    ap.add_argument("--exclude-material", action="append", default=[],
                    help="skip materials whose name contains this text (repeatable)")
    a = ap.parse_args(argv)

    scan = pkgscan.scan(verbose=False)
    resolver = material_resolver.MaterialResolver(
        scan, assume_cover_for_damage=a.include_damage)
    if a.character:
        cid = a.character.lower()
        mats = character_materials(cid, a.attachments, a.assembly, a.include_damage,
                                   getattr(a, "all_materials", False))
        outdir = config.WORK / cid / "textures"
    else:
        ids = [x.lower() for x in (a.id or ["pl0000", "pl0010", "pl0020"])]
        mats = legacy_materials(ids, a.package)
        outdir = config.WORK / (a.out_dir or "textures")
    if a.out_dir:
        outdir = config.WORK / a.out_dir if not os.path.isabs(a.out_dir) else a.out_dir
    if a.exclude_material:
        pats = [p.lower() for p in a.exclude_material]
        mats = {k: v for k, v in mats.items() if not any(p in k for p in pats)}
    if not mats:
        print("no materials for the selection")
        return 1

    jobs = {"materials": {}, "vt": {}, "bimage": [], "aliases": {},
            "cards": [], "extra_maps": [], "missing": []}
    print("%-36s %-12s %-8s %s" % ("material", "storage", "alpha", "notes"))
    for key, name in sorted(mats.items()):
        r = resolver.resolve(name)
        st = r["storage"]
        kind = st["kind"]
        entry = {
            "material": name,
            "storage": {"virtual_texture": "vt", "bimage": "bimage",
                        "card": "card", "alias": "alias"}.get(kind, "missing"),
            "decl": r["decl_params"] or None,
            "decl_resource": r["decl_resource"],
            "has_decl": r["has_decl"],
            "alphaMode": r["alphaMode"],
            "alphaCutoff": r["alphaCutoff"],
            "alpha_cause": r["alpha_cause"],
            "placeholder": r["placeholder"],
            "hair_maps": r["hair_maps"],
            "coverage": r.get("coverage"),
            "storage_detail": st,
        }
        storage_label = entry["storage"]
        if kind == "virtual_texture":
            jobs["vt"][name] = {"vmtr": {k: st[k] for k in
                                         ("atlas", "x", "y", "w", "h")}}
            storage_label = "VT %s" % st["atlas"].split("_vmtr")[0][:10]
        elif kind == "bimage":
            resource = st["resource"]
            pkg = scan.get("bimage_packages", {}).get(
                material_resolver.norm(name), a.package if not a.character else None)
            jobs["bimage"].append({"material": name, "resource": resource,
                                   "package": pkg})
        elif kind == "card":
            src = st.get("image")
            sr = st.get("image_storage") or {}
            entry["card_image"] = src
            if sr.get("kind") == "bimage":
                pkg = scan.get("bimage_packages", {}).get(
                    material_resolver.norm(src), a.package if not a.character else None)
                jobs["cards"].append({"material": name, "role": "transmap",
                                      "resource": sr["resource"], "package": pkg})
                storage_label = "card"
            else:
                storage_label = "card (missing image)"
        elif kind == "alias":
            target = st["target"]
            entry["alias"] = target
            jobs["aliases"][name] = target
            storage_label = "alias -> %s" % target.rsplit("/", 1)[-1]
        else:
            jobs["missing"].append(name)
            storage_label = "MISSING"
        # hair/eyelash normal + spec maps, from the decl or the sibling name
        for role, hm in (r.get("hair_maps") or {}).items():
            if hm.get("kind") != "bimage":
                continue
            sfx = "_n" if role == "normal" else "_s"
            mode = "normal" if role == "normal" else "spec"
            pkg = scan.get("bimage_packages", {}).get(hm["name"])
            jobs["extra_maps"].append({
                "material": name, "role": role, "resource": hm["resource"],
                "mode": mode, "suffix": sfx, "package": pkg,
                "source": hm.get("source"),
            })
        print("%-36s %-12s %-8s %s" %
              (r["short"][:36], storage_label.split()[0], r["alphaMode"],
               "placeholder: " + r["placeholder"]["cause"]
               if r["placeholder"].get("is_placeholder") else r["alpha_cause"]))
        jobs["materials"][name] = entry

    # An alias's target need not be one of this character's own materials:
    # pl0017's pl0000_teethtongue_c_ng points at pl0000_head_c_ng, but pl0017
    # wears the pl0020 head, so the target was never decoded and the alias
    # copy in decode_character_textures found nothing.  Queue the target's
    # maps for decoding only; it gets no material_table row or glb material.
    queued = {b["material"] for b in jobs["bimage"]}
    for alias, target in sorted(jobs["aliases"].items()):
        if target in jobs["vt"] or target in queued:
            continue
        tst = resolver.resolve(target)["storage"]
        tkind = tst["kind"]
        if tkind == "virtual_texture":
            jobs["vt"][target] = {"vmtr": {k: tst[k] for k in
                                           ("atlas", "x", "y", "w", "h")}}
        elif tkind == "bimage":
            pkg = scan.get("bimage_packages", {}).get(
                material_resolver.norm(target),
                a.package if not a.character else None)
            jobs["bimage"].append({"material": target,
                                   "resource": tst["resource"],
                                   "package": pkg})
            queued.add(target)
        else:
            print("WARNING: alias %s -> %s: target is %s, nothing to copy"
                  % (alias.rsplit("/", 1)[-1], target.rsplit("/", 1)[-1], tkind))
            continue
        print("alias target %s queued (%s) for %s"
              % (target.rsplit("/", 1)[-1], tkind, alias.rsplit("/", 1)[-1]))

    outdir.mkdir(parents=True, exist_ok=True)
    with open(outdir / "vt_materials.json", "w", encoding="utf-8") as fh:
        json.dump({"materials": jobs["vt"]}, fh, indent=1)
    with open(outdir / "bimage_jobs.json", "w", encoding="utf-8") as fh:
        json.dump({"bimage": jobs["bimage"] + jobs["cards"],
                   "aliases": jobs["aliases"],
                   "extra_maps": jobs["extra_maps"]}, fh, indent=1)
    with open(outdir / "material_table.json", "w", encoding="utf-8") as fh:
        json.dump(jobs["materials"], fh, indent=1)
    print("\nVT: %d, bimage: %d, cards: %d, aliases: %d, extra maps: %d, "
          "missing: %d" %
          (len(jobs["vt"]), len(jobs["bimage"]), len(jobs["cards"]),
           len(jobs["aliases"]), len(jobs["extra_maps"]),
           len(jobs["missing"])))
    print("wrote", outdir / "vt_materials.json", "/ bimage_jobs.json / material_table.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
