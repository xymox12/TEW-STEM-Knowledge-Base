Checkpoint 2 - writer, validation and clothes assets
Committed as 7b4a397 (Stage 2: .bimage field map, writer, validation and clothes assets). Nothing was written to either game install or the sandbox.

Field table (corrected)
The key correction: 0x1c is numLevels, and the codec selector is the word at 0x21.

offset	field	values / meaning	evidence
0x00	sourceFileTime	2014-08 … 2015-02; read but not validated	static + data
0x04	magic 0x094D4942	version 9 + MIB	static
0x08	reserved	0	data
0x0c	textureType	0 = 2D, 2 = cubemap	static + data
0x10/0x14	width/height	low 16 bits used	static + data
0x18	depth	0 for 2D	static
0x1c	numLevels	1 … 11	static + data
0x20	b20	1 only on cubemaps	data
0x21	format	3 = RGBA8, 8 = R8, 10 = BC1, 11 = BC3	static (D3DFMT_FromOpts) + all 27,018 records
0x25	filter	sampler filter	static
0x29	repeat	sampler wrap	static
0x2d	reserved	0	sample
Codec counts: BC1 11,027; BC3 10,574; R8 5,266; RGBA8 151. Every top-mip size matches.

Round-trip numbers
D1 header round trip: 20/20 shipped textures byte-identical, including BC1, BC3, R8, RGBA8, a cubemap, NPOT and 1-mip inputs. Stamp copied.
D2 image round trip: mean 55.04 dB, minimum 28.18 dB on pl0010_face_m mip 3 (a 32x32 mask). BC3 normals are 33–35 dB on top mips; R8/RGBA8 are lossless.
D3 magenta vs writer: all 16 header fields and every record level/face/width/height/size match.
Worst diff: <work>/bimage/validation/worst_diff.png.

Assets built
Root: <work>/clothes/loose/ and <work>/clothes/tinted/. Internal path: generated/textures/characters/pl/pl0000/model/texture/<name>.bimage

name	role	size	mips	codec
pl0000_Clothes_C_NG	diffuse	2048²	10	BC1
pl0000_Clothes_N_NG	normal	2048²	10	BC1
pl0000_Clothes_S_NG	specular	2048²	10	BC1
pl0000_Clothes_P_ng	power	2048²	10	BC1
pl00_Clothes_N2	N2 / normal	2048²	10	BC1
pl00_Clothes_N3	N3 / normal	2048²	10	BC1
All have stamp=0, texture_type=0, b20=0, depth=0, filter=5, repeat=0.

The tinted set is the same six files with the diffuse shifted strongly to red. The non-diffuse files are byte-identical to the normal set.

Decisions
Diffuse: 1254² RGBA, alpha 255 → baked flat materials → resampled 2048² → BC1, full 10-level chain.
Bake: mat 14 “Antique gold …” → sRGB (124,103,66); mat 15 “Black fabric trim” → (18,20,22). Mat 13 brass buttons not baked. Its UV mask is 18,108 / 18,953 px (95.54%) inside the trousers rectangle (0.40,0.53)-(0.62,0.58), as reported.
Normal: the supplied 1024² normal is pixel-identical to the export normal (PSNR 99, MAE 0), so the writer used the original VT plane: clothes rect mip 0, slot 2, plain RGB DirectX, 2048², BC1.
Spec/power: from the original VT slot 0 — spec = R (mean 14.86), power = G (mean 126.30), 2048², BC1. The 512² metallic/roughness map was ignored because the clothes metallicFactor = 0.
N2/N3: the sampled second plane set is not a distinct pair. Slot 3 is the main normal with green inverted (R/G/B correlations 0.855/-0.904/0.815), so both were written as flat normals (128,128,255). Confidence is low; this is recorded in manifest.json.
Leftovers / assumptions
N2/N3 are flat normals, not distinct detail maps.
Power = slot 0 G is assumed; the original powermap is unshipped.
Specular is the original dark VT spec plane, not a synthetic PBR conversion.
The diffuse was resampled 1254 → 2048 and baked at 2048.
No in-game load yet; the decl edit is the next stage.
docs/console_session_2.md adds the listImages / findImageInMaterial probes and the writeImage ground-truth lines. Run that sheet when convenient.
Regenerate with scripts/bimage_field_map.py, vt_rect_planes.py, bake_flat_materials.py, build_clothes_assets.py, validate_bimage.py; the commands are in docs/bimage_assets.md.
