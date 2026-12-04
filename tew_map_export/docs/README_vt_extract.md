# vt_extract - The Evil Within virtual texture extractor

Decodes the game's `.pages` virtual textures by running the game's own page decoder
inside the Unicorn CPU emulator (EvilWithin.exe is never executed), stitches the pages of each
material and writes PNGs. Resumable, multi-process, Ctrl+C safe.

## Install (once)

Native Windows CPython 3.9+ (64-bit):

```powershell
python -m pip install unicorn pefile numpy pillow
```

(`capstone` is optional; it is only used to print a disassembly line when a decode faults.)

Put `vt_extract.py` and `tew_page_emu.py` in the same folder, e.g. `<TOOLS_DIR>\`.

## Commands (PowerShell)

```powershell
cd <TOOLS_DIR>
$G   = "<stock install>"
$EXE = "$G\EvilWithin.exe"
$VT  = "$G\virtualtextures"
$MAT = "$G\Command_console\dump\gltf_inputs\materials.json"
$OUT = "$G\Command_console\dump\textures"
```

1. Dry run (builds and caches the page index, decodes nothing; prints page count and time estimate):

```powershell
python vt_extract.py --exe $EXE --vt-dir $VT --materials $MAT --out $OUT --mip 0 --dry-run
```

The first run scans the 2.7 GB chapter `.pages` file once (disk bound, a few minutes) and caches
it in `$OUT\_index\*.index.npz`. Later runs reuse the cache (it is rebuilt automatically if the
`.pages` file size or mtime changes).

2. First real run, two known materials at full resolution (about 256 pages each, under a minute; goes to `$OUT` directly as a smoke test):

```powershell
python vt_extract.py --exe $EXE --vt-dir $VT --materials $MAT --out $OUT --only hg_plaster_colored_02,ye_floor_02 --mip 0
```

Check `$OUT\*_d.png`, `*_n.png`, `*_s.png`.

3. Everything at mip 1 (half resolution, ~4x fewer pages; fast):

```powershell
python vt_extract.py --exe $EXE --vt-dir $VT --materials $MAT --out "$OUT\mip1" --index-dir "$OUT\_index" --mip 1
```

4. Everything at mip 0 (full resolution). Output files for different mips would overwrite each other,
so use a separate output directory per mip (e.g. `$OUT\mip1` and `$OUT\mip0`) - the index cache can be shared:

```powershell
python vt_extract.py --exe $EXE --vt-dir $VT --materials $MAT --out "$OUT\mip0" --index-dir "$OUT\_index" --mip 0
```

(step 3 already uses `$OUT\mip1`, so both resolutions are kept).

Options: `--workers N` (default cpu_count-1), `--maps d,n,s`, `--limit N`, `--force` (redo existing),
`--index-dir DIR`.

## Expected time

About 25-35 ms per page per worker plus ~10 s startup per worker (emulator + CRT initialisers).
The 473 materials with a rect are about 91k pages at mip 0 and about 23k at mip 1 (upper bound; shared
rects are decoded once per material). Roughly: mip 1 = 12 min CPU time, mip 0 = 50 min CPU time, divided by
the number of workers (e.g. 8 workers: ~2 min and ~7 min plus indexing). Mip 0 of the 7680x7680 atlas
materials needs ~2-3 GB RAM per worker; lower `--workers` if memory is tight.

## Resume

Just re-run the same command. A material is skipped if its requested PNGs exist (written via temp file +
rename, so a half-written file is never mistaken for a finished one). Ctrl+C is safe: running
materials are abandoned, finished ones remain. `--force` redoes everything.

## Outputs (in `--out`)

- `<name>_d.png` RGB diffuse (YCoCg-DXT5 decoded from slot 1)
- `<name>_n.png` RGB tangent-space normal (DXT5nm, Z reconstructed)
- `<name>_s.png` 8-bit grey, TENTATIVE specular/gloss (slot 0, R channel; unconfirmed)
- `manifest.jsonl` one JSON line per processed material: atlas, rect, mip, size, pages_total/decoded/missing/failed,
  status (ok / partial / all_missing / error), seconds, `slot_channel_std` (6 slots x RGBA std over decoded pages,
  to spot materials where slots 3-5 carry data), file names, first errors
- `name_map.jsonl` material path -> safe file name (`/` becomes `__`; characters illegal on Windows become `%XX`)
- `_index/` cached page indexes

Pages absent from the file or failing to decode are filled with mid-grey (diffuse/specular) or a flat normal,
and counted in the manifest. Materials whose atlas `.pages` file is not found are skipped with a warning.
