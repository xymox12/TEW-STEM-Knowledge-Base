# reference_code/

Copies of the source files that implement the parts of the rebuild that cannot be written from the KB text alone. Copied with `cp -p` on 2026-11-17. Nothing else from the repos is copied. The repos stay the working copies; these files are a reference snapshot at the commit listed.

| File here | Origin path (under `Command_console`) | Commit | What it implements | KB step that depends on it |
|---|---|---|---|---|
| `vt_extract.py` | `tew_map_export/scripts/vt_extract.py` | 7a2b71e (`git log -1 -- scripts/vt_extract.py`) | Record scan of `.pages` (`scan_pages`), index cache, rect to page range, decode driver, crop, mosaic, diffuse and normal channel formulas, output names (`safe_name`, `unique_names`) | map guide step 8; character guide steps 1 and 7; `formats/virtual_textures.md` s.9 |
| `tew_page_emu.py` | `tew_map_export/scripts/tew_page_emu.py` | 7a2b71e (`git log -1 -- scripts/tew_page_emu.py`) | Unicorn wrapper that maps `EvilWithin.exe` (pefile), stubs imports (only memset, memcpy, memmove emulated), runs the static initialisers, calls the game's JPEG-XR page routine at `0x1402DD2C0` after the header swap at `0x1402D9060`, returns 0x60000 bytes | as above (the B1 blocker) |
| `character_viewer_index.html` | `tew_character_export/viewer/index.html` (the file is named `index.html` in the repo) | fafce9d (`git log -1 -- viewer/index.html`) | Pose viewer: Three.js scene, key, rim, fill, hemisphere and top light constants, ACES tone mapping, look presets, grade shader, bloom, hinge preset buttons, `applyPose` | character guide step 11; `pipelines/character_export.md` s.17.9 (B4) |

## Build dependence and rebuild prerequisites (2026-11-24, review)

- `tew_page_emu.py` hard-codes exe addresses (`0x1402DD2C0`, `0x1402D9060`) that are valid only for the retail build: Epic `EvilWithin.exe`, 39,395,328 bytes, sha256 prefix `6310988039db` (map_export.md header, paths.md). On another build the emulated page decoder cannot be trusted and textures are skipped by the exporter.
- The exporter source is not in the KB: only the three files above are copied. Prerequisites and the commands the KB records are in the "Prerequisites and quick start" blocks of [pipelines/map_export_rebuild.md](../pipelines/map_export_rebuild.md) and [pipelines/character_export_rebuild.md](../pipelines/character_export_rebuild.md).

## Not copied, and why

- `EvilWithin.exe` (game root, `$CC/..`): needed at run time by `tew_page_emu.py` (`Emu(exe_path)`). It is game data, not in the KB. A rebuilder needs their own install.
- `unicorn`, `pefile`, `numpy`, `pillow` (Python packages, `tew_map_export/requirements.txt`).
- `tew_map_export/flythrough/map_lights.js`: the map viewer's light code. The cold-read report lists no blocker for it, so it is not copied. The map light formulas are in `formats/lights.md` s.5 and s.8.
- `pages_emu/` at the `Command_console` root: an older copy that differs from the repo copies (`tew_page_emu.py` 7330 bytes vs 7438). Do not use it.

## Notes

- `character_viewer_index.html` is the same name as the map viewer `index.html`. It is renamed here so the two do not collide.
- The viewer loads `./env/saveroom_main_*.png` and `./lib/` from its own folder. Those are not copied.
