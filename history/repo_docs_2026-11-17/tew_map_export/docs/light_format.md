# idLight save-record format (The Evil Within, id Tech 5 snapshot)

Decoder: `light_records.py` (`parse_lights(records.bin, records.json)`), output `lights.json`.
Plots: `lights_topdown.png` (whole chapter), `lights_topdown_fileroom.png` (zoom, local x -10..1.5, y -1..9.5).
Scratch analysis scripts are in `work/` (not needed).

## How the layout was established

The record is not a tag/length format. After the generic idEntity header it is a flat, sequential dump of the
*saved* members of the class, in declaration order. The member order, types and sizes come from the reflection
tables in EvilWithin.exe (a 0x40-byte entry per member: type-name ptr, name ptr, size|offset, flags).
The idLight member list is at file offset 0x20a29c0 (VA 0x1420a43c0), idEntity at 0x1f7e240,
idLight::idSoundInfo at 0x2023980, idLight::wsMegaShadowOpts_t at 0x2022dc0, vlsLightRenderParms_t at 0x1faea00,
lightType_t enum at 0x1f1dc90 (LIGHT_POINT=0, LIGHT_SPOT=1, LIGHT_PARALLEL=2). Members with flags 0x300000/0x200000/0x2300000
are serialized; 0x40000 members (index, name, renderLight, fadeFrom...) are not.
The data was then checked against this schema on all 209 idLight records (see evidence column).

Encoding rules (all verified):
- floats and u32/enums: **big-endian**; bool: 1 byte (0/1); idVec3 = 3 floats; idMat3 = 9 floats; idColor = 4 floats RGBA.
- strings: LE u32 length + bytes.
- `ResourcePtr<>`: byte `01` = null; byte `00` + str(type) + str(name) = non-null (e.g. `00 "material" "lights/fire/roundfire_1"`).
  This is why record length varies (695 vs 734 bytes: a lightMaterial is present).
- Snapshot damage: some bytes are replaced by ASCII filler (`b c e g h i j k`, mostly `h`/`j`, a run like `g hhhh`), position-preserving.
  Floats containing two adjacent filler bytes are treated as unrecoverable (value None, listed in `damaged_fields`).

## Record map (offsets relative to E = end of the entityDef name string, e.g. after "light/point")

Name end -> `00 09 00 00 00 "entityDef"` + `0b 00 00 00 "light/point"` = entityDef ResourcePtr (the idEntity member).
Some records (74 of 209) have the "entityDef" key damaged, which is why `entity_def` is null in records.json; the def string is still there.

| Offset | Size | Type | Field (source) | Notes / evidence | Conf. |
|---|---|---|---|---|---|
| E+0x00 | 4 | u32 BE | idEntity::loadingPriority | always 2 (also in static/other records) | high |
| E+0x04 | 12 | 3xf32 BE | idEntity::spawnPosition | identical to header origin in all 209 lights and in 45/45 static+other records | high |
| E+0x10 | 36 | 9xf32 BE | idEntity::spawnOrientation | = header axis | high |
| E+0x34.. | ~0x130 | mixed | rest of idEntity: megaMeshEnabled, flags, targets, renderModelInfo (contains the 4 light-group strings `no_light, no_light, world_light, no_light`, identical in all 198 decoded lights), clipModelInfo, bindInfo | generic entity state, identical across lights; not decoded further | medium (identity), not needed |
| O-59..O-55 | 5 | bytes | idLight members before megaShadowOpts (not in the saved table; probably tail of bindInfo) | values `01 00 01 00 00` | unknown |
| **O = E+424** | | | **anchor: lightOrientation**; fixed distance in every undamaged record (checked on 176 records) | |
| O-54 | 2 | bool x2 | idLight::megaShadowOpts {megaWorldCacheAlwaysDirty, megaDynamicCubeMap} | both 0 | high |
| O-52 | 16 | 4xf32 | **lightColor** (idColor RGBA) | alpha = 1.0 in all 205; max(R,G,B) is an integer in 84% of lights (0.5, 1, 2, 3, 5, 10, 20): colour = hue x brightness. 91% have R >= B (warm) | high |
| O-36 | 12 | 3xf32 | **lightRadius** (idVec3, render units) | median (145,150,140), p5 52/36/22, p95 414/502/320. Anisotropic (ellipsoid), only 3% isotropic. | high (field), medium (exact semantics: per-axis half extent in light-local axes) |
| O-24 | 12 | 3xf32 | **lightCenter** (render units) | median abs ~1 unit, 8% exactly 0, up to ~170. Offsets the shading origin from the entity origin. In fileroom_vr00_light_point_8 centre (0,-146,-176) moves the light from 172 to 25 render units from a lamp fixture. Weak statistical support overall (better for 50% of lights, worse for 39%). | medium |
| O-12 | 12 | 3xf32 | lightOffset | 0 in all readable lights | high (position), meaning low |
| O | 36 | 9xf32 | lightOrientation (idMat3) | identity in 188/188 readable lights | high |
| O+36 | 60 | 15xf32 | **spotLight** {target, right, up, start, end} (5 idVec3) | default (64,0,0),(0,-64,0),(0,0,64),0,0 for most point lights; real frustum for spots: e.g. target (720,72,-112) len 732, right (56,-552,-8), up (48,0,304). Pointing down (z<0) for ceiling spots. target/right/up are mutually near-orthogonal | high |
| O+96 | 1 | bool | noShadows | 114 true / 89 false | high |
| O+97 | 1 | bool | noSpecular | 21 true | high |
| O+98 | 4 | f32 | forwardLightInfluenceScale | 1.0 (one 0.0) | high |
| O+102 | 4 | f32 | **falloffExp** | two regimes: 0.2..4 (187 lights, typical 1, 1.5, 2) and 100..2000 (14 lights, mostly warm fire/bulb lights: 500, 700, 900, 1000, 2000). Name per reflection table is falloffExp; the large values are unexplained. | medium |
| O+106 | 4 | f32 | **penumbraAngle** | 1.0 for ordinary points; 10/15/20/25/30/35/50 for spot-like lights (degrees, presumably) | high (field), medium (units) |
| O+110 | 1 | bool | bEnableTransmissionShadows | | high |
| O+111 | 12 | 3xf32 | transmissionScale, specularScale, specularFresnelScatteringScale | specularScale 1.0 (160), 2.0 (24), 0.5 (6) ... | high |
| O+123 | 4 | u32 | shadowMapQualityLevel | 0 | high |
| O+127 | 2 | bool x2 | bAffectsForwardLighting, bOnlyForwardLighting | | high |
| O+129 | 4 | f32 | particleScale | | high |
| O+133 | 1 | bool | forceLightCachePriority | | high |
| O+134 | 1+4+4 | bool,f32,f32 | vlsRenderParms.isVLSLight, vlsIntensity (1.0), vlsShadowPower (4.0) | 2 lights with isVLSLight=1 | high |
| O+143 | var | ResourcePtr | vlsRenderParms.vlsPropertyDecl | null in all | high |
| next | var | ResourcePtr | volumeEffect | null | high |
| next | 1 | bool | forceCubeDynamicLight | | high |
| next | 4 | enum BE | **lightType** | 0 LIGHT_POINT (155), 1 LIGHT_SPOT (16), 2 LIGHT_PARALLEL (1, the only `light/parallel`). Enum values from exe table. 16 lights named `*_point_*` with def light/point are overridden to SPOT at instance level. 33 lights have this field's low byte under filler -> type unknown (assumed from entityDef). | high |
| next | 4 | enum BE | lightClass | 0 everywhere readable | medium |
| next | 1 | bool | **startOff** | false in 189, unreadable in 16, true in none, so every decoded light is "on" | high |
| next | var | ResourcePtr | **lightMaterial** | null in 156; `lights/dirtybulb1` 19, `lights/flicker/flicker_1` 10, `lights/bulb/kn_bulb_1` 9, `lights/fire/roundfire_1/2` 4, `bc_roundfire_ng_*` 2, `kn_bulb_2` 3 | high |
| next | 8 | f32 x2 | iesPowerScale, iesAreaScale | 1.0, 1.0 | high |
| next | var | ResourcePtr | envEffectsDecl | null | high |
| next | 1+var | ResourcePtr, bool | soundInfo {shader, waitForTrigger} | null, false | high |
| next | 4 | f32 | lightGenAreaScale | 8.0 | high |
| next | 12 | 3xf32 | dynamicModelLightingScale | 1,1,1 | high |
| next | 1 | bool | slowLight | | high |
| next | 4 | f32 | staticSpecularScale | 10.0 | high |
| next | 12 | 3xf32 | staticSpecularVector | (0,0.707,0.707) | high |
| next | 2 | bool x2 | additiveBlendLight, bakedParallelShadows | | high |
| next | 4 | u32 | environmentID | 0 | high |
| next | 4 | f32 | **maxVisibleRange** | 0 (59, = unlimited), 400, 500, 600 (24), 900, 1500, 3000 (24), 6000 (26) | high (field), medium (0 = no limit) |
| next | 1 | bool | isVolume | true in 6 | high |
| next | 4+16 | u32,4xf32 | volumePriority, volumeIntensity (1), volumeScale (2), volumeVisibleRange (3000), volumeFadeRange (200) | defaults | high |
| next | ~25 | | tail bytes `d7 bd c4 7d ...` then layer strings (`mapcontrol/...`) | generic | - |

The saved table ends with volumeFadeRange; the tail (`01 02 02`/`04 00 02 ...`, then the layer strings) belongs to later generic state (layers).

Verification that the layout is right: after the last field the layer string `mapcontrol/...` follows in all undamaged records;
every numeric default in the table (1.0, 4.0, 8.0, 10.0, 0.707, 3000, 200, 2.0) lands exactly where the schema says it should.

## Coordinate / unit conventions

- Header origin: render units, 128 render units = 1 map unit (z up; ceiling lamps have spot target z < 0).
- lightRadius, lightCenter, spot vectors are render units in the light-local frame. In `lights.json`:
  `radius_local`, `center_offset_local` = render/128, `shading_origin_local` = origin + lightCenter rotated by the header axis (idMat3 rows = local axes) / 128.
  `spot_dir_world`, `spot_half_angle_deg` (atan(|right| or |up| / |target|)), `spot_range_render` = |target|.
- No separate intensity field exists: brightness is in lightColor itself. For glTF KHR_lights_punctual use
  `color_normalized` (= rgb / max) and intensity proportional to `intensity` (= max(rgb)); the absolute photometric
  scale is not known (see open questions).

## Counts (209 idLight records)

- decoded with core fields (colour, radius, centre) intact: **205**; not usable: 4 (2 `ng_000_light_*` records that are mostly filler, plus `light_inside_b_03`, `fileroom_vr00_light_point_35` with a damaged radius/centre).
- types (all 209 idLight records): LIGHT_POINT 192 (33 of them have an unreadable type byte and are assumed point from the entityDef), LIGHT_SPOT 16, LIGHT_PARALLEL 1.
- 32 type-0 (point) lights carry non-default spot data and penumbra 10-50: leftover editor parameters, ignored for point lights.
- plus 34 `idLightProbeArea` records (not idLight; probe volumes; not decoded) and 2 `entity_def == func/emitter_tango` rows that are really `light/point` lights whose slice swallowed the following emitter entity.
- the `entity_def = null` group (74 records) are ordinary idLight records whose "entityDef" key bytes were damaged; the def string `light/point` (or `light/parallel`) is intact further on.
- 188 decoded lights are in a layer; 17 are not (mostly the damaged ones, e.g. `st21_gd?cave_*`, `market_light_*_281..286`).

## Sanity checks done

- Fileroom lights sit 17-40 render units from lamp fixtures in many cases (e.g. fileroom_vr00_light_point_37 vs hg_asylumlamp 17; _15 vs hg_light_02 32; desk lights vs jn_desklamp 33). Median nearest-fixture distance over all lights is 252 render units because only 81 fixtures are listed and many lights are fill lights.
- Colours are warm for lamps (e.g. (4.0,2.56,0.8), (3.5,2.15,0.4)), cool blue for the lobotomy/lab lights (1.5,3.6,5.0), neutral for ambient fills.
- The parallel light is bluish (0.19,0.31,0.59): moonlight-like.

## Open questions

1. falloffExp bimodal (0.2-4 vs 100-2000): either a second meaning for lights with an animated lightMaterial or a different falloff mode. Not resolved; use as-is only for the <10 group.
2. Absolute brightness scale of lightColor (HDR, max 20) and mapping to glTF candela/lux. Unknown; relative values are consistent.
3. Exact frame of lightCenter / lightOffset / lightOrientation relative to the entity axis (identity for all readable lights; header axis is non-identity for 27 lights). Evidence for origin + rotate(center) vs plain origin is weak.
4. lightRadius semantics for spot lights (ellipsoid vs frustum bound) and units of penumbraAngle (degrees assumed).
5. 33 lights with unreadable lightType and ~16 with unreadable startOff; defaults assumed (point, on).
6. Five bytes before megaShadowOpts and the ~0x130-byte idEntity body (flags, targets, renderModelInfo, clipModelInfo, bindInfo) were not decoded in detail; the four light-group strings are constant.
7. idLightProbeArea (34) per-instance data not decoded.
8. Records longer than ~1000 bytes are padded with the next entity; only the first block is used, which is correct.
9. `ng_000_light_light_point_13/16` and `st21_gd?cave_*` are heavily damaged; their values should not be trusted.
