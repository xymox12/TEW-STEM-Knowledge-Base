#!/usr/bin/env python3
"""capture_hair_light.py -- stage-5c hair lighting/anisotropy comparison.

Adds the overhead/back light check, the anisotropy A/B test and the
envMapIntensity / 30 % haircolor options on top of the stage-5b hair pass.

Before: copies the stage-5b after frames.
After: hair plain, behind-shoulder plain/game with the overhead light,
       anisotropyRotation 0 vs pi/2, and env 0.25 / 0.40 / 0.40+30 % tint.

Outputs under `renders/stage5c/`:
    before/*.png, after/*.png
    ../stage5c_compare.png    before | after for hair and behind views
    ../stage5c_aniso.png      aniso 0 vs pi/2
    ../stage5c_options.png    env 0.25 / 0.40 / 0.40+30 % tint
    ../stage5c_manifest.json
"""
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

from PIL import Image, ImageDraw, ImageStat

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402
from capture_renders import find_browser  # noqa: E402

ANISO_V = "1.5707963267948966"

SHOTS = [
    # name, view, look, hair, query extras
    ("hair_top", "hair", "plain", "twopass", "henv=0.25&aniso=" + ANISO_V),
    ("behind_plain_top", "behind_shoulder", "plain", "twopass", "henv=0.25&aniso=" + ANISO_V),
    ("behind_game_top", "behind_shoulder", "game", "twopass", "henv=0.25&aniso=" + ANISO_V),
    ("hair_aniso0", "hair", "plain", "twopass", "henv=0.25&aniso=0"),
    ("hair_aniso90", "hair", "plain", "twopass", "henv=0.25&aniso=" + ANISO_V),
    ("hair_env040", "hair", "plain", "twopass", "henv=0.4&aniso=" + ANISO_V),
    ("hair_env040_tint30", "hair", "plain", "twopass", "henv=0.4&htint=0.3&aniso=" + ANISO_V),
]

BEFORE = {
    "hair_top": "hair_plain.png",
    "behind_plain_top": "behind_shoulder_plain.png",
    "behind_game_top": "behind_shoulder_game.png",
}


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
        im = Image.open(path).convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
        canvas.paste(im, (x, y + label_h))
        dr.text((x + 8, y + 7), label, fill=(230, 230, 230))
    canvas.save(out)
    print("wrote %s  %s" % (out, canvas.size))


def main():
    browser = find_browser(os.environ.get("TEW_CHROME"))
    work = config.WORK
    if not (work / "viewer" / "index.html").is_file():
        raise SystemExit("viewer not staged; run scripts/build_viewer.py")
    if not (work / "out" / "sebastian.glb").is_file():
        raise SystemExit("missing out/sebastian.glb")

    root = work / "renders" / "stage5c"
    before_dir = root / "before"
    after_dir = root / "after"
    before_dir.mkdir(parents=True, exist_ok=True)
    after_dir.mkdir(parents=True, exist_ok=True)
    for name, old in BEFORE.items():
        src = work / "renders" / "stage5b" / "after" / old
        if src.is_file():
            shutil.copyfile(src, before_dir / ("%s.png" % name))

    profile = tempfile.mkdtemp(prefix="tew_chrome_light_")
    handler = functools.partial(Quiet, directory=str(work))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/viewer/" % port
    print("browser: %s" % browser)
    print("server : %s" % base)

    def shot(name, view, look, hair, extra):
        path = after_dir / ("%s.png" % name)
        url = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1&%s" % (
            base, int(time.time() * 1000), view, look, hair, extra)
        ok = False
        for attempt in range(3):
            cmd = [browser, "--headless=new", "--disable-gpu",
                   "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
                   "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                   "--hide-scrollbars", "--force-device-scale-factor=1",
                   "--window-size=1000,1000", "--virtual-time-budget=90000",
                   "--user-data-dir=%s" % profile, "--screenshot=%s" % path, url]
            try:
                subprocess.run(cmd, timeout=180, capture_output=True)
            except subprocess.TimeoutExpired:
                print("TIMEOUT", name)
            ok = path.is_file() and path.stat().st_size > 10000
            if ok:
                st = ImageStat.Stat(Image.open(path).convert("L"))
                ok = st.stddev[0] > 2 and st.mean[0] > 2
            if ok:
                break
            time.sleep(1.0)
            url = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1&%s" % (
                base, int(time.time() * 1000), view, look, hair, extra)
        print("  %-26s %s" % (name, "ok" if ok else "FAILED"))
        return path if ok else None

    for name, view, look, hair, extra in SHOTS:
        shot(name, view, look, hair, extra)
    httpd.shutdown()

    def pair(name, label):
        b = before_dir / ("%s.png" % name)
        a = after_dir / ("%s.png" % name)
        return [(label + " · before", str(b)), (label + " · after", str(a))] \
            if b.is_file() and a.is_file() else []

    items = []
    items += pair("hair_top", "hair · plain")
    items += pair("behind_plain_top", "behind shoulder · plain")
    items += pair("behind_game_top", "behind shoulder · game")
    if items:
        sheet(items, 2, work / "renders" / "stage5c_compare.png", cell=500)

    aniso = []
    for name, label in (("hair_aniso0", "aniso 0"), ("hair_aniso90", "aniso π/2")):
        p = after_dir / ("%s.png" % name)
        if p.is_file():
            aniso.append((label, str(p)))
    if aniso:
        sheet(aniso, 2, work / "renders" / "stage5c_aniso.png", cell=500)

    opts = []
    for name, label in (("hair_top", "env 0.25"),
                        ("hair_env040", "env 0.40"),
                        ("hair_env040_tint30", "env 0.40 + 30 % hair tint")):
        p = after_dir / ("%s.png" % name)
        if p.is_file():
            opts.append((label, str(p)))
    if opts:
        sheet(opts, 3, work / "renders" / "stage5c_options.png", cell=420)

    manifest = {
        "browser": browser,
        "server_root": "config.WORK",
        "profile_prefix": os.path.basename(profile),
        "shots": {name: "renders/stage5c/after/%s.png" % name
                  for name, _, _, _, _ in SHOTS},
        "before": {name: "renders/stage5c/before/%s.png" % name for name in BEFORE},
    }
    with open(work / "renders" / "stage5c_manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("manifest: %s" % (work / "renders" / "stage5c_manifest.json"))
    print("chrome profile left at: %s" % profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
