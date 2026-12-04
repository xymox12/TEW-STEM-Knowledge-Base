# Save-free map placements: where the entity data lives (2026-11-14, updated 2026-11-16)

**Status: map export complete, including emissive materials and lights (commit `287e024`).** The pipeline works from the game install alone for all 15 main-game chapters (14 packages). `export_chapter.py --all --skip-uptodate --textures half` (or the GUI, `export_gui.py`) exports everything (about 16–17 GB). There are 0 unresolved model paths, chapter 9's vegetation is placed, 160 placeholder materials are left, 326 materials are emissive, and 5,758 map lights are exported. Every glb validates. Next: characters (`claude/stage9_character_agent_prompt.md`). **Open fixes from the 2026-11-16 fileroom review: see `claude/fileroom_review_2026-11-16.md`** (scale regex bug, missing ceiling fans, borrowed lights, locker-room bar lights).

> **Correction (stage 6a):** `tango_extract.py` used to mis-read the package string pool. It split the pool *including* its 4-byte count prefix, so every resource name was shifted by the number of NUL bytes in that count (+1, +2 or +3 depending on the package). It's fixed strictly now (read the u32 count, then exactly that many names), and `validate_tango_names.py` checks all 29 packages at shift 0 against 15 payload kinds. This was README bug #20. There are no `.lwo` resources at all.

## Evidence
- Process Monitor traces (`Command_console\dump\traces\ch6_*.CSV`): loading chapter 6 from chapter select, or from a chapter-start save, reads only `game.details`, `inventory.zwei` and `mapstart.zwei` from the save, yet builds the whole chapter. The `.tangoresource` is memory-mapped, so its reads don't show in the trace.
- Answer-key search against the chapter 6 save: `generated/maps/root/chapter/losing_grip_on_ourselves.entitysource` holds 91% of the save's entity names and 99% of its positions as exact big-endian floats.
- Every map package has exactly one `.entitysource` (header `00000005`, starts with `idWorldspawn`).

## Package layout (all 14 packages)
| Resource | Payload | Role |
|---|---|---|
| `generated/maps/root/chapter/<map>.entitysource` | `00 00 00 05` | entity table |
| `generated/models/**/*.bmodel` | `\x18LMB` | static meshes |
| `generated/models/**/*.bmd6model`, `generated/nextgen/characters/**/*.bmd6model` | `\x1a6MM` | animated props and characters |
| `generated/models/**/*.dcm`, `<map>/world.dcm` | Havok | collision |
| `generated/textures/**/*.bimage` | `54 5C …` | textures |
| `generated/decls/**/*.decl` | text | decls; materials at `generated/decls/material/`, md6 defs at `generated/decls/md6def/` |
| `<map>.mapfileinfo` / `.proc` / `.areaprobe` / `.sbsp` / `aas_monster48` | various | map metadata, BSP text, light probes, BSP, navmesh |

## Entity table (stage 5)
- Chained records: a prefix block `[01 xx xx 00 00 00 nLayers, layers, C0C47BBD, size1 BE, size2 BE]`, then the body (class, origin 3× BE f32, axis 3×3 BE f32, name, `entityDef` and spawnargs, a second origin+axis, flags, a model list), then `D7BDC47D`. Layers belong to the record that follows.
- 0 undecoded records in all 14 packages; chapter 6 matches 99.5% of save placements.
- The package includes every state and section layer. State comes from layers, variant entities (`_break` / `_open` / `_closed`), `idTarget_HideController` and the second transform.
- Resolver: `models/A/B.lwo` → `generated/models/A/B.bmodel` (`_ng`, then `_l1.._l3`). For `*.md6` it tries the exact `.bmd6model`, then `<stem>_ng`, then follows `generated/decls/md6def/<stem>.md6.decl`'s `mesh` line.
- Character md6s are excluded from map export by **basename** `^(pl|em|np|cp|am|ch)\d` or `_l1/_l2/_l3.md6`, whatever the path.
- `entityDef` `renderModelInfo.scale` is baked into the axis (row i × scale[i]). Genuine uses: vegetation 1.8× (10,980 sunflowers) and sky domes 10× (19). **Correction (2026-11-16):** the "gimmicks 2×" (66 IV stands, `bg0130`) and "haystacks 5×" (50, `bg0530`) were a bug. The regex at `build_placements.py:147` matched `inertiaScale` in the physics block; their true scale is 1.
- Normal maps are OpenGL-convention.

## Results (final)
| ch | package | records | placeholder materials | emissive materials | lights exported (off) |
|---|---|---|---|---|---|
| 1 | an_emergency_call | 12,243 | 14 | 30 | 455 (6) |
| 2 | remnants | 8,138 | 24 | 16 | 161 (21) |
| 3 | claws_of_the_horde | 5,431 | 24 | 16 | 225 (10) |
| 4/5 | inner_recesses | 13,908 | 17 | 25 | 656 (8) |
| 6 | losing_grip_on_ourselves | 12,479 | 14 | 28 | 326 (11) |
| 7 | the_keeper | 8,127 | 1 | 23 | 705 (11) |
| 8 | a_planted_seed_will_grow | 5,186 | 4 | 15 | 288 (8) |
| 9 | the_cruelest_intentions | 21,142 | 7 | 30 | 475 (10) |
| 10 | the_craftsmans_tools | 8,578 | 5 | 32 | 567 (10) |
| 11 | reunion | 11,024 | 12 | 29 | 462 (56) |
| 12 | the_ride | 6,584 | 11 | 19 | 132 (0) |
| 13 | casualties | 10,434 | 9 | 13 | 378 (12) |
| 14 | ulterior_motives | 8,878 | 9 | 21 | 550 (33) |
| 15 | an_evil_within | 13,248 | 9 | 29 | 378 (12) |

- **Vegetation (chapter 9 only):** 10,980 `tngVegetationEntity` records (sunflower `bg/bg0516.md6`, inline transforms, def scale 1.8×) are written as one `EXT_mesh_gpu_instancing` group, unskinned. `--no-instancing` writes plain nodes instead.
- **Unresolved: 0.** Excluded on purpose (18 records): the test rope (12), the collision-only `exp_liquid_00` (4), and the enemies `em1001`/`em1002` (2).
- **Placeholders left (160):**
  - 84: the decl names an unshipped texture
  - 34: two-texture decal blends
  - 18: sky/dome
  - 24: glass with no usable source
  - 10: neon signs with a diffusemap but no VMTR rect
- Transmaps are used as base colour only when a material has no diffusemap and no VMTR rect. 16 all-black textures are authored black materials and are kept on purpose.

## Emission and lights (stage 8b)
- TEW has no emissive key. Glow is a second additive stage: `addprogram basicadd` (texture `*_add*.bimage`, standalone, not in VMTR) plus `color {r,g,b,a}` (HDR). There are also `_i` illumination maps and `lppbinkpassblend` video screens.
- `environmentadd` is an additive environment/reflection pass and `basicfilter` is a multiplicative filter: **not emission**. `lppsky` is the sky.
- glTF: `emissiveTexture` = `<material>_e.png`, `emissiveFactor` = decl colour, plus `KHR_materials_emissive_strength` when > 1. Decl values are in `extras.emission`. The 4 bink screens get a low emissive (`--screen-emissive`).
- Lights decode save-free from the package's `idLight` records, plus `idProp_MoveableLight` lightInfo (parented to its prop node). They are exported as `KHR_lights_punctual`:
  - color = `lightColor / max`, intensity = `max × 20` (`--light-scale`); candela for point/spot, lux for directional
  - range = `max(lightRadius) / 128` m
  - the spot cone comes from target/right/up
  - raw values are kept in extras
- `lights_off` group: 7 `startOff` lights, 110 zero-colour lights (no changer targets found), and 98 large fill lights (69–933 m radius). 123 are still skipped as bad data.
- Fly-through (`chapter.html`): bloom (UnrealBloomPass) toggle, map-light toggle with a nearest-N cap (default 16; three.js renders black above its shader limit), and a fill toggle. About 75 fps with bloom at cap 16.

## Commits and notes
- Commits: `239eea9` (character fix), `4000b97` (`export_chapter.py`), `3b10449` (GUI), `eaeaad5` (batch), `5068410` (vegetation), `b334953` (resolver), `6c354dc` (transmaps, probes), `89dfd23` (transmap guard, audit), `287e024` (emissive, lights, bloom), `8a07d41` (fileroom fly-through update).
- The fly-through server binds to 127.0.0.1. `flythrough/serve.bat` has the user's own uncommitted edits.
- New Sebastian dance bakes in `dump\characters_fixed\out\` include the helper-rule revision and were **not** swapped into the fly-through (user to decide).

## Optional map extras (not scheduled)
- Neon signs: decode their diffusemap `.bimage` directly, if it ships. `or_searchlight_00` glow is missing because of a decl typo, and `sd_light_06_add_ng` isn't shipped.
- Sky domes could take the cubemap export; decal blends need a two-texture blend.
- Large fill lights are kept off; try enabling them in outdoor chapters (11, 14).
- Collision and AAS navmesh are written up but not built. Header field 0x3e6e is unknown.

## Characters
See `claude/stage9_character_agent_prompt.md`. Known so far:
- Characters live under `generated/nextgen/characters/<prefix>/<id>/model/`.
- `em1001`/`em1002`: 28 joints, ~650 vertices, sharing `em1000_body_c_ng`.

## Side note
Starting chapter 6 from chapter select overwrote the `QUICKSAVE` slot. The decompressed copy of the old `instance8598.zwei` is kept at `dump\saves\QUICKSAVE_instance8598.bin`.
