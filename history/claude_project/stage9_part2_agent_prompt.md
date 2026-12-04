# Stage 9, Part 2: generalise the character export

## Context
The map export is finished (`tew_map_export`, last commit `d16fb27`). The character pipeline is in `Command_console\tew_character_export\` (last commit `09c0ebd`). It exports Sebastian only. Part 1 (scoping) is done. Read these first:
- `Command_console\dump\characters\_inventory\checkpoint1.md` (the findings this part builds on)
- `_inventory\inventory_all.json`, `inventory_chars.md`, `spawn_by_chapter.json`, `recs_resolved.json`, `rigscan.json`
- the scratch scripts in `_inventory\scratch_scripts\`: `scan_meshes.py`, `xref.py`, `resolve.py`, `build_inv.py`, `rigscan.py`, `glbrender.py`. They are working prototypes. Turn them into repo code; don't rewrite them from scratch.
- both READMEs, `tew_character_export/docs/name_pool_fix.md`, `tew_map_export/docs/export_chapter.md`

Facts established in Part 1 (re-check them, don't re-derive them):
- 14 main-game packages give 209 character folders (pl, em, np, am, zz, zb) and 1,157 meshes. Every mesh name has a single payload across chapters.
- Spawn chain: entity `entity_def` → entityDef `renderModelInfo.model` (plus `lodmodel[]`, `AttachingItemList`, and the `inherit` chain) → md6def `init.mesh` or `inherit` → `.md6mesh`. Haunted entity records also embed `md6Def` part strings: head, upper, lower and damage.
- Stored joint parents: `n = raw[0x30]`, offset `0x5D + 40*(8*ceil(n/8))`, `n` big-endian int16. This gives a valid single-root tree for all 1,709 main-game payloads.
- 80 md6defs carry an `expressions` (helper-bone) table.
- Unchanged-pipeline failures (Kidman `pl1000`, Haunted `np00xx` + parts, Keeper `em8400`):
  - `export_character.mesh_path` hard-codes `pl`.
  - The rigged export needs Sebastian's `rig/hierarchy_stored.json`.
  - Hair, eyelash and cornea rules are keyed on Sebastian's material names.
  - `collect_materials` matches materials by id prefix, so it misses part materials (the Haunted's `np00xx_0053` head).
  - The Haunted base `np00xx_ng` already contains a default head, shirt and trousers, so adding parts doubles them.
  - The Keeper's hammer `wp8401` is inside his mesh and sits at the origin in bind pose.

## Rules (unchanged from Part 1)
- Never run `EvilWithin.exe`. The VT page decoder only emulates it in Unicorn, which is allowed. Don't modify the game install or the save folders.
- No third-party binary downloads or external modding tools (no Wraith).
- Python packages go into the PyCharm project venv only, never the global Python. If you work in a sandbox shell, use a throwaway venv there and say so.
- Don't delete user files. Leave leftovers under `dump\` and list them. A pipeline may remove its own exact intermediate file.
- Repo holds code and docs only; everything extracted is git-ignored. No personal names, user names or user paths in files or commit metadata. Author: `tew_character_export <tew_character_export@localhost>`.
- Don't touch `tew_map_export\flythrough\serve.bat`, the fly-through's `sebastian*.glb`, `dump\characters_fixed\`, or the existing Sebastian work folder `dump\characters\` (other than reading it). The one exception is the new `_inventory\` subfolder, which you may update.
- New outputs go in one folder per character: `Command_console\dump\characters\<id>\`. Assemblies get `dump\characters\<id>\assemblies\<name>\`.
- Delegate bulk or mechanical work (tables, doc updates, repetitive validation runs) to a cheaper model (Haiku or Sonnet) where possible.
- Work on a git branch `stage9-generalise` in `tew_character_export`. Commit after each step that passes its check. Don't merge to `main`; that happens in Part 3.
- If your shell kills background processes when a call ends, run long steps in the foreground in chunks. Every step must be resumable.
- **STOP at Checkpoint 2 and wait for the user**, even if Part 3 looks straightforward.

## Decisions for this part (defaults; the user may override them at the checkpoint)
- **Haunted and other part-built `np` enemies:** export the base model as shipped (`default`) plus every distinct part combination the entity records actually list. Parts replace the base mesh's matching default piece; they are not added on top. Don't invent combinations for records that list no parts.
- **Attachments:** off by default, `--attachments` turns them on. This covers `AttachingItemList` items such as `cp0376` on Kidman and `cp0467` on partner04, and weapon submeshes inside a mesh, such as the Keeper's `wp8401`. With the flag on, an attached item is parented to its joint, not left at the origin.
- **Helper bones:** Sebastian keeps his parsed rules exactly. Every other character leaves helpers at their bind, parented pose. Don't apply other characters' `expressions` tables in this part; only report them.

## Steps

### Step 0: Regression baseline (before changing any code)
1. Record sha256 and size of Sebastian's current outputs in `dump\characters\`: `out\sebastian.glb`, `out\sebastian_rigged_stored.glb`, `out\sebastian_rigged.glb`, `textures\char\*` (43 files), `textures\export\*`, `mesh\report.json` rows for pl0000/pl0010/pl0020, and `materials\pl0000.json`.
2. Save the list as `dump\characters\_inventory\regression_baseline.json`.
3. Check: the file exists, has 43 `textures\char` entries, and its glb hashes match `docs/name_pool_fix.md`.

### Step 1: Character table (replaces the hard-coded `pl` lists)
1. Promote the Part 1 scans into `scripts/character_table.py`. It reads the packages once and writes `dump\characters\_inventory\characters.json`. Per id it records:
   - prefix and family
   - display name: the most common spawning entityDef basename, plus every entityDef that resolves to the id
   - meshes grouped into variants and LODs (`_l`, `_m`, `_l1`–`_l3`, `_lod`, `_d` damage), each with its package of origin
   - joint count per mesh
   - materials taken from the meshes' own submeshes, each with storage class (VT, bimage, card, alias, missing)
   - chapters that ship it, spawn counts per chapter, other packages it appears in
   - assemblies (Step 5)
2. Make it cached and content-keyed, like `export_chapter.py`'s package content key: a re-run with unchanged packages takes seconds. This also removes the ~50 s per-character package rescan in `build_texture_jobs.py`.
3. Change `extract_character_meshes.py`, `export_character.py` (`mesh_path`), `collect_materials.py`, `build_texture_jobs.py`, `decode_character_textures.py`, `prepare_export_textures.py` and `render_meshes.py` to accept `--character <id>` and resolve family, package and meshes from the table:
   - Extract only that character's meshes.
   - Write into `dump\characters\<id>\`.
   - The material set must be exactly the materials of the meshes being exported, not an id-prefix match.
4. Keep the old flags working so the README's Sebastian commands still run.
5. Check: `character_table.py --summary` prints 209 ids, 1,157 meshes and 97 spawned. `--character np00xx` lists the 0053 head material.

### Step 2: Generic skeleton and rigged export
1. Add a per-mesh hierarchy builder that uses the stored-parent locator above.
2. Merge several meshes (body + head, base + parts) by joint name:
   - Shared names become one node.
   - On a parent conflict, use the body/base mesh's parent and record the conflict. This is the same rule as Sebastian's `spine_02`.
3. Make `export_character_rigged.py` take `--character <id>` (and `--assembly <name>`):
   - armature root `<id>_rig`
   - one skin per source mesh, sharing merged joints
   - IBMs, `JOINTS_0`/`WEIGHTS_0` with the `nested` 3/4-bone decode
   - helper joints as nodes
4. Sebastian's path is unchanged: `pl0000` still uses `rig/hierarchy_stored.json` and `sebastian_rig`.
5. Generalise `validate_character_glb.py` to check every skin:
   - joint and IBM counts, joint index range
   - weight sums
   - bind pose equals the unrigged glb (`--unrigged`)
6. Check: rigged and unrigged glbs for pl1000 and em8400 validate, the bind pose matches, and `rig_pose_check.py` renders an elbow bend and a knee bend without tearing.

### Step 3: Helper bones
1. Keep Sebastian's helper rules as his (`rig/helper_rules.json`, retarget, viewer). Don't change them.
2. Generic default for everyone else: helpers stay at their bind/parented pose. No invented rules.
3. Report per character:
   - helper-like joints (`sup_*`, `bn_*`, `*_normalmap`, `*twist*`)
   - whether its md6def has an `expressions` table, and how many rules it parses to with the existing `helper_rules.py` parser
   - which characters visibly need rules: render elbow 60°, knee 60° and upper arm 43° poses, and flag collapse or tearing at the helpers
4. Output: `dump\characters\_inventory\helpers_report.md`.

### Step 4: Materials per character via the decls
1. Resolve every material through its decl, with the same placeholder and heuristic reporting as the map manifests: placeholder = no `baseColorTexture`, with the cause (decl texture missing, transmap/glass, decal, card, video).
2. Take alpha mode and cut-out from the decl (`transmap`, shader names such as eye, cornea, hair, lash), not from Sebastian's names.
3. Look up hair and eyelash normal/spec maps per character from their decls. Keep Sebastian's values exactly as they are.
4. Keep the alias and card handling (`_video0` and the like) generic.
5. Write `dump\characters\<id>\materials_report.md` and a `materials` block in the per-character manifest.
6. Check: Kidman's hair and lashes are MASK with textures and her cornea is not an empty BLEND. The Haunted 0053 head and eye have textures.

### Step 5: Assemblies and attachments
1. From `recs_resolved.json` logic, build the assembly list per base model: `default` plus each distinct recorded part set. Name assemblies from their part ids, for example `np00xx__0053_0150_0250`.
2. For each assembly, record which entities and chapters use it.
3. Replacement rule: work out which base submeshes each part replaces. Use the part folder (`00xx` head, `01xx` upper, `02xx` lower, `3xxx`/`5xxx` others) and test it against the submesh names and materials. Drop the replaced base pieces.
4. Damage meshes (`_btm`, `dmg/`, `_d`) are excluded by default, as for Sebastian.
5. Attachments: implement `--attachments` as decided above. Default off.
6. Check:
   - the ch6 record `phase00_house_enemy_0000_20` (np00xx_ng + 0053 + 0150 + 0250) renders with no doubled shirt or barbs, and with a textured head
   - the Keeper renders without the hammer by default, and with it in his hand when `--attachments` is set

### Step 6: Regression (Sebastian)
1. Rebuild Sebastian with the new code into `dump\characters\pl0000\`.
2. Compare against `regression_baseline.json`: meshes, the 43 textures and the rigged glbs must be byte-identical.
3. Explain every difference, file by file, and say which side is right. Also check that the old README commands still produce the same files.

### Step 7: Export and validate six characters
1. Export the three Part 1 characters:
   - Kidman `pl1000`
   - the ch6 Haunted assembly above, plus the Haunted `default`
   - the Keeper `em8400`
2. Export three more: Joseph `pl9000`, Laura `em1000`, the Sadist `em1100`. Swap one if a better test exists, and say why.
3. For each, produce:
   - unrigged and rigged glb
   - both validators
   - textured CPU renders front, 3/4, side and back (`glbrender.py`, front = yaw 270)
   - one pose render
4. Put renders in `dump\characters\<id>\renders\`.

## Checkpoint 2 report (then STOP)
- What changed: a script-by-script table, and the commits on `stage9-generalise`.
- Character table summary, plus anything in it that disagrees with Part 1.
- Regression result: a byte-identical list, and every difference explained.
- One table for the six exports. Columns: id, name, meshes, joints, skins, materials, placeholders (with causes), glb sizes, validate, time, warnings.
- Helpers report summary: which characters visibly need rules.
- Assemblies: count per base model, the replacement rule, any piece it got wrong.
- The renders, as a contact sheet per character.
- Open questions and risks for Part 3 (`--all`, GUI tab).
- Leftovers under `dump\` to delete.
