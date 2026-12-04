# Coat route (chapter 1 raincoat, pl0020)

Status (2026-12-03): the coat runs on the coat-only albedo program `lppalbedocharacterwithspec_sebcoat` (a port of stock `lppalbedocharacterwithspec_wetblend`). The dry sheet is `pl0020_coat_k` and the wet sheet is `pl0020_coat_wet_k`, both written with `update-texture`. Chapter 1 loads, and the owner confirmed the lighting and the dry and wet looks. The boots stay on `lppalbedocharacterwithspec_sebkit`.

Source files and backups: `local\coat` (git-ignored; earlier backups stay in the old `TEW_WORK\boots_coat_sebkit`). The coat-only shader source is `build\coat_port\lppalbedocharacterwithspec_sebcoat.hlsl`.

## Commands

All subcommands run from `tew_texture_import` with `.\stem coat <action>`. Writes need the game closed.

- `status`: read-only. Checks the source files in `build\coat_sebcoat_set` against their sha256 (including the `.pd3d` header rule), and lists which coat files are in the live game.
- `plan`: read-only. Lists every file `install` would write.
- `build`, `verify`: build and check the new model entries in memory (`pl0020_route.py`). Never writes.
- `install`: backs up the replaced loose files, writes the loose files, checks each hash, then renames the coat names in the chapter 1 model entry. Refuses if the state record already exists (run `uninstall` first).
- `uninstall`: sets the coat names back to stock in every package that has them, then removes the loose files the route added. Uses `build\coat_apply_state.json`. Other patches in the same packages stay. Also run by `.\stem uninstall`.
- Other chapters: `.\stem longcoat apply --feature coat --packages all` (see `docs\pl0020_route.md`).
- `update-texture [--png <dry.png>] [--wet <wet.png>] [--normal <normal.png>] [--size 2048x2048]`: builds `pl0020_coat_k.bimage` (dry), `pl0020_coat_wet_k.bimage` (wet) and optionally `pl0020_coat_test_n.bimage` (normal) from PNGs, backs up the current files, replaces only those, and checks the hashes. Refuses if the route is not applied.
- `update-texture --restore-approved`: puts back the approved dry sheet and normal from the work folder.
- `update-texture --bimage <file>`: installs a prebuilt dry sheet as-is (format must match the approved sheet).

## What is installed now

Package: `base\an_emergency_call.tangoresource`, hash `305219c2…` (approved coat patch). Stock package hash `900437a5…` is stock coat plus the chapter 5 boots patch, not pure stock.

Loose files under `base\generated`:
- `decls\material\characters\pl\pl0020\model\texture\pl0020_coat_k_ng.decl`: `lppalbedoprogram lppalbedocharacterwithspec_sebcoat`; `transmissionmap` = `pl0020_coat_k` (dry); `translucencymask` = `pl0020_coat_wet_k` (wet); `sparebumpmap` = `pl0020_coat_test_n`; `virtualmapping { 0.0078125, 0.0078125, 0.1171875, 0.0703125 }` (the stock coat record at 28800, 17280).
- `shader_retail\hlsl_pc\lppalbedocharacterwithspec_sebcoat.pd3d` (headed, 8,824 bytes, `37 2d c5 19` id plus big-endian size plus DXBC), `.vd3d` (stock wetblend), `renderprogs\shader_retail\pc_d3d\lppalbedocharacterwithspec_sebcoat.shaderbin2` (stock wetblend copy), `decls\renderprog\lppalbedocharacterwithspec_sebcoat.decl` (stock wetblend copy).
- `shader_retail\hlsl_pc\occluderdetail_sebkit.*` and `decls\renderprog\occluderdetail_sebkit.decl`, `renderprogs\...\occluderdetail_sebkit.shaderbin2` (depth pass).
- `textures\characters\pl\pl0020\model\texture\pl0020_coat_k.bimage` (dry), `pl0020_coat_wet_k.bimage` (wet), `pl0020_coat_test_n.bimage` (normal).

Keep untouched: `decls\renderprog\lppalbedocharacterwithspec_sebkit.decl`, and the pl0000 boots decl and sheet. They belong to the shoes route (`.\stem shoes`); the coat install accepts them being absent, and refuses only a changed copy of that decl.

## Shader

`lppalbedocharacterwithspec_sebcoat` is the stock wetblend port with two changes:
- Dry albedo: `transmissionmap` (t8) instead of the VT YCoCg decode at t3.
- Wet albedo: `translucencymask` (t13) instead of the stock VT wet layer at t4. The wet sheet is mixed by `clothingwetness.y`, then squared and multiplied by `scorchcolor`, which is the stock order.

The translucency term also reads t13, but `translucencyfactor` is 0 for the coat, so that term is zeroed and does not change the lighting.

The spec mask (t2, VT page 0) and all lighting are unchanged, so the coat still needs its VT rect valid. The rect is set in the decl's `virtualmapping`.

## Findings

- **A loose `.pd3d` needs the 8-byte header.** It must be `[4-byte program id][4-byte big-endian size][DXBC]`. The raw compiler output (starts with `DXBC`) crashed chapter 1 at the end of the load screen. The stock and sebkit files both have the header. `coat_route.py` now checks it in the source preflight.
- **The engine binds VT slots by name from the `.shaderbin2` table.** t3 is `physicalvmtrpagesmap1`, t8 is `transmissionmap`, t13 is `translucencymask`. A plain decl key cannot take t3 without repacking the table, so the wet sheet uses t13 instead.
- **The sebcoat decl's VT rect must match the coat record.** The first sebcoat decl pointed `virtualmapping` at the trashbag rect (21120, 13440), which is not the coat. The stock coat record is 28800, 17280, so the decl now uses the stock values.
- **Compressed model entries hide names.** `pl0020_ng.bmd6model` is inside a deflate stream in the package. A raw byte search for `pl0020_coat_k_ng` finds nothing. Decode the entry first (`patch_packages.PackageView.read_payload`), then count names.
- **Packaged files win over loose ones.** A loose file is used only for a name that no package supplies. The coat's `pl0020_coat_k_ng` decl is not in any package, so the engine loads the loose one.
- **The depth-fill pass writes normals and gloss.** `depthfillprogram occluderdetail_*` writes the normal and gloss into the lighting buffer. The sebkit depth pass replaces the stock `occluderdetail_wetblend`.
- **A renderprog needs a `.shaderbin2`, or the game hangs at load.** A stock `.shaderbin2` copied under the new name works, since it is metadata.
- **`sparebumpmap` goes to t7 in wetblend.** The depth pass reads the coat normal from `sparebumpmap` at t7/s7.
- **In-place recompression must not leave padding after the stream.** The first rebuild padded the deflate stream with 4 zero bytes, and the game's background loader stalled on it. Write the stream at its natural length, update the directory's compressed size, and never pad.
- **Never write while the game is running.** Every write path in `coat_route.py` checks `EvilWithin.exe` first and stops if it is running.
- **Boots share a submesh with the belt and buttons.** `pl0020_route.py` splits it so the chapter 1 boots get their own material (`docs\pl0020_route.md`).
- **Crash logs.** Process Monitor (`Logfile.CSV`) shows the file reads, not the crash. A trace can show the coat loaded and the crash happening later, so check the loose files by hash first.

## Open

- The sheet size guard is a rule of thumb. The dark-coat question from earlier (the charcoal sheet at 37/255) is no longer an issue for the wet sheet, since the owner confirmed the look in game.
