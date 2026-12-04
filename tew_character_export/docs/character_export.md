# General character export (Stage 9 Part 2)

The exporter now works for every character folder in the 14 main-game packages,
not just Sebastian.  The pipeline is unchanged in shape; the selection,
skeleton, materials and helpers are data-driven.

## Per-character layout

    <work>/<id>/
        extract/<package>/characters/<prefix>/<id>/model/*.md6mesh
        mesh/manifest.json
        materials/<id>.json
        materials_report.md
        manifest.json                 steps, inputs/outputs, counts, warnings
        report.md                     human-readable summary
        textures/{char,coverage,vt_mip1,export}/
        textures/{material_table,bimage_jobs,vt_materials,coverage_usage}.json
        out/<id>.glb, <id>_rigged.glb
        out/{variants,lods}/<mesh>.glb
        assemblies/<name>/out/<name>.glb, <name>_rigged.glb
        renders/views.png, pose.png, <assembly>_views.png, ...
        logs/*.log

`scripts/export_character.py` is the one command:

```powershell
python export_character.py --list [--family pl|em|np|am] [--spawned] [--search TEXT]
python export_character.py --character <id> [--assembly <name>|--all-assemblies]
       [--attachments] [--variants] [--lods] [--textures off|half|full]
       [--rigged|--no-rigged] [--force] [--out DIR]
python export_character.py --all [same options] [--resume] [--limit N]
```

The legacy glb-only entry point is `build_character_glb.py`; `--id`, `--mesh`,
`--attach`, `--keep-submesh`, `--exclude-*`, `--no-textures` and
`--texture-mode` are forwarded unchanged.  `scripts/export_one.py` remains as a
thin compatibility wrapper for the older per-id pipeline.

A second run of an exported id is fully cached (0.1 s for Kidman).  Each step
records file/tree signatures, the script signatures and a step version in
`manifest.json`; `--force` reruns everything.  Script signatures are the
script's name and sha256 of its contents (no path, no mtime), so a git
checkout, copy or clone that only rewrites timestamps does not mark any export
stale; only a real code change does.  Exit codes match
`export_chapter.py`: 0 ok, 2 failed, 3 cancelled (1 for a batch with failures).

Decoded textures are shared between characters: VT pages under
`<work>/_textures/vt_mip1/`, `.bimage` files under `<work>/_textures/bimage/`
and coverage masks under `<work>/_textures/coverage/`, keyed by the package
content stamp, atlas rect and map.  Per-character folders hard-link (or copy)
the files they need, so the same eye/hair texture is decoded once.  `--all`
prints a disk estimate first, skips up-to-date ids with `--resume`, and can be
run in resumable chunks with `--limit`.

> Background moved to the knowledge base.
> - Distilled: <KB>\pipelines\character_export.md, <KB>\formats\character_rig.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\character_export.md

## Validation and renders

`validate_character_glb.py` checks every skin: joint/IBM counts, joint index
range, weight sums, per-primitive bind pose, and `--unrigged` compares the bind
pose with the unrigged glb.  The map pipeline's `validate_glb.py` is run on the
unrigged file (it rejects skinned meshes by design).

`glb_render.py` is a textured CPU renderer: it reads the glb back, skins with
the file's own weights, handles MASK/BLEND, and renders any yaw list (front =
270).  `--pose JOINT:AXIS:DEG` poses one joint subtree for the pose render.

> Background moved to the knowledge base.
> - Distilled: <KB>\pipelines\character_export.md, <KB>\formats\character_rig.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\character_export.md
