#!/usr/bin/env python3
"""export_character.py -- one command from the game install to a character glTF.

    python export_character.py --list [--family pl|em|np|am] [--spawned] [--search TEXT]
    python export_character.py --character <id> [--assembly <name>|--all-assemblies]
        [--attachments] [--variants] [--lods] [--textures off|half|full]
        [--rigged|--no-rigged] [--force] [--out DIR]
    python export_character.py --all [same options] [--resume] [--limit N]

Steps, in order:

    extract       own meshes, composition meshes, assembly parts, attachments
    materials     material/decl table for the selection
    jobs          virtual-texture / bimage / coverage jobs
    vt            emulated page decoder -> shared VT cache, linked per character
    coverage      decl `covermap` (VT slot 0 alpha) -> cut-out masks
    coverage_use  sample the masks at the actual triangles
    decode        stand-alone `.bimage` maps through the shared cache
    prepare       glTF-ready images + material_config.json
    report        materials_report.md
    glb           unrigged .glb (default / assembly / variant / LOD)
    rigged        skinned .glb
    validate      structural + bind-pose checks
    render        views, pose, contact sheet

Every step records inputs and outputs in `<out>/<id>/manifest.json`; a re-run
whose inputs and outputs are unchanged skips it, so a second run of an exported
character takes seconds.  `--force` reruns everything.  Logs stay in
`<out>/<id>/logs/`.

The legacy glb-only entry point is `build_character_glb.py`; `--id`, `--mesh`,
`--attach`, `--keep-submesh`, `--exclude-*`, `--no-textures` and
`--texture-mode` are forwarded to it unchanged.

Exit codes match export_chapter.py: 0 ok, 2 failed, 3 cancelled (1 for a batch
with failures).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))
import config  # noqa: E402

config.add_map_scripts_to_path()
import character_table  # noqa: E402
import pkgscan  # noqa: E402

MAP = config.MAP_SCRIPTS
SCHEMA = 1
TOOL_VERSION = "1.0"

# Per-step cache versions.  A step is invalidated by its scripts and, when
# bumped here, by {"step_version": n}.
STEP_VERSIONS = {
    "extract": 1,
    "materials": 1,
    "jobs": 2,          # coverage jobs
    "vt": 1,
    "coverage": 1,
    "coverage_use": 1,
    "decode": 2,        # shared bimage cache
    "prepare": 2,       # coverage cut-outs
    "report": 1,
    "glb": 1,
    "rigged": 1,
    "validate": 1,
    "render": 1,
}
SCRIPT_INPUTS = {
    "extract": ["extract_character_meshes.py", "pkgscan.py"],
    "materials": ["collect_materials.py", "material_resolver.py"],
    "jobs": ["build_texture_jobs.py", "material_resolver.py"],
    "vt": ["vt_extract.py", "tew_page_emu.py"],
    "coverage": ["decode_vt_coverage.py", "shared_textures.py"],
    "coverage_use": ["analyze_coverage_usage.py"],
    "decode": ["decode_character_textures.py", "decode_bimage.py",
               "shared_textures.py"],
    "prepare": ["prepare_export_textures.py"],
    "report": ["materials_report.py"],
    "glb": ["build_character_glb.py", "char_rig.py"],
    "rigged": ["export_character_rigged.py", "char_rig.py"],
    "validate": ["validate_character_glb.py", "validate_glb.py"],
    "render": ["glb_render.py", "make_contact_sheet.py"],
}

FAMILIES = ["pl", "em", "np", "am", "zz", "zb"]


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
    path = Path(path)
    st = path.stat()
    return {"path": str(path), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def tree_sig(path: Path, suffixes=None, exclude=None) -> dict:
    path = Path(path)
    if not path.is_dir():
        return {"path": str(path), "exists": False, "count": 0, "bytes": 0,
                "latest_ns": 0}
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
    return {"path": str(path), "exists": True, "count": count, "bytes": total,
            "latest_ns": latest}


_SCRIPT_SIGS = {}


def script_sig(name: str) -> dict:
    """Content signature of a pipeline script: name + sha256, no path or mtime.

    A git checkout, copy or clone rewrites file timestamps without changing the
    code, so timestamps would mark every export stale; only a real edit should.
    """
    if name not in _SCRIPT_SIGS:
        sig = {"script": name, "missing": True}
        for root in (HERE, MAP):
            p = root / name
            if p.is_file():
                sig = {"script": name, "sha256": sha256_file(p)}
                break
        _SCRIPT_SIGS[name] = sig
    return _SCRIPT_SIGS[name]


def script_inputs(step: str) -> list:
    inputs = [script_sig(n) for n in SCRIPT_INPUTS.get(step, [])]
    version = STEP_VERSIONS.get(step, 1)
    if version > 1:
        inputs.append({"step_version": version})
    return inputs


_CODE_SIG = None


def code_signature() -> str:
    global _CODE_SIG
    if _CODE_SIG is None:
        h = hashlib.sha256()
        for step, files in sorted(SCRIPT_INPUTS.items()):
            h.update(step.encode())
            for f in files:
                h.update(json.dumps(script_sig(f), sort_keys=True).encode())
            h.update(str(STEP_VERSIONS.get(step, 1)).encode())
        h.update(sha256_file(Path(__file__)).encode())
        _CODE_SIG = h.hexdigest()
    return _CODE_SIG


def atomic_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False, sort_keys=False)
        fh.write("\n")
    os.replace(tmp, path)


def json_safe(value):
    if isinstance(value, collections.Counter):
        return {str(k): int(v) for k, v in value.items()}
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def glb_json(path: Path) -> dict:
    d = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", d, 0)
    if magic != 0x46546C67:
        raise ValueError("not a .glb: %s" % path)
    jl, jt = struct.unpack_from("<I4s", d, 12)
    return json.loads(d[20:20 + jl])


def glb_counts(path: Path) -> dict:
    j = glb_json(path)
    verts = tris = 0
    for mesh in j.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = prim.get("attributes", {}).get("POSITION")
            if pos is not None:
                verts += j["accessors"][pos]["count"]
            idx = prim.get("indices")
            if idx is not None:
                tris += j["accessors"][idx]["count"] // 3
    joints = max([len(s.get("joints", [])) for s in j.get("skins", [])] or [0])
    return {"nodes": len(j.get("nodes", [])), "meshes": len(j.get("meshes", [])),
            "primitives": sum(len(m.get("primitives", [])) for m in j.get("meshes", [])),
            "materials": len(j.get("materials", [])),
            "images": len(j.get("images", [])), "textures": len(j.get("textures", [])),
            "skins": len(j.get("skins", [])), "joints": joints,
            "vertices": verts, "triangles": tris, "bytes": Path(path).stat().st_size}


def human_mb(n) -> str:
    return "%.1f MB" % (float(n or 0) / 1e6)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def free_gb(path: Path) -> float:
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(str(p)).free / 1e9
    except OSError:
        return 0.0


def log_tail(path: Path, lines: int = 25) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(data[-lines:])


# ------------------------------------------------------------------------ status
class ExportError(RuntimeError):
    pass


def build_doc():
    try:
        import export_chapter as ec
        return ec.build_info(config.GAME_ROOT)
    except Exception as exc:
        raise ExportError("build check failed: %s: %s" % (type(exc).__name__, exc))


def id_status(root: Path, entry: dict, build: dict, table_key: str) -> str:
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return "not exported"
    try:
        m = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception:
        return "stale (unreadable manifest)"
    if m.get("status") == "failed":
        return "failed"
    if m.get("status") in ("running", "cancelled"):
        return "stale (%s)" % m.get("status")
    if (m.get("game", {}).get("exe", {}).get("sha256")
            != build["exe"]["sha256"]):
        return "stale (game build)"
    if m.get("table_key") != table_key:
        return "stale (character table)"
    if m.get("code") != code_signature():
        return "stale (exporter code)"
    if m.get("status") != "ok":
        return "stale (status)"
    for g in m.get("glbs", []):
        for key in ("unrigged", "rigged"):
            p = g.get(key)
            if p and not Path(p).is_file():
                return "stale (output missing)"
    return "up to date"


def estimate_gb(args) -> float:
    if args.textures == "off":
        return 0.008
    return 0.18 if args.textures == "full" else 0.060


# ------------------------------------------------------------------------ exporter
class CharacterExporter:
    def __init__(self, args, entry: dict, table: dict, build: dict):
        self.args = args
        self.entry = entry
        self.table = table
        self.build = build
        self.cid = entry["id"]
        self.out_root = Path(args.out).expanduser().resolve() if args.out \
            else config.WORK
        self.root = self.out_root / self.cid
        self.tex = self.root / "textures"
        self.extract = self.root / "extract"
        self.logs = self.root / "logs"
        self.renders = self.root / "renders"
        for d in (self.root, self.tex, self.logs, self.renders):
            d.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.json"
        self.table_key = (table.get("meta") or {}).get("key")
        self.manifest = self._load_manifest()
        self.started = time.perf_counter()
        self.warnings = list(self.manifest.get("warnings", []))
        self.targets = self._targets()
        self.variants = self._variants()
        self.cancel_file = Path(args.cancel_file) if getattr(args, "cancel_file", None) else None
        self.cancelled = False
        self.materials_block = dict(self.manifest.get("materials") or {})

    # ------------------------------------------------------------ manifest
    def _load_manifest(self) -> dict:
        prev = read_json(self.manifest_path, {}) or {}
        same = (prev.get("id") == self.entry["id"]
                and prev.get("game", {}).get("exe", {}).get("sha256")
                == self.build["exe"]["sha256"])
        steps = prev.get("steps", {}) if same else {}
        return {
            "schema": SCHEMA, "tool_version": TOOL_VERSION,
            "generated": now_iso(), "status": "running",
            "id": self.cid, "name": self.entry.get("display_name"),
            "class": self.entry.get("entity_class"),
            "entity_class": self.entry.get("entity_class"),
            "entity_class_count": self.entry.get("entity_class_count"),
            "entity_class_reason": self.entry.get("entity_class_reason"),
            "entitydef": self.entry.get("entitydef"),
            "family": self.entry.get("family"),
            "chapters": self.entry.get("chapters", []),
            "spawns": self.entry.get("spawns", {}),
            "default_mesh": self.entry.get("default_mesh"),
            "meshes": sorted(self.entry.get("meshes", {})),
            "assemblies": [{"name": a["name"],
                            "records": a.get("records"),
                            "chapters": a.get("chapters", []),
                            "parts": a.get("parts", [])}
                           for a in self.entry.get("assemblies", [])],
            "attachments": self.entry.get("attachments", []),
            "game": self.build,
            "table_key": self.table_key,
            "options": self._options(),
            "steps": steps, "counts": prev.get("counts", {}) if same else {},
            "glbs": prev.get("glbs", []) if same else [],
            "materials": prev.get("materials", {}) if same else {},
            "export_seconds": prev.get("export_seconds"),
            "warnings": [], "seconds": 0.0,
        }

    def save_manifest(self, status=None) -> None:
        if status:
            self.manifest["status"] = status
        self.manifest["code"] = code_signature()
        self.manifest["generated"] = now_iso()
        self.manifest["warnings"] = sorted(set(self.warnings))
        self.manifest["seconds"] = round(time.perf_counter() - self.started, 2)
        if status == "ok" and any(
                e.get("status") == "ok"
                for e in (self.manifest.get("steps") or {}).values()):
            self.manifest["export_seconds"] = self.manifest["seconds"]
        self.manifest["glbs"] = self._glb_rows()
        self.manifest["materials"] = self.materials_block
        atomic_json(self.manifest_path, self.manifest)

    def _options(self) -> dict:
        a = self.args
        return {"assembly": a.assembly, "all_assemblies": bool(a.all_assemblies),
                "attachments": bool(a.attachments), "variants": bool(a.variants),
                "lods": bool(a.lods), "textures": a.textures,
                "rigged": bool(a.rigged)}

    def _targets(self) -> list:
        a = self.args
        if a.assembly:
            return [a.assembly]
        if a.all_assemblies:
            names = [x["name"] for x in self.entry.get("assemblies", [])
                     if x["name"] != "default"]
            return ["default"] + names
        return ["default"]

    def _variants(self) -> list:
        out = []
        if self.args.variants:
            for name in self.entry.get("variants", []):
                if name != self.entry.get("default_mesh"):
                    out.append(("variant", name))
        if self.args.lods:
            for name in self.entry.get("lods", []):
                out.append(("lod", name))
        return out

    def _glb_rows(self) -> list:
        rows = []
        for label in self.targets:
            u, r = self._paths(label)
            row = {"label": label, "unrigged": str(u) if u.is_file() else None,
                   "rigged": str(r) if r.is_file() else None}
            rows.append(row)
        for kind, name in self.variants:
            u, r = self._variant_paths(kind, name)
            rows.append({"label": "%s:%s" % (kind, name),
                         "unrigged": str(u) if u.is_file() else None,
                         "rigged": str(r) if r.is_file() else None})
        return rows

    def _paths(self, label: str):
        suffix = "_attachments" if self.args.attachments else ""
        if label == "default":
            u = self.root / "out" / (self.cid + suffix + ".glb")
            r = self.root / "out" / (self.cid + "_rigged" + suffix + ".glb")
        else:
            d = self.root / "assemblies" / label / "out"
            u = d / (label + suffix + ".glb")
            r = d / (label + "_rigged" + suffix + ".glb")
        return u, r

    def _variant_paths(self, kind, name):
        d = self.root / "out" / ("variants" if kind == "variant" else "lods")
        return d / (name + ".glb"), d / (name + "_rigged.glb")

    # ------------------------------------------------------------- caching
    def output_descriptors(self, specs):
        out = []
        for path, kind in specs:
            p = Path(path)
            if kind == "tree":
                out.append({"path": str(p), "kind": "tree", "sig": tree_sig(p)})
            elif kind == "tree_png":
                out.append({"path": str(p), "kind": "tree",
                            "sig": tree_sig(p, suffixes={".png"})})
            else:
                out.append({"path": str(p), "kind": "file",
                            "sig": file_sig(p) if p.is_file() else None})
        return out

    def cached(self, name, inputs, outputs, check=None) -> bool:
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

    def mark(self, name, title, status, seconds=0.0, inputs=None, outputs=None,
             counts=None, log=None, reason=None):
        e = self.manifest.setdefault("steps", {}).setdefault(name, {})
        e["title"] = title
        e["status"] = status
        e["seconds"] = round(seconds, 2)
        if inputs is not None:
            e["inputs"] = inputs
        if outputs is not None:
            e["outputs"] = self.output_descriptors(outputs)
        if counts is not None:
            e["counts"] = counts
            self.manifest.setdefault("counts", {}).update(
                {k: v for k, v in counts.items()
                 if isinstance(v, (int, float, str, bool))})
        if log:
            e["log"] = str(log)
        if reason:
            e["reason"] = reason
            if status == "failed":
                self.warnings.append("%s: %s" % (title, reason))

    def run(self, name, title, cmd, append=False):
        log = self.logs / (name + ".log")
        t0 = time.perf_counter()
        header = "$ " + subprocess.list2cmdline([str(c) for c in cmd])
        env = dict(os.environ)
        if self.out_root != config.WORK:
            env["TEW_WORK"] = str(self.out_root)
        with open(log, "a" if append else "w", encoding="utf-8",
                  errors="replace") as fh:
            fh.write(header + "\n\n")
            fh.flush()
            p = subprocess.run([str(c) for c in cmd], cwd=str(REPO),
                               stdout=fh, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace",
                               env=env)
        seconds = time.perf_counter() - t0
        if p.returncode != 0:
            raise ExportError("step %r failed (exit %d)\n%s"
                              % (title, p.returncode, log_tail(log)))
        return seconds, log

    def check_cancel(self) -> bool:
        if self.cancel_file and self.cancel_file.exists():
            self.cancelled = True
            return True
        return False

    # -------------------------------------------------------------- selection
    def _all_materials(self) -> bool:
        return bool(self.args.all_assemblies or self.args.variants
                    or self.args.lods)

    def _selection(self) -> dict:
        return {"assembly": self.args.assembly,
                "all_assemblies": bool(self.args.all_assemblies),
                "attachments": bool(self.args.attachments),
                "all_materials": self._all_materials(),
                "include_damage": bool(self.args.include_damage),
                "variants": bool(self.args.variants), "lods": bool(self.args.lods),
                "textures": self.args.textures}

    # ------------------------------------------------------------------ steps
    def step_extract(self):
        name, title = "extract", "mesh extraction"
        inputs = [{"table_key": self.table_key}, self._selection()] + script_inputs(name)
        outputs = [(self.extract, "tree")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "extract_character_meshes.py",
               "--character", self.cid]
        seconds, log = self.run(name, title, cmd)
        meshes = list(self.extract.rglob("*.md6mesh"))
        counts = {"files": len(meshes),
                  "bytes": sum(p.stat().st_size for p in meshes)}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[extract]   %d meshes, %s" % (len(meshes), human_mb(counts["bytes"])))
        return "ok"

    def step_materials(self):
        name, title = "materials", "material table"
        inputs = ([{"table_key": self.table_key}, tree_sig(self.extract),
                   self._selection()] + script_inputs(name))
        out = self.root / "materials" / (self.cid + ".json")
        outputs = [(out, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "collect_materials.py",
               "--character", self.cid, "--out",
               str(out.relative_to(config.WORK)) if str(out).startswith(str(config.WORK))
               else str(out)]
        if self.args.include_damage:
            cmd.append("--include-damage")
        if self.args.assembly:
            cmd += ["--assembly", self.args.assembly]
        if self.args.attachments:
            cmd.append("--attachments")
        if self._all_materials():
            cmd.append("--all-materials")
        seconds, log = self.run(name, title, cmd)
        doc = read_json(out, {})
        counts = {"materials": len(doc.get("materials", {}))}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[materials] %d materials" % counts["materials"])
        return "ok"

    def step_jobs(self):
        name, title = "jobs", "texture jobs"
        inputs = ([file_sig(self.root / "materials" / (self.cid + ".json")),
                   {"table_key": self.table_key}, self._selection()]
                  + script_inputs(name))
        outputs = [(self.tex / "material_table.json", "file"),
                   (self.tex / "bimage_jobs.json", "file"),
                   (self.tex / "vt_materials.json", "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "build_texture_jobs.py",
               "--character", self.cid]
        if self.args.include_damage:
            cmd.append("--include-damage")
        if self.args.assembly:
            cmd += ["--assembly", self.args.assembly]
        if self.args.attachments:
            cmd.append("--attachments")
        if self._all_materials():
            cmd.append("--all-materials")
        seconds, log = self.run(name, title, cmd)
        table = read_json(self.tex / "material_table.json", {})
        jobs = read_json(self.tex / "bimage_jobs.json", {})
        counts = {"materials": len(table),
                  "vt": len(read_json(self.tex / "vt_materials.json", {}).get("materials", {})),
                  "bimage": len(jobs.get("bimage", [])),
                  "coverage": sum(1 for r in table.values() if r.get("coverage"))}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[jobs]      %d materials: %d VT, %d bimage, %d coverage"
              % (counts["materials"], counts["vt"], counts["bimage"],
                 counts["coverage"]))
        return "ok"

    def step_vt(self):
        name, title = "vt", "virtual textures"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return "disabled"
        if not self.build.get("textures_available"):
            self.mark(name, title, "disabled",
                      reason="EvilWithin.exe is not a known build")
            return "disabled"
        import shared_textures as S
        mip = 0 if self.args.textures == "full" else 1
        vt_path = self.tex / "vt_materials.json"
        mats = (read_json(vt_path, {}) or {}).get("materials", {})
        if not mats:
            self.mark(name, title, "ok", counts={"materials": 0, "png": 0})
            return "ok"
        shared = S.vt_dir(mip)
        needed = {}
        for mat in mats:
            s = S.safe(mat)
            needed[mat] = [shared / ("%s_%s.png" % (s, k)) for k in ("d", "n", "s")]
        missing = {m: v for m, v in mats.items()
                   if not all(p.is_file() for p in needed[m])}
        atlas_sigs = []
        for m in mats.values():
            atlas = (m.get("vmtr") or {}).get("atlas")
            pages = config.VT_DIR / (str(atlas) + "_vmtr.pages")
            if pages.is_file():
                atlas_sigs.append(file_sig(pages))
        inputs = ([file_sig(vt_path), file_sig(config.EXE)]
                  + sorted(atlas_sigs, key=lambda x: x["path"])
                  + script_inputs(name) + [{"value": {"mip": mip}}])
        outputs = [(self.tex / ("vt_mip%d" % mip), "tree_png")]
        if self.cached(name, inputs, outputs,
                       check=lambda: all(p.is_file() for v in needed.values()
                                         for p in v)):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = None
        if missing:
            missing_path = self.tex / "vt_missing.json"
            atomic_json(missing_path, {"materials": missing})
            cmd = [sys.executable, MAP / "vt_extract.py",
                   "--exe", config.EXE, "--vt-dir", config.VT_DIR,
                   "--materials", missing_path, "--out", shared,
                   "--index-dir", config.WORK.parent / "textures" / "_index",
                   "--mip", str(mip)]
            shared.mkdir(parents=True, exist_ok=True)
            seconds, log = self.run(name, title, cmd)
        dst = self.tex / ("vt_mip%d" % mip)
        dst.mkdir(parents=True, exist_ok=True)
        wanted = {"%s_%s.png" % (S.safe(mat), kind)
                  for mat in mats for kind in ("d", "n", "s")}
        for p in dst.glob("*.png"):
            if p.name not in wanted:
                try:
                    p.unlink()
                except OSError:
                    pass
        linked = 0
        for mat, files in needed.items():
            s = S.safe(mat)
            for kind, src in zip(("d", "n", "s"), files):
                if src.is_file():
                    S.link_or_copy(src, dst / ("%s_%s.png" % (s, kind)))
                    linked += 1
        try:
            (self.tex / "vt_missing.json").unlink()
        except OSError:
            pass
        sig = tree_sig(dst, suffixes={".png"})
        counts = {"materials": len(mats), "png": sig["count"],
                  "bytes": sig["bytes"], "decoded": len(missing), "mip": mip}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[vt]        %d/%d materials decoded, %d PNG linked (%s)"
              % (len(missing), len(mats), linked,
                 "mip 0" if mip == 0 else "mip 1"))
        return "ok"

    def step_coverage(self):
        name, title = "coverage", "coverage masks"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return "disabled"
        table = read_json(self.tex / "material_table.json", {})
        if not any(r.get("coverage") for r in table.values()):
            self.mark(name, title, "skipped", reason="no covermap materials")
            return "skipped"
        mip = 0 if self.args.textures == "full" else 1
        inputs = ([file_sig(self.tex / "material_table.json"),
                   {"value": {"mip": mip}}] + script_inputs(name))
        cov_dir = self.tex / "coverage"
        outputs = [(cov_dir, "tree_png"), (self.tex / "coverage.json", "file")]
        if self.cached(name, inputs, outputs,
                       check=lambda: (self.tex / "coverage.json").is_file()):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "decode_vt_coverage.py",
               "--character", self.cid, "--mip", str(mip)]
        seconds, log = self.run(name, title, cmd)
        doc = read_json(self.tex / "coverage.json", {})
        counts = {"materials": len(doc.get("materials", {})),
                  "png": tree_sig(cov_dir, suffixes={".png"})["count"]}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[coverage]  %d masks" % counts["materials"])
        return "ok"

    def step_coverage_use(self):
        name, title = "coverage_use", "coverage card sampling"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return "disabled"
        cov = read_json(self.tex / "coverage.json", {})
        if not cov.get("materials"):
            self.mark(name, title, "skipped", reason="no coverage masks")
            return "skipped"
        inputs = ([file_sig(self.tex / "coverage.json"),
                   tree_sig(self.tex / "coverage"), tree_sig(self.extract)]
                  + script_inputs(name))
        out = self.tex / "coverage_usage.json"
        outputs = [(out, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "analyze_coverage_usage.py",
               "--character", self.cid]
        seconds, log = self.run(name, title, cmd)
        doc = read_json(out, {})
        used = [k for k, v in doc.items() if v.get("use_coverage")]
        counts = {"materials": len(doc), "used": len(used)}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[cards]     %d/%d materials sample transparent card texels"
              % (len(used), len(doc)))
        return "ok"

    def step_decode(self):
        name, title = "decode", "bimage textures"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return "disabled"
        jobs = read_json(self.tex / "bimage_jobs.json", {})
        table = read_json(self.tex / "material_table.json", {})
        if not table:
            self.mark(name, title, "ok", counts={"bimage": 0})
            return "ok"
        inputs = ([file_sig(self.tex / "bimage_jobs.json"),
                   file_sig(self.tex / "material_table.json"),
                   {"value": {"textures": self.args.textures}}]
                  + script_inputs(name))
        outputs = [(self.tex / "char", "tree_png")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "decode_character_textures.py",
               "--character", self.cid, "--no-sheet"]
        if self.args.textures == "full":
            cmd += ["--vt-mip", "0"]
        seconds, log = self.run(name, title, cmd)
        sig = tree_sig(self.tex / "char", suffixes={".png"})
        counts = {"png": sig["count"], "bytes": sig["bytes"],
                  "bimage": len(jobs.get("bimage", [])),
                  "extra_maps": len(jobs.get("extra_maps", []))}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[decode]    %d PNG, %s" % (counts["png"], human_mb(sig["bytes"])))
        return "ok"

    def step_prepare(self):
        name, title = "prepare", "glTF textures"
        if self.args.textures == "off":
            self.mark(name, title, "disabled", reason="--textures off")
            return "disabled"
        inputs = ([file_sig(self.tex / "material_table.json"),
                   tree_sig(self.tex / "char"),
                   tree_sig(self.tex / "coverage"),
                   file_sig(self.tex / "coverage_usage.json")
                   if (self.tex / "coverage_usage.json").is_file()
                   else {"value": "no coverage usage"},
                   {"value": {"textures": self.args.textures}}]
                  + script_inputs(name))
        out = self.tex / "export"
        outputs = [(out, "tree"), (out / "material_config.json", "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "prepare_export_textures.py",
               "--character", self.cid]
        if self.args.include_damage:
            cmd.append("--include-damage")
        seconds, log = self.run(name, title, cmd)
        cfg = read_json(out / "material_config.json", {}).get("materials", {})
        cut = sum(1 for e in cfg.values() if e.get("coverage"))
        counts = {"materials": len(cfg), "cutouts": cut,
                  "images": tree_sig(out)["count"]}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[prepare]   %d materials, %d coverage cut-outs" % (len(cfg), cut))
        return "ok"

    def step_report(self):
        name, title = "report", "material report"
        inputs = ([file_sig(self.tex / "material_table.json"),
                   file_sig(self.tex / "export" / "material_config.json")
                   if (self.tex / "export" / "material_config.json").is_file()
                   else {"value": "no textures"}] + script_inputs(name))
        out = self.root / "materials_report.md"
        outputs = [(out, "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        cmd = [sys.executable, HERE / "materials_report.py",
               "--character", self.cid, "--no-manifest"]
        if self.args.assembly:
            cmd += ["--assembly", self.args.assembly]
        seconds, log = self.run(name, title, cmd)
        self.mark(name, title, "ok", seconds, inputs, outputs, log=log)
        self._read_materials_block()
        return "ok"

    def _read_materials_block(self):
        try:
            import materials_report as MR
            table = read_json(self.tex / "material_table.json", {})
            cfg = read_json(self.tex / "export" / "material_config.json", {})
            rows = MR.material_rows(table, (cfg or {}).get("materials", {}))
            causes = collections.Counter(r["placeholder_cause"] for r in rows
                                         if r["placeholder"])
            self.materials_block = {
                "count": len(rows), "placeholders": sum(causes.values()),
                "placeholder_causes": dict(causes),
                "cutouts": [r["material"] for r in rows
                            if (cfg.get("materials", {}).get(r["material"], {})
                                .get("coverage"))],
                "items": rows,
            }
        except Exception as exc:
            self.warnings.append("materials block: %s: %s"
                                 % (type(exc).__name__, exc))

    def _material_config(self):
        if self.args.textures == "off":
            return None
        p = self.tex / "export" / "material_config.json"
        return p if p.is_file() else None

    def step_glb(self):
        name, title = "glb", "unrigged glb"
        cfg = self._material_config()
        inputs = ([{"table_key": self.table_key}, tree_sig(self.extract),
                   file_sig(cfg) if cfg else {"value": "textures off"},
                   self._selection(),
                   {"value": {"textures": self.args.textures}}] + script_inputs(name))
        outdir = self.root / "out"
        outdir.mkdir(parents=True, exist_ok=True)
        outputs = [(self._paths(l)[0], "file") for l in self.targets]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = None
        for label in self.targets:
            out = self._paths(label)[0]
            cmd = [sys.executable, HERE / "build_character_glb.py",
                   "--character", self.cid, "--out", out]
            if label != "default":
                cmd += ["--assembly", label]
            if self.args.include_damage:
                cmd.append("--include-damage")
            if self.args.attachments:
                cmd.append("--attachments")
            if cfg:
                cmd += ["--material-config", cfg]
            else:
                cmd.append("--no-textures")
            s, log = self.run(name, title + " " + label, cmd, append=bool(log))
            seconds += s
        counts = {}
        for label in self.targets:
            c = glb_counts(self._paths(label)[0])
            counts[label] = {"bytes": c["bytes"], "materials": c["materials"],
                             "vertices": c["vertices"], "triangles": c["triangles"]}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        for label, c in counts.items():
            print("[glb]       %-24s %s" % (label, human_mb(c["bytes"])))
        return "ok"

    def step_rigged(self):
        name, title = "rigged", "rigged glb"
        if not self.args.rigged:
            self.mark(name, title, "disabled", reason="--no-rigged")
            return "disabled"
        cfg = self._material_config()
        inputs = ([{"table_key": self.table_key}, tree_sig(self.extract),
                   file_sig(cfg) if cfg else {"value": "textures off"},
                   self._selection(),
                   {"value": {"textures": self.args.textures}}] + script_inputs(name))
        outputs = [(self._paths(l)[1], "file") for l in self.targets]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = None
        for label in self.targets:
            out = self._paths(label)[1]
            cmd = [sys.executable, HERE / "export_character_rigged.py",
                   "--character", self.cid, "--out", out]
            if label != "default":
                cmd += ["--assembly", label]
            if self.args.include_damage:
                cmd.append("--include-damage")
            if self.args.attachments:
                cmd.append("--attachments")
            if cfg:
                cmd += ["--material-config", cfg]
            else:
                cmd.append("--no-textures")
            s, log = self.run(name, title + " " + label, cmd, append=bool(log))
            seconds += s
        counts = {}
        for label in self.targets:
            c = glb_counts(self._paths(label)[1])
            counts[label] = {"bytes": c["bytes"], "skins": c["skins"],
                             "joints": c["joints"]}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        for label, c in counts.items():
            print("[rigged]    %-24s %s, %d joints"
                  % (label, human_mb(c["bytes"]), c["joints"]))
        return "ok"

    def step_variants(self):
        name, title = "variants", "variants/LODs"
        if not self.variants:
            self.mark(name, title, "disabled", reason="--variants/--lods not set")
            return "disabled"
        cfg = self._material_config()
        inputs = ([{"table_key": self.table_key}, tree_sig(self.extract),
                   file_sig(cfg) if cfg else {"value": "textures off"},
                   {"value": {"textures": self.args.textures}}]
                  + script_inputs(name))
        outputs = [(self._variant_paths(k, n)[0], "file") for k, n in self.variants]
        if self.args.rigged:
            outputs += [(self._variant_paths(k, n)[1], "file")
                        for k, n in self.variants]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = None
        for kind, mesh in self.variants:
            u, r = self._variant_paths(kind, mesh)
            cmd = [sys.executable, HERE / "build_character_glb.py",
                   "--character", self.cid, "--table-mesh", mesh, "--out", u]
            if cfg:
                cmd += ["--material-config", cfg]
            else:
                cmd.append("--no-textures")
            s, log = self.run(name, title + " " + mesh, cmd, append=bool(log))
            seconds += s
            if self.args.rigged:
                cmd = [sys.executable, HERE / "export_character_rigged.py",
                       "--character", self.cid, "--table-mesh", mesh, "--out", r]
                if cfg:
                    cmd += ["--material-config", cfg]
                else:
                    cmd.append("--no-textures")
                s, log = self.run(name, title + " " + mesh + " rigged", cmd,
                                  append=bool(log))
                seconds += s
        counts = {"variants": len(self.variants),
                  "bytes": sum(self._variant_paths(k, n)[0].stat().st_size
                               for k, n in self.variants
                               if self._variant_paths(k, n)[0].is_file())}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[variants]  %d mesh(es)" % len(self.variants))
        return "ok"

    def step_validate(self):
        name, title = "validate", "validation"
        glbs = [(l, *self._paths(l)) for l in self.targets]
        glbs += [("%s:%s" % (k, n), *self._variant_paths(k, n))
                 for k, n in self.variants]
        inputs = ([file_sig(u) for _l, u, _r in glbs if u.is_file()]
                  + [file_sig(r) for _l, _u, r in glbs
                     if r.is_file() and self.args.rigged]
                   + [file_sig(self.tex / "material_table.json")
                      if (self.tex / "material_table.json").is_file()
                      else {"value": "no material table"}]
                  + script_inputs(name))
        outputs = [(self.logs / "validate.log", "file")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = self.logs / "validate.log"
        results = {}
        for label, u, r in glbs:
            if not u.is_file():
                continue
            zero_tex = glb_counts(u).get("images", 0) == 0
            if zero_tex:
                msg = "%s: zero textures (no decodable material)" % label
                if msg not in self.warnings:
                    self.warnings.append(msg)
            cmd = [sys.executable, HERE / "validate_character_glb.py", u]
            if self.args.rigged and r.is_file():
                cmd = [sys.executable, HERE / "validate_character_glb.py", r,
                       "--unrigged", u]
            if zero_tex:
                cmd.append("--allow-untextured")
            table = self.tex / "material_table.json"
            if self.args.textures != "off" and table.is_file():
                cmd += ["--material-table", str(table), "--character", self.cid]
                if self.args.include_damage:
                    cmd.append("--include-damage")
            s, log = self.run(name, "validate " + label, cmd, append=True)
            seconds += s
            cmd = [sys.executable, MAP / "validate_glb.py", u]
            s, log = self.run(name, "map validate " + label, cmd, append=True)
            seconds += s
            results[label] = "ok"
        counts = {"checked": len(results), "ok": len(results)}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[validate]  %d glb(s) OK" % len(results))
        return "ok"

    def _pose_joint(self, rigged_path: Path):
        """First poseable joint in the rigged glb (animals have no forearm)."""
        try:
            j = glb_json(rigged_path)
        except Exception:
            return None
        names = {n.get("name") for n in j.get("nodes", [])}
        for cand in ("l_forearm", "r_forearm", "l_upperarm", "r_upperarm",
                     "l_thigh", "r_thigh", "l_wing_00", "r_wing_00",
                     "l_hand", "r_hand", "head"):
            if cand in names:
                return cand
        return None

    def step_render(self):
        name, title = "render", "renders"
        if getattr(self.args, "no_render", False):
            self.mark(name, title, "disabled", reason="--no-render")
            return "disabled"
        glbs = [(l, *self._paths(l)) for l in self.targets]
        glbs += [("%s:%s" % (k, n), *self._variant_paths(k, n))
                 for k, n in self.variants]
        inputs = ([file_sig(u) for _l, u, _r in glbs if u.is_file()]
                  + [file_sig(r) for _l, _u, r in glbs if r.is_file()]
                  + script_inputs(name))
        outputs = [(self.renders, "tree_png")]
        if self.cached(name, inputs, outputs):
            self.mark(name, title, "skipped", inputs=inputs, outputs=outputs)
            return "cached"
        seconds = 0.0
        log = None
        for label, u, r in glbs:
            if not u.is_file():
                continue
            prefix = "" if label == "default" else (
                label.replace(":", "_") + "_")
            views = self.renders / (prefix + "views.png")
            pose = self.renders / (prefix + "pose.png")
            cmd = [sys.executable, HERE / "glb_render.py", u,
                   "--views", "270,315,0,90", "--out", views,
                   "--title", "%s %s" % (self.cid, label)]
            s, log = self.run(name, "render " + label, cmd, append=bool(log))
            seconds += s
            rig = r if r.is_file() else u
            if not r.is_file():
                continue
            joint = self._pose_joint(r)
            if not joint:
                continue
            cmd = [sys.executable, HERE / "glb_render.py", rig,
                   "--pose", "%s:x:60" % joint, "--views", "270,315",
                   "--out", pose, "--title", "%s %s pose" % (self.cid, label)]
            s, log = self.run(name, "pose " + label, cmd, append=True)
            seconds += s
        cmd = [sys.executable, HERE / "make_contact_sheet.py",
               "--character", self.cid]
        for label in self.targets:
            if label != "default":
                cmd += ["--assembly", label]
        s, log = self.run(name, "contact sheet", cmd, append=True)
        seconds += s
        sig = tree_sig(self.renders, suffixes={".png"})
        counts = {"png": sig["count"], "bytes": sig["bytes"]}
        self.mark(name, title, "ok", seconds, inputs, outputs, counts, log)
        print("[render]    %d PNG" % counts["png"])
        return "ok"

    # ---------------------------------------------------------------- report
    def write_report(self, status: str) -> None:
        lines = [
            "# Character %s — %s" % (self.cid, self.entry.get("display_name") or ""),
            "",
            "Class: `%s`  " % (self.entry.get("entity_class")
                               or self.entry.get("entity_class_reason") or "—"),
            "EntityDef: `%s`  " % (self.entry.get("entitydef") or "—"),
            "Family: %s  Chapters: %s  Spawns: %s  " % (
                self.entry.get("family"),
                ", ".join(str(x) for x in self.entry.get("chapters", [])) or "—",
                sum((self.entry.get("spawns") or {}).values())),
            "Default mesh: `%s`  " % self.entry.get("default_mesh"),
            "Output: `%s`  " % self.root,
            "Status: **%s** in %.1f s" % (
                status, self.manifest.get("export_seconds")
                or self.manifest.get("seconds", 0.0)),
            "",
            "## Steps", "",
            "| step | status | seconds | counts |",
            "|---|---|---:|---|",
        ]
        for step, e in self.manifest.get("steps", {}).items():
            counts = e.get("counts") or {}
            brief = ", ".join("%s=%s" % (k, v) for k, v in counts.items()
                              if isinstance(v, (int, float, str, bool)))
            lines.append("| %s | %s | %.1f | %s |"
                         % (e.get("title", step), e.get("status", "?"),
                            e.get("seconds", 0.0), brief))
        lines += ["", "## Assemblies and attachments", ""]
        for a in self.entry.get("assemblies", []):
            lines.append("- `%s`: %s (%s record(s), chapters %s)"
                         % (a["name"], ", ".join(a.get("parts") or []) or "default",
                            a.get("records", 0),
                            ", ".join(str(x) for x in a.get("chapters", [])) or "—"))
        for att in self.entry.get("attachments", []):
            lines.append("- attachment `%s` (%s)" % (att.get("item"), att.get("mesh")))
        lines += ["", "## Materials", ""]
        mb = self.materials_block or {}
        lines.append("%d materials, %d placeholder(s)%s."
                     % (mb.get("count", 0), mb.get("placeholders", 0),
                        (" (" + ", ".join("%s %d" % kv for kv in
                                          sorted((mb.get("placeholder_causes") or {}).items()))
                           + ")") if mb.get("placeholders") else ""))
        if mb.get("cutouts"):
            lines.append("Coverage cut-outs: " + ", ".join(
                "`%s`" % n.rsplit("/", 1)[-1] for n in mb["cutouts"]) + ".")
        lines += ["", "## Warnings", ""]
        lines += ["- " + w for w in self.manifest.get("warnings", [])] or ["None."]
        lines += ["", "## Reproduce", "", "```powershell",
                  "python export_character.py --character %s%s%s%s"
                  % (self.cid,
                     " --assembly " + self.args.assembly if self.args.assembly else "",
                     " --all-assemblies" if self.args.all_assemblies else "",
                     " --attachments" if self.args.attachments else ""),
                  "```", "",
                  "A re-run with the same inputs skips every step (manifest cache); "
                  "use `--force` to rebuild.", ""]
        (self.root / "report.md").write_text("\n".join(lines), encoding="utf-8")

    # ------------------------------------------------------------------ flow
    def run_all(self) -> int:
        order = [
            ("extract", self.step_extract),
            ("materials", self.step_materials),
            ("jobs", self.step_jobs),
            ("vt", self.step_vt),
            ("coverage", self.step_coverage),
            ("coverage_use", self.step_coverage_use),
            ("decode", self.step_decode),
            ("prepare", self.step_prepare),
            ("report", self.step_report),
            ("glb", self.step_glb),
            ("rigged", self.step_rigged),
            ("variants", self.step_variants),
            ("validate", self.step_validate),
            ("render", self.step_render),
        ]
        print("[export] %s — %s" % (self.cid, self.entry.get("display_name") or ""))
        print("[export] %s" % self.root)
        if self.args.textures != "off" and not self.build.get("textures_available"):
            self.warnings.append("unknown game build; textures are disabled")
            self.args.textures = "off"
        for i, (name, fn) in enumerate(order, 1):
            if self.check_cancel():
                for rest, _fn in order[i - 1:]:
                    self.mark(rest, rest, "cancelled", reason="cancelled by user")
                self.save_manifest("cancelled")
                self.write_report("cancelled")
                print("[export] cancelled before %s; completed steps are usable" % name)
                return 3
            print("[%d/%d] %-12s running" % (i, len(order), name), flush=True)
            try:
                result = fn()
            except ExportError as exc:
                self.mark(name, name, "failed", reason=str(exc))
                self.save_manifest("failed")
                self.write_report("failed")
                print("\n[export] FAILED at %s: %s" % (name, exc))
                return 2
            except Exception as exc:
                import traceback
                detail = "%s: %s\n%s" % (type(exc).__name__, exc,
                                         traceback.format_exc())
                self.mark(name, name, "failed", reason=detail)
                self.save_manifest("failed")
                self.write_report("failed")
                print("\n[export] FAILED at %s: %s" % (name, exc))
                return 2
            if result in ("cached", "disabled", "skipped"):
                print("[%d/%d] %-12s %s" % (i, len(order), name, result))
            self.save_manifest("running")
        self.save_manifest("ok")
        self.write_report("ok")
        print("[export] done in %.1f s; manifest %s"
              % (self.manifest["seconds"], self.manifest_path))
        return 0


# --------------------------------------------------------------------------- list
def list_rows(doc, out_root: Path, build: dict):
    rows = []
    for cid in sorted(doc["characters"]):
        e = doc["characters"][cid]
        root = out_root / cid
        rows.append({
            "id": cid,
            "name": e.get("display_name") or "",
            "class": e.get("entity_class") or "—",
            "class_count": e.get("entity_class_count") or 0,
            "class_reason": e.get("entity_class_reason"),
            "entitydef": e.get("entitydef") or "—",
            "family": e.get("family"),
            "chapters": e.get("chapters", []),
            "spawns": sum((e.get("spawns") or {}).values()),
            "meshes": len(e.get("meshes", {})),
            "assemblies": len(e.get("assemblies", [])),
            "status": id_status(root, e, build, doc["meta"]["key"]),
        })
    return rows


def print_list(rows, json_path=None):
    print("%-10s %-22s %-32s %-34s %-6s %-9s %-6s %-4s %-4s %s"
          % ("id", "name", "class", "entityDef", "family", "chapters", "spawns",
             "mesh", "asm", "status"))
    print("-" * 160)
    for r in rows:
        cls = r["class"]
        if r["class"] != "—" and r["class_count"]:
            cls = "%s (%d)" % (cls, r["class_count"])
        elif r["class"] == "—" and r["class_reason"]:
            cls = "— (%s)" % r["class_reason"]
        print("%-10s %-22s %-32s %-34s %-6s %-9s %-6d %-4d %-4d %s"
              % (r["id"], r["name"][:22], cls[:32], r["entitydef"][:34],
                 r["family"] or "", ",".join(str(x) for x in r["chapters"])[:9],
                 r["spawns"], r["meshes"], r["assemblies"], r["status"]))
    if json_path:
        atomic_json(Path(json_path).resolve(), rows)
        print("\nwrote %s" % Path(json_path).resolve())


def filter_rows(rows, args):
    out = rows
    if args.family:
        fams = {x.strip().lower() for x in args.family.split(",")}
        out = [r for r in out if (r["family"] or "") in fams or r["id"][:2] in fams]
    if args.spawned:
        out = [r for r in out if r["spawns"] > 0]
    if args.search:
        q = args.search.lower()
        out = [r for r in out if q in r["id"] or q in r["name"].lower()
               or q in r["class"].lower() or q in r["entitydef"].lower()]
    if args.chapter and args.chapter != "all":
        out = [r for r in out if str(args.chapter) in r["chapters"]]
    return out


# ---------------------------------------------------------------------------- CLI
LEGACY_FLAGS = ("--id", "--mesh", "--attach", "--keep-submesh", "--exclude-material",
                "--exclude-submesh", "--texture-mode",
                "--material-config", "--textures-dir", "--package")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Legacy glb-only command line: hand it to the builder unchanged.
    if any(f in argv for f in LEGACY_FLAGS) and not any(
            f in argv for f in ("--list", "--all")):
        cmd = [sys.executable, str(HERE / "build_character_glb.py")] + argv
        return subprocess.call(cmd)

    ap = argparse.ArgumentParser(
        description="Export one The Evil Within character (or list all).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Steps, in order:")[0].strip())
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--family", default=None,
                    help="pl, em, np, am (comma separated for several)")
    ap.add_argument("--spawned", action="store_true",
                    help="only ids an entity record spawns")
    ap.add_argument("--search", default=None,
                    help="match id, display name, entity class or entityDef")
    ap.add_argument("--chapter", default=None,
                    help="only ids shipped in this chapter (e.g. 6 or 4-5)")
    ap.add_argument("--character", default=None)
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--all-assemblies", action="store_true")
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--include-damage", action="store_true",
                    help="also export the damage-shell submeshes and materials "
                         "(off by default; the default output is unchanged)")
    ap.add_argument("--variants", action="store_true")
    ap.add_argument("--lods", action="store_true")
    ap.add_argument("--textures", choices=["off", "half", "full"], default="half",
                    help="half = mip 1 (default), full = mip 0, off = geometry only")
    ap.add_argument("--rigged", dest="rigged", action="store_true", default=True)
    ap.add_argument("--no-rigged", dest="rigged", action="store_false")
    ap.add_argument("--no-render", action="store_true",
                    help="skip the CPU preview renders")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="with --all: skip ids whose manifest is up to date")
    ap.add_argument("--limit", type=int, default=None,
                    help="with --all: stop after N ids (resumable chunks)")
    ap.add_argument("--out", default=None,
                    help="output root; a character writes <out>/<id>/ "
                         "(default: Command_console/dump/characters)")
    ap.add_argument("--force", action="store_true", help="ignore the step cache")
    ap.add_argument("--cancel-file", default=None)
    ap.add_argument("--json", default=None,
                    help="with --list: write the rows to this file")
    ap.add_argument("--version", action="version", version="export_character " + TOOL_VERSION)
    args = ap.parse_args(argv)

    try:
        doc = character_table.load(verbose=False)
        build = build_doc()
    except ExportError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    out_root = Path(args.out).expanduser().resolve() if args.out else config.WORK
    if args.list:
        rows = filter_rows(list_rows(doc, out_root, build), args)
        print_list(rows, args.json)
        print("\n%d id(s)" % len(rows))
        return 0

    if not args.character and not args.all:
        ap.error("give --character <id>, --all or --list")

    ids = []
    if args.all:
        all_rows = list_rows(doc, out_root, build)
        rows = filter_rows(all_rows, args)
        ids = [r["id"] for r in rows]
        if args.resume:
            status = {r["id"]: r["status"] for r in all_rows}
            ids = [cid for cid in ids if status.get(cid) != "up to date"]
        if args.limit:
            ids = ids[:args.limit]
        est = sum(estimate_gb(args) for _ in ids)
        free = free_gb(out_root)
        print("[batch] %d id(s), about %.1f GB%s; free %.1f GB"
              % (len(ids), est, "" if args.textures != "off" else " (no textures)",
                 free))
        if est > free * 0.98:
            print("[batch] WARNING: the estimate is close to the free space; "
                  "unchanged steps reuse what is already there.", file=sys.stderr)
    else:
        cid = args.character.lower()
        if cid not in doc["characters"]:
            print("error: unknown character id %r (209 ids; use --list)"
                  % cid, file=sys.stderr)
            return 2
        ids = [cid]

    results = []
    started = time.perf_counter()
    for n, cid in enumerate(ids, 1):
        if args.cancel_file and Path(args.cancel_file).exists():
            print("[batch] cancelled before %s" % cid)
            break
        if len(ids) > 1:
            print("\n[batch] %d/%d %s" % (n, len(ids), cid), flush=True)
        if args.resume and id_status(out_root / cid, doc["characters"][cid],
                                     build, doc["meta"]["key"]) == "up to date":
            print("[skip]      %s: up to date" % cid)
            results.append((cid, 0))
            continue
        ex = CharacterExporter(args, doc["characters"][cid], doc, build)
        rc = ex.run_all()
        results.append((cid, rc))
        if rc == 3:
            break

    if len(ids) > 1:
        failed = [c for c, rc in results if rc not in (0, 3)]
        cancelled = [c for c, rc in results if rc == 3]
        done = [c for c, rc in results if rc == 0]
        print("\n[batch] %d done, %d failed, %d cancelled in %.1f s"
              % (len(done), len(failed), len(cancelled),
                 time.perf_counter() - started))
        rows = []
        for cid, rc in results:
            m = read_json(out_root / cid / "manifest.json", {}) or {}
            glbs = m.get("glbs") or []
            u = sum((Path(g["unrigged"]).stat().st_size
                     if g.get("unrigged") and Path(g["unrigged"]).is_file() else 0)
                    for g in glbs)
            r = sum((Path(g["rigged"]).stat().st_size
                     if g.get("rigged") and Path(g["rigged"]).is_file() else 0)
                    for g in glbs)
            rows.append((cid, m.get("name") or "", m.get("entity_class") or "—",
                         "ok" if rc == 0 else ("cancelled" if rc == 3 else "failed"),
                         human_mb(u), human_mb(r), len(m.get("warnings") or [])))
        print("\n%-10s %-20s %-24s %-9s %-9s %-9s %s"
              % ("id", "name", "class", "status", "unrig", "rig", "warn"))
        for row in rows:
            print("%-10s %-20s %-24s %-9s %-9s %-9s %d" % row)
        summary = out_root / "_all_summary.md"
        try:
            lines = ["# Character export summary", "",
                     "| id | name | class | status | unrigged | rigged | warnings |",
                     "|---|---|---|---|---|---|---|"]
            lines += ["| %s | %s | %s | %s | %s | %s | %s |" % row for row in rows]
            summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("\nwrote %s" % summary)
        except OSError:
            pass
        if failed:
            print("[batch] failed: %s" % ", ".join(failed), file=sys.stderr)
        return 1 if failed else (3 if cancelled else 0)
    return results[0][1] if results else 0


if __name__ == "__main__":
    raise SystemExit(main())
