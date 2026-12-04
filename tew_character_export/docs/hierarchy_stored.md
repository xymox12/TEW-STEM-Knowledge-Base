# Stored mesh hierarchy candidate

`scripts/build_stored_hierarchy.py` reads the verified locator-derived parent arrays from the primary body and head meshes and writes a separate `config.WORK/rig/hierarchy_stored.json`.

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\hierarchy_stored.md

## Export command

The exporter retains its existing inferred-hierarchy default. To explicitly select the generated alternative, the exact proposed command is:

```powershell
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
```

No export was run as part of this checkpoint. To reproduce only the stored hierarchy and diff:

```powershell
python scripts\build_stored_hierarchy.py
```
