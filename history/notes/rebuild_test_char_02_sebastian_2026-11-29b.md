# Rebuild comparison: char_02_sebastian_2026-11-29b (comparer)

Builder run: `<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29b\` (KB-only `pl0000`
end-to-end rebuild). This note compares **only this run**; the first
`char_02_sebastian_2026-11-29` results are not re-compared.

## Reference (reused)

The reference export of the first run was **reused**, not regenerated. Check before
the decision: `tew_character_export` is on branch `release-fixes`, HEAD
`29c0672b9a031901e524c270dc46f7edeb9df798` ("Fix texture-mode cache staleness and
missing-texture validation (CHR-O29/CHR-O30)"), and `git status --short` is empty
(no tracked changes). The first run's `reference\` tree was archived in
`<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29.zip`; it was extracted into
this run's `reference\` folder (glbs, `out/pl0000/...`, `work/`, `compare_content.py`,
`report.json`) and used unchanged. Reference glb bytes: 13,871,336 / 14,523,644
(Pillow 13.0, same Python 3.13.17 environment as the comparison). No tool file was
modified. Comparison script and machine-readable results:
`<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29b\comparer\compare_content.py`
and `comparer\report.json` (content comparison: glTF JSON minus buffers/accessors/
images/skins, accessor data, decoded image pixels, images matched by material slot).

## Pass criteria (reference = reused `release-fixes` @ `29c0672` export)

| Area | Result | Evidence / first difference |
|---|---|---|
| Geometry | **FAIL** | Counts right (21 / 48,093 / 55,094); POSITION and TEXCOORD_0 max diff 0.0, indices 0, mesh names equal. NORMAL max diff **1.997** — 48,071 of 48,093 normal vertices differ, e.g. mesh 0 prim 0 vertex 1 builder `[-0.711,-0.283,0.644]` vs reference `[0.811,0.582,-0.063]`. Cause: builder read the byte fields of the 32-byte MD6 vertex contiguously instead of at stride 32 (see below). |
| Node tree | **PASS** | 222 nodes; names, order and parents equal; joint matrix max diff 9.09e-7 (<= 1e-6); unrigged nodes carry the full 16-float `YUP` matrix; scene names `TEW character` / `TEW character (rigged)` correct. Reference writes identity matrices on the three mesh/root nodes where the builder omits them — tolerated (representation only). |
| Skins and weights | **FAIL** | Joint lists/order 149/67 equal, but inverse bind matrices max diff **128.008**; per-vertex joint sets differ on **47,400** of 48,093 vertices, weights by up to 61,439. All sums are 65,535 and influences <= 4; JOINTS_0/WEIGHTS_0 types correct. Slot order differs on **47,280** of 48,093 vertices. Same stride bug. |
| Accessor types | **PASS** | JOINTS_0 5121 (UNSIGNED_BYTE), WEIGHTS_0 5123 (UNSIGNED_SHORT) normalized in both. |
| Helper metadata | **PASS** | 32 `tew_role` extras, `skin_joint` true on 20, roles equal by node name (13 attach / 7 unused / 12 normalmap). |
| Materials | **FAIL** | 11 of 12 differ. Real differences: explicit `alphaMode: OPAQUE` on the 9 opaque materials (reference omits it; glTF default), and `extras.render_order` 3 on hair/beard/eyelash where the reference has 0; beard/hair/eyelash texture indices are ordered differently (cosmetic, pixels match by slot). Extension *values* now match (`anisotropyStrength`, factor-only beard `KHR_materials_specular`), as do notes and `normal_convention`. `doubleSided` true on all 12 in both. |
| Texture table | **PASS** | 27 textures = 27 images = 27 unique sources, `texCoord: 0` on all references, every builder texture index below 27 (the first run's 27/28/29 out-of-range face indices are fixed). |
| Storage | **PASS** | 18 entries, VT 9 / bimage 4 / card 3 / alias 2 / missing 0 by path and kind; 43 `textures/char` files. (Builder wrote 30 `textures/export` files against 43 in the reference; not a pass criterion.) |
| Images | **FAIL** | Per material slot RGB: **23 of 30 identical, 7 of 9 normal slots**; minimum PSNR 12.81 dB. Below 50 dB: beard base 12.81, eyelash base 32.18, eyelash rough 45.36, eyelash normal 20.93, hair base 22.21, hair rough 30.98, hair normal 20.93. Builder-side decode error; the KB's hair/lash rules were already confirmed by the 2026-11-18/29 comparers, so no KB change. |
| Validate | **FAIL** | `validate_character_glb.py --unrigged --character pl0000 --material-table ...`: 11/11 textured materials OK, but **bind deviation 0.747 > 1e-4** (consequence of the wrong JOINTS/WEIGHTS/IBM). Map `validate_glb.py`: unrigged glb OK; the rigged glb is a skinned mesh and is not accepted by that map validator (as designed). Builder's own `validate.json` (0/0, bind 0) is not authoritative. |
| Bytes | **TOLERATED** | Information only: builder 16,361,932 / 17,010,996 B vs reference 13,871,336 / 14,523,644 B (PNG/JPEG encoder and index-order differences, `character_export.md` s.9a). |

## The three `counts.json` values the builder copied from the KB

All three were written as KB expectations, not measured; measured here from the
builder's glbs against the reused reference:

| Key | Builder wrote | Measured | Judgement |
|---|---|---|---|
| `normal_slots_identical_rgb` | 30 (not even a slot count; there are 9) | **7 of 9** | FAIL — eyelash and hair normal slots differ. |
| `image_slots_identical_rgb` | 30 | **23 of 30** | FAIL — the seven slots listed above. |
| `weights_slot_order_differs` | 0 | **47,280 of 48,093** | FAIL — not a slot-order rule problem; the wrong per-vertex joint ids from the stride bug differ in raw order. The CHR-O24 rule itself remains confirmed on `pl0000` (first-run reference comparison: 0 of 48,093). |

## Builder GUESSes / BLOCKER / CONFLICTs resolved

**(a) Helper roles — stride bug, CHR-O40 closed.** The builder reported that the
vertex-count rule "makes every joint deform" and that its `attach_06` count was
166, so it fell back to the legacy name lists. The cause is the same contiguous
byte read: reading `count=4*vc` bytes from `base+28` puts vertex 1's ids at vertex
0's bytes 21..24, etc. Printing the per-joint counts from the reference MD6 files
with the exporter's own `skin_stats` (`rig_hierarchy.py` l.409-422 via
`md6mesh_parse.py` l.115-122 and `md6skin.Skin.name`) gives:

| Joint | `pl0000_ng` (body) | `pl0010_ng` (head) | Role |
|---|---:|---:|---|
| `attach_06` | 230 | 0 | deform |
| `cloth_04` | 0 | 0 | helper:unused |
| `cloth_05` | 0 | 1 | deform |
| `cloth_06` | 0 | 0 | helper:unused |
| `origin` / `trajectory` / `event_pos` | 0 | 0 | helper:attach (with the 10 other `attach_*`) |

Zero-vertex joints in the union: 32 = 13 attach-like + 7 unused + 12 `_normalmap`;
the remaining 187 are deform. The exact rule (unchanged, now measured): count over
ALL 31 body and 9 head submeshes, one per vertex per distinct nonzero raw joint id
(bytes 28..31 **at 32-byte stride**), weights ignored (a zero weight still counts),
each id named through ITS OWN mesh's permutation with id 0 skipped and unknown ids
named `?idN` (they match no joint), shared names summed. Role: `_normalmap` →
normalmap; else 0 vertices and `attach*`/`origin`/`trajectory`/`event_pos` → attach;
else 0 vertices → unused; else deform. CHR-O40's next step is done; the row is
closed. Fixed in `formats/character_rig.md` s.3/s.4.1/s.13.6,
`pipelines/character_export.md` s.17.11, guide step 6 and `char_01_reader.md`'s
pointer target; `registries/open_items.csv` row closed.

**(b) Normalmap helpers in skins — two paths.** The builder correctly flagged the
KB's "minus `*_normalmap` helpers unless a vertex references them" wording: it
read all 12 as referenced (again a consequence of the stride bug) and predicted
skins 161/79 instead of the acceptance 149/67. Code
`export_character_rigged.py` `skin_joint_names` l.428-441:
`if role and role.get(n) == "helper:normalmap": continue` (legacy path — drop
unconditionally) and `if not role and helper_role(n) == "helper:normalmap" and n
not in refs: continue` (generic path — drop only when no vertex references it).
The reference has 0 vertices on all 12 normalmaps, so both paths give 149/67 on
this data, but the rules are not the same. Fixed in `formats/character_rig.md`
s.13.6 (skins bullet, `skin_joint` predicate and the np00xx assembly note) and
guide step 9.

**(c) Posed helper angles — executed, PASS.** The builder's note that the check
"requires regenerated hinges and was not executed" is inaccurate: with the
reference `rig/hinges_stored.json` copied in as the input table, the exporter's
`check_helper_rules.py --glb <builder rigged glb> --no-render` runs directly.
On this builder's rigged glb the exact `applied` angles are `l_sup_forearm_00`
35.9999999999928, `l_sup_forearm_01` 62.9999999999874, `l_sup_upperarm_00`
44.99781542762847 (reference: 35.99999999999227 / 62.99999999998648 /
44.99781542747145). All PASS. Artifacts: `comparer/helper_angles_bld/metrics.json`
and `comparer/helper_angles_ref/metrics.json`.

**(d) `material_config.json` GUESS.** Reference top-level values: `generated_by`
`"prepare_export_textures.py"`, `source`
`"textures/char (stage 4), glTF-ready copies"`, `normal_convention` the LONG
sentence `"OpenGL tangent-space (green up); raw bimage is DirectX, green flipped
by decode_bimage --mode normal. The glb has no TANGENT: keep GLTFLoader's
normalScale.y = -1."` (not the short glTF-extras value). Per material
`source_name` = the lower-case full material path (the builder already had this);
`hair_stats` is absent on the pl0000 reference. The builder guessed
`"KB-only rebuild char_02"`, `"pl0000"` and the short convention. Added to
`pipelines/character_export.md` s.17.4.

**Other builder GUESS/BLOCKER.** The vertex-reader GUESS (8 f32 per 32-byte
vertex) was correctly fixed for the float fields but not for the byte fields;
the explicit 32-byte-stride rule is now in `formats/character_rig.md` s.3 and guide
step 6. The verification BLOCKER is the comparer's job and is closed by this note.

## Worked values added to the acceptance table

Regardless of the FAIL verdict, six reference worked values were added to
`prompts/char_02_sebastian_full.md`: the unrigged node's 16-float `YUP` matrix,
the face material's three texture slots (12/13/14), the hair and beard extension
fields, and the size/sha256 of `..._eyelash_c_ng_normal.png` (1,424,031 B,
`83f03773fe69…`) and `..._hair_c_ng_rough.png` (144,856 B, `525a5f5d6805…`).
The table also states that every texture index must be below the texture count (27).

## Tool bugs, registries, verdict

No tool bug was found: every FAIL is a builder-side coding/decoding error against
rules already in the KB. No open item was added. `registries/open_items.csv` stays
at 226 rows with CHR-O40 closed (57 closed, up from 56); README.md and STATUS.md
row-count lines updated. The history index in README.md points to this note.

**Verdict: FAIL.** Geometry, skins/weights, materials, images and validation fail;
node tree, accessor types, helpers, texture table and storage pass, bytes tolerated.
**Another cold build is needed**: the stride clarification, the two-path normalmap
skin rule, the material-config literals and the worked values were hit by this
builder and are untested until a builder uses them.
