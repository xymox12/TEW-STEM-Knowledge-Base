# Stage 9 Part 2 — Sebastian regression (Step 6)

> **Part 3 re-check.** The one-command pipeline (`export_character.py
> --character pl0000`) rebuilt Sebastian after the attachment-grip and
> coverage fixes: `pl0000/out/pl0000.glb` is 13,871,336 B,
> `7922c7e237064aa1…`; `pl0000_rigged.glb` is 14,523,644 B,
> `33c22d8802eca47b…` — both byte-identical to the baseline below.  The 43
> `textures/char` files and 43 `textures/export` images are unchanged; the
> shared texture cache only hard-links the same bytes.  Sebastian has no
> `covermap` material and no attachments, so both fixes are no-ops for him.

The pre-change outputs were recorded in
`_inventory/regression_baseline.json` before any code changed.  The new
pipeline rebuilt Sebastian into `<work>/pl0000/`; the old work folder was only
read.

## Byte-identical

| old file | new file | sha256 (prefix) |
|---|---|---|
| `out/sebastian.glb` | `pl0000/out/pl0000.glb` | `7922c7e237064aa1…` |
| `out/sebastian_rigged_stored.glb` | `pl0000/out/pl0000_rigged.glb` | `33c22d8802eca47b…` |
| `textures/char/*` (43 files) | `pl0000/textures/char/*` | all 43 byte-identical |
| `textures/export/*` (43 images) | `pl0000/textures/export/*` | all 43 images byte-identical |
| `textures/export/material_config.json` | `pl0000/textures/export/material_config.json` | identical after restoring the legacy key order |
| `materials/pl0000.json` shape | `pl0000/materials/pl0000.json` | same material set/classes (new keys added) |
| extracted `pl0000_ng`, `pl0010_ng`, `pl0020_ng` | `pl0000/extract/...` | same sha256 as the old extract and report rows |

The material set, alpha modes, texture order and JSON material order are the
same, so the embedded glb is byte-identical even though `build_texture_jobs.py`
now classifies through the decls instead of a package rescan.

## Differences and their explanation

| file | difference | right side |
|---|---|---|
| `out/sebastian_rigged.glb` (inferred hierarchy) | The new character path does not generate it: `pl0000` uses the stored hierarchy by design. The legacy switch `export_character_rigged.py --hierarchy rig/hierarchy.json --out …` reproduces the old file **byte-identically**. | The stored file is the adopted export; the inferred file is a comparison artifact. |
| `out/sebastian_builtin_head.glb` (stage-3 duplicate) | Rerunning the README stage-3 command produces `source_material` in the material extras; the stale file has `source_submesh`. | The stale file predates the stage-5 material change; the current code (before and after this part) writes `source_material`. The runtime untextured export `sebastian_untextured.glb` is byte-identical, confirming the code path. |
| `material_config.json` before the final key-order fix | same JSON content, `notes` was written before `alphaCutoff` | The final code writes `alphaCutoff` before `notes`, so the file is byte-identical to the baseline. |

## Old commands

Verified with explicit temporary outputs (the old work folder was not
overwritten):

```powershell
python scripts\export_character.py --id pl0000 --no-textures --out out\_check_untextured.glb
python scripts\export_character_rigged.py --out out\_check_rigged.glb
python scripts\export_character_rigged.py --hierarchy rig\hierarchy.json --out out\_check_inferred.glb
```

The first is byte-identical to `out/sebastian_untextured.glb`; the second to
`out/sebastian_rigged_stored.glb`; the third to `out/sebastian_rigged.glb`.
The documented texture commands were not re-run into the old work folder
because they would overwrite the baseline; the same steps through
`--character pl0000` produced identical job sets, 43 char textures, 43 export
images and a byte-identical config.

## Baseline facts

* `sebastian.glb`: 13,871,336 B, sha256 `7922c7e237064aa1…`
* `sebastian_rigged_stored.glb`: 14,523,644 B, sha256 `33c22d8802eca47b…`
* `sebastian_rigged.glb` (inferred): 14,524,076 B, sha256 `7a7bf8072af48a7f…`
* `textures/char`: 43 files; `textures/export`: 43 images
* `mesh/report.json` rows for `pl0000`/`pl0010`/`pl0020`: 1,804,406 /
  1,188,278 / 1,569,478 bytes, no errors
