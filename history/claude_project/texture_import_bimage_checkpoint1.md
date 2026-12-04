Checkpoint 1 — A and B complete
A. Field map
The main correction: the word at 0x1c is numLevels, not a format code. The codec is the big-endian word at 0x21 (f21):

f21	payload	bytes/pixel	entries	example
3	RGBA8	4	151	textures/clut/default.bimage
8	R8	1	5,266	pl0000_clothes_i_ng.bimage
10	BC1	0.5	11,027	pl0000_head_p_ng, pl0010_hair_s_ng
11	BC3	1	10,574	pl0010_hair_c_ng, pl0000_head_s_ng
All 27,018 package entries fit this with zero size conflicts. The old “BC3 vs R8 is ambiguous at 16 B/block” problem disappears: f21=11 is BC3, f21=8 is R8.

Other header fields:

offset	field	observed	meaning	evidence
0x00	sourceFileTime	2014-08-06 … 2015-02-27	source timestamp, not validated by the loader	static + verified
0x08	reserved	0	unused	verified
0x0c	textureType	0 = 2D (26,544), 2 = cube (474)	record-count selector	static + verified
0x10/0x14	width/height	4 … 4096	low 16 bits used	static + verified
0x18	depth	0	3D slices only	static
0x1c	numLevels	1 … 11	mip count	static + verified
0x20	b20	0 / 1	1 only on cubemaps; unused on the 2D load path	verified + static
0x21	f21	3/8/10/11	codec selector	static + verified
0x25	f25	0/1/4/5	sampler filter	static (DetermineSamplerStateFromOpts)
0x29	f29	0/1/4	sampler wrap	static
0x2d	reserved	0 in 55 sampled headers	unused	assumed
Loader statics (EvilWithin.exe, retail build):

Reader FUN_1401c6a70, writer FUN_1401c7450; magic 0x094D4942 (version 9).
numImages = numLevels for 2D, numLevels * depth for 3D, 6 * numLevels for cube.
The loader trusts dataSize and does not recompute it from format/dimensions.
Width/height > 4096 is rejected (FUN_14022b830). Wrong magic and read failures are rejected. Nothing else is: not the stamp, not a short mip chain, not a non-power-of-two size.
D3DFMT_FromOpts maps f21 10→71 (BC1_UNORM), 11→77 (BC3_UNORM), 3/4→28 (RGBA8_UNORM), 8/9→61 (R8_UNORM). No _SRGB format exists in the switch.
f25/f29 are copied into the image object and used as sampler filter/wrap, not as colour formats.
Source mip rule (FUN_14022b430): power-of-two → full chain; non-power-of-two → one level; DXT stops before a level whose dimensions are not multiples of 4.
Mip filter (FUN_1401f04c0): 2×2 box average of all four bytes, 8-bit space, no gamma.
BFG relationship: the first two words and the 20-byte record match, but TEW’s 46-byte header is reordered/extended. BFG’s format is TEW’s 0x21; TEW’s 0x1c is numLevels; BFG’s colorFormat has no file field. The stamp is the BFG sourceFileTime, but TEW does not compare it.

B. Conventions per role
Normals are plain RGB tangent-space, not DXT5nm. Decoded examples:

texture	codec	alpha	R	G	B
pl0010_hair_n_ng	BC3	255 const	0–255	16–235	165–255
pl00_hair_n_ng	BC1	255	0–255	16–235	165–255
objdetail_n	BC3	255	8–255	16–247	197–255
splatterset_n_ng	BC1	255	58–197	65–195	255
A DXT5nm map would have X in alpha and near-zero red. These are full-range red with constant alpha. The raw game data is DirectX (green down); the character export’s PNGs are OpenGL (green up). The writer needs a convention switch.

Colour space: no header field and no sRGB GPU format. The source converter and mip filter work in byte space; the writer should encode source sRGB bytes as-is and store normal/spec/power/mask values as-is.

Mips: shipped power-of-two maps go to 4×4 (2048² → 10 levels). No shipped plain .bimage is 1920 or 3840; all non-power-of-two plain files have one level. Box beats gamma-2.2 and Lanczos on every tested mip (e.g. hair colour mip 0→1: 40.32 dB box, 38.64 gamma, 31.21 Lanczos). Default plan: full chain for power-of-two; for 1920/3840, chain down to the last multiple-of-4 level (1920² → 6 levels ending 60²; 3840² → 7 levels ending 60²), with an --mips engine option for the one-level NPOT rule.

Clothes keys:

key	unshipped name	source plane	writer
diffusemap	pl0000_Clothes_C_NG	plane set 1, slot 1 (YCoCg)	BC1, f21=10, f25=5, f29=0; BC3 only if real alpha
bumpmap	pl0000_Clothes_N_NG	slot 2 (DXT5nm)	BC1, plain RGB normal, G flip for GL source
specularmap	pl0000_Clothes_S_NG	slot 0 R	BC1, grayscale
powermap	pl0000_Clothes_P_ng	slot 0 G (assumed)	BC1, grayscale
diffusemap2	pl00_Clothes_N2	second plane set (not conclusively visible)	BC1
bumpmap2	pl00_Clothes_N3	second plane set; slot 3 is blue-dominant plain-RGB normal	BC1
The sampled clothes pages set JXR flag 0x04 but not bit 3 (0x08), and slot 4 is zero. So the N2/N3 plane mapping is still assumed from the shipped diffusemap2/bumpmap2 files (all BC1). This does not block the writer because the modded N2/N3 images come from you.

Files written:

docs/bimage_format.md — full table, loader notes, role conventions.
scripts/bimage_field_map.py — regenerates the tables.
<work>/survey/bimage_field_map.md / .json — generated counts.
Not committed yet; checkpoint 2 does the commit.

Need <MODDED_MAPS>
Please give me:

The folder containing the modded clothes maps.
Which file is diffuse, normal, spec, power, N2, N3.
The pixel size of each (1920? 3840? other).
Normal convention: OpenGL (green up) or DirectX (green down) — or say “detect it”.
Diffuse alpha: opaque or cut-out (this decides BC1 vs BC3).
Mip preference: default deeper chain for 1920/3840, or the engine’s one-level NPOT rule.
If any of the six maps is not available, say so; the writer will build the ones you provide and record the rest as missing in manifest.json.
