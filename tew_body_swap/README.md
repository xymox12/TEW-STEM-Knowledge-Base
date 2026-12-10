# TEW body-swap tool

Replaces the player body mesh (`pl0000`) in **The Evil Within 1** with another
character's mesh, from a per-character profile. It was built around the method
validated on the Joseph (`pl9000`) swap and is pure Python + numpy; it never
runs the game.

The tool carries **no game data**. Everything is extracted from your own install
at run time, and `out/` and `state/` are ignored by git.

## Requirements

* Windows (the install layout is Windows), Python 3.9+.
* `numpy` (required). `Pillow` only for `render`.
* A stock game install with `base\*.tangoresource` and `virtualtextures\`.
* Close the game before `install`/`uninstall`.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install numpy pillow
```

## Quick start (the Joseph example)

`--game-root` (or `TEW_GAME_ROOT`) is **the install you play** — the one
`install` writes to. Close the game before `install` or `uninstall`.

```powershell
$env:TEW_GAME_ROOT = '<install folder>'
$G = $env:TEW_GAME_ROOT

python bodyswap.py validate --profile joseph
python bodyswap.py scan     --profile joseph --game-root $G
python bodyswap.py map      --profile joseph --game-root $G
python bodyswap.py build    --profile joseph --game-root $G
python bodyswap.py check    --profile joseph --game-root $G
python bodyswap.py render   --profile joseph --game-root $G
python bodyswap.py decl     --profile joseph --game-root $G
```

### What you have now

`build` and `decl` create `out\<profile>\`. Nothing is shipped, and `out\` is
ignored by git.

| file | written by | what it is |
|---|---|---|
| `out\joseph\joseph.bmd6model` | `build` | the scaled body mesh for `pl0000_ng` |
| `out\joseph\joseph.decl.nocloth` | `decl` | the player decl: kits set to the 14 submeshes, cloth stripped |
| `out\joseph\joseph.decl.nocloth.propfar` | `decl` | the same decl with the head prop moved far away |
| `out\joseph\prop.decl.nocloth.clean` | `decl` | the stock head-prop decl minus its cloth block |

`build` also writes `joseph.nowarp.bmd6model` (the same mesh before the uniform
scale), which `verify` checks too.

### Verify the build (optional)

`python tests\regress.py --game-root $G` reruns the whole Joseph example from
scratch and compares every artifact and both dry runs with the values recorded
when the build was tested in game. To check only the files you already built:

```powershell
python bodyswap.py verify --profile joseph
```

It prints MATCH or DIFF for each artifact against the profile's `regression`
hashes, names the command that writes a missing file, and exits 1 on any
difference.

### Dry run and install

```powershell
python bodyswap.py dry-run --profile joseph --game-root $G --built --variant normal
python bodyswap.py install --profile joseph --game-root $G --built --variant normal
```

`--built` takes the mesh, decl and prop decl from `out\<profile>\` for the chosen
variant — `normal` (stock head prop visible) or `far` (prop moved away) — and
prints the three paths it used. It is still an explicit request, so the rule
holds that the tool has no default payload. The long form stays available:

```powershell
python bodyswap.py install --profile joseph --game-root $G `
    --package losing_grip_on_ourselves `
    --mesh    out\joseph\joseph.bmd6model `
    --decl    out\joseph\joseph.decl.nocloth `
    --propdecl out\joseph\prop.decl.nocloth.clean
```

`install` adds `--package` (repeatable) or `--all` to `dry-run`. `--profile`
takes a name in `profiles\` or a path.

## Workflow

1. **scan** extracts the source mesh (raw and material-repointed) and the target
   body into `out\<profile>\`, then reports joints, submeshes, materials,
   per-chapter texture coverage, the uniform-scale fit, the excluded ("flagged")
   joints, finger-chain lengths, cloth and a verdict. For a profile with an empty
   `submeshes.keep` it also writes `out\<profile>\profile.draft.json`.
2. **map** proposes the joint map and the 8 kit strings. It prints false friends
   (a shared joint name whose weighted pivot is far from the target's), joints
   with no counterpart or parent-chain target, and the joints that were resolved
   through the source's own parent chain with their weighted vertex counts.
   `map --write` merges the proposal into the profile (the previous file is kept
   as `.bak`). Review first.
3. **build** writes `<profile>.nowarp.bmd6model` and, if `scale.factor` is set,
   `<profile>.bmd6model`. It refuses to run when the last `scan` verdict is
   `poor` (exit 8) unless you pass `--accept-poor`; a `risky` verdict prints its
   reasons and continues.
4. **check** re-reads everything with its own code (it does not share the
   builder's mapping code) and reports inverted triangles, area ratio, normals
   vs source, bbox errors, weight errors, joint-id range, the trailer joint
   count, rigid-vertex distance to the target's joints, and a decoder-ambiguity
   count. Exit 5 on failure.
5. **render** writes bind/pose/closeup PNGs (Pillow).
6. **decl** writes the player decl (kits changed, cloth stripped), the `.propfar`
   variant and the stock prop decl minus the cloth block.
7. **dry-run** patches a temporary copy, prints the deflated size against each
   slot and the patched package sha. Nothing is written.
8. **install** backs up, patches in place with a temp-file swap, and records the
   install. **uninstall** restores the backup and verifies the original sha.

## Reading the scan verdict

The verdict is a candidate screen, based on **body bones only** (face joints,
cloth bones, attach points and helper bones are listed separately as "flagged
joints" and do not count).

* **good** - one uniform scale leaves a sub-unit residual (median <= 0.75), no
  cloth, finger chains within 10 %, every weighted slot mapped, target chapters
  textured.
* **risky** - a rigid global shift would fix most of it, or fingers are 80-90 %,
  or cloth exists that you can keep or drop deliberately.
* **poor** - residual median > 1.5, or fingers < 80 %, or unmapped slots, or too
  few shared body bones.

**Pinned vs fitted scale.** A profile may *pin* `scale.factor` — the exact
transform the tested build used — or leave it out and build with the body-bone
fit. `scan` always refits and prints the difference as information:

```text
scale: build uses the pinned 1.039524; the body-bone fit is 1.039648
       (diff +0.000124, +0.012%) - informational, the pin is the tested transform
```

It only warns about *drift* when nothing is pinned and the fit differs from
`scale.fit.expect_factor` by more than `expect_tolerance`. Joseph pins the value
because his recorded mesh was built with the rounded 1.039524; a new profile
normally leaves the factor out and lets the fit decide.

**These thresholds are provisional.** They are calibrated on one "good" model
(Joseph) and two "poor" ones, and every value can be overridden per profile under
`verdict` (see `docs/DESIGN.md` for the calibration table).

`build` **refuses a poor verdict** (exit 8) unless you pass `--accept-poor`; a
risky verdict prints its reasons and continues. A poor model can still be built
for inspection, but expect it to look wrong: it needs a per-bone warp. ~~which this
tool does not do.~~ Since 2026-12-10 the optional profile block `warp` does this for chosen joint chains
(`mode: stretch` ramps each bone so the source pivots land on the target's; `borrow` gives a
helper joint another joint's offset); see `profiles/pl3100.json` (arms and fingers). `check` always runs; it judges the transfer (weights, topology,
bboxes), not the proportions.

## Reading the map review

* `false_friend` - same name in both skeletons, weighted, but the pivots are far
  apart (for example a holster anchor). The suggestion prefers a target with the
  same parent. Add it to `joints.override` or accept the offset.
* `parent_far` - the joint had no same-name or counterpart target and the
  source's own parent chain sent it to a joint whose pivot is more than
  `parent_review_units` away (default **4.0**). Joseph's `eye_l` measured 4.72
  from `head` before it was mapped to `l_eye`, which is why 4.0 is the default;
  Tatiana's `skirt_00..02` land 22 units from the thigh, and Ruvik's cloth joints
  1.8-12 units from their parent targets. Look at each one, then keep it or add
  an override.
* `unmapped` - no same-name, counterpart or parent-chain target. `build` refuses
  to run while any weighted slot is unmapped.
* Parent-chain resolutions are also listed in full (joint, target, parent,
  weighted vertex count). Suggestions are geometric only: they can prefer a
  damage/rip neighbour over the semantically right joint, so judge them.

The anatomical name rules that generate counterpart candidates live in
`bswap/data/counterparts.json` (generic patterns such as `eye_(l|r)` ->
`{1}_eye`), not in code.

## Test sheet template

```text
Variant: <profile> <label>          date:
Install: dry-run <ok/insert>  mesh <B> <= <slot>   decl <B> <= <slot>

[ ] load chapter        - crash? address:
[ ] face close-up       - screenshot  shots/face.png
[ ] hands aim/reload    - screenshot  shots/hands.png
[ ] shoulders running   - screenshot  shots/run.png
[ ] gear sprint/crouch  - screenshot  shots/gear.png
[ ] one cutscene        - framing and face
[ ] jaw/mouth corners   - do the corners follow the jaw?
[ ] 10+ minutes total
[ ] uninstall and status = stock
```

## Recovery

* `status` shows every chapter package as `stock`, `installed`, `foreign` or
  `no-baseline`.
* `uninstall` restores the backup in `state\<key>\backups\` and verifies the
  recorded `original_sha256`. With no backup, pass `--stock-root <pristine
  install>`.
* The manifest is `state\<key>\manifest.json`, one per game install
  (`key` = first 12 hex of sha256 of the resolved `--game-root`). Delete the
  folder only if you no longer need to uninstall.
* **Pass the same root to every command — the install you play.** The key is
  derived from the root, so pointing one command at a different install (for
  example the stock reference copy instead of the live one) creates a second
  `state\<other-key>\` folder, and `status`/`uninstall` will not see the first
  one's records. `install`, `status`, `uninstall` and `import-legacy` print the
  root and the state path they use.
* If a package is `foreign` (patched by something else), restore it or run
  `import-legacy --manifest <old install_manifest.json> --game-root <install>`
  so this tool knows the baseline. `import-legacy` refuses a legacy manifest
  that was written for a different install root unless you pass `--force`.
* If the game crashes, note the exception address; known ones from this project
  are `+0xb007d` (surface/cloth copy), `+0x1f17b5` (manager pointer) and
  `+0x8dc188` (joint-name lookup).

## Sharing

`python bodyswap.py package --dest <folder> [--zip <file>]` writes a clean copy
of the tool: no `out/`, no `state/`, no `__pycache__`, no `*.bmd6model`,
`*.decl*`, `*.tangoresource` or any other game data. Before writing, and again on
the copied files, it scans every shipped text file for absolute paths (drive
letters, user-profile paths, the local user name) and refuses to package if it
finds one. The tool is MIT-licensed like the other tools in this repository
(`LICENSE`, "The TEW Knowledge authors"); the two vendored readers keep their
upstream notice in `vendor/LICENSE-MIT`, which is the same licence.

## Known limits

* **Only the 161-joint Sebastian skeleton is supported.** The player animation
  network is built for it; a different joint count crashes on load.
* **The stock head prop stays.** The body face pairs with the prop's `m_face`;
  the prop is either left visible (it interpenetrates the new head) or moved far
  away with `prop.far`. Replacing the prop is a separate job.
* **Cloth is stripped and hair becomes static.** The player decl's cloth block
  binds `m_hair`, which is the wrong size for the swapped mesh; both decls lose
  the block.
* **The 3/4-bone weight decode is inferred** (KB item CHR-O01, "best supported,
  not byte-proven"). A byte-preserving collapse can create vertices where a
  different reading would lose weight; `check` counts them ("decode ambiguity").
* **One character at a time.** The manifest is per install; installing a second
  profile without uninstalling the first is refused as `installed`.
* The installer only patches in place: a payload that does not fit its slot is
  refused (exit 7). It never inserts.
