# Texture import: patch the clothes decl inside the packages (agent prompt)

Written 2026-11-17. Follows `claude/texture_import_bimage_checkpoint2.md`.

## Where we are
- The six clothes `.bimage` files (tinted and real sets) are built and validated.
- Loose-file test in the real install (`<GAME_ROOT>`), done with `tew_addfiles.py`: six loose textures plus a loose `pl00_clothes_c_ng.decl` with `usevirtualmapping 0`. Result: **clothes unchanged**. This matches the static reading: in production mode the packaged decl wins over a loose one.
- The loose textures are still installed (manifest `dump\texture_import\clothes\manifests\addfiles_20261117_140616.json`). They are harmless, and the next test needs them.
- The sandbox copy can't be launched, so tests run in the real install. Every change has to be reversible by exact file restore.

The fenced block is the prompt for the agent.

````markdown
# Texture import, stage 3: get the edited clothes decl loaded from the packages

## Background
Repo `Command_console\tew_texture_import\` (README, docs/bimage_format.md, docs/bimage_assets.md,
docs/console_tools_check.md). Package reader: `tew_map_export` / `tew_character_export` (read-only references).
Originals: `dump\texture_import\clothes\original\pl00_clothes_c_ng.decl` (from an_emergency_call #3334) and
`pl00_clothes_damage_c_ng.decl`.

The only change we want in a package: in the decl entry `generated/decls/material/characters/pl/pl0000/model/
texture/pl00_clothes_c_ng.decl`, change `usevirtualmapping\t1.000000` to `usevirtualmapping\t0.000000`.
The six loose textures are already installed and stay as they are. The loader takes unshipped names from loose
files.

The loose decl test failed (clothes unchanged), so the decl must change inside the package(s).

## Rules
- The sandbox can't be launched; tests run in the real install `<GAME_ROOT>`. You may write
  to it ONLY through an install script that: checks the exe build; copies each original package to
  `dump\texture_import\package_backup\` with sha256 before replacing it; writes patched packages to a temp
  name and then swaps them in; logs everything in a manifest; and has an `uninstall` that restores each original
  byte-for-byte (sha256 check) and refuses if the installed file is not the one it wrote. Dry run first.
- Never touch the other install (`TheEvilWithin_old`) or the save/profile folders. The user backs up the profile.
- No third-party binaries; venv only; neutral author; no deleting user files outside your own manifest.

## A. Which copy of the decl the engine uses (offline)
1. List every package that contains this decl entry (expected 20–21), with entry index, stored/raw size and
   whether the bytes are identical.
2. Static analysis (REA MCP): when the same resource name exists in several loaded packages, which one is
   used? Look at package mount/load order (startup list, per-map list, common/shared packages, DLC), the
   lookup in `package_lookup`, and whether decls are parsed once at startup or per map. Say which package(s)
   are loaded when a chapter-6 save starts and which copy wins.
3. If the static answer isn't conclusive, the plan is to patch every package that holds the entry.

## B. Package format for writing (offline)
1. Document the `.tangoresource` layout the patch touches: header, entry table (offset, stored size, raw size,
   compression flag, any hash or checksum per entry or per file), name pool, data alignment.
2. Find out whether anything is validated on load (entry hash, file checksum, size table, signature). Use static
   analysis of the reader and say what you found.
3. Choose the least invasive patch, in this order:
   (a) **in-place**: the edited text is the same length (`1.000000` → `0.000000`). If the entry is stored
       uncompressed, or recompresses to a size that fits the old slot, write it in place and touch nothing
       else. Report whether this applies.
   (b) **append and repoint**: write the new entry at the end of the file and update its table entry only.
   (c) a full rebuild, only if (a) and (b) are impossible.
4. Verify offline: the patched package parses with our reader; the decl entry reads back as the edited text;
   every other entry is byte-identical to the original.

**Checkpoint 1:** stop and report A and B (which packages, the method, any checksums, the size of each file
to back up).

## C. Install script and test sheet (after approval)
1. `scripts/patch_packages.py install|status|uninstall`, following the rules above, plus `--dry-run`.
   Patch only the packages from A.
2. A one-page test sheet: install → launch → load a save with Sebastian in his normal outfit → screenshot;
   what to look for (tinted set = red clothes); and the uninstall step. Include the optional console check:
   `findImageInMaterial characters/pl/pl0000/model/texture/pl00_clothes_c_ng`, and the `qconsole.log` search
   for `Loose file missing from package` with `pl0000_Clothes`.
3. Expected results and what each means: red (works) / unchanged (wrong copy patched, or decl cached
   elsewhere) / broken shading (decl loaded; shader or texture issue).

**Checkpoint 2:** commit, docs, leftovers, stop.
````
