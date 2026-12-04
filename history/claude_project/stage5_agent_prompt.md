# Stage 5 agent prompt: decode the packaged entity table

Handed to the user's own agent on 2026-11-14. Background and evidence: `claude/save_free_entities_finding.md`.

````markdown
# Task: decode The Evil Within's packaged entity table (stage 5 of the save-free map route)

## Background
We export The Evil Within (2014, PC, Epic build) chapter maps to glTF. The pipeline is in
`tew_map_export\` (start with its `README.md`).
Until now, entity placements came from a save file (`instance*.zwei`), which most users won't have
for most chapters. We have just found that every chapter package ships its full entity table.
Your job is to decode it and prove it can replace the save.

### What is already established (don't re-derive)
- Each chapter `base\<chapter>.tangoresource` contains exactly ONE entity-table entry. Its
  decompressed payload starts with `00 00 00 05` and has `idWorldspawn` within its first 64 bytes.
  **Find it by that content signature, not by name.** The package index labels it wrongly
  (e.g. `generated/decls/loadanimation/saveload/loading.decl`, or `loadAnimation`); the labels look
  shifted by one entry. It always sits right after the `loadAnimation` decl. In chapter 6
  (`losing_grip_on_ourselves`) it is entry 31: 997,790 B compressed, 9,899,845 B decompressed.
- Read packages with `tew_map_export\scripts\tango_extract.py` (`Package(path)`, `.entries`,
  `.name_of(a)`, `.payload(i)`).
- Answer-key check on chapter 6 against the save-derived table
  `Command_console\dump\saves\QUICKSAVE_entities.json` (8,786 rows): 91% of entity names and 99%
  (8,680/8,770) of positions appear in the entry. Positions are stored as **big-endian float32
  in render units** (`origin_render` in the JSON). `origin_local` is about render/128.
  Most of the missing names are artefacts of our save parser (`phaseorl…`, `…?0`), not missing data.
- First look at the record layout (UNVERIFIED, confirm or correct it). Strings look like
  little-endian u32 length followed by bytes; floats are big-endian. For `market_cliff07_2`:
  ```
  ... 02 e5 00 00 02 d5 | 0e 00 00 00 "idStaticEntity" | origin 3x BE f32 | axis 9x BE f32 |
  10 00 00 00 "market_cliff07_2" 00 | 09 00 00 00 "entityDef" | 2b 00 00 00
  "environment/st/terrain/mo_terraincliff_12_t" | 00 00 00 02 | origin+axis repeated | flags ... |
  32 00 00 00 "models/envobjects/terrain/mo_terraincl..."
  ```
  The payload header after `00 00 00 05` is `00 00 3e 6e ...`. 0x3e6e = 15,982 may be the record count.
  The worldspawn record carries the layer lists (`mapcontrol/...`). A companion entry
  (chapter 6 entry 9645, labelled `goresetting/default.decl`, 788,907 B) holds the same names without
  positions; it may be a name or layer table, so check whether you need it.
- Evidence and traces: `Command_console\dump\traces\*.CSV`; summary in the project note
  `save_free_entities_finding.md` (if you can't see it, everything important is repeated here).

## Scope
Only the 15 main-game chapters, which are 14 packages because two chapters share `inner_recesses`.
Confirm the chapter→package mapping from `Command_console\nextmap.md`. Ignore DLC, `title*`,
`dlc_box_stage*` and `modelviewer*`.

## What to build
1. `tew_map_export\scripts\pkg_entities.py`: given a chapter package, find the entity-table entry
   by signature and decode every record into the **same JSON schema that `parse_save_entities.py`
   produces** (name, class, entity_def, models, layers, origin_render, origin_local, axis, plus
   anything extra under new keys), so the existing downstream steps can take it unchanged. Report
   any record it can't decode (count, offset, class) instead of skipping it silently.
2. `tew_map_export\docs\pkg_entities_format.md`: the record format as you verified it, with the
   evidence for each field, and what's still unknown.
3. A switch in the placements step (`build_placements.py`, or whichever step reads the save today;
   check the README) to take entities from the package instead of a save. Keep the save route working.

## Validation (pass mark)
- **Chapter 6:** rebuild placements from the package and compare with the save-based placements
  (README step 2 output; currently 4,084 placements). Pass = ≥95% match on model and position
  (tolerance 1e-3 render units; rotation matrix agrees). List every mismatch by class and explain the
  main groups. Some differences are expected and fine if explained: the save was made mid-chapter (fort),
  so state-dependent entities can differ.
- **Second answer key:** `dump\saves\SLOT1_entities.json` (from `SLOT1_instance5056.bin`, map ID 2 =
  `remnants`). Run the same comparison there.
- **All 14 packages:** decode each one, then report record counts, undecoded records, class
  histogram and layer count. Flag any chapter that differs in format.
- Run `validate_glb.py` on one chapter 6 glTF built from package-sourced placements.

## Rules
- **Never run `EvilWithin.exe`.** (The texture decoder is emulated with Unicorn; you don't need it here.)
- No third-party binary downloads or external modding tools.
- Python packages go into the user's PyCharm project venv, never the global Python. Ask if you can't find it.
- Don't delete files on the PC; leave leftovers and list them. Don't modify the game install or the save folders.
- Repo rules for `tew_map_export`: code and docs only, so everything extracted from the game stays
  git-ignored. Outputs go under `Command_console\dump\`. No personal names, user names or user paths in
  files or commit metadata, so use a neutral git author. Update `README.md` so every output can be
  regenerated. Don't create a second copy of a script; edit the one in `tew_map_export\scripts`.
- Delegate bulk listing, grepping and doc-writing to a cheaper model where it's up to the job.

## Checkpoints: STOP after each one and wait for the user's reply
Each checkpoint gets a short report: what you found, evidence (counts, offsets, examples), open questions,
and what you plan next.
1. **Format decoded** for chapter 6: record layout, record count vs header, undecoded records.
2. **Chapter 6 + remnants validation** against the saves, with the mismatch breakdown.
3. **All 14 packages decoded**, the placements switch added, README/docs updated, committed.
````
