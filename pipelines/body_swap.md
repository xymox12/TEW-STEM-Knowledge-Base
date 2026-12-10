# Body-swap tool (`tew_body_swap`)

Summary. A self-contained command-line tool that replaces the player body mesh
(`pl0000_ng`) and the player/prop decls in a TEW1 install from a per-character
JSON profile, using the method validated on the Joseph (`pl9000`) swap. One
entry point (`bodyswap.py`) with `scan`, `map`, `build`, `check`, `verify`,
`decl`, `render`, `dry-run`, `install`, `uninstall`, `status`, `import-legacy`,
`validate` and `package`. It ships no game data: every payload is read from the
user's install. The folder can be copied anywhere; it is MIT-licensed like the
other tools ("The TEW Knowledge authors"), and the two vendored readers keep
their upstream notice in `vendor/LICENSE-MIT`.

Location: ~~`<Command_console>/tew_body_swap`~~ → `<TEW_STEM>/tew_body_swap` is
the canonical copy (the pushed git repository; user decision 2026-12-10);
`<Command_console>/tew_body_swap` is a working copy for trying ideas, synced back
to `<TEW_STEM>` when a change works (last sync 2026-12-10: code, README,
`docs/DESIGN.md`, `profiles/pl3100.json`; Joseph regression and the pl3100
build byte-identical from both). Design record:
`docs/DESIGN.md`; user guide: `README.md`; regression driver:
`tests/regress.py`. Supersedes the hand-run scripts in
`<Command_console>/dump/joseph_swap` and `<Command_console>/dump/tatiana_swap`
(kept as the record).

## 1. Invariants (what the tool keeps)

* Joint ids are 1-based: `slot = perm.index(j) + 1`, `name = joint_names[slot]`,
  IBM at the same slot, on the source **and** the target mesh. [data;
  formats/character_rig.md s.13.3]
* All four joint-id slots are remapped independently; weight byte 23 and the ids
  of zero-weight slots are copied unchanged. No top-2 collapse, no
  requantisation. [data]
* Map order: same name -> true body counterpart -> the source's stored parent
  array. A shared name is not trusted: a weighted joint whose post-scale pivot is
  more than `verdict.false_friend_units` (5.0) from the target's is a review item
  (`attach_02` is 12.2 raw / 11.2 post-scale from its namesake and 2.35 from
  `attach_06`, same parent). [data]
* One uniform scale about the origin, fitted on **body bones only**; normals and
  tangents unchanged; per-submesh and mesh bboxes recomputed. [data]
* The checker shares no mapping code with the builder: its own container reader,
  own weight decode, own application of the profile map; it imports only
  `struct`, `numpy` and a sha helper. [read, bswap/checker.py]
* Player decl: only the `meshKits/Heads` strings change, then the cloth block is
  stripped; the prop decl is the stock one minus the cloth block only. [data]
* Install is in place only, `Z_SYNC_FLUSH` deflate, backup, sha256 manifest,
  temp-file swap, byte-exact uninstall. [data]

## 2. Profile

`profiles/<id>.json`, `schema_version 1`: `source` and `target` (packages, entry
names, size/sha guards), `chapters`, `submeshes` (keep/drop/rename/face/draws),
`materials.repoint`, (added 2026-12-09, pl3100 work) `materials.override`
(length-changing material path, applied to the submesh record and the flat draw
path), `materials.patch` (top-level key edits of a packaged material decl,
installed in place), `submeshes.flip_v` (source submesh names whose vertex V,
offset 16 of the 32-byte vertex, becomes 1 - V), `warp` (added 2026-12-10:
per-joint position warp after the scale, s.8a), `submeshes.joint_override`
(added 2026-12-10: per-submesh joint remap, s.8a); `joints` (map/override), `scale` (pinned factor or fitted),
`decl` (newlines/cloth/kits), `prop` (stock/clean/far), `verdict` (threshold
overrides), `render`, `regression` (expected hashes).

Everything character-specific lives in the profile. The anatomical name rules
(`eye_(l|r) -> {1}_eye`, `(.*)_(l|r) -> {2}_{1}`, the face/helper/attach
category tokens) are data in `bswap/data/counterparts.json`; a grep of the code
for character ids or character names finds nothing. [read]

`map` on Joseph's profile re-derives the hand-tuned map exactly: 30 map entries,
1 override (`attach_02 -> attach_06`), 8 kits. [data]

## 3. Verdict (candidate screen)

Measured on shared body bones only (face, cloth, attach and helper joints are
reported separately as "flagged joints" and do not count). Thresholds are
**provisional**, calibrated on one good and several poor models, ~~and overridable
per profile~~ → and only partly overridable per profile. [data, 2026-12-07, stock
install] The shared-bone, unmapped and finger limits and the "good" limits come
from `profile.verdict`, but the **poor** residual limits (median > 1.5, p90 > 2.5,
max > 10) are hard-coded in `bswap/scan.py` `verdict()` and cannot be overridden
(2026-12-09, [read, bswap/scan.py]). This is why `pl3100` (median 2.34) is poor:
the "risky" row below was wrong (`out/pl3100/scan.json`: verdict poor, reason "fit
residual median 2.34 p90 3.60 max 3.90"; CHR-O50).

| model | joints | shared body | fit | residual med/p90/max | after rigid shift | min finger | verdict |
|---|---:|---:|---:|---|---:|---:|---|
| `pl9000` Joseph | 114 | 62 | 1.039648 | 0.44 / 0.46 / 0.59 | 0.42 | 96 % | good |
| `pl2000` Tatiana (swap source) | 113 | 62 | 1.046814 | 2.52 / 3.58 / 3.76 | 2.34 | 74 % | poor |
| `pl2020` (same rig) | 113 | 62 | 1.046814 | identical | 2.34 | 74 % | poor |
| `pl1000` | 127 | 64 | 1.018374 | 2.97 / 3.79 / 6.99 | 2.70 | 90 % | poor |
| `pl3100` Leslie | 109 | 62 | 1.048477 | 2.34 / ~~3.61~~ → 3.60 / 3.90 | 1.67 | 84 % | ~~risky~~ → **poor** (2026-12-09, s.8) |
| `pl8300` | 150 | 62 | 1.003544 | 3.09 / 4.28 / 4.52 | 2.62 | 87 % | poor |

Joseph is the only "good" model: one uniform scale leaves sub-unit residual. The
Tatiana verdict names all three historical problems (non-uniform residual, 74 %
finger chains, three `__clt` submeshes); `pl8300` is rejected on the body-bone
residual even though his worst shared-name outliers (`cloth_04..06`, 43-55 units)
deform zero vertices. [data]

## 4. Map review

* `false_friend` - shared name, weighted, pivot far from the target's; the
  suggestion prefers a target with the same parent.
* `parent_far` - no same-name/counterpart target and the parent-chain target is
  more than `verdict.parent_review_units` (default **4.0**, below the 4.72 that
  Joseph's `eye_l` measured from `head` before it was mapped to `l_eye`).
  `pl8300` raises 34 (15 cloth, 10 face, 5 hood, 4 helper), Tatiana 20 (including
  `skirt_00..03 -> pelvis` at 27-28 units). A mapping already written into the
  profile counts as reviewed, so a second `map` run is clean. [data]
* `unmapped` - build aborts while any weighted slot has no target.

`build` refuses a `poor` verdict (exit 8) unless `--accept-poor`; `risky` prints
its reasons and continues. [data]

## 5. Regression (Joseph)

`tests/regress.py --game-root <install>` runs validate -> scan -> build -> decl
-> check -> both dry runs and compares the recorded hashes, and
`bodyswap.py verify --profile joseph` compares the five built artifacts in
`out/<profile>/` with the same recorded values (MATCH/DIFF, exit 1 on a
difference; a missing file names the command that writes it). All 12 match:
mesh `07f9c5c7...` (and nowarp `b182b629...`), player decl `53238624...`,
`.propfar` `992780ee...`, prop `.clean` `c31e99b5...`, patched ch6 package
`0c5e1e0f...` (normal) / `600d652e...` (prop far). Passing from a fresh copy of
the folder with a new venv (`numpy` only) was checked 2026-12-07. [data]

Two details make the bytes exact: the profile pins the applied factor `1.039524`
(the rounded value the tested mesh used) while `scan` reports the body-bone fit
`1.039648` as information; and the recorded Joseph decls are LF (the original
strip step read the decl in text mode), which the profile pins with
`decl.newlines = "lf"` (the tool default is `preserve`, CRLF for stock decls).
[data]

## 6. Installer

One manifest per install at `state/<key>/manifest.json`, `key` = first 12 hex of
sha256 of the **resolved game root**, so every command must be given the same
`--game-root`/`TEW_GAME_ROOT` (the install you play); a different root gets a
different folder and `status`/`uninstall` will not see the other one's records.
`install`, `status`, `uninstall` and `import-legacy` print the root and the state
path. Per package: original and patched sha256, backup, per-entry sizes, profile
and label. `status` classifies stock / installed / foreign / no-baseline;
`import-legacy` adopts an old `install_manifest.json` so a package patched by the
earlier scripts can be uninstalled, and refuses a manifest whose recorded `live`
root differs from the given root unless `--force` is passed. (2026-12-07: an
import run against the stock reference root wrote `state/1143c506ef27` instead of
the live root's `state/2abad45e9dc2`; the guard was added for exactly that.)
The ch6 package was stock (`6911c451...`) at the time of writing.
**Install records live in the working copy** (2026-12-10): the live install's
manifest and the stock ch6 backup are in `<Command_console>/tew_body_swap/state/`
(the manifest stores the backup's absolute path, so the folder is not moved).
When running the canonical `<TEW_STEM>` copy, set `TEW_BODY_SWAP_STATE` (or pass
`--state-dir`) to that folder; without it the tool finds no record, classifies
the patched package as foreign and refuses to install, and `uninstall` finds no
backup. `out/` is always next to the `bodyswap.py` that runs.
`dry-run` and `install` take `--built [--variant normal|far]` to use the three
payloads in `out/<profile>/` and print the paths; the explicit `--mesh`/`--decl`
/`--propdecl` form stays, so there is no default payload. [data]

## 7. Limits

* Sebastian's 161-joint skeleton only (CHR-O47: a foreign rig crashes on load).
* The stock head prop stays (visible/interpenetrating or moved far with
  `prop.far`); replacing it is the `pl9010` route.
* Cloth is stripped and hair becomes static.
* The 3/4-bone weight decode is inferred (CHR-O01); `check` reports the vertices
  where a 2-id reading would differ (455 in the Joseph build, max 0.469 weight).
* One character per install at a time; in-place only (exit 7 if a payload does
  not fit).

## 8. Leslie (`pl3100`) build, 2026-12-09

Second character through the tool, the first with a **poor** verdict
(`--accept-poor`). Profile `profiles/pl3100.json` (Leslie is male): source `an_emergency_call`
`pl3100_ng`, target chapter 6 (`losing_grip_on_ourselves`) only; all 7
submeshes kept, renames `sw_Mesh4 -> m_face`, `polySurface1 -> m_eyelash_u_r`,
`polySurface460 -> m_hair`, `eye1 -> m_eye`, `m_eyeoc -> m_eye_occ`; 6 map
entries + 29 face overrides, 0 unmapped weighted slots; scale pinned 1.048477;
8 kits, cloth stripped; prop `far`. `check` PASS (0 inverted, skeleton identical,
294 decode-ambiguity vertices, max 0.688). [data, `out/pl3100/check.json`;
`history/pl3100_swap_handoff_2026-12-09.md`]

**Player-path material findings** (in-game observations up to install
`05A6AB...`; the fixes below are **not yet tested in game**, CHR-O50):

* Hair: Leslie's `pl3010_hair_c_ng` decl uses the `_leslie` stage program,
  which rendered red/black on the player body; patched to the stock
  `lppalbedoalphaforwardanisotropic` ([engine/renderprogs.md](../engine/renderprogs.md) s.6). [in-game]
* Lashes: his own `pl3110_eyelash_c_ng` drew as an opaque black card. The player
  lash pass appears to recognise the lash material **by name**: the stock
  `pl0010_eyelash_c_ng` drew cut-out (but upside down) on his lash mesh, so the
  build overrides to the stock material and flips V on `polySurface1`
  (V 0.021-0.644 -> 0.356-0.979). [in-game for the cut-out; assumption for the
  name rule]
* Eye: his `pl3110_eye_c_ng` is a rect in the **chapter** VT atlas, while the
  player body binds the `common` atlas, so it drew black; overridden to the
  stock common `pl00_eye_c_ng` ([formats/virtual_textures.md](../formats/virtual_textures.md) s.8). [in-game black; fix untested]
* Eye occlusion: his near-white `pl3110_eye_occlusion_c_ng` mask made the
  occlusion card solid black; repointed (equal length) to the stock gray
  `pl0000_eye_occlusion_c_ng`. [in-game]

Fallbacks if the in-game test fails: drop the lash submesh (`polySurface1`) and/or
`m_eye_occ`.

**Installer changes (2026-12-09)**: `status` runs without `--profile` (uses
`--package`, the profile chapters, else the manifest packages); `install --force`
keeps the recorded `original_sha256` and checks the backup (it used to overwrite
the baseline with the patched sha, which broke `uninstall`); `materials.patch`
entries are planned as in-place payload patches, limited to the **current** entry
slot, so a payload that grows after a `--force` reinstall needs `uninstall` then
`install` (CHR-O52). Install recorded in the live manifest: chapter 6 patched
`95f58bdf...`, stock `6911c451...`, backup present (both sha256 re-checked
2026-12-10). [data]

**Scan coverage bug** (CHR-O51): the per-chapter texture coverage checks the
stand-alone-bimage fallback against the target package only, so it reported all
14 chapters as OK; chapters 3, 8, 12 and 14 ship none of Leslie's materials (10
packages do; chapter 6 has all). [data, handoff]

## 8a. Arm and finger warp (`warp`, 2026-12-10)

In game the Leslie build's fingers looked far too long. Cause: his finger
chains are 82-87 % of Sebastian's and his arms are shorter (after the uniform
scale his hand pivot is 2.37 units from Sebastian's, forearm 0.99, upperarm
0.96), so his fingers bent about Sebastian's knuckles, 1.4-1.8 units further
out than his own. Offline, a 40 degree curl of the right fingers on Sebastian's
skeleton stretched finger edges p95 3.63x, max 10.86x (Sebastian's own hand:
1.20x / 4.02x). [in-game report; data]

`builder.warp` (profile `warp`, opt-in, off for Joseph: his regression is still
byte-identical) moves positions only. Per warped joint `d = target pivot -
factor * source pivot`; `v' = v + sum_k w_k u_k(v)`. `mode: translate` uses
`u_k = d_k`; `mode: stretch` ramps `u_k` along the bone from its start value to
the child's `d` (projection on the scaled source segment, clamped), with
`start = 0` at a chain root so the warp meets the unwarped body without a step.
`borrow` gives a joint without a same-named source joint another joint's `d`.
[read, bswap/builder.py]

Tried on `pl3100` (check = inverted triangles against the source):

| joints | mode | inverted | note |
|---|---|---:|---|
| hand + fingers | translate | 4 | right wrist folds (hand 2.37 vs forearm 0) |
| shoulder, upperarm, forearm, hand + fingers | translate | 13 | shoulder/spine_02 and elbow/`sup_elbow` folds |
| upperarm, forearm, hand + fingers, `sup_elbow` borrows forearm | stretch | **0** | adopted; check PASS |

Adopted build: 2,913 vertices moved (max 3.83), rest edge ratio p95 1.05
(body) / 1.20 (hands: the fingers take Sebastian's length), mesh
`dedac4951c4300ee`. Bend tests (edge stretch p95 / max / share over 1.25x):
finger curl 40 degrees 1.22 / 1.93 / 4.3 % (before 3.63 / 10.86 / 21.8 %;
Sebastian 1.20 / 4.02 / 3.8 %); wrist 40 degrees 1.00 / 1.50 / 0.3 %; elbow 60
degrees 1.30 / 4.35 / 5.9 % (before 1.26 / 4.25 / 5.2 %, Sebastian 3.0 %).
[data, offline skinning with `render.skin_mats`; not yet tested in game]
The new mesh compresses to 553,280 B, over the installed slot (550,689), so it
installs by uninstall -> install (stock slot 1,195,374). Revert: the previous
build is kept in `<Command_console>/tew_body_swap/backup_prewarp_2026-12-10/`
(mesh `0c8f480a...`, decls, profile and code); deleting the `warp` block and
rebuilding gives the same mesh. CHR-O50.

**Lash and eye-occlusion cards pinned to `head` (2026-12-10).** In game the warped
build's lashes looked tilted. Leslie's eye region sits 1.9 units below
Sebastian's (eye, eyelid and eyelid-down pivots all +1.9 in z after the scale),
so the lash card, weighted to `head` plus the eyelid joints, turned about
Sebastian's eyelid pivots at a median 2.16 units (his own: 0.93): a 15 degree
lid turn moved it 0.56 instead of 0.24 units. The eyeballs have the same
mismatch (2.02 vs 0.69). New profile key `submeshes.joint_override` (source
submesh -> {source joint: target joint}, on top of `joints.override` for that
submesh only; the checker applies it too) maps the eyelid and brow joints of
`polySurface1` and `m_eyeoc` to `head`; `m_face` keeps the eyelids. Trade-off:
the lashes do not follow a blink. Check PASS, mesh `bf05d0ba4fc616d6`; fits the
installed slot (553,211 of 553,280). Previous (warp-only) build kept in
`backup_warp_2026-12-10/`. [data; not yet tested in game]

**Forearm zigzag from the warp, fixed by `warp.normalize` (2026-12-10).** In game
(aim pose, lantern/gun hold) the bare left forearm showed a sharp zigzag up to
the wrist. Cause: the warp itself. Leslie's left forearm and elbow skin carry
small weights on unwarped joints (`l_shoulder`, `spine_00`; 59 vertices), so
those vertices moved only part of the arm offset and dented the skin: compared
with the unwarped mesh, 34 edges on the left (3 on the right) gained over 15
degrees of crease at rest, worst 36. Simulated elbow, wrist-twist and wrist-flex
poses did not single it out; the rest-pose crease diff against the pre-warp mesh
did. `warp.normalize = [lo, hi]`: a vertex whose warped weight sum W >= hi moves
by sum(w u) / W, below lo by the plain sum, blended between; with [0.25, 0.75]
the left forearm keeps 4 grown creases (right 5), check PASS, finger, wrist and
elbow bend numbers unchanged, mesh `bd019993a9113fb5`, fits the installed slot
(553,192 of 553,211). Also tried and rejected: remapping the forearm skin onto
Sebastian's twist joints (`sup_forearm_00/01`, via `warp.alias`, kept in the
builder but unused) and remapping `sup_elbow` to forearm or upperarm; neither
changed the elbow-bend creasing. Revert: remove `normalize` and rebuild
(gives `bf05d0ba...`). [data; not yet tested in game]

**Zigzag still there after `normalize` (2026-12-10, in game).** A closer
screenshot shows a spiral fold along the left forearm into the wrist with the
hand palm-up under the gun: a twist fold. Sebastian's forearm skin sits on the
twist helpers `sup_forearm_00/_01` (driven at 0.4/0.7 of the wrist twist, s.6
of character_rig.md); all of Leslie's forearm skin is on `l_forearm`. Synthetic
twist poses (axis twist of `l_hand` plus 0.4/0.7 on the helpers) do **not**
reproduce the game: at 150 degrees Sebastian's own forearm creases most, so the
offline crease metric cannot choose the fix (negative result). Two builds for an
in-game A/B: (1) twist remap, `joints.override` `l/r_forearm -> l/r_sup_forearm_00`,
`joints.map` `l/r_sup_forearm -> l/r_sup_forearm_01`, `warp.alias` both helpers to
the forearm ramp; check PASS, mesh `3c8fa6cd16a9ddf7`, 553,219 B compressed (27 over
the installed slot: uninstall -> install). (2) diagnostic without the arm warp
(lash pin kept), `tew_body_swap/diag_nowarp_2026-12-10/`, mesh `def8a3086e661cec`,
check PASS. Previous profile and mesh: `backup_warp_2026-12-10/*_normalize*`.

**In-game A/B result (2026-12-10): the zigzag is in both** the twist-remap build
and the no-warp diagnostic, so neither the arm warp nor the missing twist-helper
weights is the cause (negative result). Then tried and **rejected** without an
in-game test: `weights.transfer` (builder `transfer`, checker re-derives it
independently; opt-in, kept in the code, unused): forearm/elbow/wrist vertices
not on finger joints copy the 4 ids + weight byte of the nearest same-side
vertex of Sebastian's arm (1,831 vertices, nearest median 0.54, max 1.72). It
brought in Sebastian's `l_sleeve` joint (157.5 of the left lower-arm weight) and
made the synthetic 80 degree elbow bend worse (sharp creases 103 vs 54 before,
Sebastian 17). Profile returned to the `normalize` build (rebuilds to
`bd019993a9113fb5`). Open: the cause of the forearm fold in the gun hold is not
found offline; candidates are Leslie's low arm polygon density and his own
weighting under Sebastian's extreme wrist pose. A proper fix probably needs
weights authored in a 3D tool on Sebastian's skeleton (no glb -> bmd6model
import path exists yet). ~~import path exists yet).~~ → superseded the same day, see below.

**Cause found: Leslie's left sleeve is weighted differently from his right
(2026-12-10, the user's question).** His arms are exact mirrors (same geometry
reflected in y, identical UVs), but in the source mesh 852 of 1,087 mirrored
left-arm vertices of `np00XX_0109_body5` (sleeve and arm) carry different
weights from their right partners (375 by more than 25 %), while the inner arm
skin (`np00XX_0204_pants2`) differs on only 55 of 333. In Sebastian's poses the
left sleeve moved away from the skin inside it: the "bare" left forearm is the
inner skin showing through, and the zigzag is where the two surfaces cut
through each other. [data; diagnosis from the in-game look]
`weights.mirror` (builder `mirror_weights`, on the source bytes before the
remap; checker re-derives it from the unmirrored source): a `to`-side vertex
with a weighted joint matching `region` takes the weight byte and the side-
swapped joint ids of the vertex nearest to its reflection (same submesh,
within `max_dist`). pl3100: right -> left for upperarm, sup_upperarm,
sup_elbow, forearm, sup_forearm, hand and finger joints in body5 and pants2;
1,530 vertices, checker weight error 0, left arm now equal to the mirrored right
on 1,193 of 1,194 body5 and 333 of 333 pants2 vertices, rest creases symmetric
(5/5), mesh `74cf42eb6b040002`, fits the installed slot (552,654 of 553,192).
[data; in-game test pending]
In game 2026-12-10: "much better" (user). [in-game]

## 8b. Accessories from the target body (`submeshes.add_from_target`, 2026-12-10)

Sebastian's gear is separate submeshes of `pl0000_ng`: `m_holster__lt` (shoulder
harness and holster, 1,966 v, `pl0000_tools_c_ng`), `m_metal__mt` (buckles and
holster rings, 2,684 v, `pl0000_tools_metal_c_ng`, on `bn_*_holsterring`),
`m_metal5` (belt cuffs), vest, shirt, boots. They are already weighted to the
player skeleton and textured from the common atlas. `submeshes.add_from_target`
appends the named target records after the swapped body (flat draws only);
`builder.fit_added` runs last and places each vertex at its target position
minus the weight-blended offset `target pivot - factor * source pivot`, using
the nearest ancestor the source has for target-only joints and 0 for warped
joints. The checker requires the copy to equal the target submesh in indices,
ids, weight bytes, normals, UVs and material. The names must be added to the
decl kits. pl3100 first try (no clipping push-out, at the user's request):
4,650 vertices, offset median 1.07, max 3.90; signed gap to Leslie's shirt:
harness median -0.04 with 52 % inside (22 % deeper than 0.5), metal +0.37 with
36 % inside; mesh `e14d2bc3521d4fa7` (983,762 B, 673,064 compressed: uninstall
-> install, stock slot 1,195,374), decls `6d74b87a...` / `7978e05e...`. Check
PASS. [data; in-game test pending]

In game (2026-12-10): the belt clipped worst at the right hip, the chest straps
at the upper chest/shoulder, and the holstered gun hung away from the pouch. The
pouch is weighted to `attach_06` (the weapon's joint); `fit_added` had given it
the offset of its nearest source ancestor `spine_02` (3.75 down). Fix:
`submeshes.add_fit.fixed_joints` (`^attach_\d+$`: offset 0, the pouch stays at
Sebastian's position, 170 pouch vertices at 0.000 from the target) and
`add_fit.push_out` (margin 0.25, Gaussian-smoothed push field radius 1.5, 4
iterations, along the stored normals of Leslie's `body5` and `pants2`; fixed-joint
vertices not pushed): 3,447 vertices moved (median 0.47, max 1.95), inside the
shirt after 1.4 % (0.3 % deeper than 0.5). Mesh `a28d2022eb170c30`, check PASS,
678,516 B compressed (over the installed slot: uninstall -> install). Note: a
regex in the profile JSON is written with one escaping level (`"^attach_\\d+$"` in
the file is `^attach_\d+$`); a double-escaped first try matched nothing.

**Hair goes red/black after a quickload (2026-12-10, in game).** The patched
`pl3010_hair_c_ng.decl` (plain `lppalbedoalphaforwardanisotropic`) is in the
chapter-6 package only; 14 other packages (the other chapters, DLC,
`modelviewer`) carry Leslie's decl with the `_leslie` variant [data]. A chapter
start shows the fix; loading a quicksave brings the red/black back, also after
the FileCache files were deleted first [in-game]. Cause not established; left
open for this proof of concept.

Holster build (`a28d2022eb170c30`) in game 2026-12-10: holster and belt fit, gun
in the pouch ("all good", user). [in-game]

## Sources

* `<TEW_STEM>/tew_body_swap` (canonical; working copy `<Command_console>/tew_body_swap`): `README.md`, `docs/DESIGN.md`,
  `profiles/joseph.json`, `tests/regress.py`, `bswap/*`, `vendor/*`.
* The method record: `dump/joseph_swap/README.md` (build, checker, D1/D2 sheet)
  and `dump/tatiana_swap/README.md` (crash analysis, kits, cloth).
* Formats: [formats/character_rig.md](../formats/character_rig.md) s.3, s.13;
  [formats/models.md](../formats/models.md) s.2;
  [formats/tangoresource.md](../formats/tangoresource.md) s.3, s.9.
* Registry: CHR-O01 (decode), CHR-O46 (kits/`m_face`), CHR-O47 (foreign rig),
  CHR-O48 (Joseph scan), CHR-O49 (this tool), CHR-O50 (Leslie build),
  CHR-O51 (scan coverage), CHR-O52 (patch slot size).
* Leslie handoff (verbatim): [../history/pl3100_swap_handoff_2026-12-09.md](../history/pl3100_swap_handoff_2026-12-09.md).
