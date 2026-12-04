# The Evil Within (2014) - light-probe file "LPP\x04" (chapter 6)

Decoder: `light_probes.py` (reads `inputs/probe_re`, writes `probes.json`, `probes_topdown.png`, `probes_l1_arrows.png`; `--evidence` reprints the statistics below).
All values big-endian. Game coords Z-up, local = render / 128.

## 1. File layout (`..._area1.bmodel`, 112,664 B) - fully accounted for

| offset | type | meaning |
|---|---|---|
| 0 | char[4] | `"LPP\x04"` (magic + version 4) |
| 4 | u32 | numBatches = 23 |
| 8 | batch[23] | variable length, below |
| end | f32 | trailing 1.0 (0x3f800000), written by the exe after the last batch; probably a global scale, not used here |

Batch (64 + 60*count bytes):

| rel. offset | type | meaning |
|---|---|---|
| 0 | f32[9] | basis, row-major 3x3 box orientation. Identity (1,0,0,0,1,0,0,0,1) in all 23 batches |
| 36 | f32[3] | box centre, render units |
| 48 | f32[3] | box half-extents along the basis axes, render units |
| 60 | u32 | count |
| 64 | probe[count] | 60 bytes each |

Probe (60 bytes = 15 floats):

| float | meaning |
|---|---|
| 0..2 | position x,y,z, render units (Z-up) |
| 3..6 | red channel SH: c0 (DC), c1, c2, c3 |
| 7..10 | green channel SH |
| 11..14 | blue channel SH |

Channel-major (R0 R1 R2 R3 G0.. B0..), not interleaved. Total 1853 probes. The earlier note "3x3 blocks on a grid" was the batch basis + the 3 channel groups.

Exe evidence (EvilWithin.exe, static only): the writer at 0x1402204b0 emits magic `4c 50 50 04`, batch count (u16), then per batch (80-byte in-memory struct): 36 B basis (+0x18), 12 B centre (+0x00), 12 B half (+0x0c), u16 count (+0x48), then per probe (120-byte in-memory struct = pos + 3x9 floats, i.e. **L2, 9 coeffs per channel**) it calls 0x140221820 with flag=1, which writes the position and then only **4 coefficients per channel** (flag=0 would write 9). So the file stores L0+L1 only (the L2 bands are dropped on save). The same per-batch struct is read by the volume builder at 0x140243ec0, which does `abs(basis) * half` -> world AABB (i.e. the batch box is an oriented box with centre/half/basis).

## 2. Batches = authored probe-area volumes (proved)

* Every probe of every batch lies inside its batch box (100%).
* Batch box = **entity origin + volume-mesh bbox centre**, half-extents = **volume-mesh half-size**, exact to <1 unit for 20 of 23 batches (matching `editor/lightprobearea` LMB meshes against `lights.json` probe_area origins).
* Naming quirk: mesh file `..._probearea_K` is the volume of **entity** `..._probearea_(K+1)` (e.g. batch 1 = entity fort_..._2 with mesh fort_..._1). Three batches have no mesh file supplied (b0 = entity fort_1, b12 = fort_13, b18 = market_undergrd_01): their boxes are consistent with the entity origin within 6-174 units but unverified; their half-extents come from the file.
* Fort entities 1-14 and 16-19 -> 18 batches (b0-b17; entity 15 has none; entity 12 is on layer `field_b` but still has b11); market 5 of 8 entities (b18-b22). st22 (7 entities) has **no** batch here.
* Hierarchy: batches 12,13,16,17 (big boxes, up to 3478x3009x1100 render units) are **parent areas** that contain the same probe positions as smaller leaf batches (b12 = b2's 83 positions, b13 = b0+b1, b16 = b4..b9, b17 = b10+b11, b14 ~ b3 + b15's 6). Coefficients at those shared positions are identical (<0.2 %) for b12/b2, b13/b1, b14/b3 but **different** (DC ratio 0.1x-4x) for b13/b0, b16/b4..9, b17/b10..11, i.e. a second bake of the same lattice with different inputs. Use the smallest containing volume as primary. Why they differ is open.
* Grids: nominal 100 render-unit (0.78 local) lattice in b3, b8, b10 (exactly on multiples of 100); other batches have the same lattice partly nudged (probes pushed out of solids, offsets up to ~50) or coarser (~175 in b21, ~35 in b2). Not a strict regular grid; the game resamples them into 3-D volume textures anyway (exe: `probeVolume0..8`, `probeVolumeCellNum/CellSize/Base`, "LightProbe: update volumes x:%02d y:%02d z:%02d").

## 3. Coefficient convention (what is proven, what is not)

Proven:
* 12 numbers = 3 channels x (L0 + three L1). Channel-major (correlation of same-index coeffs across channels 0.73-0.91; DC positive in all 5559 channel-values).
* L1 terms are bounded by the DC the way a 4-term SH lighting function is: |L1|/DC median 0.37, p90 0.82, p99 1.63. Reconstructing `f(n) = c0 + c.n` goes negative for only 4.7 % of channel-probes; with the radiance constants (0.282 c0 + 0.489 c.n) 23 % would be negative, with RH-irradiance constants (0.886, 1.023) 7.8 %. So the stored numbers behave as **pre-multiplied polynomial coefficients, `L(n) = c0 + c.n`** (basis constants already folded in), not raw Y_lm coefficients. Moderate confidence.
* Exe: the loader complains "uses RamamoorthiHanrahan SH Coeff!! Please bake this area again" for the old (flag=1, L2, 120-byte) probearea format, so the current v4 format is the **non-RH** SH convention (not irradiance-convolved with the RH A_l band weights). Consistent with the above. The exe contains none of the SH constants (0.282095, 0.4886, 0.886227, 1.0233, 0.4290...) so they live in the shaders, which I do not have.
* Linear (not gamma): DC means 0.004-0.35, sensible HDR-linear values; a smooth gradient field that is dim indoors.

Evidence the data are real lighting:
* Smooth: median |delta log DC| to nearest neighbour 0.36 vs 0.58 for random pairs in the same batch.
* Dark/enclosed vs lit: market b19 DC ~0.004 (almost black) vs b18 0.35/0.15/0.04 (very warm, bright); b9 0.015 vs b1/b2 ~0.1/0.05/0.017 (warm); fort b10/b11 (top of the map plot) are **cold blue-grey** (0.09/0.117/0.131) - consistent with an exterior/moonlit volume, while the interiors are all warm (R > G > B in 20 of 23 batches).
* The picture `probes_topdown.png` shows warm hot-spots inside rooms and dark corridors.

Not proven / weak:
* **Correlation with lights.json is weak**: probes <100 units from a light are only ~20 % brighter than the batch median; pooled Spearman(DC, light energy) ~0 (-0.2 .. +0.14 depending on weighting). Per batch it ranges from -0.6 to +0.6. Caveats: lights.json contains no light within 2000-6000 units of batches 0-2 (the dump is incomplete there); light radii (~1.5 local) are small relative to probe spacing; and a probe bake normally contains static/area/bounce light that does not have to coincide with the dynamic point lights (the exe has `probeScalePattern*` terms: probe contributions are scaled per light pattern at run time, so the stored values may be one component of the final light). Treat "brighter near lights" as **unconfirmed**.
* **L1 axis meaning.** Using neighbour probe pairs (5.7k pairs, DC change vs. d . M . L1), the best of 48 signed axis permutations is: gradient-toward-brighter ~ `(+c3, -c1, -c2)` (corr 0.19; top batches 0.47-0.65 for b0,b1,b2,b4,b7; worst assignment -0.19). Per-axis: x <- +c3 (r=+0.24), y <- -c1 (r=-0.27) are consistent across batches; z is weak (c2: -0.13, c1: +0.14). That reading equals the standard real-SH order (Y1-1, Y10, Y11) ~ (y, z, x) with Condon-Shortley sign on x, *negated overall*, i.e. the polynomial is evaluated for the direction the light **travels** (or equivalent). I record this as the working hypothesis `dir_to_light_game = (c3, -c1, -c2)`; x/y medium confidence, z and overall sign low. A proper check needs a probe sitting next to a known single light, or the shader that samples probeVolume.
* Absolute scale (is c0 radiance, irradiance/pi, irradiance?) cannot be fixed from this file alone; in Three.js tune with the existing Ambient/Gain sliders.

Conversion recipe for Three.js r160 `LightProbe` (not used yet, implemented as `to_three_sh` in light_probes.py): game (x,y,z) -> three (x, z, -y); `sh[0] = c0/0.282095`, `sh[1](y_three) = dir.z_game/0.488603`, `sh[2](z_three) = -dir.y_game/0.488603`, `sh[3](x_three) = dir.x_game/0.488603` with `dir_game = (c3,-c1,-c2)`; sh[4..8] = 0; interpolate per frame (inverse distance over the k nearest probes inside the smallest containing batch volume) and smooth.

## 4. `.areaprobe` (480,504 B, magic "SND\t")

Not needed for probe lookup. After magic and u32 0x42c (=1068) come 1068 x (nx,ny,nz,d) float planes (axis-aligned and a few rotated, d in the +-32768..57144 range) followed by ~463 kB of per-node/leaf data (e.g. floats 29360 / 49152 = bounds). It is a BSP-like area/visibility structure (the exe lists `.areaprobe` among map resources `bcm|bmodel|proc|bprobe|areaprobe|...`) and carries no SH data; the probe positions are in the LPP file itself. Its internal layout past the plane table is undecoded.
`..._area0.bmodel` (16 B) is an empty LMB stub (magic `\x18LMB`, 0 submeshes), not an LPP.

## 5. Fileroom coverage: NONE

* Fileroom: local x -10..1.5, y -1..9.5 (render -1280..192, -128..1216).
* Probes live in two clusters: fort x -386..-330, y 137..215 local; market x 270..305, y 225..252 local. The nearest probe to the fileroom centre is **358 local units (45,800 render)** away; the nearest probe-area *entity* in lights.json is st22_lightprobe_probearea_8, 149 local units away (st22 entities have no batch in this file).
* Reading: the fileroom is a reference map (`st50/sroom_fileroom`); the chapter's LPP only contains the chapter-owned `fort_*` and `market_*` areas. Reference-map probe areas (st22) are absent too, so a reference map's probes would live in that map's own LPP/probe file, and there is no probe-area entity at all in lights.json for st50. Either st50 was never baked (the engine then uses `lpplightingMultipassAmbientNoLightProbe` / its constant ambient) or its file was not supplied.
* Fallback chosen: keep the existing HemisphereLight ambient; no page changes. Faking probes by importing values from a distant warm indoor batch would be invented data.
* To get real probes for the fly-through you need `maps/root/stage/st50/sroom_fileroom*` LPP (name pattern `..._area1.bmodel` / `.bprobe` for that map) and its `idLightProbeArea` entities (decl `lightprobe/probearea`); the same decoder applies unchanged.

## 6. Open questions
1. Meaning/sign of the L1 axes (z and overall sign) and absolute scale - need shader or a single-light test probe.
2. Why parent batches (b13, b16, b17) have different coefficients at identical positions to their children (second bake with other light groups/patterns?).
3. Role of the trailing 1.0 and of `probeScalePattern*` (per-pattern runtime scaling of probe colours).
4. Layout of `.areaprobe` beyond the plane table.
5. Where the fileroom's (st50) probes are, if they exist.
