# TEW Character Skin Studio

Tool for extracting, rebuilding, applying and restoring Sebastian's textures.
The specification is [gui_prompt.md](gui_prompt.md); the pinned reference-script
interface is [gui_interface.md](gui_interface.md).

Status: **P0 complete** (2026-11-21). No game writes exist yet.

## Decisions

| decision | choice | why |
|---|---|---|
| toolkit | Tkinter + Pillow | zero new dependencies; the app is forms and previews, not a paint program |
| writer | the existing scripts only | one atomic, hash-verified writer per format; no second backup copy |
| backup owner | `patch_vt_pages.py` (`.b7.bak`), `patch_packages.py` (`package_backup/`) | avoids ~18 GB of duplicate copies and keeps restore semantics consistent |
| per-element payload restore | restore-by-reinstall from the backup package | the payload tool has no filtered uninstall |
| analysis | post-encode only | PSNR/alpha/seams must describe what the game samples, not the editor output |
| UI boundary | `core/`, `build/`, `apply/` import no `tkinter` | headless CLI and a cheap future toolkit swap |

## Layout

```text
scripts/run_skinstudio.py        CLI entry point
scripts/skinstudio/
  core/paths.py                  fixed locations, allowlist, tool version
  core/hashes.py                 sha256 file/bytes
  core/pristine.py               pristine vs ours vs foreign
  core/ledger.py                 state.json, atomic save, schema guard
  core/preflight.py              root/exe/running/disk checks
  apply/scripts.py               the only subprocess runner
  cli.py                         status, pin, check-interface, doctor, selftest
  selftest.py                    P0 checks (temp dirs, injected values)
```

## State

- Ledger: `dump/texture_import/skinstudio/state.json`. Advisory; disk hashes
  win. Schema 1.
- Interface pin: `dump/texture_import/skinstudio/interface.json` plus the
  generated `docs/gui_interface.md`. `check-interface` exits non-zero on drift.
- Pristine ledgers: `dump/texture_import/package_original_sha256.json` (21
  packages) and atlas `b24681fc...`.

## Why pristine matters

Both patch scripts back up *whatever is on disk* and record it as the
original. With a third-party mod installed, "restore" would restore that mod.
`core/pristine.py` classifies every target as `pristine`, `ours`, `foreign` or
`absent`, and apply must refuse foreign targets instead of adopting them.

## Commands

```text
.venv\Scripts\python scripts\run_skinstudio.py selftest
.venv\Scripts\python scripts\run_skinstudio.py status [--hash]
.venv\Scripts\python scripts\run_skinstudio.py pin
.venv\Scripts\python scripts\run_skinstudio.py check-interface
.venv\Scripts\python scripts\run_skinstudio.py doctor
```

`status --hash` on a stock install reports:

```text
atlas     : b24681fc6a601147  pristine
packages  : pristine 21
```

`doctor` reports the peak apply requirement: 18.4 GB (10.5 GB atlas triple +
7.9 GB package backups).

## P0 checks

`selftest` runs six checks: hashing round-trip, ledger round-trip and schema
refusal, pristine classification, preflight (clean / running / disk / wrong
exe), read-only refusal of `install`/`uninstall`, and headless import with no
`tkinter`.

## Next (P1: extraction)

1. `core/discovery.py`: scan packages and `*.vmtr`, emit the element table
   (route, resource, rect, size, pages, copies).
2. `extract/bimage.py`: route A top-mip decode to RGBA PNG + `extract.json`.
3. `extract/atlas.py`: rect mip-0 decode via `vt_rect_planes.py`, stitched,
   plus `on_black.png` and the alpha mask.
4. Cache decoded rects; a 3840^2 mip-0 decode is 1,024 page decodes.
5. Acceptance: clothes 3840^2, head 1920^2, extract hashes match
   `extract.json`; nothing written to the game.
