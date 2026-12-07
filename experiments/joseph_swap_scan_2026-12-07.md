# Joseph (pl9000_ng) player-body swap — feasibility scan (2026-12-07)

Scan only: no mesh built, nothing installed. Follows the Tatiana (`pl2000_ng`)
transplant work in [character_rig.md s.13.13b](../formats/character_rig.md);
that work's detail is in `<Command_console>/dump/tatiana_swap/README.md`.

All numbers below come from the ch6 payloads in the **stock** install
(`losing_grip_on_ourselves.tangoresource`) with the scripts in
`<Command_console>/dump/joseph_swap/` (`extract.py`, `analyze.py`,
`tex_coverage.py`); raw outputs are `analysis.json` / `tex_coverage.json` there.
[data]

## Payloads

| file | comp | uncomp | sha256 (16) |
|---|---:|---:|---|
| `pl9000_ng.bmd6model` | 767,199 | 1,033,885 | `8F2367A0E403C421` |
| `pl9000.md6.decl` | 16,687 | 183,999 | `6648754481163DCD` |
| `pl9010_ng.bmd6model` (head prop) | 294,711 | 398,619 | `97C69124D2FD9826` |
| `pl9010.md6.decl` | 154 | 220 | `92C712A61825E7AC` |

The ch6 `pl9000_ng` is byte-identical to the chapter-1 copy the character
exporter extracted. [data]

## Rig

* **114 joints, 17 submeshes, 32 draws, 24,268 vertices.** 84 joint names are
  shared with Sebastian's 161; 30 are Joseph-only. [data]
* The Tatiana `EXTRA` map already covers 27 of the 30 (face -> `head`, lower
  mouth/tongue -> `jaw`). The only new mappings are `glasses -> head` (1,084
  weighted vertices), `l_strap -> spine_02` (107) and `r_strap -> spine_02`
  (107). `attach_02` (438 vertices, the baked holster) is 12.2 units from
  Sebastian's and should be remapped to `spine_02`. [data]
* 45,032 nonzero-weight slots, **0 unmapped, 0 bad ids**; rigid-vertex distance
  is 6.00 median under the 1-based id reading vs 10.49 under the old one, so
  the v2b mapping fix holds for Joseph too. [data]
* **Proportions are a uniform 96.4 % of Sebastian's**: shoulder width 5.89 vs
  6.11, upper arm 11.76 vs 12.20, forearm 13.17 vs 13.66, hand->middle_03 8.99
  vs 9.32, thigh 22.23 vs 23.05, shin 18.86 vs 19.55; head joint 80.59 vs 83.21
  (96.9 %). Every finger chain is 96.4 % (Tatiana's were 74-79 %). [data]
* Bind offsets vs Sebastian (bone-only, 74 joints): **median 2.57, p90 2.72,
  max 2.77** (Tatiana 3.86 / 4.82 / 5.06); mean delta `(+0.02, 0, +1.95)`, i.e.
  a vertical shift plus scale. Helper outliers: `attach_l_hand` 73.5 (0
  weighted vertices), `attach_02` 12.2. [data]

## Geometry, cloth, materials

* **No skirt and no cloth**: 0 `__clt` submeshes and 0 `cloth` blocks in the
  decl (Tatiana had 3 and 1). [data]
* Head skin is **`m_head`** (4,152 v; head 58 %, jaw 14 %), so the `m_face`
  rename is still required. [data]
* `m_holster_back` (5,981 v) is the **gear shell**: gloves/hands (2,780
  finger-weighted vertices), boots, holster and straps; `m_metal` 926 v. It
  cannot be dropped like a skirt and it is not a single-purpose submesh. [data]
* Glasses are `m_meganehuti` (frame 1,034 v) and `m_megane` (lens 50 v), both
  100 % on one `glasses` bone; collapsing it to `head` keeps their relative
  geometry exact (source: 37/1,034 frame vertices behind the face, min -0.10;
  lens 0/50; nearest-face median 0.26). [data]
* The mesh's `m_head` material `pl9000_head_c_ng` has a `.vmtr` record **only
  in `dlc2_chapter3`**, i.e. nowhere in the 14 main chapters. The **common**
  record `pl9010_head_c_ng` was decoded (mip 1) and is **pixel-identical** to
  the dlc2 sheet (mean abs diff 0.00). Repointing the `m_head` material string
  to `pl9010_head_c_ng` (both 51 chars, equal length) fixes face albedo in all
  chapters. [data]
* Coverage of the other body materials: clothes/tools/metaltools are in
  **common**; glasses frame and lens are 14/14; the **eye record is in 7/14**
  chapters and **arm skin in 8/14** — and the 7 chapters that lack them are
  exactly the packages that do not ship `pl9000_ng`. `pl9010_ng` ships in 6 of
  those 7. Eyelash, eye AO and hair are plain `.bimage`; the head also ships
  plain `_p`, `_s`, `_sss_mask`. [data]
* The player decl's hair cloth binds `mesh "m_hair"`; Joseph's `m_hair` has
  3,591 vertices vs Sebastian's 3,046, so the no-cloth decls remain mandatory.
  [data]

## Head prop

`pl9010.md6.decl` (220 B) is a prop decl (`init { mesh }`, `slaveJoints
{ head }`), the same architecture as the player's `pl0010`. Its mesh has **77
joints, 76 of them the same names as `pl0010`'s 79** (only `cloth_04..06`
missing, only `glasses` added). Its head submesh `m_th_lower` has the same
4,152 vertices/7,782 triangles as the body's `m_head` (positions match to
<0.23 units, permuted order), and its textures are the common head sheet +
per-chapter eye/lens. Slot: 398,619 B raw -> 294,711 B comp vs the player prop
slot's 786,637 B comp. [data]

Consequence: installing `pl9010_ng` as `pl0010_ng` (rename `m_th_lower` ->
`m_face`, rewrite the prop decl kit and drop its materialSet/cloth block) is a
plausible fix for the floating-head defect that Tatiana had no asset to solve.
Risk: the three `cloth_04..06` joints exist only on the player prop, and the
prop decl's compressed slot is only 338 B. [assumption]

## Verdict

The Tatiana problems caused by non-uniform proportions (hands, skirt, waist,
shoulder) should not occur: Joseph is a uniform 96.4 % copy of the same male
base skeleton with no skirt/cloth. The head prop remains the one open visual
defect, but Joseph ships a matching prop. New work: repoint the face albedo,
map `attach_02` to `spine_02`, and either accept partial eye/arm textures in 6
chapters or import those rects. First in-game build ≈ steps 1-6 of
`<Command_console>/dump/joseph_swap/README.md` s.8 (one session).

Open item: CHR-O48.
