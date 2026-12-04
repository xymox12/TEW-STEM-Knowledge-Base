#!/usr/bin/env python3
"""build_viewer.py -- stage the Three.js turntable viewer in the work folder.

The repository holds the viewer source (`viewer/index.html`); this script copies
it to `<work>/viewer/` together with the map pipeline's Three.js r160 `lib/` and
the decoded saveroom `env/` cubemap.  The textured `.glb` stays in `<work>/out/`
and is referenced as `../out/sebastian.glb`.

Serve `<work>/` over HTTP (serve.bat does this) and open `/viewer/`.

Usage:
    python build_viewer.py
"""
import json
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402

SERVE_BAT = """@echo off
rem Serve the character viewer at http://localhost:8000/viewer/
rem (browsers will not load the .glb from file://).
cd /d "%~dp0.."
start "" http://localhost:8000/viewer/
where py >nul 2>nul && (py -m http.server 8000) || (python -m http.server 8000)
"""


def copy_tree(src, dst):
    """Copy/update a tree without removing any existing staged files."""
    if not os.path.isdir(src):
        raise SystemExit("missing source folder: %s" % src)
    os.makedirs(dst, exist_ok=True)
    n = 0
    for root, _, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for name in files:
            shutil.copy2(os.path.join(root, name), os.path.join(target, name))
            n += 1
    print("updated %-50s (%d files)" % (dst, n))


def main():

    work = config.WORK
    viewer = work / "viewer"
    viewer.mkdir(parents=True, exist_ok=True)

    src_html = os.path.join(REPO, "viewer", "index.html")
    if not os.path.isfile(src_html):
        raise SystemExit("missing viewer source: %s" % src_html)
    shutil.copyfile(src_html, viewer / "index.html")
    print("copied %s" % (viewer / "index.html"))

    hinges = config.WORK / "rig" / "hinges_stored.json"
    if not hinges.is_file():
        raise SystemExit("missing stored hinge table: %s" % hinges)
    shutil.copy2(str(hinges), str(viewer / "hinges_stored.json"))
    print("copied %s" % (viewer / "hinges_stored.json"))

    rules = config.WORK / "rig" / "helper_rules.json"
    if not rules.is_file():
        import helper_rules
        rules.parent.mkdir(parents=True, exist_ok=True)
        rules.write_text(json.dumps(helper_rules.spec(), indent=1), encoding="utf-8")
        print("wrote %s" % rules)
    shutil.copy2(str(rules), str(viewer / "helper_rules.json"))
    print("copied %s" % (viewer / "helper_rules.json"))

    fly = config.MAP_SCRIPTS.parent / "flythrough"
    copy_tree(str(fly / "lib"), str(viewer / "lib"))
    copy_tree(str(fly / "env"), str(viewer / "env"))

    with open(viewer / "serve.bat", "w", encoding="ascii", newline="\r\n") as fh:
        fh.write(SERVE_BAT)

    glb = work / "out" / "sebastian_rigged_stored.glb"
    if not glb.is_file():
        print("WARNING: %s not found; export it first" % glb)
    print("\nviewer: %s" % viewer)
    print("model : %s" % glb)
    print("run   : %s\\serve.bat  then open http://localhost:8000/viewer/" % viewer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
