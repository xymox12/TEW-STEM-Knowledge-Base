# Reusing shipped texture entries for the six clothes maps

Status: offline analysis only. No package was changed.

**B8 has since been tried and hung at the same batch**, so this is a
contingency for the case where the non-virtual path is fixed (or another
material is moved off the VT). It does not make `usevirtualmapping 0` load.

2026-11-19: B8b (BC1 `hand_p_ng` diffuse) is implemented; see `docs/b8b.md` for
the current plan.  The real `clothes/loose` diffuse deflates to **1,722,989 B**;
the 1,390,658 B figure in section 4 is the **tinted test** set.  Use the
insert-at-position numbers in `b8b.md`.

The question: if B8 loads, can the six modded maps go into the packages by
**replacing the payload of an existing entry** (insert at the entry's offset
and repoint), instead of adding six new names to the name table?

## 1. What was counted

| source | contents |
|---|---|
| `dump/texture_import/index/decl_texture_keys.json` | `by_ref`: 16,207 distinct texture refs and the decl keys that name them |
| `dump/characters/_inventory/pkgscan.cache.json` | 4,555 parsed material decls, with every material's `params` |
| `dump/texture_import/index/bimages.json` | 27,018 bimage entries in all 29 packages |
| `dump/texture_import/index/names.json.gz` | 125,261 package names |

A ref is "used N times" when the decl index counts N uses across all decls.
The material scan is the narrower check: it only counts the 4,555 material
decls, which is the set that matters for a material texture.

## 2. The textures this material already names

| decl key | ref | uses (all decls) | material users | package copies |
|---|---|---|---|---|
| `spare1map` | `pl00_clothes_m` | **1** | only `pl00_clothes_c_ng` | 21 (256x256, BC1, 7 mips) |
| `spare2map` | `pl00_clothes_detail_dt_ng` | **1** | only `pl00_clothes_c_ng` | 21 (2048x2048, BC1, 10 mips) |
| `ssssscattermask` | `pl0000_clothes_sss_mask_ng` | 3 | `pl00_clothes_c_ng`, `pl0020_clothes_c_ng` | 21 (2048x2048, BC1, 10 mips) |
| `materialmap` | `pl0000_clothes_i_ng` | 3 | `pl00_clothes_c_ng`, `pl0020_clothes_c_ng` | 21 (1024x1024, BC3, 1 mip) |
| `sparebumpmap` | `textures/detail/objdetail_n` | 75 | many | 21 (512x512, BC3, 8 mips) |

So only **two** shipped textures are used only by `pl00_clothes_c_ng`:

* `pl00_clothes_m`
* `pl00_clothes_detail_dt_ng`

The other two clothes textures are shared with `pl0020_clothes_c_ng` (a second
character's clothes material), so repurposing them would change that character
too. `objdetail_n` is a shared detail normal and is not a candidate.

The six unshipped names have **0** bimage entries in any package, but the decl
index counts 1-3 uses each because the normal and damage decls name them:

| name | uses | entries |
|---|---|---|
| `pl0000_Clothes_C_NG` | 3 | 0 |
| `pl0000_Clothes_N_NG` | 2 | 0 |
| `pl0000_Clothes_S_NG` | 2 | 0 |
| `pl0000_Clothes_P_ng` | 3 | 0 |
| `pl00_Clothes_N2` | 1 | 0 |
| `pl00_Clothes_N3` | 1 | 0 |

## 3. Entries used by nothing

There are **10,980** bimage refs with zero decl references. That number is
misleading: most are particle, UI/SWF, env or generated textures that can be
named from code or scripts rather than decls. The safe group is the 8
`models/` refs, because a model texture has to be named by a material decl:

| ref | copies | packages |
|---|---|---|
| `models/envobjects/kakiuchi/kk_bark_00_n` | 4 | claws_of_the_horde, dlc1_chapter2, dlc2_chapter3, **inner_recesses** |
| `models/envobjects/kakiuchi/kk_leaf_00_n` | 4 | claws_of_the_horde, dlc1_chapter2, dlc2_chapter3, **inner_recesses** |
| `models/envobjects/kakiuchi/kk_ns_foliage_a_n` | 1 | dlc1_chapter2 |
| `models/envobjects/kakiuchi/kk_ns_foliage_b_n` | 1 | dlc1_chapter2 |
| `models/envobjects/kakiuchi/kk_ns_foliage_d_n` | 1 | dlc1_chapter2 |
| `models/envobjects/plant/bush/ns_bush00_n` | 3 | an_emergency_call, casualties, dlc2_chapter4 |
| `models/envobjects/plant/tree/ns_tree00_n` | 2 | casualties, dlc2_chapter4 |
| `models/envobjects/stage/st40/ye_innards_ground_00_plx_ng` | 2 | an_evil_within, dlc2_chapter3 |

Only `kk_bark_00_n` and `kk_leaf_00_n` are present in `inner_recesses`, the
chapter-5 package. For an all-chapter solution, each chapter would need its own
candidate set (or the entry would have to be added to the packages that lack
it).

There are also 86 zero-ref entries present in all 21 packages, but 70 are
`textures/particlestng/*`, 5 are `textures/uitng/*`, plus `generated/*`,
`env/*`, `textures/noise/*`, `textures/lens_dirt/*` and `textures/clut/*`.
Those can be referenced from VFX, UI or engine code without appearing in a
decl, so they are not provably unused. They are a last resort, not a safe
target.

## 4. What a replace-in-place plan can cover

The six modded files are not six independent images: `pl00_Clothes_N2` and
`pl00_Clothes_N3` are the same flat-normal fallback (identical SHA-256,
4,213 B deflated each). If both map slots point at one entry, the plan needs
**five** distinct payloads:

1. diffuse (BC1, 2,796,446 B, 1,390,658 B deflated)
2. normal (1,913,561 B deflated)
3. specular (1,079,343 B deflated)
4. power (1,679,946 B deflated)
5. flat normal (4,213 B deflated)

With the two unique clothes entries plus the two unused chapter-5 model
entries, there are **four** provably safe targets. The fifth has to come from
one of:

* a shared clothes texture (`pl0000_clothes_sss_mask_ng` or
  `pl0000_clothes_i_ng`), which changes `pl0020_clothes_c_ng` and/or the damage
  variant; or
* an unused particle/UI/env entry, which is not provably safe; or
* a new entry (name table + directory rebuild), which is the clean but larger
  change.

If the goal is only a diagnostic or a rough look, the two N2/N3 slots can alias
the normal entry, and the two unique clothes entries plus the two unused model
entries cover diffuse/normal/spec/power. A faithful flat-normal pair needs the
fifth target.

## 5. Is append + repoint mechanically possible?

Yes, but **not by appending at EOF**. The directory is the last block:
`dir_off + dir_size == file_size` for all 29 packages (checked from
`packages.json`), and the entry table is sorted by file offset. Moving a middle
entry's payload to the end would make the table non-monotonic; the game's
`BeginBackgroundLoads` has an explicit
`idBackgroundLoader::BeginBackgroundLoads: FileTable is out of order` fatal for
exactly that case.

The workable form is **insert-at-position**:

* write the new deflated payload at the entry's current offset;
* shift every later byte by `delta = new_comp - old_comp`;
* add `delta` to every entry offset after the changed entry;
* update the changed entry's `comp_size` and `uncomp_size`;
* move the directory to the new end and update the header's `dir_off`.

This keeps the offset order monotonic. It was proved on a throwaway copy of
`modelviewer_dlc2.tangoresource`: `pl00_clothes_m` was replaced with the
deflated modded diffuse (1,390,658 B), the file grew by 1,388,881 B, the
directory moved, every offset stayed ordered, and both the replaced entry and
an unrelated entry read back byte-for-byte.

There is no whole-file checksum or trailer; the reader uses only the counts,
entry table and string pool. The B2 test already proved that a changed payload
is accepted (the patched decl was parsed), but a moved directory has not been
tested in the game yet.

The cost is `delta` per replacement, not the full payload. For the five
distinct maps the new compressed sizes are 1,390,658 / 1,913,561 / 1,079,343 /
1,679,946 / 4,213 B; the total growth is roughly **5-6 MB per patched package**
depending on the old slots. Patching all 21 packages adds roughly **110-125 MB**
in total; patching only chapter 5 adds about 5-6 MB.

If an entry's old slot is already at least as large as the new compressed
payload, the simpler in-place overwrite works and the file does not grow. The
two unique clothes entries are too small for the 2.8 MB bimages, so they need
the insert.

## 6. Recommendation

1. Run B8 first. It answers the load question without any asset work.
2. If B8 loads, the cleanest replacement plan is:
   * use `pl00_clothes_m` and `pl00_clothes_detail_dt_ng` for two slots;
   * use `kk_bark_00_n` and `kk_leaf_00_n` for two more in chapter 5;
   * for the remaining payload, either accept a shared clothes texture or add
     one new entry.
3. If a general all-chapter solution without shared side effects is required,
   add five new entries (name table + directory rebuild) rather than
   repurposing particle/UI entries whose use cannot be proven from the decls.
4. B7 (replace the `common_vmtr.pages` content) remains the option that needs
   no package-entry surgery and keeps the material virtual.
