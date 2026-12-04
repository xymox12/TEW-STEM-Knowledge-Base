# Stage 1, task A — target survey (Sebastian's head sheet)

All numbers below come from the retail packages, the `.vmtr`/`.pages` virtual
texture files and the exe; regenerate with the commands in the README. The full
generated tables are in `<work>/survey/survey.md`, `format_histogram.md` and
`decoder_probe.json`; this document is the readable summary.

> **Verdict: the face diffuse is virtual-textured, not a `.bimage`.**
> Per the stage-1 plan this is checkpoint 1: a loose `.bimage` swap cannot
> change the face, and the encoder/import design changes completely (see §7).

## 1. Trace from the body mesh

`generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model` (package
`a_planted_seed_will_grow`; identical copies in 20 packages) parses to **31
submeshes and 14 distinct materials** — the 14 the character export reported.

`generated/decls/md6def/pl/pl0000.md6.decl` gives the kits. The `normal` kit is
the full character; `headless` is the body-only kit. The head-relevant kit of the
runtime head prop (`pl0010.md6.decl`) is:

```
Heads 1 {
  "normal"     = "m_eye m_Cornea m_mouth1 m_face m_eyeoc m_beard1 m_hair m_eyelash_u_r"
  "eye_screen" = "m_eye_screen"
}
```

`pl0010` also has a `materialSet` that can replace the face material with
`characters/pl/pl2010/model/texture/tatiana_head_c_ng`. That alternative is also
virtual-textured (§3), so it is not a plain-texture escape hatch.

### Which of the 14 materials cover the head sheet

| submesh | material | storage |
|---|---|---|
| `m_face` (body) | `pl0000_head_c_ng` | **virtual** |
| `m_face` (head prop) | `pl0010_face_c_ng` → alias of `pl0000_head_c_ng` | **virtual** |
| `m_mouth1`, `m_mouth3__mo` | `pl0000_teethtongue_c_ng` → alias of `pl0000_head_c_ng` | **virtual** |
| `m_eye` | `pl00_eye_c_ng` | **virtual** |
| `m_Cornea` | `pl00_eye_cornea_c_ng` | `.bimage` |
| `m_eyeoc`, `m_eye_occ` | `pl0000_eye_occlusion_c_ng` | `.bimage` |
| `m_beard`, `m_beard1` | `pl0010_beard_c_ng` | `.bimage` |
| `m_hair` | `pl0010_hair_c_ng` | `.bimage` |
| `m_eyelash_u_r` | `pl0010_eyelash_c_ng` | `.bimage` |
| `m_head_damage__hd` | `pl0000_damage_c_ng` | **virtual** (damage shell) |
| `m_eye_screen` | `pl0010_eye_screen_ng` | separate kit, not the face |

The remaining five of the 14 are clothes, tools, tools-metal and hand; they do
not touch the head.

## 2. Texture table (head material + its siblings)

`stored` = bytes in the package (deflate), `raw` = decompressed payload.
`codec` is derived from the top-mip record size; the format code alone does not
determine it (§5.3). Full per-record data is in `survey.json`.

| texture | key(s) | storage | package #entry | stored | raw | image | codec | fmt | alpha |
|---|---|---|---|---|---:|---:|---|---:|---|
| `pl0000_Head_dirt_C_NG` | `diffusemap` | **virtual** | `common_vmtr.pages` rect | 5.38 MB (all mips) | — | 1920×1920 | JXR/planes | — | none |
| `pl0010_face2_N_NG` | `diffusemap2` | **virtual**, second plane set of the same rect | `common` | — | — | 1920×1920 | JXR/planes | — | — |
| `pl0000_head_n_ng` | `bumpmap` | **virtual**, same rect | `common` | — | — | 1920×1920 | JXR/planes | — | — |
| `pl0000_head_s_ng` | `specularmap` / `specularcolormap` | `.bimage` | `an_emergency_call` #3287 | 3,403,818 | 5,592,646 | 2048×2048, 10 mips | BC3 | 10 | 8-bit |
| `pl0000_head_p_ng` | `powermapfullres` | `.bimage` | `an_emergency_call` #3288 | 1,511,524 | 2,796,446 | 2048×2048, 10 mips | BC1 | 10 | 1-bit |
| `pl0000_head_sss_mask_ng` | `ssssscattermask` | `.bimage` | `an_emergency_call` #3266 | 442,045 | 699,274 | 1024×1024, 9 mips | BC1 | 9 | 1-bit |
| `pl0000_head_t_mask_ng` | `translucencymask` | `.bimage` | `an_emergency_call` #3125 | 180,895 | 699,274 | 1024×1024, 9 mips | BC1 | 9 | 1-bit |
| `pl0010_face_m` | `spare1map` (face material only) | `.bimage` | `an_emergency_call` #3289 | 5,361 | 43,874 | 256×256, 7 mips | BC1 | 7 | 1-bit |
| `pl00_eye_C_NG` / `_N_NG` | eye diffuse/normal | **virtual** | `common` rect | — | — | 960×960 | JXR/planes | — | — |
| `pl00_eye_s_ng` | spec | `.bimage` | `an_emergency_call` #3268 | 61,873 | 699,274 | 1024×1024, 9 mips | BC1 | 9 | 1-bit |
| `pl00_eye_sss_mask_ng` | sss mask | `.bimage` | `an_emergency_call` #3269 | 40,369 | 699,274 | 1024×1024, 9 mips | BC1 | 9 | 1-bit |
| `pl00_eye_cornea_c_ng` | `transmap` | `.bimage` | `an_emergency_call` #3278 | 843 | 87,562 | 256×256, 7 mips | BC3 | 7 | 8-bit |
| `pl0000_eye_occlusion_c_ng` | `transmap` | `.bimage` | `an_emergency_call` #3276 | 12,844 | 22,006 | 256×128, 6 mips | BC1 | 6 | 1-bit |
| `pl0010_hair_c_ng` | `transmap` | `.bimage` | `an_emergency_call` #3283 | 2,905,132 | 5,592,646 | 2048×2048, 10 mips | BC3 | 10 | 8-bit |
| `pl0010_hair_n_ng` | `sparebumpmap` | `.bimage` | `an_emergency_call` #3284 | 2,151,954 | 5,592,646 | 2048×2048, 10 mips | BC3 | 10 | 8-bit |
| `pl0010_hair_s_ng` | `sparespecularmap` | `.bimage` | `an_emergency_call` #3285 | 1,453,178 | 2,796,446 | 2048×2048, 10 mips | BC1 | 10 | 1-bit |
| `pl0010_beard_c_ng` | `transmap` + `sparespecularmap` | `.bimage` | `an_emergency_call` #3273 | 1,146,698 | 5,592,646 | 2048×2048, 10 mips | BC3 | 10 | 8-bit |
| `pl00_hair_n_ng` | beard/eyelash normal | `.bimage` | `an_emergency_call` #3272 | 1,792,682 | 2,796,446 | 2048×2048, 10 mips | BC1 | 10 | 1-bit |
| `pl00_eyelash_c_ng` | eyelash transmap | `.bimage` | `an_emergency_call` #3271 | 178,712 | 349,726 | 512×512, 8 mips | BC3 | 8 | 8-bit |

### Header fields (`.bimage`, all integers big-endian)

Named from the reference decoder (`tew_map_export/scripts/bimage.py`) plus the
survey's extra fields:

| offset | field | observed |
|---|---|---|
| 0x00 | `stamp` (build/source hash) | 4 variants per texture, see §4 |
| 0x04 | `version` | 9 in every file |
| 0x05 | magic `MIB` (byte-reversed "BIM") | constant |
| 0x08 | `flags_u64` | 0 in every file |
| 0x10/0x14 | `width`/`height` | top mip |
| 0x18 | `depth` | 0 (no slices) |
| 0x1c | **format code** | 1–11; **does not select the codec** (§5.3) |
| 0x20 | `b20` | 0 or 1; 0 for the two loose files, 1 for package textures |
| 0x21 | `f21` | 3, 8, 10 or 11 |
| 0x25 | `f25` | 4 or 5 |
| 0x29 | `f29` | 0, 1 or 4 |
| 0x2e | first record: `mip, face, w, h, size` (5 × u32 BE), then `size` bytes | |

There is **no explicit colour-space or sRGB flag**. Alpha is not a header field
either: it comes from the codec (BC3 = 8-bit alpha, BC1 3-colour blocks = 1-bit
alpha, BC1 4-colour = opaque). The meaning of `fmt`/`f21`/`f25`/`f29`/`b20` is
left to the loader analysis (task D1); the survey records the observed
combinations per code.

## 3. The face sheet is a virtual texture

`pl0000_head_c_ng.decl` (`an_emergency_call` #3351, 2,749 B) has
`usevirtualmapping 1.000000` and `virtualtexturefeedbackfloat { 1, 2048, 245760, 0 }`
(245760 = 1920 × 128). Its `.vmtr` record is:

```
virtualtextures/common_vmtr.vmtr
  x=28800  y=24960  w=1920  h=1920  flags=0  hash=-223901542
  "characters/pl/pl0000/model/texture/pl0000_head_c_ng"
```

`pl0010_face_c_ng` and `pl0000_teethtongue_c_ng` carry
`virtualmaterial "characters\pl\pl0000\model\texture\pl0000_head_C_NG"` and
resolve to the **same rect**. There is no `.bimage` anywhere in the game named
`pl0000_head_c_ng`, `pl0000_Head_dirt_C_NG`, `pl0000_head_n_ng` or
`pl0010_face2_N_NG` (0 hits in 27,018 `.bimage` entries).

### Atlas and page geometry

`virtualtextures/common_vmtr.pages` (3,547,940,032 B):

| header | value |
|---|---|
| magic | `0x77339904` |
| page-table dimension | 2048 cells |
| mip count | 12 |
| format id | `0x00555555` |
| bytes per block | `0x40` (64) |
| page-record magic | `0xCABFED04` (version 4 in every record) |
| records | 242,414 pages over mips 0–11 |

The face rect needs:

| mip | page grid | pages | bytes |
|---:|---|---:|---:|
| 0 | 16×16 | 256 | 3,868,224 |
| 1 | 8×8 | 64 | 990,272 |
| 2 | 4×4 | 16 | 243,584 |
| 3 | 2×2 | 4 | 67,840 |
| 4–11 | 1×1 each | 8 | 206,528 |
| **all** | | **348** | **5,376,448** |

Top-mip page positions are x 240–255, y 208–223; the first record is at file
offset **1,290,566,656**, size 11,200. Record sizes at mip 0: min 2,112,
median 15,584, max 25,472, sum 3,868,224.

Each record is one 128×128 page with a 4-texel border (120 usable texels). Its
64-byte page header at `+0x28` is big-endian and in every sampled page is
`5a5a5a5a645a 04` (colour-transform bytes, then flags = 4 = "one tile"), with 4
non-zero plane offsets. The codestream at `+0x68` starts e.g. `fcafa08cd26e…`.

What the sheet contains (decoded mip 1 from the character export,
`dump/characters/pl0000/textures/vt_mip1/…pl0000_head_c_ng_d.png`): the whole
face, the ears (bottom centre), full upper and lower teeth rows, the tongue, the
mouth interior and the hairline/scalp. It is 1920×1920 at mip 0. It is opaque:
the diffuse plane is YCoCg, so the alpha channel carries **Y**, not coverage.

## 4. Copies (are they byte-identical?)

The tables are in `survey.md` §Copies. Summary:

* Every plain head texture ships in **20–21 packages** (one per chapter package
  that references Sebastian). Decompressed record bytes are **identical**
  (`same texel payload: yes`); only the 4-byte header `stamp` differs, with four
  stamp values across the install (e.g. `pl0000_head_s_ng`:
  `0x53e294ef`, `0x545c0f22`, `0x54c2d152`, `0x54f0e93c`).
* The material **decl** is also copied into every package (20–21 copies) and its
  text is byte-identical; only the deflate stream differs (compressed sizes
  939–945 B for the same 2,749 B text).
* `pl0010_face_m` is the one exception: 25 copies, **2 content variants**
  (`pl0010_face_m` vs `pl0010_face_m_ng`, 20 + 5 copies).
* The virtual textures have **no per-package copies**: one rect in
  `common_vmtr.pages` is shared by every chapter.
* There are **no LOD variants** of the head textures: no `_l`/`_m`/`_l1.._l3`
  stems exist for `pl0000_head_*`, `pl0010_face*`, `pl0010_hair*`,
  `pl0010_beard*` or `pl0010_eyelash*` (0 hits).
* The `base\*.streamed` files are **not** texture containers: they use the
  `0xCDAB9423` magic but contain no resource names (0 hits for `pl0000_head`,
  `.bimage` or `generated/textures`), and no resource name in any package
  contains `streamed`.
* DLC2 ships a `pl0000_head_ghost_c_ng.decl` material variant. It is **also
  virtual-textured**, with its own rect: `dlc2_chapter3` at
  (23040, 11520) and `dlc2_chapter4` at (13440, 9600), both 1920×1920. Its
  decl points at the long-coat sheet (`pl0020_Head_C_NG`), the normal
  `pl0000_Head_N_NG`, the long-coat specular and a `pl00_Head_O_NG` second
  specular, plus a white transmap.
* The long-coat outfit has a **second face sheet** of its own:
  `pl0020_head_c_ng`, `common` rect (26880, 19200), 1920×1920. Its plain
  specular `pl0020_head_s_ng` is a separate `.bimage` (2048², BC3).
* So the head sheet exists in four rects: default (`common` 28800,24960),
  long coat (`common` 26880,19200), ghost/DLC2 ch3 (`23040,11520`) and
  ghost/DLC2 ch4 (`13440,9600`). All four are virtual-textured.

### The loose-file path is known from a shipped example

`base\generated\textures\constantcolor_1_1_1_1_.bimage` (74 B) is
byte-identical (sha256 `e27afd3c…b00b3`, 74 B) to the package resource
`generated/textures/constantcolor_1_1_1_1_.bimage` in `common` (#296) and in
`an_emergency_call` (#17594). The other loose file,
`constantcolor_0_0_0_0_.bimage` (82 B), has no package entry of that exact name
(the package ships `constantcolor_0_5_0_5_1_0_0_0_`). So:

* loose root = `<game>\base\` + the internal resource name;
* the game itself ships loose overrides, so `resource_loadLooseFiles 1`
  (its default) has a working path;
* whether the loose copy wins over the package copy is still unproven — that is
  exactly what the swap test in the console session decides.

## 5. What the decoder actually does

### 5.1 Plain `.bimage`

Input: the 0x2e-byte header + one 20-byte record per mip (face 0) or per
mip/face (cubemaps), each followed by raw block data. The data is **standard
BC1 or BC3**, distinguished only by record size (8 or 16 bytes per 4×4 block).
The reference project decodes it in pure Python (`bimage.decode_bc1/bc3`) to
RGBA8; no game code is involved. Both decoders were checked here on the head
siblings: e.g. `pl0000_head_s_ng` → 2048×2048 RGBA with 247 distinct alpha
levels (BC3 alpha is real data), `pl0000_head_p_ng` → 2048×2048 opaque.

### 5.2 Virtual-texture pages

Input: one `.pages` record (128×128 page) = 64-byte page header + a **JPEG-XR
codestream** (ISO/IEC 29199; the exe statically links a "HDPHOTO" decoder).
Nothing on disk is BCn for VTs: the page holds 4–5 JXR *planes* in one
codestream, with per-plane bit offsets in the header.

The decoder used here is the game's own function `FUN_1402DD2C0` (RVA `0x2DD2C0`)
mapped into Unicorn — the exe is never executed. Output is a fixed
**0x60000-byte** buffer:

```
+0x00000  128x128 RGBA8888 composed image
+0x10000  block 1 (128x128x4)   <- YCoCg diffuse: R=Co, G=Cg, A=Y
+0x20000  block 2 (128x128x4)   <- DXT5nm normal:  X=A, Y=G
+0x30000  block 3
+0x40000  block 4
+0x50000  block 5                (second plane set: diffusemap2 + its normal/spec)
```

So the emulated decoder returns **RGBA planes, not BCn blocks**; the game only
transcodes those planes to DXT/BCn when it uploads pages to the GPU (the DXT
encoders are separate functions documented in the map repo). `vt_extract.py`
recombines blocks 1/2/0 into diffuse/normal/specular with `make_diffuse`
(YCoCg), `make_normal` (DXT5nm, green flipped to OpenGL) and block 0's red
channel.

Measured on the face rect (mip 2, first page x=60 y=52, file offset
1,289,568,192, record 8,192 B): header `5a5a5a5a645a 04`, plane offsets
`[0, 593, 4237, 384, 213]`, codestream starts `fcb6b5bc3681f09b…`. The decoded
blocks are RGBA-shaped and disjoint:

| block | R min/max/mean | G | B | A | reading |
|---|---|---|---|---|---|
| 0 | 0 / 162 / 1.99 | 54 | 0 | 255 | specular (R only) |
| 1 | 126 / 155 / 128.3 | 123–129 | 0 | 0–154 | YCoCg diffuse (A = Y) |
| 2 | 188–191 | 14–230 | 0 | 50–230 | DXT5nm normal (X = A, Y = G) |
| 3 | 79–210 | 46–212 | 179–255 | 54 | second plane set (blue-dominant) |
| 4 | all 0 | | | | unused |
| 5 | 255/54 constants | | | | fallback colours |

`survey/vt_page_mip2.png` is the stitched mip-2 page set recombined the same way
(diffuse / normal / specular at 480×480 each); it reproduces the face, ears,
teeth, tongue and hairline, which confirms both the emulated decode and the
channel mapping.

### 5.3 Format codes do not choose the codec

> **Stage-2 correction:** the word at `0x1c` is `numLevels`, not a format code;
> the codec selector is the word at `0x21`. The table below is the historical
> histogram from the earlier reading and is kept for traceability. See
> `docs/bimage_format.md` for the corrected field map and loader statics.

(Full table in `format_histogram.md`.) 27,018 `.bimage` entries, 7,922 distinct
payloads, format codes 1–11, and 24 (code, codec) groups. Every code that
matters occurs with **both** 8 and 16 bytes per block; codes 1, 8 and 9 also
occur as uncompressed RGBA8 (`size == w*h*4`, e.g. CLUTs 256×16 = 16,384 B,
`gauslight` 128×128 = 65,536 B, `smaa_searchtex` 66×33 = 8,712 B). Examples:

| fmt | BC1 (8 B/block) | BC3 (16 B/block) | RGBA8 |
|---:|---:|---:|---:|
| 1 | 331 | 10,119 | 5 |
| 8 | 1,293 | 435 | 19 |
| 9 | 4,448 | 391 | 125 |
| 10 | 1,541 | 368 | 0 |

A code the game ships with is a code the loader certainly accepts; the loader's
own branch on this field is task D1.

## 6. Swap donors

A donor must match width, height, mip count and codec. **There is no donor for
the face diffuse**, because it is not a `.bimage`. The closest exact-format
donors for the plain maps of the same material are:

| target | candidate 1 | candidate 2 |
|---|---|---|
| `pl0000_head_s_ng` (2048², 10 mip, BC3) | `characters/pl/pl9000/model/texture/pl9000_head_s_ng` (Joseph's head spec, `an_emergency_call`, 2.38 MB) | `characters/pl/pl8410/model/texture/pl8410_face_s_ng` (`modelviewer`, 4.28 MB) |
| `pl0000_head_p_ng` (2048², 10 mip, BC1) | `characters/pl/pl9000/model/texture/pl9000_head_p_ng` (`an_emergency_call`, 1.07 MB) | `characters/pl/pl8310/model/texture/pl8310_head_p_ng` (`an_emergency_call`, 1.97 MB) |

These are complete textures of another character's head, so swapping one in is
visibly different (skin shine / gloss) and is a valid proof of the **loose-file
mechanism** even though it cannot change the face's colour.

### Primary stage-1 target: the hair sheet

The checkpoint-1 decision moved the loose-file proof to the hair colour sheet,
which is a plain `.bimage` and is very visible:

| role | texture | geometry | notes |
|---|---|---|---|
| target | `pl0010_hair_c_ng` | 2048², 10 mips, BC3, fmt 10 | mean RGB 24/20/18 (dark brown) |
| donor 1 | `pl1010_hair_c_ng` | same | mean RGB 63/44/30 — clearly blonde |
| donor 2 | `pl9000_hair_c_ng` | same | mean RGB 24/23/22 — close, greyish |
| hand-built | `pl0010_hair_c_ng_magenta.bimage` | same header/mips, one repeated BC3 block | solid magenta (255,0,255) |
| backup (spec) | `pl9000_head_s_ng` → `pl0000_head_s_ng` | 2048², 10 mips, BC3 | shine only |

All four payloads are 5,592,646 B. They are produced by
`scripts/make_test_textures.py` into `<work>/session/swap`; the magenta payload
is decoded back and checked pixel-for-pixel before it is written.

## 7. What the virtual-texture verdict changes

* The loose-file path (`base\generated\textures\…\<name>.bimage`) cannot carry
  the face diffuse: the engine resolves `pl0000_head_c_ng` through
  `common_vmtr.vmtr` into `common_vmtr.pages`, not through a `.bimage`
  resource. A loose `pl0000_head_c_ng.bimage` would at best be loaded as an
  unused resource.
* Editing the sheet means editing **348 page records** (5.38 MB of JXR) inside a
  3.5 GB atlas that every chapter shares, then re-encoding JPEG-XR1 per page
  and repacking the atlas (or keeping record sizes and rewriting in place).
* The C0 check found **no per-material VT override**: `vt_setSource` is
  whole-atlas, `vt_filePath`/`vt_filePathVmtrOverride` are engine-written and
  never read, and the development-page cvars switch the whole atlas naming
  (`docs/console_tools_check.md` §4). A different `virtualpagefilename` in a
  decl is untested but would still need a complete atlas.
* Before any encoder work, the second plane set (`diffusemap2`) and the
  `spare1map` blend must be understood: the export only decodes plane set 1, so
  the PNG the export produces may not be the exact image the game shows for the
  runtime head prop.

## 8. Open questions for checkpoint 2 / stage 2

### VT-stage questions (face deferred, recorded now, not acted on)

1. **`diffusemap2`** (`pl0010_face2_N_NG`) is the second plane set of the same VT
   rect (decoded blocks 3–5). The export only decodes plane set 1, so its PNG may
   not be the exact image the game shows for the runtime head prop.
2. **`pl0010_face_m`** (`spare1map`, 256² BC1; one of only two head textures with
   two content variants) is the face material's spare map. What it selects or
   blends (plane set 1 vs 2?) is unknown.
3. **The long-coat head** has its own rect (`pl0020_head_c_ng`, `common`
   26880,19200, 1920²) and its own spec/power bimages. A face edit has to cover
   both rects (and the DLC2 ghost rects at `dlc2_chapter3` 23040,11520 and
   `dlc2_chapter4` 13440,9600) or state which outfit it targets.
4. **No per-material VT override exists** (C0 §4): `vt_setSource <atlas>` is
   whole-atlas, `vt_filePath`/`vt_filePathVmtrOverride` are engine-written with
   no readers, and the development-page cvars switch the whole atlas naming.
   A per-material edit means rewriting the 348 page records (5.38 MB) inside
   `common_vmtr.pages`, or supplying a full alternative atlas.
5. **Which page planes are consumed at runtime**: the face pages have 4 non-zero
   plane offsets; the export uses blocks 0/1/2 only.

### Other open questions

1. Loader semantics of `fmt`/`f21`/`f25`/`f29`/`b20` (task D1) — colour space
   and texture type are not stored anywhere obvious.
2. Loose file versus package entry: the static path (`FUN_140084D90`) is
   loose-first only when `productionMode <= 2`, and a production build stores 3;
   the swap test decides which branch this install runs.
3. Whether a 1920×1920 VT page set can be written back with the game's JXR
   encoder (in-exe, emulated) or needs a standard JPEG-XR encoder.
