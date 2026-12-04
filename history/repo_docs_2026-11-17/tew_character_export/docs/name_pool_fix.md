# Character export after the package name fix (2026-11-14)

The map pipeline's `.tangoresource` reader used to split the resource-name
pool from byte 0.  The pool begins with its own big-endian count, so the count
bytes became phantom empty names and every reported name was shifted by one or
two entries (map repository README, bug #20).  The map pipeline was fixed; this
note records the character-side fix and its regression.

## What the real names are

| item | shipped resource |
|---|---|
| character mesh | `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model` |
| material decl | `generated/decls/material/characters/pl/pl0000/model/texture/hand_c_ng.decl` |
| stand-alone texture | `generated/textures/characters/pl/pl0000/model/texture/pl0000_eye_occlusion_c_ng.bimage` |

The mesh payload is unchanged: Sebastian's
`pl0000_ng.bmd6model` is 1,804,406 bytes,
`sha1 f7e75fa40f7f6ac12d9d578d69865779bee312c2`,
`sha256 1ac4beb5b2d2aed2ea06bf117906eac5ce17aca5783c19db796e834f0b63e385`
(the hash the earlier notes recorded).  `.bmd6model` is the compiled character
mesh (`\x1a6MM`), not the 81–407-byte stub the early search saw; those were
neighbouring resources exposed by the shifted names.

## Scripts changed

| script | change |
|---|---|
| `extract_character_meshes.py` | accepts `generated/nextgen/characters/**/*.bmd6model` and keeps the old `characters/**/*.md6mesh` spelling; writes the stable `characters/<family>/<id>/model/<name>.md6mesh` work path |
| `collect_materials.py` | resolves `<material>` to `generated/decls/material/<material>.decl` and `generated/textures/<material>.bimage` |
| `build_texture_jobs.py` | same resolver; records the real resource name in `bimage_jobs.json` / `material_table.json` |
| `decode_character_textures.py` | the hard-coded hair/eyelash normal/spec resources use the `generated/textures/...bimage` names |

The mesh extractor still scans every package with `--family pl`; the report's
`file` column remains the work-folder layout, so no downstream path changed.

*Stage 9 Part 2 (2026-11-16):* the extractor also accepts `--character <id>` and
resolves the character's meshes through `character_table.py`; the legacy
`--family` path is unchanged, and Sebastian's outputs remain byte-identical
(`docs/stage9_regression.md`).

## Regression (pre-fix work folder vs post-fix work folder)

The pre-fix run is `dump\characters`; the post-fix run is
`dump\characters_fixed` (`TEW_WORK` override).  Same game install.

| check | pre-fix | post-fix |
|---|---:|---:|
| mesh resources found (`--family pl`) | 254 | 610 |
| parsed mesh files / errors | 254 / 0 | 610 / 0 |
| `pl0000_ng` bytes / joints / verts / tris | 1,804,406 / 161 / 45,199 / 55,305 | identical |
| `pl0010_ng` bytes / joints / verts / tris | 1,188,278 / 79 / 30,702 / 32,464 | identical |
| `pl0020_ng` bytes / joints / verts / tris | 1,569,478 / 156 / 38,850 / 50,767 | identical |
| meshes byte-identical (sha256) | — | 3 / 3 |
| `pl0000` materials / with decl | 14 / 10 | 14 / 10 |
| `pl0001` materials / with decl | 7 / 4 | 7 / 4 |
| `pl0010` materials / with decl | 9 / 5 | 9 / 5 |
| `pl0016` materials / with decl | 4 / 2 | 4 / 2 |
| `pl0020` materials / with decl | 13 / 10 | 13 / 10 |
| `material_table.json` entries / storage classes | 18 / 9 VT + 4 bimage + 3 card + 2 alias + 0 missing | same 18 / same classes (0 missing) |
| `bimage_jobs.json` payloads | 6 | 6, same materials and formats |
| decoded `textures/char` files / hashes | 43 | 43, all byte-identical |
| `out/sebastian.glb` | 13,871,336 B | byte-identical |
| `out/sebastian_rigged.glb` (inferred) | 14,524,076 B | byte-identical |
| `out/sebastian_rigged_stored.glb` | 14,523,644 B | byte-identical |
| dance geometry/skins/nodes | — | identical; animation samplers differ from the stale 2026-11-12 bake (the helper-rule revision that predates this fix) |

Every material difference found was only the recorded resource name:
`material_table.json` and `bimage_jobs.json` now say
`generated/textures/...bimage` instead of the bare material path.  No storage
class, image resolution, geometry or skinning changed.  All 18 entries resolve
in both runs; the three cards are `pl0010_eyelash_c_ng`,
`pl0020_eye_cornea_c_ng` and `pl0010_eye_screen_ng`.  The last one points at the
shader token `_video0`, not a texture: it is a video-screen material, it was a
card before the fix too, and it is not missing.  The extra 356 meshes
are the LODs and outfit variants the shifted names had hidden; the pre-fix
folder simply never extracted them.

The post-fix dance bake uses the stored hierarchy by default
(`out/sebastian_rigged_stored.glb`).  `sebastian_dance_inferred.glb` is the
same bake on the inferred hierarchy and is only for comparing with the old
artifact.

## Commands used for the regression

```powershell
$env:TEW_WORK = "$PWD\..\dump\characters_fixed"
python scripts\extract_character_meshes.py --family pl
python scripts\parse_meshes.py
foreach ($id in "pl0000","pl0001","pl0010","pl0016","pl0020") {
  python scripts\collect_materials.py --id $id --out "materials\$id.json"
}
python scripts\build_texture_jobs.py --id pl0000 --id pl0010 --id pl0020 --exclude-material damage
python ..\tew_map_export\scripts\vt_extract.py --exe <game>\EvilWithin.exe `
    --vt-dir <game>\virtualtextures --materials $env:TEW_WORK\textures\vt_materials.json `
    --out $env:TEW_WORK\textures\vt_mip1 --index-dir ..\dump\textures\_index --mip 1
python scripts\decode_character_textures.py
python scripts\prepare_export_textures.py
python scripts\export_character.py --id pl0000 --out out\sebastian.glb
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
python scripts\retarget_bvh.py <work>\motion\dataset-1_dance-short_normal_001.bvh
```
