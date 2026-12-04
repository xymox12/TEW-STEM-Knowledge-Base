#!/usr/bin/env python3
"""export_one.py -- run the whole character export pipeline for one id.

Steps (each timed and logged under `<work>/<id>/logs/`):

    extract     extract_character_meshes.py --character
    materials   collect_materials.py --character
    jobs        build_texture_jobs.py --character
    vt          map pipeline's vt_extract.py (emulated page decoder)
    coverage    decode_vt_coverage.py (decl covermap = VT slot 0 alpha)
    coverage_use analyze_coverage_usage.py (only card faces need MASK)
    decode      decode_character_textures.py --character
    prepare     prepare_export_textures.py --character
    report      materials_report.py --character
    glb         build_character_glb.py --character
    rigged      export_character_rigged.py --character
    validate    validate_character_glb.py (+ map validate_glb.py)
    render      glb_render.py, front/3-quarter/side/back
    pose        glb_render.py --pose (default l_forearm X 60)

`--assembly` selects an entity-record assembly and exports both that assembly
and (with `--also-default`) the base default.  `--attachments` passes the flag
through to the material/geometry stages.  Everything is re-runnable; finish with
`<work>/<id>/export_report.json`.

Usage:
    python scripts/export_one.py --character pl1000
    python scripts/export_one.py --character np00xx \
        --assembly np00xx__0053_0150_0250 --also-default
    python scripts/export_one.py --character em8400 --attachments
"""
import argparse
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

MAP = config.MAP_SCRIPTS
PY = sys.executable


def run(name, cmd, logdir, results):
    log = logdir / (name + ".log")
    t = time.time()
    with open(log, "w", encoding="utf-8") as fh:
        fh.write(" ".join(cmd) + "\n\n")
        fh.flush()
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True)
        fh.write(p.stdout or "")
    warns = [l for l in (p.stdout or "").splitlines()
             if l.startswith(("WARN:", "ERROR:"))]
    results[name] = {"seconds": round(time.time() - t, 1),
                     "returncode": p.returncode,
                     "warnings": warns[:20],
                     "log": str(log)}
    print("[%s] %.1fs rc=%d %s" % (name, results[name]["seconds"],
                                   p.returncode,
                                   (" " + "; ".join(warns[:2])) if warns else ""))
    return p.returncode == 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", required=True)
    ap.add_argument("--assembly", default=None)
    ap.add_argument("--also-default", action="store_true")
    ap.add_argument("--attachments", action="store_true")
    ap.add_argument("--skip-vt", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args(argv)
    cid = a.character.lower()
    root = config.WORK / cid
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    tex = root / "textures"
    out = root / "out"
    renders = root / "renders"
    out.mkdir(parents=True, exist_ok=True)
    renders.mkdir(parents=True, exist_ok=True)
    S = os.path.join(REPO, "scripts")
    res = {}
    extra = ["--attachments"] if a.attachments else []
    asm = ["--assembly", a.assembly] if a.assembly else []

    ok = run("extract", [PY, os.path.join(S, "extract_character_meshes.py"),
                         "--character", cid], logs, res)
    ok &= run("materials", [PY, os.path.join(S, "collect_materials.py"),
                            "--character", cid] + asm, logs, res)
    ok &= run("jobs", [PY, os.path.join(S, "build_texture_jobs.py"),
                       "--character", cid] + asm + extra, logs, res)
    if not a.skip_vt:
        ok &= run("vt", [PY, os.path.join(MAP, "vt_extract.py"),
                         "--exe", str(config.EXE), "--vt-dir", str(config.VT_DIR),
                         "--materials", str(tex / "vt_materials.json"),
                         "--out", str(tex / "vt_mip1"),
                         "--index-dir", str(config.WORK.parent / "textures" / "_index"),
                         "--mip", "1"], logs, res)
    ok &= run("coverage", [PY, os.path.join(S, "decode_vt_coverage.py"),
                           "--character", cid, "--mip", "1"], logs, res)
    ok &= run("coverage_use", [PY, os.path.join(S, "analyze_coverage_usage.py"),
                               "--character", cid], logs, res)
    ok &= run("decode", [PY, os.path.join(S, "decode_character_textures.py"),
                         "--character", cid, "--no-sheet"], logs, res)
    ok &= run("prepare", [PY, os.path.join(S, "prepare_export_textures.py"),
                          "--character", cid], logs, res)
    ok &= run("report", [PY, os.path.join(S, "materials_report.py"),
                         "--character", cid] + asm, logs, res)

    glbs = []
    if a.assembly:
        adir = root / "assemblies" / a.assembly / "out"
        adir.mkdir(parents=True, exist_ok=True)
        aglb = adir / (a.assembly + ".glb")
        arglb = adir / (a.assembly + "_rigged.glb")
        ok &= run("glb_assembly",
                  [PY, os.path.join(S, "build_character_glb.py"), "--character", cid,
                   "--assembly", a.assembly, "--out", str(aglb)] + extra,
                  logs, res)
        ok &= run("rigged_assembly",
                  [PY, os.path.join(S, "export_character_rigged.py"),
                   "--character", cid, "--assembly", a.assembly,
                   "--out", str(arglb)] + extra, logs, res)
        glbs.append((a.assembly, aglb, arglb))
    if not a.assembly or a.also_default:
        bglb = out / (cid + ".glb")
        rglb = out / (cid + "_rigged.glb")
        ok &= run("glb", [PY, os.path.join(S, "build_character_glb.py"),
                          "--character", cid, "--out", str(bglb)] + extra,
                  logs, res)
        ok &= run("rigged", [PY, os.path.join(S, "export_character_rigged.py"),
                             "--character", cid, "--out", str(rglb)] + extra,
                  logs, res)
        glbs.append(("default", bglb, rglb))

    for label, bglb, rglb in glbs:
        ok &= run("validate_" + label,
                  [PY, os.path.join(S, "validate_character_glb.py"), str(rglb),
                   "--unrigged", str(bglb)], logs, res)
        ok &= run("validate_unrigged_" + label,
                  [PY, os.path.join(S, "validate_character_glb.py"), str(bglb)],
                  logs, res)
        ok &= run("validate_map_" + label,
                  [PY, os.path.join(MAP, "validate_glb.py"), str(bglb)],
                  logs, res)

    if not a.no_render:
        for label, bglb, rglb in glbs:
            prefix = "" if label == "default" else label + "_"
            views = renders / (prefix + "views.png")
            ok &= run("render_" + label,
                      [PY, os.path.join(S, "glb_render.py"), str(bglb),
                       "--views", "270,315,0,90", "--out", str(views),
                       "--title", "%s %s" % (cid, label)], logs, res)
            pose = renders / (prefix + "pose.png")
            ok &= run("pose_" + label,
                      [PY, os.path.join(S, "glb_render.py"), str(rglb),
                       "--pose", "l_forearm:x:60", "--views", "270,315",
                       "--out", str(pose), "--title", "%s %s pose" % (cid, label)],
                      logs, res)

    report = {"id": cid, "assembly": a.assembly, "attachments": a.attachments,
              "ok": bool(ok), "steps": res,
              "glbs": [{"label": l, "unrigged": str(b), "rigged": str(r),
                        "bytes": [os.path.getsize(b), os.path.getsize(r)]}
                       for l, b, r in glbs]}
    (root / "export_report.json").write_text(json.dumps(report, indent=1),
                                             encoding="utf-8")
    print("wrote", root / "export_report.json", "ok=" + str(bool(ok)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
