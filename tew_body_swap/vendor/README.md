# Vendored code

Two readers are copied verbatim from the project's own repos so this folder can
be copied anywhere and run without them.

Both are MIT, copyright (c) 2026 **The TEW Knowledge authors**. The upstream
licence text is kept verbatim in [`LICENSE-MIT`](LICENSE-MIT) and covers the two
files listed below. The tool as a whole uses the same licence (the repository
`LICENSE`).

| file | origin | copied | source sha256 |
|---|---|---|---|
| `tangoresource.py` | `TEW_LookKit/tew_texture_import` (master), `scripts/patch_packages.py`: `PackageView` and `deflate` | 2026-12-07 | `6fda516e46b205a4…` |
| `md6mesh_parse.py` | `tew_map_export` (main), `scripts/md6mesh_parse.py` | 2026-12-07 | see the header of the file |

Local changes:

* `tangoresource.py`: one module constant added, `MAGIC = b"\x23\x94\xab\xcd"`,
  which lives at module level in the source file. Nothing else changed.
* `md6mesh_parse.py`: unchanged.

The writer is not vendored: `bswap/installer.py` implements the in-place patch
(deflate with `Z_SYNC_FLUSH`, entry-table update, temp swap, read-back verify)
and is maintained here.
