# Stored hierarchy pose comparison

Reproduce from the configured work directory with the project PyCharm venv:

```powershell
$py = Join-Path $env:USERPROFILE 'PycharmProjects\PythonProject\.venv\Scripts\python.exe'
& $py scripts/compare_pose_exports.py
```

The script reads `out/sebastian_rigged.glb` and
`out/sebastian_rigged_stored.glb`, then writes the machine-readable report to
`renders/stored/pose_metrics.json`. It does not rewrite either export.

> Background moved to the knowledge base.
> - Distilled: <KB>\formats\character_rig.md, <KB>\pipelines\character_export.md
> - Original text (exact copy): <KB>\history\repo_docs_2026-11-17\tew_character_export\docs\stored_pose_comparison.md
