Checkpoint 1 — target survey (stop here as planned)
Repo created at Command_console\tew_texture_import\ (first commit 482124d, neutral author). Nothing was copied, nothing in either install or a save folder was modified — the game folders were read only.

Verdict: the face diffuse is virtual-textured
pl0000_head_c_ng has no .bimage anywhere in the game. Its .vmtr record points into common_vmtr.pages:

common_vmtr.vmtr:  x=28800  y=24960  w=1920  h=1920  flags=0  hash=-223901542
                   "characters/pl/pl0000/model/texture/pl0000_head_c_ng"
pl0010_face_c_ng (runtime head prop) and pl0000_teethtongue_c_ng both carry virtualmaterial "characters\pl\pl0000\model\texture\pl0000_head_C_NG" → same rect. So face, ears, teeth and tongue are one virtual sheet; hair/beard/eyelashes are separate plain .bimages. Per the plan I stopped at checkpoint 1 instead of designing an encoder.

Trace
pl0000_ng parses to 31 submeshes / 14 distinct materials (matches the export). 9 of them touch head submeshes: pl0000_head_c_ng (VT), pl0010_face_c_ng (VT alias), pl0000_teethtongue_c_ng (VT alias), pl00_eye_c_ng (VT), plus plain pl00_eye_cornea_c_ng, pl0000_eye_occlusion_c_ng, pl0010_beard_c_ng, pl0010_hair_c_ng, pl0010_eyelash_c_ng. The remaining 5 are clothes/tools/hand. Details and per-submesh mapping: docs/target_survey.md §1.

Texture table (head material)
texture	key	storage	package #entry	stored	raw	image	codec	fmt
pl0000_Head_dirt_C_NG	diffusemap	VT common rect	pages	5.38 MB all mips	—	1920²	JXR planes	—
pl0010_face2_N_NG	diffusemap2	VT, second plane set	same rect	—	—	1920²	JXR planes	—
pl0000_head_n_ng	bumpmap	VT, same rect	same rect	—	—	1920²	JXR planes	—
pl0000_head_s_ng	specularmap	bimage	an_emergency_call #3287	3,403,818	5,592,646	2048², 10 mip	BC3	10
pl0000_head_p_ng	powermapfullres	bimage	#3288	1,511,524	2,796,446	2048², 10 mip	BC1	10
pl0000_head_sss_mask_ng	sss mask	bimage	#3266	442,045	699,274	1024², 9 mip	BC1	9
pl0000_head_t_mask_ng	translucency	bimage	#3125	180,895	699,274	1024², 9 mip	BC1	9
pl0010_face_m	spare1map	bimage	#3289	5,361	43,874	256², 7 mip	BC1	7
Header words observed: version 9, flags_u64 0, depth 0, b20 0/1, f21 3/8/10/11, f25 4/5, f29 0/1/4. There is no colour-space flag and alpha comes from the codec, not the header. The full per-entry records are in dump\texture_import\survey\survey.json.

Virtual sheet facts
common_vmtr.pages: magic 0x77339904, page table 2048, 12 mips, format id 0x00555555, 64 B/block, 242,414 records.
Face rect mip chain: mip0 256 pages / 3,868,224 B, mip1 64 / 990,272, …, total 348 pages / 5,376,448 B. First mip0 record at file offset 1,290,566,656 (size 11,200).
Page header +0x28 = 5a5a5a5a645a 04, 4 non-zero plane offsets; codestream at +0x68 (JPEG-XR).
Page record sizes mip0: min 2,112 / median 15,584 / max 25,472.
Copies (A3)
texture	copies	packages	same texels	distinct header stamps
pl0000_head_s_ng	20	20	yes	4 (0x53e294ef, 0x545c0f22, 0x54c2d152, 0x54f0e93c)
pl0000_head_p_ng	21	21	yes	4
pl0000_head_sss_mask_ng / _t_mask_ng	21	21	yes	4
pl0010_hair_c_ng / _n_ng / _s_ng, pl0010_beard_c_ng	21	21	yes	4
pl0010_face_m	25	21	no, 2 variants (_m and _m_ng)	5
The material decl itself is copied into 20–21 packages with byte-identical text (compressed sizes differ by 939–945 B). No LOD variants (_l/_m/_l1.._l3) exist for any head texture. The base\*.streamed files contain no resource names and no .bimage strings — they are not texture copies. Four head-sheet rects exist in total: default + long coat (both in common), and two ghost rects in the DLC2 atlases — all virtual.

Decoder (A4)
Plain .bimage: 0x2e header + 20-byte record per mip, payload is standard BC1/BC3 (8/16 B per 4×4 block), decoded by the reference pure-Python decoder to RGBA8.
Virtual pages: 64-byte header + JPEG-XR codestream; the game's FUN_1402DD2C0 under Unicorn returns a 0x60000-byte buffer of six 128×128 RGBA-shaped planes, not BCn. Recombinant mapping (verified): block 1 = YCoCg diffuse (A=Y), block 2 = DXT5nm normal (X=A, Y=G), block 0 R = specular; block 3 = second plane set; block 4 unused. survey/vt_page_mip2.png is the stitched mip-2 decode (diffuse / normal / spec) and reproduces the face, ears, teeth, tongue and hairline.
Format codes do not select the codec: of 27,018 .bimage entries (3,648 names, 7,922 distinct payloads), every relevant code occurs with 8 B/block, 16 B/block and uncompressed RGBA8 (size == w*h*4, e.g. CLUTs 256×16 = 16,384 B). Full histogram: survey/format_histogram.md.
Swap donors (A5)
There is no donor for the face diffuse (no .bimage exists). Exact-format donors for the plain maps of the same material, which would still prove the loose-file mechanism on Sebastian's face:

spec: pl9000_head_s_ng (Joseph's head, an_emergency_call, 2.38 MB) or pl8410_face_s_ng (modelviewer, 4.28 MB) — both 2048²/10 mip/BC3.
power: pl9000_head_p_ng or pl8310_head_p_ng — both 2048²/10 mip/BC1.
Sandbox (B)
Both installs hash to the known build: 6310988039db58fc…14db, 39,395,328 B.
Game files = 58.34 GB / 289 files (base 19.64, virtualtextures 38.65, root 0.06). D: has 387 GB free.
Proposed: <SANDBOX>, copied with robocopy … /E /XD Command_console (~94 GB if you include Command_console; it is not needed).
scripts\sandbox.py is written and tested on a synthetic 3-file sandbox (manifest → edit/add → verify changed+extra → clean moves → restore copies back). Safety guards refuse the real install, drive roots and overlaps; clean moves to _to_delete\, never deletes. Details: docs/sandbox.md.
I have not copied anything. Do you approve the location and the ~58 GB copy (excluding Command_console)?

C0 progress — blocked
REA could not start in this session (open_binary/binary_session return the provider's "do not repeat this startup" error; rea is not on PATH, so rea doctor cannot run). Partial evidence is in docs/console_tools_check.md:

conDump, Reload, RenameResource, Print, List are all in the inventory's removed in retail class (CONSOLE COMMAND REMOVED IN SHIPPING RETAIL, string exists once at file 0x154eb88).
Replacement for conDump found: the engine already writes base\qconsole.log (logFile defaults to 1); two real session logs exist in the other install, and resourceLoader_verbose gates ResourceLoader: call load [%s].
Loose path proven offline: base\generated\textures\constantcolor_1_1_1_1_.bimage is byte-identical to package resource generated/textures/constantcolor_1_1_1_1_.bimage → root is <game>\base\ + internal name.
Flags from the registration data: 0x1 (archive) / 0x2 (system) / 0x4 (renderer) / 0x10 (init) pattern confirmed by vt_updateVirtualMaterials 0x11, vt_virtualSizeLog2 0x12; handler bodies, read sites, the set gate and the loose-file order still need REA.
Please restart the OpenCode MCP client so REA comes back, then I’ll finish C0 before checkpoint 2. As a fallback, may I install capstone into the PyCharm venv (…\PycharmProjects\PythonProject\.venv, already used for numpy/pillow/unicorn/pefile)? It is the only package missing for scripts\static_refs.py.

Open questions
Loader meaning of fmt/f21/f25/f29/b20 (D1).
Loose file wins over package entry? (swap test).
Which of the 4–5 page planes the game actually uses for this material; the export decodes only plane set 1, and diffusemap2 (plane set 2) + pl0010_face_m blend are not decoded — the exported PNG may not be exactly what the game shows for the head prop.
Whether a 1920² VT page set can be re-encoded with the in-exe JXR encoder or needs a standard one (stage 2 decision).
Given the VT verdict, the next step is your call: (a) keep the face and treat stage 2 as a VT page patcher (JXR encode + 348-record repack in a 3.5 GB shared atlas), (b) prove the loose-file pipeline first on the plain spec/power maps and defer VT, or (c) pick a plain-.bimage target. I have not started any of these.

Leftovers (not deleted): dump\texture_import\_scratch\decls\ (extracted decls), dump\texture_import\*.log, and %TEMP%\sandbox_test (synthetic test sandbox, no game data).
