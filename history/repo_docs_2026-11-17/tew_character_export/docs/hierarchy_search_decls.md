# Hierarchy search: declaration and reference pass

## Scope and reproduction

The focused pass reads target-family model declarations and player/Sebastian
entity declarations from package archives using the repository package reader.
It selected 146 unique resource paths (101 `generated/decls/md6def/pl/` model
declarations and 45 player/Sebastian entity declarations), represented by 470
package copies and 244 unique payload hashes. Of those copies, 192 were plain
text and 278 compiled or mixed data.

The follow-up `--full` pass streamed every `.decl` package entry across all 29
archives: 141,835 copies, 37,225 distinct paths, 47,128 unique payload hashes,
and 7,569,207,375 uncompressed bytes. It recorded no decode errors. There were
11,284 paths with multiple payload hashes. The pass also searched all package
directory tables for related non-`.decl` names and declaration payloads for
printable-string anchors and references. It did not run the game or export game
data into the repository.

Run from the repository root after checkpoint 1 has generated
`dump/characters/hierarchy_search/package_inventory.json`:

```powershell
python scripts\search_hierarchy_decls.py
python scripts\search_hierarchy_decls.py --full
python scripts\search_hierarchy_decls.py --hash-pl0010-animations
```

The detailed JSON outputs are written under the configured work folder, not
into the repository. They include copy locations and hashes, anchor counts,
references, and, for the last command, per-resource cinematic animation hashes.

## Findings

### Model and entity declarations

The target declarations do not expose a parent table or hierarchy schema.
`generated/decls/md6def/pl/pl0000.md6.decl` is readable `FXVersion` particle
effect data with `Damage01`, `Actions`, and `Damage02` groups; its filename is
not evidence that it describes the player's model hierarchy.

`generated/decls/md6def/pl/pl0010.md6.decl` has 13 package copies and five
distinct payload hashes. Most copies are compiled or mixed data; the ModelViewer
copy includes `pl/pl0010.md6`. That `.md6` resource is the 667-byte scene stub
covered by `rigging_report.md`; it has no joint table. The decl strings establish
neither joint order nor parent or bind-transform relationships.

Two chapter copies of the `pl0010` decl contain animation strings ending in
`md6/cinematics/1103/anim/1103_000_pl0220_dlc_sebas.md6anim` and
`md6/cinematics/1106/anim/1106_006_pl0220_00.md6anim`. Package directory tables
resolve same-stem `.bmd6anim` resources in `dlc1_chapter1` and `dlc1_chapter2`
(206,347 and 226,027 bytes; SHA-256 prefixes `93b3dc8d` and `a87273cb`). The
extension differs, so these are same-stem references rather than exact path
matches. Their `pl0220` names make them useful animation controls, not proof of
the `pl0010` hierarchy.

The wider entity declarations include normal entity/template inheritance,
render-model references, and a `morphemeCharacter` controller block. Those
fields describe gameplay entities or controller setup, not skeletal parent
links. No readable target declaration provided a joint order, parent table,
bind transform hierarchy, or retarget map.

### Broad token and resource-name search

The full scan separates readable text from compiled/mixed payload hits. Results
are discovery counts, not semantic classifications:

| Anchor | Copies / hashes | Readable-text copies / hashes | Interpretation |
|---|---:|---:|---|
| articulated-figure token | 10 / 5 | 0 / 0 | Present only in compiled/mixed bytes |
| standalone `AF` token | 6,246 / 2,435 | 0 / 0 | Compiled-byte false positives; not evidence of AF declarations |
| IK | 2,730 / 1,247 | 0 / 0 | Present only in compiled/mixed bytes |
| ragdoll | 134 / 93 | 125 / 85 | Mostly text resource names/configuration; requires contextual reading |
| skeleton | 0 / 0 | 0 / 0 | No matching declaration payload |
| joint/group | 2,749 / 479 | 2,736 / 466 | Broad generic matches; many unrelated joint/group fields |
| constraint | 140 / 60 | 104 / 44 | Generic constraint terms, not necessarily skeletal constraints |
| channel | 14 / 3 | 14 / 3 | Includes shader comments and unrelated text; no skeleton channel schema |
| remap | 0 / 0 | 0 / 0 | No matching declaration payload |
| parent/bind | 318 / 99 | 315 / 96 | Generic parenting/binding references; not a parent array |
| inherit | 6,366 / 1,871 | 6,366 / 1,871 | Primarily entity/template inheritance |
| Morpheme | 645 / 298 | 645 / 298 | Includes controller/network references, not a hierarchy table |

The scan found 7,169 related non-`.decl` directory-name candidates and 8,978
filtered declaration reference paths. It found no package-directory resources
with `.af`, `.afm`, `.afg`, `.ik`, `.ikdef`, `.ragdoll`, `.skel`, `.skeleton`, or
`.jointgroup` suffixes. Some ragdoll-related names have no extension. The
candidate list includes broad animation and rigging-related names, so names
alone do not establish resource semantics.

### Morpheme network alias

`generated/decls/projectileimpacteffect/footsteps/player_floating.decl` has
multiple package variants. Its 1,246,436-byte readable payload in
`an_emergency_call` has SHA-256
`40596282961644dd78f1e6daf05629ab202a8ce38d7fa582d8b608241f819d18` and is
byte-identical to `pl/pl0000.md6` in `an_evil_within` (including duplicate
directory entries there). This declaration path is therefore a mirror of the
known Morpheme network payload, not a separate hierarchy resource.

The network names `characters/pl/pl0000/model/pl0000_ng.md6mesh` and
`pl/pl0000`, includes attachment `parent` transforms, 12 helper `joint` /
`joint_ref` expression pairs, and gear/attachment physics bodies with fixed and
hinge constraints. Those are attachment, helper, and physics references; they
do not form a complete skeleton parent table. The network also lists mesh kits,
animation aliases, and a cloth `.hkt` reference.

### `pl0010` cinematic animation inventory

The full package directory-table search reproduces the historical 146
`*_pl0010_*.md6anim` paths. These are under `md6/cinematics/`, outside the
checkpoint-1 filtered inventory's `characters/` and selected exact-path scope;
their absence from that filtered list was a scope difference. The all-package
hash pass found:

| Extension | Paths/copies | Unique payload hashes | Uncompressed bytes | Packages |
|---|---:|---:|---:|---|
| `.md6anim` | 146 | 146 | 16,731,798 | `an_evil_within`, `dlc2_chapter3`, `dlc2_chapter4`, `inner_recesses`, `losing_grip_on_ourselves` |
| `.bmd6anim` | 132 | 128 | 4,042,660 | `a_planted_seed_will_grow`, `an_emergency_call`, `casualties`, `dlc1_chapter1`, `dlc1_chapter2`, `remnants`, `reunion`, `the_craftsmans_tools`, `the_keeper`, `the_ride` |
| **Combined** | **278** | **274** | **20,774,458** | **15 package/extension memberships** |

The `.bmd6anim` entries are next-generation resources; the `.md6anim` entries
use the legacy directory. Four content hashes are shared across distinct paths.
The hash manifest records the exact path, package, size, and SHA-256 for every
entry. Names identify cinematic animation resources, but do not show that their
joint data defines the player's canonical hierarchy.

## Limits

Compiled/mixed declarations were not structurally decoded: the broad pass
checks readable printable strings and package directory names, not binary
schemas. Broad terms such as `AF`, `joint`, `constraint`, `parent`, `inherit`,
and `morpheme` generate false positives or refer to unrelated gameplay,
physics, effects, render parameters, or entity templates. The absence of a
readable anchor cannot rule out opaque data or differently named resources.
The scan is evidence about the installed package set and the listed search
terms, not proof that no other hierarchy representation exists.
