# Light probes (`LPP\x04`), probe-area volumes (`.areaprobe`), envareas and environment cubemaps

Summary. A chapter's light probes are an `LPP\x04` blob (~~`..._area1.bmodel` in the package~~ → `<map>.areaprobe` in the package [data, 2026-11-17 listing; not yet decoded by a run of `light_probes.py` on this file, see MAPF-OI-29 and IDX-02 in s.4]; `_area1.bmodel` is a 16-byte LMB stub; 112,664 B in chapter 6, 2026-11-17 listing of losing_grip_on_ourselves)
holding 23 oriented boxes ("batches") and 1,853 probes, each with 12 spherical-harmonic-style coefficients per
channel group. The file stores L0 + L1 only (the L2 bands are dropped on save). Batches are the authored
`idLightProbeArea` volumes. Coefficient sign and absolute scale are not proven. Fileroom (st50) has **no probes in
this file**; the fly-through falls back to ambient. `idEnvArea` volumes reuse the idLight record and carry an
environment decl (`env`), whose values are not in the package. Env cubemaps are BC1 `bimage` format 5.

Evidence tags: [data], [static], [in-game], [assumption], [open].

## 1. Light-probe file `LPP\x04` (`probe_format.md`)

All values big-endian. Game coordinates Z-up; local = render / 128. Decoder: `light_probes.py`.

| Offset | Type | Meaning |
|---:|---|---|
| 0 | char[4] | `LPP\x04` (`4C 50 50 04`) |
| 4 | u32 | `numBatches` (23 in chapter 6) |
| 8 | batch[23] | variable length (below) |
| end | f32 | trailing `1.0` (`3F 80 00 00`), written after the last batch; probably a global scale, unused [data] |

Batch (64 + 60 * count bytes):

| Rel. offset | Type | Meaning |
|---:|---|---|
| 0 | f32[9] | basis, row-major 3x3 (identity in all 23 batches) |
| 36 | f32[3] | box centre, render units |
| 48 | f32[3] | box half-extents along the basis axes, render units |
| 60 | u32 | probe count |
| 64 | probe[count] | 60 bytes each |

Probe (15 f32):

| Float | Meaning |
|---|---|
| 0..2 | position x, y, z (render units, Z-up) |
| 3..6 | red channel: c0 (DC), c1, c2, c3 |
| 7..10 | green channel |
| 11..14 | blue channel |

Channel-major (R0..R3, G0..G3, B0..B3), not interleaved. The count of probes in the chapter: 1,853 [data].

### 1a. Writer and loader (static)

- Writer at `0x1402204B0` (exe addresses; build: the KB analyses only the retail `EvilWithin.exe`, 39,395,328 B, sha256 `6310988039db…`, paths.md; the probe source doc does not restate the build (2026-11-24, review)): magic `4C 50 50 04`, batch count (u16), then per batch an 80-byte in-memory struct (basis +0x18,
  centre +0x00, half +0x0C, count u16 +0x48). Per probe (120-byte struct: position + 3 x 9 floats, L2) it calls
  `0x140221820` with flag 1, which writes the position and only **4 coefficients per channel** (flag 0 would write 9).
  So L2 is dropped on save [static].
- The loader complains "uses RamamoorthiHanrahan SH Coeff!! Please bake this area again" for the old (L2, 120-byte) probe
  format. The v4 format is the non-RH convention (not irradiance-convolved with the RH band weights) [static].
- The volume builder at `0x140243EC0` computes `abs(basis) * half` -> world AABB [static].

### 1b. Batches are authored volumes (proved)

- Every probe lies inside its batch box (100%) [data].
- Batch box centre = **entity origin + volume-mesh bbox centre**; half-extents = volume-mesh half-size. Exact to < 1 unit for
  20 of 23 batches (checked against `editor/lightprobearea` LMB meshes and `lights.json` probe_area origins) [data].
- Naming quirk: mesh `..._probearea_K` is the volume of entity `..._probearea_(K+1)` (batch 1 = entity `fort_..._2` with mesh
  `fort_..._1`) [data].
- Three batches have no mesh file (b0 = entity fort_1, b12 = fort_13, b18 = market_undergrd_01). Their boxes are consistent
  with the entity origin within 6-174 units, unverified [data/assumption].
- Coverage: fort entities 1-14 and 16-19 give 18 batches (b0-b17; entity 15 has none; entity 12, on layer `field_b`, still has
  b11). Market gives 5 of 8 entities (b18-b22). `st22` (7 entities) has no batch here [data].
- Parent areas: batches 12, 13, 16 and 17 are big boxes (up to 3478 x 3009 x 1100 render units) containing the same probe
  positions as smaller leaf batches. Coefficients at shared positions are identical (< 0.2%) for b12/b2, b13/b1, b14/b3 but
  differ (DC ratio 0.1x-4x) for b13/b0, b16/b4-9, b17/b10-11, i.e. a second bake with different inputs. Use the smallest
  containing volume as primary. Why they differ is [open].
- Grid: nominal 100 render-unit (0.78 local) lattice in b3, b8, b10; others are partly nudged out of solids or coarser
  (~175 in b21, ~35 in b2). The game resamples into 3-D volume textures (exe: `probeVolume0..8`, `probeVolumeCellNum/CellSize/Base`) [static, data].

### 1c. Coefficient convention (what is proven and what is not)

Proven or strongly supported [data]:
- 12 numbers = 3 channels x (L0 + three L1). Same-index coefficients correlate across channels (0.73-0.91). DC is positive in
  all 5,559 channel values.
- The stored numbers behave as pre-multiplied polynomial coefficients `L(n) = c0 + c . n` (basis constants folded in), not raw
  Y_lm. With the radiance constants 23% of values would go negative; with the stored form 4.7% do. Moderate confidence.
- Values are linear HDR (DC 0.004-0.35).

Not proven [open]:
- **Sign and axis of L1.** Working hypothesis `dir_to_light_game = (c3, -c1, -c2)`. x and y medium confidence; z and overall
  sign low (neighbour-pair test, best of 48 permutations, correlation 0.19). A test needs a probe next to a known single light,
  or the shader that samples `probeVolume`.
- **Absolute scale** (radiance vs irradiance vs irradiance / pi). Shader constants are not in the exe. In Three.js the
  existing Ambient and Gain sliders are used.
- **Correlation with lights is weak**: probes within 100 units of a light are only ~20% brighter than the batch median;
  pooled Spearman(DC, light energy) about 0 (-0.2 to +0.14). Probe bakes contain static and bounce light, and the exe has
  `probeScalePattern*` run-time scaling per light pattern, so stored values may be one component of the final light.
- The conversion used for Three.js (`to_three_sh` in `light_probes.py`, not used by any page yet): game (x, y, z) -> three
  (x, z, -y); `sh[0] = c0 / 0.282095`; `sh[1] = dir.z_game / 0.488603`; `sh[2] = -dir.y_game / 0.488603`;
  `sh[3] = dir.x_game / 0.488603`; `sh[4..8] = 0`. Hypothesis-based [assumption].

### 1d. Coverage and fallbacks

- Fileroom (`st50/sroom_fileroom`): **no probes**. The nearest probe to the fileroom centre is 358 local units (45,800 render)
  away. The nearest probe-area entity in `lights.json` is `st22_lightprobe_probearea_8`, 149 local units away, and st22 has no
  batch in this file. There is no probe-area entity at all for st50 [data].
- Reading: either st50 was never baked (the engine then uses `lpplightingMultipassAmbientNoLightProbe` / constant ambient), or
  its file was not supplied [assumption].
- Fallback in the fly-through: the existing HemisphereLight ambient. Importing values from a distant warm batch would be
  invented data [data, decision in probe_format 5].

### 1e. Batches and layout from chapter 6 ~~`.areaprobe`~~ → `.sbsp` (`SND\t`, not probes; the `.areaprobe` is the LPP file, see the strike in the first bullet) (2026-11-24, review)

- ~~`.areaprobe` (480,504 B, magic `53 4E 44 09` = `SND\t`)~~ → the 480,504 B `SND\t` payload is `maps/root/chapter/losing_grip_on_ourselves.sbsp` (2026-11-17 listing; `.sbsp` magic `53 4E 44 09`). The chapter 6 `.areaprobe` is 112,664 B with magic `4C 50 50 04`. The layout below describes the `.sbsp` and must be re-checked against that file; the probe decoder should read the `.areaprobe` (see formats/tangoresource.md s.4). After the magic and `u32 0x42C` (= 1068) come 1068 planes
  `(nx, ny, nz, d)` as floats (mostly axis-aligned; `d` in +-32768..57144), then ~463 kB of node and leaf data (bounds
  such as floats 29360 / 49152). It is a BSP-like area / visibility structure. It holds no SH data; the layout past the plane
  table is undecoded [data, probe_format 4].
- `_area0.bmodel` (16 B) is an empty LMB stub, not an LPP [data].

## 2. Envareas (`idEnvArea`) and idEnvironment (`envarea_format.md`)

Decoder: `envarea_records.py` (reuses `light_records.decode_light_block`); output `envarea.json` (45 areas + 18 environments).

| Class | Super | Instance size | Layout |
|---|---|---|---|
| `idEnvArea` | `idLight` | 0x5F0 (same as idLight) | adds no members; saved member dump is the idLight dump (`light_format.md`). Anchor O = end of entityDef + 424 still valid [static, data] |
| `idEnvironment` (`func/environment`) | `idEntity` | 0x3F0 | generic idEntity dump + `envEffectsDecl` ResourcePtr (`00 "env" <decl name>`) + layer strings. `envEffectsDecl` at @1000, serialised [static, data] |

Fields of an envarea instance:

| Field | Meaning in envareas |
|---|---|
| header origin, axis | volume centre (render units; /128 = local) and orientation (idMat3 rows = local axes in world) |
| `lightRadius` | **half-extents of the volume box** along the entity's local axes (not a light radius). Fileroom: area_1 (203.8, 173.4, 164), area_2 (543.1, 375.9, 164), area_15 (302.5, 282.2, 164) render units = (1.59, 1.35, 1.28), (4.24, 2.94, 1.28), (2.36, 2.20, 1.28) local |
| `lightColor` | (0, 0, 0, 1) in every readable envarea; the light part is unused |
| `envEffectsDecl` | the environment: ResourcePtr<const idDeclEnv>, type `env`, e.g. `ng_saveroom_s00_fileroom`; null in 13 records (8 are desynced long records, 5-6 truly null) |
| `lightCenter`, `lightOffset`, `lightOrientation` | 0 / 0 / identity; `isVolume` false |

Evidence for the box meaning: 16 sample points of the fly-through route all lie inside the union of the three fileroom
areas (area_1 NE corner, area_2 main hall and west, area_15 archive) [data]. Areas 1, 2, 15 (layers `saveroom_base`,
`saveroom_fileroom`): origin z 0.75, z half-extent 1.28 (world z -0.53..2.03) [data].

Environment decls (`idDeclEnv`):
- 208 bytes: `idParmBlock parmBlock` @104, `idStr parentDeclName` @160, `float blendDuration` @200. Stores render-parm overrides by name.
- Parm names the exe lets an env decl set include `envMapStrength`, `envMapDiffuseStrength`, `envMapSpecularStrength`,
  `envMapAmbientStrength`, `envMapCharacterAmbientStrength`, `ambientEnvMap`, `userEnvMap`, `dynamicEnvMap`, `envmapColorScale`,
  `envScale` / `overrideEnvScale`, `ambientSkyColour`, `ambientGroundColour`, `exposure`, and grade parms (`cbShadows`, `cbMidtones`) [static].
- The decl text is not in the package (only 16-byte `\x18LMB` stubs), so no values can be recovered [data].
- Names in the 45 areas (counts): `ng_saveroom_s00_fileroom` 3, `_default_/market04gate_ng` 5, `mo/mo_market01_ng` 5,
  `ng_market_main_test` 2, `mo/mo_market06_ng` 2, `mo/mo_market05_ng_ver2` 2 (+ `_ver3`), `ng_remnants_faveroom_hallway` 2,
  `ng_remnants_erooroom_hallway` 1 (damaged "faveroom"), `ye/last_asylum_real_stem` 1, `ng_fort_room3`, `ng_market_hut`,
  `ng_market_main_underground`, and others [data].
- Naming: old decls `_saveroom_/s00_*` pair with new `ng_saveroom_s00_*`; `ng` decls go with `env/ng_env_maps/...` [data].

## 3. Environment cubemaps (`bimage`, format 5)

Big-endian. Header 0x2E bytes: stamp, `0x09`, `MIB`, flags = 2, w, h, 0, format 5 (BC1), 01, 10, mipCount 5, 1. Then 30
records (5 mips x 6 faces, mip-major): `u32 mip, u32 face, u32 w, u32 h, u32 size, data`. Mips 512, 256, 128, 64 -> 32, 16, 8, 4 [data, envarea_format].

Face order stored: PX, NX, PY, NY, PZ, NZ = game +X, -X, +Y, -Y, +Z, -Z (Z up). Stored images need `FACE_K = (7, 5, 6, 4, 5, 7)`:
rotate k%4 quarter turns CCW, then flip horizontally when k >= 4, so the image becomes an inside view (image-up = +Z; for +-Z
faces image-up = +X). Verified by edge continuity over all 8^6 orientation combinations on 20 maps (unique minimum, same k on
every map) [data]. Sky domes could take the cubemap export (optional, not built) [data, save_free_entities_finding].

## 4. Open items

- Probe-area label off by one: MAPF-OI-29 `open` and IDX-02 `open - contradiction` (registry MAPP-24 says labels were fixed in 6c354dc; `light_probes.py` has not been run on a chapter since to check) (2026-11-24, review).
- Probe L1 sign and axis (1c), absolute scale, and the `probeScalePattern` role.
- Why parent batches have different coefficients at identical positions (1b).
- ~~`.areaprobe` layout past the plane table.~~ → `.sbsp` (`SND\t`) layout past the plane table (2026-11-24, review).
- Whether st50 (fileroom) was baked, and where its probe file would be (`maps/root/stage/st50/sroom_fileroom*`). The decoder applies unchanged once the file exists [open].
- Trailing `1.0` after the last batch.
- `envarea` decl parms: none recoverable from the package.

## Sources

- `tew_map_export/docs/probe_format.md` (identical in both copies, 2026-11-11)
- `tew_map_export/docs/envarea_format.md` (identical, 2026-11-12)
- `tew_map_export/docs/resource_format.md` (`_area1.bmodel` and `.areaprobe` identification, 2026-11-14)
- `tew_map_export/docs/map_manifest_findings.md` (names for `_area0`/`_area1`/`.areaprobe`; conflicting, see `tangoresource.md` 6)
- `history/claude_project/save_free_entities_finding.md` (cubemap and envarea notes, export status)
