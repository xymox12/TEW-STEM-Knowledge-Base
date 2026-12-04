# Clothes shader route (TEX-T57)

**Development route only.** It is for iterating on Sebastian's outfit quickly. Production installs use the package-payload (B7) route.

Puts a custom texture on Sebastian's default clothes in chapter 5 without the 3.5 GB
atlas repack. Proven in game 2026-11-28.

## What it does

| Part | Where | Backed up how |
|---|---|---|
| Clothes decl `pl00_clothes_c_ng` points at `lppalbedocharacterwithspec_onlyvmtrs` and gets `transmissionmap "…/pl00_clothes_tweed"`; the stock `ssssskin` stays | `inner_recesses.tangoresource`, patched in place | the original entry bytes and table record, saved from your install |
| Pixel shader `lppalbedocharacterwithspec_onlyvmtrs_outputseparatespecular.pd3d` replaced by `shaders/albedo_tweed_oss.hlsl` | `common.tangoresource`, patched in place | same |
| Loose `pl00_clothes_tweed.bimage` built from your PNG | `<game>\base\generated\textures\characters\pl\pl0000\model\texture\` | new file; uninstall deletes it |

The shader is compiled on your machine with the game's own `D3DCompiler_43.dll`, and its
4-byte program id is read from your install. STEM carries only the HLSL source.
Backups go to `TEW_WORK\shader_route\manifest.json`, outside the repo.

**Known side effect (accepted for development).** `scripts/check_onlyvmtrs.py` on the stock install found 10 Ruvik
material decls (em8900, em8940, em8950) in `an_evil_within` and `modelviewer` that use
`_onlyvmtrs`, plus three cutscene render-program decls in `common`. The shader replacement is
in `common`, so those Ruvik materials would also get the tweed shader (if they use an SSS
program). Chapter 5 is unaffected. Uninstall before playing that chapter, or pick a different
program.

## Commands

Run from `tew_texture_import` with `env.ps1` loaded, using `.venv\Scripts\python`:

```
scripts\shader_route.py test                 read-only: build, compile, in-place fit check
scripts\shader_route.py test --roundtrip     also apply and uninstall on COPIES of the two packages
scripts\shader_route.py build --png sheet.png
scripts\shader_route.py apply --png sheet.png      writes the live install (game closed)
scripts\shader_route.py update-texture --png new.png
scripts\shader_route.py status
scripts\shader_route.py uninstall
```

`--spec-gain` (default 0, matte, the value confirmed in game) and `--sss-strength` override
the shader's shine and the decl's `ssssstrength` (stock 3.75).

After `apply`: start the game, at the main menu run `scripts\loose_mode.py enable`, load
chapter 5. The sheet uses the `pl00_clothes_c_ng` UV layout.

## Limits

- Chapter 5 only (`inner_recesses`). Other chapters need the same decl patch in their packages.
- `apply` refuses if a patch does not fit its compressed slot; it never rewrites a package.
- `scripts\loose_mode.py` hooks the game at run time and is unchanged.

## Hair and beard (loose file)

`scripts/loose_texture.py` handles the parts that are plain `.bimage` files. A loose copy at
the packaged path is served after `loose_mode.py enable`; no package is patched.

```
scripts\loose_texture.py apply --part hair  --png hair.png     (game closed)
scripts\loose_texture.py apply --part beard --png beard.png    (beard: same route, unproven)
scripts\loose_texture.py status
scripts\loose_texture.py remove --part hair                    (or --part all)
```

The payload comes from `make_hair_from_image.py`: the game's header, flow channel and cut-out
alpha are kept (`--alpha shipped`), and BC3 mips are encoded from your PNG. An existing file at
the target is backed up and restored on `remove`.

## Head probe (`--material head`)

Same route for `pl0000_head_c_ng` (chapter 5), to find out whether skin can use it.
The survey (`scripts/survey_face_skin.py`) shows the head decl uses the same albedo and SSS
programs as the clothes, plus a translucency pass. The shader is shared: if the clothes route
is already applied, the head apply leaves the shader alone. Uninstall the head first.

```
scripts\shader_route.py apply --material head --tint magenta      (game closed)
scripts\shader_route.py status --material head
scripts\shader_route.py uninstall --material head
```

`--tint` makes a flat 2048² test sheet (no art needed). A real face sheet must be in the
head UV layout. Status and backups are kept separately per material.
