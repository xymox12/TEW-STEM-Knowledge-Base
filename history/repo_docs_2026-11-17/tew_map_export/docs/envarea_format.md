# idEnvArea / idEnvironment save records (The Evil Within, id Tech 5 snapshot)

Decoder: `envarea_records.py` (reuses `light_records.decode_light_block`), output `envarea.json` (45 areas + 18 idEnvironment).

## Member tables (EvilWithin.exe, reflection entries of 0x40 bytes: type-name ptr, ?, name ptr, size<<32|offset, flags)

* Class records (file 0x1eb5920): `idEnvArea` super = `idLight`, instance size 0x5f0 = **same as idLight**. idEnvArea adds no members:
  its saved member dump is the idLight dump (table at file 0x20a29c0, see light_format.md). The record layout is therefore
  identical to a light record; only the entityDef string differs (`environment/envarea` instead of `light/point`), anchor
  O = end-of-entityDef + 424 = lightOrientation, still valid (checked on all readable records).
* `idEnvironment` (entityDef `func/environment`, super idEntity, size 0x3f0): members (table around file 0x200ad80):
  `isLoadActivate` @992 (flags 0x40000, not serialised), `envEffectsDecl` ResourcePtr<const idDeclEnv> @1000 (0x300000, serialised).
  Record = generic idEntity dump + ResourcePtr (`00`,"env",decl name) + layer strings.
* `idDeclEnv` (decl, 208 bytes: file 0x1fde280) is a generic parameter block: `idParmBlock parmBlock`@104, `idStr parentDeclName`@160,
  `float blendDuration`@200. It stores render-parm overrides by name. Parm names present in the exe that an env decl can set:
  `envMapStrength`, `envMapDiffuseStrength`, `envMapSpecularStrength`, `envMapAmbientStrength`, `envMapCharacterAmbientStrength`,
  `ambientEnvMap`, `userEnvMap`, `dynamicEnvMap`, `envmapColorScale`, `envScale`/`overrideEnvScale`, `ambientSkyColour`,
  `ambientGroundColour`, `exposure`, tone/colour-grade parms (`cbShadows`, `cbMidtones`, ...). The decl text is not in the package
  (only 16-byte stubs `\x18LMB`+zeros), so none of these values can be recovered.

## What an envarea instance carries (all 45 decoded; fileroom ones in bold)

| Field | Meaning / observed |
|---|---|
| header origin / axis | volume centre (render units, /128 = local) and orientation (idMat3 rows = local axes in world) |
| `lightRadius` (idVec3, render units) | **half extents of the volume box along the entity's local axes** (not a light radius). Fileroom: area_1 (203.8,173.4,164), area_2 (543.1,375.9,164), area_15 (302.5,282.2,164) = (1.59,1.35,1.28), (4.24,2.94,1.28), (2.36,2.20,1.28) local units |
| `lightColor` | (0,0,0,1) in every readable envarea (the "light" part is unused) |
| `envEffectsDecl` | ResourcePtr<const idDeclEnv>: **the environment**. type string `env`, name e.g. `ng_saveroom_s00_fileroom` (null in 13 records) |
| `lightCenter/lightOffset` | 0; `lightOrientation` identity; `lightType`, `startOff` etc. are idLight defaults; `isVolume` false, volume* = defaults |

Fileroom evidence that the box semantics are right: 16 sample points of the fly-through route all lie inside the union of the three fileroom
areas (area_1 NE corner, area_2 main hall/west, area_15 archive), with local-axis half extents and idMat3 rows = local axes.

Areas 1, 2, 15 (layers `saveroom_base` / `saveroom_fileroom`): origin z 0.75, z half-extent 1.28 (world z -0.53..2.03), all `env/ng_saveroom_s00_fileroom`.

## Env decl names in the 45 areas
`ng_saveroom_s00_fileroom` 3, `_default_/market04gate_ng` 5, `mo/mo_market01_ng` 5, `ng_market_main_test` 2, `mo/mo_market06_ng` 2,
`mo/mo_market05_ng_ver2` 2 (+`_ver3`), `ng_remnants_faveroom_hallway` 2, `ng_remnants_erooroom_hallway` 1 (damaged "faveroom"), `_saveroom_/s00_operation` 1,
`ye/last_asylum_real_stem` 1, `ng_fort_room3`, `ng_market_hut`, `ng_market_main_underground`, ... null 13 (8 of those are long/damaged
records where the member walk desyncs after `lightType`; 5-6 are truly null).
idEnvironment: `ng_saveroom_s00_ch2_start`, `ng_saveroom_s00_ch5_start` (2), `ng_saveroom_ch6_afterboxman`, `_saveroom_/s00_tatiana_gone`, `_saveroom_/s00_blackout_grayscale`, `ng_windmill`, ... (5 damaged).
Naming pattern: old-style decls `_saveroom_/s00_*` (legacy, env/saveroom/hallway_00 era) pair with new-gen `ng_saveroom_s00_*`; ng decls go with `env/ng_env_maps/...`.

## bimage env cubemap format (see `bimage.py`)
Big-endian; header 0x2e bytes (stamp, 0x09, "MIB", flags=2, w, h, 0, format 5=BC1, 01, 10, mipCount 5, 1) then 30 records
(5 mips x 6 faces, mip-major): `u32 mip, u32 face, u32 w, u32 h, u32 size, data`. BC1 only. Only 5 mips are stored (512 -> 32, 256 -> 16, 128 -> 8, 64 -> 4).
Face order PX,NX,PY,NY,PZ,NZ = game +X,-X,+Y,-Y,+Z,-Z (Z-up); stored images need `FACE_K=(7,5,6,4,5,7)`
(k%4 x rot90 CCW, then horizontal flip when k>=4) to become inside views (image-up = +Z; for +-Z faces image-up = +X). Verified by edge
continuity over all 8^6 orientation combinations on 20 maps (unique minimum, identical k on every map).
