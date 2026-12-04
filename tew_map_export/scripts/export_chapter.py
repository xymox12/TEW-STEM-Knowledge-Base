#!/usr/bin/env python3
"""export_chapter.py -- one command from a game install to a chapter's glTF.

    python export_chapter.py --game <folder with EvilWithin.exe> --chapter <package|number>
        [--out DIR] [--textures off|half|full] [--split-by-layer]
        [--flythrough] [--collision] [--force]

    python export_chapter.py --game <folder> --all [--skip-uptodate] [...]

`--chapter` may be repeated or comma-separated, and `--all` exports every
package present in the install in chapter order (one batch; a failure in one
chapter does not stop the rest).  In a batch, `--out` is the root and each
chapter writes `<out>/<package>`; a single chapter writes exactly to `--out`.

Steps, in order:

    entities     decode the package's `<map>.entitysource` table (pkg_entities)
    placements   entity rows -> placements.json + materials_raw.json + mesh cache
    mesh_cache   verify the cache holds every referenced mesh
    materials    decls + the chapter/common VMTR atlases -> materials.json
    textures     emulated VMTR page decoder -> textures/*.png (skipped if the
                 build is not in KNOWN_BUILDS, or with --textures off)
    gltf         placements + meshes + materials + textures -> gltf/<map>.glb
    validate     structural/geometric validation + placement crosscheck
    flythrough   optional embedded web glb + route (--flythrough)
    collision    optional world.dcm -> OBJ (--collision)

Every step records its inputs (sizes/mtimes) and outputs in
`<out>/manifest.json`; a re-run whose inputs and outputs are unchanged is
skipped, so the second run of an exported chapter takes seconds.  `--force`
reruns everything.  Logs stay in `<out>/logs/`.  A failing step stops that
chapter with the error and leaves the earlier steps' outputs usable.

The script never writes into the game's `base/`, `virtualtextures/` or save
folders.  The default output folder is `Command_console/dump/chapters/<package>/`,
next to this repository.

`--list` prints the main-game chapter table (number, package, title,
`.entitysource`, VMTR atlas) and each chapter's export status.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent                       # tew_map_export
COMMAND_CONSOLE = REPO.parent
DEFAULT_DUMP = COMMAND_CONSOLE / "dump"
DISCOVERY_CACHE = DEFAULT_DUMP / "chapters" / "_discovery.json"
INDEX_DIR = DEFAULT_DUMP / "textures" / "_index"

sys.path.insert(0, str(HERE))

SCHEMA = 1
TOOL_VERSION = "1.1"

# Fingerprints of EvilWithin.exe builds the emulated page decoder is valid for.
# The hash is the whole-file sha256; both local installs match it.
KNOWN_BUILDS = {
    "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db": {
        "name": "retail PC build (39,395,328 B)",
        "size": 39395328,
    },
}

# Main-game chapters, in story order.  Numbers and packages follow
# Command_console/nextmap.md; `inner_recesses` is one package used by two
# chapters (4 and 5), so it is exported once.  Titles are the game's chapter
# names (chapter 4 is "The Patient", chapter 5 "Inner Recesses").
CHAPTERS = [
    {"package": "an_emergency_call", "numbers": [1], "titles": ["An Emergency Call"]},
    {"package": "remnants", "numbers": [2], "titles": ["Remnants"]},
    {"package": "claws_of_the_horde", "numbers": [3], "titles": ["Claws of the Horde"]},
    {"package": "inner_recesses", "numbers": [4, 5], "titles": ["The Patient", "Inner Recesses"]},
    {"package": "losing_grip_on_ourselves", "numbers": [6], "titles": ["Losing Grip on Ourselves"]},
    {"package": "the_keeper", "numbers": [7], "titles": ["The Keeper"]},
    {"package": "a_planted_seed_will_grow", "numbers": [8], "titles": ["A Planted Seed Will Grow"]},
    {"package": "the_cruelest_intentions", "numbers": [9], "titles": ["The Cruelest Intentions"]},
    {"package": "the_craftsmans_tools", "numbers": [10], "titles": ["The Craftsman's Tools"]},
    {"package": "reunion", "numbers": [11], "titles": ["Reunion"]},
    {"package": "the_ride", "numbers": [12], "titles": ["The Ride"]},
    {"package": "casualties", "numbers": [13], "titles": ["Casualties"]},
    {"package": "ulterior_motives", "numbers": [14], "titles": ["Ulterior Motives"]},
    {"package": "an_evil_within", "numbers": [15], "titles": ["An Evil Within"]},
]

SCRIPT_INPUTS = {
    "entities": ["pkg_entities.py", "tango_extract.py"],
    "placements": ["build_placements.py", "export_save_area_obj.py", "pkg_entities.py",
                   "lmb_parse.py", "md6mesh_parse.py", "tango_extract.py"],
    "materials": ["build_materials.py"],
    "textures": ["vt_extract.py", "tew_page_emu.py", "transmap_tex.py"],
    "emission": ["emissive_tex.py", "pkg_textures.py", "transmap_tex.py",
                 "bimage.py", "tango_extract.py"],
    "lights": ["pkg_lights.py", "light_records.py", "tango_extract.py"],
    "gltf": ["tew_gltf_export.py", "tew_lights.py", "lmb_parse.py"],
    "validate": ["validate_glb.py", "lmb_parse.py"],
    "flythrough": ["tew_gltf_export.py", "slim_glb.py", "route_planner.py"],
    "collision": ["export_map_obj.py", "tango_world_offline.py"],
}

# Per-step cache versions.  A step is invalidated by its own scripts (hashes in
# SCRIPT_INPUTS) and, when it is bumped here, by {"step_version": n}.  Version 1
# is omitted so adding this table did not invalidate every existing step.
STEP_VERSIONS = {
    "entities": 1,
    "placements": 4,     # vegetation, entitydef scale, _ng/decl resolver, exclusions; MAPF-OI-41 full-path mesh key
    "materials": 2,     # materialmap/addprogram/blendprogram/color fields
    "textures": 4,     # transmap decode; never over a diffuse material; codec from f21 (MAPF-OI-46)
    "emission": 1,     # add/_i emissive textures + screen diffuse
    "lights": 2,       # package-decoded idLight + moveable lightInfo; v2: no _dmg float test on packages (MAPF-OI-48)
    "gltf": 5,           # EXT_mesh_gpu_instancing, KHR lights, emissive, lightCenter, decay; MAPF-OI-41 mesh key
    "validate": 2,       # instancing/skin checks
    "flythrough": 2,     # passes gltf_optional_args (emission, lights, instancing) (MAPF-OI-49)
    "collision": 1,
}


# --------------------------------------------------------------------------- utils
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_sig(path: Path) -> dict:
    st = path.stat()
    return {"path": str(path), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def tree_sig(path: Path, suffixes=None, exclude=None) -> dict:
    if not path.is_dir():
        return {"path": str(path), "exists": False, "count": 0, "bytes": 0, "latest_ns": 0}
    count = total = latest = 0
    for p in path.rglob("*"):
        if not p.is_file():
            continue
        if suffixes and p.suffix.lower() not in suffixes:
            continue
        if exclude and any(p.name.lower().endswith(x.lower()) for x in exclude):
            continue
        st = p.stat()
        count += 1
        total += st.st_size
        latest = max(latest, st.st_mtime_ns)
    return {"path": str(path), "exists": True, "count": count, "bytes": total, "latest_ns": latest}


def script_sig(name: str) -> dict:
    p = HERE / name
    return file_sig(p) if p.is_file() else {"path": str(p), "missing": True}


def script_inputs(step: str) -> list:
    inputs = [script_sig(n) for n in SCRIPT_INPUTS.get(step, [])]
    version = STEP_VERSIONS.get(step, 1)
    if version > 1:
        inputs.append({"step_version": version})
    return inputs


_CODE_SIG = None


def code_signature() -> str:
    """Hash of every step script + its version: chapter-level 'code changed'."""
    global _CODE_SIG
    if _CODE_SIG is None:
        h = hashlib.sha256()
        for step, files in sorted(SCRIPT_INPUTS.items()):
            h.update(step.encode())
            for f in files:
                h.update(json.dumps(script_sig(f), sort_keys=True).encode())
            h.update(str(STEP_VERSIONS.get(step, 1)).encode())
        _CODE_SIG = h.hexdigest()
    return _CODE_SIG


def json_safe(value):
    if isinstance(value, collections.Counter):
        return {str(k): int(v) for k, v in value.items()}
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def glb_json(path: Path) -> dict:
    d = path.read_bytes()
    magic, version, length = struct.unpack_from("<III", d, 0)
    if magic != 0x46546C67:
        raise ValueError("not a .glb: %s" % path)
    jl, jt = struct.unpack_from("<I4s", d, 12)
    return json.loads(d[20:20 + jl])


def glb_counts(path: Path) -> dict:
    j = glb_json(path)
    vertices = triangles = 0
    for mesh in j.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = prim.get("attributes", {}).get("POSITION")
            if pos is not None:
                vertices += j["accessors"][pos]["count"]
            idx = prim.get("indices")
            if idx is not None:
                triangles += j["accessors"][idx]["count"] // 3
    inst_nodes = [n for n in j.get("nodes", [])
                  if "EXT_mesh_gpu_instancing" in (n.get("extensions") or {})]
    lights = (j.get("extensions") or {}).get("KHR_lights_punctual", {}).get("lights", [])
    light_nodes = [n for n in j.get("nodes", [])
                   if "KHR_lights_punctual" in (n.get("extensions") or {})]
    return {
        "nodes": len(j.get("nodes", [])),
        "meshes": len(j.get("meshes", [])),
        "primitives": sum(len(m.get("primitives", [])) for m in j.get("meshes", [])),
        "materials": len(j.get("materials", [])),
        "images": len(j.get("images", [])),
        "textures": len(j.get("textures", [])),
        "accessors": len(j.get("accessors", [])),
        "instanced_nodes": len(inst_nodes),
        "vegetation_instances": sum(int((n.get("extras") or {}).get("instances") or 0)
                                    for n in inst_nodes),
        "emissive_materials": sum(1 for m in j.get("materials", [])
                                  if m.get("emissiveFactor") or m.get("emissiveTexture")),
        "lights": len(lights),
        "light_nodes": len(light_nodes),
        "lights_on": sum(1 for n in light_nodes
                         if not (n.get("extras") or {}).get("startOff")),
        "lights_off": sum(1 for n in light_nodes
                          if (n.get("extras") or {}).get("startOff")),
        "lights_moveable": sum(1 for n in light_nodes
                               if (n.get("extras") or {}).get("parent_prop")),
        "vertices": vertices,
        "triangles": triangles,
        "bytes": path.stat().st_size,
    }


def parse_float(regex: str, text: str, default=None):
    m = re.search(regex, text)
    if not m:
        return default
    try:
        return float(m.group(1))
    except ValueError:
        return default


def parse_int(regex: str, text: str, default=None):
    m = re.search(regex, text)
    return int(m.group(1)) if m else default


def log_tail(path: Path, lines: int = 25) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(data[-lines:])


# --------------------------------------------------------------------- chapter table
class ExportError(RuntimeError):
    pass


def find_atlas(vt_dir: Path, package: str):
    """Return (stem, vmtr, pages) for the package's chapter atlas, if shipped."""
    if not vt_dir.is_dir():
        return None
    candidates = [p for p in vt_dir.glob("*_vmtr.vmtr")
                  if p.name[:-len("_vmtr.vmtr")].lower() == package.lower()]
    if not candidates:
        return None
    p = sorted(candidates)[0]
    stem = p.name[:-len("_vmtr.vmtr")]
    return {"stem": stem, "vmtr": str(p),
            "pages": str(vt_dir / (stem + "_vmtr.pages"))}


def build_info(game: Path) -> dict:
    exe = game / "EvilWithin.exe"
    if not exe.is_file():
        raise ExportError("EvilWithin.exe not found under %s" % game)
    if not (game / "base").is_dir():
        raise ExportError("base/ not found under %s" % game)
    if not (game / "virtualtextures").is_dir():
        raise ExportError("virtualtextures/ not found under %s" % game)
    digest = sha256_file(exe)
    known = KNOWN_BUILDS.get(digest.lower())
    return {
        "root": str(game),
        "exe": {"path": str(exe), "sha256": digest, "size": exe.stat().st_size,
                "mtime_ns": exe.stat().st_mtime_ns,
                "known": bool(known),
                "build": known["name"] if known else "unknown build"},
        "textures_available": bool(known),
        "python": platform.python_version(),
    }


def _scan_package(game: Path, spec: dict) -> dict:
    entry = dict(spec)
    entry["present"] = False
    entry["warnings"] = []
    pkg_path = game / "base" / (spec["package"] + ".tangoresource")
    entry["package_path"] = str(pkg_path)
    if not pkg_path.is_file():
        entry["warnings"].append("package missing: %s" % pkg_path)
        return entry
    entry["present"] = True
    entry["package_sig"] = file_sig(pkg_path)
    try:
        import pkg_entities
        import tango_extract
        entry["package_key"] = tango_extract.package_signature(pkg_path)
        pkg = tango_extract.Package(str(pkg_path))
        idx, payload = pkg_entities.find_entity_entry(pkg)
        name = pkg.name_of(pkg.entries[idx][0])
        entry["entity_entry"] = idx
        entry["entitysource"] = name
        entry["payload_bytes"] = len(payload)
        result = {"class": None, "name": None, "entity_def": None}
        prefix = pkg_entities._parse_prefix(payload, 8)
        if prefix:
            hdr = pkg_entities._parse_header(payload, prefix["class_off"])
            if hdr:
                result = {"class": hdr["class"], "name": hdr["name"],
                          "entity_def": None}
                # entityDef is the first length-prefixed key after the name
                import re as _re
                tail = payload[hdr["header_end"]:hdr["header_end"] + 400]
                m = _re.search(rb"entityDef", tail)
                if m:
                    off = hdr["header_end"] + m.start()
                    try:
                        n = struct.unpack_from("<I", payload, off + 9)[0]
                        val = payload[off + 13:off + 13 + max(1, n)]
                        result["entity_def"] = val.decode("latin-1", "replace").strip("\0")
                    except Exception:
                        pass
        entry["worldspawn"] = result
        del pkg
        base = Path(name).name
        if base.lower() != spec["package"].lower() + ".entitysource":
            entry["warnings"].append(
                "entitysource basename %r does not match package %r" % (base, spec["package"]))
    except Exception as exc:
        entry["warnings"].append("entity table: %s: %s" % (type(exc).__name__, exc))
        entry["entitysource"] = None
    atlas = find_atlas(game / "virtualtextures", spec["package"])
    entry["atlas"] = atlas
    if not atlas:
        entry["warnings"].append("no chapter VMTR atlas for %s" % spec["package"])
    elif not Path(atlas["pages"]).is_file():
        entry["warnings"].append("atlas pages missing: %s" % atlas["pages"])
    return entry


def discover_chapters(game: Path, build: dict, refresh: bool = False,
                      progress=None) -> dict:
    """Return the 14-package main-game table, using a small on-disk cache."""
    cache = {}
    if DISCOVERY_CACHE.is_file() and not refresh:
        try:
            cache = json.loads(DISCOVERY_CACHE.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    old = {e.get("package"): e for e in cache.get("chapters", [])}
    same_exe = cache.get("exe", {}).get("sha256") == build["exe"]["sha256"]
    out = []
    for i, spec in enumerate(CHAPTERS):
        if progress:
            progress(i, len(CHAPTERS), spec["package"])
        pkg_path = game / "base" / (spec["package"] + ".tangoresource")
        if same_exe and pkg_path.is_file():
            prev = old.get(spec["package"])
            if prev and prev.get("package_key") and prev.get("package_sig") == file_sig(pkg_path):
                out.append(prev)
                continue
        out.append(_scan_package(game, spec))
    if progress:
        progress(len(CHAPTERS), len(CHAPTERS), "done")
    doc = {
        "schema": SCHEMA,
        "generated": now_iso(),
        "game": str(game),
        "exe": build["exe"],
        "chapters": out,
    }
    atomic_json(DISCOVERY_CACHE, doc)
    return doc


def resolve_chapter(chapters: list, spec: str) -> dict:
    s = str(spec).strip()
    low = s.lower()
    if low.isdigit():
        n = int(low)
        for ch in chapters:
            if n in ch["numbers"]:
                return ch
        raise ExportError("no main-game chapter number %s (expected 1-15)" % s)
    for key in ("package",):
        for ch in chapters:
            if ch.get(key, "").lower() == low:
                return ch
    norm = re.sub(r"[^a-z0-9]+", "", low)
    for ch in chapters:
        if re.sub(r"[^a-z0-9]+", "", ch["package"]) == norm:
            return ch
        for title in ch.get("titles", []):
            if re.sub(r"[^a-z0-9]+", "", title.lower()) == norm:
                return ch
    names = ", ".join("%s (%s)" % (ch["package"], "/".join(map(str, ch["numbers"])))
                      for ch in chapters)
    raise ExportError("unknown chapter %r; choose a number or one of: %s" % (spec, names))


def chapter_status(out_root: Path, ch: dict, build: dict) -> str:
    path = out_root / ch["package"] / "manifest.json"
    if not path.is_file():
        return "not exported"
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return "unreadable manifest"
    if m.get("status") == "failed":
        return "failed"
    if m.get("status") in ("running", "cancelled"):
        return "incomplete"
    if m.get("game", {}).get("exe", {}).get("sha256") != build["exe"]["sha256"]:
        return "outdated (game build)"
    mk = m.get("chapter", {}).get("package_key")
    ck = ch.get("package_key")
    if not mk or not ck or (mk.get("sha256"), mk.get("size")) != (ck.get("sha256"), ck.get("size")):
        return "outdated (package changed)"
    if m.get("tool_version") != TOOL_VERSION:
        return "outdated (exporter version)"
    if m.get("code") != code_signature():
        return "outdated (exporter code)"
    return "up to date"


# ------------------------------------------------------------------------- exporter
class Exporter:
    def __init__(self, args, chapter, build):
        self.args = args
        self.ch = chapter
        self.build = build
        self.game = Path(args.game).resolve()
        self.package = chapter["package"]
        self.out = Path(args.out).resolve() if args.out else \
            (DEFAULT_DUMP / "chapters" / self.package)
        self.logs = self.out / "logs"
        self.cache = self.out / "cache"
        self.textures = self.out / "textures"
        self.gltf_dir = self.out / "gltf"
        self.collision_dir = self.out / "collision"
        for d in (self.out, self.logs, self.gltf_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.out / "manifest.json"
        self.manifest = self._load_manifest()
        self.started = time.perf_counter()
        self.warnings = []

    # ---------------------------------------------------------------- manifest
    def _load_manifest(self) -> dict:
        prev = {}
        if self.manifest_path.is_file():
            try:
                prev = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            except Exception:
                prev = {}
        same = (prev.get("chapter", {}).get("package") == self.package
                and prev.get("game", {}).get("exe", {}).get("sha256")
                == self.build["exe"]["sha256"])
        steps = prev.get("steps", {}) if same else {}
        # Re-derive summary counts from stored placement/material details so
        # manifests written by older versions gain the new fields without a rerun.
        ps = steps.get("placements", {}).get("placement_stats")
        if ps:
            counts = steps["placements"].setdefault("counts", {})
            counts["records"] = ps.get("records")
            counts["unresolved_model_records"] = ps.get("unresolved_model_records")
            counts["unresolved_model_paths"] = len(ps.get("unresolved_model_paths") or [])
            for k, v in (ps.get("by_reason") or {}).items():
                if k != "placed":
                    counts["skipped_" + k] = v
        mq = steps.get("gltf", {}).get("material_quality")
        if mq:
            counts = steps["gltf"].setdefault("counts", {})
            counts["placeholder_materials"] = mq.get("placeholder")
            counts["heuristic_materials"] = mq.get("heuristic")
            counts["neither_vmtr_materials"] = mq.get("neither_vmtr")
        return {
            "schema": SCHEMA,
            "tool_version": TOOL_VERSION,
            "generated": now_iso(),
            "status": "running",
            "chapter": {
                "package": self.package,
                "numbers": self.ch["numbers"],
                "titles": self.ch["titles"],
                "entitysource": self.ch.get("entitysource"),
                "entity_entry": self.ch.get("entity_entry"),
                "package_path": self.ch.get("package_path"),
                "package_sig": self.ch.get("package_sig"),
                "package_key": self.ch.get("package_key"),
                "atlas": self.ch.get("atlas"),
                "worldspawn": self.ch.get("worldspawn"),
            },
            "game": self.build,
            "options": {
                "textures": self.args.textures,
                "split_by_layer": bool(self.args.split_by_layer),
                "flythrough": bool(self.args.flythrough),
                "collision": bool(self.args.collision),
            },
            "steps": steps,
            "counts": prev.get("counts", {}) if same else {},
            "material_quality": (steps.get("gltf", {}).get("material_quality")
                                 if same else None),
            "warnings": [],
            "seconds": 0.0,
        }

    def save_manifest(self, status=None) -> None:
        if status:
            self.manifest["status"] = status
        self.manifest["code"] = code_signature()
        self.manifest["generated"] = now_iso()
        self.manifest["warnings"] = sorted(set(self.manifest.get("warnings", []) + self.warnings))
        self.manifest["seconds"] = round(time.perf_counter() - self.started, 2)
        atomic_json(self.manifest_path, self.manifest)

    def step_entry(self, name: str) -> dict:
        return self.manifest.setdefault("steps", {}).setdefault(name, {})

    def set_counts(self, name: str, counts: dict) -> None:
        self.step_entry(name)["counts"] = counts
        self.manifest.setdefault("counts", {}).update(
            {k: v for k, v in counts.items() if isinstance(v, (int, float, str, bool))})

    # ---------------------------------------------------------------- caching
    def output_descriptors(self, specs):
        out = []
        for path, kind in specs:
            p = Path(path)
            if kind == "tree":
                out.append({"path": str(p), "kind": "tree", "sig": tree_sig(p)})
            elif kind == "tree_vmtr":
                out.append({"path": str(p), "kind": "tree",
                            "sig": tree_sig(p, suffixes={".png"}, exclude={"_e.png"})})
            else:
                out.append({"path": str(p), "kind": "file",
                            "sig": file_sig(p) if p.is_file() else None})
        return out

    def cached(self, name: str, inputs, outputs, check=None) -> bool:
        if self.args.force:
            return False
        prev = self.manifest.get("steps", {}).get(name)
        if not prev or prev.get("status") not in ("ok", "skipped"):
            return False
        if prev.get("inputs") != inputs:
            return False
        if prev.get("outputs") != self.output_descriptors(outputs):
            return False
        if check is not None and not check():
            return False
        return True

    def mark(self, name: str, title: str, status: str, seconds: float = 0.0,
             inputs=None, outputs=None, counts=None, log=None, reason=None) -> None:
        e = self.step_entry(name)
        e["title"] = title
        e["status"] = status
        e["seconds"] = round(seconds, 2)
        if inputs is not None:
            e["inputs"] = inputs
        if outputs is not None:
            e["outputs"] = self.output_descriptors(outputs)
        if counts is not None:
            self.set_counts(name, counts)
        if log:
            e["log"] = str(log)
        if reason:
            e["reason"] = reason
            if status == "failed" or (status == "disabled" and "not set" not in reason):
                self.warnings.append("%s: %s" % (title, reason))

    def run(self, name: str, title: str, cmd: list, append: bool = False):
        log = self.logs / (name + ".log")
        t0 = time.perf_counter()
        header = "$ " + subprocess.list2cmdline([str(c) for c in cmd])
        with open(log, "a" if append else "w", encoding="utf-8", errors="replace") as fh:
            fh.write(header + "\n\n")
            fh.flush()
            proc = subprocess.run([str(c) for c in cmd], cwd=str(REPO),
                                  stdout=fh, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace")
        seconds = time.perf_counter() - t0
        if proc.returncode != 0:
            raise ExportError("step %r failed (exit %d)\n%s"
                              % (title, proc.returncode, log_tail(log)))
        return seconds, log

    def package_input(self) -> dict:
        """Content-only package key for step inputs (no path/mtime)."""
        k = self.ch.get("package_key") or {}
        return {"size": k.get("size"), "sha256": k.get("sha256"),
                "entries": k.get("entries")}

    # ---------------------------------------------------------------- steps
    def step_entities(self) -> None:
        name, title = "entities", "entity table"
        pkg = Path(self.ch["package_path"])
        inputs = [self.package_input()] + script_inputs(name)
        outputs = [(self.out / "entities.json", "file"),
                   (self.out / "entity_stats.json", "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        t0 = time.perf_counter()
        import pkg_entities
        rows, stats = pkg_entities.decode_package(str(pkg))
        atomic_json(self.out / "entities.json", rows)
        atomic_json(self.out / "entity_stats.json", json_safe(stats))
        seconds = time.perf_counter() - t0
        counts = {"records": len(rows),
                  "undecoded": len(stats.get("undecoded", [])),
                  "classes": len(stats.get("classes", {})),
                  "layers": len(stats.get("layers", {})),
                  "entitysource": self.ch.get("entitysource")}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts)
        print("[entities]   %d records, %d undecoded, %.1fs"
              % (len(rows), counts["undecoded"], seconds), flush=True)

    def _placements_check(self):
        p = self.out / "placements.json"
        if not p.is_file():
            return False
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))["placements"]
        except Exception:
            return False
        return all((self.cache / r["lmb"]).is_file() for r in rows)

    def step_placements(self) -> None:
        name, title = "placements", "placements + mesh extraction"
        pkg = Path(self.ch["package_path"])
        inputs = ([self.package_input(), file_sig(self.out / "entities.json"),
                   file_sig(self.out / "entity_stats.json")]
                  + script_inputs(name))
        outputs = [(self.out / "placements.json", "file"),
                   (self.out / "materials_raw.json", "file"),
                   (self.out / "placement_stats.json", "file")]
        if self.cached(name, inputs, outputs, check=self._placements_check):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "build_placements.py",
               "--pkg", pkg, "--cache", self.cache, "--out-dir", self.out,
               "--entities-json", self.out / "entities.json",
               "--entity-stats-json", self.out / "entity_stats.json"]
        seconds, log = self.run(name, title, cmd)
        rows = json.loads((self.out / "placements.json").read_text(encoding="utf-8"))["placements"]
        raw = json.loads((self.out / "materials_raw.json").read_text(encoding="utf-8"))
        pstats = json.loads((self.out / "placement_stats.json").read_text(encoding="utf-8"))
        unique = sorted({r["lmb"] for r in rows})
        counts = {"placements": len(rows), "unique_meshes": len(unique),
                  "materials": len(raw),
                  "materials_without_decl": sum(1 for v in raw.values() if v is None),
                  "cache_files": sum(1 for p in self.cache.iterdir()
                                     if p.suffix.lower() in (".bmodel", ".md6mesh", ".lwo"))}
        counts.update({("skipped_" + k): v for k, v in pstats["by_reason"].items()
                       if k != "placed"})
        counts["unresolved_model_paths"] = len(pstats["unresolved_model_paths"])
        counts["unresolved_model_records"] = pstats["unresolved_model_records"]
        counts["excluded_model_records"] = pstats["by_reason"].get("excluded", 0)
        counts["excluded_models"] = len(pstats.get("excluded_models") or [])
        counts["records"] = pstats["records"]
        veg = pstats.get("vegetation") or {}
        counts["vegetation_records"] = veg.get("records", 0)
        counts["vegetation_placements"] = veg.get("placed", 0)
        counts["vegetation_unresolved"] = veg.get("unresolved", 0)
        es = pstats.get("entitydef_scale") or {}
        counts["entitydef_scaled_placements"] = es.get("placed_nonunit", 0)
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        self.step_entry(name)["placement_stats"] = pstats
        r = pstats["by_reason"]
        print("[placements] %d of %d records -> %d placements; skipped: class %d, no model %d, "
              "unresolved model %d (%d paths), excluded %d, duplicate %d, other %d; %.1fs"
              % (pstats["placed"], pstats["records"], len(rows),
                 r["non_render_class"], r["no_model"], r["unresolved_model"],
                 len(pstats["unresolved_model_paths"]), r.get("excluded", 0),
                 r["duplicate"], r["other"], seconds), flush=True)
        if counts["vegetation_placements"]:
            print("[placements] vegetation: %d of %d records -> %d instances (%s)"
                  % (counts["vegetation_placements"], counts["vegetation_records"],
                     counts["vegetation_placements"],
                     ", ".join((veg.get("models") or {}).keys())), flush=True)

    def step_mesh_cache(self) -> None:
        name, title = "mesh_cache", "mesh cache"
        rows = json.loads((self.out / "placements.json").read_text(encoding="utf-8"))["placements"]
        names = sorted({r["lmb"] for r in rows})
        missing = [n for n in names if not (self.cache / n).is_file()]
        if missing:
            raise ExportError("mesh cache is incomplete (%d missing, e.g. %s); rerun with --force"
                              % (len(missing), ", ".join(missing[:3])))
        manifest = {"chapter": self.package,
                    "meshes": [{"name": n, "bytes": (self.cache / n).stat().st_size}
                               for n in names]}
        target = self.cache / "manifest.json"
        inputs = [file_sig(self.out / "placements.json"),
                  tree_sig(self.cache, suffixes={".bmodel", ".md6mesh", ".lwo"})]
        outputs = [(target, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        t0 = time.perf_counter()
        atomic_json(target, manifest)
        seconds = time.perf_counter() - t0
        counts = {"meshes": len(names),
                  "bytes": sum(m["bytes"] for m in manifest["meshes"]),
                  "missing": 0}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts)
        print("[mesh cache] %d meshes, %.1f MB" % (len(names), counts["bytes"] / 1e6),
              flush=True)

    def step_materials(self) -> None:
        name, title = "materials", "materials"
        atlas = self.ch.get("atlas") or {}
        common = self.game / "virtualtextures" / "common_vmtr.vmtr"
        if not atlas.get("vmtr") or not Path(atlas["vmtr"]).is_file():
            raise ExportError("chapter VMTR atlas not found for %s" % self.package)
        if not common.is_file():
            raise ExportError("common VMTR atlas not found: %s" % common)
        inputs = ([file_sig(self.out / "materials_raw.json"),
                   file_sig(Path(atlas["vmtr"])), file_sig(common)]
                  + script_inputs(name))
        outputs = [(self.out / "materials.json", "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "build_materials.py",
               self.out, self.game / "virtualtextures", atlas["stem"]]
        seconds, log = self.run(name, title, cmd)
        doc = json.loads((self.out / "materials.json").read_text(encoding="utf-8"))
        summary = doc.get("summary", {})
        counts = {"materials": summary.get("total", len(doc.get("materials", {}))),
                  "with_decl": summary.get("with_decl"),
                  "with_vmtr_chapter": summary.get("with_vmtr_chapter"),
                  "with_vmtr_common": summary.get("with_vmtr_common"),
                  "with_neither": summary.get("with_neither")}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[materials] %s materials, %s with decl, %.1fs"
              % (counts["materials"], counts["with_decl"], seconds), flush=True)

    def textures_enabled(self) -> bool:
        return self.args.textures != "off" and self.build["textures_available"]

    def step_textures(self) -> None:
        name, title = "textures", "textures"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return
        if not self.build["textures_available"]:
            self.mark(name, title, "disabled",
                      reason="EvilWithin.exe is not a known build; the emulated page decoder "
                             "is build-specific (textures skipped, geometry still exported)")
            return
        atlas = self.ch.get("atlas") or {}
        pkg = Path(self.ch["package_path"])
        pages = [Path(atlas.get("pages", "")), self.game / "virtualtextures" / "common_vmtr.pages"]
        for p in pages:
            if not p.is_file():
                raise ExportError("atlas pages missing: %s" % p)
        mip = 0 if self.args.textures == "full" else 1
        inputs = ([file_sig(self.out / "materials.json"), file_sig(self.game / "EvilWithin.exe")]
                  + [file_sig(p) for p in pages] + script_inputs(name)
                  + [{"value": {"mip": mip}}])
        outputs = [(self.textures, "tree_vmtr")]
        if self.cached(name, inputs, outputs,
                       check=lambda: tree_sig(self.textures, suffixes={".png"},
                                              exclude={"_e.png"})["count"] > 0):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "vt_extract.py",
               "--exe", self.game / "EvilWithin.exe",
               "--vt-dir", self.game / "virtualtextures",
               "--materials", self.out / "materials.json",
               "--out", self.textures,
               "--index-dir", INDEX_DIR,
               "--mip", str(mip)]
        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        seconds, log = self.run(name, title, cmd)
        # transmap/transmissionmap materials (glass, blood/leak cards) have no
        # VMTR rect: decode their standalone .bimage to <material>_d.png.
        if self.textures_enabled():
            tcmd = [sys.executable, HERE / "transmap_tex.py",
                    "--pkg", pkg, "--materials", self.out / "materials.json",
                    "--out", self.textures, "--mip", str(mip)]
            tsec, tlog = self.run(name, title, tcmd, append=True)
            seconds += tsec
        sig = tree_sig(self.textures, suffixes={".png"})
        counts = {"png": sig["count"], "bytes": sig["bytes"], "mip": mip,
                  "resolution": "full" if mip == 0 else "half"}
        tjson = self.textures / "transmap.json"
        if tjson.is_file():
            tj = json.loads(tjson.read_text(encoding="utf-8"))
            counts["transmap_png"] = tj.get("written")
            counts["transmap_failed"] = len(tj.get("failed") or [])
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[textures]  %d PNGs (%s), %.1f MB, %.1fs%s"
              % (sig["count"], counts["resolution"], sig["bytes"] / 1e6, seconds,
                 ("; transmap %d" % counts["transmap_png"]) if counts.get("transmap_png") else ""),
              flush=True)

    def step_emission(self) -> None:
        name, title = "emission", "emissive textures"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return
        if not self.build["textures_available"]:
            self.mark(name, title, "disabled",
                      reason="textures are disabled for this build")
            return
        mip = 0 if self.args.textures == "full" else 1
        index_path = INDEX_DIR / "global_bimages.json"
        borrowed = []
        prev_path = self.textures / "emission.json"
        if prev_path.is_file():
            try:
                prev = json.loads(prev_path.read_text(encoding="utf-8"))
                borrowed = sorted({b["package"] for b in
                                   (prev.get("stats", {}).get("borrowed") or [])})
            except (OSError, ValueError, KeyError):
                borrowed = []
        base_inputs = ([self.package_input(), file_sig(self.out / "materials.json"),
                        file_sig(self.out / "materials_raw.json")]
                       + script_inputs(name)
                       + [{"value": {"mip": mip,
                                     "screen_emissive": float(self.args.screen_emissive)}}])
        if index_path.is_file():
            base_inputs.append(file_sig(index_path))
        for pkg_name in borrowed:
            base_inputs.append(file_sig(self.game / "base" / (pkg_name + ".tangoresource")))
        def _emission_outputs():
            outs = [(prev_path, "file")]
            if prev_path.is_file():
                try:
                    doc = json.loads(prev_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    doc = {}
                for e in (doc.get("materials") or {}).values():
                    fn = e.get("texture_file")
                    if fn:
                        outs.append((self.textures / fn, "file"))
            return outs

        outputs = _emission_outputs()
        if self.cached(name, base_inputs, outputs,
                       check=lambda: all(p.is_file() for p, _k in outputs)):
            self.mark(name, title, "skipped", inputs=base_inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "emissive_tex.py",
               "--game", self.game, "--pkg", Path(self.ch["package_path"]),
               "--materials", self.out / "materials.json",
               "--out", self.textures, "--mip", str(mip),
               "--index", index_path,
               "--screen-factor", str(float(self.args.screen_emissive))]
        seconds, log = self.run(name, title, cmd)
        doc = json.loads(prev_path.read_text(encoding="utf-8"))
        stats = doc.get("stats") or {}
        final_inputs = list(base_inputs)
        if index_path.is_file():
            sig = file_sig(index_path)
            if sig not in final_inputs:
                final_inputs.append(sig)
        for pkg_name in sorted({b["package"] for b in (stats.get("borrowed") or [])}):
            sig = file_sig(self.game / "base" / (pkg_name + ".tangoresource"))
            if sig not in final_inputs:
                final_inputs.append(sig)
        outputs = _emission_outputs()
        counts = {"emissive_materials": stats.get("emissive", 0),
                  "screens": stats.get("screens", 0),
                  "by_source": stats.get("by_source", {}),
                  "borrowed_textures": len(stats.get("borrowed") or []),
                  "borrowed_packages": sorted({b["package"] for b in
                                               (stats.get("borrowed") or [])}),
                  "missing_textures": len(stats.get("missing_texture") or []),
                  "black_textures": len(stats.get("black_texture") or [])}
        self.mark(name, title, "ok", seconds=seconds, inputs=final_inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[emission]  %d emissive %s; screens %d; borrowed %d%s; %.1fs"
              % (counts["emissive_materials"], counts["by_source"], counts["screens"],
                 counts["borrowed_textures"],
                 (" from " + ", ".join(counts["borrowed_packages"]))
                 if counts["borrowed_packages"] else "", seconds), flush=True)

    def step_lights(self) -> None:
        name, title = "lights", "map lights"
        if self.args.no_lights:
            self.mark(name, title, "disabled", reason="--no-lights")
            return
        inputs = ([self.package_input(), file_sig(self.out / "entities.json")]
                  + script_inputs(name))
        out = self.out / "lights.json"
        stats_path = self.out / "lights_stats.json"
        outputs = [(out, "file"), (stats_path, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "pkg_lights.py",
               "--pkg", Path(self.ch["package_path"]),
               "--entities", self.out / "entities.json",
               "--out", out, "--stats", stats_path]
        seconds, log = self.run(name, title, cmd)
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=stats, log=log)
        print("[lights]    %d encoded (%d idLight, %d moveable) %s; startOff %d; "
              "skipped %d %s; %.1fs"
              % (stats.get("encoded", 0), stats.get("idlight", 0),
                 stats.get("moveable", 0), stats.get("types", {}),
                 stats.get("start_off", 0), stats.get("skipped_total", 0),
                 stats.get("skipped_classes", {}), seconds), flush=True)

    def gltf_optional_args(self) -> list:
        """Optional tew_gltf_export.py flags shared by step_gltf and step_flythrough.

        Both steps build a glb from the same placements/materials, so they must
        pass the same emission, lights and instancing flags (MAPF-OI-49).
        """
        args = []
        if self.args.split_by_layer:
            args.append("--split-by-layer")
        if self.args.no_instancing:
            args.append("--no-instancing")
        em_path = self.textures / "emission.json"
        if em_path.is_file():
            args += ["--emission", em_path]
        lights_path = self.out / "lights.json"
        if lights_path.is_file() and not self.args.no_lights:
            args += ["--lights", lights_path, "--light-scale", str(float(self.args.light_scale))]
        return args

    def step_gltf(self) -> None:
        name, title = "gltf", "glTF"
        target = self.gltf_dir / (self.package + ".glb")
        tex = self.textures if self.textures_enabled() and self.textures.is_dir() else None
        em_path = self.textures / "emission.json"
        lights_path = self.out / "lights.json"
        inputs = ([file_sig(self.out / "placements.json"),
                   file_sig(self.out / "materials.json")]
                  + ([file_sig(em_path)] if em_path.is_file() else [])
                  + ([file_sig(lights_path)] if lights_path.is_file() and not self.args.no_lights else [])
                  + script_inputs(name)
                  + ([tree_sig(self.textures)] if tex else [{"value": "textures off"}])
                  + [{"value": {"split_by_layer": bool(self.args.split_by_layer),
                                "texture_mode": "uri",
                                "no_instancing": bool(self.args.no_instancing),
                                "lights": not self.args.no_lights,
                                "light_scale": float(self.args.light_scale),
                                "screen_emissive": float(self.args.screen_emissive)}}])
        outputs = [(target, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "tew_gltf_export.py",
               "--placements", self.out / "placements.json",
               "--lmb-dir", self.cache,
               "--materials", self.out / "materials.json",
               "--texture-mode", "uri",
               "--out", target]
        if tex:
            cmd += ["--textures", tex]
        cmd += self.gltf_optional_args()
        seconds, log = self.run(name, title, cmd)
        text = log.read_text(encoding="utf-8", errors="replace")
        counts = glb_counts(target)
        counts.update({
            "placements_used": parse_int(r"placements used: (\d+)", text),
            "placements_skipped": parse_int(r"skipped: (\d+)", text),
            "textured_materials": parse_int(r"textured materials: (\d+)", text),
            "split_by_layer": bool(self.args.split_by_layer),
            "textures": "off" if tex is None else self.args.textures,
            "lights_mode": "off" if self.args.no_lights else "on",
        })
        quality = self.material_quality(target)
        counts.update({"placeholder_materials": quality["placeholder"],
                       "heuristic_materials": quality["heuristic"],
                       "neither_vmtr_materials": quality["neither_vmtr"],
                       "emissive_by_source": quality["emissive_by_source"]})
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        self.step_entry(name)["material_quality"] = quality
        self.manifest["material_quality"] = quality
        print("[glTF]      %d nodes, %d meshes, %d materials, %.1f MB, %.1fs; "
              "textured %d, placeholder %d, neither-VMTR %d (candidates %d), glass heuristic %d"
              % (counts["nodes"], counts["meshes"], counts["materials"],
                 counts["bytes"] / 1e6, seconds, quality["textured"],
                 quality["placeholder"], quality["neither_vmtr"],
                 quality["materials_json"], quality["glass_heuristic"]), flush=True)
        print("[glTF]      emissive %d %s; lights %d (%d on, %d off, %d moveable)"
              % (quality["emissive"], quality["emissive_by_source"], counts.get("lights", 0),
                 counts.get("lights_on", 0), counts.get("lights_off", 0),
                 counts.get("lights_moveable", 0)), flush=True)
        if counts.get("vegetation_instances"):
            print("[glTF]      vegetation: %d instances in %d node group(s) (EXT_mesh_gpu_instancing)"
                  % (counts["vegetation_instances"], counts["instanced_nodes"]), flush=True)

    def material_quality(self, glb: Path) -> dict:
        """How the exported materials are sourced (VMTR / heuristic / placeholder)."""
        j = glb_json(glb)
        mats = j.get("materials", [])
        textured = sum(1 for m in mats
                       if "baseColorTexture" in m.get("pbrMetallicRoughness", {}))
        no_vmtr = sum(1 for m in mats if not m.get("extras", {}).get("vmtr"))
        glass = sum(1 for m in mats if m.get("extras", {}).get("transparent"))
        emissive = [m for m in mats if m.get("emissiveFactor") or m.get("emissiveTexture")]
        by_source = collections.Counter(
            (m.get("extras") or {}).get("emission", {}).get("source") or "?"
            for m in emissive)
        summary = json.loads((self.out / "materials.json").read_text(encoding="utf-8")).get("summary", {})
        return {
            "materials_json": summary.get("total", 0),
            "used_in_gltf": len(mats),
            "textured": textured,
            "placeholder": len(mats) - textured,
            "heuristic": no_vmtr,
            "neither_vmtr": summary.get("with_neither", 0),
            "glass_heuristic": glass,
            "emissive": len(emissive),
            "emissive_by_source": dict(by_source),
        }

    def step_validate(self) -> None:
        name, title = "validate", "validation"
        glb = self.gltf_dir / (self.package + ".glb")
        inputs = ([file_sig(glb), file_sig(self.out / "placements.json"),
                   tree_sig(self.cache)] + script_inputs(name))
        log = self.logs / "validate.log"
        target = self.out / "validation.json"
        outputs = [(log, "file"), (target, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "validate_glb.py", glb,
               "--crosscheck", self.out / "placements.json", self.cache]
        seconds, log = self.run(name, title, cmd)
        text = log.read_text(encoding="utf-8", errors="replace")
        max_err = parse_float(r"max abs err over \d+ placements ([-+0-9.eE]+)", text)
        checked = parse_int(r"max abs err over (\d+) placements", text)
        doc = {"ok": True, "max_abs_err": max_err, "placements": checked,
               "log": str(log), "seconds": round(seconds, 2)}
        atomic_json(target, doc)
        counts = {"ok": True, "max_abs_err": max_err, "placements_checked": checked}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[validate]  OK, max placement error %s over %s"
              % (max_err, checked), flush=True)

    def step_flythrough(self) -> None:
        name, title = "flythrough", "slim glb + fly-through"
        if not self.args.flythrough:
            self.mark(name, title, "disabled", reason="--flythrough not set")
            return
        glb = self.gltf_dir / (self.package + ".glb")
        embed = self.gltf_dir / (self.package + "_embed.glb")
        web = self.gltf_dir / (self.package + "_web.glb")
        info = self.out / "flythrough.json"
        route = self.out / "route.json"
        em_path = self.textures / "emission.json"
        lights_path = self.out / "lights.json"
        inputs = ([file_sig(glb), file_sig(self.out / "placements.json"),
                   file_sig(self.out / "materials.json")]
                  + ([file_sig(em_path)] if em_path.is_file() else [])
                  + ([file_sig(lights_path)] if lights_path.is_file() and not self.args.no_lights else [])
                  + ([tree_sig(self.textures)] if self.textures_enabled() else [])
                  + script_inputs(name)
                  + [{"value": {"split_by_layer": bool(self.args.split_by_layer),
                                "no_instancing": bool(self.args.no_instancing),
                                "lights": not self.args.no_lights,
                                "light_scale": float(self.args.light_scale),
                                "screen_emissive": float(self.args.screen_emissive),
                                "route_waypoints": self.args.route_waypoints,
                                "route_bounds": self.args.route_bounds,
                                "route_floor_z": self.args.route_floor_z}}])
        outputs = [(web, "file"), (info, "file")]
        if self.args.route_waypoints:
            outputs.append((route, "file"))
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        t0 = time.perf_counter()
        log = self.logs / "flythrough.log"
        with open(log, "w", encoding="utf-8", errors="replace") as fh:
            fh.write("$ flythrough %s\n\n" % self.package)
            if not self.textures_enabled():
                self.warnings.append("flythrough: textures are off; the web glb keeps external "
                                     "texture URIs (no slim/embed)")
                atomic_json(info, {"glb": os.path.relpath(glb, self.out),
                                   "route": None, "embedded": False})
            else:
                cmd = [sys.executable, HERE / "tew_gltf_export.py",
                       "--placements", self.out / "placements.json",
                       "--lmb-dir", self.cache,
                       "--materials", self.out / "materials.json",
                       "--textures", self.textures,
                       "--texture-mode", "embed",
                       "--out", embed]
                cmd += self.gltf_optional_args()
                self._run_into(fh, cmd)
                self._run_into(fh, [sys.executable, HERE / "slim_glb.py",
                                    embed, web.with_name(web.name + ".tmp"), "1024", "512"])
                tmp = web.with_name(web.name + ".tmp")
                if not tmp.is_file():
                    raise ExportError(
                        "slim_glb.py produced no %s; the embedded intermediate %s was kept"
                        % (tmp.name, embed.name))
                os.replace(tmp, web)
                try:
                    embed.unlink()          # exact path written above, never a glob
                except OSError:
                    pass
                route_rel = None
                if self.args.route_waypoints:
                    if not self.args.route_bounds or self.args.route_floor_z is None:
                        self.warnings.append(
                            "flythrough: --route-waypoints needs --route-bounds and "
                            "--route-floor-z for a whole chapter (route_planner's defaults are "
                            "the chapter-6 fileroom); route skipped")
                    else:
                        rcmd = [sys.executable, HERE / "route_planner.py", web, route]
                        rcmd.append("--bounds=" + self.args.route_bounds)
                        rcmd.append("--floor-z=" + str(self.args.route_floor_z))
                        rcmd.append("--waypoints=" + self.args.route_waypoints)
                        if self.args.route_res is not None:
                            rcmd.append("--res=" + str(self.args.route_res))
                        try:
                            self._run_into(fh, rcmd)
                            route_rel = os.path.relpath(route, self.out)
                        except ExportError as exc:
                            self.warnings.append("flythrough: route planner failed: %s" % exc)
                else:
                    self.warnings.append(
                        "flythrough: no route requested; a whole chapter is much larger than the "
                        "room-scale route planner. Pass --route-waypoints \"x,y;x,y;...\" (and "
                        "optionally --route-bounds/--route-floor-z) to generate one.")
                atomic_json(info, {"glb": os.path.relpath(web, self.out),
                                   "source": os.path.relpath(glb, self.out),
                                   "route": route_rel, "embedded": True,
                                   "bytes": web.stat().st_size})
        seconds = time.perf_counter() - t0
        counts = {"web_bytes": web.stat().st_size if web.is_file() else 0,
                  "route_points": (len(json.loads(route.read_text(encoding="utf-8"))["points_zup"])
                                   if route.is_file() else 0)}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[flythrough] %s, %d route points"
              % ("%.1f MB" % (counts["web_bytes"] / 1e6) if counts["web_bytes"] else "external URIs",
                 counts["route_points"]), flush=True)

    def _run_into(self, fh, cmd):
        fh.write("$ " + subprocess.list2cmdline([str(c) for c in cmd]) + "\n\n")
        fh.flush()
        p = subprocess.run([str(c) for c in cmd], cwd=str(REPO),
                           stdout=fh, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise ExportError("command failed (exit %d): %s" % (p.returncode, cmd[1]))

    def step_collision(self) -> None:
        name, title = "collision", "collision OBJ"
        if not self.args.collision:
            self.mark(name, title, "disabled", reason="--collision not set")
            return
        pkg = Path(self.ch["package_path"])
        inputs = [self.package_input()] + script_inputs(name)
        outputs = [(self.collision_dir, "tree")]
        if self.cached(name, inputs, outputs,
                       check=lambda: any(self.collision_dir.glob("*.obj"))):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return
        cmd = [sys.executable, HERE / "export_map_obj.py", "--pkg", pkg,
               "--out", self.collision_dir, "--name", self.package + "_world"]
        seconds, log = self.run(name, title, cmd)
        objs = sorted(self.collision_dir.glob("*.obj"))
        counts = {"obj_files": len(objs),
                  "bytes": sum(p.stat().st_size for p in objs)}
        self.mark(name, title, "ok", seconds=seconds, inputs=inputs,
                  outputs=outputs, counts=counts, log=log)
        print("[collision] %d OBJ, %.1f MB" % (len(objs), counts["bytes"] / 1e6),
              flush=True)

    # ---------------------------------------------------------------- report
    def write_report(self, status: str) -> None:
        ch = self.manifest["chapter"]
        title = " / ".join(ch["titles"])
        lines = [
            "# Chapter %s — %s" % ("/".join(map(str, ch["numbers"])), title),
            "",
            "Package: `%s`  " % self.package,
            "Entity table: `%s`  " % (ch.get("entitysource") or "?"),
            "Game: `%s` (%s, sha256 `%s`)  " % (
                self.game, self.build["exe"]["build"], self.build["exe"]["sha256"][:16] + "…"),
            "Output: `%s`  " % self.out,
            "Status: **%s** in %.1f s" % (status, self.manifest.get("seconds", 0.0)),
            "",
            "## Steps",
            "",
            "| step | status | seconds | counts |",
            "|---|---|---:|---|",
        ]
        for name, e in self.manifest.get("steps", {}).items():
            counts = e.get("counts") or {}
            brief = ", ".join("%s=%s" % (k, v) for k, v in counts.items()
                              if isinstance(v, (int, float, str, bool)) and k not in
                              ("entitysource", "resolution", "split_by_layer", "textures"))
            lines.append("| %s | %s | %.1f | %s |"
                         % (e.get("title", name), e.get("status", "?"),
                            e.get("seconds", 0.0), brief))
        warnings = self.manifest.get("warnings", [])
        ps = self.manifest.get("steps", {}).get("placements", {}).get("placement_stats")
        if ps:
            r = ps.get("by_reason", {})
            lines += ["", "## Placement reasons", "",
                      "| reason | records |", "|---|---:|",
                      "| placed | %s |" % r.get("placed"),
                      "| non-render class | %s |" % r.get("non_render_class"),
                      "| no model | %s |" % r.get("no_model"),
                      "| unresolved model path | %s |" % r.get("unresolved_model"),
                      "| excluded (test asset / character / collision-only) | %s |"
                      % r.get("excluded", 0),
                      "| duplicate | %s |" % r.get("duplicate"),
                      "| other (name/layer filter, non-visual model) | %s |" % r.get("other"),
                      "| total records | %s |" % ps.get("records"), ""]
            excluded = ps.get("excluded_models", [])
            if excluded:
                lines += ["Excluded models (deliberate, count, reason):", ""]
                lines += ["- `%s` (%s) â€” %s" % (e["model"], e["count"], e["reason"])
                          for e in excluded[:40]]
                lines.append("")
            paths = ps.get("unresolved_model_paths", [])
            if paths:
                lines += ["Unresolved model paths (count):", ""]
                lines += ["- `%s` (%s)" % (p["model"], p["count"]) for p in paths[:60]]
                if len(paths) > 60:
                    lines.append("- … %d more in `manifest.json`" % (len(paths) - 60))
                lines.append("")
        mq = self.manifest.get("material_quality")
        if mq:
            lines += ["", "## Material quality", "",
                      "| metric | count |", "|---|---:|",
                      "| materials in `materials.json` | %s |" % mq.get("materials_json"),
                      "| used in the glTF | %s |" % mq.get("used_in_gltf"),
                      "| textured from a VMTR rect | %s |" % mq.get("textured"),
                      "| placeholder cards (no base-colour texture) | %s |" % mq.get("placeholder"),
                      "| heuristic / no VMTR rect (used) | %s |" % mq.get("heuristic"),
                      "| no VMTR rect (all candidates) | %s |" % mq.get("neither_vmtr"),
                      "| glass heuristic | %s |" % mq.get("glass_heuristic"), ""]
        lines += ["", "## Warnings", ""]
        lines += ["- " + w for w in warnings] if warnings else ["None."]
        lines += ["", "## Files", ""]
        for rel in ("manifest.json", "report.md", "entities.json", "entity_stats.json",
                    "placements.json", "materials_raw.json", "materials.json",
                    "validation.json", "flythrough.json", "route.json"):
            p = self.out / rel
            if p.is_file():
                lines.append("- `%s` (%.2f MB)" % (rel, p.stat().st_size / 1e6))
        for p in sorted(self.gltf_dir.glob("*.glb")):
            lines.append("- `%s` (%.1f MB)" % (os.path.relpath(p, self.out),
                                               p.stat().st_size / 1e6))
        if self.textures.is_dir():
            sig = tree_sig(self.textures, suffixes={".png"})
            lines.append("- `textures/` (%d PNG, %.1f MB)" % (sig["count"], sig["bytes"] / 1e6))
        if self.cache.is_dir():
            n_mesh = sum(1 for p in self.cache.iterdir()
                         if p.suffix.lower() in (".bmodel", ".md6mesh", ".lwo"))
            lines.append("- `cache/` (%d meshes)" % n_mesh)
        if self.args.collision and self.collision_dir.is_dir():
            lines.append("- `collision/` (%d OBJ)" % len(list(self.collision_dir.glob("*.obj"))))
        lines += ["", "## Reproduce", "", "```powershell",
                  "python export_chapter.py --game \"%s\" --chapter %s%s%s"
                  % (self.game, self.package,
                     "" if self.out == (DEFAULT_DUMP / "chapters" / self.package)
                     else " --out \"%s\"" % self.out,
                     (" --textures " + self.args.textures) +
                     (" --split-by-layer" if self.args.split_by_layer else "") +
                     (" --flythrough" if self.args.flythrough else "") +
                     (" --collision" if self.args.collision else "")),
                  "```", "",
                  "A re-run with the same inputs skips every step (manifest cache); "
                  "use `--force` to rebuild.", ""]
        (self.out / "report.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------------------------------------------------------- main flow
    def run_all(self) -> int:
        order = [
            ("entities", self.step_entities),
            ("placements", self.step_placements),
            ("mesh_cache", self.step_mesh_cache),
            ("materials", self.step_materials),
            ("textures", self.step_textures),
            ("emission", self.step_emission),
            ("lights", self.step_lights),
            ("gltf", self.step_gltf),
            ("validate", self.step_validate),
            ("flythrough", self.step_flythrough),
            ("collision", self.step_collision),
        ]
        print("[export] chapter %s — %s" % ("/".join(map(str, self.ch["numbers"])),
                                            " / ".join(self.ch["titles"])), flush=True)
        print("[export] game %s" % self.game, flush=True)
        print("[export] build %s" % self.build["exe"]["build"], flush=True)
        print("[export] output %s" % self.out, flush=True)
        if not self.build["textures_available"]:
            self.warnings.append(
                "EvilWithin.exe is not a known build; textures are disabled "
                "(the emulated page decoder is build-specific). Geometry, materials and "
                "validation still run.")
            print("[export] WARNING: unknown build; textures will be skipped", flush=True)
        cancel_file = Path(self.args.cancel_file) if getattr(self.args, "cancel_file", None) else None
        for i, (name, fn) in enumerate(order, 1):
            if cancel_file and cancel_file.exists():
                for rest, _ in order[i - 1:]:
                    self.mark(rest, rest, "cancelled", reason="cancelled by user")
                self.save_manifest("cancelled")
                self.write_report("cancelled")
                print("[export] cancelled before %s; completed steps are usable" % name, flush=True)
                return 3
            print("[%d/%d] %-11s running" % (i, len(order), name), flush=True)
            try:
                fn()
            except ExportError as exc:
                self.mark(name, name, "failed", reason=str(exc))
                self.save_manifest("failed")
                self.write_report("failed")
                print("\n[export] FAILED at %s: %s" % (name, exc), flush=True)
                print("[export] earlier steps are still usable; manifest: %s"
                      % self.manifest_path, flush=True)
                return 2
            except Exception as exc:  # report unexpected step errors the same way
                import traceback
                detail = "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc())
                self.mark(name, name, "failed", reason=detail)
                self.save_manifest("failed")
                self.write_report("failed")
                print("\n[export] FAILED at %s: %s" % (name, exc), flush=True)
                print("[export] earlier steps are still usable; manifest: %s"
                      % self.manifest_path, flush=True)
                return 2
            status_after = self.step_entry(name).get("status")
            if status_after == "skipped":
                print("[%d/%d] %-11s cached" % (i, len(order), name), flush=True)
            elif status_after == "disabled":
                print("[%d/%d] %-11s disabled" % (i, len(order), name), flush=True)
            self.save_manifest("running")
        self.save_manifest("ok")
        self.write_report("ok")
        # Remove stale failure text from a previous attempt.
        print("[export] done in %.1f s; manifest %s"
              % (self.manifest["seconds"], self.manifest_path), flush=True)
        return 0


# ------------------------------------------------------------------------------- CLI
def print_list(doc: dict, out_root: Path, build: dict) -> None:
    print("%-6s %-30s %-31s %-34s %-8s %s"
          % ("ch", "package", "title", "entitysource", "atlas", "status"))
    print("-" * 140)
    for ch in doc["chapters"]:
        chs = "/".join(map(str, ch["numbers"]))
        title = " / ".join(ch["titles"])
        src = (ch.get("entitysource") or ("MISSING" if not ch["present"] else "?"))
        if src and "/" in src:
            src = src.rsplit("/", 1)[-1]
        atlas = (ch.get("atlas") or {}).get("stem", "-")
        status = chapter_status(out_root, ch, build) if ch["present"] else "no package"
        print("%-6s %-30s %-31s %-34s %-8s %s"
              % (chs, ch["package"], title[:31], src[:34], atlas[:8], status))
    missing = [c for c in doc["chapters"] if not c["present"]]
    if missing:
        print("\nmissing packages: %s" % ", ".join(c["package"] for c in missing))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Export one The Evil Within main-game chapter from the game install.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Steps, in order:")[0].strip())
    ap.add_argument("--game", required=False,
                    help="game install root (folder containing EvilWithin.exe, base/, virtualtextures/)")
    ap.add_argument("--chapter", action="append", default=None,
                    help="package name or chapter number (1-15); repeat the flag or use commas "
                         "to export several")
    ap.add_argument("--all", action="store_true",
                    help="export every package present in the install (one batch, in chapter order)")
    ap.add_argument("--skip-uptodate", action="store_true",
                    help="with --all/--chapter: skip packages whose output is already up to date")
    ap.add_argument("--out", help="output folder; a single chapter writes here, a batch writes "
                                  "<out>/<package> (default: Command_console/dump/chapters)")
    ap.add_argument("--textures", choices=["off", "half", "full"], default="half",
                    help="texture resolution: half = mip 1 (default), full = mip 0, off = no textures")
    ap.add_argument("--split-by-layer", action="store_true",
                    help="one glTF node group per map layer (state variants)")
    ap.add_argument("--no-instancing", action="store_true",
                    help="write instanced placements (foliage) as ordinary nodes instead of "
                         "EXT_mesh_gpu_instancing")
    ap.add_argument("--no-lights", action="store_true",
                    help="do not export map lights as KHR_lights_punctual")
    ap.add_argument("--light-scale", type=float, default=20.0,
                    help="light intensity = max(lightColor) * S (default 20; candela for "
                         "point/spot, lux for directional)")
    ap.add_argument("--screen-emissive", type=float, default=0.35,
                    help="emissive factor for the 4 binkvideo screen materials (0 disables; "
                         "default 0.35)")
    ap.add_argument("--flythrough", action="store_true",
                    help="also write an embedded, slim web glb (and a route if requested)")
    ap.add_argument("--collision", action="store_true",
                    help="also export world.dcm collision to OBJ")
    ap.add_argument("--force", action="store_true", help="ignore the manifest cache")
    ap.add_argument("--cancel-file", default=None,
                    help="stop after the current step when this file exists (GUI cancel)")
    ap.add_argument("--list", action="store_true",
                    help="list the main-game chapters and their export status")
    ap.add_argument("--json", help="with --list, write the discovery table to this file")
    ap.add_argument("--route-waypoints", help="x,y;x,y;... for route_planner (optional)")
    ap.add_argument("--route-bounds", help="x0,x1,y0,y1 for route_planner (optional)")
    ap.add_argument("--route-floor-z", type=float, help="floor Z for route_planner (optional)")
    ap.add_argument("--route-res", type=float, help="route grid resolution (optional)")
    ap.add_argument("--version", action="version", version="export_chapter " + TOOL_VERSION)
    args = ap.parse_args(argv)

    if not args.game:
        ap.error("--game is required (the folder containing EvilWithin.exe)")
    game = Path(args.game).expanduser().resolve()
    try:
        build = build_info(game)
        doc = discover_chapters(game, build)
    except ExportError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    if args.list:
        out_root = Path(args.out).resolve() if args.out else DEFAULT_DUMP / "chapters"
        print_list(doc, out_root, build)
        if args.json:
            atomic_json(Path(args.json).resolve(), doc)
            print("\nwrote %s" % Path(args.json).resolve())
        return 0

    if not args.all and not args.chapter:
        ap.error("--chapter is required (or use --all / --list)")
    out_root = Path(args.out).resolve() if args.out else DEFAULT_DUMP / "chapters"
    targets: list[dict] = []
    if args.all:
        targets.extend(c for c in doc["chapters"] if c["present"])
        for c in doc["chapters"]:
            if not c["present"]:
                print("warning: no package for chapter %s (%s)"
                      % ("/".join(map(str, c["numbers"])), c["package"]), file=sys.stderr)
    else:
        names: list[str] = []
        for raw in args.chapter or []:
            names.extend(part.strip() for part in raw.split(",") if part.strip())
        for name in names:
            try:
                ch = resolve_chapter(doc["chapters"], name)
            except ExportError as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 2
            if not ch["present"]:
                print("error: package is missing: %s" % ch["package_path"], file=sys.stderr)
                return 2
            if ch["package"] not in {c["package"] for c in targets}:
                targets.append(ch)

    batch = args.all or len(targets) > 1
    started = time.perf_counter()
    results: list[tuple[dict, int]] = []
    for n, chapter in enumerate(targets, 1):
        if batch:
            print("\n[batch] %d/%d %s" % (n, len(targets), chapter["package"]), flush=True)
        if args.skip_uptodate:
            root = out_root if batch else (Path(args.out).resolve().parent
                                          if args.out else out_root)
            status = chapter_status(root, chapter, build)
            if status == "up to date":
                print("[skip]      %s: up to date" % chapter["package"], flush=True)
                results.append((chapter, 0))
                continue
        for w in chapter.get("warnings", []):
            print("warning: %s" % w, file=sys.stderr)
        chapter_args = argparse.Namespace(**vars(args))
        if batch:
            chapter_args.out = str(out_root / chapter["package"])
        ex = Exporter(chapter_args, chapter, build)
        rc = ex.run_all()
        results.append((chapter, rc))
        if rc == 3:
            break

    if batch:
        failed = [c["package"] for c, rc in results if rc not in (0, 3)]
        cancelled = [c["package"] for c, rc in results if rc == 3]
        done = [c["package"] for c, rc in results if rc == 0]
        print("\n[batch] %d done, %d failed, %d cancelled in %.1f s"
              % (len(done), len(failed), len(cancelled), time.perf_counter() - started), flush=True)
        if failed:
            print("[batch] failed: %s" % ", ".join(failed), file=sys.stderr)
        return 1 if failed else (3 if cancelled else 0)
    return results[0][1]


if __name__ == "__main__":
    raise SystemExit(main())
