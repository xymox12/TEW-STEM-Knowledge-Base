# Helper-joint drivers — checkpoint 1

Scope: how the game moves the weighted helper joints that the stored
`.md6mesh` hierarchy hangs off a different joint than the limb segment they
deform. Read-only: package payloads through the map pipeline's reader, header
fields and text records only. No `.bma` bitstream was decoded, `EvilWithin.exe`
was not run, and no game file was modified.

Reproduce (from the repository root, existing venv):

```powershell
python scripts\scan_helper_channels.py
python scripts\trace_helper_refs.py
python scripts\helper_rules.py
python scripts\check_helper_rules.py --variants
python scripts\compare_dance_helpers.py --new <work>\out\sebastian_dance.glb
```

The trace reads the CP1 work artifacts `hierarchy_search\package_inventory.json`
and `hierarchy_search\decl_broad_search.json`, and the extracted
`pl0000_ng.md6mesh`. Outputs (git-ignored, under
`config.WORK\helper_drivers\`): `channel_scan.json`, `md6_refs.json`,
`decl_refs.json`, extracted copies of `pl0000.md6` / `pl0000.bmn`, and the two
`*_stdout.txt` logs.

## Starting point

The stored parent table is verified and is not re-investigated here. The
question is only what moves `l/r_sup_upperarm_00`, `_01`, `l/r_sup_elbow`,
`l/r_sup_knee`, `l/r_sup_forearm_00`, `_01` and `l/r_sleeve`. The existing
viewer/retarget rules in `scripts/retarget_bvh.py` (`FOLLOW`, `TWIST`, `HOLD`)
are hand-chosen stand-ins until the data says otherwise.

## 1. Animation-track check

### What was checked

| Class | Unique payloads | How the joint list is obtained |
|---|---:|---|
| `pl0000/*.bma`, 161-slot body skeleton | **1,077** | Header `numBones` at `0x30` = 161; channel ids are slot indices; slot → name from the body `.md6mesh` `8t-1` table (`md6skin`) |
| `pl0000/*.bma`, other skeleton sizes | 150 (`160`: 60, `70`: 24, `105`: 22, `117`: 21, `97`: 17, `147`: 2, `159`: 2, `116`: 1, `2`: 1) | same header, mapped onto the leading part of the same slot order; not used for the headline |
| `pl0000` `.md6anim` / `.bmd6anim` | 176 unique (91 / 85) | **all are `/camera/` clips** (100 + 83 unique names); header is a path string plus binary, no joint-name table, and none contains a helper name |
| non-skeletal `.bma` | 1 | 4,812,868-byte `acPluginHavok_target_LE64` bank (`pl0000_410_089.bma`), not an animation |

The head prop's cinematic `.md6anim` / `.bmd6anim` sets (146 + 128 unique
names under `md6/cinematics/.../*_pl0010_*`) also carry a path string plus
binary and no joint-name table (one sample checked); they are facial/cinematic
assets and cannot address the body helper slots.

The 12 `.bma` catalogue entries that are only 16 bytes (`\x18LMB` stubs) share
one payload with several camera entries; they contain no channel data.

The `.bma` channel lists are `u16 count + count × u16 slot id + u16 0xffff`
(padding up to the next table). Two count widths appear in print if the list is
read as `u32`; the `u16` form is the one that lands exactly on the next table in
every tested payload. The mapping is confirmed by the list's anatomical order:
`origin, trajectory, attach_em00..02, r_thigh, r_shin, r_toe, r_sup_knee,
l_thigh, … spine_00..02, neck_00..01, head, … r_shoulder, r_upperarm, r_forearm,
r_sup_forearm_01, … r_sup_upperarm_00, …` — the exact slot order of the body
mesh. The same order also maps a 117-slot clip coherently onto the leading
names, which is why the shorter variants are reported but not used as proof.

The earlier report reads `A`/`B` as the rotation and translation track sets
(`docs/rigging_report.md` §8.2); `A` is the larger list here. The four
auxiliary id groups behind `0x50`/`0x58` are recorded but their semantics are
unknown.

### Result — full 161-slot body clips (1,077)

| Helper | Slot | In A | In B | In an auxiliary group |
|---|---:|---:|---:|---:|
| `l_sup_upperarm_00` | 116 | **1,077** | 12 | 1,026 |
| `l_sup_upperarm_01` | 115 | **1,077** | 12 | 1,044 |
| `l_sup_elbow` | 114 | **1,077** | 13 | 1,048 |
| `l_sup_knee` | 15 | **1,077** | 18 | 1,051 |
| `l_sup_forearm_00` | 112 | **1,077** | 12 | 1,047 |
| `l_sup_forearm_01` | 90 | **1,077** | 11 | 1,022 |
| `l_sleeve` | 113 | **1,077** | **1,077** | 0 |
| `r_sup_upperarm_00` | 84 | **1,077** | 14 | 1,046 |
| `r_sup_upperarm_01` | 83 | **1,077** | 14 | 1,045 |
| `r_sup_elbow` | 82 | **1,077** | 15 | 1,023 |
| `r_sup_knee` | 10 | **1,077** | 17 | 1,047 |
| `r_sup_forearm_00` | 80 | **1,077** | 42 | 992 |
| `r_sup_forearm_01` | 56 | **1,077** | 42 | 1,017 |
| `r_sleeve` | 81 | **1,077** | **1,077** | 0 |

For comparison, in the same 1,077 clips the reference joints are mostly
**absent** from A: `pelvis` 17, `r_hand` 23, `l_hand` 18, `r_foot` 138,
`l_foot` 152, while `spine_02`, `head`, `r_forearm` and `r_upperarm` are
present in 1,076–1,077. So A is a per-clip selection, not "all bones".

**Meaning.** Every helper is allocated a rotation channel in every full-body
clip; the rolled sleeves are also allocated the second-list channel in every
clip. Presence of a channel is not proof that the values are non-constant, and
this check cannot separate a baked track from a channel that is later
overwritten. It does show that the clips are not missing the helpers.

## 2. Declaration trace

### Sources

| Source | Records containing a target name |
|---|---:|
| `pl/pl0000.md6` (text scene/network, 1,246,436 B) | 135: 12 `expression`, 116 `event`, 4 `prop`, 3 `tag` |
| `morpheme/.../pl0000.bmn` (coat outfit, 2,055 B) | 11 target-bearing `expression` records (12 expressions in total) |
| `.decl` payloads flagged with `pl0000` or `sebastian` | 2,263 unique payloads scanned; **247** contain a target name |

Target names searched: the 14 helpers plus `l/r_hand`, `l/r_forearm`,
`l/r_upperarm`, `l/r_shoulder`, `l/r_thigh`, `l/r_shin`. Whole enclosing brace
blocks are kept in `md6_refs.json` / `decl_refs.json`.

### 2.1 The `expressions` block in `pl0000.md6`

The whole block is 12 records. Field order is `scale`, `joint`, `joint_ref`:

| Line | scale | joint (helper) | joint_ref (input) | Stored parent |
|---:|---|---|---|---|
| 62207 | `( 0.3 0.5 )` | `r_sup_upperarm_00` | `r_upperarm` | `r_shoulder` |
| 62212 | `( -0.3 0 )` | `r_sup_upperarm_01` | `r_upperarm` | `r_upperarm` |
| 62217 | `( 0.5 0.5 )` | `r_sup_elbow` | `r_forearm` | `r_upperarm` |
| 62222 | `( 0.4 0 )` | `r_sup_forearm_00` | `r_hand` | `r_forearm` |
| 62227 | `( 0.7 0 )` | `r_sup_forearm_01` | `r_hand` | `r_forearm` |
| 62232 | `( 0.3 0.5 )` | `l_sup_upperarm_00` | `l_upperarm` | `l_shoulder` |
| 62237 | `( -0.3 0 )` | `l_sup_upperarm_01` | `l_upperarm` | `l_upperarm` |
| 62242 | `( 0.5 0.5 )` | `l_sup_elbow` | `l_forearm` | `l_upperarm` |
| 62247 | `( 0.4 0 )` | `l_sup_forearm_00` | `l_hand` | `l_forearm` |
| 62252 | `( 0.7 0 )` | `l_sup_forearm_01` | `l_hand` | `l_forearm` |
| 62257 | `( 0 0.5 )` | `r_sup_knee` | `r_shin` | `r_thigh` |
| 62262 | `( 0 0.5 )` | `l_sup_knee` | `l_shin` | `l_thigh` |

There is **no** expression record for `l_sleeve` or `r_sleeve`, and no facial
joint (`jaw`, eyes, brows, mouth, cheeks) in the block.

The coat-outfit `pl0000.bmn` repeats the ten arm records and `r_sup_knee`, but
replaces the left-knee record with `sup_spine_00 <- spine_00 ( 0.5 0.5 )`. Its
mesh is `pl0020_ng.md6mesh` (156 joints, which contains `sup_spine_00` and both
knees), so this is the coat variant, not the 161-joint body.

### 2.2 Event records (116 in `pl0000.md6`)

Every target-name occurrence in the `events` section is a `string` argument,
not an operation:

| Event | Records | Example field |
|---|---:|---|
| `ae_waterDepthProjectileImpactEffect` | 105 | `string "l_sup_knee"` / `"r_sup_knee"` |
| `ae_waterDepthVFX` | 11 | `string "l_sup_elbow"` / `"r_sup_elbow"` |

Whole representative record (`events > anim pl0000_410_010.bma > event ...`):

```text
event "ae_waterDepthProjectileImpactEffect" {
    frame 2
    row 2
    locked 0
    float 20.000000
    float 40.000000
    string "l_sup_knee"
    vec3 ( 0 0 0 )
    projectileImpactEffect "footsteps/player_middleliquid"
}
```

The other target names in the events section are the same shape: VFX attachment
points on `l/r_hand` and `l/r_sup_elbow`. There is no axis, rotation,
coefficient or input list in any event record. The `l/r_forearm`, `l/r_thigh`
and `l/r_shin` names occur in the prop records, not in events.

### 2.3 Prop records (7 in `pl0000.md6`)

| Record | Enclosing block | Whole record |
|---|---|---|
| `fx_grenade_sub` | `props > prop _info > tag` | `{ trans ( 0 0 0 ) rot ( 0 0 0 1 ) parent "r_forearm" }` |
| `holster_belt_left` (2 props) | `props > prop wp/wp0600.md6` / `wp5001` | `parent "l_thigh"` with translation/rotation |
| `pl0002` | `props > prop` | `tag "r_forearm" { parent "origin" }` |
| `pl0003` | `props > prop` | `tag "l_forearm" { parent "origin" }` |
| `pl0004` | `props > prop` | `tag "r_shin" { parent "origin" }` |
| `pl0005` | `props > prop` | `tag "l_shin" { parent "origin" }` |

These are attachment metadata (which joint a prop follows). They do not drive
the helper's own rotation.

### 2.4 Declarations

The 247 matching resources split as follows (the categories overlap; a text
declaration can carry an expression table and an event block):

| Payload kind | Resources | What the target names are |
|---|---:|---|
| Text declaration | 66 | 44 carry an `expressions` table; 3 carry `events` blocks; 23 carry `props` / `collidable` / `physics` blocks |
| `.md6mesh` bytes under a `.decl` name | 178 | the mesh's own length-prefixed joint-name table; no rule |
| Other binary | 3 | no `joint_ref`; no rule |

**Expression tables.** 44 text declarations contain 16 distinct tables
(plus the BMN, 17 total):

* **11** carry the player's same 12 records in the same order, with the same
  scales and refs. One of those resources,
  `generated/decls/particletng/_gamedata/pl/pl0000/pl0000_ph00b_foot_blood2.decl`,
  is a **byte-identical copy of `pl0000.md6`** (same SHA-256); the other ten are
  sound/cutscene/entity declarations that embed the same table.
* **15** are other characters' tables: a quadruped (`em8900`), a multi-arm
  creature (`em8500`), a tentacle enemy (`em0600`), and several humanoid NPCs.
  The player's body table is never extended with a new helper; the only
  Sebastian-side variant is `cut_1106_ige_01.decl`, which repeats the ten arm
  records and both knees and adds two `l/r_sup_thigh_00 <- thigh ( 0.8 0.8 )`
  records for a cutscene skeleton that is not the 161-joint body mesh.
* No declaration adds a record for `l_sleeve` / `r_sleeve`; their only
  declaration occurrences are the embedded mesh name tables.

**Event-shaped declarations.** 3 text resources contain 295 event blocks: 270
`ae_waterDepthProjectileImpactEffect`, 23 `ae_waterDepthVFX` and 2
`ae_addAttachment`. The first two are the same attachment-point strings as
`pl0000.md6`; `ae_addAttachment` is
`string "pl/pl1102.md6" string "r_forearm"`, also an attachment.

**Props / collidable / physics.** 23 text resources contain 67 such blocks:
prop tags (`ladder_l_hand`, `holster_belt_left`, `fx_grenade_sub`), rigid
collision capsules on limb bones (`collide r_thigh`, `collide l_forearm`, …)
and a few hand physics bodies. These reference joints as attachment or collision
anchors; none contains a rotation rule.

**Player declarations.** `generated/decls/md6def/pl/pl0000.md6.decl` and
`generated/decls/entitydef/player.decl` do not contain any of the target joint
names; the model declaration points at the mesh/morpheme asset, and the joint
names live in `pl/pl0000.md6` and the payloads above.

## 3. What kind of data are these records?

| Record class | Facial-expression data? | Limb/helper driver? | Why |
|---|---|---|---|
| `expressions` block in `pl0000.md6` | **No** | **Yes** | Every `joint` is a `sup_*` limb helper; every `joint_ref` is the limb bone it sits on; the scales are small fractions including negatives; no face joint appears. |
| Coat `pl0000.bmn` | No | Yes | Same shape, one `sup_spine_00`, one knee, no face joint. |
| Other-character `expressions` tables | No | Yes | Quadruped, multi-arm and tentacle skeletons show the same `helper <- limb_ref` mechanism with different scales. |
| Event `string "l_sup_knee"` | No | No — attachment | The string is the VFX attach point; the event has no rotation/axis. |
| `props` / `tags` | No | No — attachment | Prop parent metadata. |
| `collidable` / `physics` | No | No — collision | Capsule/body anchors on limb joints. |
| Embedded `.md6mesh` name tables | No | No — names only | A joint-name string table with no operation. |

The `expressions` records are therefore **not** facial-expression data despite
the section name. They are a limb-helper retarget table. The same mechanism is
used by other characters, which is why the section is shared and why copies
appear in unrelated sound/cutscene declarations.

### What the `scale` pair most likely means

The file names no axes; it gives only two numbers per record. Across the 17
tables the pattern is consistent with **(twist share, swing/bend share)** of the
reference joint's change from bind, in the reference joint's own frame:

* forearm helpers are always `(x, 0)` with `x = 0.4, 0.5, 0.6` or `0.9` — hand
  twist only, no wrist bend;
* knee helpers are always `(0, y)` with `y = 0.5` or `0.6` — shin bend only, no
  twist;
* elbow helpers are `(0.5, 0.5)`; thigh helpers `(0.8, 0.8)`; upper-arm helpers
  `(0.3, 0.5)` or `(0.5, 0.5)`.

That is also the rule the hand-tuned retarget arrived at from the deformation
tests (forearm twist shares, no wrist-bend swing on the helpers). The exact
runtime operation — which local frame, whether the delta is applied before or
after the helper's bind orientation, and the integration order — is **inferred,
not proven**. No code was read.

## 4. Per-helper status

| Helper | Stored parent | Expression record | A / B channels (of 1,077) | Status | Evidence |
|---|---|---|---|---:|---|
| `l_sup_upperarm_00` | `l_shoulder` | `(0.3 0.5)` ← `l_upperarm` | 1077 / 12 | **(b)** | Explicit record; rotation channel in every full clip; scale pair matches twist 0.3 + swing 0.5 |
| `l_sup_upperarm_01` | `l_upperarm` | `(-0.3 0)` ← `l_upperarm` | 1077 / 12 | **(b)** | Explicit record; counter-twist −0.3, no swing |
| `l_sup_elbow` | `l_upperarm` | `(0.5 0.5)` ← `l_forearm` | 1077 / 13 | **(b)** | Explicit record; half forearm twist + half bend at the elbow |
| `l_sup_knee` | `l_thigh` | `(0 0.5)` ← `l_shin` | 1077 / 18 | **(b)** | Explicit record; shin bend only, half |
| `l_sup_forearm_00` | `l_forearm` | `(0.4 0)` ← `l_hand` | 1077 / 12 | **(b)** | Explicit record; 40 % of hand twist, no wrist bend |
| `l_sup_forearm_01` | `l_forearm` | `(0.7 0)` ← `l_hand` | 1077 / 11 | **(b)** | Explicit record; 70 % of hand twist, no wrist bend |
| `l_sleeve` | `l_forearm` | none | 1077 / **1077** | **(a)** | Own rotation and second-list channels in every clip; stored parent is the forearm, so FK already carries it; no rule record |
| `r_sup_upperarm_00` | `r_shoulder` | `(0.3 0.5)` ← `r_upperarm` | 1077 / 14 | **(b)** | as left |
| `r_sup_upperarm_01` | `r_upperarm` | `(-0.3 0)` ← `r_upperarm` | 1077 / 14 | **(b)** | as left |
| `r_sup_elbow` | `r_upperarm` | `(0.5 0.5)` ← `r_forearm` | 1077 / 15 | **(b)** | as left |
| `r_sup_knee` | `r_thigh` | `(0 0.5)` ← `r_shin` | 1077 / 17 | **(b)** | as left |
| `r_sup_forearm_00` | `r_forearm` | `(0.4 0)` ← `r_hand` | 1077 / 42 | **(b)** | as left |
| `r_sup_forearm_01` | `r_forearm` | `(0.7 0)` ← `r_hand` | 1077 / 42 | **(b)** | as left |
| `r_sleeve` | `r_forearm` | none | 1077 / **1077** | **(a)** | as left |

`(b)` here means "explicit rule record found; operation inferred as fractional
twist/bend inheritance". It is stronger than a bare joint reference but is not
yet a byte-level proof of the runtime operation. `(a)` for the sleeves is the
"own animation track" case; there is no rule record.

## 5. Checkpoint 2 — implementation and validation

### 5.1 Parser and rule

`scripts/helper_rules.py` parses the `expressions` block from any text asset and
returns `(helper, joint_ref, s0, s1)`. It never hard-codes the numbers. Both
tables parse:

| Table | Source | Mesh declared | Records |
|---|---|---|---:|
| body | `pl/pl0000.md6` | `pl0000_ng.md6mesh` | 12 |
| coat | `morpheme/.../pl0000.bmn` | `pl0020_ng.md6mesh` | 12 (`sup_spine_00` replaces the left knee) |

`python scripts/helper_rules.py` writes `config.WORK/rig/helper_rules.json`;
the retarget loads the tables directly and the viewer fetches the staged JSON.

The implemented rule is the one in the brief:

```text
helper_local = bind_local(h) . Q
Q            = C . delta . C^T
C            = R_h_bind^T . R_parent(f)_bind
delta        = L_f(t) . L_f_bind^T          (in f's parent frame)
Q            = twist^s0 . swing^s1          (default `tw_sw`)
```

`twist` is about the bone that ends at `joint_ref` (parent(f) → f); this is the
forearm axis for `joint_ref = hand`, which is why the wrist test gives the
expected 36°/63°. The helper's bind translation is left unchanged: in the
stored hierarchy each reference origin is a fixed local offset from the
helper's parent, so no position correction is needed.

The alternative coefficient order (`s0 = swing`) was tested. It fails the two
explicit behavioural checks:

| Pose | Proposed (s0=twist) | Alternative (s0=swing) | Expected |
|---|---|---|---|
| knee 60° | `l/r_sup_knee` **30°** | **0°** | ~30° |
| wrist twist 90° | `sup_forearm_00` **36°**, `_01` **63°** | **0°, 0°** | 36°, 63° |
| elbow 60° | `sup_elbow` 30° | 30° | ~30° (both coefficients are 0.5) |

The proposed mapping is therefore used. The composition order (`tw_sw` vs
`sw_tw`) is identical on the pure twist/bend tests; `tw_sw` is kept because it
is the brief's literal `twist^s0 . swing^s1` order, and the dance difference
between the two orders is negligible (p99 1.509 vs 1.506; >1.25 74,922 vs
74,558).

### 5.2 Static checks on `out/sebastian_rigged_stored.glb`

`python scripts/check_helper_rules.py` poses the stored GLB with local hinge
axes and compares the data rule against the old FOLLOW/TWIST stand-ins. It
renders `renders/helper_rules/<pose>_{front,threeq}.png` (data rule on the left,
old stand-ins on the right) and writes `metrics.json`.

| Pose | Helper turn, data / old | Peak stretch, data / old | Edges >1.25, data / old | Sleeve peak, data / old | New–old skin delta max |
|---|---|---|---:|---:|---:|
| bind | 0 / 0 | 1.00 / 1.00 | 0 / 0 | 1.00 / 1.00 | 0 |
| elbow 60° | `sup_elbow` 30° / 60° | 2.27 / 2.16 | 210 / 214 | 1.41 / 1.40 | 0.0088 |
| knee 60° | `sup_knee` 30° / 60° | 2.66 / 3.27 | 110 / 200 | 1.00 / 1.00 | 0.0187 |
| wrist twist 90° | `sup_forearm_00` 36° / 54°, `_01` 63° / 72° | 5.60 / 8.05 | 562 / 620 | 1.00 / 1.00 | 0.0075 |
| upper-arm raise 90° | `sup_upperarm_00` 45° / 90°; `_01` inherits 90° | 7.87 / 13.48 | 691 / 1,429 | **1.00 / 4.80** | 0.0842 |
| upper-arm twist 60° | `sup_upperarm_00` 18° / 60°; `_01` world 42° / 60° | 6.84 / 6.16 | 548 / 1,342 | **1.00 / 3.06** | 0.0383 |

The data rule turns the helpers by the parsed fractions, leaves the bind pose
bit-identical, removes the torn-sleeve peak in the two upper-arm tests and
greatly reduces the number of >1.25 edges. The elbow peak is marginally higher
(2.27 vs 2.16, 210 vs 214 edges) and the upper-arm-twist peak is higher, but the
sleeve and edge-count numbers are substantially better. Peak values are
dominated by a few near-degenerate edges; the counts and p99 are the stable
statistics.

### 5.3 Retarget and viewer

`scripts/retarget_bvh.py` now loads the parsed table and replaces the old
FOLLOW/TWIST blocks with the rule above. `HOLD` remains for the sleeves (no
expression record; they are direct children of the forearm in the stored
hierarchy). The bake prints `helper table: 13 parsed rules, 12 applied to this
rig` (the coat-only `sup_spine_00` is not in the body mesh).

`viewer/index.html` fetches `helper_rules.json`, builds the same bind-frame
constants once, and applies the same quaternion rule after every preset or
joint-slider change. `build_viewer.py` stages the file. The `arms raised 90°`
preset was added for the upper-arm test. Browser check: wrist preset gives
35.999°/62.999°, arms-raised gives `sup_upperarm_00` 44.998° and `_01` 0.399°
extra, with no console errors.

Dance re-bake, 40 frames sampled from each of `dance` and `dance_inplace`
(the two clips differ only in pelvis translation):

| Metric | Data rule | Old FOLLOW/TWIST |
|---|---:|---:|
| new–old skin delta max / p99 | 0.03534 / 0.00614 | — |
| new–old moved vertices per frame (mean) | 3,573.1 | — |
| overall stretch max / p99 | 16.740 / **1.509** | 16.740 / 1.555 |
| edges >1.25, summed over samples | **74,922** | 81,693 |
| helper-region stretch max / p99 | 11.74 / **1.87** | 9.65 / 2.05 |
| sleeve stretch max / p99 | 1.68 / 1.00 | 1.60 / 1.00 |
| sleeve rigid-follow max | 0.0524 | 0.0524 |

The 16.740 overall peak is the same near-degenerate edge in both bakes. The
data rule lowers the overall p99, the helper p99 and the >1.25 edge count; the
helper **max** is higher on a few outliers, and the sleeve peak is 0.08 higher.
The new–old difference moves 3,573 of 48,093 vertices per frame on average; the
static region counts show the affected skin is helper- and sleeve-weighted. The
final `out/sebastian_dance.glb` is the data-rule bake; the previous bake is
kept in `helper_drivers/sebastian_dance_old.glb` for the comparison.

### 5.4 Dance helper peak, and the 13/12 rule count

The helper-region maximum **11.738** is at **frame 585** (30 fps), on the
**body skin, primitive 1**, edge between vertices **805 and 806**; both
endpoints are dominated by **`l_sup_upperarm_00`**. The bind edge is only
**0.00091** glTF units long (a near-degenerate seam edge near the bind
position `(0.0073, 0.5759, -0.0781)`). The same edge is the maximum at frame
1218 (11.218) and frame 1900 (11.100).

It is a **pattern, not a single spike**: across the 40 sampled frames, the
helper-region maximum is above 2 in **39**, above 5 in **18** and above 10 in
**7**. The top values are all the same short `l_sup_upperarm_00` edge; the
large ratio is the short bind length, not a large absolute displacement.

The bake prints **13 parsed rules, 12 applied** because the retarget merges the
two parsed tables by helper name and then applies only rules whose joints exist
in the loaded rig. Body and coat each have 12 records; they share 11, the body
adds `l_sup_knee`, and the coat adds `sup_spine_00`. That union is 13.
`sup_spine_00` belongs to the 156-joint `pl0020` coat mesh and is not a node in
the 161-joint body GLB, so it is the one skipped record; `l_sup_knee` exists in
the body and is applied. The coat table also omits the left-knee record, but
the body table supplies it.

## 6. Executable

Items 1–3 found usable data, so no executable analysis is proposed as the next
step and none was started. If the exact `scale` operation later has to be
proven, a read-only static analysis would use `pefile` (already in the venv) for
sections/imports and `capstone` (pip into the venv) for the parser, starting
from the ASCII strings `joint_ref`, `expression`, `scale`, `sup_upperarm`,
`sup_forearm`, `sup_knee` and following references to the parser. That would not
run, inject into, or capture memory from `EvilWithin.exe`.

## 7. Limits and leftovers

* No `.bma` payload was decoded; channel-list membership says the helper has a
  channel, not that its values vary.
* The `scale` operation is inferred from 17 tables and the known deformation
  behaviour; the axis names and composition order are not in the file. The
  implementation is now the accepted working rule, not a byte-level proof.
* The rule is applied as a local rotation only. Its parent assumptions match
  the stored hierarchy (helper parent is the reference or the reference's
  parent). For the older inferred comparison hierarchy, where helpers hang off
  the hand/forearm differently, the old bind-placement correction would still
  be needed; `retarget_bvh.py` targets the stored hierarchy by default.
* The 117/105/97/70-slot clips are partial/cinematic skeletons; helper slots
  outside their range are absent by construction and their A membership is not
  100 %. They are reported in `channel_scan.json`, not used for the rule.
* The 16-byte `\x18LMB` stub is shared by 12 `.bma` and several camera entries;
  it has no channel data.
* `generated/decls/particletng/_gamedata/pl/pl0000/pl0000_ph00b_foot_blood2.decl`
  is byte-identical to `pl/pl0000.md6`; it is one payload under two names, not a
  second rule.
* Leftovers in `dump\characters\helper_drivers\` (all git-ignored): the JSON
  outputs, `channel_scan_stdout.txt`, `trace_stdout.txt`,
  `rule_check_stdout.txt`, `dance_compare_stdout.txt`, `retarget_stdout.txt`,
  `pl0000.md6`, `pl0000.bmn`, `sample_pl0010.md6anim`, the previous bake
  `sebastian_dance_old.glb`, the scratch `_analyze.py` / `_probe_rule.py`, and
  the `renders\helper_rules\` images/metrics. The work-folder `out\` also has
  the intermediate `sebastian_dance_new.glb` and `sebastian_dance_twsw.glb`
  (the latter is byte-identical to the final `sebastian_dance.glb`). No file was
  deleted.
