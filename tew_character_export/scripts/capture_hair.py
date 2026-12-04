#!/usr/bin/env python3
"""capture_hair.py -- stage-5b before/after hair comparison renders.

Uses the same headless Chrome/Edge approach as `capture_renders.py`:
a local HTTP server for the work folder, existing browser, no downloads.

Before: copies the approved stage-5 frames from `renders/stage5/`.
After: renders the stage-5b viewer at the same camera presets:
    hair plain (two-pass), hair alphaHash,
    behind-shoulder plain/game, face plain/game,
    plus single-pass mask cutoffs 0.35 and 0.50 for the cutoff comparison.

Outputs under `renders/stage5b/`:
    before/*.png, after/*.png
    ../stage5b_compare.png     2 columns (before | after), 6 rows
    ../stage5b_cutoff.png      mask 0.35 vs 0.50
    ../stage5b_manifest.json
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

SHOTS = [
    ("hair_plain", "hair", "plain", "twopass", None),
    ("hair_hash", "hair", "plain", "hash", None),
    ("behind_shoulder_plain", "behind_shoulder", "plain", "twopass", None),
    ("behind_shoulder_game", "behind_shoulder", "game", "twopass", None),
    ("face_plain", "face", "plain", "twopass", None),
    ("face_game", "face", "game", "twopass", None),
    ("hair_mask035", "hair", "plain", "mask", 0.35),
    ("hair_mask050", "hair", "plain", "mask", 0.50),
]

BEFORE = {
    "hair_plain": "plain_hair.png",
    "hair_hash": "plain_hair_hash.png",
    "behind_shoulder_plain": "plain_behind_shoulder.png",
    "behind_shoulder_game": "game_behind_shoulder.png",
    "face_plain": "plain_face.png",
    "face_game": "game_face.png",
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
    viewer = work / "viewer" / "index.html"
    glb = work / "out" / "sebastian.glb"
    if not viewer.is_file():
        raise SystemExit("viewer not staged; run scripts/build_viewer.py")
    if not glb.is_file():
        raise SystemExit("missing %s" % glb)

    root = work / "renders" / "stage5b"
    before_dir = root / "before"
    after_dir = root / "after"
    before_dir.mkdir(parents=True, exist_ok=True)
    after_dir.mkdir(parents=True, exist_ok=True)
    # Before = copies of the approved stage-5 frames, kept separate.
    for name, old in BEFORE.items():
        src = work / "renders" / "stage5" / old
        if src.is_file():
            shutil.copyfile(src, before_dir / ("%s.png" % name))

    profile = tempfile.mkdtemp(prefix="tew_chrome_hair_")
    handler = functools.partial(Quiet, directory=str(work))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/viewer/" % port
    print("browser: %s" % browser)
    print("server : %s" % base)

    def shot(name, view, look, hair, cut):
        url = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1" % (
            base, int(time.time() * 1000), view, look, hair)
        if cut is not None:
            url += "&cut=%s" % cut
        path = after_dir / ("%s.png" % name)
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
            url = "%s?v=%d#view=%s&look=%s&hair=%s&shot=1" % (
                base, int(time.time() * 1000), view, look, hair)
            if cut is not None:
                url += "&cut=%s" % cut
        print("  %-26s %s" % (name, "ok" if ok else "FAILED"))
        return path if ok else None

    for name, view, look, hair, cut in SHOTS:
        shot(name, view, look, hair, cut)
    httpd.shutdown()

    compare = []
    for name, label in (("hair_plain", "hair · plain"),
                        ("hair_hash", "hair · alphaHash"),
                        ("behind_shoulder_plain", "behind shoulder · plain"),
                        ("behind_shoulder_game", "behind shoulder · game"),
                        ("face_plain", "face · plain"),
                        ("face_game", "face · game")):
        b = root / "before" / ("%s.png" % name)
        a = root / "after" / ("%s.png" % name)
        if b.is_file() and a.is_file():
            compare.append((label + " · before", str(b)))
            compare.append((label + " · after", str(a)))
    if compare:
        # Interleave before/after pairs into a 2-column sheet.
        items = []
        for i in range(0, len(compare), 2):
            items.extend(compare[i:i + 2])
        sheet(items, 2, work / "renders" / "stage5b_compare.png", cell=500)

    cutoff = []
    for name, label in (("hair_mask035", "mask cutoff 0.35"),
                        ("hair_mask050", "mask cutoff 0.50")):
        p = root / "after" / ("%s.png" % name)
        if p.is_file():
            cutoff.append((label, str(p)))
    if cutoff:
        sheet(cutoff, 2, work / "renders" / "stage5b_cutoff.png", cell=500)

    manifest = {
        "browser": browser,
        "server_root": "config.WORK",
        "profile_prefix": os.path.basename(profile),
        "shots": {name: ("renders/stage5b/after/%s.png" % name)
                  for name, _, _, _, _ in SHOTS},
        "before": {name: ("renders/stage5b/before/%s.png" % name) for name in BEFORE},
    }
    with open(work / "renders" / "stage5b_manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("manifest: %s" % (work / "renders" / "stage5b_manifest.json"))
    print("chrome profile left at: %s" % profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
