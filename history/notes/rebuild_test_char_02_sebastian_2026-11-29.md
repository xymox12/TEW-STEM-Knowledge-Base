# Rebuild comparison: char_02_sebastian_2026-11-29 (comparer)

Builder run: `<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29\` (KB-only `pl0000`
Sebastian exporter, `counts.json` with three null fields). Reference: fresh export
from the stock install `<OLD_GAME_ROOT>` using
`tew_character_export` on branch **`release-fixes` at commit `29c0672`**
(`29c0672b9a031901e524c270dc46f7edeb9df798`, "Fix texture-mode cache staleness and
missing-texture validation (CHR-O29/CHR-O30)" — **not merged to main**). Commit
recorded here for provenance; no tool file was modified.

## Reference recipe (as the prompt's Reference line)

- Environment: `TEW_GAME_ROOT=<OLD_GAME_ROOT>`,
  `TEW_WORK=<WORK_DIR>/rebuild_test\char_02_sebastian_2026-11-29\reference\work`
  (fresh folder; only the default `--textures half` mode was made, so one fresh
  work folder per texture mode satisfies CHR-O29).
- Before running, the three rig inputs were copied **as inputs** from the
  exporter's original work folder `Command_console\dump\characters\` into
  `<TEW_WORK>\rig\` (`hierarchy_stored.json` 301,466 B; `hinges_stored.json`
  4,972 B) and `<TEW_WORK>\hierarchy_search\` (`package_inventory.json`
  72,079,929 B). They were also copied into `<out>\rig\` and
  `<out>\hierarchy_search\`: `export_character.py` `run()` l.510-511 overrides
  `TEW_WORK` to `--out` for every sub-step when `--out != config.WORK`, and
  `export_character_rigged.py` l.221-222 resolves `rig/hierarchy_stored.json`
  against that overridden work folder. Without the copy in `<out>` the rigged
  step stops. (Exact locations are not in the KB; prompt line 61.)
- Command: `python <repo>\scripts\export_character.py --character pl0000 --out
  <run>\reference\out --no-render`, run from the repo root with Python 3.13.17 /
  Pillow 13.0.0 (numpy 2.5.5, unicorn 2.1.4, pefile 2024.8.26 on PATH). First
  run 213.5 s; 14/14 steps OK; `[validate] 1 glb(s) OK`. GLBs are under
  `<out>\pl0000\out\`. sizes 13,896,036 / 14,548,344 B (as in the prompt);
  bytes are information only.
- Console log: `<run>\reference\export_console.log`; comparison script and
  machine-readable results: `<run>\reference\compare_content.py` and
  `<run>\reference\report.json`. The comparison is by glTF content (JSON minus
  buffers/bufferViews/accessors/images, accessor data, decoded image pixels),
  matching images by material slot via `extras.source_material`, not by image
  name or file order.

## Pass criteria (reference = fresh `release-fixes` @ `29c0672` export)

| Area | Result | Evidence / first difference |
|---|---|---|
| Geometry | **PASS** | 21 primitives, 48,093 vertices, 55,094 triangles in both; POSITION/NORMAL/TEXCOORD_0 max diff 0.0, indices 0, mesh names equal. |
| Node tree | **FAIL** | Rigged: 222 nodes, names/order/parents equal, joint matrices max diff 0.0; reference writes explicit identity matrices on `body_mesh`, `head_mesh`, `sebastian_rig`, builder omits them (equivalent, tolerated). Scene names correct. Unrigged: builder's two mesh nodes carry a **9-float 3x3** `matrix` (`[1,0,0, 0,0,-1, 0,1,0]`) against the reference's 16-float 4x4 `[1,0,0,0, 0,0,-1,0, 0,1,0,0, 0,0,0,1]`; `validate_glb.py` asserts `len(matrix)==16` and `validate_character_glb.py --unrigged` raises on reshape. KB `character_rig.md` s.14 gives all 16 floats, so this is a builder error, not a KB gap. |
| Skins and weights | **PASS** | Joint lists/order 149/67 equal, IBM max diff 0.0; per-vertex joint sets and weights equal on all 48,093 vertices; sums 65,535, <=4 influences; **slot order equal on 48,093/48,093** (see the three keys). |
| Accessor types | **PASS** | JOINTS_0 componentType 5121 (UNSIGNED_BYTE), WEIGHTS_0 5123 (UNSIGNED_SHORT, normalized) in both. |
| Helper metadata | **PASS** | 32 `tew_role` extras and 20 `skin_joint: true` in both; every role equals by node name. |
| Materials | **FAIL** | `doubleSided` is **true on all 12 in both** (answers the prompt's open question). Differences: (1) glTF extension key `anisotropy` instead of `anisotropyStrength` on the four hair/eyelash/beard materials; (2) factor-only beard lacks `KHR_materials_specular` (reference has 0.25 + HAIR_COLOR); (3) `pl0010_face_c_ng` texture indices 27/28/29 with only 27 textures; (4) builder material `name` is the short stem (reference: full material path) and texture indices are ordered differently — cosmetic, pixels equal by slot. Items 1-3 are real FAILs. |
| Texture table | **FAIL** | 27 textures = 27 images = 27 unique sources in both; `texCoord: 0` on all references; but the three out-of-range face indices above make the builder glTF invalid. |
| Storage | **PASS** | 18 entries by path and kind in both: VT 9, bimage 4, card 3, alias 2; 43 `textures/char` PNG in both. |
| Images | **FAIL** | Per slot RGB: **25 of 30 slots pixel-identical, 7 of 9 normals**; minimum PSNR 10.20 dB. Two slots below 50 dB: `pl0010_eyelash_c_ng.normalTexture` 10.20 dB (builder `textures/export/..._eyelash_c_ng_n.png` blue mean 138.7 vs reference 249.8; source `pl00_hair_n_ng` decoded differently), `pl0010_hair_c_ng.metallicRoughnessTexture` 30.01 dB (builder `..._hair_c_ng_rough.png` G mean 166.3 vs reference 168.9; builder's intermediate `..._hair_c_ng_s.png` R mean 43.67 vs reference 11.14). Three face slots have no valid texture index. RGB of the other 25 slots is bit-identical, including the truncation-produced normals and the eye-occlusion image (different PNG/JPEG bytes, same RGB) — so the truncation and float32 hair rules are confirmed where the source PNGs match. |
| Validate | **FAIL** | Reference: `validate_character_glb.py --unrigged` completes with bind deviation 0.00e+00, map `validate_glb.py` reports OK. Builder: `validate_character_glb.py --unrigged` crashes (`ValueError: cannot reshape array of size 9 into shape (4,4)`); map `validate_glb.py` asserts on the 9-float matrix; builder's own `validate.json` (0/0, bind 6.66e-16) is not authoritative. No tool bug: the exporter validates cleanly. |
| Bytes | **TOLERATED** | Information only; builder 15,195,152 / 15,845,240 B vs reference 13,896,036 / 14,548,344 B (PNG/JPEG encoder settings, `character_export.md` s.9a). |

## The three keys the builder left null

Computed from `<run>\reference\report.json` (builder vs fresh reference):

| `counts.json` key | Value | Judgement |
|---|---|---|
| `weights_slot_order_differs` | **0** of 48,093 vertices | PASS. The CHR-O24 rule (2-joint stored order, 3/4-joint descending weight, remainder slot 0) is confirmed on `pl0000`; the passes 3-4 figure 5,991 was the old all-sorted order. CHR-O31 closed. |
| `normal_slots_identical_rgb` | **7** of 9 normal slots | FAIL against the expectation of 9. One (face) has an out-of-range index; one (eyelash) is 10.20 dB. The seven comparable normals are bit-identical in RGB, including the truncated ones. |
| `image_slots_identical_rgb` | **25** of 30 material slots | FAIL against the expectation of 30: the two slots above plus three invalid face references. |

## Builder GUESSes, BLOCKER and CONFLICTs

**(a) GUESSES** (code citations are from the checkout used for the reference):

1. **Entry-table scan start — does NOT match code.** `tew_map_export/scripts/tango_extract.py`
   `Package._find_entries` l.129 scans `for off in range(0, last_start + 1, 1)`
   from **directory byte 0**, and only afterwards parses the pool
   (`export_character.py`-imported `Package.__init__` l.77-78:
   `entry_off, entries = self._find_entries()` then
   `pool = self.dir[self.u16_end:self.entry_off]`). The builder parsed a strict
   pool first and started at its end. The two agree on all 14 main packages
   (strict pool ends at the first valid entry), so this is an equivalent
   re-derivation, not a tool or output difference. KB guide step 1 already
   states the byte-0 scan; nothing left open.
2. **Export file names — do NOT match code.** `prepare_export_textures.py`
   writes `<safe>_base.jpg` for OPAQUE (l.128), `<safe>_base.png` for cut-out /
   BLEND (l.125), `<safe>_normal.png` (l.387), `<safe>_rough.png` (l.400, l.429),
   `<safe>_spec.png` (l.400) and `<safe>_occlusion.png` (l.308, l.316). The
   builder used `_d.jpg`/`_d.png`, `_n.png`, `_r.png`, `_occ.png`. Reference
   `textures/export/material_config.json` confirms the first set. The names are
   internal (the glb embeds by whatever name the config cites) and do not change
   per-slot pixels. KB was silent → filled in `character_export.md` s.17.4 and
   guide step 7.
3. **Card decode outputs — MATCH code and reference.** `build_texture_jobs.py`
   l.167-178 appends a card to `bimage_jobs.json["bimage"]` only when
   `image_storage.kind == bimage`; `decode_character_textures.py` l.168-171 writes
   exactly one `<safe>_d.png`. Reference `bimage_jobs.json` has card rows for
   `pl0020_eye_cornea_c_ng` (image `pl00_eye_cornea_c_ng.bimage`) and
   `pl0010_eyelash_c_ng` (transmap), none for `pl0010_eye_screen_ng`
   (`image: "_video0"`, not a bimage). The builder's "cornea `_d` only, eye
   screen none" is right; the KB did not enumerate per-card outputs → filled.
4. **Hinge signs for the 44.998 check — MATCH code-derived table and KB.**
   `rig_hinges.py` `pick` l.92-113 tries all six signed local axes of the joint's
   own bind rotation; it does not hard-code a sign. The shipped
   `rig/hinges_stored.json` has `l_upperarm` local `[0,0,1]`, sign +1 and
   `r_upperarm` `[0,0,-1]`, sign −1 (deg 43.0189), matching the builder's local
   +Z / −Z guess from `character_rig.md` s.4.6 (line 145). Its 44.997815 deg
   matches the KB's 44.998. The builder's aside that the signs are "not derivable
   without the stored hinge table" is inaccurate — `rig_hinges.py` derives them
   from the glb — but no KB gap remains.

**BLOCKER:** none; the builder did not use the three stored rig inputs, and all
parents/matrices/roles came from the meshes.

**(b) CONFLICT 565 — resolved, no unstruck rule remains.** A full grep of the KB
found bit replication in five live files: `formats/bimage.md` s.11 (struck but
followed by a lingering "used bit replication" sentence), `pipelines/character_export.md`
s.17.4 (quoted the struck sentence in the present tense), `pipelines/character_export_rebuild.md`
step 7 (quoted it without marking it struck), `pipelines/map_export_rebuild.md`
step 8 and `prompts/map_05_materials_textures.md` (both described replication as
the cause of the 17-PNG difference without saying it is not a rule). All five now
state that `(r*255+15)//31`, `(g*255+31)//63`, `(b*255+15)//31` with one
`np.round` on the float palette is the **only** 565 rule, and that replication was
only the 2026-11-17 rebuild's method, struck and superseded. `history/` is verbatim
and was not edited (its three mentions are historical records).

**(c) CONFLICT slot order — all statements now agree with CHR-O24.**
`formats/character_rig.md` s.13.3, `character_export.md` s.17.13, guide step 9,
prompts char_01/02/03 and the CHR-O24 registry row already gave the same rule.
The one stale statement was `STATUS.md` line 132 ("no rule found yet"), corrected
in place; guide step 9 and the char_02 prompt were updated when this comparison
closed CHR-O31.

## Other KB gaps filled

- Export `textures/export/` file names and per-card image outputs: `character_export.md`
  s.17.4, guide step 7.
- glTF `anisotropyStrength` field name, factor-only `KHR_materials_specular`,
  16-float unrigged matrix and texture-index remap after sha256 dedupe:
  `character_export.md` s.17.5, guide step 8, char_02 prompt trap line.
- `STATUS.md` row-count line and `README.md` registry line: CHR-O31 closed
  (226 rows unchanged, closed 55 → 56). **No tool bug found, so no open item was
  added.**

## Worked values

Not added to the char_02 acceptance table: the instruction made that conditional
on a passing build, and this build FAILs five criteria. The reference values are
in `<run>\reference\out\pl0000\textures\export\material_config.json` and
`reference\report.json` for a later pass.

## Verdict

FAIL. Geometry, rigged node tree, skins/weights (including CHR-O24), accessor
types, helpers, storage and bytes are PASS/TOLERATED; unrigged node matrix,
materials, texture table, images and validation FAIL. **A further cold build is
needed**: the KB fixes above (file names, glTF extension keys, index remap,
16-float matrix) were hit by this builder and are untested until a builder uses
them.
