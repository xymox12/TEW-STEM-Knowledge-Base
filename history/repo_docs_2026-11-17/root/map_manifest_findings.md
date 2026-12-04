# TEW1 map manifest and entity-source findings

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md).

Date: 2026-11-11
Scope: `losing_grip_on_ourselves.tangoresource` (chapter 6), plus a control
check against other chapter packages.

## Result

> **Update (same day):** the package does not ship the payload, but a save
> slot's `instanceNNNN.zwei` is raw deflate and contains the full entity table
> (map name, class, origin, axis, model path, layers). It is parsed by
> `parse_save_entities.py`; see [`save_entity_pipeline.md`](save_entity_pipeline.md).
> The manifest finding below explains why the package-only route was empty.

The packages **name** the entity source and the compiled `.sbsp`, but the
retail install **does not ship their payloads**. They are manifest-only
resources. The only map payloads that are inline are the BSP text
(`.mapfileinfo`), the Havok world collision (`world`), the light-probe model
(`_area1.bmodel`), the area-probe BSP (`.areaprobe`) and the navmesh (`aas`).

This is why `writeEntitiesFile` fails: it wants a text `.map`/`.entities`
source, which was a build-time file and was not cooked into the package.

## Evidence

`losing_grip_on_ourselves.tangoresource`:

| Resource | State | Size / id |
|---|---|---|
| `generated/maps/.../losing_grip_on_ourselves.mapfileinfo` | inline, deflate | 2,096,379 B |
| `maps/.../losing_grip_on_ourselves/world` | inline, deflate | 42,580 B |
| `maps/.../losing_grip_on_ourselves/_area1.bmodel` | inline, deflate | 112,664 B (light probes) |
| `maps/.../losing_grip_on_ourselves.areaprobe` | inline, deflate | 480,504 B |
| `maps/.../losing_grip_on_ourselves/proc` | inline, empty `\x18LMB` stub | 16 B |
| `generated/maps/.../losing_grip_on_ourselves.entitysource` | **manifest-only** | kind 51, id 65,568 |
| `maps/.../losing_grip_on_ourselves.sbsp` | **manifest-only** | kind 419, id 75,187 |

The entry table runs from name index 19084 to 19090:

```
19084  ...mapfileinfo   entry 9646
19085  ...proc          entry 9647
19086  ..._area0        entry 9648
19087  ..._area1        entry 9649
19088  ...areaprobe     entry 9650
19090  ...world         entry 9651
```

Name index **19089** is
`maps/root/chapter/losing_grip_on_ourselves.sbsp` and is skipped. The
`entitysource` name (index 50) also has no entry.

The post-entry 12-byte manifest contains:

```
entitysource : nameIdx 50     kind 51    id 65568
sbsp         : nameIdx 19089  kind 419   id 75187
```

There is no offset or compressed payload in these records, only the build
resource id.

## Controls that rule out the obvious alternatives

- **`.sbsp` is not an entity list.** The only chapter where `.sbsp` is inline is
  `remnants` (33,946 B). It is a Havok tagfile bundle: `hk_2013.3.0-r1`,
  `hkpBvCompressedMeshShape`, `hkpBvCompressedMeshShapeTree`. No entity names,
  no `spawnPosition`, no `renderModelInfo`.
- **`.streamed` is fully accounted for by audio.** The chapter `.streamed` file
  is 308,258,192 B; its directory lists 2,814 audio resources whose stored
  sizes sum to 308,031,262 B plus the 12-byte header = 308,031,274 B, exactly
  the directory offset. There is no unindexed map payload.
- **No text entity data anywhere.** Searching the full 496 MB package for
  `spawnPosition`, `spawnOrientation` and `renderModelInfo` returns zero
  matches.
- **`_area1.bmodel` is probe data**, not geometry: 23 batches, each with a
  3x3 basis, bbox, count, then 60-byte probe records.
- **`.areaprobe`** is plane/BSP-like data, not transforms.

## Public prior art

| Repo | Relevance |
|---|---|
| `wattostudios/GameExtractor` | `Plugin_TANGORESOURCE.java`: the same 16-byte entry table used here; `BMD6MODEL` viewer |
| `Nazar-Okruzhko/ID-Tech-5` | idTech5 `.index/.resources`, `.bmodel`, `.bmd6model`, `.bimage`, `.streamed.resources` (Wolfenstein) |
| `rehan-remade/universal-modder` | idTech5 notes: world geometry is `_world.bmodel`; entity placements are text `.entities` with `spawnPosition`, `spawnOrientation`, `renderModelInfo.model` |
| `Nexusphobiker/The-Evil-Within-2-Editor` | TEW2 package/BDECL extraction, not maps |

No public TEW1 map exporter exists. TEW2 tools handle `.entities`/`.bmap`
because TEW2 ships them; TEW1's retail cook strips them.

## Tool

`Command_console/inspect_map_manifest.py` reads both the entry table and the
12-byte manifest and reports inline vs manifest-only resources:

```powershell
python inspect_map_manifest.py --map losing_grip_on_ourselves
python inspect_map_manifest.py --map remnants
python inspect_map_manifest.py --map losing_grip_on_ourselves --json dump\losing_grip\map_manifest.json
```

## Remaining offline options

1. **Savegame `instance*.zwei`** — the only shipped snapshot that can contain
   entity transforms. The files are high-entropy (encrypted or custom
   compressed); `inventory.zwei` is already readable by `ew_layer_log.py
   --save-info`. This needs a save-format decode, not live memory.
2. **A different build/DLC package** that ships the streamed `.sbsp` or
   `.entitysource` payloads. None of the 30 retail packages here do.
3. **Live transform/model recovery** — explicitly out of scope for this route.
