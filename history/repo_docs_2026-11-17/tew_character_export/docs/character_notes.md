# Character asset and format notes (Sebastian, The Evil Within 2014)

Findings from stages 2–3. Everything was verified against the retail Epic Games
Store install; file paths below are relative to the game root.

## 1. Sebastian's asset family

| | |
|---|---|
| Body, default outfit | `characters/pl/pl0000/model/pl0000_ng.md6mesh` (161 joints, 93 render units tall) |
| Body, long-coat outfit | `characters/pl/pl0020/model/pl0020_ng.md6mesh` (156 joints, same height) |
| Full-detail head (runtime prop) | `characters/pl/pl0010/model/pl0010_ng.md6mesh` (79 joints; world-space, z 74–93) |
| Clean-shaven head (local space) | `characters/pl/pl0001/model/pl0001_ng.md6mesh` (33 joints, centred at origin) |
| Crushed head (gore) | `characters/pl/pl0016/model/pl0016_ng.md6mesh` |
| Dismemberment parts | `pl0002` right hand, `pl0003` left hand + forearm, `pl0004` right leg + boot, `pl0005` left leg + boot, `pl0007` trouser piece |
| Reduced body | `pl0006` (118 joints; headless kit, `shadow_c` parts) |

LODs: the whole Sebastian family ships `_ng` only. No `_l`/`_m` files exist in any
package (other characters, e.g. Kidman `pl1000` and Joseph `pl9000`, do have them).

Outfits: `pl0000` (default) and `pl0020` (long coat), both in the main game.
No DLC package ships `pl0000`/`pl0020`; DLC player families are Kidman
(`pl5xxx`) and the Keeper (`pl8xxx`).

### Spawn chain

* Levels place an `idPlayerStart`; the chapter-6 save contains 9 of them, with
  entityDef **`player/start`** (one cutscene variant uses `olayer/start`).
* `generated/decls/entitydef/player/start.decl` is shipped and holds the
  third-person camera view lists.
* The player pawn itself is class `idPlayer`; **no shipped entityDef declares
  it**. All 13,281 `generated/decls/entitydef/**` files were scanned: none has
  `class = "idPlayer"`, and `generated/decls/entitydef/player.decl` actually
  contains an unrelated UI decl (`black_out`). The pawn entityDef is compiled.
* The pawn's model is the decl `pl/pl0000.md6`:
  `mesh "characters/pl/pl0000/model/pl0000_ng.md6mesh"`,
  `morphemeAsset "pl/pl0000"`.
* `modelviewer.tangoresource` has
  `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`, which
  attaches props to that body:

  | prop | tag / joint | note |
  |---|---|---|
  | `pl/pl0010.md6` | `head` @ `origin`, identity transform | the full-detail head |
  | `wp/wp0300.md6` | `r_hand` @ `attach_00` | weapon |
  | `wp/wp0100.md6` | `lantern` @ `attach_05` | lantern |

  Its `meshKits { Heads 2 { "headless" = <13 body submeshes> } }` gives the
  exact body-only submesh set used in stage 3:
  `m_ring__rm m_vest_metal__nvm m_holster__lt m_botton__nv m_hand_l m_metal5
  m_vest__nv m_boots2__bt m_metal__mt m_r_shrit_arm__na m_pants_leg__np
  m_r_sholder m_shirt__nn`.

## 2. Duplicate/damage surfaces in `pl0000_ng`

The body mesh carries a second, coincident copy of most garments for the damage
state. Drawn opaque they produce z-fighting speckle:

| base submesh | coincident damage submesh | shared vertices |
|---|---|---|
| `m_vest__nv` | `m_vest_damage__dv` | 75% of the damage mesh |
| `m_vest_metal__nvm` | `m_vest_metal_damage__dvm` | 100% (44/44 vertices) |
| `m_pants_leg__np` | `m__pants_damage__dp` | 77% |
| `m_botton__nv` | `m_vest_damage_belt__dv` | 64% |
| `m_r_sholder` | `m_r_shrit_damage1__dm` | 43–79% |

Legitimate coincident overlays (keep them, shade them transparent/alpha-tested
in stage 4): `m_Cornea` over `m_eye` (66–99% shared vertices, glass shader),
`m_eye_occ` over the face, `m_beard` and `m_eyelash_u_r` cards over `m_face`.

The default set is therefore: drop submeshes whose **name or material** contains
`damage` (two damage submeshes use base materials, so the name test is required),
and keep everything else.

## 3. `.md6mesh` skin tables (new)

### Joint id → joint slot

The map pipeline's docs treated the four vertex bytes as 1-based indices into the
joint-name/IBM list. That is not true for characters: hair id 72 would be
`r_ring_02`. The file contains, between the joint names and the IBM table, a
`8*ceil(n/8) - 1` byte list `P` that is a permutation of `1..len(P)`. The mapping
is:

```
pos = { value: index }          # first occurrence in P, 0-based
slot = pos[joint_id] + 1        # index into joint_names[] and inverse_bind[]
```

`joint_names[slot]` and `inverse_bind[slot]` are then correct. Verified on
pl0000/pl0001/pl0010/pl0020 (hair → `head`, eyes → `r_eye`/`l_eye`, beard →
`jaw`, boots → `r_foot`/`l_foot`/`r_toe`/`l_toe`) and on the rigid props
`bg0405` (id 4 → `rotate_00`, id 5 → `handle_rotate_00`) and `bg0309` (id 3 →
`body`). Implementation: `scripts/md6skin.py`.

### Inverse bind matrices

`inverse_bind` has `n` entries (model → joint, row-major 3x4); every rotation
block has determinant 1.0. Padded slots are identities. The joint position is
`-R^T t`; e.g. `pelvis` at z 53.5 and `head` at z 83.2 in `pl0000`.

### Weights

* 1 distinct joint id: byte 23 = 0 (rigid). 18,154 vertices.
* 2 distinct ids: only 16 levels (0, 16, 32 … 240). The byte is the weight of the
  **second** id; the first gets `1 - w1`. Verified on the beard: w correlates
  **-0.83** with the projection along `head`→`jaw`.
* 3/4 distinct ids: 5,106 + 6,380 vertices, byte values arbitrary 0–224 (81
  values). This looks like two packed 4-bit weights (two 2-bone skins), but that
  is **not proven**; the extra ids may be alternate influences. Treat as an open
  item before rigging.

### Hierarchy

No parent array is stored in the visible tables. Scans for an `n`-entry u8 or
u16 parent list with `parent < child` and plausible joint distance found nothing.
The name list is ordered topologically (origin, pelvis, spine, neck/head, limbs,
then fingers and facial/helper joints), so a hierarchy must be inferred from
names/positions or taken from the morpheme asset at rigging time.

## 4. Expanded meshes (`pl0003`–`pl0005`)

Those three files store every triangle with its own three vertices: the index
buffer has no sharing (`unique indices == 3 x triangles`, e.g. `pl0003`
`m_hand_l1`: 3,396 vertices / 1,132 triangles). The parser does not expand them;
the file itself is expanded. `pl0002`, `pl0006`, `pl0007` are normally indexed.

## 5. `.bimage` format codes (stage 4)

`bimage.py` documents format 5 (BC1 cubemaps), 9 and 11 (foliage BC1). Character
files use codes 6, 7, 8 and 10. **The code alone does not choose the codec**: the
same code occurs with both 8 and 16 bytes per 4×4 block in the chapter-6
package (codes 1, 6, 7, 8, 9 and 10 all show both sizes). The reliable signal is
the size of the top-mip record divided by the block count:

| bytes / 4×4 block | codec | decoder |
|---|---|---|
| 8 | BC1 (1-bit alpha when c0 ≤ c1) | `bimage.decode_bc1` |
| 16 | BC3 (8-bit alpha) / BC2 (4-bit alpha) | `bimage.decode_bc3`, `scripts/decode_bimage.decode_bc2` |

What was verified for the codes used here:

| code | Sebastian asset | size | reading |
|---|---|---|---|
| 6 | `pl0000_eye_occlusion_c_ng` (256×128) | 8 B/block | BC1; decodes to the smooth eye-shaped grayscale mask (alpha opaque) |
| 7 | `pl00_eye_cornea_c_ng` (256×256) | 16 B/block | whole image is **one repeated block** `0106…ffff…`; BC3/BC2 decode = flat white. The `0x01` mode byte and all-zero first-byte count are also consistent with **BC7 mode 0**, but the asset is constant, so the difference is invisible |
| 8 | `pl00_eyelash_c_ng` (512×512) | 16 B/block | BC3 (14,685 distinct blocks, smooth 255-level alpha); decodes to lash strands |
| 10 | hair colour/normal/spec, beard (2048²) | 16 B/block for all four | BC3 (alpha); the normal map is BC3 too (alpha unused) |

No BC7 decoder is included: the only BC7-candidate asset used by Sebastian is
the constant-white cornea. Codes 9/10 with 8 B/block are ordinary BC1.

### 5.1 Normal-map channel layout (hair, beard, eyelash)

The stand-alone normal maps are **plain RGB tangent-space**, not the
DXT5nm-style swizzle used by the virtual textures:

* `pl0010_hair_n_ng` (BC3): alpha is constant 255; R spans 0–255, G 16–235,
  B 165–255 with blue dominant. There is no X-in-alpha channel to reconstruct.
* `decode_bimage.py --mode normal` flips G (saved G = 255 − raw G, pixel
  correlation −1.0000; R and B unchanged), so the PNGs are OpenGL/glTF
  convention (green up). The raw source is DirectX, like the VTs.
* The VT `_n.png` maps are reconstructed from DXT5nm by `vt_extract.py` and are
  also written OpenGL. Both paths therefore leave the glb with OpenGL normals.
* The glb has no TANGENT attribute, so GLTFLoader sets `normalScale.y = -1`.
  Viewer code must not reset it (the map fly-through's old upside-down bug).
  The viewer records the loaded values (`1, -1` for every normal map) in
  `window.__info.normalScales`.
* Green-flip check (same method as the map pipeline): correlate the normal's
  R/G with the gradient of the hair diffuse luminance over opaque texels.
  After the flip, R vs d/du = −0.49 and G vs d/dv = +0.38; the raw G would be
  −0.38. That is the OpenGL height model (the two signs differ because PNG rows
  run down), so the source is DirectX and the green flip is the correct one.
  `scripts/check_normal_maps.py` reproduces the test.

## 6. Materials, shaders and decoded textures

Virtual textures were decoded with `vt_extract.py` (emulated page decoder,
mip 1): **9 materials, 664/664 pages, 0 missing**. The two damage materials were
skipped. Stand-alone `.bimage` assets were decoded with `decode_bimage.py`.

| Material | Storage | Shader keys | Decoded maps |
|---|---|---|---|
| `pl00_clothes_c_ng` | VT `common` 3840² (1920² at mip 1) | `lppalbedocharacterwithspec`, `ssssskin` | d/n/s |
| `pl0020_clothes_c_ng` | VT `Losing_Grip_on_Ourselves` 1920² | same | d/n/s |
| `pl0020_coat_c_ng` | VT `common` 1920² | `lppalbedocharacterwithspec_wetblend` | d/n/s |
| `hand_c_ng` | VT `common` 1920² | character + skin scatter | d/n/s |
| `pl0000_head_c_ng` | VT `common` 1920² | + `translucencyprogram occludertranslucencyskin` | d/n/s |
| `pl0020_head_c_ng` | VT `common` 1920² | same | d/n/s |
| `pl00_eye_c_ng` | VT `common` 960² | character + skin scatter | d/n/s (iris) |
| `pl0000_tools_c_ng` | VT `common` 1920² | character | d/n/s |
| `pl0000_tools_metal_c_ng` | VT `Losing_Grip_on_Ourselves` 960×480 | character, `noshadows` | d/n/s |
| `pl0010_hair_c_ng` | bimage fmt 10, 2048², BC3 | **no decl** (hair family: `lppalbedohairblend`, `haircolor`, `hairparms` from `pl00_hair_c`) | d (RGBA), n, s |
| `pl0010_beard_c_ng` | bimage fmt 10, 2048², BC3 | no decl | d (RGBA) |
| `pl0010_eyelash_c_ng` | card, transmap `pl00_eyelash_c_ng` (fmt 8, 512², BC3) | `lppalbedoalphaforwardanisotropic`, `clipthreshold 0.9`, hair params | d (RGBA), n, s |
| `pl00_eye_cornea_c_ng` | bimage fmt 7, 256² | `surftype_glass`, `lppalbedoalphaforward_eye`, `reflectionboost`, `metalness 1` | d (flat white) |
| `pl0000_eye_occlusion_c_ng` | bimage fmt 6, 256×128, BC1 | no decl | d (grayscale mask) |
| `pl0000_teethtongue_c_ng` | alias → `pl0000_head_c_ng` | (virtualmaterial) | copied head d/n/s |
| `pl0010_face_c_ng` | alias → `pl0000_head_c_ng` | (virtualmaterial) | copied head d/n/s |

Alpha coverage of the cut-out cards: hair 54 % above 0.5, beard 3 %, eyelashes
19 % above 0.5 (4.5 % above the decl's 0.9 clip). Hair and beard alpha is the
BC3 colour alpha; eyelashes use the transmap alpha.

Outputs: `textures/vt_mip1/` (VT PNGs, `material path with __` names),
`textures/char/` (all maps renamed per material, aliases included),
`renders/texture_contact_sheet.png`, `renders/hair_cutout.png`,
`renders/alpha_masks.png`.

## 7. Export composition

Final decision: **version B** (runtime composition) is the deliverable.

* Version A (body with its built-in head): `pl0000_ng` minus damage submeshes —
  21 primitives, 43,003 vertices, 52,420 triangles. Selectable with
  `export_character.py --assembly builtin`.
* Version B (runtime composition): the 13 body-only submeshes plus `pl0010_ng`
  minus `m_eye_screen` (that submesh belongs to a separate `eye_screen` kit) —
  21 primitives, 48,093 vertices, 55,094 triangles. `pl0010` vertices are already
  in body space (identity transform at `origin`), so no transform is applied.
  This is the default of `export_character.py` (`--assembly runtime`).

Both are bind pose, Z-up mesh data with a Y-up node matrix (same convention as
the map exporter), 128 render units = 1 glTF unit. The damage shell is excluded
by default (`--include-damage` keeps it).

**Neckline check (stage 5).** The untextured close-ups showed a few flecks on
the vest near the neckline. With textures applied, front and back close-ups are
clean; the only small bright spots are the shirt's blood/dirt texture and the
metal buckles. A proximity test on the raw vertices shows `m_shirt__nn` has 2 %
of its vertices within 0.2 render units of `m_vest__nv` (minimum 0.124), but the
two are separate layered meshes with different topology, not duplicate
geometry. Nothing was hidden or moved.

## 8. Textured glTF and viewer (stage 5)

### 8.1 Export texture set

`prepare_export_textures.py` reads `textures/char/` and writes
`textures/export/` plus `material_config.json`:

| Output | Rule |
|---|---|
| `_base.jpg` | opaque materials, max 1024 px, JPEG q91 (sRGB) |
| `_base.png` | hair / beard / eyelash, max 1024 px, RGBA (cut-out alpha) |
| `_normal.png` | max 1024 px, PNG, renormalised after resize, OpenGL green |
| `_rough.png` | max 512 px, from the `_s` spec map: roughness = 1 − spec (hair/eyelash use the strand-mask mapping below) |
| `_spec.png` | hair/eyelash RGBA, A = specular intensity from the `_s` mask |
| `_occlusion.png` | 256×128 RGBA: RGB 16/18/16, A = decoded eye mask |

The 17 material entries produce 42 images (18.89 MB) on disk. The final runtime
model uses 27 of them after material dedup (face and teeth share the head maps);
the embedded glb is **13.87 MB**.

Material roles in the glb:

| Role | Materials | Alpha | Notes |
|---|---|---|---|
| opaque PBR | clothes, coat, head, face, teeth, hand, tools, tools-metal, eye | OPAQUE | baseColor + normal + spec-derived roughness; tools-metal `metallicFactor 0.55` |
| cut-out | hair, beard, eyelash | MASK | cutoffs 0.5 / 0.5 / 0.9; double-sided; RGBA base. Hair/beard get the viewer's two-pass soft edge; eyelash stays single-pass |
| glass | cornea (`pl00_`, `pl0020_`) | BLEND | factor-tinted shell, alpha 0.16, metallic 0.35, roughness 0.05, `render_order 3` |
| overlay | eye occlusion | BLEND | dark RGBA card, alpha 0.42, `render_order 2`, drawn after the eye |

Hair and eyelash use their `_s` strand mask: roughness 0.70→0.55 (hair) and
0.62→0.52 (eyelash), and a KHR_materials_specular intensity in the alpha channel
(0.15–1.0 hair, 0.67–0.90 eyelash). The specular colour is tinted by the hair
colour `[0.48, 0.43, 0.31]`. Beard has no `_s` map and uses constant roughness
0.60 with a low specular factor. The roughness map is written as RGB with
G = roughness and B = 255 (R unused); the glTF metallic-roughness reader uses G
for roughness and B for metallic, and each material's `metallicFactor` decides
the metalness (0 for cloth/skin/hair, 0.55 for tools-metal).
`KHR_materials_specular` and `KHR_materials_anisotropy` are the only material
extensions.

### 8.2 Viewer

`scripts/build_viewer.py` copies `viewer/index.html` to `<work>/viewer/` and
copies the map pipeline's Three.js r160 `flythrough/lib/` and decoded
`flythrough/env/` (saveroom cubemap) next to it. Serve `<work>/` over HTTP and
open `/viewer/`.

* Lighting: saveroom cubemap (`PMREMGenerator`), warm key, cool rim, small
  hemisphere fill. A warm overhead/back directional light (2.8× key) is switched
  on for the `back`, `behind_shoulder`, `behind_3q` and `hair` presets; it gives
  the dark hair the overhead-lamp highlights the game rooms have. The `Env`
  slider scales `envMapIntensity`.
* `Look`: **Viewer** (plain ACES) or **Game** (the chapter-6 fly-through grade:
  near-monochrome, green shadows / warm highlights, lifted blacks, vignette,
  grain, bloom). Saturation is 0.18 instead of the environment grade's 0.12 so
  the face and iris do not read as pure grey; the rest of the grade is the same.
  Lighting/exposure are character-specific. The game grade is deliberately
  near-monochrome; the plain look is the colour reference.
* `Hair`: **Two-pass** (default: pass 1 `alphaTest 0.9`, depth write on; pass 2
  alpha-blended, depth write off, depth test on, double-sided), **Mask** (the
  glb's single-pass cutoff), or **Alpha hash** (three.js `alphaHash`,
  `alphaTest = 0`). The glb itself keeps `MASK`; hair cutoff is 0.5 (0.35 was
  tested and made the silhouette spikier). Eyelash keeps its 0.9 clip and has no
  second pass; beard gets the same two-pass soft edge.
* Hair/beard/eyelash use `MeshPhysicalMaterial` anisotropy (0.75 hair, 0.5
  beard/eyelash) with `anisotropyRotation = π/2`: the strand direction runs
  along V (the diffuse/alpha structure tensor is 2.4× stronger across U, and the
  cards are tall in V). Specular is tinted by the hair colour and `envMapIntensity`
  is 0.25, so the saveroom cubemap no longer paints a blue shell.
* `haircolor` check: the built-in-head `pl00_hair_c` decl carries
  `haircolor {0.48, 0.43, 0.31, 0.3}`; a flat RGB multiply of the already-dark
  runtime hair texture renders near-black, so it is used as the **specular**
  tint rather than a diffuse multiplier. The 0.3 fourth component reads as a
  blend weight; a 30 % diffuse tint is subtle and was not applied.
* Normal maps: **do not reset `normalScale`**. GLTFLoader sets y = −1 because
  the glb has no tangents; the viewer leaves it untouched.
* Eye occlusion and cornea are transparent-pass materials; `renderOrder` 2 and
  3 keep them after the opaque eye. `depthWrite = false` on both.
* Camera presets: front, 3/4, side, back, behind-shoulder, behind-3/4, face,
  hair. URL hash: `#view=behind_shoulder&look=game&hair=twopass&cut=0.5&shot=1`.
  `&model=coat|builtin` loads the alternative textured exports; `&cut=` overrides
  the single-pass hair/beard cutoff, `&aniso=` the anisotropy rotation, `&henv=`
  the hair envMapIntensity and `&htint=` the 30 % haircolor diffuse blend, all
  for comparison. `shot=1` hides the UI, renders a square frame twice and sets
  `window.__shotReady`.

### 8.3 Renders

`scripts/capture_renders.py` starts a local HTTP server, uses an existing
Chrome/Edge in headless mode (no download, no Playwright), and captures 1000×
1000 frames:

```powershell
python scripts\capture_renders.py
```

Outputs under `renders/`:

| File | Content |
|---|---|
| `stage5/front.png` etc. | plain front, 3/4, side, back, behind-shoulder, behind-3/4, face, hair |
| `stage5/game_*.png` | game-look front, behind-shoulder, behind-3/4, face |
| `stage5/plain_hair_hash.png` | hair alphaHash option |
| `stage5_plain_views.png` | 4×2 contact sheet |
| `stage5_game_look.png` | 2×2 game-look sheet |
| `stage5_closeups.png` | face plain, hair plain, hair alphaHash, face game |
| `stage5b_compare.png` | stage-5 before / stage-5b after, 6 paired views |
| `stage5b_cutoff.png` | single-pass mask cutoff 0.35 vs 0.50 |
| `stage5b/` | before/ and after/ individual 1000×1000 frames |
| `stage5c_compare.png` | overhead-light before/after: hair plain, behind-shoulder plain/game |
| `stage5c_aniso.png` | anisotropyRotation 0 vs π/2 under the overhead light |
| `stage5c_options.png` | hair env 0.25 / 0.40 / 0.40 + 30 % haircolor tint |
| `stage5c/` | before/ and after/ individual frames |
| `stage5_manifest.json`, `stage5b_manifest.json`, `stage5c_manifest.json` | URLs, files, browser and Chrome profile path |

### 8.4 Final outputs

| File | Content |
|---|---|
| `out/sebastian.glb` | **final**: textured runtime head (body + `pl0010`), 55,094 tris, 12 materials, 27 images, 13.87 MB |
| `out/sebastian_untextured.glb` | stage-3 bind-pose runtime head, no textures, 1.89 MB |
| `out/sebastian_builtin_head_textured.glb` | textured built-in-head variant A, 52,420 tris, 13.69 MB |
| `out/sebastian_builtin_head.glb` | untextured variant A |
| `out/sebastian_coat_textured.glb` | textured long-coat outfit, 50,767 tris, 13 materials, 14.79 MB |
| `out/sebastian_coat.glb` | untextured long-coat outfit |

`validate_character_glb.py` checks every texture reference, embedded PNG/JPEG
payload, alpha mode and extension texture; the map pipeline's `validate_glb.py`
checks the accessors. Both files pass. The old `sebastian_headprop.glb` and
`sebastian_body.glb` are stage-3 leftovers, kept rather than deleted.

### 8.5 Hair pass (stage 5b)

The approved stage-5 hair read as a plastic shell: a broad blue cubemap sheen,
hard card edges and a solid bottom. Stage 5b changes only the hair family:

* **Spec/roughness from the strand mask.** `pl0010_hair_c_ng_s` (previously not
  exported) is normalised by its 99.5th percentile. Hair roughness runs
  0.70→0.55 (mean 0.663); eyelash 0.62→0.52. The same mask drives a
  `KHR_materials_specular` texture (alpha = intensity), so only strand cores are
  glossy. `envMapIntensity` is 0.25 (was 1.0): the blue cubemap sheen is gone.
* **Anisotropy.** The glb carries `KHR_materials_anisotropy` (0.75 hair, 0.5
  beard/eyelash) and the viewer uses `MeshPhysicalMaterial`. Rotation is π/2:
  the strand direction is V, confirmed by the structure tensor (gradient energy
  across U is 2.4× the energy along V) and the tall card UVs. Specular is tinted
  with the hair colour `[0.48, 0.43, 0.31]`.
* **Two-pass edges.** Viewer default: pass 1 opaque `alphaTest 0.9`, depth write
  on; pass 2 alpha-blended, depth write off, depth test on, double-sided. Beard
  uses the same treatment; eyelash keeps its 0.9 clip and stays single-pass.
  Mask and alphaHash remain selectable.
* **Cutoff comparison.** Single-pass mask cutoff 0.35 vs 0.50: 0.35 exposes more
  card holes and makes the silhouette spiky; **0.50 reads closer** to the dense
  game hair. The glb keeps `MASK 0.5`; the viewer's two-pass mode supplies the
  soft edge.
* **`haircolor`.** `pl00_hair_c` (built-in-head hair) has
  `haircolor {0.48, 0.43, 0.31, 0.3}`; the runtime `pl0010_hair_s_ng` decl has
  `haircolor 0.5`, `anisocolor1 {0.56,0.42,0.35}`, `newspecularscale 0.2`. The
  runtime texture is already dark brown (mean RGB 36/30/27 over opaque texels);
  a flat RGB multiply renders near-black, so it is **not** used as a diffuse
  multiplier. It is used as the specular tint. The 0.3 fourth component reads as
  a blend weight; a 30 % diffuse blend is subtle and was not applied.

Before/after: `renders/stage5b_compare.png` (hair plain, hair alphaHash,
behind-shoulder plain/game, face plain/game) and `stage5b_cutoff.png`.
`capture_hair.py` reproduces them with the same headless-browser method as
`capture_renders.py`.

### 8.6 Stage 5c — overhead light and anisotropy verification

The stage-5b hair was correct in the face view but flat black from behind.
Stage 5c adds a warm **overhead/back directional light** (2.8× the key, i.e.
2.8 × look-key intensity). It is switched on only for the `back`,
`behind_shoulder`, `behind_3q` and `hair` presets; front/side/3-4 views keep the
original key/rim setup. The light is aimed from above/behind-left at the model
centre and does not cast shadows. It restores the strand texture and lighter
top highlights in the main in-game reference angle.

Anisotropy A/B under that light (`stage5c_aniso.png`):
`anisotropyRotation = 0` vs `π/2`. The π/2 image keeps the highlight band
elongated along the strands; the difference is subtle at roughness ≈0.66 but
consistent with the V-axis structure-tensor result, so **π/2 stays**.

Fallback options (`stage5c_options.png`): `envMapIntensity` 0.25 (default) vs
0.40 vs 0.40 + 30 % haircolor diffuse blend. The overhead light already fixes
the flat back, so the default remains **0.25, no diffuse tint**. 0.40 is slightly
brighter; the 30 % tint is slightly darker/richer. They are selectable at
runtime with `&henv=0.4` and `&htint=0.3` for comparison.

Before/after: `renders/stage5c_compare.png` (hair plain, behind-shoulder
plain/game). `scripts/capture_hair_light.py` reproduces the sheet and the options.

## 9. Rigging

Stage 6 is a report only; the delivered `.glb` stays in bind pose. See
`docs/rigging_report.md` for the 161-joint skeleton facts, the Morpheme asset
check, the 2-bone proof and unresolved 3/4-bone nibble, the rigid and branch
sanity checks, the glTF plan and the relative-size estimate.

Rig stage 1 (`scripts/check_rig_facts.py`) re-derives those facts and corrects
two of them: the `8t-1` list is a real slot reordering (not a padded identity)
with `8t-n` padding ids, and the 79-joint head prop is a **separate, finer
facial rig** that shares only 20 joints with the body and adds 58 facial joints.
`docs/rigging_report.md` §7 has the numbers.

Rig stage 2 (`scripts/rig_hierarchy.py`) builds the export skeleton: 219 joints
(161 body + the head prop's 58), 21 shared names merged, every link tagged with
its evidence (`naming`, `order`, `weights`, `anchor`) and marked inferred — no
shipped resource stores the tree, and the `.bma` payload is still undecoded.
The pre-order slot list, the corrections to the stage-6 parent guesses and the
ambiguous links are in `docs/rigging_report.md` §8.

Rig stage 3 (`scripts/test_weights34.py`) resolves the 3/4-bone weight byte: the
`nibble` decode is falsified (a dead 4th influence on 6,380 vertices and
`h+l > 16` on 2,484), and the surviving `nested` two-level blend
`w = [(1-l),l] (x) [(1-h),h]` reproduces the proven 2-bone weights, uses every
stored id, and is the smoothest candidate on the beard. See
`docs/rigging_report.md` §9.
