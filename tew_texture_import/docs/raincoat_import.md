# Raincoat (long coat) `pl0020`: texture export and import

Status 2026-11-24: **part A (export) done; part B (diagnostic tint) PASSED in
game; C1'' user-painted clothes sheet; C2 coat dry/wet; C6 puts the user's
painted 2026-11-20 face on all three Sebastian face records (pl0000 with the
game's grime, pl0020/pl0011 clean, stock teeth/tongue), and the C6 `full_real`
is installed and PASSED in game (2026-11-24 16:41) with the grey hair/beard.**
The coat seam step is explained: it is the mask edge, not the encoder (9.1).
Nothing in this stage writes a game file: the agents build and verify
work-folder copies; the user runs `install` / `uninstall`.

Work folder: `Command_console\dump\texture_import\raincoat\`.
Part A details: `dump\texture_import\raincoat\CHECKPOINT_A.md`.

## 1. Numbering (used everywhere below)

A page record has seven **segment** length fields (`record+0x28+0x0a + 2n` for
n=0..3, `record+0x28+0x14 + 4(n-4)` for n=4..6).  The decoder writes each
segment into a **slot** (the six 128x128 planes the decoder returns):

| segment | decoder slot | content | shader sampler |
|---:|---:|---|---|
| 0 | 1 | diffuse, YCoCg 4:2:0 (slot 1 keeps YCoCg) | `physicalvmtrpagesmap1` |
| 1 | 2 | normal | |
| 2 | 0 | composed specular/power RGBA | `physicalvmtrpagesmap0` |
| 3 | 1 -> 2 | extra alpha plane, then expanded into slot 2 | |
| **4** | **3** | **second albedo, decoded to RGB** | `physicalvmtrpagesmap3` |
| 5 | 4 | extra plane | |
| 6 | 5 | extra plane | |

So "segment n (decoder slot m)" is the only form used here.  The coat's second
albedo is **segment 4 (decoder slot 3)**.  Its QP byte is header byte **5**
(`+0x2d`); the diffuse uses bytes 0/1.

## 2. The second layer: what drives it and what codec it uses

### 2a. Driver: the global `clothingwetness` render parameter

The coat's decl is `lppalbedocharacterwithspec_wetblend` with
`diffusemap = pl0020_Coat_dry_C_NG`, `diffusemap2 = pl0020_Coat_C_NG`,
`bumpmap2`, `specularmap2`, `sparepowermap2 = pl0020_coat_p_ng`,
`sparebumpmap2 = pl0020_coat_detail_dt` (a shipped 2008^2 `.bimage`, tiled with
`detailscale 45,45,8`) and `rainwetcolorscale (0.9, 0.8, 0.7, 10)`.

The compiled shader source is embedded in
`generated/renderprogs/shader_retail/pc_d3d/lppalbedocharacterwithspec_wetblend.shaderbin2`
(it carries the HLSL text).  It samples the atlas planes and blends:

```
half4 specularPage = _texPhys(samp_physicalvmtrpagesmap0, ...);   // segment 2 / slot 0
half4 YCoCg        = _texPhys(samp_physicalvmtrpagesmap1, ...);   // segment 0 / slot 1
half4 RGB2         =  texPhys(samp_physicalvmtrpagesmap3, ...);   // segment 4 / slot 3
specularPage.x = lerp(specularPage.x, specularPage.z, clothingwetness.x);
diffuse = lerp(ConvertAlbedo(YCoCg), RGB2.xyz, clothingwetness.y);
```

`float4 clothingwetness` is a global constant-buffer parameter
(`cbuffer constantBufferP`).  Other exe strings agree: `clothingWetness`,
`parmIndexWetBlend`, `wetBlendParm`, `wetColorParm`, `rainWetScale`,
`rainWetColorScale`.  The console command `changeWetness <target> <seconds>`
(`0x140266E90`, registered, not run in game) sets it over time, and the engine
executes `changewetness 0 0` on Game Shutdown (the string sits between the
"Game Map Shutdown"/"Game Shutdown" log strings).

So the blend is **a global/material wetness value, not the slot-3 alpha**.  The
separate program `lppAlbedoCharacterWetMask` is the per-texel variant
(`rainScale = min(1, specular.b * rainwetscale.x)`, then
`diffuse = lerp(diffuse, diffuse * rainwetcolorscale.xyz, rainScale)`); the coat
does not use it.  The slot-3 alpha (mean 127, std 20) is not referenced by the
`_WetBlend` program.

Evidence: [static, shaderbin2 HLSL + exe strings + console registry].
The rain/wet volume route is indirect: chapter 1 has rain emitters
(`i_rain_1..5`), and the engine's wetness is global; no per-map wetness entity
was found.

### 2b. Segment 4 uses the same 4:2:0 block codec as the diffuse

- Segment 4 parses with the diffuse Huffman/DCT parser (`tew_page_encoder.parse_segment`):
  64 macroblocks of 4 Y + U + V blocks, 100 % of the bits consumed.
- The decoded slot 3 RGB is the **YCoCg transform of those planes**:
  `R = Y + U - V + 128`, `G = Y + V + 128`, `B = Y - U - V + 128`
  (least-squares fit on a coat page: mean error 0.05-0.08, max 2).
- Re-encoding the decoded slot 3 with `encode_slot3` at QP 100 and setting
  header byte 5 reproduces it at **58.26 dB / max 3**; every other QP-byte
  candidate fails (13 dB or worse).

Difference from the diffuse: segment 4 is decoded **to RGB** (slot 1 keeps
YCoCg for the shader's `ConvertAlbedo`), and the encoder feeds **unbiased**
Co/Cg (slot 1 feeds Co/Cg + 128).  `tew_page_encoder.encode_slot3` and
`patch_vt_pages.rebuild_segments_record` implement this.  This is **not** the
open TEX-OI-37 case: the codec is known and writable.

## 3. Sheets, rects, masks

| sheet | atlas | rect | pages |
|---|---|---|---|
| `pl0020_coat_c_ng` | common | 28800,17280 1920^2 | 343 |
| `pl0020_head_c_ng` | common | 26880,19200 1920^2 | 343 |
| `pl0020_clothes_c_ng` | 15 atlases (14 chapters + modelviewer) | 15 different rects, 1920^2 | 343 each |

Masks (pl0020's own UV islands, 1920^2): coat 3,085,936 px
(`coat_body` 2,052,062, `coat_front` 684,010, `coat_sym` 304,300,
`coat_buttons` 45,564; `m_coat_button` is split by 3D part into the front panel
and the 19 button parts); head 3,079,792; trousers 1,054,541.

Sharing: only `pl0017` (Sebastian's other outfit) samples the same records —
head 97.3 % shared, trousers 83.6 % shared.  The coat is pl0020-only.  No other
`.vmtr` rect overlaps these three.

The clothes sheet is identical at mips 0-4 across all 15 atlases (max 0); mips
5-6 differ by 18/28 only on shared coarsest pages.  One source PNG serves every
chapter because the importer rebuilds the chain and composites over each
chapter's own original pages.

Every clothes atlas has 49 pages with no diffuse segment (mips 0-1); 2,932 of
1,054,541 trouser-mask px (0.278 %) sit in them and stay stock in this test.
Promoting one later needs: a full 128x128 segment 0 for that page window, the
`+0x0a` length set to it, QP bytes 0/1 set, the record padded to 0x40 and the
atlas repacked (the repack rewrites the child offsets/sizes).  `+0x0a = 0`
pages are otherwise valid records; no `.vmtr` change is needed.

## 4. Diagnostic tint (part B)

Sources: `scripts\make_raincoat_tint.py` writes
`raincoat\export\tint\`:
`pl0020_coat_c_ng_tint.png` (red over body/front/sym, blue over buttons),
`pl0020_coat_c_ng_second.png` (green over the whole coat),
`pl0020_clothes_c_ng_tint.png` (magenta), `pl0020_head_c_ng_tint.png` (cyan).

Profiles:

- `profiles\raincoat_tint.example.json` — combined: red dry coat, green wet
  layer (segment 4), blue buttons, magenta trousers, cyan head.  Chapters
  `common` + `an_emergency_call` (ch1) + `Inner_Recesses` (ch5).  The common
  repack also carries the clothes B7 tiles, the damage C tiles and the real-art
  accessories (leather tools; the metal edit is restricted to ch5 by its
  per-edit `chapters`).  To use the accessory tint instead of real art, point
  the two accessory sources at `pl0000_tools_c_ng_tint.png` and
  `pl0000_tools_metal_c_ng_chapters_tint\`.
- `profiles\raincoat_tint_dry.example.json` — the same without the coat's
  second source, so segment 4 stays stock.  Use it if the combined build is
  ambiguous: red here + green in the combined build proves the wet layer.

One combined profile is used, not `--stack`.  Two profile fields are new for
this stage: a per-edit `chapters` list (restrict an edit to some selected
atlases; the metal edit uses `["Inner_Recesses"]`) and `second_source` (the RGB
target for segment 4; it uses the same mask and the edit's rect).

## 5. Builds (work-folder copies)

Commands (all read the reference install; nothing is written to the game):

```
.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\raincoat_tint.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py build --profile profiles\raincoat_tint.example.json --out <work>\raincoat\build_tint
.venv\Scripts\python scripts\install_mod.py build --profile profiles\raincoat_tint_dry.example.json --out <work>\raincoat\build_tint_dry
.venv\Scripts\python scripts\install_mod.py self-test --profile profiles\raincoat_tint.example.json
```

### Combined (`build_tint`)

| atlas | records | original -> patched size | growth | patched sha256 |
|---|---:|---|---:|---|
| common | 3,725 | 3,547,940,032 -> 3,564,149,696 | +16,209,664 | `08040d918116…` |
| an_emergency_call | 294 | 198,558,272 -> 198,998,016 | +439,744 | `c40ef30b6a5a…` |
| Inner_Recesses | 339 | 2,628,899,840 -> 2,629,591,168 | +691,328 | `5a79bee3ac0a…` |

Backups: common **full copy** 3,547,940,032 B; per-chapter **reverse delta**
`an_emergency_call` 3,441,677 B, `Inner_Recesses` 5,920,477 B (the build-time
estimates were 3,821,924 / 7,720,380; the installer writes the actual delta).
Peak disk (current + backup + new): common 10,660,029,760 B; ch1 400,997,965 B;
ch5 5,264,411,485 B; total **16,325,439,210 B (15.2 GiB)**; free space at build
time 111,559,843,840 B (103.9 GiB), and the installer's own check (estimate
16,327,619,360 B) passed with a 1 GiB margin.

### Dry-only (`build_tint_dry`)

| atlas | patched sha256 | size |
|---|---|---|
| common | `3af40b35b6b83d1f…` | 3,563,966,784 |
| an_emergency_call | `c40ef30b6a5ac439…` | 198,998,016 |
| Inner_Recesses | `5a79bee3ac0a2646…` | 2,629,591,168 |

(Only common differs from the combined build; the coat's segment 4 stays stock
there.  The two chapter atlases are byte-identical to the combined build because
they carry no coat edit.)

## 6. Verification (sandbox copies)

- Segments that must not change are byte-identical:
  - common: s1, s2, s3, s5, s6 identical on all 3,725 records; s4 changed on
    exactly 343 records = the coat rect pages (145/147 of flags 0x0C, 3195/3536
    other, 42 seg4-missing untouched).
  - ch1: s1-s6 identical on all 294 trouser records (no segment 4 change).
  - ch5: s1-s6 identical on all 339 trouser + metal records.
- Round trip inside/outside the mask (mip 0):

| rect | inside PSNR / max | outside PSNR / max |
|---|---|---|
| common: tools | 54.43 / 10 | 58.40 / 9 |
| common: coat diffuse | 34.67 / 197 | 27.77 / 168 |
| common: coat second albedo | 34.00 / 119 | 27.92 / 116 |
| common: head | 36.90 / 186 | 31.85 / 168 |
| ch1: trousers | 33.75 / 115 | 38.79 / 117 |
| ch5: trousers | 33.75 / 115 | 38.79 / 117 |
| ch5: metal | 51.39 / 15 | 48.57 / 17 |

The hard tint edge is the cause of the max values (the block codec laps 1-2
texels across the mask boundary); inside the islands the mean error is well
under 1 level.  Real art has natural edges.

- Seams: coat patched v/h 229/217 (target 228/243); head 249/246 (255/254);
  trousers 242/210 (255/255); tools 103/70 (102/68); metal 136/134 (133/134).
- Neighbour own-art on shared coarse pages (must be < 32): common worst 29
  (`pl1000_leather_c_ng`, identical in the unedited build), ch1 worst 16, ch5
  worst 13.  No page needs `overlap_pages`.
- Self-test: build -> install -> status -> leftover-temp -> locked-target
  refusal -> uninstall -> every atlas restored byte-exactly.  `SELF-TEST PASS`.

## 7. Where `pl0020` appears in normal play

- It is a **prop of the player scene**: `generated/decls/md6def/pl/pl0000.md6.decl`
  has `prop "pl/pl0020.md6" { tag "coat" { parent "origin" } }`.  The player
  entitydef in all 14 chapters uses `pl/pl0000.md6`; the coat is inside that
  scene, not placed in any map (0 spawns; no map entity references it).
- Chapter 1's cutscenes `generated/decls/cutscene/cs1000.decl` and `cs1001.decl`
  animate `pl0020` (`name = "pl0020"` + `md6/cinematics/1000|1001/anim/*_pl0020*`).
- The outfit's clothes rect exists in all 14 chapter atlases, so the material is
  available in every chapter; whether the prop is visible at a given moment is a
  story/animation state, not a static map fact.
- Wet/dry: chapter 1 `an_emergency_call` has `i_rain_1..5` rain emitters
  (`environment/emitter/p00b/rain/courtyard_raina`) — a real wet scene.
  Chapter 5 `Inner_Recesses` has no rain entities — dry.  Both are reachable.
  `changeWetness 1 0` / `0 0` can force it if the console is used (command
  registered, not yet run in game).

Test instructions: `docs\raincoat_test_sheet.md`.

## 8. User clothes sheet (part C1'', replaces the B7 transfer)

The profile now uses the user's painted pl0020 clothes sheet instead of the B7
projection / colour transfer. Source:
`raincoat\user_art\pl0020_clothes_user_2026-11-20.png` (1254^2 RGB), upscaled to
1920 with Lanczos. The upscale lines up with the pl0020 islands
(`user_art\clothes_align.png`).

### 8.1 Composite, mask and dilation

`scripts\build_clothes_user_sheet.py` composites the upscale over the stock
sheet inside the **whole pl0020 clothes mask** (1,054,541 px: trousers,
waistcoat front panels and the shoulder strip, tie, collar, cuffs, pouches).
Near-black art (max channel < 16) keeps stock:

| kept stock | px | note |
|---|---:|---|
| islands 4, 5 (two 12-triangle shoe pieces) | 25,228 | 100 % black in the art |
| edge fringes on islands 11, 20, 23, 13, 12, ... | 1,208 | thin black gaps inside the island outlines |
| **total** | **26,436** | 2.5 % of the mask |

The hip pouches are **not** black in this art (island 23 is 99.61 % painted), so
they now carry the user's leather art. The applied art is dilated 8 texels past
the island edges into unused sheet only (273,616 px); the installer mask is
`raincoat\export\clothes_user\user_mask.png` = 1,301,721 px.

Per-island coverage is in
`raincoat\export\clothes_user\island_coverage.md`. Every island is 99.4-100 %
painted except the two shoe pieces; **foreign = 0 on every island**, meaning no
island texel samples a painted component whose majority lies on a neighbouring
island. Island fragments 7/9/22 have no rasterised texels (degenerate UVs or a
shared UV island).

### 8.2 Button inpainting (option c)

The four painted gold discs on the right waistcoat panel (centres
(1148,281), (1148,331), (1149,382), (1148,431), radius 26 px) doubled the mesh's
3D buttons. `scripts\inpaint_user_buttons.py` removes them with a ring-matched
paisley patch from clean areas of the two front panels (y 175-325 and 480-535,
outside the leather tabs), feathered over the last 5 px, inside the panel
islands only. Residual gold in the four holes: **0**. The leather tabs are
painted only and untouched.

The 3D buttons now show alone. Their colour comes from their own UV islands
(18-21), which carry the user art, so they read as dark metal/leather buttons;
if gold is wanted, those small islands need a brass fill (not part of this
stage). The record render is `export\preview_buttons_zoom.png`.

### 8.3 Previews (before build)

- `export\preview_ingame_coat.png` - coat on and open, head-and-torso at 1440 px
  tall, front + 3/4, like the chapter-1 screenshot.
- `export\preview_fullbody_nocoat.png` - full body, front / 3/4 / back, no coat.
- `export\preview_waistcoat_buttons.png` and `preview_buttons_zoom.png` - chest
  close-ups after the button inpainting (the pre-inpaint UV record is
  `clothes_user\button_candidates.png`).

The B7 region bake (`clothes_bake\pl0020_clothes_c_ng_bake_v3.png`) and its
region mask are kept for comparison but are no longer used by the profile.


## 9. Combined real art (part C2) and `raincoat_real`

The coat art is the user's charcoal/teal set:

- dry (segment 0): `raincoat\user_art\pl0020_coat_charcoal_teal_RGBA.png`
  (1920^2; alpha is all 255, RGB is the art);
- wet/second (segment 4): `...\pl0020_coat_charcoal_teal_second_colour_RGB.png`.

`profiles\raincoat_real.example.json` combines them with the user's painted
clothes sheet: chapters common, an_emergency_call, modelviewer, Inner_Recesses;
common carries the coat (both segments), clothes B7, damage C and the
accessories (leather); ch1/modelviewer the user clothes (custom
`clothes_user\user_mask.png`); ch5 the per-chapter accessories metal only. The
head stays stock.

| atlas | records | original -> patched | growth | sha256 |
|---|---:|---|---:|---|
| common | 3,383 | 3,547,940,032 -> 3,566,832,512 | +18,892,480 | `64558d322112197ff80e1859b2c05132f49a192e68b623ce9f453ac66b981cca` |
| an_emergency_call | 343 | 198,558,272 -> 199,809,088 | +1,250,816 | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` |
| modelviewer | 343 | 1,025,675,328 -> 1,026,929,024 | +1,253,696 | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` |
| Inner_Recesses | 46 | 2,628,899,840 -> 2,629,156,096 | +256,256 | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` |

Common and Inner_Recesses are **byte-identical** to the C' build
(`64558d32…` / `7b39771e…`): only the two clothes atlases changed.

Backups: common full 3,547,940,032 B; reverse deltas ch1 **3,839,564 B**,
modelviewer **4,383,419 B**, ch5 **2,651,311 B** (actual, self-test install).
Peak: 10,662,712,576 + 402,206,924 + 2,056,987,771 + 5,260,707,247 =
**18,382,614,518 B (17.1 GiB)**; the self-test asked for 18.39 GB with
190.33 GB free.

Verification (mip 0):

- coat dry (segment 0): inside 49.53 dB / max 24; band 41.06 / 23, rest
  57.24 / 6. Seams patched 87/95 vs **composite** 90/95; the old `18/21`
  comparison was the source art with no stock sheet outside the mask (see 9.1).
- coat wet (segment 4): inside 50.20 / 22; band 42.16 / 20, rest 57.70 / 6;
  seams patched 79/86 vs composite 81/86; QP byte 5.
- user clothes (ch1/modelviewer, 1,301,721 px mask): inside **46.59 / 34**;
  band **55.77 / 23** (the dilated edge band, nearly original); rest
  **59.64 / 13**; seams patched 103/134 vs composite 103/133.
- Segments 1-6 byte-identical on every replaced record; 343 records changed per
  clothes atlas (294 art + 49 promoted); every other record content-identical.
- Neighbour own-art: common 29, ch1 16, modelviewer 11, ch5 13 (all < 32).
- Self-test: build -> install -> status -> leftover temp -> locked refusal ->
  uninstall -> all four atlases restored byte-exactly. **PASS** (`selftest_user.log`,
  foreground; restored `common b24681fc6a6011477eda33370bedb6b7e392c018f89953196846fc80b4e2ee00`,
  `an_emergency_call 0a5a31177dea84251c27525f45f58d82f105c9f2010b905e9b15d5076108a302`,
  `modelviewer 5aed28a04eb62d1323087f05e5e9a0fcf402f897af9059ce4ce8ce7632161fcb`,
  `Inner_Recesses 54289fd4ac3922d4a818d152d5bb70912e66b53438489fa17908a183be7f219f`).
  The self-test removed its own 13.84 GB of temporary atlas copies.

### 9.1 The coat seam step: explained, not an encode defect

`scripts\diagnose_coat_seams.py` decodes the patched coat at mip 0 (both
layers), rebuilds the intended composite (art inside the pl0020 coat mask,
stock outside), and splits every 120-texel page-boundary step into inside the
mask, crossing the mask edge, and outside:

| layer | orientation | inside (patched / composite) | crossing (patched / composite) | outside (patched / composite) |
|---|---|---|---|---|
| dry | vertical max | 25 / 23 | 95 / 95 | 66 / 63 |
| dry | horizontal max | 26 / 19 | 87 / 90 | 76 / 75 |
| wet | vertical max | 22 / 21 | 86 / 86 | 63 / 60 |
| wet | horizontal max | 24 / 18 | 79 / 81 | 71 / 70 |

The 79/86 vs 18/21 was an invalid comparison: `seams_target` measured the art
everywhere, while the patched image is art inside the mask and stock outside.
The composite target reproduces the same 79-95 steps, and inside the islands
the step is <= 26 (the target's own 18-23 plus codec error). The heat maps
(`coat_seam_heat_dry.png`, `coat_seam_heat_wet.png`) show the blue page grid
with isolated hot spots only where the grid crosses an island edge, and
`coat_seam_worst_*.png` shows the worst segments on the mask boundary. The
encoder and page-border handling are correct; `install_mod.py verify` now also
reports `seams_composite`.

### 9.2 Coat renders (coat ON, dry and wet)

`scripts\render_coat_views.py` decodes both atlas layers and puts them, plus the
region clothes bake, on pl0020's own glb:

- `coat_views_dry.png`, `coat_views_wet.png` - front, 3/4, back;
- `coat_compare.png` - both layers stacked;
- `coat_closeups.png` - coat front and back at 2x.

The back view is fully covered by the coat, which is why the open-backed
waistcoat is not visible in game.

Combined test sheet: `docs\raincoat_real_test_sheet.md` (dry/wet coat,
waistcoat/trousers, collar, ch1 rain and model viewer).

## 10. Limits

- Only the diffuse (segment 0) and the coat's second albedo (segment 4) are
  encoded. Normal, specular, power and the detail `.bimage` stay shipped.
- The coat's wet layer is the atlas plane; the `pl0020_coat_detail_dt` detail
  bimage and `pl0020_coat_p_ng` power are untouched.
- The head sheet is 97.3 % shared with pl0017; a head edit changes pl0017 too
  (both are Sebastian).
- The pl0020 waistcoat is two front panels joined by shoulder straps and has no
  back panel; the inner faces share the front UVs, so a coat-hidden back render
  keeps the front art. The coat covers the back in game.
- The two shoe pieces (islands 4/5) keep stock black; the 1,208 px edge fringes
  inside the other islands also keep stock. The hip pouches, shirt/collar, tie
  and cuffs carry the user art.
- The 3D waistcoat buttons now show alone (the painted discs were inpainted).
  Their colour comes from their own UV islands (18-21), which carry the user
  art, so they read dark; a brass fill on those islands would make them gold.
- The 49 constant trouser pages were promoted; a constant page needs a full
  segment 0, `+0x0a`, QP bytes 0/1, 0x40 padding and a repack; child links are
  rewritten by the repack, no `.vmtr` change.


## 11. User-painted face on every Sebastian record and `full_real` C6 (2026-11-24)

`scripts\build_head_edit.py` decodes the stock pl0000/pl0020/pl0011 sheets at
1920 and upscales the 2026-11-20 painted face. The user's face **is** the face
now; the earlier hair/beard-only delta is superseded.

- **pl0020_head_c_ng and pl0011_face_c_ng** (long coat, ch1/ch15): the user's
  sheet as painted, clean.
- **pl0000_head_c_ng** (default outfit, every other chapter): the user's sheet
  plus the game's grime. The grime is `pl0000 stock - pl0020 stock` (the two
  stock sheets differ only in the painted dirt/grazes/scrape), applied as a
  per-channel multiplicative ratio `(stock0 + 8) / (stock2 + 8)`, clamped
  0.4-2.2 and only where the stock delta is > 1. That keeps the stock grime's
  contrast and texture on the user's lighter skin: 476,056 texels, mean change
  1.86, max 81. The user's scar survives it.
- **Teeth and tongue stay stock on all three.** The protected area is the UV
  coverage of the meshes that sample those blocks (`pl0001 m_mouth2`, `pl0020
  m_mouth1`, the `pl0020 m_mouth3` teeth charts), not rectangles, so the ear
  islands are not clipped: mouth 141,698 px, ears 45,910/45,973 px, nose island
  15,513 px, 0 changed inside the mouth. Skin, scar, eyebrows, moustache, ears,
  lips and eyes all come from the user's sheet.
- Outside the head UV coverage each sheet keeps its stock (545,163 px). The
  installer mask is the 3,141,237 px coverage of the sheets' meshes
  (`head_stage\head_coverage_mask.png`), used by all three edits.

**UV alignment (reported, no correction made).** The user painted on the stock
layout. At 1920 the eyelid line is 10-11 px higher, the nostril centre is
4.3 px left / 1.9 px up, and the lip top is exact; the mouth is painted 86 px
wider and the lower lip 52 px fuller (the art, not an offset). All landmarks are
within 11 px = 0.6 % of the sheet (0.006 UV). The ear and nose islands are
filled by the painted art (0 % unpainted). `head_alignment.png`,
`head_alignment_report.md`.

**`pl0011_face_c_ng` is a separate face record and is edited too.** It has its
own `.vmtr` record (common `26880,17280`), pixel-identical to the pl0020 head
stock; the record bound by material name wins (TEX-T44), not its decl's
`diffusemap` (`pl0020_Head_C_NG`). That is why the C4 in-game face was
unchanged. pl0011 is a cutscene model (ch1 cs1000/1001, ch15 cs1025; 0 spawns)
and its hair/beard are the shared `pl0010_*` payloads.

Face-record audit (all `*head*`/`*face*` materials used by the Sebastian ids):

| material | used by | record | edited |
|---|---|---|---|
| `pl0000_head_c_ng` | pl0000, pl0001, pl0018, pl0020 | common 28800,24960 | **yes** (user's face + grime) |
| `pl0020_head_c_ng` | pl0017, pl0020 | common 26880,19200 | **yes** (user's face, clean) |
| `pl0011_face_c_ng` | pl0011 | common 26880,17280 | **yes** (user's face, clean) |
| `pl0010_face_c_ng` | pl0010 | no `.vmtr` record; decl diffuse `pl0000_Head_dirt_C_NG` | no (dirt material, not a face record) |

No other head/face record is used by these ids.

`profiles\full_real.example.json` combines the raincoat and every face record:

| atlas | sha256 | size |
|---|---|---|
| common | `d19957845a36fe3e1c1ac8246573d3354cc333a88792d9c323239818a20c0691` | 3,573,768,192 |
| an_emergency_call | `09cbc67a323638fd016671d5cb5b564d93100880628fcf8dfc61c54f9babba02` | 199,809,088 |
| modelviewer | `4d5557121c3674cb2d20bc616b11041a41a7fb187d110adbd3b6fef3c4ccffda` | 1,026,929,024 |
| Inner_Recesses | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` | 2,629,156,096 |

Only common changes from C5; ch1/modelviewer/ch5 are byte-identical. Against
stock the common growth is +25,828,160 B (C6 is 342,912 B smaller than C5; the
full-face re-encode quantises differently). Each face record verifies 47.75-47.89
dB / max 26 inside the 3,141,237 px mask, outside band 43.74 / 26, rest 55.30 /
13; neighbour own-art common 29, ch1 16, modelviewer 11, ch5 13. The install
manifest records the live state: created 2026-11-24T16:41:32, all four atlases
`installed`, head mask 3,141,237 px.

**In game (user, 2026-11-24): PASS.** The user's face and scar show on pl0000,
pl0020 and pl0011; the grime is on pl0000 only; the grey hair/beard show. The
raincoat C3 (coat dry/wet, user clothes) also passes, and the real-art accessories
(leather on `pl0000_tools_c_ng`; metal fittings on `pl0000_tools_metal_c_ng` in
ch5) pass (TEX-T55).

The hair and beard are plain `.bimage` payloads in the 21 packages: independent
of the atlas. Live payloads: hair `b86166a1…` (`hair_pristine_colour`, shipped
alpha), beard `7358d9ff…` (`beard_new`, bit-exact alpha). The beard was installed
on top of the hair with `--stack` (manifest `stacked: true`,
`stacked_on_variant: payload`), so **one** `patch_packages.py uninstall`
restores both. A second payload install on already-patched packages without
`--stack` is refused; run `uninstall` first or pass `--stack`. The atlas
uninstalls separately with `install_mod.py uninstall`. Install order: uninstall
the current atlas (C4/C5 `full_real` or `raincoat_real`), preflight, install C6
`full_real`; the packages stay. Test sheet: `docs\full_real_test_sheet.md`.
