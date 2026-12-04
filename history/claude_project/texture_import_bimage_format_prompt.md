# Texture import: `.bimage` format stage (agent prompt)

Written 2026-11-17. Part of the texture import project (`texture_import_` docs). The fenced block at the end is the prompt for the agent; everything above it is context for you.

## Why this stage
The plan has changed from "patch the VT atlas" to **de-virtualising a material**. A material decl with `usevirtualmapping 1` takes its texels from the atlas. If the decl is switched to `usevirtualmapping 0`, the engine should load the `.bimage` names the decl already lists. For Sebastian's clothes (`pl00_clothes_c_ng`) the main maps are **not shipped** in any package. A loose file at that path therefore goes through the loader's "not in any package" fallback (`FUN_140084D90`), even in production mode.

That needs a `.bimage` writer we trust for any size and role, not only copies of donor headers. The decl edit and the package question are a separate stage. This stage is only about the image format.

## Facts going in
- Plain `.bimage`: 0x2e-byte header, then one 20-byte record per mip, then BC1/BC3 (or raw) payload. The existing pure-Python decoder reads it. `make_test_textures.py` already wrote a magenta file by cloning a donor header, and it decodes back correctly. The game hasn't loaded it yet.
- Header fields seen (checkpoint 1): version 9, `flags_u64` 0, depth 0, `b20` 0/1, `f21` 3/8/10/11, `f25` 4/5, `f29` 0/1/4. The field called "format code" doesn't predict the codec.
- Copies of the same texture differ only in a header stamp (0x53e294ef, 0x545c0f22, 0x54c2d152, 0x54f0e93c). As Unix times these fall in Aug–Nov 2014, so it's probably a source file time.
- Likely relative: Doom 3 BFG Edition (id Software, GPL), `neo/renderer/BinaryImageData.h`, `BinaryImage.cpp`, `Image_load.cpp`. From memory, not checked: `bimageImage_t {level, destZ, width, height, dataSize}` (20 B, the same as TEW's mip record); `bimageFile_t {sourceFileTime, headerMagic 'B''I''M'+version, textureType, format, colorFormat, width, height, numLevels}`; written big-endian; `colorFormat` ∈ {DEFAULT, NORMAL_DXT5, YCOCG_DXT5, GREEN_ALPHA}. BFG uses version 10 and TEW uses 9.
- The only loose `.bimage` the game ships, `constantcolor_1_1_1_1_.bimage`, is identical to its package entry.
- Clothes material `pl00_clothes_c_ng`: VT rect 3840² in `common_vmtr` (`virtualmapping` scale 0.015625 = 3840/245,760). Unshipped maps:
  - `diffusemap` → `pl0000_Clothes_C_NG`
  - `bumpmap` → `pl0000_Clothes_N_NG`
  - `specularmap` → `pl0000_Clothes_S_NG`
  - `powermap` → `pl0000_Clothes_P_ng`
  - `diffusemap2` → `pl00_Clothes_N2`
  - `bumpmap2` → `pl00_Clothes_N3`

  The SSS mask, detail, `_i` material map, `pl00_clothes_m` and `objdetail_n` are shipped `.bimage` files and are out of scope. `pl00_clothes_damage_c_ng` uses the same `pl0000_Clothes_*` names.
- The VT decoder's plane mapping: block 1 = YCoCg diffuse (A=Y), block 2 = DXT5nm normal (X=A, Y=G), block 0 R = specular, block 3 = second plane set, block 4 unused.

## Before you hand this over
Fill in `<MODDED_MAPS>` in the prompt: the folder with your modded clothes maps, and which map each file is (diffuse, normal, spec, power, N2, N3) and at what size. If you leave it, the agent asks at checkpoint 1.

````markdown
# Texture import: the .bimage format, from field map to a trusted writer

## Background
Repo: `Command_console\tew_texture_import\` (read its README, docs/target_survey.md, docs/console_tools_check.md
and dump\texture_import\survey\survey.json first). Reference repos, read-only:
`Command_console\tew_map_export\`, `Command_console\tew_character_export\` (package reader, .bimage decoder,
VT decoder under Unicorn).

Goal of this stage: understand the plain .bimage header well enough to write correct files for any size and
role, without cloning a donor header, and produce the first real assets: Sebastian's modded clothes maps as
loose .bimage files under their unshipped names. Editing the decl and getting it loaded is NOT part of this
stage.

Known facts: see the context doc `claude/texture_import_bimage_format_prompt.md` (header layout so far, the
2014 header stamps, the BFG relative, the clothes map names, the VT plane mapping). Re-check them; don't
re-derive them.

## Rules
- Game installs, the sandbox and the save/profile folders are read-only for you. Never run EvilWithin.exe; the
  user runs the game. Unicorn emulation of exe functions is allowed.
- No third-party binary downloads or modding tools. Python packages go into the project venv only.
- Doom 3 BFG source (GPL) is a reference to read. Don't copy its code into the repo. Struct layouts and enum
  meanings are fine to use, with the source named in the docs.
- Don't delete user files. Outputs go under `dump\texture_import\bimage\` (scratch) and
  `dump\texture_import\clothes\` (assets). The repo holds code and docs only. Neutral author, no personal names
  or user paths in files or commits.
- Mark every claim as **verified** (data or code shows it), **static** (read from the exe), or **assumed**.

## A. Field map (offline)
1. For all 27,018 .bimage entries in survey.json, compute the payload kind from the mip-0 record: bytes per
   4x4 block (8 = BC1-like, 16 = BC3-like), or w*h*4 (RGBA8), w*h (1 byte per pixel, e.g.
   `pl0000_clothes_i_ng` 1024², 1,048,642 B), or other.
2. Parse the header byte by byte in both endiannesses. Cross-tabulate every candidate field (b20, f21, f25,
   f29, and any other unnamed bytes) against payload kind, against the decl key the texture is used under
   (diffusemap, bumpmap, specularmap, powermap, masks, transmap, ...), and against the name suffix (_c, _n, _s,
   _p, _m, _i, _mask). Report which field selects the codec, which looks like colour space or role, and which
   looks like texture type.
3. Line the header up against BFG's bimageFile_t (sourceFileTime, magic+version, textureType, format,
   colorFormat, width, height, numLevels) and account for TEW's extra ~10 bytes. Check the stamp hypothesis:
   is the stamp a source file time, and does anything validate it?
4. Static check with the REA MCP: find the exe's .bimage loader (magic/version check, the switch that maps the
   header to a GPU format, any sRGB decision, any check on mip count, size or stamp). Say whether the loader
   trusts the header or recomputes sizes, and what makes it reject a file.
Output: `docs/bimage_format.md`, one table (offset, size, endianness, name, values seen, meaning, evidence
class) plus the loader notes.

## B. Conventions per role (offline)
1. Normal maps: decode several shipped plain normals (`pl0010_hair_n_ng`, `objdetail_n`, others) and say
   which layout they use (DXT5nm X=A/Y=G, plain RGB, BC1) and which header values go with it. Note that the map
   export found OpenGL-convention normals.
2. Colour space: where sRGB comes from (header field, decl key, or nothing). Decide with evidence what the
   writer should set for diffuse versus linear maps.
3. Mip convention: how far chains go (the 2048² donors have 10 levels, down to 4x4?), non-power-of-two sizes
   (does any shipped plain .bimage have one? 1920 and 3840 matter), and how game mips look (box or better,
   gamma-correct or not), judged by decoding a few and comparing with mips you regenerate.
4. Map each clothes key to its source plane: diffuse, normal, spec, power, N2, N3. For each one, say which
   header values, codec and layout the writer must produce.

**Checkpoint 1:** stop. Report A and B. Ask for `<MODDED_MAPS>` if the user hasn't given it.

## C. Writer
1. `scripts/bimage_writer.py`: PNG (or TGA) in → .bimage out. Take role as an argument (diffuse, normal, spec,
   power, mask, raw); it sets codec, colour space and channel layout from B. Build the header from fields, not
   from a donor. Generate mips by the game's convention. Support any size that is a multiple of 4, including
   1920 and 3840, unless A/B show the loader rejects those (then resample to the nearest supported size and say
   why).
2. BC1/BC3 encoding: choose a venv-installable encoder (for example etcpak or quicktex; check that it really
   encodes BC1 and BC3) or the game's own DXT compressor under Unicorn (`TestJobParallelHQDXTCompress` is a
   hint that one exists). Say which you chose and why, with a quality comparison if you tried both.
3. `--inspect` mode: print every header field and mip record of any .bimage by its name from A.

## D. Validation (offline)
1. Header round trip: for 20 shipped textures covering every payload kind and role, decode, take their field
   values, rebuild the header with the writer and compare. Header and mip records must be byte-identical; the
   stamp can be copied or set, but say which.
2. Image round trip: decode a shipped texture → write → decode again. Report PSNR per channel against the
   original decode, with a diff image for the worst case.
3. Inspect the magenta test file and a writer-built equivalent side by side; they must match field for field.

## E. Clothes assets
1. From `<MODDED_MAPS>`, build loose .bimage files under the unshipped names, at the internal paths:
   `generated\textures\characters\pl\pl0000\model\texture\<name>.bimage` (lower case for the file name only
   if A shows the loader lower-cases paths; otherwise keep the decl's case). Build them under
   `dump\texture_import\clothes\loose\`. Don't place anything in the sandbox.
2. Also build a clearly tinted test set: the same maps with diffuse shifted strongly (for example to red), so a
   successful load is unmistakable in a screenshot.
3. Write `dump\texture_import\clothes\manifest.json`: for each file its name, internal path, role, source
   image, size, mips, codec, header values and sha256.
4. Add a section to the console sheet (`docs/console_session_1.md` or a new `console_session_2.md`):
   `listImages` / `findImageInMaterial` lines to see whether the engine ever asks for the `pl0000_Clothes_*`
   names, and `writeImage` lines for ground truth on one shipped plain texture (to confirm the decoder matches
   the game).

**Checkpoint 2:** commit, update the README and docs, list leftovers, and stop. Report the field table, the
round-trip numbers, the assets built and anything still assumed.
````
