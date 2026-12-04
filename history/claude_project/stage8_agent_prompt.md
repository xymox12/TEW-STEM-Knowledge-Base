# Stage 8: map follow-ups (vegetation, unresolved models, placeholder materials)

Context: stage 7 is complete (commit `eaeaad5`). `export_chapter.py --all` exports all 14 packages / 15 chapters; every glb validates. Read README §3a, §10, `docs/export_chapter.md` and `docs/export_gui.md` first. This stage closes the remaining visible gaps in the map export. Work in `Command_console\tew_map_export\`; outputs go under `Command_console\dump\`.

## Rules (unchanged)
- Never run `EvilWithin.exe`. Don't modify the game install or the save folders.
- No third-party binary downloads or external modding tools (no Wraith).
- Python packages go into the PyCharm project venv only, never the global Python.
- Don't delete user files; leave leftovers under `dump\` and list them. A pipeline removing its own exact intermediate file is fine.
- Repo: code and docs only; everything extracted is git-ignored. No personal names, user names or user paths in files or commit metadata (author `tew_map_export <tew_map_export@localhost>`). README must say how to regenerate everything.
- Leave `flythrough/serve.bat` alone (the user's own change).
- Delegate bulk or mechanical work (surveys, table-building, doc updates) to a cheaper model (Haiku, or Sonnet) where possible.
- STOP at each checkpoint and wait for the user.

## Part A: vegetation (highest priority)
`the_cruelest_intentions` has 10,980 `tngVegetationEntity` records (52% of the chapter) that are currently classed as non-render, so its foliage is missing.
1. Count `tngVegetationEntity` (and any other vegetation or instancing classes) in all 14 packages.
2. Decode the record: which spawnargs or fields give the model, the instance transforms (inline, or a separate resource?), density or LOD, and the material. Compare against the existing foliage texture work (`extract_foliage_tex.py`).
3. Place them in the chapter 9 glb (use `EXT_mesh_gpu_instancing` if the count is large; say what you chose and why), and keep them in a separate layer or node group so they can be turned off.
4. Report before and after for chapter 9: placements, glb size, a top view and a ground-level render of a foliage-heavy area. Explain the pale-blue shards and green triangles seen in the earlier chapter 9 render if this resolves them.

**Checkpoint A:** stop and report.

## Part B: unresolved models (15 paths, 45 records)
The recurring ones are `bg/bg0059.md6`, `zz/zz7002.md6` and `bg/test_phys_rope.md6`; the others are `exp_liquid_00.lwo`, `tr/tr0017b.md6`, `bg/bg0260.md6`, `em/em1001.md6` and `em/em1002.md6`.
1. For each path, search **every** package (including shared or common packages, not only map packages) for any resource with that stem under any prefix (`generated/models/`, `generated/nextgen/`, LOD suffixes, `_ng`).
2. Classify each one as: found elsewhere (fix the resolver), genuinely absent from the retail build (document it), or a test/debug asset (exclude it deliberately and say so in the manifest).
3. Note anything under `em/`: it is probably an enemy model and relevant to the later character stage.

**Checkpoint B:** stop and report.

## Part C: placeholder materials (515 across 14 packages)
1. Group the placeholder materials across all chapters by cause: glass/transmap, decal, video/screen, sky/dome, emissive-only, decl points at a missing texture, other.
2. Fix the biggest groups. Decode the transmap `.bimage` files as was done for foliage, and give glass a proper transmissive or alpha material.
3. Re-run all 14 with `--all --skip-uptodate` (only the steps that changed should re-run) and give the updated table: placeholder count per chapter, before and after.

**Checkpoint C:** stop and report.

## Part D (only if A–C are done): small fixes
- The probe-area label in `light_probes.py` is off by one: fix it and prove it on one chapter.
- Note what `--collision` and the AAS navmesh would need to become a full export. Write it up; don't build it.

Final: commit with the neutral author, update README §3a / §10 and the docs, list leftovers, and stop.
