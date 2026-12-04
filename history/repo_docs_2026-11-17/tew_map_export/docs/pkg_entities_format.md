# Entity table shipped in a chapter package

`pkg_entities.py` decodes the complete entity table that every story chapter
ships inside `base\<chapter>.tangoresource`. It is the save-free source of
entity placements; the save route (`parse_save_entities.py`) remains as a
fallback and is compared in §8.

All numbers below are from the Epic build in this workspace and were produced by
`python scripts\pkg_entities.py --pkg base\losing_grip_on_ourselves.tangoresource --stats`
unless a different chapter is named.

---

## 1. Finding the entry

The entry's real name is
`generated/maps/root/<...>/<map>.entitysource` (chapter 6 entry 31; remnants
entry 25). Before the 2026-11-14 string-pool fix (README bug #20) the reader
reported the neighbouring names (`generated/decls/loadanimation/saveload/
loading.decl`, `loadAnimation`), which is why this document originally said the
index labels it wrongly. The reader finds it by **content**, not by name, which
stays the robust method:

* the entry is compressed (`compSize < uncompSize`);
* the decompressed payload starts with `00 00 00 05`;
* `idWorldspawn` occurs in the first 64 bytes.

`pkg_entities.find_entity_entry()` peeks at the first 64 decompressed bytes of
every candidate entry (`zlib.decompressobj(-15).decompress(raw, 64)`), so it does
not decompress 20,000 resources to find the table.

| chapter | entry | compressed | decompressed |
|---|---:|---:|---:|
| `losing_grip_on_ourselves` | 31 | 997,790 | 9,899,845 |
| `remnants` | 25 | 651,862 | 6,399,495 |
| `the_keeper` | 33 | 618,042 | 6,611,384 |
| `an_evil_within` | 49 | 1,007,500 | 10,257,985 |

A companion entry also contains entity names without transforms (chapter 6
entry 9645, real name `.../<map>.mapfileinfo`, 788,907 B). It is **not needed**:
names, `entityDef`, models and layers all come from the main table.

Visual meshes are `generated/models/**/*.bmodel` (`\x18LMB`), animated props
`*.bmd6model`; `*.dcm` is Havok collision and `*.bimage` is the 545c texture,
so none of them is a second entity table.

---

## 2. Payload header

```
u32 BE  version = 5
u32 BE  header_count          (see §7: not the record count)
<record 0 prefix block>       at 0x08
```

The prefix block of record 0 starts at **0x08**, so the first class string starts
at **0x1b**. This is the same in every checked package and in save snapshots.

Chapter 6 header bytes:

```
0x00  00 00 00 05          version 5
0x04  00 00 3e 6e          header count 15,982
0x08  01 02 02 00 00 00 00 prefix of record 0 (first byte 0x01; 0 layers)
0x0f  c0 c4 7b bd          prefix sync
0x13  00 00 05 62          size1 = 1,378
0x17  00 00 05 52          size2 = 1,362   (= 0x56d - 0x1b, see §3)
0x1b  0c 00 00 00 ...      classLen = 12 ("idWorldspawn")
```

`size1 = size2 + 16` in **every** prefix block of every package, and `size2` is
always the distance from the class string to the record's end mark.  For record
0: `0x1b + 1362 = 0x56d`, where the first `d7 bd c4 7d` sits, immediately before
record 1's prefix.  So the header bytes at `0x08` are exactly record 0's prefix
block with `nLayers = 0`, as expected.

---

## 3. Record framing

```
prefix                                   (belongs to the record whose class follows)
  u8    flag         0x01/0x02 in packages, 0x03/0x04 in save snapshots (unknown)
  u8    unk1
  u8    unk2
  u8    0, 0, 0
  u8    nLayers
  nLayers x { u32 LE len ; char layer[len] }
  u32 BE 0xC0C47BBD                      prefix sync
  u32 BE size1                           = size2 + 16
  u32 BE size2                           = class start -> end mark distance

body
  u32 LE classLen ; char class[classLen]  (NO NUL)
  f32 BE origin[3]                        (render units)
  f32 BE axis[9]                          (row-major; see §6)
  u32 LE nameLen ; char name[nameLen] ; 0x00
  u32 LE 9 ; "entityDef" ; u32 LE n ; value
  ... schema block ...
  u32 BE 0xD7BDC47D                       end mark
```

After an `idLightProbeArea` / `idEnvArea` body an extra array of big-endian
`u16`s (up to ~4.2 kB) can follow the end mark, before the next prefix block.
`pkg_entities._find_prefix()` searches forward for the next valid
`prefix + class header` when the block is not at the expected position, so those
records decode like any other.

The decoder walks the chain: it reads the class, then `size2` from the prefix
that precedes it, jumps to the end mark on which that size lands, and parses the
next prefix.  Chapter 6: **12,479 records, 0 undecoded**, and the last record's
end mark is the final 4 bytes of the payload (0x970f41 = EOF − 4).

Everything from the class string to the end mark is the record body, so it is
safe to scan it for `[u32 len]string` values.  That is how `models` are
collected, and it avoids the save parser's neighbour contamination (§8).

---

## 4. `entityDef`

`entityDef` is always the first key/value pair and is always immediately after
the name's NUL: `u32 LE 9, "entityDef", u32 LE n, value`.  Verified on all
12,479 chapter-6 records and all records of the other 13 packages
(`no_entity_def = 0` everywhere).

---

## 5. Spawn args, visibility and state

The rest of the body is a class-schema block followed by `[u32 len]key[u32 len]
value` pairs.  `pkg_entities.py` does not decode the schema block; it extracts
the length-prefixed strings and keeps the model paths.

Keys observed in chapter 6 (counts): `entityDef` (13,213), `sound` (3,549),
`particleTNG` (1,450), `damage` (198), `material` (194), `fx` (182), `md6Def`
(162), `talkScript` (145), `inventoryItem` (120), `volumeLight` (102),
`weapon`, `ammo`, `projectileImpactEffect`, `weaponHit`, `npcVoice`,
`collectionItem`, `randomEntitySpawn`, `damagePartsInfo`, `doorBreakEffect`,
`lightpos`, `attach_em00…`, `aas_monster48`, `health`, `tutorial`, …

**There is no visibility spawn arg in the shipped table.** `startOff`,
`hidden`, `spawnflags` and `startOn` occur **0 times** in all 14 payloads (the
engine has `startOff`, 7 occurrences in `EvilWithin.exe`, but it is not
serialized here).  Visibility/state is expressed in three other ways:

1. **Layers** — a record only exists while one of its layers is active
   (`layersActive` in a save / `nextmap` argument 3).  In chapter 6, 1,462 of
   the 1,579 extra placements the package adds over a mid-chapter save are in
   layers that were not active when the save was made.
2. **State-variant entities** with distinct names, e.g.
   `fort_prop_pre_gondola_1_gondra_break` (`idTarget_Count`, 8 `gondra*` names
   in chapter 6), `…_break`, `…_open`, `…_closed`.  Chapter 6 has 63 names with
   `_break`, 84 with `_open`, 1 with `_closed`; only 29/44/1 of them are in the
   mid-chapter save.
3. **The second transform** (§6) for doors/gates, and `idTarget_HideController`
   (76 records in chapter 6) for script-driven hiding.

---

## 6. The two transforms

When the u32 after the `entityDef` value is `2`, a second `origin[3] + axis[9]`
follows it.  Chapter 6: tag 2 on 12,416 of 12,479 records; the other 62 carry
0/1/3/4 and no second transform in this layout.

The two copies are identical for 12,378 records.  They differ for 38:

| group | count | difference | which copy matches the save |
|---|---:|---|---|
| `idNpcCorpse`, `idNpcAnimal_0100`, `idNpc_pl3100`, `idNpcVillage`, `idEnemy*` | 34 | origin z by 0.25 | **first** |
| `idVillage_CenterGate` | 2 | origin z by 200 / 300 | **first** |
| `idDoor_Parametric` (`sroomope_doubledoor_1/2`) | 2 | axis element by 1.0 | save has no row |
| `idDamageable_DoorBolt` | 1 | axis element by 0.999 | save has no row |

Conclusion: **placements must use the first (class header) transform.**  The
second copy is a spawn/initial or open/closed state; it is reported under
`spawn_origin_render` / `spawn_axis` when it differs.

---

## 7. Axes, scale and shear

The axis is stored row-major and the engine applies `world = Mᵀ·v + origin`.
`tew_gltf_export.py` writes `YUP @ [Mᵀ | origin/128]` as the node matrix, so a
non-unit axis is kept exactly (verified numerically: 36 scaled/sheared nodes,
max world-position error 0).

Chapter 6: 10 records have non-unit rows and 33 have non-orthogonal rows
(`|cos| > 1e-4`; 23 with `|cos| > 1e-3`).  The largest are real authored shear,
not float noise:

| record | row norms | max |cos| |
|---|---|---|
| `fort_prop_static_mo_rock_08_83` | 1.0, 0.8616, 1.0 | 0.504 |
| `fort_prop_staticdef_mo_rockh_00_13` | 0.9689, 1.0, 1.0 | 0.236 |
| `fort_prop_staticdef_mo_terraincliff_08_t_5` | 1.0, 1.0123, 1.0 | 0.155 |
| `fort_prop_static_kn_brickdebrissmall_00c_19` | 0.9921, 1.0, 1.0063 | 0.126 |
| `fort_prop_static_mo_rock_08_84` | 1.0038, 1.0, 1.0 | 0.080 |

The save stores the same values, so this is authored data.  `√2` scale
(1.4132) appears on three `st21_gd_obj_snipe_lamp_1*` records and one
0.0043/0.0043/1.0 squash on a plant.  glTF can store shear in a node matrix
but cannot express it as TRS; viewers that decompose the matrix (three.js)
will approximate those 23 nodes.  `tew_gltf_export.py` prints
`node transforms: N with non-unit scale …, M with shear …` so they are flagged
at export time.

---

## 8. Why the package has more records than a save

Chapter 6: **12,479** package records vs **8,786** rows from the save parser
(3,693 more).  The save payload is *the same table format* — same version and
same `header_count` (`0x3e6e`), same first record — but it is a runtime
snapshot, not the authored table:

* A permissive scan (same signature, no class/axis filters) finds **10,111**
  candidate records in `QUICKSAVE_instance8598.bin`.  With the save parser's
  class whitelist removed it finds 9,763; with the axis-norm check removed,
  8,990.  So ~1,300 of the rows the current save route reports are lost by its
  own filters (`tngParticleSystemEntity`, `tngTalkAgent`, `Volume_Activate`,
  `EnemySta_*`, … are not `id*`/`func*`/`AI_*`/`Target*`; scaled records fail
  `0.5 < row_norm < 1.5`).
* **2,826** package records have no record with the same class and origin in the
  save at all.  935 of them have a visible model; 1,891 are logic/light/sound
  entities.  By layer: `fort/field_b` 1,140, `fort/elevator` 260,
  `market/grave_underground` 208, `market/grave` 200, `fort/field_a` 186, …
  These are sections/alternate states whose layers were never active in the
  playthrough that produced the save.
* The save's per-record layer list is *runtime-derived and differs from the
  authored one* for the same entity (e.g. package `mapcontrol/fort/field_b_01`
  vs save `mapcontrol/fort/field_b` for the same transform).  This is why
  save-derived layer lists look shifted between neighbouring entities.

Placements comparison (chapter 6, same filters both sides):

| | save route | package route (after the name fix) |
|---|---:|---:|
| placements | 4,712 | 6,287 |
| unique meshes | 665 | 975 |
| match (mesh + position + rotation) | — | **4,612 / 4,712 = 97.88 %** |

The 100 residual save placements are 80 save-side damaged-name duplicates of
the `mo_gravewall_*` set whose mesh is now the `_ng` LOD, 9 settled positions,
9 same-name LOD picks and 2 absent ropes (§9).  The package route adds
1,575 placements; 1,462 of the extras from the first package run were only in
layers that were not active at save time, and they use 309 meshes the save
route never placed.  This is exactly the state-variant geometry the glTF must
expose per layer: export with `--split-by-layer` (and `--layer …` to select a
state).

---

## 9. Save-route known issues (fallback route)

Found while comparing; they are properties of the save serialization/parser,
not of the package table.

1. **Damaged names.** The save's string layer occasionally corrupts a byte
   (`item_box_1x1_7\xbd` for `_70`, `idDoor_Par/aitric`,
   `idTargetCameraConiroller`, `ohase01_…` for `phase01_…`).  The parser replaces
   up to 3 bad bytes with `?`, but the damaged name no longer matches the
   package's and some records are dropped.
2. **Layer list shifted / merged.** The parser attributes every
   `[len]string` in `[record_end, next candidate)` to the current entity, so the
   next record's layer prefix is added to the current one.  In chapter 6,
   `fort_plant_…_2` gets `[field_a, fort_inside_b]` while the package says
   `[field_a]` and the next entity owns `fort_inside_b`.  Compare with
   `pkg_entities.py` when layer attribution matters.
3. **Stray neighbouring strings in `models`.** The same window picks up the
   next entity's model list (a ladder record inherits `bg/bg0300.md6`, etc.).
   `build_placements` then resolves the wrong mesh.  This explains 8 of the 22
   unmatched chapter-6 placements (same name and transform, different `lmb`).
4. **Class whitelist.** `parse_save_entities.scan_candidates()` only accepts
   classes starting with `id`, `AI_`, `Target` or `func`, so every `tng*`,
   `Volume_*` and `EnemySta_*` entity is invisible to the save route (977
   candidate records in chapter 6).  It should be relaxed (item 8 in the
   README's bug list).
5. **Axis-norm filter.** `0.5 < row_norm < 1.5` rejects aggressively scaled
   entities (204 candidate records in chapter 6, e.g. the 0.0043 plant).
6. **Physics-settled positions.** Movables and pickups may have a slightly
   different origin in the save (0.05–3.3 render units) or a large one if they
   moved (`kn_barchair` 43 units).  The package stores the authored transform.
7. **`SLOT1_entities.json` is stale.** It has 4,456 rows; re-running the current
   parser on `SLOT1_instance5056.bin` gives 5,017.  Use a freshly generated JSON
   for new comparisons.

Second answer key, `SLOT1_instance5056.bin` (`root/chapter/remnants`):

* entity level: **4,414 / 4,456 = 99.06 %** matched against the shipped
  `SLOT1_entities.json` (99.10 % against a fresh parse), rotation agrees for
  4,385; the 42 unmatched rows are damaged save names
  (`idLightnwo3`, `DamaroableEntity`) and settled movables.
* placement level, after the 2026-11-14 name fix: the package route produces
  **5,425 placements** (5,321 LMB + 104 md6; 730 unique meshes; 639 materials,
  0 without decl; 18 entities without a drawable model) from the same
  8,138-record table.  The earlier "22/43 placements" result was the name-shift
  artefact: the old reader looked for `.lwo` resources (which are model paths,
  not resources) and found Havok collision under a neighbouring name.  The
  visual meshes are `generated/models/**/*.bmodel` (LMB); `.dcm` is the Havok
  collision.  Save-derived placements are still only 22 because the save
  parser and the old `.lwo` resolver are unchanged, so use the entity-level
  comparison for this answer key.

---

## 10. All 14 chapter packages

Decoded with `pkg_entities.py`, 0 undecoded records in every package.

| chapter | records | classes | layers | header count | no model | non-unit axis | shear | 2nd transform differs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| an_emergency_call | 12243 | 129 | 33 | 17523 | 1993 | 2 | 1 | 36 |
| remnants | 8138 | 142 | 63 | 11087 | 2427 | 0 | 0 | 28 |
| claws_of_the_horde | 5431 | 148 | 66 | 8365 | 2436 | 0 | 0 | 36 |
| inner_recesses | 13908 | 214 | 109 | 23958 | 5718 | 0 | 1 | 67 |
| losing_grip_on_ourselves | 12479 | 190 | 94 | 15982 | 5201 | 10 | 33 | 38 |
| the_keeper | 8127 | 158 | 61 | 16152 | 3636 | 0 | 0 | 110 |
| a_planted_seed_will_grow | 5186 | 132 | 58 | 10339 | 2211 | 0 | 0 | 76 |
| the_cruelest_intentions | 21142 | 202 | 72 | 27026 | 4735 | 3 | 2 | 108 |
| casualties | 10434 | 154 | 78 | 15208 | 2725 | 0 | 0 | 48 |
| reunion | 11024 | 163 | 70 | 13453 | 4491 | 1 | 1 | 23 |
| the_ride | 6584 | 102 | 20 | 10624 | 1041 | 0 | 0 | 19 |
| the_craftsmans_tools | 8578 | 186 | 65 | 11654 | 3599 | 0 | 0 | 58 |
| ulterior_motives | 8878 | 165 | 59 | 12844 | 3177 | 0 | 0 | 47 |
| an_evil_within | 13248 | 183 | 98 | 16893 | 4185 | 1 | 0 | 108 |

No chapter differs in record format.  "no model" counts are all logic, light,
sound and target classes; no visual class (`idStaticEntity`, `idInstanceEntity`,
`idProp_*`, `idDamageable*`, `idDoor*`, `idGimmick*`) lacks a model in any
package.

Two chapters share a package: `inner_recesses` covers both chapters 4 and 5
(internal map IDs 4 and 5); it is decoded once.

---

## 11. `header_count`

`0x3e6e` (15,982) in chapter 6.  It is **not** the record count: chapter 6 has
12,479 records, and the same value appears in the save snapshot of the same map,
so it is a map-level constant.  Ratios vary per chapter (records 5,186–21,142,
header/records 1.27–1.99).  Tested against `idInstanceEntity` counts,
`idReferenceMap` counts and prefab-named entity counts — no correlation
(`the_keeper`: 8,127 records, only 3 `idInstanceEntity`, header 16,152).
Hypothesis: entities after prefab expansion in the editor's map, or a spawn-arg
count.  Not needed for decoding; still unknown.

---

## 12. Not decoded / open

* The class-schema block between the second transform and the spawn-arg pairs
  (model list header, the four lighting strings `no_light/no_light/world_light/
  no_light`, flag bytes).  Models are found by scanning length-prefixed strings.
* Meaning of the prefix's first three bytes (`01`/`02` package, `03`/`04` save)
  and the u16 array after light-probe-area end marks.
* `header_count` (§11).
* What the second transform means exactly (spawn pose vs open/closed state).
