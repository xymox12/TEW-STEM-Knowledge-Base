# Rigging report — from the bind mesh to a skinned, posable Sebastian

```powershell
python scripts\analyze_rig.py
python scripts\test_weights.py        # 3/4-bone test + rigid/branch sanity checks
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 7. Rig stage 1 — re-established facts (verification)

```powershell
python scripts\check_rig_facts.py
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 8. Rig stage 2 — the 219-joint hierarchy

```powershell
python scripts\rig_hierarchy.py
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 9. Rig stage 3 — the 3/4-bone weight decoding

```powershell
python scripts\test_weights34.py
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 11. Rig stage 4 — the skinned export

```powershell
python scripts\export_character_rigged.py --out out/sebastian_rigged.glb
python scripts\export_character_rigged.py --weights nibble --out out/sebastian_rigged_nibble.glb
python scripts\validate_character_glb.py out\sebastian_rigged.glb --unrigged out\sebastian.glb
python ..\tew_map_export\scripts\validate_glb.py "$W\out\sebastian_rigged.glb"
python scripts\rig_pose_check.py out\sebastian_rigged.glb --joint l_upperarm --axis z --deg 55 --render
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 12. Rig stage 5 — pose test

```powershell
python scripts\build_viewer.py
python scripts\capture_poses.py
```

```powershell
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" -b --factory-startup `
    --python scripts\blender_check.py -- out\sebastian_rigged.glb renders\blender
```

```powershell
python scripts\build_stored_hierarchy.py
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md

## 13. Final status

```powershell
git ls-files
git status --short
git log -1 --format="%an <%ae>"
Get-ChildItem -Recurse -File | Select-String -Pattern "C:\\Users\\|PycharmProjects|<your-username>"
```

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\rigging_report.md
