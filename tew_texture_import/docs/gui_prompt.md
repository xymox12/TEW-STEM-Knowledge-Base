# Standalone prompt: "TEW Character Skin Studio" GUI

Paste everything below the line into a fresh agent session. It is
self-contained: environment, domain facts, requirements, safety rules,
acceptance tests, and the reference commands it must reuse.

---

## Task

Build a Windows desktop GUI ("TEW Character Skin Studio") that lets a user
extract, edit, rebuild and install **player-character textures** for
*The Evil Within* (Epic, id Tech 5 "Tango"), and restore the game files to
their original state at any time.

Work inside the existing repository
`tew_texture_import`.
That repo already contains a tested Python implementation of every low-level
operation. **Wrap and reuse it; do not reimplement encoders or container
formats.** Your job is orchestration, validation, UI, and safety.

Write code, docs and commit messages in ASCII only. Keep the existing
style: small focused modules under `scripts/`, docs under `docs/`, tests as
plain Python scripts.

---

## Scope: v1

**In scope**

- Route A payloads: `pl0010_hair_c_ng`, `pl0010_beard_c_ng` (and the
  hair normal/spec, read-only reference in v1).
- Route B, the six rects in the **common** atlas only: clothes, head,
  shoes/leather harness (`tools`), damage, hands, eye colour.
- Extract, rebuild, apply, restore, all for the above.

**Out of scope (v2, listed at the end)**

- Per-chapter atlases: badge/buckles (`pl0000_tools_metal_c_ng`) and leg rope
  (`pl00_leg_rope_c_ng`), including the smaller 480x240 `pl5100` variants.
- Editing normal/spec/mask maps; non-player characters; mesh, decl or shader
  changes.

This keeps v1 to two files classes (packages + one atlas) and means **no
change to the existing installer gate** is needed: v1 only ever writes
`virtualtextures\common_vmtr.pages` and `base\*.tangoresource`.

---

## Environment (verified facts)

```text
Game root (read/write, user-run):  <GAME_ROOT>
EvilWithin.exe sha256:             6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db
Python venv:                       tew_texture_import\.venv
Packages:                          <GAME_ROOT>\base\*.tangoresource   (29 files)
Virtual textures:                  <GAME_ROOT>\virtualtextures\*_vmtr.pages (+ .vmtr)
Work/scratch root:                 <COMMAND_CONSOLE>\dump\texture_import
Backups live under that work root (existing convention: package_backup/, *.b7.bak)

Pristine hash ledgers (use these to detect a foreign mod):
  dump/texture_import/package_original_sha256.json   21 packages, package/old_sha256/real_sha256
  original atlas sha256 b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00
```

Installed Python packages already available: numpy, Pillow, Unicorn (the
atlas page decoder is emulated with Unicorn). **Add no new dependencies.**

GUI toolkit: **Tkinter** (stdlib, 8.6.15 verified on this interpreter) with
Pillow/`ImageTk` for previews. Requirements for the Tk build:

- call `ctypes.windll.shcore.SetProcessDpiAwareness(1)` before creating the
  root window, then set `tk scaling` from the monitor DPI;
- keep every UI import inside `scripts/skinstudio/ui/` so `core/`, `build/`
  and `apply/` stay importable headless;
- render previews by downscaling with Pillow once per zoom level (never
  upscale the full 3840^2 sheet in the canvas), and debounce the resize;
- drive long jobs from a worker thread and marshal progress to the UI with
  `root.after()`; no widget access off the main thread.

If interactive zoom/pan later proves inadequate, PySide6 may replace `ui/`
only; do not change `core/`, `build/` or `apply/` for that. Record whichever
toolkit is in use in `docs/gui.md`.

The game must not be running while files are written. Detect
`EvilWithin.exe` and refuse.

---

## Domain model (this is the part that is easy to get wrong)

The player character uses **two different delivery routes**. Every element
belongs to exactly one.

### Route A: package payload

A single `.bimage` entry inside 21 of the 29 `.tangoresource` packages. The
entry is replaced in place (or inserted) in every package that contains it.
No `.vmtr` change, no decl change.

```text
pl0010_hair_c_ng        2048x2048 BC3  10 mips   21 copies
pl0010_beard_c_ng       2048x2048 BC3  10 mips   21 copies
pl0010_hair_n_ng        2048x2048 BC1  10 mips   normal (not yet edited)
pl0010_hair_s_ng        2048x2048 BC1  10 mips   specular (not yet edited)
pl0010_eyelash_c_ng      512x512  BC3   8 mips
```

### Route B: virtual-texture atlas

The diffuse lives in a page atlas; the material stays virtual and samples the
atlas. Pixels are changed by re-encoding the **diffuse segment** of each page
record and repacking the atlas (all record links and child sizes rewritten).

**The atlas file is replaced as a whole.** Installing one rect alone destroys
every other modded rect in that atlas. All rects must be repacked in one
operation, from the original file.

Common atlas (`virtualtextures\common_vmtr.pages`):

| element | material | rect `x,y,w,h` | pages |
|---|---|---|---|
| clothes | `pl00_clothes_c_ng` | `26880,26880,3840,3840` | 1366 |
| head | `pl0000_head_c_ng` | `28800,24960,1920,1920` | 343 |
| shoes + leather harness | `pl0000_tools_c_ng` | `23040,26880,1920,1920` | 343 |
| damage/blood | `pl0000_damage_c_ng` | `26880,24960,1920,1920` | 343 |
| hands | `hand_c_ng` | `28800,23040,1920,1920` | 343 |
| eye colour | `pl00_eye_c_ng` | `27840,24000,960,960` | 88 |

Per-chapter atlases (badge/buckles `pl0000_tools_metal_c_ng`, leg rope
`pl00_leg_rope_c_ng`) are **out of scope for v1**; see "Deferred to v2".
Discovery should still list them as read-only rows with a "not supported in
v1" badge so the inventory is complete and nothing looks missing.

### Overlaps

All six common rects share the mip-6 `(3,3)` record. Head, damage, hands and
eye also share mip-5 `(7,6)`. A combined install must use deterministic
first-pair-wins skipping ("allow overlap"): 6 rects = 2,826 candidate
records, 8 skipped, 2,818 replaced. Verify counts with `vt_page_builder.pages`.

### Known-good regression values

Use these as automated tests. Do not ship if they differ.

```text
original common atlas        b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00
                            3,547,940,032 B
clothes-only atlas           739707550cfe3726...  +6,205,760 B
clothes + head atlas         67a1f57f8fb25fe2...  3,556,518,656 B (+8,578,624), 1,692 records
original hair payload        a8c34feba351a660...  comp 2,905,132
hair colour payload          b86166a1dbd36b72...  comp 2,799,786
hair fine alpha 0.35         fa596020ab817486...  comp 1,848,468
hair fine alpha 0.25         fd7092efe83368d1...  comp 1,846,121
original beard payload       a4a12a40c2a0d50c...  comp 1,146,698
beard grey payload           7358d9ffa22d3080...  comp 672,125
```

---

## Reference implementation (call these)

Never re-encode JXR/BCn yourself; `jxrlib`/`imagecodecs` cannot produce a
bitstream this decoder accepts. The working encoder is in
`scripts/tew_page_encoder.py` and `scripts/bimage_writer.py`.

| script | role | key interface |
|---|---|---|
| `scripts/patch_vt_pages.py` | atlas repack, install, uninstall, status | `install --pair X,Y,W,H=DIR ... --qp 100 --allow-overlap [--dry-run] [--sandbox]`, `uninstall`, `status`, `self-test`; `--atlas`, `--manifest` |
| `scripts/make_b7_tiles.py` | build per-page tiles from a PNG | `--source PNG --atlas ORIGINAL --rect X,Y,W,H --out DIR --qp 100` |
| `scripts/verify_b7_atlas.py` | independent atlas verification | `--original ORIG --patched NEW --pair ...`, checks records/links/slots/seams |
| `scripts/vt_page_builder.py` | rect/page math, mips, YCoCg | library |
| `scripts/vt_rect_planes.py` | decode a rect to PNG previews | `--atlas NAME --rect ... --mip 0 --out DIR` |
| `scripts/patch_packages.py` | payload install/uninstall/status/self-test | `install --replace-bimage PATH --payload FILE [--stack] [--dry-run]`, `uninstall`, `status`, `self-test` |
| `scripts/make_hair_from_image.py` | build a BC3 payload from a PNG | `--image PNG --alpha {shipped,new,binarize} [--alpha-threshold] [--beard\|--resource] [--source PKG] --out DIR` |
| `scripts/bimage_source.py` | extract a `.bimage` to PNG; recolour to grey | `extract --resource PATH --source PKG --out DIR`, `grey --image PNG --out PNG` |
| `scripts/index_game.py` | parse `.vmtr` | `parse_vmtr(path) -> {name: {x,y,w,h,flags,hash}}` |

Hard-won invariants that must survive the port:

1. `--stack` only layers a payload on top of an already-installed payload of
   the same resource. A fresh install must not use it.
2. Never use `--pad-to-old`.
3. Package deflate streams must use `Z_SYNC_FLUSH`, not `Z_FINISH`
   (the `Z_FINISH` stream stalls the shared background inflater).
4. `--atlas` for tile building is a *border source* and is only read. After an
   uninstall the `.b7.bak` is gone; use the live stock atlas instead.
5. The atlas decoder is emulated, so decoding a 3840^2 mip is slow; cache
   results and run extraction in a worker thread with progress.
6. The non-virtual decl route (variants b1..b8f) is **load-only** and must not
   be offered as a texture route.
7. Loose-file / dev mode does not render texture overrides; do not offer it.

---

## Interface contract (do this first, in P0)

The GUI calls four external scripts. Their command lines are the API, so
pin them before writing anything else:

```text
patch_vt_pages.py, make_b7_tiles.py, verify_b7_atlas.py, patch_packages.py
(plus make_hair_from_image.py, bimage_source.py, vt_rect_planes.py, index_game.py)
```

- Capture each script's `--help` text and file sha256 into
  `docs/gui_interface.md` and `dump/texture_import/skinstudio/interface.json`.
- Add a `check-interface` command that reports drift (help text or sha
  changed) before any apply.
- If a script must change during the build, update the pin in the same
  commit and note the change in `docs/gui.md`.
- The GUI must pass arguments exactly as documented here; no shell
  string building, one argv list per call.

---

## Functional requirements

### 1. Extract

- Discover player-character resources by scanning packages and `.vmtr` files;
  do not hardcode only the rows above. Expose the v1 elements as editable and
  list everything else read-only with a scope badge.
- Produce an extraction folder per element:
  `...\<element>\original\*.png` plus `extract.json` with resource path,
  route, rect, size, codec, mip count, page count, sha256, and the package
  copies found.
- Route A: decode the top mip to an RGBA PNG (shape preserved).
- Route B: decode the rect at mip 0 into a full-size RGBA PNG (clothes 3840^2,
  head/tools/damage/hands 1920^2, eye 960^2). Also emit `on_black.png` and the
  alpha mask.
- Also export the sibling maps for context (normal, spec, sss mask,
  materialmap, decl texture-key map) as read-only references, clearly marked
  "not editable in v1".
- Extraction must be resumable and must never write to the game.

### 2. Import / rebuild

- Accept PNG (and TGA) edited by the user; validate size and mode against the
  extraction manifest. Offer explicit power-of-two resize with a warning.
- Route A: build the payload; expose alpha policy
  (`shipped` / `new` / `binarize` + threshold) and show the predicted alpha
  coverage versus the original before applying.
- Route B: build tiles for every enabled rect, then repack **all enabled
  rects of that atlas in one operation**.
- "Rebuild character" = build all enabled elements and produce a single
  install plan; nothing is written until the user confirms the plan.

### 2b. Analysis: post-encode only

Photoshop already shows the editor output. The GUI's unique value is showing
what the **encoder, the mip chain and the game's alpha test** will actually
sample, so every number must come from the built data, never from the source
PNG.

- Metrics are computed by decoding the built payload / encoded tiles (or the
  installed file) and comparing them with the decoded original:
  - payloads: RGB PSNR and max channel diff over texels that survive the alpha
    test, per mip 0..N;
  - alpha: percentage of hard alpha, and coverage as a fraction of texels
    passing the 0.9 test, versus the original;
  - atlas rects: slot-1 PSNR, max diff, and the page-seam step, taken from
    `verify_b7_atlas.py` (do not reimplement its checks in the UI).
- Provide a per-mip preview (mip 0, 1, 3, last) so distant/coarse behaviour is
  visible; a mip-0-only preview hides the degradation that shows up in game.
- The pre-encode image is shown only as a plain A/B picture, labelled
  "editor output, not what the game samples". No quality score is attached
  to it, and no metric may be computed from it.
- Anchor values for tests: hair pristine RGB 35/29/27, alpha 73.3% hard,
  59.0% coverage; hair colour build RGB 101/95/90, pristine alpha; clothes
  slot-1 mean 53.42 dB, max diff 29.

### 3. Apply

The GUI is a **planner and a ledger, not a writer.** It must not copy, swap or
back up game files itself; the owning script already does that atomically and
verifies it. The GUI invokes the script and records what happened.

- Present one plan: elements, files touched, bytes before/after, the backups
  the scripts will create, peak free space required, expected post-hashes,
  included/excluded elements.
- Build everything first: payloads, tiles, and a `--sandbox` atlas repack.
  Parse the dry-run/sandbox output, then show the plan. Nothing is written to
  the game until the user confirms.
- Apply in a fixed order so failures are cheap: package payloads
  (`patch_packages.py install`, seconds), then the atlas
  (`patch_vt_pages.py install`, minutes for 3.5 GB).
- If a step fails, stop. Do not attempt an ad-hoc repair. Offer "roll back
  this session", which runs the *scripts'* restore paths for whatever already
  succeeded, in reverse order.
- Stream the subprocess output into a collapsible log panel and keep a
  progress indicator; the atlas write is tens of seconds to minutes.
- Finish with a report: per-file before/after hashes, script manifest paths,
  elapsed time, and the exact commands used (copyable).

### 4. Backup and restore

**Backups are owned by the scripts. Never make a second copy.**

| target | backup | owner |
|---|---|---|
| `common_vmtr.pages` | `common_vmtr.pages.b7.bak` | `patch_vt_pages.py` |
| 21 `*.tangoresource` | `dump/texture_import/package_backup/*` | `patch_packages.py` |

The GUI keeps a ledger at
`dump/texture_import/skinstudio/state.json`: tool version, game root, exe
sha, timestamp, and per element the resource/rect, the script manifest path,
original/patched/payload hashes and the backup path. Version it and refuse
unknown versions. The ledger is advisory: hashes on disk win.

- "Show what is installed" = read both script manifests plus the ledger, then
  confirm against the files.
- Restore the atlas: `patch_vt_pages.py uninstall` (per-atlas manifest).
- Restore all payloads: `patch_packages.py uninstall`.
- Restore **one** payload element: the payload tool has no per-element
  uninstall, so read that element's original entry from the backup package
  recorded in the manifest and install it with `--stack`
  (restore-by-reinstall). If the backup package or the original hash is
  missing, refuse and say which is missing.
- Restore only proceeds when the current file matches what the tool wrote; the
  scripts enforce this, so surface their refusal verbatim instead of working
  around it.
- After restore, re-hash every file and report any mismatch or leftover.
- Never delete the last backup automatically; cleanup is explicit and shows
  the freed space. Note that deleting the atlas backup makes the tool unable
  to restore that atlas later.

### 5. Guard rails (explicitly required)

- Refuse to modify anything if `EvilWithin.exe` is running.
- Verify game root against an allowlist and the exe sha256; refuse otherwise,
  with the observed values shown.
- **Refuse to apply when something is already installed.** Detect by ledger
  *and* by hashing the targets. The scripts will otherwise adopt whatever is
  on disk as the "original" backup, which would make restore return a foreign
  mod instead of vanilla. Use the pristine ledgers:
  `dump/texture_import/package_original_sha256.json` (21 packages) and the
  known atlas original `b24681fc...`. If a target matches neither the pristine
  hash nor a file this tool wrote, stop and explain, with the observed and
  expected hashes and a one-click "restore vanilla first" (Steam verify
  instructions). Do not proceed.
- Detect the specific footgun: "clothes+head installed, user now installs a
  clothes-only atlas" -> block with a one-click "rebuild all enabled rects".
- Detect inconsistent state (ledger says installed but hashes say original, or
  the reverse) and offer a repair that only rewrites the ledger after explicit
  confirmation.
- Preflight disk space and show the **peak**, not the sum of the final sizes:
  an atlas install holds original + `.b7.bak` + temp at once
  (3 x 3.5 GB = 10.5 GB), and the package backups persist (8.1 GB), so a full
  first install needs about 19 GB free. Refuse before any write if short.
- Never write outside the game root and the work root.
- Kill switch: `--read-only` mode that disables all apply/restore buttons for
  demos and for CI.
- No network access, no telemetry, no auto-update.

### 6. Nice to have (build if time allows)

- Element tree with badges: `original` / `edited` / `built` / `installed` /
  `stale`.
- Toggle per element and per rect; presets ("hair only", "full character").
- Side-by-side zoom/split view with the game's UV layout guides.
- Export a Markdown session report (what was extracted, built, applied,
  restored, with hashes) for the knowledge base.
- CLI parity for every GUI action (headless use and scripting).
- Remember window layout and last folders; do not remember the game root
  silently.
- Localisation-ready strings; no hardcoded English in layouts.

---

## Architecture

```text
scripts/
  skinstudio/
    core/        ledger.py (state.json), hashes.py, pristine.py, preflight.py
    extract/     bimage.py (route A), atlas.py (route B), discovery.py
    build/       payload.py, tiles.py, plan.py
    apply/       scripts.py (subprocess runner), apply.py, restore.py
    ui/          main_window.py, element_tree.py, preview.py, plan_dialog.py
    cli.py       same actions as the UI
  run_skinstudio.pyw     GUI entry point
  run_skinstudio.py      CLI entry point
```

Rules:

- `core` and `build` must never write game files. `apply` writes nothing
  either: it invokes `patch_vt_pages.py` / `patch_packages.py` and records the
  result. There is exactly one writer per file format, and it is the existing
  script.
- The GUI must never create its own `.bak`, never rename or replace a game
  file, and never delete a script backup.
- Everything is driven by the extraction manifest and the ledger; no hidden
  global state.
- Long operations run off the UI thread and cancel cleanly (cancel between
  script invocations; never kill a script mid-write).
- Every subprocess call goes through one wrapper that captures stdout/stderr,
  exit code and duration, logs it, and surfaces non-zero exits verbatim.

---

## Acceptance tests (must pass before calling it done)

Run against sandbox copies, never the retail install.

1. Extract clothes and head from the original atlas; sizes 3840^2 / 1920^2;
   `extract.json` hashes match the atlas record hashes.
2. Rebuild clothes from its extracted PNG, verify with
   `verify_b7_atlas.py`: slot 1 PSNR > 50 dB, slots 0/2/3/4/5 byte-identical,
   unrelated records identical.
3. Combined clothes + head repack from the original reproduces
   `67a1f57f8fb25fe2...`, 3,556,518,656 B, 1,692 records.
3b. A six-rect plan (clothes, head, tools, damage, hands, eye) reports 2,826
   candidate records and 2,818 replacements, and the same rect order always
   produces the same skip set.
4. Rebuild the hair colour payload from the pristine backup and the project's
   hair source PNG -> `b86166a1dbd36b72...`.
5. Build the beard payload -> `7358d9ffa22d3080...`, alpha bit-exact.
6. Install then restore on a sandbox copy: every file byte-identical to the
   original, ledger reports clean, and no second `.bak` was created.
7. Install twice: second attempt is refused with an actionable message (the
   scripts' own refusal must reach the user unchanged).
8. Interrupt between two script invocations: the first is complete and
   verifiable, the second never started, ledger consistent, "roll back this
   session" restores the first.
9. Restore with a tampered target: refused, backup untouched, log explains.
9b. Foreign mod present (target hash not in the pristine ledger): apply is
   refused before any write, and no backup is created from the foreign file.
9c. Per-element payload restore: restore the hair only from the backup
   package; the beard stays modded, hashes as expected.
10. Attempt apply with `EvilWithin.exe` "running" (mock): refused.
11. Attempt apply with a wrong exe sha: refused.
12. Disk-full preflight: refused before any write.
13. Headless import: `core/`, `build/` and `apply/` import and run their
    self-checks without creating a Tk root (no `tkinter` import in those
    packages), so the CLI entry point works on a machine with no display.
14. Metrics are post-encode: build a payload from a flat-colour PNG whose
    encoded result is known to differ, and check the reported PSNR equals a
    fresh decode of the built file, not the PNG. Changing only the encoder QP
    must change the reported number.
15. Alpha reporting is measured after binarisation: the 0.35 fine build
    reports 100% hard alpha and 54.0% coverage; the pristine hair reports
    73.3% hard and 59.0% coverage.
16. Per-mip preview and metrics differ across mips for a detailed sheet
    (mip 0 != mip 3), and the seam step matches `verify_b7_atlas.py`.

---

## Non-goals

- No new texture format support, no normal/spec editing (v1 shows them
  read-only), no mesh editing, no animation, no shader/decl edits.
- No per-chapter atlases (badge/buckles, leg rope) in v1; see below.
- No support for non-player characters in v1 (keep discovery generic but the
  UI scoped to the player).
- No bypassing the game's alpha test; no attempt to fake soft alpha.
- No change to the `--pad-to-old`, production or loose-file paths.

---

## Deferred to v2

Keep the data model open for these; do not build them in v1.

| element | material | rect size | copies |
|---|---|---|---|
| badge/buckles | `pl0000_tools_metal_c_ng` | 960x480 | 23 atlases |
| badge/buckles (small variant) | `pl0000_tools_metal_c_ng` under `pl5100` | 480x240 | 3 atlases |
| leg rope | `pl00_leg_rope_c_ng` | 960x480 | 14 atlases |

Each chapter has a different rect, so v2 needs: rect discovery per
`*_vmtr.vmtr`, one manifest and one backup per atlas, a grouped-by-size
element tree (a 960x480 image must never be pushed into a 480x240 rect), and a
one-line relaxation of the `cmd_install` gate in `patch_vt_pages.py` so it
accepts `virtualtextures\*_vmtr.pages` under the allowed root. Chapter 5
(`Inner_Recesses`) uses `15360,10080` for metal and `16320,9600` for rope as
reference values.

---

## Deliverables

1. Working GUI with the five behaviours above, plus the CLI parity entry.
2. `docs/gui.md`: architecture, data model, state machine, screenshots or
   ASCII mockups, and the exact commands it runs.
3. `docs/gui_prompt_tests.md` or a test script covering the acceptance list.
4. A short `README` section: install, first run, where backups go, how to
   restore everything by hand if the tool is unavailable.
5. Commits in the existing style, one logical change each.

## Working agreement

- Do not run a real install during development; use `--sandbox` and copies.
- Do not touch `<GAME_ROOT>` while building the tool.
- v1 should need **no change** to the existing scripts: it writes only
  `common_vmtr.pages` and `base\*.tangoresource`, both already supported. If a
  change turns out to be unavoidable, make it the smallest possible one, keep
  the old behaviour as the default, and add a test.
- Record every surprise in `docs/gui.md`.
