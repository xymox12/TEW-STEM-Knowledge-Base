#!/usr/bin/env python3
"""capture_renders.py -- render the stage-5 comparison views with the viewer.

Starts a local HTTP server for the work folder, then asks a headless Chrome/Edge
to screenshot the viewer at each camera preset.  No Playwright/Selenium install
is needed and no third-party binary is downloaded: it uses an existing browser.

Views (all square, 1000 px):
    plain: front, threeq, side, back, behind_shoulder, behind_3q, face, hair
    game : front, behind_shoulder, behind_3q, face
    hair : alpha-hash close-up

Outputs:
    renders/stage5/<look>_<view>[_hash].png
    renders/stage5_plain_views.png   4x2 contact sheet
    renders/stage5_game_look.png     2x2 contact sheet
    renders/stage5_closeups.png      face/hair/hash/face-game
    renders/stage5_manifest.json

Run `build_viewer.py` and export `out/sebastian.glb` first.

Usage:
    python capture_renders.py
    python capture_renders.py --browser "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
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

from PIL import Image, ImageDraw, ImageStat

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

PLAIN = ["front", "threeq", "side", "back", "behind_shoulder", "behind_3q", "face", "hair"]
GAME = ["front", "behind_shoulder", "behind_3q", "face"]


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


def sheet(items, cols, out, cell=500, label_h=28):
    rows = (len(items) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * cell, rows * (cell + label_h)), (18, 19, 23))
    dr = ImageDraw.Draw(canvas)
    for i, (label, path) in enumerate(items):
        r, c = divmod(i, cols)
        x, y = c * cell, r * (cell + label_h)
        im = Image.open(path).convert("RGB")
        im = im.resize((cell, cell), Image.Resampling.LANCZOS)
        canvas.paste(im, (x, y + label_h))
        dr.text((x + 8, y + 7), label, fill=(230, 230, 230))
    canvas.save(out)
    print("wrote %s  %s" % (out, canvas.size))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--browser", default=None)
    ap.add_argument("--size", type=int, default=1000)
    ap.add_argument("--timeout", type=int, default=180, help="seconds per screenshot")
    ap.add_argument("--attempts", type=int, default=3, help="retries per view")
    ap.add_argument("--out", default="renders/stage5")
    a = ap.parse_args(argv)

    browser = find_browser(a.browser)
    work = config.WORK
    viewer = work / "viewer" / "index.html"
    glb = work / "out" / "sebastian.glb"
    if not viewer.is_file():
        raise SystemExit("viewer not staged; run scripts/build_viewer.py")
    if not glb.is_file():
        raise SystemExit("missing %s; export it first" % glb)

    outdir = work / a.out
    outdir.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="tew_chrome_")

    handler = functools.partial(Quiet, directory=str(work))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/viewer/" % port
    print("browser: %s" % browser)
    print("server : %s (root %s)" % (base, work))

    def shot(name, view, look, hair="mask"):
        url = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1" % (
            base, int(time.time() * 1000), quote(view), look, hair)
        path = outdir / ("%s_%s%s.png" % (look, view, "_hash" if hair == "hash" else ""))
        cmd = [browser, "--headless=new", "--disable-gpu",
               "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
               "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--hide-scrollbars", "--force-device-scale-factor=1",
               "--window-size=%d,%d" % (a.size, a.size),
               "--virtual-time-budget=90000",
               "--user-data-dir=%s" % profile,
               "--screenshot=%s" % path, url]
        ok = False
        for attempt in range(max(1, a.attempts)):
            try:
                subprocess.run(cmd, timeout=a.timeout, capture_output=True)
            except subprocess.TimeoutExpired:
                print("TIMEOUT %s (attempt %d)" % (name, attempt + 1))
            ok = path.is_file() and path.stat().st_size > 10000
            if ok:
                st = ImageStat.Stat(Image.open(path).convert("L"))
                ok = st.stddev[0] > 2.0 and st.mean[0] > 2.0
            if ok:
                break
            if attempt + 1 < a.attempts:
                time.sleep(1.0)
                cmd[-1] = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1" % (
                    base, int(time.time() * 1000), quote(view), look, hair)
        print("  %-28s %s" % (name, "ok" if ok else "FAILED"))
        return path if ok else None

    made = {}
    for v in PLAIN:
        made[("plain", v, "mask")] = shot("plain/" + v, v, "plain")
    for v in GAME:
        made[("game", v, "mask")] = shot("game/" + v, v, "game")
    made[("plain", "hair", "hash")] = shot("plain/hair hash", "hair", "plain", "hash")

    httpd.shutdown()

    def paths(pairs):
        return [(label, str(p)) for label, p in pairs if p]

    plain_items = [("plain · " + v, made[("plain", v, "mask")]) for v in PLAIN]
    game_items = [("game · " + v, made[("game", v, "mask")]) for v in GAME]
    close_items = [
        ("face · plain", made[("plain", "face", "mask")]),
        ("hair · plain", made[("plain", "hair", "mask")]),
        ("hair · alphaHash", made[("plain", "hair", "hash")]),
        ("face · game", made[("game", "face", "mask")]),
    ]
    if all(p for _, p in plain_items):
        sheet(plain_items, 4, outdir.parent / "stage5_plain_views.png", cell=a.size // 2)
    if all(p for _, p in game_items):
        sheet(game_items, 2, outdir.parent / "stage5_game_look.png", cell=a.size // 2)
    if all(p for _, p in close_items):
        sheet(close_items, 2, outdir.parent / "stage5_closeups.png", cell=a.size // 2)

    manifest = {
        "browser": browser,
        "server_root": "config.WORK",
        "profile_prefix": os.path.basename(profile),
        "size": a.size,
        "views": {("%s/%s/%s" % k): (os.path.relpath(str(v), str(work)) if v else None)
                  for k, v in made.items()},
    }
    with open(outdir.parent / "stage5_manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("manifest: %s" % (outdir.parent / "stage5_manifest.json"))
    print("chrome profile left at: %s" % profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
