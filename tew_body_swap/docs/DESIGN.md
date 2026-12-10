# Body-swap tool — design

A command-line tool that replaces the player body mesh and decls in a TEW1
install from a per-character profile. It encodes the method validated on the
Joseph (`pl9000`) swap: +1 joint ids, slot-by-slot remap with the weight byte
copied unchanged, an ordered joint map, one uniform scale, an independent
checker, kit decls, and an in-place reversible install.

The folder is self-contained (no git, no submodules, no runtime dependency on
the other repos) so it can be copied into another repository as is. It carries
no game data: every payload is read from the user's own install, and `out/`,
`state/` are ignored by `.gitignore`.

## 1. Rules

* Joint ids: `slot = perm.index(j) + 1`, `name = joint_names[slot]`, IBM at the
  same slot, on the source **and** the target mesh.
* Remap all four id slots independently; weight byte 23 and the ids of
  zero-weight slots untouched (no top-2 collapse, no requantisation).
* Map order: same name -> true body counterpart -> source's stored parent chain.
  Shared names are not trusted: a *weighted* joint whose post-scale pivot is
  more than `false_friend_units` away is reported and must be overridden or
  accepted. Joints that deform no vertex are listed but not flagged.
* One uniform scale through the origin, fitted on **body bones only** (see 5);
  normals and tangents unchanged; every bbox recomputed.
* Checker shares no mapping code with the builder: own container reader, own
  weight decode, own application of the profile's map. It imports neither
  `rig.py` nor `mapping.py` nor `builder.py`.
* Player decl: only the `meshKits/Heads` strings change, then the cloth block is
  stripped; the prop decl is the stock one minus the cloth block only.
* Install: in place only, `Z_SYNC_FLUSH` deflate, backup, sha256 manifest,
  temp-file swap, byte-exact uninstall.
* Per-character fixes beyond the Joseph method (warp, weight mirror or
  transfer, per-submesh joint override, accessories from the target body,
  material override/patch, V flip) are **opt-in profile blocks** (section 9).
  With none of them set the build is the Joseph method, byte for byte: the
  Joseph regression still matches all recorded hashes. Weight edits copy an
  existing weight byte and its ids from another vertex; nothing is
  re-quantised.

## 2. Command line

`bodyswap.py <command>`; character values come from `--profile` (name in
`profiles/` or a path). `--game-root` (or `TEW_GAME_ROOT`) is required by every
command that reads the install.

| command | does | exit |
|---|---|---|
| `scan` | extracts the source (raw + material-repointed) and the target body into `out/<profile>/`; reports joints, submeshes, materials, per-chapter texture coverage, the body-bone fit, flagged joints, finger chains, cloth; writes `scan.json` and, for a minimal profile, `profile.draft.json` | 0 good/risky, 3 poor |
| `map` | proposes the joint map, overrides, keep/rename and kits; prints false friends, parent-chain resolutions and unmapped slots; `--write` merges into the profile (previous kept as `.bak`) | 4 review items |
| `build` | repoint -> weight mirror* -> per kept submesh: material override*, rename, slot remap (with per-submesh joint override* and V flip*) -> append target submeshes* -> uniform scale -> warp* -> weight transfer* -> fit appended submeshes* -> bboxes (* = only when the profile has the block, section 9); refuses a `poor` verdict unless `--accept-poor` | 0, 8 poor |
| `check` | independent check of a built mesh; re-derives the per-submesh joint override, the weight mirror and the weight transfer with its own code, and requires appended target submeshes to equal the target's apart from positions | 5 fail |
| `decl` | player `.decl.nocloth`, `.decl.nocloth.propfar`, `prop.decl.nocloth.clean` | 0 |
| `render` | bind/pose/closeup PNGs (needs Pillow) | 6 no Pillow |
| `verify` | compares the `out/<profile>/` artifacts with the profile's `regression` hashes | 0 pass, 1 differ |
| `dry-run` | patches a temp copy, reports deflated size vs slot and the patched sha; `--built [--variant]` takes the payloads from `out/<profile>/` | 7 would need insert |
| `install` | **requires explicit `--mesh` and `--decl`, or `--built`**; backup, temp swap, manifest | 0 |
| `uninstall` | restores the backup and verifies the original sha | 0 |
| `status` | per package: stock / installed / foreign / no-baseline | 0 |
| `import-legacy` | adopts an old `install_manifest.json` (baselines + backups) | 0 |
| `validate` | profile schema check | 0/1 |
| `package` | clean shareable copy (no output, state or game data) after an absolute-path/user-name scan | 0, 9 path found |

Workflow: `scan` -> `map` -> review -> `map --write` -> `build` -> `check` ->
`render` -> `decl` -> `verify` -> `dry-run --built` -> `install --built` -> play
-> `uninstall`.

## 3. Profile

JSON, `schema_version: 1`, one file per character. `profiles/joseph.json` is the
worked example of the base method; `profiles/pl3100.json` (Leslie, a `poor`
model) uses every optional block of section 9.

| section | fields |
|---|---|
| `source`, `target` | packages and entry names, plus `expect` (size/sha16 guards) |
| `chapters` | packages to patch |
| `submeshes` | `keep` (build order), `drop`, `rename`, `face`, `draws`; optional `flip_v`, `joint_override`, `add_from_target`, `add_fit` (section 9) |
| `materials` | `repoint[{from,to,why}]` (equal length); optional `override[{from,to}]` (any length), `patch[{entry,set,why}]` (section 9) |
| `joints` | `map`, `override`, `why` |
| `warp` | optional per-joint position warp (section 9) |
| `weights` | optional `mirror` or `transfer` (section 9) |
| `scale` | `mode`, `about`, `factor` (applied), `fit` (reported metrics) |
| `decl` | `newlines` (`preserve` default), `cloth`, `kits` |
| `prop` | `mesh` (`stock`), `decl` (`clean`), `far{trans}` |
| `verdict` | threshold overrides (all optional) |
| `render` | `closeup_submeshes`, `poses` |
| `regression` | expected sha256 for the build, decls and dry runs |

`build` uses `scale.factor` when present, otherwise the body-bone fit. Joseph's
profile pins `1.039524`, the value the tested mesh was scaled with; `scan`
reports the body-bone fit `1.0396482248` and the diff.

## 4. Mapping and review

1. same name in the target skeleton;
2. else an anatomical counterpart (a small generic table: `eye_l -> l_eye`,
   `eyelid_u_l -> l_eyelid`, `eyebrow_l_in -> l_eyebrow_00`, `cheek_l_out ->
   l_cheek_up|down`, generic `<part>_<side> -> <side>_<part>`), accepted only if
   the post-scale distance is within `counterpart_units`;
3. else the nearest existing ancestor in the source's own stored parent array.

The anatomical rename rules are data: `bswap/data/counterparts.json` holds the
generic patterns (`eye_(l|r) -> {1}_eye`, `(.*)_(l|r) -> {2}_{1}`, ...) and the
category tokens (attach/cloth/helper/face/head). `mapping.py` only loads and
applies them, so no character's joint names live in code.

`map` reports, in this order: false friends (shared name, weighted, offset >
`false_friend_units`, with a suggestion that prefers the same parent), parent-chain
resolutions whose target is more than `parent_review_units` away (default **4.0**,
chosen below the 4.72 that Joseph's `eye_l` measured from `head` before it was
mapped to `l_eye`), joints with no target at all, and the full parent-chain list
with weighted vertex counts. Unmapped weighted slots are counted; `build` aborts
if any remain.

## 5. Fit and verdict

Fit and verdict use **body bones only**: shared names, minus `origin`,
`trajectory`, `event_pos`, `attach*`, `cloth*`, `bn_*`, `*_normalmap`,
`sup_*`/`*_sup_*`, sleeves, and the fine face set (`eye*`, `eyelid*`, `eyebrow*`,
`nose*`, `mouth*`, `cheek*`, `tongue*`, `temple*`, `glabella`, `tan*`, `rip*`,
`jaw_tip`, `neck_center`, `neck_*_side`). The excluded joints are listed as
**flagged joints** with their offset and weighted-vertex count; they are not
part of the verdict.

Thresholds are **provisional**: calibrated on one "good" model (Joseph) and one
"poor" model (the Tatiana scan). The values below can be overridden per profile
under `verdict`, **except** the three fit-residual limits of the "poor" rule
(median > 1.5, p90 > 2.5, max > 10), which are fixed in `bswap/scan.py`
`verdict()`. Defaults:

* good: residual median <= 0.75, p90 <= 1.25, max <= 2.0; every finger chain
  >= 90 %; no cloth; every weighted slot mapped; target chapters textured.
* risky: residual after a best rigid shift median <= 1.8; fingers >= 80 %; cloth
  present but droppable; texture gaps only in untargeted chapters.
* poor: otherwise, including > 1 % unmapped weighted slots, fewer than 40 shared
  body bones, or a fit residual median > 1.5.

Calibration (data, this install, offline; body bones only):

| model | joints | shared body | fit | residual med/p90/max | after shift | min finger | verdict |
|---|---:|---:|---:|---|---:|---:|---|
| `pl9000` | 114 | 62 | 1.039648 | **0.44 / 0.46 / 0.59** | 0.42 | 96 % | **good** |
| `pl2000` (swap source) | 113 | 62 | 1.046814 | 2.52 / 3.58 / 3.76 | 2.34 | 74 % | **poor** |
| `pl2020` (same rig) | 113 | 62 | 1.046814 | identical to `pl2000` | 2.34 | 74 % | **poor** |
| `pl1000` | 127 | 64 | 1.018374 | 2.97 / 3.79 / 6.99 | 2.70 | 90 % | **poor** |
| `pl3100` | 109 | 62 | 1.048477 | 2.34 / 3.60 / 3.90 | 1.67 | 84 % | **poor** |
| `pl8300` | 150 | 62 | 1.003544 | 3.09 / 4.28 / 4.52 | 2.62 | 87 % | **poor** |

`pl3100` was listed here as risky (and p90 3.61) in the first version of this
table; `scan` has always given it poor, because its residual median 2.34 is
over the fixed 1.5 limit (`out/pl3100/scan.json`, 2026-12-09).

`pl8300`'s worst shared-name outliers are `cloth_04/05/06` at 43–55 units, but
they deform **0** vertices, so they are flagged in the scan and not raised as
false friends by `map`; his verdict is driven by the body-bone residual.

## 6. Vendoring

Own copies in `vendor/`, provenance in `vendor/README.md` (repo, path, sha256 of
the copied file, date, licence note). No runtime import from another repo.

| file | origin | used by |
|---|---|---|
| `vendor/md6mesh_parse.py` | `tew_map_export/scripts/md6mesh_parse.py` | scan/build (container reading) |
| `vendor/tangoresource.py` | `tew_texture_import/scripts/patch_packages.py` (`PackageView`, `deflate`) | package read/patch |

The writer is our own (`bswap/installer.py`). Dependencies: Python >= 3.9 and
**numpy**; `render` additionally needs **Pillow**.

## 7. Installer state

`state/<key>/manifest.json`, `key` = sha256(realpath of the game root)[:12];
`--state-dir` overrides. Per package: `state`, `original_sha256`,
`patched_sha256`, `backup`, `entries`, `profile`, `label`, `time`.

`status` classifies stock (hash == a recorded baseline), installed (hash == our
patched hash), foreign (anything else) or no-baseline. Foreign blocks install.
`status` without `--profile` uses `--package`, else the manifest's packages.

`install --force` reinstalls over our own install: it keeps the recorded
`original_sha256` and checks the backup against it. It writes into the current
entry slots, which an earlier install may have shrunk, so a payload that has
grown since needs `uninstall` then `install` (the stock slot is much larger);
`dry-run` reports this as exit 7. `materials.patch` entries are written the same
way, in place, into the current slot of their package entry.
`import-legacy --manifest <old>` copies surviving backups into our state, records
`original_sha256` as the baseline, and marks a package installed only if its live
hash equals the legacy patched hash.

## 8. Determinism

The scale factor may be **pinned** in the profile (`scale.factor`) or left out
to use the body-bone fit. `scan` always refits; when a factor is pinned it prints
the difference as information ("build uses the pinned 1.039524, the body-bone fit
is 1.039648, diff +0.012%"), and it only warns about *drift* when nothing is
pinned and the fit differs from `scale.fit.expect_factor` beyond
`expect_tolerance`. Joseph pins the rounded 1.039524 because that is what the
recorded mesh was built with.

Per-submesh bboxes are min/max of the float64 products and the mesh bbox is
min/max of the values as packed float32, which is what the recorded build did.

Player-decl line endings: the recorded Joseph decls are **LF** (1,183,088 B),
because the original strip step read the decl in text mode. The tool default is
`preserve` (stock CRLF in -> CRLF out, 1,245,525 B for the same text); Joseph's
profile pins `"newlines": "lf"` so the regression matches the tested artifacts.
Both forms parse in game (the LF form ran in the Tatiana build).

## 9. Optional per-character steps

Added 2026-12-09/10 for the Leslie (`pl3100`) build, a `poor` model. Each step
runs only when its profile block is present. The reason each exists is the
in-game problem it fixed on `pl3100`.

**Materials.** `materials.override[{from,to}]` rewrites a submesh's material
path to one of any length (submesh record and flat draw). Used where the
source material does not draw on the player body: Leslie's eye is a rect in a
chapter VT atlas while the player body binds the common atlas (drew black), and
his own lash material drew as an opaque black card; both point at stock player
materials instead. `materials.patch[{entry,set}]` sets top-level keys of a
packaged material decl at install time (in place, section 7): Leslie's hair decl
names the `_leslie` cutscene program, which drew red/black on the player body,
and is set to the plain `lppalbedoalphaforwardanisotropic`.

**`submeshes.flip_v`**: source submesh names whose vertex V (offset 16 of the
32-byte vertex) becomes `1 - V` (the stock lash texture on Leslie's lash UVs).

**`submeshes.joint_override`** `{source submesh: {source joint: target joint}}`:
a joint override for one submesh only, on top of `joints.override`. Leslie's
eye region sits 1.9 units below Sebastian's, so his lash and eye-occlusion cards
turned about Sebastian's eyelid pivots (median 2.16 units away, his own 0.93)
and looked tilted; both cards map the eyelid joints to `head`, while `m_face`
keeps them (the lashes then do not follow a blink).

**`warp`**, run on the scaled mesh, positions only. For each target joint
matching `warp.joints` (regexes; a same-named source joint is required),
`d = target pivot - factor * source pivot`, and `v' = v + sum_k w_k u_k(v)`.
`mode: translate` uses `u_k = d_k`. `mode: stretch` ramps `u_k` along the bone,
from `s_k` at the joint to the single warped child's `d` (projection on the
scaled source segment, clamped to 0..1), with `s_k = 0` at a chain root so the
warp meets the unwarped body without a step. `normalize: [lo, hi]`: a vertex
whose warped weight sum `W >= hi` moves by `sum(w u) / W`, below `lo` by the
plain sum, blended between, so a small weight on an unwarped joint (spine,
shoulder) does not dent the skin. `borrow {joint: warped joint}` gives a joint
another's constant `d`; `alias {joint: warped joint}` gives it the same rule,
ramp included. Leslie's finger chains are 82-87 % of Sebastian's and his hand
pivot sits 2.37 units off, so his fingers bent about Sebastian's knuckles and
stretched (40 degree curl: edge stretch p95 3.63x, Sebastian 1.20x). His profile
warps upperarm, forearm, hand and all finger joints with `stretch`,
`normalize [0.25, 0.75]`, `borrow` for `sup_elbow`; after it the curl gives
1.22x. Rejected on the way: `translate` on hand and fingers (4 folded wrist
triangles), `translate` from the shoulder (13 folds at the shoulder and elbow).
The fingers take Sebastian's proportions.

**`weights.mirror`** (`to`, `axis`, `max_dist`, `region`, `submeshes`), on the
source bytes before the remap: a `to`-side vertex with a weighted joint
matching `region` takes the weight byte and the side-swapped ids of the vertex
nearest to its reflection in the same submesh. Leslie's arms are exact mirrors
(same geometry, same UVs) but his left sleeve was weighted differently from the
right (852 of 1,087 mirrored vertices differ), so in Sebastian's poses the left
sleeve moved away from the arm skin inside it (the skin showed through, with a
zigzag cut line). The profile mirrors right to left on the arm and finger joints
of the body and hand submeshes (1,530 vertices); the right arm was already fine.
The checker re-derives the mirror from the unmirrored source.

**`weights.transfer`** (`region`, `exclude`, `pool`, `pool_exclude`), on the
final mesh: a region vertex takes the 4 ids and weight byte of the nearest
same-side target-body vertex from the pool. Implemented and checked, **not
used**: on `pl3100` it brought in Sebastian's `l_sleeve` joint and made an
offline elbow-bend test worse.

**`submeshes.add_from_target`** appends named submeshes of the target body
(for example Sebastian's `m_holster__lt` harness and `m_metal__mt` buckles and
holster rings): already on the player skeleton and textured from the common
atlas, so no remap. Needs `draws: flat`, and the names must be added to the
decl kits. They are placed last (`fit_added`): each vertex starts at its target
position and moves by `-sum_k w_k d_k`, `d` from the joint itself or, for a
target-only joint, its nearest ancestor the source has; warped joints and
`add_fit.fixed_joints` (regexes, `^attach_\d+$` for Leslie) get `d = 0`.
`add_fit.push_out` (`margin`, `radius`, `iterations`, `max_dist`, `body`
submeshes) then moves vertices inside the body surface outward along the
body's stored normals, as a Gaussian-smoothed field so straps and their metal
move together; fixed-joint vertices are not pushed. The checker requires the
appended submeshes to equal the target's in indices, ids, weight bytes,
normals, UVs and material. On `pl3100` the holster pouch is weighted to
`attach_06`, the weapon's joint: given its ancestor's offset (`spine_02`, 3.75
down) the pouch hung away from the holstered gun, so attach joints stay fixed.
After the push-out 1.4 % of the appended vertices are still inside the shirt;
holster, belt and gun were fine in game.

Leslie's in-game status and the full measurements are in the knowledge base
(`pipelines/body_swap.md` s.8-8b, registry CHR-O50).
