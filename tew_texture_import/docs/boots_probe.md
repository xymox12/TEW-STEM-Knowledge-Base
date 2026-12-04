# Boots probe, stage 1 (TEX-OI-54, route a)

Solid-colour test of Sebastian's boots only. Chapter 5. Design and evidence:
`docs/shoes_findings.md` (route a, test T1).

## What it changes (all backed up, uninstall restores)

1. `inner_recesses.tangoresource`: `pl0000_ng` boot draws and boot submesh record
   point at `pl0000_shoes_c_ng` (five same-length swaps, each old string checked first).
2. Loose decl `base\generated\decls\...\pl0000_shoes_c_ng.decl`: stock tools decl with the
   plain `lppalbedocharacterwithspec_onlyvmtrs` program.
3. `common.tangoresource`: plain `lppalbedocharacterwithspec_onlyvmtrs.pd3d` replaced by a
   single-output solid-colour shader (default magenta).

Not touched: the exe, belt/holster/buttons (keep `pl0000_tools_c_ng`), other characters,
the atlas.

## Run (game closed)

```
. .\env.ps1
cd tew_texture_import
.venv\Scripts\python scripts\boots_probe.py check
.venv\Scripts\python scripts\boots_probe.py apply
```

Then start the game. At the main menu: `.\stem loose_mode`. Load chapter 5.

Check: boots magenta? Belt, holster, buttons, and other characters' leather still stock?

Undo (game closed): `.venv\Scripts\python scripts\boots_probe.py uninstall`

Status: `.venv\Scripts\python scripts\boots_probe.py status`

Tests (no game): `.venv\Scripts\python tests\test_boots_probe.py`

## Results log

| Date | Step | Result |
|---|---|---|
| 2026-12-01 | Script written, pure checks pass (5/5) | not run on the game yet |
| 2026-12-01 | First apply on the live install, with earlier hair/clothes STEM tests still installed | Boots magenta; other items did not change. Loose decl served with and without loose_mode. Hair and clothes magenta came from STEM's earlier tests, not this probe. |
| 2026-12-01 | STEM uninstall (atlas, packages, loose hair) then fresh apply on stock | Boots magenta on a fresh run; hair, clothes and belt stock. Records TEX-OI-54 stage 1 PASS (probe only). |

Open point: the loose decl was served without `loose_mode enable` on the first run, so loose serving may already be on in this install. Not yet explained. Check before relying on the decl route in a ship build.
