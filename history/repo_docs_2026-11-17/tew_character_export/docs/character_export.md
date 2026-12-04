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

## Listing and entity classes

`--list` prints one row per id: id, display name, entity class, entityDef,
family, chapters, spawn count, mesh count, assembly count and export status
(`not exported`, `up to date`, `stale (reason)`, `failed`).  The class is the
most common `class` of the entity records that spawn the mesh, with its record
count; ids no entity spawns show `—` plus the reason (`player/story model`,
`part of <base>`, `no spawning entity record`).  The same fields are in
`_inventory/characters.json` (`entity_class`, `entity_class_count`,
`spawn_classes`, `entity_classes`, `entity_class_reason`).

`--list --json PATH` writes the rows for the GUI, so the tab and the CLI share
one table and one status rule.

## Selection

`extract_character_meshes.py --character` writes the id's own meshes, the
meshes composed into its default export, every assembly part and every
attachment item under `<id>/extract/`.  Downstream steps resolve paths through
`character_table.py`, so no hard-coded `pl` folder remains.

`build_character_glb.py --character` exports the default sources (Sebastian:
body + `pl0010` head prop) or a named assembly.  The assembly parts replace the
base submeshes in their slot; the replaced primitive names are printed.  Damage
submeshes and `_btm`/`_d` parts are dropped.  `--table-mesh <name>` exports one
variant/LOD mesh.

## Materials

`material_resolver.py` resolves each material through its decl:

* storage: virtual texture (atlas + rect), `.bimage`, card
  (`transmap`/`texturemap`), alias (`virtualmaterial`), missing;
* alpha: `transmap` + `clipthreshold` and shader/name tokens
  (`hair`, `lash`, `cornea`, glass surface type, eye occlusion) -- never
  Sebastian's exact material names;
* hair/eyelash normal and spec maps from `sparebumpmap`/`sparespecularmap`
  (or the `_c_` -> `_n_`/`_s_` sibling);
* placeholder cause, using the map manifest categories (glass/transmap, decl
  texture missing, decal, card, video).

`prepare_export_textures.py` keeps Sebastian's exact tuning (`CUTOUTS`,
`HAIR_SPEC`, legacy notes) and uses the same tuning selected by token for other
characters.  Cornea is a texture-bearing BLEND glass shell for non-Sebastian
characters; the legacy entries stay factor-only.  `materials_report.py` writes
the per-character report and manifest block.

## Skeleton and skins

`char_rig.stored_parents(path)` reads the shipped parent array:

    n      = raw[0x30]
    offset = 0x5D + 40 * (8 * ceil(n / 8))
    parent = big-endian int16[n]        -1 = root, else a slot < n

Several meshes are merged by joint name.  Shared names become one node; the
base/body mesh's parent wins on a conflict, and every conflict is printed
(Sebastian's `spine_02` is the known one).  For `pl0000` the exporter still
reads `rig/hierarchy_stored.json` and names the armature `sebastian_rig`; the
generic merge was verified to reproduce that file joint-for-joint.

`export_character_rigged.py --character` writes the armature root `<id>_rig`,
one skin per source mesh sharing the merged joint nodes, IBMs and joint
transforms in the same Y-up / 128-unit space as the unrigged glb, `JOINTS_0`
and `WEIGHTS_0` with the `nested` 3/4-bone decode, and helper joints as nodes.
`*_normalmap` helpers stay out of a skin when no vertex references them.  Skins
that end up with no primitives (e.g. a base body fully replaced by assembly
parts) are removed and the mesh nodes re-indexed.

## Attachments

Off by default.  With `--attachments`:

* a submesh whose material belongs to `characters/wp|cp|it|tr/...` is kept;
  if its vertices are weighted to a dedicated chain named after the item
  (`wp8401_00`..`wp8401_04`), the chain root is the grip and is moved to the
  right-hand `attach_00` socket; the rest of the chain follows rigidly.  A
  weapon already authored on a body joint (`pl5100`'s holstered `wp0800`,
  weighted to `pelvis`) is left in its bind place, and all of one item's
  submeshes move by the same transform;
* an `AttachingItemList` item is merged as another source mesh.  Its grip is
  the topmost weighted joint of its own skeleton (`string1` for the key ring,
  `notebook` for Joseph's notebook, `attach` for the nail file), not the
  dominant joint; when that joint name also exists in the base (`cp0376`'s
  `pelvis`, a holstered pistol) it is used, otherwise the item goes to
  `attach_00`.

`attach_00` is under `r_hand` and `attach_01` under `l_hand` in every shipped
parent array; the old preference for `attach_01` put props in the left hand.
The Keeper's `wp8401` sack is weighted across its chain; the old dominant-joint
rule put `wp8401_04` (the heavy, spiked end) in the hand.  The shipped
`attack/enemy/em8400_boxman/sack.decl` puts its collision spheres on
`wp8401_03`/`wp8401_01`, and the mesh is thin (radius 2-5) around
`wp8401_00` and bulges to radius 19 at the far end: the grip is the chain root.

| id | item / submesh | grip joint | target | rule |
|---|---|---|---|---|
| em8400 | `m_bag` | `wp8401_00` | `attach_00` | item chain root |
| em8430 | `m_spike` | `wp8401_00` | `attach_00` | item chain root |
| pl1000/1030/1040 | `cp0376` | `pelvis` | `pelvis` | same-named holster socket |
| pl2000/2020/2030 | `cp0467` | `string1` | `attach_00` | item chain root |
| pl2000/2020/2030 | `it0011` | `attach` | `attach_00` | item chain root |
| pl5100 | `m_wp0800_00_m`, `m_wp0800_01_m` | `pelvis` | in place | body-weighted (holstered) |
| pl9000 | `it0104` | `notebook` | `attach_00` | item chain root |

Renders: `<work>/_inventory/fixA/` (Keeper, Kidman, Tatiana, Oscar before/after).

## Coverage cut-outs (opaque materials with card faces)

Some opaque materials contain cut-out cards: the Sadist's `em1100_body_c_ng`
has the dangling-shoelace strips, whose quad UVs cover the lace drawing plus the
grey atlas background around it.  Without alpha the background is a flat pale
panel.

The game's mask is shipped in the material decl: `covermap` points at the same
virtual texture as `diffusemap`, `usematerialmap = 1`, `twosided = 1`.  The page
decoder's **slot 0 alpha** is that coverage plane (the VT manifest for the rect
shows slot 0 channel 3 with std 33.4 while slots 3-5 are flat).  The decoded
mask is white on the body and on the lace strands, black around them.

`decode_vt_coverage.py` decodes the plane once per unique atlas rect (shared
cache `<work>/_textures/coverage/`); `analyze_coverage_usage.py` samples it at
the actual triangles and records which submeshes really hit transparent texels;
`prepare_export_textures.py` only then writes the base with that alpha and
switches the material to MASK (cut-off 0.5).  This keeps the rest of the
material effectively opaque (alpha 255) and leaves materials whose UV islands
never leave the opaque part untouched.

`usematerialmap` is the gate: `em1000_cloth_c_ng` also has `covermap` but does
not set it, and its atlas background is black; using slot 0 alpha there would
erase most of the dress.  `scan_coverage.py` lists every opaque `covermap`
material and the ids it affects (`_inventory/coverage_scan.md`): this install
has 39 materials over 12 ids — em1100, em1101, em8400, em8430, np00xx,
np00xx_01xx, np03xx, np10xx, np10xx_02xx, np3102, np3200, pl8101.  The Part 2
exports with the same latent card fault were the Sadist (`em1100`), the
Haunted (`np00xx`, `np00xx_01xx`) and the Keeper (`em8400`, `em8430`); the
others were not exported in that part.  Renders: `<work>/_inventory/fixB/`.

## Validation and renders

`validate_character_glb.py` checks every skin: joint/IBM counts, joint index
range, weight sums, per-primitive bind pose, and `--unrigged` compares the bind
pose with the unrigged glb.  The map pipeline's `validate_glb.py` is run on the
unrigged file (it rejects skinned meshes by design).

`glb_render.py` is a textured CPU renderer: it reads the glb back, skins with
the file's own weights, handles MASK/BLEND, and renders any yaw list (front =
270).  `--pose JOINT:AXIS:DEG` poses one joint subtree for the pose render.

## Helpers

Sebastian's rules stay in `rig/helper_rules.json`.  Every other character
leaves `sup_*`/`bn_*`/`*twist*` helpers at the bind pose in this part.
`helpers_report.py` lists the helper-like joints, the md6def `expressions`
tables and their rule counts, and pose-tests elbow 60, knee 60 and upper arm
43 on the generic rigged export.  It flags edge stretch/collapse in the
helper-driven sleeve/leg area; the result is `_inventory/helpers_report.md`.
