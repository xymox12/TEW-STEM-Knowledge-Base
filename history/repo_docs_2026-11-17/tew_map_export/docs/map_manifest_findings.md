# TEW1 map manifest and entity-source findings

> Reading order: [`TEW_MAP_PIPELINE_INDEX.md`](TEW_MAP_PIPELINE_INDEX.md).

Date: 2026-11-11, corrected 2026-11-14.

**Correction (2026-11-14):** the original conclusion below ("the package names the
entity source and `.sbsp` but does not ship their payloads") was **wrong**. It was
caused by a string-pool bug in `tango_extract.py`: every resource name was reported
1–2 entries early (README bug #20, `docs/resource_format.md` §1). The package
**does ship** both. The historical text is kept at the end for reference.

## Result (verified after the name fix)

Every map package ships:

| resource | payload | role |
|---|---|---|
| `generated/maps/root/<...>/<map>.entitysource` | `00 00 00 05` entity table, 4.0–16.6 MB | **the full entity list** decoded by `pkg_entities.py` (stage 5) |
| `generated/maps/root/<...>/<map>.mapfileinfo` | `00 00 00 05` metadata table, 560 KB–2.1 MB | map metadata (counts; not decoded) |
| `maps/root/<...>/<map>/<map>.proc` | `mapProcFile005` text, 0.4–2.1 MB | processed BSP |
| `maps/root/<...>/<map>/_area0.bmodel`, `_area1.bmodel` | 16-byte `\x18LMB` stubs | empty placeholders |
| `maps/root/<...>/<map>/<map>.areaprobe` | `LPP\x04`, 12 KB–790 KB | light-probe batches (step 4c) |
| `maps/root/<...>/<map>.sbsp` | `SND\x09`, 3 KB–840 KB | the sound/static BSP — **not** an entity list |
| `generated/maps/root/<...>/<map>/world.dcm` | Havok 2013 tagfile, 30 KB–120 KB | world-brush collision |
| `generated/maps/root/<...>/<map>/aas_monster48/<map>.aas_monster48` | `2SAA`, 0.2–1.5 MB | AAS2 navmesh |
| `maps/default.bgt` | 112 B, `Light_Prepas…` | light/global table |

Chapter 6 (`losing_grip_on_ourselves`) sizes: 9,899,845 / 788,907 / 2,096,379 /
112,664 / 480,504 / 42,580 / 1,507,814 bytes. The entity table is entry 31 in the
package directory and its real name is
`generated/maps/root/chapter/losing_grip_on_ourselves.entitysource`; `find_entity_entry()`
still locates it by content (`00 00 00 05` + `idWorldspawn`) because that is robust
against index mislabelling, but the name is now correct too.

## What the old "manifest-only" finding actually saw

The 2026-11-11 notes were produced with the shifted names. With the fixed reader:

- `.entitysource` is inline (the stage-5 payload).
- `.sbsp` is inline; it is an `SND\x09` BSP, not an entity list. The old finding
  that "remnants' `.sbsp` is a Havok tagfile bundle" is also a mislabel: the
  Havok block is `world.dcm`, and the entry the notes called `.sbsp` was the
  next name in the shifted pool.
- `.mapfileinfo` is the small `00 00 00 05` table; the `mapProcFile005` text is
  `.proc`.
- `_area1.bmodel` is a 16-byte stub; the LPP light-probe data is `.areaprobe`.

## Controls that still hold

- `.sbsp` is not an entity list: `SND\x09` binary BSP, no entity names or
  `renderModelInfo`.
- `.streamed` is audio only: the chapter `.streamed` file's directory accounts
  for its payloads (2,814 audio resources in chapter 6).
- `writeEntitiesFile` cannot work: it wants the **text** `.map`/`.entities`
  source, which was a build-time file and is not cooked into the package. The
  shipped form is the compiled `.entitysource` table.

## Public prior art

| Repo | Relevance |
|---|---|
| `wattostudios/GameExtractor` | `Plugin_TANGORESOURCE.java`: the same 16-byte entry table used here; `BMD6MODEL` viewer |
| `Nazar-Okruzhko/ID-Tech-5` | idTech5 `.index/.resources`, `.bmodel`, `.bmd6model`, `.bimage`, `.streamed.resources` (Wolfenstein) |
| `rehan-remade/universal-modder` | idTech5 notes: world geometry is `_world.bmodel`; entity placements are text `.entities` with `spawnPosition`, `spawnOrientation`, `renderModelInfo.model` |
| `Nexusphobiker/The-Evil-Within-2-Editor` | TEW2 package/BDECL extraction, not maps |

No public TEW1 map exporter exists. TEW2 tools handle `.entities`/`.bmap`
because TEW2 ships them; TEW1's retail cook ships the compiled
`.entitysource` instead, which `pkg_entities.py` decodes.

## Tool

`Command_console/inspect_map_manifest.py` reads the entry table and reports
inline vs manifest-only resources. Its old output is affected by the name
shift; re-run it against the fixed reader before trusting the labels.

```powershell
python inspect_map_manifest.py --map losing_grip_on_ourselves
python inspect_map_manifest.py --map remnants
python inspect_map_manifest.py --map losing_grip_on_ourselves --json dump\losing_grip\map_manifest.json
```

## Historical text (2026-11-11, superseded)

> The packages **name** the entity source and the compiled `.sbsp`, but the
> retail install **does not ship their payloads**. They are manifest-only
> resources. ... The only map payloads that are inline are the BSP text
> (`.mapfileinfo`), the Havok world collision (`world`), the light-probe model
> (`_area1.bmodel`), the area-probe BSP (`.areaprobe`) and the navmesh (`aas`).

That paragraph is what a 1–2 entry name shift does to a manifest reader: every
payload was attributed to the next name in the pool. The entity table has been
in the package all along.
