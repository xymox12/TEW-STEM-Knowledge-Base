# Rebuild comparison: char_02_sebastian_2026-11-29c (comparer)

Builder run: `<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29c\` (KB-only `pl0000`
end-to-end rebuild). This note compares **only this run**; the earlier
`char_02_sebastian_2026-11-29` and `-2026-11-29b` results are not re-compared.

## What was built and how it was measured

The builder wrote both textured glbs (`pl0000.glb`, `pl0000_rigged.glb`), 43
`textures/char` and 36 `textures/export` files, the two material JSONs, its own
`validate.json` and `counts.json`. Every criterion below was measured again
from those files — **no value was taken from the builder's `counts.json` or
`BUILD_LOG.md`**. The machine-readable results are in
`<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29c\comparer\report.json`
(script `comparer\compare_content.py`, written for this comparison), with the
per-slot PSNR/decoded-pixel evidence in its `images.slot_detail`.

## Reference (reused, not regenerated)

The reference export of the first run was **reused**. Before deciding, I
verified `tew_character_export` is on branch `release-fixes`, HEAD
`29c0672b9a031901e524c270dc46f7edeb9df798`, and `git status --porcelain` is
empty (no tracked changes). The first run's reference tree
(`<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29\reference\`) was used
unchanged: its glbs under `out\pl0000\out\`, its material table under
`out\pl0000\textures\`, and its rig inputs as inputs. No tool file was
modified and no earlier **builder** run was compared. The builder used Python
3.13.17 / numpy 2.5.5 / Pillow 13.0.0, the same environment as this comparison,
so the two worked PNG sha256 values were compared as bytes.

## Pass criteria

| Area | Result | Evidence / first difference |
|---|---|---|
| Geometry | **FAIL** | Counts right (21 / 48,093 / 55,094); POSITION, TEXCOORD_0 max diff 0.0, indices 0, mesh names equal. NORMAL max diff **0.0107616** and **48,093 of 48,093** normal vertices differ (e.g. mesh 0 prim 0 vertex 224 builder `[0.706040,-0.447159,0.549142]` vs reference `[0.702597,-0.457873,0.544710]`; same in the rigged glb). Cause: the builder decoded the packed normal as `b/127 - 1` (`src/md6_reader.py` l.68) instead of the KB's `(b-128)/127` (`formats/character_rig.md` s.3). Both are unit length, so the 1e-6 tolerance is missed by ~0.011. |
| Node tree | **PASS** | 222 nodes; names, order and parents equal; matrix max diff 0.0; unrigged nodes carry the full 16-float `YUP` matrix; scene names `TEW character` / `TEW character (rigged)`. The builder omits the identity `matrix` on `sebastian_rig` where the reference writes it — representation only (glTF default identity), tolerated as in earlier runs and now stated in the prompt. |
| Skins and weights | **PASS** | Joint lists/order 149/67 equal (first/last `origin`/`event_pos` and `origin`/`temple_r`); IBM max diff 0.0; joint-set diffs **0**, weight diffs **0** over 48,093 vertices; `weights_slot_order_differs` **0 of 48,093** (CHR-O24 confirmed again on `pl0000`); sums 65,535 and <= 4 influences on every vertex. |
| Accessor types | **PASS** | `JOINTS_0` 5121 (UNSIGNED_BYTE), `WEIGHTS_0` 5123 (UNSIGNED_SHORT) normalized in both glbs. |
| Helper metadata | **PASS** | 32 `tew_role` extras and `skin_joint` true on 20 in both; roles equal by node name (13 attach / 7 unused / 12 normalmap / 187 deform; `attach_06` deform, `cloth_04`/`cloth_06` unused). |
| Materials | **FAIL** | 7 of 12 differ. (1) Explicit `alphaMode: OPAQUE` on the 7 opaque materials where the reference **omits** the key (glTF default); the reference writes `alphaMode` only for MASK/BLEND. This is the same failure as `-2026-11-29b` and is a **KB silence**, now closed. (2) `pl00_eye_c_ng` `roughnessFactor` **1.0 vs reference 0.18** in both `material_config.json` and the glb — a builder error against the documented `CONST_ROUGH` (`character_export.md` s.17.4). Extensions, extras, the 5/12 `notes`, `normal_convention` and `doubleSided` (true on all 12) otherwise match; no `texCoord` or index problem. |
| Texture table | **PASS** | 27 textures = 27 images = 27 unique sha256 sources; `texCoord: 0` on all 30 references; every builder texture index below 27 (face 12/13/14). |
| Storage | **PASS** | 18 entries equal by path and kind: VT 9 / bimage 4 / card 3 / alias 2 / missing 0; 43 `textures/char` files. (36 `textures/export` files against 43 in the reference; information only, not a pass criterion.) |
| Images | **PASS** | Per material slot decoded RGB: **30 of 30 pixel-identical, 9 of 9 normal slots**, minimum PSNR infinite (well above 50 dB). The two worked export PNGs match byte-for-byte (eyelash normal 1,424,031 B `83f03773…`, hair rough 144,856 B `525a5f5d…`). The truncation-on-`pl0000` check left open by `-2026-11-29` is now closed. |
| Validate | **PASS** | `validate_character_glb.py --unrigged --material-table --character pl0000` on the builder's rigged glb: 0 errors, **0 warnings**, 11/11 textured materials OK, bind deviation 0.0 (float noise 3.33e-16 in the builder's own report), rigged-vs-unrigged 0. Map `validate_glb.py`: builder unrigged glb `OK` (84 accessors, 111 views); the rigged glb is rejected by design (`skinned mesh`, l.32), as for the reference. |
| Bytes | **TOLERATED** | Information only: builder 13,871,020 / 14,521,144 B vs reference 13,871,336 / 14,523,644 B (`character_export.md` s.9a, PNG encoder/generator differences). |

### The three `counts.json` values the builder left `null`

Measured from the builder's glbs against the reused reference:

| Key | Builder wrote | Measured | Judgement |
|---|---|---|---|
| `normal_slots_identical_rgb` | `null` | **9 of 9** | PASS — all nine normal slots pixel-identical in RGB; truncation on `pl0000` confirmed. |
| `image_slots_identical_rgb` | `null` | **30 of 30** | PASS — every material slot pixel-identical in RGB. |
| `weights_slot_order_differs` | `0` | **0 of 48,093** | Confirmed — raw JOINTS_0/WEIGHTS_0 slot order equals the reference on every vertex (CHR-O24). |

Per-slot PSNR is recorded in `comparer\report.json` `images.slot_detail` (all
`inf`, with builder/reference sha256 prefixes and pixel dimensions).

## The two requested checks

**(a) Real validators and the cornea warning.** Both real validators were run
on the builder's glbs (`comparer\validate_character_builder.txt`,
`comparer\validate_map_unrigged.txt`, `comparer\validate_map_rigged.txt`) and
the character validator was also run directly on the **reference** glb
(`comparer\validate_character_reference.txt`). The reference validator emits
**no warning for the reference glb**: its cornea row prints `BLEND 0` with no
`WARN`, and the run ends with 0 warnings (also the shipped reference
`logs\validate.log`). The code explains why: `validate_character_glb.py`
l.340-341 fires "transparent but no texture" only when there is no map, the
mode is not OPAQUE **and the material name does not contain `cornea`**. So the
KB's "0 warnings" is correct but **incomplete**; the builder's GUESS that a
warning had to be suppressed on `extras.role == "cornea"` was unnecessary
(the real validator exempts by name, not by role). Fixed in `character_export.md`
s.17.6 and guide step 13.

**(b) Posed helper-angle check — executed, PASS.** The builder's note that the
check "was not built" is accurate for its own outputs, but the check itself
runs directly on any rigged glb with the rig inputs copied in as inputs:
`check_helper_rules.py --glb <builder pl0000_rigged.glb> --no-render` with
`TEW_WORK` set to `comparer\helper_work\` (containing `rig\hinges_stored.json`,
`rig\hierarchy_stored.json` and `hierarchy_search\package_inventory.json` from
the reference work folder). Exact `applied` values from
`comparer\helper_angles_bld\metrics.json`: `l_sup_forearm_00`
**35.99999999999227**, `l_sup_forearm_01` **62.99999999998648** (wrist twist
90), `l_sup_upperarm_00` **44.99781542747145** (arms raised 90) — the 36 / 63 /
44.998 acceptance values, matching the reference rig exactly. The builder did
not run this check; no KB gap (the rule is already in guide step 6 and
`character_rig.md` s.6.3/s.13.9), but the exact values were added to the
char_02 prompt's worked values.

## KB gaps found and where they were filled

1. **glTF `alphaMode` / `alphaCutoff` emission (KB silent).** `material_config.json`
   always carries `alphaMode`, but both glb writers write the key only when the
   mode is not OPAQUE (`build_character_glb.py` `make_material` l.370-374,
   `export_character_rigged.py` l.407-411). Written in place in
   `pipelines/character_export.md` s.17.5 with code evidence, and mirrored in
   `pipelines/character_export_rebuild.md` step 8's final rules; a worked value
   was added to `prompts/char_02_sebastian_full.md`. Searched the guide and the
   topic file it names for other statements of the rule: s.17.4 only describes
   the config schema, step 9 does not re-state it, so no other statement needed
   correction.
2. **Validator cornea warning exemption (KB "0 warnings" incomplete).** Added
   the exact condition and the reference result to `character_export.md` s.17.6
   and a pointer to the exemption in guide step 13's acceptance line. The same
   acceptance is repeated in the char_02 prompt's Validate row, which was also
   updated.
3. **Stale "truncation unconfirmed" claims.** Superseded in place in
   `prompts/char_02_sebastian_full.md` (Known traps, both acceptance rows) now
   that 9/9 normals and 30/30 slots were measured; the prompt's tolerated
   JSON-level differences now name the identity matrix on rigged nodes.

No KB change was needed for the geometry or eye-roughness FAILs: both rules
were already present (`formats/character_rig.md` s.3 `(b-128)/127`, and
`character_export.md` s.17.4 `CONST_ROUGH` `pl00_eye_c_ng` 0.18). They are
builder-side errors against the KB.

## Tool bugs and registries

No tool bug was found: the validator's cornea exemption and the map
validator's refusal of skinned meshes are both intended behaviour. No open
item was added; `registries/open_items.csv` stays at 226 rows with 57 closed,
so the README.md and STATUS.md row-count lines were not changed.

## Verdict

**FAIL.** Node tree, skins/weights (slot order 0/48,093), accessor types,
helpers, texture table, storage, images (30/30, 9/9 normals), validation and
the posed helper angles PASS; bytes TOLERATED. Geometry (NORMAL 0.0107616) and
materials (explicit OPAQUE, eye roughness 1.0) FAIL. **A further cold build is
needed**: the `alphaMode`/`alphaCutoff` emission rule and the validator cornea
exemption were gaps this builder hit and are untested until a builder uses them.

## Fix round (2026-11-29c, same run)

The builder changed only the three rules behind the two FAILs and re-ran its own
validation (BUILD_LOG.md "Rebuild after the comparer", l.96-138):
`src/md6_reader.py` normal decode `b/127 - 1` → `(b-128)/127`; `src/glb_build.py`
omits `alphaMode: OPAQUE` from glb materials; `src/texture_build.py` sets
`pl00_eye_c_ng` `roughnessFactor` 0.18 (`CONST_ROUGH`). Its validator was aligned
to the name-based cornea exemption. No joints, parents, local matrices, skins,
weights, textures or image pixels were touched. I re-compared from the rebuilt
files; the reference export was reused unchanged, with `tew_character_export`
verified again on `release-fixes` @
`29c0672b9a031901e524c270dc46f7edeb9df798` and `git status --porcelain` empty.
Evidence: `comparer\report_fix_round.json` (script `comparer\compare_fix_round.py`,
a copy of the round-1 comparer that writes a separate report),
`comparer\stdout_fix_round.txt`, `comparer\validate_character_fix.txt`,
`comparer\validate_map_unrigged_fix2.txt`,
`comparer\validate_map_rigged_fix2.txt` and
`comparer\helper_angles_fix\metrics.json`.

| Area | Fix-round result | Evidence / first difference |
|---|---|---|
| Geometry | **PASS** | 21 / 48,093 / 55,094; POSITION, TEXCOORD_0 and indices 0; NORMAL max **0.0** on all 48,093 unrigged vertices, **5.96e-8** on all 48,093 rigged vertices (float32 write noise, below 1e-6). The 0.0107616 bias is gone. |
| Node tree | **PASS (unchanged)** | 222 nodes; names, order and parents equal; matrix max 0.0; unrigged nodes carry the full 16-float `YUP`; scene names equal. The omitted identity matrix on `sebastian_rig` is still representation only (tolerated). |
| Skins and weights | **PASS (unchanged)** | 149/67 joints in reference order; IBM max 0.0; joint-set diffs 0 and weight diffs 0 over 48,093 vertices; slot order 0/48,093; sums 65,535, <= 4 influences. |
| Accessor types | **PASS (unchanged)** | `JOINTS_0` 5121 (UNSIGNED_BYTE), `WEIGHTS_0` 5123 (UNSIGNED_SHORT) normalized, in both glbs. |
| Helper metadata | **PASS (unchanged)** | 32 `tew_role` extras, `skin_joint` true on 20, roles equal by node name (13 attach / 7 unused / 12 normalmap / 187 deform). |
| Materials | **PASS** | All 12 equal field by field (`materials.fields_diff: []`): `alphaMode` absent on the 7 OPAQUE materials, MASK/BLEND only on the other 5, `alphaCutoff` only on the 3 MASK; `pl00_eye_c_ng` `roughnessFactor` **0.18** in the glb and 0.18 in `material_config.json` (was 1.0). Extensions, extras, `normal_convention`, `doubleSided` (true on all 12) and the 5/12 `notes` otherwise match. |
| Texture table | **PASS (unchanged)** | 27 textures = 27 images = 27 unique sha256 sources; 30 refs, all `texCoord: 0`; face slots 12/13/14. |
| Storage | **PASS (unchanged)** | 18 entries by path and kind: VT 9 / bimage 4 / card 3 / alias 2 / missing 0; 43 `textures/char` files (36 `textures/export`, information only). |
| Images | **PASS (unchanged)** | Per material slot in decoded RGB: **30 of 30 pixel-identical, 9 of 9 normal slots**, minimum PSNR infinite; the two worked export PNG hashes are unchanged. |
| Validate | **PASS (unchanged)** | `validate_character_glb.py --unrigged --material-table --character pl0000`: 0 errors, no `WARN` line, 11/11 textured materials, per-skin bind max 6.66e-16 / 3.33e-16, rigged-vs-unrigged 0. Map `validate_glb.py`: unrigged glb `OK` (84 accessors, 111 views); rigged rejected by design (`skinned mesh`, l.32). |
| Bytes | **TOLERATED** | Information only: builder 13,870,876 / 14,520,996 B vs reference 13,871,336 / 14,523,644 B (`character_export.md` s.9a, PNG encoder/generator difference). |

The three `counts.json` keys the builder still leaves `null` were re-measured
independently from the rebuilt glbs: `normal_slots_identical_rgb` **9 of 9**,
`image_slots_identical_rgb` **30 of 30**, and `weights_slot_order_differs`
**0 of 48,093**.

The validator and posed-angle checks were re-executed, not inferred:
`check_helper_rules.py --glb <rebuilt pl0000_rigged.glb> --out comparer\helper_angles_fix --no-render`
with `TEW_WORK` set to `comparer\helper_work\` gives exactly
**35.99999999999227**, **62.99999999998648** and **44.99781542747145** degrees
on `l_sup_forearm_00`, `l_sup_forearm_01` and `l_sup_upperarm_00` — the 36 / 63 /
44.998 acceptance values, identical to round 1.

### KB gaps, tool bugs, verdict

No new KB gap was found. All three corrected rules were already stated: the
`(b-128)/127` normal decode renormalised in `formats/character_rig.md` s.3
(and `formats/models.md` s.1b/s.2c, `map_export_rebuild.md` step 6 and the
map_03 prompt); glb `alphaMode` / `alphaCutoff` emission in
`pipelines/character_export.md` s.17.5 and `character_export_rebuild.md` step 8;
and `CONST_ROUGH` `pl00_eye_c_ng` 0.18 in `character_export.md` s.17.4 and the
char_02 prompt's worked values. Before concluding this, I searched the KB for
other statements of those rules and found none that contradicted them; the
round-1 `alphaMode` gap is now confirmed by a builder using it. The builder's
remaining GUESS on image-collection order is an inference from the face-slot
worked value (12/13/14) plus the s.17.5 sha256-dedupe rule, both already in the
KB, and the 30/30 slot match confirms them; no new rule was added.

No tool bug: the validator's cornea exemption and the map validator's
skinned-mesh refusal are intended behaviour. `registries/open_items.csv` is
unchanged at 226 rows with 57 closed, so the open-item row-count lines in
`README.md` and `STATUS.md` were left alone (only their verdict lines were
updated).

**Verdict: the fix round PASSES.** Every pass criterion is PASS (bytes
TOLERATED), so char_02 now passes. No further cold build is needed: the round-1
KB fixes have now been used by a builder and confirmed against the reference.
