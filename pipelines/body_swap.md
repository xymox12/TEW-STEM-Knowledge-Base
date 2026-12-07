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

Location: `<Command_console>/tew_body_swap`. Design record:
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
`materials.repoint`, `joints` (map/override), `scale` (pinned factor or fitted),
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
**provisional**, calibrated on one good and several poor models, and overridable
per profile. [data, 2026-12-07, stock install]

| model | joints | shared body | fit | residual med/p90/max | after rigid shift | min finger | verdict |
|---|---:|---:|---:|---|---:|---:|---|
| `pl9000` Joseph | 114 | 62 | 1.039648 | 0.44 / 0.46 / 0.59 | 0.42 | 96 % | good |
| `pl2000` Tatiana (swap source) | 113 | 62 | 1.046814 | 2.52 / 3.58 / 3.76 | 2.34 | 74 % | poor |
| `pl2020` (same rig) | 113 | 62 | 1.046814 | identical | 2.34 | 74 % | poor |
| `pl1000` | 127 | 64 | 1.018374 | 2.97 / 3.79 / 6.99 | 2.70 | 90 % | poor |
| `pl3100` | 109 | 62 | 1.048477 | 2.34 / 3.61 / 3.90 | 1.67 | 84 % | risky |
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

## Sources

* `<Command_console>/tew_body_swap`: `README.md`, `docs/DESIGN.md`,
  `profiles/joseph.json`, `tests/regress.py`, `bswap/*`, `vendor/*`.
* The method record: `dump/joseph_swap/README.md` (build, checker, D1/D2 sheet)
  and `dump/tatiana_swap/README.md` (crash analysis, kits, cloth).
* Formats: [formats/character_rig.md](../formats/character_rig.md) s.3, s.13;
  [formats/models.md](../formats/models.md) s.2;
  [formats/tangoresource.md](../formats/tangoresource.md) s.3, s.9.
* Registry: CHR-O01 (decode), CHR-O46 (kits/`m_face`), CHR-O47 (foreign rig),
  CHR-O48 (Joseph scan), CHR-O49 (this tool).
