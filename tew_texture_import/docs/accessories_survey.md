# Sebastian's accessory sheets: survey (checkpoint 1, 2026-11-22)

Status: **survey only. Nothing was built or installed.** Read-only over the
packages, the `.vmtr` files and the atlases.

Regenerate with:

```text
.venv\Scripts\python scripts\survey_accessories.py
```

Outputs (git-ignored, under the work folder):

```text
survey/accessories/accessories.md          full generated report
survey/accessories/accessories.json        tables, sharing, page overlap
survey/accessories/island_<material>.png   flat category map + legend
survey/accessories/overlay_<material>.png  category map over the diffuse
survey/accessories/sharing_<material>.png  Sebastian vs other characters
survey/accessories/masks/<material>_<cat>.png
survey/accessories/decoded/<material>.png  rect diffuse used for the overlay
```

## 1. What the accessory submeshes are

`pl0000_ng` has 31 submeshes / 14 materials. The accessory ones are:

| accessory | submesh | material | storage | rect | atlas | shared with |
|---|---|---|---|---|---|---|
| boots (shoe, sole, laces) | `m_boots2__bt` | `pl0000_tools_c_ng` | VT | `23040,26880 1920x1920` | `common` | pl0004/pl0005 (97 % of the boot islands), pl0006/pl0009/pl0017/pl0018/pl0020/pl0220/pl0301 (90-100 %) |
| belt (band, tongue, keepers) | `m_holster__lt` | `pl0000_tools_c_ng` | VT | same | `common` | pl0006/pl0009/pl0017/pl0018/pl0220/pl0301 (100 %), pl0020 (33 %) |
| holster body | `m_holster__lt` | `pl0000_tools_c_ng` | VT | same | `common` | pl0006/pl0009/pl0017/pl0018/pl0220/pl0301 (100 %) |
| shoulder/back straps, keepers | `m_holster__lt` | `pl0000_tools_c_ng` | VT | same | `common` | pl0009/pl0017/pl0018/pl0220/pl0301 (100 %) |
| pouches, flaps, cartridge loops | `m_holster__lt` | `pl0000_tools_c_ng` | VT | same | `common` | pl0006/pl0009/pl0017/pl0018/pl0220/pl0301 (85-100 %), pl0020 (10 %) |
| vest buttons | `m_botton__nv` | `pl0000_tools_c_ng` | VT | same | `common` | pl0017/pl0018/pl0220/pl0301 (100 %), pl0020 (100 %) |
| belt buckle (clean and damaged) | `m_vest_metal__nvm`, `m_vest_metal_damage__dvm` | `pl0000_tools_metal_c_ng` | VT | 23 per-chapter rects | 23 atlases | pl0006/pl0009/pl0017/pl0018/pl0220/pl0301 (100 %) |
| holster ring (waist, not a finger ring) | `m_ring__rm` | `pl0000_tools_metal_c_ng` | VT | 23 per-chapter rects | 23 atlases | pl0003 (100 %), pl0006/pl0009/pl0017/pl0018/pl0220/pl0301 |
| buckles, clasps, badge, fittings | `m_metal__mt`, `m_metal5` | `pl0000_tools_metal_c_ng` | VT | 23 per-chapter rects | 23 atlases | pl0006 (85 %), pl0009/pl0017/pl0018/pl0220/pl0301 (100 %), pl0020 (23 %), em1300 and np00xx_01xx (18 %) |
| damage-kit belt (cut-in-half kit only) | `m_vest_damage_belt__dv` | `pl00_clothes_c_ng` | VT | `26880,26880 3840x3840` | `common` | 80.8 % of its pixels are also sampled by the clean clothes submeshes; other characters' clothes cover 100 % |

Not accessories (same mesh, for the record): clothes (`m_shirt__nn`,
`m_r_sholder`, `m_vest__nv`, `m_r_shrit_arm__na`, `m_pants_leg__np`), skin
(`m_hand_l`), head/eyes/teeth/hair/beard/eyelash, and the damage/blood shells.

`pl00_leg_rope_c_ng` is **not** Sebastian's: it belongs to pl0006
(`m_leg_rope_rp`). The 2026-11-21 inventory attributed it to pl0000 by mistake.

## 2. Per-map storage

| material | diffuse | normal | spec / power | masks / material map |
|---|---|---|---|---|
| `pl0000_tools_c_ng` | VT rect segment 0 (slot 1) | VT rect segment 0 (slot 2) | VT rect segment 0 (slot 0 R/G) | `pl0000_tools_i_ng` plain `.bimage`, 1024x1024 BC3, 1 mip |
| `pl0000_tools_metal_c_ng` | VT rect segment 0 (slot 1) | VT rect (slot 2) | VT rect (slot 0 R/G) | none plain |
| `pl00_clothes_c_ng` | VT rect segment 0 (slot 1) | VT rect (slot 2) | VT rect (slot 0 R/G) | `pl0000_clothes_i_ng` plain `.bimage`, 1024x1024 BC3, 1 mip |

Only the diffuse segment has an encoder. Normal/spec/power stay shipped
(TEX-OI-37). The plain material map is not a diffuse and is not needed for a
colour edit; it has four payload variants (base 14 packages, DLC1 2, DLC2 3,
box/viewer 2).

## 3. Rect per atlas (`pl0000_tools_metal_c_ng`)

The rect differs in every atlas; the art is pixel-identical (ch1, ch4, ch5 and
ch10 decoded with max diff 0). All rects are 960x480 and 46 pages.

| atlas | rect | size |
|---|---|---|
| `a_planted_seed_will_grow` | `0,7680` | 1.262 GB |
| `an_emergency_call` | `7680,1920` | 0.199 GB |
| `an_evil_within` | `29760,6720` | 1.861 GB |
| `casualties` | `10560,7680` | 0.930 GB |
| `Claws_of_the_Horde` | `2880,12480` | 2.108 GB |
| `dlc1_chapter1` | `21120,3840` | 1.656 GB |
| `dlc1_chapter2` | `9600,12000` | 2.818 GB |
| `dlc2_chapter3` | `25920,11040` | 2.588 GB |
| `dlc2_chapter4` | `10560,10560` | 1.921 GB |
| `dlc_box_stage_0_main` | `1920,11520` | 3.227 GB |
| `Inner_Recesses` | `15360,10080` | 2.629 GB |
| `Losing_Grip_on_Ourselves` | `17280,7200` | 2.736 GB |
| `modelviewer` | `0,19200` | 1.026 GB |
| `modelviewer_dlc1` | `4800,4800` | 0.380 GB |
| `modelviewer_dlc2` | `4800,5760` | 0.401 GB |
| `Remnants` | `10560,11520` | 2.273 GB |
| `Reunion` | `8640,12480` | 1.284 GB |
| `the_craftsmans_tools` | `28800,4800` | 1.732 GB |
| `the_cruelest_intentions` | `17280,8640` | 2.330 GB |
| `The_Keeper` | `17280,8160` | 1.883 GB |
| `The_Ride` | `12480,11040` | 0.799 GB |
| `title_dlc3` | `1920,2880` | 0.401 GB |
| `Ulterior_Motives` | `20160,5280` | 1.236 GB |

`pl0000_tools_c_ng` and `pl00_clothes_c_ng` are only in `common`; their rects
are the same in every chapter. `pl00_clothes_c_ng` also carries
`pl00_clothes_damage_c_ng` (`23040,19200 3840x3840`), whose segment 0 is the
same picture.

## 4. Island maps

`island_pl0000_tools_c_ng.png` (1920x1920): boots red, belt green, holster
blue, straps yellow, pouches orange, vest buttons purple.

`island_pl0000_tools_metal_c_ng.png` (960x480): fittings grey, belt buckle
magenta, holster ring orange.

`island_pl00_clothes_c_ng.png` (3840x3840): damage-kit belt green, all other
clothes grey. The damage belt is the only accessory island on that sheet.

The `overlay_*.png` files show the same categories over the decoded diffuse;
`sharing_*.png` show Sebastian-only (green), shared with another character
(orange) and other-character-only (blue).

## 5. Disk plan

| install | files | backup | estimated growth | new size |
|---|---:|---:|---:|---:|
| common: clothes + damage C + tools in one repack | 1 | 3.548 GB | 16.99 MB | 3.565 GB |
| common: tools only (if the clothes C edits are already in the same repack) | 1 | 3.548 GB | 2.38 MB | 3.550 GB |
| metal, all 23 atlases | 23 | 37.678 GB | 7.34 MB | 37.686 GB |
| metal, one chapter (e.g. ch5) | 1 | 2.629 GB | 0.32 MB | 2.629 GB |

The current installer writes a backup plus a temporary copy, so the peak is
about three times the touched size: ~10.7 GB for `common`, ~7.9 GB for one
2.63 GB chapter, ~124 GB for all 23. The installer should accept a chapter list
and default to `common` plus the chapter being tested. `modelviewer*` and
`title_dlc3` are not needed to see Sebastian in game.

## 6. Flags (visibility outside the edited accessory)

1. **Same record, other characters.** The `.vmtr` record is keyed by material
   name. `pl0000_tools_c_ng` and `pl0000_tools_metal_c_ng` are used unchanged by
   pl0004, pl0005, pl0006, pl0007, pl0009, pl0017 (`sebastian`), pl0018
   (`knife_event`), pl0020 (long coat), pl0220, pl0301, em1300
   (`oscar_monster`) and np00xx_01xx. A full-sheet edit changes all of them;
   an accessory mask is the only way to limit it, and even then the boots and
   most metal islands are 100 % shared with the Sebastian variants.
2. **Ghost aliases.** `pl0000_tools_ghost_c_ng` and
   `pl0000_tools_metal_ghost_c_ng` (DLC2 ch3/ch4) carry
   `virtualmaterial` to the clean records, so the DLC2 ghost Sebastian uses the
   edited sheet.
3. **Coarse-mip page sharing.** `pl0000_tools_c_ng` shares the mip-6 page
   `(3,3)` with `pl00_clothes_c_ng`, `pl0000_head_c_ng` and ~28 other records.
   `pl0000_tools_metal_c_ng` shares pages with `pl00_leg_rope_c_ng` (pl0006) at
   mips 3-6 in nearly every chapter, and with pl0020 clothes/hand/head and other
   records at deeper mips. At mips 3-6 a full-page tile would overwrite the
   neighbouring rect: the tile builder must composite the new rect over the
   original page, or the installer must skip those records (the old
   `--allow-overlap` behaviour) and accept the loss at the farthest mips.
4. **Damage belt.** It is on the clothes rect; 80.8 % of its pixels are also
   sampled by Sebastian's clean clothes submeshes and 100 % by other
   characters' clothes at that UV region. It is only visible in the
   cut-in-half death kit. Include it only if a damage-kit belt is wanted.
5. **Normal/spec/power** are not re-encoded; the accessory look changes in
   diffuse only unless a segment encoder is built (TEX-OI-37).

## 7. Next (step 2)

1. Exporter: write the rect diffuse for each sheet in the importer's layout
   (rect crop, orientation, `v=0` at the top), plus the island map and one mask
   per accessory.
2. Round trip: unedited export re-imported on a work copy, with PSNR, max error
   and seam steps.
3. Importer: `install_mod.py` with a profile, one repack per atlas, mask-aware
   tiles, manifest/status/uninstall and refusal on non-original files.
4. Test profile: boots red, belt green, holster blue, straps yellow, metal
   fittings tinted; clothes + damage C included in the common repack.
