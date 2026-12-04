# Material routes: comparison diagram

Copied 2026-12-04 from `tew_texture_import/docs/material_route_strategies.md`; the `docs/...` names below are in that
repo. It is a summary: the facts live in [texture_import.md](texture_import.md),
[../experiments/texture_import_tests.md](../experiments/texture_import_tests.md) and
[../registries/open_items.csv](../registries/open_items.csv).

Read-only summary of the routes in this repo, written 2026-12-04 from `README.md`,
`docs/test_register.md`, `docs/stem_inventory.md`, `docs/shader_route.md`,
`docs/coat_route.md`, `docs/pl0020_route.md`, `docs/shoes_findings.md`, `docs/b7_real.md` and `docs/package_patch.md`.
Evidence tags: [in-game] a user-run PASS or FAIL, [data] measured in a dump, [unchecked] designed but not run.

**Recommended production route: B7, the texture atlas.** It is the route that passes in game for
clothes, coat, metal, face and damage C, and it is the one `install_mod.py` and `stem ship` use.

```mermaid
flowchart TD
    Start["Edit Sebastian's material texture"] --> Q{"What are you doing?"}

    Q -->|"Production look (ship)"| B7["B7: texture atlas<br/>replace VT page payloads in the shared atlas<br/>RECOMMENDED for production"]
    Q -->|"Quick dev iteration"| Dev{"Which part?"}
    Q -->|"Hair or beard"| PKG["Package payload<br/>replace the .bimage entry in 21 packages"]
    Q -->|"Boots or other own-sheet parts"| Own["Own decl and shader<br/>stem longcoat boots: PASS in game, chapter 1<br/>stem shoes (default model): see route key"]

    Dev -->|"Clothes, tweed, chapter 5"| SH["Shader route (B-shader, TEX-T57)<br/>swap pixel shader to albedo_tweed_oss<br/>DEV ONLY"]
    Dev -->|"Chapter 1 raincoat"| COAT["Coat route<br/>loose decl + sebcoat shader<br/>dry t8, wet t13"]
    Dev -->|"Hair or beard"| LOOSE["Loose .bimage in generated/textures<br/>PROVEN in game with loose mode on"]

    B7 --> B7a["Pros: works in game for clothes, coat, metal, face<br/>Atlas stays virtual; no decl or shader change<br/>Covers every part that shares the atlas"]
    B7 --> B7b["Cons: 3.5 GB atlas repack; the clothes sheet added about 8 MB<br/>Encoder must write every page (E1 to E3 solved)<br/>Shared pages: a page edit can touch other characters"]

    SH --> SHa["Pros: fast iteration; no repack"]
    SH --> SHb["Cons: diffuse-only; spec and metal look wrong<br/>Touches common.tangoresource and ruvik decls<br/>Chapter 5 only, not for ship"]

    COAT --> COATa["Pros: coat is pl0020-only, so low sharing risk<br/>Proven in game 2026-12-03 for dry and wet<br/>Needs a new coat-only shader"]
    COAT --> COATb["Cons: loose files; coat-only program; ship still to do"]

    PKG --> PKGa["Pros: proven in game for hair<br/>Package patch is same length and reversible"]
    PKG --> PKGb["Cons: decl-only edits change no clothes pixels<br/>Cannot add new decl entries"]

    Own --> Owna["Pros: own sheet, so the shared atlas is not written<br/>Chapter 1 boots, belt and buttons confirmed in game with the coat and atlas clothes"]
    Own --> Ownb["Cons: needs a model patch in each package and a derived shader<br/>stem shoes apply not yet run on the live game"]

    DECL["Decl-only (B1 to B8f)<br/>usevirtualmapping 0 and redirected maps"] --> DECLx["Rows 1 to 8 hung: our compressed streams were wrong<br/>With Z_SYNC_FLUSH, B8c loads but changes no pixels<br/>Route closed"]

    style B7 fill:#1f7a3a,color:#ffffff,stroke:#0b4d22,stroke-width:3px
    style B7a fill:#e6f4ea,stroke:#1f7a3a
    style B7b fill:#fdf3e1,stroke:#b06b00
    style SH fill:#eef2ff,stroke:#4f5bd5
    style DECL fill:#fdecec,stroke:#b3261e
    style DECLx fill:#fdecec,stroke:#b3261e
```

## Route key

| Label in docs | Route | Writes to | Status | Use |
|---|---|---|---|---|
| **B7** | Atlas: replace VT page payloads (`patch_vt_pages.py`, `install_mod.py`) | `common` and chapter atlases | PASS in game: clothes (row 9, 15, 17), coat (TEX-OI-50, TEX-T53), metal ch5 (TEX-T55), face (TEX-T53) | **Production** |
| B1 to B8f | Package decl edits (`patch_packages.py --variant`) | 21 packages, `usevirtualmapping` and map names | Rows 1 to 8 hung because of our `Z_FINISH` streams; with `Z_SYNC_FLUSH`, B8c loads but shows no change (rows 11, 12) | Ruled out for clothes |
| Package payload | Replace an existing `.bimage` entry in 21 packages (`--replace-bimage`) | packages | PASS for hair (rows 10, 16, 21) and beard | Ship for hair and beard |
| Shader route (TEX-T57) | Point the clothes decl at `_onlyvmtrs`, replace one pixel shader | `common`, `inner_recesses`, loose `.bimage` | PASS in game 2026-11-28, chapter 5 | Dev only |
| Coat route | Loose decl, `sebcoat` shader (dry t8, wet t13) | loose `generated` files, one package name map | PASS in game 2026-12-03, chapter 1 | Dev; ship not yet built |
| Shoes (`stem shoes`) | `pl0000` boot draws renamed to `pl0000_shoes_c_ng`, loose decl, sheet and matte program | 15 packages plus loose files | The earlier hand-made patch showed brogues in game on 2026-12-03 and lit correctly on 2026-12-04 (KB TEX-T61). The tool: install and removal tested on package copies; on the live game only `remove` has run (2026-12-04), which deleted the six loose files from packages that were already stock. Not installed now | Default Sebastian model |
| Chapter 1 boots (`stem longcoat`) | `pl0020` boot, belt and button draws renamed to `pl0020_tools_k_ng`; the stock lit program with colour from a loose sheet | model entry plus loose files (`pl0020_route.md`) | PASS in game 2026-12-04, with the coat and atlas clothes. The live game was reset to stock later that day | Chapter 1; other chapters not tried |

## Notes on the trade-offs

- The atlas route is the only one that kept every clothes, coat, metal and face case working in game without
  touching the decl. Its cost is the repack and the encoder. The encoder block recorded in `docs/b7_status.md`
  (2026-11-19) was solved in stages E1 to E3, and row 15 passes in game.
- Shared records: `pl0000_tools_c_ng` (boots, belt) and the metal fittings are used by about 10 characters
  (TEX-OI-42). Any fast route that edits those records changes other characters too. Only the coat is
  pl0020-only and so is the safest fast-route candidate.
- Boots: the self-lit look of the 2026-12-03 brogues came from a test build of the matte program that never let
  the light fall below 0.6. The build without that floor lit them correctly on 2026-12-04. The chapter 1 boots on
  `stem longcoat` use a different program (`docs/pl0020_route.md`).
- Specular: the shader routes give diffuse only. Metal and cloth look wrong without the spec path
  (TEX-T57), so metal is ship-only.
