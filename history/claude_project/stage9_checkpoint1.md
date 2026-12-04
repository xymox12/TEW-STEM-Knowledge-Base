# Stage 9 Checkpoint 1: character scoping (2026-11-16)

Full report on disk: `Command_console/dump/characters/_inventory/checkpoint1.md` (+ inventory_all.json, inventory_chars.md, spawn_by_chapter.json, rigscan.json, renders/, scratch_scripts/). No repo changes yet.

- 14 main packages: 1,709 unique skinned payloads in 636 folders; 209 character folders (pl 64, em 69, np 68, am 5, zz 2, zb 1), 1,157 meshes; 97 spawned by entities.
- Spawn chain: entity_def → entityDef renderModelInfo.model (+lodmodel, AttachingItemList) → md6def init.mesh/inherit → mesh. Entity records also embed `md6Def` part strings (Haunted heads/upper/lower/damage).
- Names (entityDef): pl1000 kid, pl9000 joseph, pl4100 marcelo, pl3100 leslie, pl2020 tatiana (partner04), pl8300 ruvik, em0000_village Haunted (np00xx + parts), em0600 zombie, em1100 chainsaw, em1000 reborn, em8400 boxman, em1200 trauma, em8500 crocodile, em8900 alpha3…
- Unchanged pipeline on pl1000 / np00xx+parts / em8400: unrigged glbs validate; `--id` only works for `pl`; rigged export needs Sebastian's hierarchy file; hair/lash/cornea rules are Sebastian's; collector misses part materials; Haunted base mesh already holds default parts (doubling); Keeper hammer in mesh at origin.
- Stored parent locator valid on 1,709/1,709 payloads; 80 md6defs have helper `expressions` tables.
- Proposals (by reach): character table for any family; generic rigged export from stored parents; materials from exported meshes; decl-driven alpha; entity-record assemblies; attachments option; helper default = bind.
- Leftovers: dump/characters/_p1_pl1000, _p1_np00xx, _p1_em8400 (~220 MB), _inventory (12 MB).
