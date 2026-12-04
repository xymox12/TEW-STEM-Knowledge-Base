#!/usr/bin/env python3
"""pkgscan.py -- one cached scan of the retail packages for character data.

Every later step (character table, materials, texture jobs, mesh extraction,
renders) needs the same facts about the shipped character resources.  Reading
14 packages of ~400 MB each costs about a minute, so this module reads them
once and keeps a content-keyed cache under the work folder:

    <work>/_inventory/pkgscan.cache.json

The cache key is the map pipeline's package content key
(`tango_extract.package_signature`: size + header + directory/entry table, no
path or mtime) for every `base/*.tangoresource`, plus the `.vmtr` atlases.  A
per-package signature cache (`pkgsignatures.cache.json`) is keyed by size and
mtime, so a re-run on an unchanged install only stats the files (a few
milliseconds) and a copied install recomputes the signatures on its first run.

What the scan records:

  * `meshes`: every `generated/nextgen/characters/<prefix>/<id>/model/<name>`
    payload in the 14 main-game packages -- byte size, sha1, joint count and
    submesh names/materials/vertex counts, parsed with the map pipeline's
    `md6mesh_parse`.  One payload per mesh name (the name pool fix established
    that names are unique across chapters).
  * `presence`: which packages (main game, DLC, modelviewer, title) ship a
    character folder.
  * `decls`: every material decl in the main-game packages, already parsed
    with `build_materials.parse_decl` (so callers never re-read a package).
  * `bimages`: every stand-alone `.bimage` resource name.
  * `vmtr`: material -> atlas rect over every `virtualtextures/*.vmtr`.

Nothing is extracted or written next to the game.  The scan only reads.
"""
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import tango_extract  # noqa: E402
import build_materials  # noqa: E402
import md6mesh_parse  # noqa: E402
import pkg_entities  # noqa: E402
import helper_rules  # noqa: E402

SCAN_VERSION = 6

# The 14 shipped main-game chapter packages, in chapter order.  These are the
# packages whose payloads are read (meshes, decls) and whose chapter number the
# report uses.
MAIN_PACKAGES = [
    "an_emergency_call", "remnants", "claws_of_the_horde", "inner_recesses",
    "losing_grip_on_ourselves", "the_keeper", "a_planted_seed_will_grow",
    "the_cruelest_intentions", "the_craftsmans_tools", "reunion", "the_ride",
    "casualties", "ulterior_motives", "an_evil_within",
]
CHAPTER_NUMBER = {
    "an_emergency_call": "1", "remnants": "2", "claws_of_the_horde": "3",
    "inner_recesses": "4-5", "losing_grip_on_ourselves": "6",
    "the_keeper": "7", "a_planted_seed_will_grow": "8",
    "the_cruelest_intentions": "9", "the_craftsmans_tools": "10",
    "reunion": "11", "the_ride": "12", "casualties": "13",
    "ulterior_motives": "14", "an_evil_within": "15",
}
EXTRA_PACKAGES = [
    "common", "dlc1_chapter1", "dlc1_chapter2", "dlc2_chapter3",
    "dlc2_chapter4", "dlc_box_stage_0_main", "modelviewer",
    "modelviewer_dlc1", "modelviewer_dlc2", "title", "title_dlc1",
    "title_dlc2", "title_dlc3",
]
CHARACTER_PREFIXES = ("pl", "em", "np", "am", "zz", "zb")

MESH_RX = re.compile(
    r"generated/nextgen/characters/(\w+)/([^/]+)/model/([^/]+)\.(?:bmd6model|md6mesh)$",
    re.I)
DECL_PREFIX = "generated/decls/material/"
MD6DEF_PREFIX = "generated/decls/md6def/"
ENTITYDEF_PREFIX = "generated/decls/entitydef/"
BIMAGE_PREFIX = "generated/textures/"

SIG_CACHE = "_inventory/pkgsignatures.cache.json"
SCAN_CACHE = "_inventory/pkgscan.cache.json"
VMTR_DIR = None            # set from config at call time (tests may override)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sig_cache_path():
    return config.WORK / SIG_CACHE


def load_signature_cache():
    p = _sig_cache_path()
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_signature_cache(cache):
    p = _sig_cache_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cache, indent=1), encoding="utf-8")


def package_sig(pkg_name, sig_cache=None):
    """Content key for one package, reusing a size+mtime keyed signature cache."""
    path = config.BASE / (pkg_name + ".tangoresource")
    if not path.is_file():
        return None
    st = path.stat()
    cache = sig_cache if sig_cache is not None else load_signature_cache()
    old = cache.get(pkg_name)
    if old and old.get("size") == st.st_size and old.get("mtime_ns") == st.st_mtime_ns:
        return old["sig"]
    sig = tango_extract.package_signature(str(path))
    sig.pop("path", None)                      # paths are not part of the key
    cache[pkg_name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sig": sig}
    return sig


def vmtr_index():
    """material name -> [ {atlas,x,y,w,h}, ... ] over every shipped atlas."""
    global VMTR_DIR
    root = VMTR_DIR or config.VT_DIR
    out = {}
    for name in sorted(os.listdir(root)):
        if not name.lower().endswith(".vmtr"):
            continue
        atlas = name[:-len("_vmtr.vmtr")] if name.lower().endswith("_vmtr.vmtr") else name[:-5]
        probs = []
        for mat, rect in build_materials.load_vmtr(
                atlas, os.path.join(root, name), probs).items():
            out.setdefault(mat, []).append({"atlas": atlas, **rect})
    return out


def vmtr_sig():
    root = VMTR_DIR or config.VT_DIR
    rows = []
    for name in sorted(os.listdir(root)):
        if name.lower().endswith(".vmtr"):
            p = os.path.join(root, name)
            st = os.stat(p)
            rows.append([name, st.st_size, _sha256_file(p)])
    return rows


def content_key(sig_cache=None):
    """Content key for the whole scan (packages + atlases + schema version)."""
    cache = sig_cache if sig_cache is not None else load_signature_cache()
    pkgs = {}
    for p in MAIN_PACKAGES + EXTRA_PACKAGES:
        sig = package_sig(p, cache)
        pkgs[p] = sig
    h = hashlib.sha256()
    h.update(json.dumps({"version": SCAN_VERSION, "packages": pkgs,
                         "vmtr": vmtr_sig()}, sort_keys=True).encode())
    return {"version": SCAN_VERSION, "hash": h.hexdigest(),
            "packages": pkgs,
            "extra_packages": sorted(
                p[:-len(".tangoresource")] for p in os.listdir(config.BASE)
                if p.lower().endswith(".tangoresource")
                and p[:-len(".tangoresource")] not in MAIN_PACKAGES + EXTRA_PACKAGES)}


def _mesh_flags(mesh_name):
    """(lod, damage) from a mesh base name.

    `_ng` is the full-detail variant marker, not an LOD.  After removing it,
    LOD suffixes are `_l`, `_m`, `_l1`..`_l3`, `_lod`; damage shells are named
    `_d`, `_btm` (optionally followed by `_ng`, e.g. `_btm_ng`).
    """
    toks = mesh_name.lower().split("_")
    if toks and toks[-1] == "ng":
        toks = toks[:-1]
    lod = toks[-1] if toks and toks[-1] in ("l", "m", "l1", "l2", "l3", "lod") else None
    rest = toks[:-1] if lod else toks
    damage = bool(rest) and rest[-1] in ("d", "btm")
    return lod, damage


def _parse_mesh(blob, tmpdir):
    fd, tmp = tempfile.mkstemp(suffix=".md6mesh", dir=tmpdir)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob)
        h, subs = md6mesh_parse.parse(tmp)
        return {
            "joints": len(h["joint_names"]),
            "joint_names": list(h["joint_names"]),
            "submeshes": [{
                "name": s.name,
                "material": s.material,
                "verts": len(s.verts),
                "tris": len(s.indices) // 3,
            } for s in subs],
        }
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _parse_entitydef(text):
    """The render-model facts an entityDef contributes (inheritance is later)."""
    import re as _re
    rm = text.find("renderModelInfo")
    seg = text[rm:rm + 2000] if rm >= 0 else ""

    def g(rx, s=text):
        m = _re.search(rx, s)
        return m.group(1) if m else None
    return {
        "inherit": g(r'inherit\s*=\s*"([^"]+)"'),
        "class": g(r'class\s*=\s*"([^"]+)"'),
        "model": g(r'\bmodel\s*=\s*"([^"]+)"', seg),
        "lod": _re.findall(r'lodmodel\[\d+\]\s*=\s*"([^"]+)"', seg),
        # every .md6 named by an item[] entry; the AttachingItemList uses this
        # shape and so do a few unrelated lists, so callers verify the result
        "attach": _re.findall(r'item\[\d+\]\s*=\s*"([^"]+\.md6)"', text),
    }


def _parse_md6def(text):
    """mesh/inherit plus the parsed `expressions` helper table."""
    import re as _re

    def g(rx):
        m = _re.search(rx, text)
        return m.group(1) if m else None
    rules = []
    try:
        rules = [r.as_dict() for r in helper_rules.parse_expressions_text(text)]
    except Exception:
        rules = []
    return {
        "mesh": g(r'\bmesh\s+"([^"]+)"'),
        "inherit": g(r'\binherit\s+"([^"]+)"'),
        "morpheme": g(r'\bmorphemeAsset\s+"([^"]+)"'),
        "expressions": rules,
    }


def _scan_package(pkg_name, want_payloads, meshes, decls, bimages, presence,
                  tmpdir, md6defs=None, entitydefs=None, records=None,
                  bimage_pkgs=None):
    path = config.BASE / (pkg_name + ".tangoresource")
    pkg = tango_extract.Package(str(path))
    try:
        for i, entry in enumerate(pkg.entries):
            name = pkg.name_of(entry[0]) or ""
            low = name.lower()
            m = MESH_RX.match(low)
            if m:
                cid = m.group(2)
                presence.setdefault(cid, set()).add(pkg_name)
                if not want_payloads:
                    continue
                mesh_name = m.group(3)
                rec = meshes.get(mesh_name)
                if rec is None:
                    blob = pkg.payload(i)
                    rec = {
                        "mesh": mesh_name,
                        "prefix": m.group(1),
                        "id": cid,
                        "bytes": len(blob),
                        "sha1": hashlib.sha1(blob).hexdigest(),
                        "packages": [],
                        "primary": pkg_name,
                    }
                    rec.update(_parse_mesh(blob, tmpdir))
                    meshes[mesh_name] = rec
                if pkg_name not in rec["packages"]:
                    rec["packages"].append(pkg_name)
                continue
            if want_payloads and low.startswith(DECL_PREFIX) and low.endswith(".decl"):
                mat = low[len(DECL_PREFIX):-len(".decl")]
                if mat in decls:
                    continue
                text = pkg.payload(i).decode("utf-8", "replace").replace("\r", "")
                stats = {"problems": [], "repeated": 0}
                try:
                    params = build_materials.parse_decl(text, stats)
                except Exception as exc:      # keep the scan going
                    params = {"_parse_error": "%s: %s" % (type(exc).__name__, exc)}
                decls[mat] = {"material": mat, "package": pkg_name,
                              "resource": name, "params": params,
                              "problems": stats["problems"],
                              "repeated": stats["repeated"]}
                continue
            if want_payloads and low.startswith(MD6DEF_PREFIX) and low.endswith(".decl"):
                key = low[len(MD6DEF_PREFIX):-len(".decl")]
                if md6defs is not None and key not in md6defs:
                    text = pkg.payload(i).decode("utf-8", "replace").replace("\r", "")
                    md6defs[key] = {"key": key, "package": pkg_name,
                                    **_parse_md6def(text)}
                continue
            if want_payloads and low.startswith(ENTITYDEF_PREFIX) and low.endswith(".decl"):
                key = low[len(ENTITYDEF_PREFIX):-len(".decl")]
                if entitydefs is not None and key not in entitydefs:
                    text = pkg.payload(i).decode("utf-8", "replace").replace("\r", "")
                    entitydefs[key] = {"key": key, "package": pkg_name,
                                       **_parse_entitydef(text)}
                continue
            if want_payloads and low.startswith(BIMAGE_PREFIX) and low.endswith(".bimage"):
                key = low[len(BIMAGE_PREFIX):-len(".bimage")]
                bimages.add(key)
                if bimage_pkgs is not None:
                    bimage_pkgs.setdefault(key, pkg_name)
        if want_payloads and records is not None:
            try:
                idx, payload = pkg_entities.find_entity_entry(pkg)
                rows, stats = pkg_entities.decode_payload(payload)
                records[pkg_name] = {
                    "entry": pkg.name_of(pkg.entries[idx][0]),
                    "payload_bytes": stats.get("payload_bytes"),
                    "records": [{
                        "name": r["name"], "class": r["class"],
                        "entity_def": r["entity_def"], "models": r["models"],
                        "layers": r["layers"],
                    } for r in rows],
                }
            except Exception as exc:          # a package without an entity table
                records[pkg_name] = {"error": "%s: %s" % (type(exc).__name__, exc)}
    finally:
        del pkg


def scan(force=False, verbose=True):
    """Return the cached scan document, rebuilding it when the content key moved."""
    cache_path = config.WORK / SCAN_CACHE
    sig_cache = load_signature_cache()
    key = content_key(sig_cache)
    if not force and cache_path.is_file():
        try:
            doc = json.loads(cache_path.read_text(encoding="utf-8"))
            if doc.get("key", {}).get("hash") == key["hash"]:
                if verbose:
                    print("[pkgscan] cached (%d meshes, %d decls)"
                          % (len(doc.get("meshes", {})), len(doc.get("decls", {}))))
                return doc
        except (OSError, ValueError):
            pass

    t0 = time.time()
    tmpdir = tempfile.gettempdir()
    meshes, decls, bimages, presence = {}, {}, set(), {}
    md6defs, entitydefs, records = {}, {}, {}
    bimage_pkgs = {}
    for p in MAIN_PACKAGES:
        before = len(meshes)
        _scan_package(p, True, meshes, decls, bimages, presence, tmpdir,
                      md6defs, entitydefs, records, bimage_pkgs)
        if verbose:
            print("[pkgscan] %-30s meshes %4d (+%d), decls %4d, md6def %4d  %.1fs"
                  % (p, len(meshes), len(meshes) - before, len(decls),
                     len(md6defs), time.time() - t0), flush=True)
    # Presence in the DLC/modelviewer/title packages: names only, no payloads.
    for p in EXTRA_PACKAGES:
        if not (config.BASE / (p + ".tangoresource")).is_file():
            continue
        _scan_package(p, False, meshes, decls, bimages, presence, tmpdir)
        if verbose:
            print("[pkgscan] %-30s presence only  %.1fs" % (p, time.time() - t0),
                  flush=True)

    doc = {
        "key": key,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "packages": {
            p: {"main": p in MAIN_PACKAGES,
                "chapter": CHAPTER_NUMBER.get(p)}
            for p in MAIN_PACKAGES + EXTRA_PACKAGES
        },
        "meshes": meshes,
        "decls": decls,
        "md6defs": md6defs,
        "entitydefs": entitydefs,
        "records": records,
        "bimages": sorted(bimages), "bimage_packages": bimage_pkgs,
        "presence": {k: sorted(v) for k, v in sorted(presence.items())},
        "vmtr": vmtr_index(),
    }
    save_signature_cache(sig_cache)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    if verbose:
        print("[pkgscan] rebuilt in %.1fs: %d meshes, %d decls, %d md6defs, "
              "%d entitydefs, %d bimages, %d character folders" %
              (time.time() - t0, len(meshes), len(decls), len(md6defs),
               len(entitydefs), len(bimages), len(presence)))
    return doc


def character_meshes(doc):
    """{character id: [mesh records]} for the 209 pl/em/np/am/zz/zb folders."""
    out = {}
    for rec in doc["meshes"].values():
        if rec["prefix"] not in CHARACTER_PREFIXES:
            continue
        out.setdefault(rec["id"], []).append(rec)
    for rows in out.values():
        rows.sort(key=lambda r: r["mesh"])
    return out


def mesh_resource(rec):
    """Shipped resource name of a table mesh record."""
    return ("generated/nextgen/characters/%s/%s/model/%s.bmd6model"
            % (rec["prefix"], rec["id"], rec["mesh"]))


def mesh_file(root, rec):
    """Work-folder path where `extract_meshes` writes a record."""
    return (root / (rec.get("package") or rec.get("primary")) / "characters" /
            rec["prefix"] / rec["id"] / "model" / (rec["mesh"] + ".md6mesh"))


def extract_meshes(records, root, scan_doc=None, verbose=True):
    """Write the given mesh records under `root` (only the missing/changed ones).

    `root` is the extraction folder (`<work>/extract` for the legacy pipeline or
    `<work>/<id>/extract` for a character folder).  The package is opened once
    per package; an existing file whose byte size matches the table is kept.
    """
    doc = scan_doc or scan(verbose=False)
    by_pkg = {}
    for rec in records:
        pkg_name = rec.get("package") or rec.get("primary")
        by_pkg.setdefault(pkg_name, {})[mesh_resource(rec)] = rec
    written = kept = 0
    for pkg_name in sorted(by_pkg):
        wanted = by_pkg[pkg_name]
        path = config.BASE / (pkg_name + ".tangoresource")
        if not path.is_file():
            print("missing package:", path, file=sys.stderr)
            continue
        pkg = tango_extract.Package(str(path))
        try:
            index = {pkg.name_of(e[0]).lower(): i for i, e in enumerate(pkg.entries)}
            for resource, rec in wanted.items():
                dst = mesh_file(root, rec)
                if dst.is_file() and dst.stat().st_size == rec["bytes"]:
                    kept += 1
                    continue
                idx = index.get(resource.lower())
                if idx is None:
                    print("missing resource:", resource, file=sys.stderr)
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(pkg.payload(idx))
                written += 1
        finally:
            del pkg
    if verbose:
        print("[extract] %d meshes: %d written, %d already present under %s"
              % (len(records), written, kept, root))
    return {"records": len(records), "written": written, "kept": kept}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="ignore the cache")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args(argv)
    doc = scan(a.force)
    if a.summary:
        chars = character_meshes(doc)
        print("%d character folders, %d meshes, %d decls, %d atlases"
              % (len(chars), sum(len(v) for v in chars.values()),
                 len(doc["decls"]), len(doc["vmtr"])))
        for cid in sorted(chars)[:10]:
            print("  %-10s %3d meshes" % (cid, len(chars[cid])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
