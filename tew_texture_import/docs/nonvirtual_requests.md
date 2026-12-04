# What `pl00_clothes_c_ng` asks for in non-virtual mode

Status: offline analysis. B8 (the six map names redirected to shipped textures)
also hung, so the following is the **request set**, not the proven cause.

## 1. Image requests

The decl's image parms are in `generated/decls/material/characters/pl/pl0000/
model/texture/pl00_clothes_c_ng.decl`; the package/batch columns come from
`index/names.json.gz` and `index/bimages.json`.

| request | non-virtual | virtual | package entry in `inner_recesses` | in the 2931 batch |
|---|---|---|---|---|
| `diffusemap` `pl0000_Clothes_C_NG` | **loaded as an idImage** | not loaded; VT | no (0 copies anywhere) | no (no package entry) |
| `bumpmap` `pl0000_Clothes_N_NG` | **loaded** | not loaded | no | no |
| `specularmap` `pl0000_Clothes_S_NG` | **loaded** | not loaded | no | no |
| `powermap` `pl0000_Clothes_P_ng` | **loaded** | not loaded | no | no |
| `diffusemap2` `pl00_Clothes_N2` | **loaded** | not loaded | no | no |
| `bumpmap2` `pl00_Clothes_N3` | **loaded** | not loaded | no | no |
| `sparebumpmap` `textures/detail/objdetail_n` | loaded | loaded | yes (22 copies) | expected yes |
| `ssssscattermask` `pl0000_clothes_sss_mask_ng` | loaded | loaded | yes (21 copies) | expected yes |
| `spare1map` `pl00_clothes_m` | loaded | loaded | yes (21 copies) | expected yes |
| `spare2map` `pl00_clothes_detail_dt_ng` | loaded | loaded | yes (21 copies) | expected yes |
| `materialmap` `pl0000_clothes_i_ng` | loaded | loaded | yes (21 copies) | expected yes |

The six plain maps are the **only new file-backed requests**. They have no
package entry in `Inner_Recesses` or in any other package; the loose `.bimage`
files are their only copies. The five existing maps are package entries and are
part of the player's texture set (the batch's exact membership is what the live
diagnostic will show).

## 2. Virtual-only bindings

When the material is virtual, the decl also names engine-generated images:

| key | image | kind |
|---|---|---|
| `pagetablemap` | `_vmtrpagetable` | engine VT page table |
| `vmtrpagetablemap` | `_vmtrpagetable` | same |
| `physicalmappingsmap` | `_physicalvmtrmappings0` | engine VT mapping table |
| `physicalpagesmap0/1/2` | `_physicalvmtrpages0/1/2` | engine VT physical pages |
| `physicalvmtrpagesmap0/1/2` | `_physicalvmtrpages0/1/2` | same |

These are not package files and cannot be in the 2931-file batch. The material
bind at `SpecificationComplete` (`FUN_1401d14e0`) is keyed by the material name
and page-file string, not by `useVirtualMapping`; in a successful non-virtual
load it may still create/bind the VT images, but the non-VT shader permutation
does not sample them. The six plain maps are what the non-VT permutation uses.

## 3. Render-program permutation

The decl's base program is the same in both modes:

```text
lppalbedoprogram    lppalbedocharacterwithspec
```

The difference is the `useVirtualMapping` render parameter (`material+0x1df`,
registered by `FUN_1401beaf0`). It is part of the material's render-program
key, so the shader permutation changes from the VT variant (`useVirtualMapping
1`) to the plain variant (`0`). The exact generated permutation name is not
printed in the decl or the log; the base program name stays
`lppalbedocharacterwithspec`.

## 4. What B8 proved

B8 kept `usevirtualmapping 0` but pointed all six maps at shipped textures. It
still hung at the same `BeginBackgroundLoads() package[Inner_Recesses],
numFiles[2931]`. Therefore:

* the hang is **not** caused by the six names being unshipped;
* it is **not** caused by a missing package entry;
* `usevirtualmapping 0` is the common factor (B1, B2, B8).

The remaining suspects are the non-virtual image-resource allocation inside the
decl load and the non-VT material/shader finish path. `scripts/diag_batch.py`
is the live read-only check for which one is waiting.

## 5. Resolution and the rendering answer (2026-11-20)

The hang was the package stream flush, not the material: the shipped streams end
with `Z_SYNC_FLUSH` and the background loader reuses one inflate state; our
`Z_FINISH` streams stalled at `183 -> 184`.  B8c with `Z_SYNC_FLUSH` loads in
game (ch4, ch5, ch6 autosave).

The permutation does change to the non-VT key (s.3), but the sampled texture does
not.  The magenta probe (B8c with a solid-magenta `hand_p_ng` as the diffuse)
left the clothes unchanged in game, so the decl's `diffusemap` is not bound.
That is consistent with the bind being by material name through the `.vmtr`
record, which ignores `useVirtualMapping` (`engine/resource_loading.md` s.6).
The load screen flashed briefly on the first loads, so the load path did change.
Conclusion: this route is load-only for this material; the VT atlas (B7) is the
pixel route.
