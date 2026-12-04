# `export_gui.py` — Tkinter front end

Run it with the project venv (standard library only):

```
python export_gui.py
```

It wraps `export_chapter.py`; the GUI does not duplicate any pipeline code.  It
remembers the last game folder, output folder and options in
`dump/chapters/_gui.json (not in this repo)`.

## What it does

* **Game folder** — pick or type the folder containing `EvilWithin.exe`,
  `base/` and `virtualtextures/`. `Refresh` reuses the cached discovery;
  `Re-scan packages` recomputes every package signature.
* **Build badge** — `✓ known build: retail PC build` in green, or
  `⚠ unknown build — textures unavailable` in orange. On an unknown build the
  texture option switches to Off and half/full are disabled; geometry, materials
  and validation still export.
* **Chapter table** — chapter number(s), package, title, status and the
  manifest summary (placements, unresolved models, heuristic materials,
  warnings). Ctrl-click selects several; `Select all` / `Clear` are provided.
  Status is `not exported`, `up to date`, `outdated (package changed)`,
  `outdated (game build)`, `incomplete`, or `failed`.  The package fingerprint
  is content-based (size + header/directory hash), so a copied install reports
  `up to date`.
* **Options** — textures Off/Half/Full, split by layer, fly-through,
  collision, force rebuild, output folder.
* **Disk estimate** — before a run, the selected chapters/options are summed
  from the measured sizes (chapter 6 1.62 GB, chapter 1 1.36 GB, chapter 2
  1.15 GB, chapter 8 0.80 GB at mip 1; 1.60 GB default; full is 3.8x; textures
  off 0.10 GB; fly-through +0.40 GB; collision +0.06 GB).  Free space is read
  from the output drive and the estimate turns red with a confirmation prompt
  if it will not fit.  The figure is total folder size; unchanged steps add
  nothing.
* **Batch equivalent** — the GUI runs one `export_chapter.py` per chapter;
  the CLI can do the same in one invocation with `--all --skip-uptodate`
  (see `export_chapter.md`).
* **Export** — runs each selected chapter in a subprocess, streams the log,
  updates the `[n/9] step` progress bar and the per-chapter summary.
* **Cancel after current step** — writes
  `dump/chapters/_cancel.request`; `export_chapter.py` checks it before each
  step, marks the remaining steps `cancelled`, writes the manifest/report and
  returns 3.  The current step is allowed to finish.
* **Open output folder** / **Open report.md** — Windows shell open.
* **Open in fly-through** — starts a local `ThreadingHTTPServer` bound to
  `127.0.0.1` on an ephemeral port (never `0.0.0.0`, so it is not reachable
  from the network) with `Command_console` as the root and opens
  `tew_map_export/flythrough/chapter.html?glb=…` in the browser.  The chapter
  viewer (`chapter.html`) is separate from the fileroom page: it loads the
  chapter glb, frames it, and provides orbit/pan/zoom, a top view, a light
  toggle and a wireframe toggle.  It prefers `flythrough.json` / the `_web.glb`
  (embedded); if only the full glb exists it warns that URI textures will be
  slower.  Custom output folders outside `Command_console` are refused with a
  clear message because the single local server cannot reach both the viewer
  and the glb.

## Manifest summary

After a chapter run the “Last result” panel shows:

```
Chapter 8 — A Planted Seed Will Grow
placements 2661 / 5186 records · unresolved models 0 (0 paths)
materials: 12 heuristic (of which 12 placeholder) · 30 neither VMTR
warnings 0 · status up to date · 9.1 s
reasons: placed 2661 · class 2354 · no model 7 · unresolved 0 · duplicate 8 · other 156
```

Double-clicking a chapter row shows the same summary without running anything.

## Screenshots / testing hooks

`--demo PACKAGE` selects a package and starts an export after discovery;
`--demo-force` ticks Force rebuild. `--demo-open PACKAGE` selects a package and
opens the fly-through.  They exist only to capture reproducible screenshots and
are not needed for normal use.

| file | shows |
|---|---|
| `dump/stage7/gui_mid_export3.png` | window during chapter 2 textures, step 5/9, live log |
| `dump/stage7/chrome_window2.png` | chapter 8 open in `chapter.html` (4529 meshes, 417 materials, 4.1M triangles) |

## Notes

* The GUI runs `export_chapter.py` with the same Python interpreter
  (`sys.executable`), so use the venv's `python.exe`/`pythonw.exe`.
* It never writes into `base/`, `virtualtextures/` or the save folders; outputs
  stay under the chosen output folder (default `dump/chapters/ (not in this repo)`).
* Closing the window during a run asks to cancel after the current step and
  closes when the subprocess returns.
