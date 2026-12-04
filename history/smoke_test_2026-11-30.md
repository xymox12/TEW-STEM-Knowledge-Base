# Release smoke test, 2026-11-30

Fresh exports of all 14 chapter packages and six characters from the stock install `TheEvilWithin_old` (exe sha256 prefix `6310988039db`), on the merged release branches: `tew_map_export` `main` @ `37e96a9`, `tew_character_export` `main` @ `05b1943`; Python 3.13.17 on Windows. Scripts: `Command_console\smoke_test\run_smoke.ps1` and `smoke_compare.py`; output `Command_console\dump\smoke_2026-11-30\` (`SUMMARY.md`, `run_info.txt`, `logs\`). Not part of the release; results recorded here. [data]

## Maps: PASS

`export_chapter.py --all --textures half`: 14 done, 0 failed, 3,063 s. Every package `status: ok` and validator OK (max placement error 0.0). All compared scene counts (records, placements, nodes, meshes, primitives, materials, images, vertices, triangles, vegetation, lights, emissive and placeholder materials) equal the 2026-11-18 exports in `dump\chapters`. Totals: 145,400 records, 78,729 placements used, 10,980 vegetation instances, 5,798 lights, 326 emissive materials.

## Characters: PASS

`export_character.py --character <id> --no-render` (defaults: half textures, rigged) for `pl0000`, `pl1000`, `em1100`, `em8400`, `am0100`, `np00xx`: exit code 0, `status: ok`, `[validate] 1 glb(s) OK` for each. Both glbs of each id equal the existing exports in `dump\characters` in nodes, meshes, primitives, materials, images, textures, skins, joints, vertices and triangles (`pl0000`: 2/2/21/12/27, rigged 222 nodes, 2 skins).

The first summary flagged six rows on the manifests' `counts` (`png`, `decoded`, `images`). Those are per-step bookkeeping, not output: `png` counts PNG files in the work folder, `decoded` counts VT pages decoded in this run (0 on a cache hit, as in the 16-17 November manifests), and `images` is the image count of the last glb a step wrote. The comparison was changed to compare the glbs only; the first summary is kept as `SUMMARY_first_run.md`.
