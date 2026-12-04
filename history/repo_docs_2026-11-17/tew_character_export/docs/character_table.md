# Character table (`character_table.py`)

Stage 9 Part 2 replaces the hard-coded `pl` id lists with one table built from
the retail packages.  `pkgscan.py` reads the packages once; `character_table.py`
assembles the entries and writes:

    <work>/_inventory/characters.json          the table
    <work>/_inventory/pkgscan.cache.json       raw package scan
    <work>/_inventory/pkgsignatures.cache.json per-package content keys

## Cache key

The key is the map pipeline's package content key
(`tango_extract.package_signature`: size + header + directory/entry table, no
path or mtime) for the 14 main-game packages plus the DLC/modelviewer/title
presence packages, the `.vmtr` files, and `SCAN_VERSION`.  A per-package
signature cache is keyed by size + mtime, so an unchanged install re-runs in
under a second; a copied install recomputes the signatures once.

The table also stores its own `TABLE_VERSION` (it changes the derived
classification, not the scan).  `character_table.load()` compares the key and
rebuilds when needed.

## `characters.json`

`meta.counts` holds the summary numbers.  Each `characters.<id>` entry has:

| field | meaning |
|---|---|
| `prefix`, `family` | `pl`/`player`, `em`/`enemy`, `np`/`npc`, `am`/`animal`, `zz`/`zombie`, `zb`/`zombie_boss` |
| `part_of` | for `<base>_NNxx` folders: base id, slot (0 head, 1 upper, 2 lower), extras `null` |
| `display_name`, `entitydef`, `entitydefs` | the most common spawning entityDef basename, and every entityDef whose record resolves to the id |
| `entity_class`, `entity_class_count`, `spawn_classes`, `entity_classes` | the most common spawning entity class (`idEnemy8400_Boxman`, ...), its record count, and every class with counts |
| `entity_class_reason` | for ids no entity spawns: `player/story model`, `part of <base>`, `no spawning entity record` |
| `chapters`, `spawns`, `also_in` | main packages that ship a mesh; per-chapter spawn counts (record x resolved mesh, as in Part 1); DLC/modelviewer/title packages |
| `meshes` | per mesh name: package of origin + all packages, byte size, sha1, joint count, LOD/damage flags, submeshes (`name`, `material`, verts, tris) |
| `variants`, `lods` | full-detail variants and LOD mesh names |
| `default_mesh` | full LOD: `_ng` first, then the unsuffixed id |
| `default_sources` | meshes of the default glb; `pl0000` also references `pl0010_ng` (runtime head prop) |
| `material_sources` | `default_sources` plus Sebastian's `pl0020_ng` coat, so the documented coat export keeps its material set |
| `materials`, `export_materials` | union over all meshes / over `material_sources` |
| `assemblies` | `default` plus every unambiguous recorded part set |
| `attachments` | `AttachingItemList` items resolved to shipped `wp/cp/it/tr` meshes |
| `weapon_submeshes` | submeshes inside the default meshes whose materials belong to a weapon/prop folder |

The top-level `materials` map classifies every material referenced by a
character mesh through `material_resolver.py`: storage (`virtual_texture`,
`bimage`, `card`, `alias`, `missing`), decl resource/keys, alpha mode/cut-off,
placeholder cause, and hair/eyelash normal/spec maps.

## Counts (this install)

* 209 character folders, 1,157 meshes, 97 spawned by entity records.
* 781 distinct material names; 1,172 per-id material entries (the Part 1
  `1172` figure); 965 per-id virtual-texture entries; 1,172 per-id entries with
  a decl.
* 110 ids have helper-like joints; 47 ids have an md6def `expressions` table.

Part 1 counted 964 VT and 1,163 decl entries because its scan only considered
`generated/decls/material/characters/` and its VT list only character paths.
The two extra shared materials are `leslie_mirror`
(`materials/video/leslie_mirror`, a VT in `pl3120`) and the shared
`materials/glass/sd_glass_00_*`/`pl8300_eye_occlusion`-style decls used by
part-built characters.  No mesh or spawn number changed.

## Entity classes

The entity records are the only shipped source that says what a mesh is used
for.  For every record whose `md6` resolves to a mesh, the table adds the
record's `class` to that id's `spawn_classes` counter.  `--list` and the GUI show
the most common class with its record count; an id with several classes shows
the dominant one and the full map is still in `characters.json`.  Ids with no
spawning record get a reason instead of a made-up class (`pl0000` is a player
model, `np00xx_01xx` is a part of `np00xx`, and so on).

## Assemblies

A record's `.md6` strings resolve through `md6def.mesh`/`inherit` to the base
mesh plus part meshes in `<base>_NNxx` folders.  Parts replace the base's
matching default pieces:

* slot 0 = `00xx`/`50xx` head, 1 = `01xx`/`51xx` upper, 2 = `02xx`/`52xx` lower;
* `3xxx`/`6xxx` (and other non-0/1/2 suffixes) are extras, added as-is;
* `_btm` and `_d`/`_d_ng` parts are damage and are excluded, as for Sebastian;
* several parts in one slot are runtime alternatives, not a combination: the
  record is reported under the default assembly's `ambiguous` list and creates
  no extra assembly;
* parts from another base id are recorded as `foreign_parts` and left out.

Assembly names are `<base>__<part ids>`, e.g.
`np00xx__0053_0150_0250`.  Each row carries `parts`, `slots`, `extras`,
`entities`, `chapters`, `records` and up to three example record names.

Counts: np00xx 63, np10xx 7, np03xx 5, em0600 1 (76 extra rows over the 209
defaults).  np00xx has 45 ambiguous records (several alternatives in one slot)
and 13 foreign part references.

## Commands

```powershell
python scripts\character_table.py --summary
python scripts\character_table.py --character np00xx
python scripts\character_table.py --character np00xx --assemblies
python scripts\character_table.py --force      # rebuild the package scan
```
