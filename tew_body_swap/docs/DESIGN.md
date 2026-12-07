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

## 2. Command line

`bodyswap.py <command>`; character values come from `--profile` (name in
`profiles/` or a path). `--game-root` (or `TEW_GAME_ROOT`) is required by every
command that reads the install.

| command | does | exit |
|---|---|---|
| `scan` | extracts the source (raw + material-repointed) and the target body into `out/<profile>/`; reports joints, submeshes, materials, per-chapter texture coverage, the body-bone fit, flagged joints, finger chains, cloth; writes `scan.json` and, for a minimal profile, `profile.draft.json` | 0 good/risky, 3 poor |
| `map` | proposes the joint map, overrides, keep/rename and kits; prints false friends, parent-chain resolutions and unmapped slots; `--write` merges into the profile (previous kept as `.bak`) | 4 review items |
| `build` | repoint -> slot remap -> rename/drop -> uniform scale -> bboxes; refuses a `poor` verdict unless `--accept-poor` | 0, 8 poor |
| `check` | independent check of a built mesh | 5 fail |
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
worked example.

| section | fields |
|---|---|
| `source`, `target` | packages and entry names, plus `expect` (size/sha16 guards) |
| `chapters` | packages to patch |
| `submeshes` | `keep` (build order), `drop`, `rename`, `face`, `draws` |
| `materials` | `repoint[{from,to,why}]` |
| `joints` | `map`, `override`, `why` |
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
"poor" model (the Tatiana scan), and overridable per profile under `verdict`.
Defaults:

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
| `pl3100` | 109 | 62 | 1.048477 | 2.34 / 3.61 / 3.90 | 1.67 | 84 % | **risky** |
| `pl8300` | 150 | 62 | 1.003544 | 3.09 / 4.28 / 4.52 | 2.62 | 87 % | **poor** |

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
