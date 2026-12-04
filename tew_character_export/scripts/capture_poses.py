#!/usr/bin/env python3
"""capture_poses.py -- render the rigged model in each pose preset, headless.

Same method as `capture_renders.py`: serve the work folder over HTTP and drive
an existing Chrome/Edge in headless mode (no download, no Playwright).  Each
frame is `viewer/index.html#model=rigged&pose=<preset>&view=<view>&shot=1`,
optionally with `&skel=1` for the skeleton overlay.

Outputs under `renders/stage5_pose/`, plus
    renders/stage5_poses.png      rows = presets, columns = front / 3-4
    renders/stage5_skeleton.png   bind pose with the skeleton drawn, front / side
    renders/stage5_pose_manifest.json

Usage:
    python scripts\\build_viewer.py
    python scripts\\capture_poses.py
    python scripts\\capture_poses.py --browser "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
"""
import argparse
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

POSES = ["arms", "head", "jaw", "elbow", "fingers"]
VIEWS = ["front", "threeq"]


def find_browser(explicit=None):
    if explicit:
        return explicit
    env = os.environ.get("TEW_CHROME")
    if env and os.path.isfile(env):
        return env
    for p in BROWSERS:
        if os.path.isfile(p):
            return p
    for name in ("chrome", "google-chrome", "msedge", "chromium"):
        p = shutil.which(name)
        if p:
            return p
    raise SystemExit("No Chrome/Edge found; pass --browser PATH")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def sheet(items, cols, out, cell=420, label_h=26):
    rows = (len(items) + cols - 1) // cols
    W = cell * cols
    H = (cell + label_h) * rows
    canvas = Image.new("RGB", (W, H), (14, 15, 18))
    dr = ImageDraw.Draw(canvas)
    for i, (label, path) in enumerate(items):
        r, c = divmod(i, cols)
        canvas.paste(Image.open(path).convert("RGB").resize((cell, cell), Image.LANCZOS),
                     (c * cell, r * (cell + label_h) + label_h))
        dr.text((c * cell + 6, r * (cell + label_h) + 7), label, fill=(230, 230, 230))
    canvas.save(out)
    print("wrote %s (%dx%d)" % (out, W, H))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--browser", default=None)
    ap.add_argument("--size", type=int, default=1000)
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args(argv)

    viewer = config.WORK / "viewer" / "index.html"
    glb = config.WORK / "out" / "sebastian_rigged.glb"
    for need in (viewer, glb):
        if not need.is_file():
            raise SystemExit("missing %s; run build_viewer.py / export first" % need)

    browser = find_browser(a.browser)
    handler = functools.partial(Quiet, directory=str(config.WORK))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/viewer/" % port
    profile = tempfile.mkdtemp(prefix="tew_chrome_pose_")
    outdir = config.WORK / "renders" / "stage5_pose"
    outdir.mkdir(parents=True, exist_ok=True)

    def shot(name, url_hash, attempts=4):
        png = outdir / (name + ".png")
        ok = False
        for attempt in range(attempts):
            url = "%s?v=%d#%s" % (base, int(time.time() * 1000), url_hash)
            cmd = [browser, "--headless=new", "--disable-gpu",
                   "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
                   "--no-first-run", "--no-default-browser-check",
                   "--disable-extensions", "--hide-scrollbars",
                   "--force-device-scale-factor=1",
                   "--window-size=%d,%d" % (a.size, a.size),
                   "--virtual-time-budget=90000",
                   "--user-data-dir=" + profile,
                   "--screenshot=" + str(png), url]
            try:
                subprocess.run(cmd, timeout=a.timeout, capture_output=True)
            except subprocess.TimeoutExpired:
                print("  timeout %s (attempt %d)" % (name, attempt + 1))
            ok = png.is_file() and png.stat().st_size > 10000
            if ok:
                from PIL import ImageStat
                st = ImageStat.Stat(Image.open(png).convert("L"))
                ok = st.stddev[0] > 2.0 and st.mean[0] > 2.0
            if ok:
                break
            time.sleep(1.0)
        print("  %-22s %s" % (name, "ok" if ok else "FAILED"))
        return png if ok else None

    made = []
    for pose in POSES:
        for view in VIEWS:
            url = "model=rigged&pose=%s&view=%s&shot=1&look=plain" % (pose, view)
            got = shot("pose_%s_%s" % (pose, view), url)
            if got:
                made.append((pose + " " + view, got))
    for view in ("front", "side"):
        url = "model=rigged&pose=none&view=%s&skel=1&shot=1&look=plain" % view
        got = shot("skeleton_%s" % view, url)
        if got:
            made.append(("skeleton " + view, got))
    # face close-up of the jaw so the beard can be inspected
    for tag, preset in (("jaw", "jaw"), ("head", "head")):
        got = shot("pose_%s_face" % tag, "model=rigged&pose=%s&view=face&shot=1&look=plain"
                   % preset)
        if got:
            made.append((tag + " face", got))

    pose_items = [m for m in made if m[0].split()[0] in POSES]
    sheet(pose_items, 2, str(config.WORK / "renders" / "stage5_poses.png"), cell=460)
    skel_items = [m for m in made if m[0].startswith("skeleton")]
    sheet(skel_items, 2, str(config.WORK / "renders" / "stage5_skeleton.png"), cell=460)

    manifest = {"browser": browser, "port": port, "profile": profile,
                "urls": {"base": base}, "files": [str(p) for _, p in made]}
    with open(config.WORK / "renders" / "stage5_pose_manifest.json", "w",
              encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    httpd.shutdown()
    print("frames: %d" % len(made))
    print("chrome profile left at: %s" % profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
