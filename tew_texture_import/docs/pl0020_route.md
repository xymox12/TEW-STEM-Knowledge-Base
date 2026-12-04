# Coat model route (pl0020): chapter 1 boots, belt and buttons, and the coat in other chapters

Status 2026-12-04: installed in chapter 1 (`an_emergency_call`), boots and coat, and checked in
game: lighting is correct. The other packages are still stock.

The self-lit brogues seen on 2026-12-03 were not from this route. They were the `pl0000` boots,
whose matte program `lppalbedocharacterwithspec_sebkit` had been left as a test build that never
let the light buffer fall below 0.6. Restoring the build without that floor fixed it. Before
blaming a route, disassemble the live programs and swap in stock art as a control.

## Clothes (waistcoat, shirt, tie, trousers)

These are one sheet, `pl0020_clothes_c_ng`, in a per-chapter atlas, so they go through the atlas
route rather than a loose sheet. Installed in chapter 1 and confirmed working in game on
2026-12-04, together with the coat and the boots.

```
. .\env.ps1
.\.venv\Scripts\python.exe scripts\install_mod.py install --profile profiles\ch1_longcoat_clothes.example.json --game-root <game>
.\.venv\Scripts\python.exe scripts\install_mod.py uninstall
```

Run these with the game closed. `install_mod.py self-test` with this profile installs correctly on
its sandbox and then stops with `KeyError: 'common'`, because it expects the shared atlas.

## How the boots part works

In `pl0020_ng.bmd6model` one submesh, `m_boots1`, holds six draws: the two boots (vertices
0..395), the two lace strips (396..695), the vest buttons (696..945) and the belt (946..1149).
All use one atlas sheet, `pl0000_tools_c_ng`.

All seven names (the submesh record and the six draws) are changed to `pl0020_tools_k_ng`. The new
name has the same length, so the file keeps its size and no geometry changes. Boots, belt and
buttons stay on one sheet.

`pl0020_tools_k_ng` is a loose copy of the stock tools decl with three differences: the program is
`lppalbedocharacterwithspec_sebtools`, `translucencymask` names the loose sheet, and
`virtualmapping` is the rect of the tools record in `common_vmtr` (23040,26880). The program is the
stock `lppalbedocharacterwithspec` with only the colour read from the sheet instead of the atlas.
The shine mask, normals, material map and lighting stay stock. Its renderprog decl, binding table
and vertex program are stock copies under the new name.

The program source is a port of the game's own shader, so it is kept outside the repo, in
`local\pl0020\sebtools_port` (git-ignored; see the README there). The route compiles it
with the game's compiler on build and apply.

Only the colour can be changed this way. Normals and shine still come from the stock atlas. To
publish through B7 (atlas colour re-encode) the same sheet is the source, but writing the stock
tools slot changes every model that reads it.

## Why the earlier patches broke the belt and buttons

Static analysis of the exe by the owner's agent (2026-12-03; not re-checked here):
- the submesh record material selects the programs and all texture and parameter bindings
  (`FUN_1401a1fa0`);
- a draw's material only remaps the UVs of its vertex range into that material's `.vmtr` rect, and
  only when it differs from the record material and has a rect (`FUN_14019ba40`, `FUN_1402aabb0`,
  `FUN_1402aaa50`): `uv = frac(uv) * (w,h) + (x,y)`;
- a loose name with no `.vmtr` record keeps the decl's own `virtualmapping` (`FUN_1401d18c0`).

Rule: every draw must carry the same name as its submesh record.

## Files (all loose)

Under `base\generated`:
- `decls\material\characters\pl\pl0020\model\texture\pl0020_tools_k_ng.decl`
- `textures\characters\pl\pl0020\model\texture\pl0020_tools_k.bimage` (the sheet)
- `lppalbedocharacterwithspec_sebtools`: `.decl` in `decls\renderprog`, `.shaderbin2` in
  `renderprogs\shader_retail\pc_d3d`, `.pd3d` and `.vd3d` in `shader_retail\hlsl_pc`

Starting sheet: `local\pl0020\sheet\pl0020_tools_start.png` (stock tools
art, with the current brown brogues on the boot and lace UVs). The coat model's m_boots1 shows only
parts of that sheet; `start_sheet_preview.png` beside it outlines boots in green and belt and
buttons in cyan.

## Commands (game closed for apply, remove and sheet)

```
.\stem longcoat status
.\stem longcoat build --packages all
.\stem longcoat apply  --feature boots [--packages ch1|all] [--sheet <png>]
.\stem longcoat apply  --feature coat  --packages all      (after .\stem coat install)
.\stem longcoat remove --feature boots|coat --packages all
.\stem longcoat sheet  --png <png>
```

Boots and coat are composed from the stock model entry, so either can be added or removed without
disturbing the other, or the chapter 5 boots patch in the same package. Stock package copies:
`TEW_WORK\package_backup`. Replaced entries: `local\pl0020\backup`.

`.\stem coat install` and `uninstall` now write the model through this route. Before this change,
`coat install` could reuse an old package copy and drop other patches in that package.

The coat's atlas record is in `common_vmtr` (28800,17280), shared by every chapter, so the one loose
coat decl serves all of them.
