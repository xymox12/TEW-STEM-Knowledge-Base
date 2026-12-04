# extras

Scripts the docs refer to that are **not** part of the map/texture pipeline. They are kept here so every script mentioned in
`docs/` is in the repo. They are standalone: run them from this folder.

| Script | What it is | Doc |
|---|---|---|
| `tango_havok.py` | reads Havok packfile sections of a `world` resource | `docs/resource_format.md` |
| `tango_collision_svg.py` | top-down SVG of extracted collision (walls) | `docs/resource_format.md` |
| `tango_collision_live.py` | reads live `hkpBvCompressedMeshShape` collision from the running game (Windows, needs the game's PID) | `docs/resource_format.md` |
| `ew_layer_log.py` | live entity/layer logger (Windows, ctypes) | `docs/map_manifest_findings.md`, `docs/map_obj_export.md` |
| `disasm.py` | offline capstone helper (VA → file offset, section aware) used during the decoder reverse engineering | `docs/pages_re_names.md` |
| `hook/inject.py`, `hook/tew_capture.c` | DLL injector plus the capture DLL source (build the DLL yourself; binaries are not committed) | `hook/README.md`, `docs/pages_decoder_ghidra_plan.md` |

The live tools attach to a running `EvilWithin.exe`. The collision overlay work is parked; read `hook/README.md` first.
