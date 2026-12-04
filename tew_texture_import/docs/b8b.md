# B8b: non-virtual clothes with a BC1 diffuse

`b8b` is `b8` with one change: the diffuse target is `hand_p_ng` (BC1, 2048^2,
10 mips) instead of the R8 materialmap.  `materialmap` stays
`pl0000_clothes_i_ng`.

Exact redirects:

```text
diffusemap      characters/pl/pl0000/model/texture/hand_p_ng
bumpmap         characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng
specularmap     characters/pl/pl0000/model/texture/pl00_clothes_m
powermap        characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng
diffusemap2     characters/pl/pl0000/model/texture/pl0000_head_p_ng
bumpmap2        characters/pl/pl0000/model/texture/pl0000_head_s_ng
materialmap     characters/pl/pl0000/model/texture/pl0000_clothes_i_ng   (unchanged)
```

`usevirtualmapping` is 0 and `virtualpagefilename` is `"none"` (from b2).

## Substitute check

The check uses the bimage header format word at 0x21 (10 = BC1, 11 = BC3,
8 = R8), not the record-size heuristic (which mislabels the R8 materialmap as
BC3).

| slot | substitute | format | size | mips | packages | note |
|---|---|---|---:|---:|---:|---|
| diffusemap | `hand_p_ng` | BC1 | 2048^2 | 10 | 21 | used as powermap |
| bumpmap | `pl0000_clothes_sss_mask_ng` | BC1 | 2048^2 | 10 | 21 | used as sssscattermask |
| specularmap | `pl00_clothes_m` | BC1 | 256^2 | 7 | 21 | used as spare1map; **low-res** |
| powermap | `pl00_clothes_detail_dt_ng` | BC1 | 2048^2 | 10 | 21 | used as spare2map |
| diffusemap2 | `pl0000_head_p_ng` | BC1 | 2048^2 | 10 | 21 | used as powermap |
| bumpmap2 | `pl0000_head_s_ng` | BC3 | 2048^2 | 10 | 20 | used as specularmap; missing only in `dlc_box_stage_0_main` |
| materialmap | `pl0000_clothes_i_ng` | R8 | 1024^2 | 1 | 21 | unchanged; the b8 failure |

All six substitutes are 2D images with a mip chain and a BC1/BC3 format, so the
loader's image format/type check passes.  Five of them already loaded in B8 in
these exact slots: the only new B8 failure was the R8 materialmap used as
diffuse.  `hand_p_ng` is the only untested target; it is the same format and
size as a diffuse map and is already in the player batch as a power map.

The substitute content is not the slot's real kind (power map as diffuse, mask
as normal, etc.).  This is deliberate: B8b is a load test, not the final look.
`pl00_clothes_m` is 256^2, so the specular will be low-res but still loads.
`head_s` is present in 20 of 21 packages (missing only in
`dlc_box_stage_0_main`); that package resolves it from another loaded package,
exactly as B8 did.

## Dry run and self-test

```powershell
python scripts/patch_packages.py install --variant b8b --dry-run `
    --game-root "<GAME_ROOT>"
python scripts/patch_packages.py self-test --variant b8b `
    --game-root "<GAME_ROOT>"
```

Dry run: 21 packages, new compressed decl 711-715 B (old 796-800 B),
uncompressed 2409 B, all fit the old payload slot.  Nothing written.

Self-test: one copy per distinct payload (six packages), each changed
706-713 bytes, all changes inside the patched ranges, every other entry
identical.  Nothing installed.

## If B8b loads: packaging the real clothes images

The real set is the `clothes/loose/generated/...` bimages: diffuse, normal,
specular, power, and the flat N2/N3 fallback (six entries, five unique
payloads; N2 and N3 are byte-identical).  Each bimage is 2,796,446 B
uncompressed, BC1 2048^2 with 10 mips.

Deflate sizes (level 9): diffuse 1.72 MB, normal 1.91 MB, specular 1.08 MB,
power 1.68 MB, N2/N3 4.2 KB each.  That is **~6.40 MB per package**
(**~134.5 MB** for all 21; 128 MiB).  The package backup is 8.1 GB, so peak
disk is ~16.3 GB (backups + rebuilt packages).  Free space is ample.

**New entries are required.**  The six original names do not exist in any of
the 21 packages (checked across all 27,018 bimage entries), so there is no
payload to replace.  Replacing the *substitute* payloads would keep the b8b
decl but would change `hand_p_ng` (hands), the SSS mask, `pl00_clothes_m`,
`pl00_clothes_detail_dt_ng`, the head power map and the head spec map for every
other material that uses them.  Do not do that.

The package entry table is sorted by payload offset and the loader has a
`BeginBackgroundLoads: FileTable is out of order` fatal, so **do not append at
EOF**.  Use **insert-at-position** (`_scratch/test_insert_repoint.py`): write
each new payload at its sorted position, shift every later byte and every later
entry offset by the size delta, then move the directory to the new EOF and
update the footer's `dir_off`.  The table must stay monotonic.

Two viable routes:

1. **New entries in all 21 packages** (what the request asks for).  Insert the
   six deflated payloads in offset order, rebuild the directory with six more
   entry records, six names and the corresponding name-hash/u16 area entries,
   then move the footer's `dir_off`/`dir_size` and update every entry's
   absolute offset.  Risks: the directory's u16 name-hash area
   (`counts[3]`/`counts[4]`) is not fully documented; if the new names are not
   inserted there, the engine's name lookup may miss them.  A full package
   writer and a copy-only self-test are required.  The existing
   `test_insert_repoint.py` proves payload replacement, not new entries.
2. **Payload replacement on safe carriers**, then point the decl at the
   carrier names.  `docs/texture_reuse.md` finds only **four** provably safe
   carriers: the two clothes-only entries `pl00_clothes_m` and
   `pl00_clothes_detail_dt_ng`, plus `models/envobjects/kakiuchi/kk_bark_00_n`
   and `kk_leaf_00_n` in `inner_recesses` (other chapters need their own
   candidates).  Five distinct payloads need a fifth carrier (a shared clothes
   texture or a new entry).  Insert-at-position is mechanically proven on a
   copy, but this keeps the carrier names, not the original six, and risks a
   carrier that is used from code/UI rather than a decl.
3. **One new patch package** (or the existing `p1`): six entries, one copy of
   the payloads (~6.4 MB total), loaded in the last package slot.  This is much
   smaller and easier to rebuild, but depends on that slot being loaded in
   every chapter/modelviewer path.  The loader searches the 8-slot package
   array from the last slot down, so `p1` should win.

A cheap intermediate test is to keep the **loose files** under
`base/generated/textures/...` and restore the original decl names (B1, no
redirects).  The loader falls back to a loose file when no package entry exists.
B1/B2 already used that layout and hung, so it is not proof, but it writes no
packages and is quick.

After packaging, revert the decl from the b8b redirects to the **original six
names** (with `usevirtualmapping 0`) so the real images are used.  Validate
with the failed-resource diagnostic: no new image failures, the 2931-file batch
reaches `EndBackgroundLoads`, and the clothes show the modded diffuse.

**Superseded 2026-11-20:** the magenta probe showed the decl maps are not
sampled even when the load succeeds; the material stays atlas-backed.  The
clothes do not show the modded decl images.  Use the atlas route (`b7_plan.md`).
