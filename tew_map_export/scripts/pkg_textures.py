#!/usr/bin/env python3
"""pkg_textures.py -- global index of standalone `.bimage` texture names.

The game's resource lookup is global: a material decl can name a texture that
is shipped in a different `base/*.tangoresource` package than the chapter that
uses it (the virtual-texture atlas is shared the same way).  Emissive glow
textures (`transmap` `*_add`, illumination `_i`) are standalone `.bimage`
files, so the exporter needs a name -> (package, entry) index.

The index is cached in `dump/textures/_index/global_bimages.json`.  It is
rebuilt when any package's size/mtime changes.  Only the package indexes are
read (no payload decompression), so a cold build is ~30 s once.

    from pkg_textures import load_index, find_texture
    idx = load_index(game_dir, cache_path)
    hit = find_texture(idx, "models/.../lamp_add_ng", prefer_package="an_emergency_call")
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tango_extract  # noqa: E402

VERSION = 1


def _package_stats(game_dir):
    out = {}
    for path in sorted(glob.glob(os.path.join(game_dir, "base", "*.tangoresource"))):
        st = os.stat(path)
        out[os.path.basename(path)[:-len(".tangoresource")]] = {
            "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return out


def build_index(game_dir, cache_path, verbose=True):
    stats = _package_stats(game_dir)
    textures = {}
    total = 0
    for k, (pkg_name, _st) in enumerate(sorted(stats.items()), 1):
        path = os.path.join(game_dir, "base", pkg_name + ".tangoresource")
        try:
            pk = tango_extract.Package(path)
        except Exception as exc:
            if verbose:
                print("[pkg_textures] skip %s: %s" % (pkg_name, exc), flush=True)
            continue
        for i, (a, o, c, u) in enumerate(pk.entries):
            n = pk.name_of(a).replace("\\", "/").lower()
            if n.startswith("generated/textures/") and n.endswith(".bimage"):
                textures.setdefault(n, []).append({"package": pkg_name, "entry": i})
                total += 1
        if verbose:
            print("[pkg_textures] %2d/%d %-34s %d entries (%d textures)"
                  % (k, len(stats), pkg_name, len(pk.entries), total), flush=True)
    doc = {"version": VERSION, "packages": stats, "textures": textures}
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, cache_path)
    return doc


def load_index(game_dir, cache_path, force=False, verbose=True):
    stats = _package_stats(game_dir)
    if not force and os.path.isfile(cache_path):
        try:
            doc = json.load(open(cache_path, encoding="utf-8"))
        except (OSError, ValueError):
            doc = None
        if (doc and doc.get("version") == VERSION
                and doc.get("packages") == stats):
            return doc
    return build_index(game_dir, cache_path, verbose=verbose)


def _candidates(tex):
    t = tex.replace("\\", "/").strip().strip('"').lower()
    if t.endswith(".bimage"):
        t = t[:-len(".bimage")]
    out = ["generated/textures/" + t + ".bimage"]
    if t.endswith("_ng"):
        out.append("generated/textures/" + t[:-3] + ".bimage")
    else:
        out.append("generated/textures/" + t + "_ng.bimage")
    return t, out


def find_texture(index, tex, prefer_package=None):
    """Return {name, package, entry, cross_package} or None."""
    if not tex:
        return None
    t, cands = _candidates(tex)
    textures = index.get("textures", {})
    for key in cands:
        hit = _pick(textures.get(key), prefer_package)
        if hit:
            hit["name"] = key
            hit["cross_package"] = (prefer_package is not None
                                    and hit["package"] != prefer_package)
            return hit
    base = t.rsplit("/", 1)[-1]
    for key in sorted(textures):
        if key.endswith("/" + base + ".bimage") or key.endswith("/" + base + "_ng.bimage"):
            hit = _pick(textures[key], prefer_package)
            if hit:
                hit["name"] = key
                hit["cross_package"] = (prefer_package is not None
                                        and hit["package"] != prefer_package)
                return hit
    return None


def _pick(entries, prefer_package):
    if not entries:
        return None
    if prefer_package:
        for e in entries:
            if e["package"] == prefer_package:
                return dict(e)
    return dict(sorted(entries, key=lambda e: e["package"])[0])


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    doc = load_index(a.game, a.index, force=a.force)
    print("index: %d texture names, %d packages"
          % (len(doc["textures"]), len(doc["packages"])))
