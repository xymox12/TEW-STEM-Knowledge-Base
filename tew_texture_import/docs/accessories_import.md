# Sebastian accessory export, importer and real-art profile (2026-11-22)

Status: **built and sandbox-verified, not installed.** The live atlases are still
stock (`common` `b24681fc…`, `Inner_Recesses` `54289fd4…`) and
`install_mod.py status` is `not installed`. The work outputs are under
`dump\texture_import\accessories\` and
`dump\texture_import\accessory_install\`.

This revision applies the checkpoint-2 review:

1. `pl0003` is Sebastian's own gore sheet, so it joins the mask allow-list; the
   holster ring is now in the default metal mask. `em1300` and `np00xx_01xx`
   stay excluded.
2. The neighbour outliers were diagnosed and the mask mip chain was fixed: it
   is now filtered on **atlas-aligned** blocks with a conservative
   fully-inside rule. The metal 94/97 deltas are gone.
3. Composite stays the default. No neighbour own-art delta exceeds 32, so
   `overlap_pages` is empty. The per-page mechanism exists and is listed in the
   manifest when used.
4. A real-art profile (`profiles\accessories_real.example.json`) points at the
   exported (unedited) PNGs and is built and verified below.

## 1. Mask / exclusion counts (decision 1)

Masks are Sebastian's UV islands. `pl0003` is in `SEBASTIAN_IDS` now
(`acc_mod.py`), so its 4,980 px on the metal sheet are kept. The default still
removes pixels sampled by `em1300` and `np00xx_01xx`.

| material | selected | mask | excluded |
|---|---:|---:|---:|
| `pl0000_tools_c_ng` | 2,093,987 | 2,093,987 | 0 |
| `pl0000_tools_metal_c_ng` | 250,065 | **208,075** | **41,990 (16.8 %)** |

The per-user rows overlap (the same 41,990 px are reached by `em1300` and the
`np00xx_01xx` meshes, so the union is 41,990, not their sum):

- `em1300/em1300` and `em1300/em1300_ng`: 41,990 px each;
- `np00xx_01xx/np00xx_0111`: 41,990; `np00xx_0181`: 41,990;
  `np00xx_0181_l`: 35,977; `np00xx_0181_m`: 41,258;
- `pl0003`: 4,980 px — **now included** (it was the whole holster ring).

`include_other_characters: true` still includes the excluded rows. The allowed
Sebastian variants (pl0004/5/6/7/9/17/18/20/220/301) and the DLC2 ghost aliases
share the edit and are listed in the manifest.

## 2. Export round trip

`scripts\export_accessories.py` writes the rect diffuse at mip 0 in the
importer's layout, island maps, per-accessory masks, the combined mask, the
per-chapter metal PNGs and `manifest.json`.

| sheet | rect | inside mask PSNR / max | outside mask PSNR / max |
|---|---|---|---|
| `pl0000_tools_c_ng` | 23040,26880 1920² | 54.43 dB / 10 | 58.40 dB / 9 |
| `pl0000_tools_metal_c_ng` (ch5) | 15360,10080 960x480 | 51.39 dB / 15 | 48.57 dB / 17 |
| `pl00_clothes_c_ng` (reference) | 26880,26880 3840² | 57.36 dB / 9 | 56.24 dB / 13 |

Segments 1-6 stay identical on every replaced record (3,041/3,041 common and
46/46 ch5); only segment 0 changes.

## 3. Metal sheet identity (decision 3 from checkpoint 1)

All 23 atlases were decoded at mips 0-6 (`check_accessory_sheets.py`):

- **mips 0, 1, 2: identical everywhere (max 0).**
- mips 3-6 differ (max 15 / 29 / 63 / 136); this is the shared coarsest page,
  not different sheet art. The mip-0 PNGs are identical 23/23; per-chapter
  sources are kept and the profile uses `source_dir`.

## 4. Shared-page neighbours: what the 94/97/66 were

### 4.1 The cause

The old mask mip chain was downsampled from the **rect origin**. The page
geometry addresses mip texel `i` at atlas coordinate `(rect_origin >> mip) + i`,
so when the origin is not a multiple of `2**mip` the two grids differ. The metal
rect starts at `y=10080`; at mip 6 the atlas block for our row 0 starts at
`10048`, i.e. 32 full-res texels **above** the rect, and is only half inside it.
The old chain treated the block as fully inside and selected it at mask fraction
>= 0.5. That texel is also the bottom row of `np6150_c_ng` (its rect ends at
10080), so the neighbour sampled our tint directly.

`build_masked_mips` now:

- filters every mip on **atlas-aligned** blocks (the block origin is
  `(rect >> mip) * 2**mip - rect`), padding outside the rect with mask 0;
- edits a mip texel only when its **whole** block is inside the mask
  (fraction >= 0.999 for mips 1-6; mip 0 is the exact mask).

No partially covered block can carry an edited colour into a shared texel.

### 4.2 The outliers before / after

Before the fix (`build_report` from the checkpoint-2 build):

| neighbour | atlas | mip | page | tinted max | unedited max | where the max sat |
|---|---|---|---:|---|---:|---:|---|
| `np6150_c_ng` | Inner_Recesses | 6 | (2,1) | **94** | 26 | accessory-local (7,0): our rect row 0 = the shared texel; mask edge 1.0, full-res block partly inside |
| `pl3110_eye_c2_ng` | Inner_Recesses | 6 | (2,1) | **97** | 36 | accessory-local (9,0): our rect row 0 = the shared texel; mask edge 1.4, full-res block partly inside |
| `pl4000_gom_c2_ng` | Inner_Recesses | 6 | (2,1) | 25 | 11 | accessory-local (15,4), 1 texel from our rect edge |

After the fix (this build; the tinted and unedited own-art columns are
identical, so no tint reaches the neighbour):

| neighbour | mip | page | tinted own-art max | unedited own-art max | where |
|---|---|---|---:|---:|---|
| `np6150_c_ng` | 3-6 | (16,10)/(8,5)/(4,2)/(2,1) | **11** | 11 | mip 4, own art (20,1); mip 6 shared texel now 2 |
| `pl3110_eye_c2_ng` | 3-6 | (16,10)/(8,5)/(4,2)/(2,1) | **7** | 7 | mip 3, own art (32,17); mip 6 shared texel now 2 |
| `pl4000_gom_c2_ng` | 4-6 | (8,5)/(4,2)/(2,1) | **11** | 11 | mip 6, own art (5,0) |
| `pl00_leg_rope_c_ng` | 4-6 | (8,5)/(4,2)/(2,1) | 12 | 12 | mip 6, own art (13,7) |

The full per-neighbour table (every mip, own-art and shared max) is in
`accessory_install\build\build_report.json` (`verify.neighbours`) and
`neighbour_diagnosis.json`.

### 4.3 Common tools page (6,3,3) and the clothes co-tenant

The tools/clothes shared page is compared with the clothes-tile-only page
outside the tools mask. The 66 is **not** in the clothes art:

| region on page (6,3,3) | tinted max | unedited max |
|---|---:|---:|
| clothes art (the co-tenant's own rect) | **17** (mean 0.21) | 17 (mean 0.21) |
| tools rect, outside the mask, near the tools edit | **66** (2.9 mean) | 7 |
| rest of the page | 16 | 16 |

The 66 sits at page (10,86), inside the tools rect and 1 texel from a tools
mask texel: it is JPEG XR lapping at the edge of our own tint, not a colour
leaking through the mask into the clothes art. The clothes art is 17 in both
builds (pure double-encode), well under 32. The real-art build, with natural
edges instead of flat tint, has 17 outside the mask and 7 near the edit.

### 4.4 Decision 3

Composite stays the default. After the fix the worst **own-art** deltas are:

- common: `pl1000_leather_c_ng` 29, `np10xx_0000_head_c_ng` 16,
  `pl8300_pants_c_ng` 16; all identical in the unedited build (encoder error);
- ch5: `pl2000_head_c_ng` 13, `pl00_leg_rope_c_ng` 12, `pl6150_c_ng` 11,
  `pl3110_eye_c2_ng` 7.

None exceeds 32, so **no page is switched to `allow_overlap`**;
`overlap_pages` is `[]` in both profiles. The mechanism is implemented:
`overlap_pages` is a profile list of `"atlas:mip:px:py"` (or `"mip:px:py"`); a
listed page keeps a single prebuilt tile byte-for-byte, otherwise the original
record is left untouched. `allow_overlap: true` applies the same rule to every
shared page. The chosen pages are written to the build report and the manifest.

## 5. Importer

`scripts\install_mod.py` reads a JSON profile:

```text
preflight  hash the selected atlases and write the expected original shas
build      build patched copies under the work folder (dry run)
self-test  copy -> build -> install -> status -> uninstall -> restore sha
install    write the real install (user only)
status     verify current/patched/backup shas
uninstall  restore every file byte-exactly
```

Profile fields: `chapters` (default `common` + `Inner_Recesses`),
`include_other_characters` (default false), `include_damage_belt` (default
false), `clothes_damage_c` (default true), `allow_overlap` (default false),
`overlap_pages` (default `[]`), `qp`, `backup`, and `edits` (material, source or
source_dir, optional accessories/mask).

### Backups

| file | full copy | reverse delta | chosen |
|---|---:|---:|---|
| `common_vmtr.pages` | 3,547,940,032 B | ~51 MB | **full** |
| `Inner_Recesses_vmtr.pages` | 2,628,899,840 B | **2,651,311 B (0.10 %)** | **delta** |

The self-test installed, uninstalled and restored both files byte-exactly; the
ch5 delta restore is also checked before the swap. Peak space is 15.92 GB; the
installer refuses if free space is short.

## 6. Tinted test build (updated shas)

`profiles\accessories_tint.example.json`. The alignment fix and the pl0003
allow-list changed the atlases since the checkpoint-2 report; use these shas
now:

| file | patched sha256 | size |
|---|---|---|
| `common_vmtr.pages` | `8921935409b3c6988ed2e0b18446b7b890597b0d06032f6c5f94ac8cf9c43901` | 3,563,636,352 |
| `Inner_Recesses_vmtr.pages` | `3197c7140951f7abcbd649414a2600831305fee0581220a90a0080823ef8fd06` | 2,629,177,600 |

| sheet | mask px | inside target | outside original | seams patched / target |
|---|---:|---|---|---|
| tools | 2,093,987 | 38.82 dB / 119 | 38.83 dB / 80 | h 167/168, v 172/170 |
| metal ch5 | 208,075 | 34.68 dB / 69 | 35.45 dB / 66 | h 153/150, v 136/142 |

## 7. Real-art profile

`profiles\accessories_real.example.json` points at the exported real-art PNGs:

- `accessories\export\pl0000_tools_c_ng.png`
- `accessories\export\pl0000_tools_metal_c_ng_chapters\<atlas>.png`

Edit those PNGs and rerun `build`/`install`. The table below is the **unedited**
export round trip (the pipeline validation):

| file | original → patched size | records changed | patched sha256 |
|---|---|---|---|
| `common_vmtr.pages` | 3,547,940,032 → 3,563,880,448 (+15,940,416) | 3,041 (342 tools encoded, 2,699 clothes/damage tiles) | `1eecd11b108cbaebd3b629f34c0440a47bce36b14b6be77686733b94c7bb9c53` |
| `Inner_Recesses_vmtr.pages` | 2,628,899,840 → 2,629,156,096 (+256,256) | 46 (all encoded) | `7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675` |

| sheet | mask px | inside target | outside original | seams patched / target |
|---|---:|---|---|---|
| tools | 2,093,987 | 54.43 dB / 10 | 58.40 dB / 9 | h 70/68, v 103/102 |
| metal ch5 | 208,075 | 51.39 dB / 15 | 48.57 dB / 17 | h 134/134, v 136/133 |

Neighbour own-art worst: common `pl1000_leather_c_ng` 29 (unchanged in the
unedited baseline); ch5 `pl2000_head_c_ng` 13. Clothes co-tenant art 17. No
overlap pages.

## 8. Install (user only)

If the tint test is installed, uninstall it first (it was built with different
shas):

```text
cd tew_texture_import
.venv\Scripts\python scripts\install_mod.py uninstall
.venv\Scripts\python scripts\install_mod.py status
```

The live folder must be stock (`common` `b24681fc…`, ch5 `54289fd4…`) before
preflight. Then:

```text
.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\accessories_real.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py install   --profile profiles\accessories_real.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py status
```

Expected after install:

```text
common         1eecd11b108cbaebd3b629f34c0440a47bce36b14b6be77686733b94c7bb9c53
Inner_Recesses 7b39771ee73583f6459be9b97751c1500b69a0934da245f62754ff26b9703675
```

The common edit is present in every chapter; the metal edit is installed for
ch5 only. Uninstall restores `b24681fc…` and `54289fd4…` byte-exactly.

## 9. Renders

`accessory_install\renders\` still holds the tinted before/after renders
(`compare_views.png`, `compare_feet.png`, `compare_belt.png`). They were made
from the checkpoint-2 tint sources; the geometry is unchanged by the alignment
fix. The real-art build is a round-trip validation, so it is visually stock.

## 10. Repro

```text
python scripts\export_accessories.py
python scripts\make_accessory_tint.py
python scripts\check_accessory_sheets.py
python scripts\diagnose_neighbours.py --profile profiles\accessories_tint.example.json ^
    --build ...\accessory_install\build ^
    --compare-profile profiles\accessories_real.example.json ^
    --compare-build ...\accessory_install\real_build
python scripts\install_mod.py build --profile profiles\accessories_real.example.json --out ...\real_build
python scripts\install_mod.py self-test --profile profiles\accessories_real.example.json
```

## 11. Open items

- Only the diffuse segment is encoded; normal/spec/power are still shipped
  (TEX-OI-37).
- The tinted hard edge produces 66 lapping inside the tools rect; natural art
  is 17. If a real edit has a hard edge there, add that page to `overlap_pages`.
- The damage-kit belt is implemented but out of the default profile.
- A delta for common (~51 MB) is possible; the full copy was kept for safety.

## 12. Metal follow-up (2026-11-22)

In-game leather passed; metal was not confirmed. The badge is inside the
41,990 excluded px, and the metal decl is spec-driven
(`lppalbedocharacterwithspec`, metalness 0.85, powergloss 105, envmap specular
1.25, specular tint 0.99/0.76/0.44; selected diffuse mean ~86, spec R 137/255),
so a diffuse tint is weak. See `docs/metal_check.md` for the labelled mask,
Inner_Recesses-forced renders and the magenta test. Magenta profile
`profiles/accessories_magenta.example.json`: common `89219354…`,
ch5 `f54f4827…` (2,629,045,504 B), sandbox self-test PASS. Install it for ch5
after the tint is uninstalled; `include_other_characters: true` is test-only.
