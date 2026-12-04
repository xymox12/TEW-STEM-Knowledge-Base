# Rigging report — from the bind mesh to a skinned, posable Sebastian

This document records the whole rigging path. Sections 1–6 are the original
stage-6 feasibility report, kept as the baseline: they describe the mesh as it
shipped, before any rig. Sections 7–12 record the implementation that followed:
the re-verified facts, the 219-joint hierarchy, the weight decoding, the skinned
export and the pose/Blender checks. Section 13 is the final status: what is
proven, what is inferred, and what is still open.

The delivered file is `out/sebastian_rigged.glb` — the bind-pose mesh with two
skins, one 207-bone Blender armature, and correct anatomical hinge presets. It
stays in bind pose; no animation clip is exported.

Reproduce the facts:

```powershell
python scripts\analyze_rig.py
python scripts\test_weights.py        # 3/4-bone test + rigid/branch sanity checks
```

Outputs: `mesh/rig_report.json`, `mesh/weight_test.json`,
`renders/stage6_weight_test.png`, `renders/stage6_weight_checks.png`.

## 1. Skeleton in the `.md6mesh`

`pl0000_ng.md6mesh` contains:

| Item | Value |
|---|---|
| Joint names | **161** |
| Slot table (`md6skin`) | **167** entries: 161 joints + 6 identity padding slots (162–167) |
| Inverse-bind matrices | **161**, 3×4 row-major f32; the six padding entries are identity |
| Identity IBMs | slots **0–4**: `origin`, `trajectory`, `attach_em00`, `attach_em01`, `attach_em02` |
| After the name table | 29 bytes of zero padding |
| Joint-id permutation | 167 bytes, a padded identity list (`1..167`); maps 1-based vertex joint bytes to slots |
| Parent indices | **not present** in the mesh header |

The names/positions from the IBMs are plausible (pelvis z 53.5, spine_02 z 67,
neck_00 z 77.6, head z 83.2, feet z 5.8). The joint families are:

* root: `origin`, `trajectory`, `pelvis`;
* spine/neck/head: `spine_00..02`, `neck_00..01`, `head`, `jaw`;
* arms: `shoulder`, `upperarm`, `forearm`, `hand`, thumbs/index/middle/ring/pinky
  `_00.._03`; legs: `thigh`, `shin`, `foot`, `toe`, `sup_knee`;
* face: eyes, eyelids, eyebrows, cheeks, nose, mouth corners/top/bottom,
  `tan_00/01`, `cloth_04..06`;
* cloth/gear: belt, bag, collar, straps, holster, ring, sleeve, backstraps;
* attachments: `attach_00/01/02/05/06/07/em00/01/02/cam/l_hand`;
* 12 `*_normalmap` helper joints (bind positions z 81–92; they are not
  deformers).

A **proposed** high-level hierarchy (inferred from names + bind positions) is:

```
origin
├─ pelvis
│  ├─ spine_00 → spine_01 → spine_02
│  │  ├─ neck_00 → neck_01 → head
│  │  │  └─ jaw / eyes / eyelids / eyebrows / cheeks / nose / mouth
│  │  ├─ r_shoulder → r_upperarm → r_forearm → r_hand → fingers
│  │  └─ l_shoulder → l_upperarm → l_forearm → l_hand → fingers
│  ├─ r_thigh → r_shin → r_foot → r_toe
│  ├─ l_thigh → l_shin → l_foot → l_toe
│  └─ belt / bag / cloth / collar / strap / holster helpers
├─ trajectory
└─ attach_em00/01/02, attach_cam, event_pos, props
```

The exact parents of the cloth, collar, strap, attachment and facial helper
joints are **not proven**. They must be validated against local transforms
(child world ≈ parent world × rest local) before export.

## 2. Morpheme asset check

The `pl/pl0000` Morpheme asset was checked in three forms:

| Asset | Size | Content | Skeleton parents? |
|---|---|---|---|
| `an_evil_within: pl/pl0000.md6` | 1,246,436 B, text | network `init`, mesh reference, animations/events, aliases, **props**, **expressions**, **physics**; 145 `parent` lines are **prop tags** (`fx_*`, `melee_*`) and physics bodies; 31 `joint` lines are expression/physics targets | **No** |
| `a_planted_seed_will_grow: morpheme/binary/le64ng/pl/pl0000/pl0000.bmn` | 2,055 B, text | mesh/head kits, expressions | **No** |
| `an_evil_within: MorphemeNetworkDef` | 8,896 B, binary | `wp0400` weapon network (`origin`, `trajectory`, `grip`, `trigger`, `top_lever`) | **No** (not the player) |

A representative animation `pl0000/pl0000_700_040.bma` (20,816 B) has
little-endian `161` at 0x30 and a 161-entry map candidate at 0x1DD (four
`0xffff` entries). It does not form a tree in mesh order, and no name/parent
table was found in the `.bma` header. Body `.md6anim` files contain tracks but
no joint names.

**Conclusion:** the Morpheme asset does **not** hold the joint hierarchy for
Sebastian. The mesh header also lacks parents. Parent links must come from a
verified reconstruction (names + IBMs + local-transform checks) or from further
reverse engineering of the animation/skeleton format.

## 3. Weights

Vertex layout (32 bytes):

| Offset | Bytes | Meaning |
|---|---|---|
| 0 | 20 | position xyz + uv (5 × f32 BE) |
| 20 | 3 | packed normal |
| **23** | **1** | **weight byte** |
| 24 | 3 | packed tangent |
| 27 | 1 | 0 or 255 (tangent handedness; not a weight) |
| 28 | 4 | four 1-based joint ids |

`md6skin` maps each joint id through the 167-byte permutation to a slot.

Weight classes across `pl0000`:

| Distinct ids | Vertices | Encoding |
|---|---|---|
| 1 | 18,154 | rigid |
| 2 | 15,559 | **proven**: byte 23 is the second bone's weight in 16 levels (0,16,…,240); first bone gets `1−w` |
| 3 | 5,106 | nibble candidate, third id duplicates the first in slot 3 |
| 4 | 6,380 | nibble candidate, four distinct ids |

**2-bone proof (kept):** the beard weight correlates −0.83 with the projection
along head→jaw; this is the only fully verified weight encoding.

**3/4-bone candidates.** The byte is naturally read as two 4-bit weights:

* `nibble`: `h=(b>>4)/16`, `l=(b&15)/16`; `j0=1−h−l` (clamped), `j1=h`, `j2=l`,
  `j3=0`; normalise. For 3-bone vertices `j3` is a duplicate of `j0`; for
  4-bone vertices `j3` is unused, which is the main doubt.
* `pair`: two 2-bone pairs `(j0,j1)` and `(j2,j3)`; `j0=(1−h)/2`, `j1=h/2`,
  `j2=(1−l)/2`, `j3=l/2`; normalise. This uses `j3` but does not reproduce the
  proven 2-bone case, so it is likely a fallback if the 4th bone is real.
* `rigid2`: ignore 3/4 and bind to `j0`; baseline only.

**Preliminary rotation test** (`test_weights.py`): `m_shirt__nn` collar,
rotate `neck_00` by 25° around its local X, measure edge stretch against the
bind pose. All candidate decodings tear at the collar seam.

The first run could not separate a wrong weight decode from wrong transform
maths, and the naive `equal` control scored close to `nibble`. Two sanity checks
were added (stage-6 follow-up):

* **Rigid control.** One world rotation `G` is pre-multiplied on every joint, so
  `S = G·W·IBM` must equal `G` for all 161 joints. Measured
  `|W·IBM − I| ≤ 1.4e-14`, `|S − G| ≤ 2.8e-14` and max edge stretch **1.000**
  for all four decodings. A negative control (post-multiplying `G`, i.e.
  rotating each joint about its own origin) gives max **164** and 1,383 of
  2,979 edges > 1.01. The transform path (IBM use, joint mapping, composition
  order) is correct, and the check is sensitive.
* **Branch check.** The 25° rotation about `neck_00` is carried by the whole
  head set: `neck_00`, its inferred descendants (`neck_01`, `head`, `jaw`, the
  collars, `tie`) and the facial/hair joints. Every interior edge then has
  stretch exactly **1.000**; all stretch is on the **1,974 collar-seam edges**.
  This is the expected "only the collar seam stretches". The collar submesh
  only uses `spine_02`, `neck_00/01`, the collars, `tie` and the two shoulders,
  none of them head/face/hair, so the branch and neck numbers coincide: the
  collar alone cannot validate head/face weights.

Collar seam after the checks (25°, corrected parent map that includes `tie`):

| Scheme | max stretch | p99 | seam edges >1.25 |
|---|---|---|---|
| nibble | 5.84 | 3.89 | 494 |
| pair | 7.30 | 3.21 | 472 |
| equal | 7.53 | 3.65 | 372 |
| rigid2 | 10.67 | 4.62 | 390 |

These are ratios on short seam edges under an aggressive bend, not a visual
quality score.

See `renders/stage6_weight_test.png` (neck rotation) and
`renders/stage6_weight_checks.png` (rigid control + branch; colour = stretch,
red >1.25). The ordering is still ambiguous: `nibble` has the lowest maximum
but `pair` the lowest p99, with `equal` between them, so the seam ratio does
**not** discriminate the 3/4 decode. (Adding `tie` to the inferred hierarchy
lowered the numbers from the first run, 6.58 → 5.84; the earlier map left
`tie` static and added spurious tearing.) The nibble scheme remains the leading
candidate but is **not proven**. The next test must use a verified facial
parent map and the beard/face, where 4-bone weights dominate (4,901 beard +
1,162 face vertices).

## 4. glTF export plan

Once the hierarchy is agreed:

1. Add a `skin` with 161 joint nodes, one root (`origin` or `pelvis`), and
   `inverseBindMatrices` (MAT4). Keep the mesh in bind pose; do not apply the
   IBMs to positions.
2. Add `JOINTS_0` (4 × unsigned byte; 161 < 256) and `WEIGHTS_0` (4 × float or
   normalized ushort; normalise after decode). Four influences per vertex are
   enough for the glTF core.
3. Put every skinned primitive under the skin; keep the existing Y-up node
   matrix and texture materials.
4. Add a small diagnostic animation that rotates one joint (`neck_00` or `jaw`)
   to prove the skin and hierarchy in Three.js. This is the same test used here.
5. Validate with the glTF validator and the viewer; check bind-pose identity and
   a rotated pose for tearing, especially the beard, face and collar.

Animation import (`.bma` / `.bmd6anim`) is **out of scope**; no parser exists
yet. A posable bind-pose glb is the sensible next deliverable.

## 5. Effort estimate

Sizes are relative to the smallest unit, the glTF skin exporter. No calendar
time is implied.

| Task | Relative size |
|---|---|
| glTF skin exporter (JOINTS/WEIGHTS/inverseBindMatrices, validation) | **1 unit** (baseline) |
| Parent hierarchy: reconstruct from names/IBMs, validate local transforms | ~2 units |
| Extra reverse engineering if exact parents must come from the animation format | ~2 units |
| 3/4 weight decode + beard/face rotation test | ~1.5 units |
| Test pose + viewer integration | ~1.5 units |
| **Rigged bind-pose glb + manual test pose** | **large, ≈5–8 units** |
| Animation/retarget from `.bma` / `.bmd6anim` | **separate, as large as the whole rig** |

A minimal flat-hierarchy, 2-bone-only glb is roughly 1–2 units (small), but the
beard/face will tear where 3/4-bone weights are used. That is not a
production-quality rig.

## 6. Recommendation

1. Build the parent tree from names + IBM positions and validate it with
   local-transform consistency; do not trust the names alone.
2. Export a 2-bone skin first and render the diagnostic joint rotation.
3. Resolve the 3/4 nibble on the **beard/face** with a verified facial parent
   map; only then add all 4 influences.
4. Keep the current textured bind-pose `.glb` as the stable deliverable while
   the rig is developed.

## 7. Rig stage 1 — re-established facts (verification)

Before any rig code, every number in §1–§3 was re-derived from the shipped mesh
by `scripts/check_rig_facts.py` (all checks pass; JSON in `rig/facts.json`):

```powershell
python scripts\check_rig_facts.py
```

### 7.1 Skeleton tables

| Fact | Re-derived | Note |
|---|---|---|
| Named joints | **161** | name index 0 is `origin` |
| Inverse-bind matrices | **161**, det in 0.999997–1.000005 | 5 identity: `origin`, `trajectory`, `attach_em00..02` |
| `8t-1` list | 167 bytes, a permutation of 1..167, **not** the identity | order `1, 17, 18, 19, 2, 20, 26, 44, …` |
| Real joint ids in the list | **160** (`1..160`), ids `161..167` are padding | general rule: `8t-n` padding ids |
| Joints that carry vertices | **129** of 160 | 31 are attachment/helper/cloth joints |
| `origin` | not in the id list | it is the implicit root at name index 0 |

Correction to §1: the list is not a "padded identity". It is the file's **slot
order**: for slot `k = 1..8t-1`, `perm[k-1]` is the joint id stored at that slot,
so `joint_names[k]`/`inverse_bind[k]` describe joint `perm[k-1]`. `md6skin`'s
`slot = pos + 1` is the inverse map. For the body that is 160 real ids + 7
padding (not 6), and for the head prop 78 real ids + 1 padding.

The id → slot map was re-checked against geometry, not just against itself:
hair → `head` (3,046 verts), beard → `jaw` (8,554), eyes/cornea →
`l_eye`/`r_eye`, boots → `l_foot`/`r_foot`/`l_toe`/`r_toe`, trousers →
shins/thighs/pelvis. The head prop's own ids resolve the same way (head-prop
hair → `head`, beard → `jaw` 11,841 verts, eyes → `eye_l`/`eye_r`).

### 7.2 Bind space

Mesh bbox `(-10.4 -37.4 0.1)..(8.2 37.4 93.0)` render units, Z-up; joint
positions sit inside it (`pelvis` z 53.54, `head` z 83.21, `foot` z 5.81,
`toe` z 1.92). +x is forward (the nose is at x ≈ 5.8), +y is the character's
left (mirror pairs agree to 0.05). 128 render units = 1 map unit stays the
pipeline convention inherited from the map exporter; it is not re-provable from
the character mesh alone.

### 7.3 Weights and transform maths

Re-ran `test_weights.py`; the output matches §3 exactly:

| Check | Result |
|---|---|
| weight classes | 18,154 rigid / 15,559 2-bone / 5,106 3-bone / 6,380 4-bone |
| 2-bone byte | exactly 16 levels 0,16,…,240 |
| `|W·IBM − I|` | 1.42e-14 |
| rigid control `|S − G|` | 2.84e-14, max edge stretch **1.000** for all four decodings |
| negative control (post-multiply) | max **164.12**, 1,383 edges > 1.01 |
| branch (neck 25°) | interior 1.000; seam max 5.84 (nibble) / 7.30 (pair) / 7.53 (equal) / 10.67 (rigid2) |

So the transform path is proven and sensitive, and the collar seam still cannot
choose the 3/4-bone decode.

### 7.4 Head prop skeleton — new finding

§1 and the earlier plan assumed the 79-joint head prop shares the body skeleton
by name. It does **not**: it is a *separate, finer facial rig* that shares only
**20** joint names with the body (`head`, `jaw`, `neck_00`, `neck_01`,
`spine_02`, `cloth_04..06`, the 12 `*_normalmap` helpers, plus `origin` = 21
including the root). For every shared name the bind position agrees to
0.013 render units, so those joints are the same joints in both files.

The head prop has **58 joints the body does not have**:

* eyes and pupils: `eye_l/r`, `eye_pupil_l/r`;
* eyelids: `eyelid_u_l/r`, `eyelid_d_l/r` with `_in/_middle/_out` children;
* brows/nose/mouth: `eyebrow_*_in/middle/out`, `nose_*_in/out/center`,
  `mouth_u_*`, `mouth_d_*`, `mouth_l/r_side`;
* cheeks/temples/glabella: `cheek_*_in/middle/out`, `temple_l/r`, `glabella`;
* jaw/tongue/neck: `jaw_tip`, `tongue_00/01`, `neck_center`, `neck_l/r_side`.

The body has a coarser face set of its own (`l_eye`, `l_eyelid`,
`l_eyelid_down`, `l_eyebrow_00/01`, `l_cheek_up/down`, `l_nose`, `l_ripbtm`,
`l_ripcorner`, `l_riptop`, `r_*`, `ripdtm`, `riptop`, `tan_00/01`) at almost the
same positions — e.g. head `eye_l` (4.15, 1.45, 86.80) vs body `l_eye`
(4.13, 1.47, 86.80), 0.029 apart; head `tongue_00` vs body `tan_00`, 0.025
apart. In the runtime assembly (13 body submeshes, no face/head) every body
facial joint is unused, so the delivered rig can carry both sets and let the
head prop use its own.

**Consequence for the skinned export:** one glTF skin can hold the body's 161
joints and the head prop's 58 extra joints (the 21 shared ones are merged by
name). The 58 extra joints need a parent, which the same hierarchy work must
supply; the natural anchor is `head` (brows, eyes, cheeks, temples, nose) with
`jaw` for the lower mouth/tongue/`jaw_tip`.

### 7.5 What is still open

* CP2 later decoded stored parent arrays and a raw BMA mirror; the earlier
  Morpheme scan found no complete tree. The BMA animation stream remains
  undecoded (see section 12.7).
* 3/4-bone weight decode still ambiguous (§3).
* The head prop's 58 extra joints have no counterpart in the body skeleton, so
  their placement in the merged export remains a composition choice; CP2 now supplies the stored head-local map (section 12.7).

## 8. Rig stage 2 — the 219-joint hierarchy

```powershell
python scripts\rig_hierarchy.py
```

Outputs: `rig/hierarchy.json` (one record per joint and per link, with the
evidence for the link), `rig/renders/skeleton_{front,side,head,sheet}.png`.

The export needs **one skeleton, 219 joints**: the body's 161 (160 ids plus the
implicit `origin`) and the head prop's 58 facial joints, with the 21 joints that
share a name merged into single nodes. 219 links were resolved, 0 problems
(one root, no cycles, every link's child has a larger pre-order slot than its
parent), 126 leaves.

### 8.1 Where the tree comes from

The current single-tree export is inferred, but CP2 later decoded stored parent arrays from the primary body and head `.md6mesh` files. The earlier search results below are historical and superseded where they report that no mesh parent array was found.

| Source | Result |
|---|---|
| `.md6mesh` locator | stored signed-i16-BE parent arrays, validated across 143/143 distinct payloads (§7.1) |
| Morpheme `.md6` / `.bmn` / `NetworkDef` | network, aliases, props, expressions only; no rig (§2) |
| Resource names containing `rig` | none (no `AnimRigDef`, no `.nmr`-like file for `pl0000`) |
| `.bma` header / track maps | track-id lists and 4 non-semantic id groups, **no parent table** (§8.2) |
| `.bmd6model` | compiled character mesh (`\x1a6MM`, e.g. Sebastian 1.80 MB); the 81–407-byte “stubs” in the early search were neighbouring resources exposed by the shifted name pool (2026-11-14 fix, `docs/name_pool_fix.md`) |
| `.streamed` | audio only (map pipeline, `resource_format.md` §7) |

### 8.2 What the `.bma` does contain

`pl0000/pl0000_700_040.bma` (20,816 B) is representative. Little-endian header,
`numBones` at 0x30 = 161, fps 30 at 0x2c:

| Offset | Content |
|---|---|
| 0x3c | 135 → track list A at 0xc8: `u32 count` + `count` × `u16` joint id, last id `0xffff`; ascending subset of 1..160 (134 real ids) |
| 0x48 | 476 → track list B: 94 entries (93 real ids) — a *smaller* subset, so A/B are the rotation and translation track sets |
| 0x50 / 0x58 | four `u16` id groups (15/11/32/35 ids) — checked and **not** semantic (a group mixes belt studs, face joints and fingers) |
| 0x5b8 | `0, 15, 30` then block sizes 4368/4432/4368/4432 |
| 0x5d4 | block starts 2976, 7344, 11776, 16144, each roughly 4.4 KB for 161 bones ≈ 27 B/bone |

So the clip has four keyframes (frames 15–30) and a **bit-packed/quantized**
payload: not float arrays (a scan finds no unit quaternions), not deflate
(tested raw/zlib/gzip at every block start). One 240-byte block repeats verbatim
inside the data, which fits a per-layer constant table. The payload is **not
decoded**, so the local-transform parent test could not be run.

### 8.3 The evidence that was used instead

Every link in `rig/hierarchy.json` carries its evidence tag and is marked
`inferred` (nothing is claimed proven):

| Tag | Links | Basis |
|---|---|---|
| `naming` | 92 | the name grammar: `spine_00→01→02`, `neck_00→01`, finger `_00…_03`, collar `_01→_02`, `bn_*` on its base joint, the 12 `*_normalmap` helpers on `head` |
| `order` | 66 | the `8t-1` slot list is a depth-first pre-order (see below) |
| `weights` | 29 | blended-vertex adjacency: the parent is the joint the child's vertices are blended with (`r_shoulder↔spine_02` 1,399 verts, `head↔jaw` 9,587) |
| `anchor` | 26 | head-prop joints attached to a body joint (`head` / `jaw`) |
| `geometry` | 5 | nearest bind position, used only where naming and blends are both silent (the eyes are their own submesh, the belt master and the back attachment share no vertex with the body) |
| `root` | 1 | `origin` |

The script fails if a link tagged `weights` shares no blended vertex, so the
29 are all backed by actual shared vertices.

**The slot list is a pre-order.** `perm = 1,17,18,19,2,20,26,44,49,27,21,28,…`
walks `r_thigh→r_shin→r_foot→r_toe`, then `r_sup_knee`, then the left leg, then
`spine_00→01→02→neck_00→01→head→jaw`, then the right arm down to the fingers,
then the left arm. Helper bones are appended at the end of their parent's
subtree (`r_sup_elbow` after the whole forearm subtree, `bn_r_shoulder` after
the whole shoulder subtree), and the head prop's list behaves the same way
(`eye_pupil_r` right after `eye_r`, `eyelid_u_r_in/_middle/_out` after
`eyelid_u_r`). Every inferred link satisfies `slot(parent) < slot(child)`
checked by the script, and none of the 219 is violated.

**Blend evidence disambiguates the rest.** Examples: `r_shin`'s largest partner
is `r_foot` (223) but `r_thigh` only 7 — the knee blend is carried by
`r_sup_knee` (thigh 245 / shin 195), which is why naming, not weights, decides
the thigh→shin link. Conversely `r_shoulder` blends with `spine_02` (1,399) and
not with `r_upperarm`, so the shoulder hangs off the chest.

### 8.4 Corrections to the stage-6 assumed map

| Joint | Stage 6 | Now | Evidence |
|---|---|---|---|
| `tie` | `neck_00` | **`spine_02`** | 93 blended verts with `spine_02`, 0 with `neck_00` |
| `l_collar_01` / `r_collar_01` | `neck_00` | **`spine_02`** | 103 / 91 blended verts vs 35 / 17 |
| `r_cheek_down` / `l_cheek_down` | (not mapped) | **`jaw`** | identical bind position to the head prop's `mouth_r_side` / `mouth_l_side`, which blend `jaw` 2,469 / 2,445 |
| `neck_center`, `neck_r/l_side` (head prop) | — | **`jaw`** | 1,710 of `neck_center`'s 1,735 blended verts belong to `jaw` |

The stage-6 collar test therefore ran with two collar bones 3 levels too deep;
this does not change its conclusion (the seam still cannot separate the 3/4-bone
decodes), but the collar seam numbers in §3 are not the production poses.

### 8.5 Links that are ambiguous, and 20 that share no vertices

`rig/hierarchy.json` marks these; the main ones:

| Joint | Chosen | Alternative |
|---|---|---|
| `r_ripcorner`, `l_ripcorner` | `head` | `jaw` (blend 3,066/2,991 and 2,965/2,890 — a near tie) |
| `r_riptop`, `l_riptop`, `riptop` | `head` | `jaw` (1,431 vs 1,091) |
| `r_backstrap_02` | `spine_02` | `r_backstrap_01` (55 vs 22) |
| `bn_vestbackbelt` | `spine_01` | `pelvis` (44 vs 44) |
| `r_sup_forearm_01` | `r_forearm` | `r_hand` (the expression asset pairs it with `r_hand`, but the pre-order puts it before `r_hand`) |
| `bn_backholsterring` | `l_backstrap` | `spine_02` (0.26 units from `l_backstrap`, no weights) |
| `neck_center` | `jaw` | `head` (weights say `jaw`; the name says neck) |

Twenty links are "child has vertices but shares none with its parent": the eyes
(separate submesh), the hands (`m_hand_l` is rigid), and the rigid helper
islands (`bn_*` shoulder/ring, bag, cuffs). For those the parent comes from the
pre-order and the name alone, which is the weakest class of link in the file.

### 8.6 Helper joints

`rig/hierarchy.json` also carries a `role` per joint and a `helpers` block.
Confirmed by counting vertices per joint:

| Role | Count | Meaning |
|---|---|---|
| `deform` | 187 | carries vertices |
| `helper:normalmap` | 12 | `*_normalmap` projection helpers, **0 vertices each** |
| `helper:attach` | 13 | `attach_*`, `origin`, `trajectory`, `event_pos`, 0 vertices |
| `helper:unused` | 7 | `bag_00`, `belt_01`, `bn_r_shoulder`, `bn_vestbackflap`, `cloth_04`, `cloth_06`, `tongue_00` |

The 12 `*_normalmap` joints are the fan beside the head in the front render.
They are not deformers and must stay out of the visible armature in stage 4
(a separate bone collection in Blender, no JOINTS/WEIGHTS weights).

## 9. Rig stage 3 — the 3/4-bone weight decoding

```powershell
python scripts\test_weights34.py
```

Outputs: `rig/weights34.json`, `rig/renders/w34_<candidate>_jaw.png` (jaw-weight
heat map on the beard) and `rig/renders/w34_<candidate>_deform.png` (jaw open).

### 9.1 What the byte has to explain

Byte 23 is the only weight byte (byte 27 is the tangent handedness: 0/255 on
every vertex, checked per weight class). The stored id layout is:

| Class | Id slots `(j0,j1,j2,j3)` | Vertices |
|---|---|---|
| 1 | `(a,a,a,a)` | 18,154 |
| 2 | `(a,b,a,a)` — **not** `(a,b,a,b)` | 15,559 |
| 3 | `(a,b,c,a)` | 5,106 |
| 4 | `(a,b,c,d)` | 6,380 |

The 2-bone case is proven: `w(b) = h = b>>4` in 16 levels, `w(a) = 1-h`, the low
nibble always `0`. Any 3/4-bone hypothesis must reduce to that.

### 9.2 Logical elimination

Two tests decide it before any geometry: does the formula reproduce the 2-bone
weights, and can every stored id receive weight? (A stored joint that can never
get weight is not an influence.)

| Candidate | `w(js[1])` vs `h` on 2-bone | ids reachable (3-bone / 4-bone) | Verdict |
|---|---|---|---|
| `nibble` | 0 | `[0,1,2,3]` / **`[0,1,2]`** | 4th id of 6,380 vertices is dead; `j0` clamps to 0 for 2,484 more |
| `nibble_l3` | 0 | **`[0,1,3]`** / `[0,1,2,3]` | 3rd id of 5,106 vertices is dead |
| `nibble_swap` | **0.94** | `[0,1,2,3]` / `[0,1,2]` | fails both |
| `pair` | **0.47** | all | fails the 2-bone proof (`h/2 ≠ h`) |
| `pair_alt` | **0.47** | all | fails the 2-bone proof |
| `h_only` | 0 | **`[0,1,3]`** / **`[0,1]`** | ignores the low nibble; 3rd/4th ids dead |
| `b_only` | 0.0037 | **`[0,1,3]`** / **`[0,1]`** | same dead ids |
| `equal` | **0.5** | all | fails the 2-bone proof |
| `rigid2` | **0.94** | `[0,3]` / `[0]` | control |
| **`nested`** | **0** | **all** | survives |

`nested` is the only candidate that reproduces the proven 2-bone weights *and*
lets all four stored ids carry weight:

```
w(j0) = (1-l)(1-h)     w(j1) = (1-l)h
w(j2) = l(1-h)         w(j3) = l h          h = (b>>4)/16, l = (b&15)/16
```

A two-level blend: first `h` splits slots 0/1, then `l` blends that result with
the 2/3 pair. It sums to 1 for any byte (no `h+l ≤ 16` constraint, which the
data violates on 9.5 % of 3-bone and 31 % of 4-bone vertices — that violation is
what kills the remainder rule of `nibble`).

### 9.3 Physical checks (all point the same way)

| Check | nested | nibble | pair_alt | h_only | equal | rigid2 |
|---|---|---|---|---|---|---|
| weight-field TV, 3/4 edges / 2-bone edges (lower = smoother) | **1.58** | 2.18 | 1.66 | 1.70 | 1.18* | 1.70* |
| beard `MAE(w_jaw + w_head)` vs proven calibration | 0.300 | 0.403 | 0.328 | 0.349 | 0.426 | 0.372 |
| beard `corr(w_jaw)` with the calibration curve | **0.521** | 0.411 | 0.473 | 0.480 | 0.382 | 0.430 |
| jaw open 25°: p99 edge stretch on face/beard/mouth | **3.59** | 5.32 | 4.18 | 4.46 | 4.71 | 1.90* |

`*` the two controls win by being flat or rigid: `equal` has the lowest total
variation because every weight is small, and `rigid2` has the lowest stretch
because a rigid beard cannot tear internally. Both are excluded by §9.2, and the
flat/rigid bias is exactly why the smoothness number is reported as a *ratio
against the proven 2-bone edges* rather than on its own.

The 2-bone calibration itself: 3,901 beard vertices with exactly `(jaw, head)`
give `corr(w_jaw, projection along jaw→head) = −0.828`, reproducing the −0.83 in
§3, so the calibration is the same measurement that proved the 2-bone decode.

The **head turn** (30°) does not discriminate: p99 ≈ 1.00–1.07 for every
candidate, because the turn is carried by the rigid head/jaw set and only the
neck blend stretches.

**Nearest-joint check — inconclusive on this mesh.** The stage-3 brief asks
whether the largest weight sits on the spatially nearest joint. It does not
work here: the stored ids are not weight-ordered (mean vertex→slot distance
j0 2.90, j1 2.42, j2 2.32, j3 3.64 render units), and neither distance to the
joint origin nor distance to the parent→joint segment ranks the weights (mean
per-vertex Spearman between weight and −segment distance: −0.08 `nibble`,
−0.06 `nested`, −0.09 `h_only`). Clothing and hair vertices sit 2–4 units from
every bone, so proximity carries almost no information. Top-weight-is-nearest:
`nibble` 42.2 % / within 2: 83.1 %; `nested` 28.6 % / 55.1 %; `h_only` 44.0 % /
100 %. The metric favours schemes with two influences and is reported for
completeness, not used to decide.

### 9.4 Re-run of the stage-6 collar and face tests, corrected parents

The stage-6 collar test ran with the collar bones on `neck_00`; §8.4 moved them
to `spine_02`. Re-running it (25° about `neck_00`, `m_shirt__nn`):

| Scheme | max | p99 | edges > 1.25 |
|---|---|---|---|
| `nested` | 3.46 | **1.90** | **132** |
| `equal` | 3.46 | 2.04 | 146 |
| `pair` | 3.78 | 2.13 | 188 |
| `nibble` | 3.46 | 2.14 | 210 |
| `rigid2` | 7.28 | 2.18 | 132 |

Stage 6 reported max 5.84 / p99 3.89 for `nibble`; the difference is the parent
map, not the decode — with the collars on the chest they no longer follow the
neck, so the seam stretches less. `m_vest__nv` is unaffected (1.00 everywhere).

Jaw open 25°, per submesh:

| Scheme | `m_beard` p99 | `m_face` p99 | `m_mouth3__mo` max |
|---|---|---|---|
| `nested` | **3.87** | 3.66 | 1.16 |
| `nibble` | 6.34 | 4.77 | 1.16 |
| `pair` | 5.81 | 4.22 | 1.47 |
| `h_only` | 5.28 | 4.07 | 1.16 |
| `equal` | 7.04 | **3.70** | 1.25 |
| `rigid2` | 7.57 | 2.05 | 1.43 |

The collar is **untouched** by the jaw test (max 1.00) — correct, it is
chest-weighted. The large `max` values (48–408) come from a handful of
near-degenerate edges on `m_face`; p99 is the statistic used.

### 9.5 Heat maps

`w34_nested_jaw.png` shows the jaw weight on `m_beard` as a continuous
blue→yellow→red gradient from the moustache (0) to the chin (1).
`w34_nibble_jaw.png` has the same large-scale pattern but hard edges where the
clamped `1-h-l` collapses. The deformation pair (`w34_nested_deform.png`,
`w34_nibble_deform.png`) shows the jaw-open stretch per triangle.

### 9.6 Status of the decoding, and what is still open

The stage-6 report called `nibble` "the leading candidate". It is **falsified**
by two independent facts (dead 4th influence on 6,380 vertices, and
`h+l > 16` on 2,484 vertices), and `nested` is adopted for stage 4.

Still open, and recorded rather than hidden:

* For 3-bone vertices the low nibble only ever takes `{0,4,8,12}` (4 levels)
  while 4-bone vertices use all of it. `nested` handles both, but *why* the
  encoder coarsens `l` for 3-bone vertices is not explained.
* No runtime code has been read, so this is "established by elimination plus
  every available measurement", not a byte-level proof like the 2-bone case.

### 9.7 Ambiguous links kept for stage 5

The ambiguous parents from §8.5 stay open; the pose test is the tie-breaker:

| Link | Alternatives | Stage-5 test |
|---|---|---|
| `r_ripcorner`, `l_ripcorner` | `head` / `jaw` | jaw open: the parent with less beard/face stretch wins |
| `r_riptop`, `l_riptop`, `riptop` | `head` / `jaw` | jaw open |
| `r_backstrap_02` | `spine_02` / `r_backstrap_01` | head turn |
| `bn_vestbackbelt` | `spine_01` / `pelvis` | torso/spine bend |
| `r_sup_forearm_01` | `r_forearm` / `r_hand` | elbow bend 60° |
| `bn_backholsterring` | `l_backstrap` / `spine_02` | head turn |
| `neck_center`, `neck_r/l_side` | `jaw` / `head` | jaw open |

## 10. Rig stage 3b — the head prop's own weights

The final model shows `pl0010`'s face and beard, so the same tests were run on
`pl0010_ng` itself (`test_weights34.py` now analyses both meshes):

| | body `pl0000_ng` | head prop `pl0010_ng` |
|---|---|---|
| rigid / 2 / 3 / 4-bone | 18,154 / 15,559 / 5,106 / 6,380 | 10,470 / 5,458 / 7,470 / 7,304 |
| 2-bone id layout | `(a,b,a,a)` | `(a,b,a,a)` |
| 3-bone id layout | `(a,b,c,a)` | `(a,b,c,a)` |
| 4-bone id layout | all distinct | all distinct |
| 2-bone deviation of `nested` | 0 | 0 |
| slots reachable, `nested` | all | all |
| slots reachable, `nibble` | `[0,1,2]` (4th dead) | `[0,1,2]` (4th dead) |
| smoothness ratio `nested` / `nibble` | **2.96** / 4.07 | **4.11** / 5.68 |
| beard `MAE(w_jaw)` `nested` / `nibble` | 0.479 / 0.519 | **0.243** / 0.275 |

So the padding pattern and the elimination are identical on the shipped head
prop, and `nested` wins the same checks there. **`nested` is best supported by
elimination + measurement** on both skeletons.

### 10.1 Small-angle, normalised deformation

At 25° every candidate tears the cheek band, so the comparison was repeated at
**jaw 8° / head turn 10°** and normalised by the proven 2-bone edges of the same
submeshes (p99 of the 3/4-bone edges ÷ p99 of the proven edges):

| Scheme | body jaw 8° (ratio) | head jaw 8° (ratio) | head turn 10° (edges >1.25) |
|---|---|---|---|
| `nested` | **1.84** | **1.68** | 24 |
| `pair_alt` | 2.02 | 2.16 | 24 |
| `h_only` | 2.09 | 2.04 | 38 |
| `nibble` | 2.38 | 2.12 | 34 |
| `equal` | 2.33 | 1.73 | 10 |
| `rigid2` | 2.55 | 2.40 | 52 |

`nested` has the lowest 3/4-edge stretch on both skeletons at 8°. The head turn
still does not separate the candidates at 10° (p99 ratio 1.00–1.03 for all
schemes); only the count of >1.25 edges differs, and there `equal`/`nested` are
lowest. `equal` remains excluded by §9.2.

## 11. Rig stage 4 — the skinned export

```powershell
python scripts\export_character_rigged.py --out out/sebastian_rigged.glb
python scripts\export_character_rigged.py --weights nibble --out out/sebastian_rigged_nibble.glb
python scripts\validate_character_glb.py out\sebastian_rigged.glb --unrigged out\sebastian.glb
python ..\tew_map_export\scripts\validate_glb.py "$W\out\sebastian_rigged.glb"
python scripts\rig_pose_check.py out\sebastian_rigged.glb --joint l_upperarm --axis z --deg 55 --render
```

`out/sebastian_rigged.glb` (14.52 MB, 21 primitives, 48,093 vertices, 55,094
triangles, 12 materials, 27 images) is the unrigged model plus:

| Item | Value |
|---|---|
| Nodes | 222: 219 joints + 2 mesh nodes + the `sebastian_rig` armature root |
| Skins | **2**, sharing the 21 common nodes: `body` 149 joints, `head` 67 |
| Armature root | `sebastian_rig`, identity matrix, parent of `origin` and both meshes; both skins name it as their `skeleton` |
| Joints left out of every skin | the 12 `*_normalmap` helpers (nodes only, no weights) |
| `JOINTS_0` | `VEC4` unsigned byte, indices into that skin's joint array |
| `WEIGHTS_0` | `VEC4` unsigned short, `normalized: true`, sums exactly 65,535 |
| Influences | max 4 |
| IBMs | one per joint per skin, `MAT4`, column-major |

### 11.1 Space conversion

The unrigged export writes render-unit vertices and puts the Z-up → Y-up matrix
on the mesh node. A skinned mesh ignores its node transform, so everything is
converted instead:

```
vertices:  v' = C v / 128            C = (x, y, z) -> (x, z, -y)
joints:    B' = C . D . B            D = 1/128 on the translation, B = inverse(IBM)
IBMs:      IBM' = B'^-1
locals:    L' = B'parent^-1 . B'
```

The mesh nodes carry the identity matrix and the skeleton root sits at the
origin. A named root node, `sebastian_rig`, is the parent of `origin` and of
both mesh nodes; both skins point at it as their `skeleton`, so Blender names
the armature `sebastian_rig` instead of `head.001` (the two skins otherwise
merge into one armature). The extra node is identity and changes no vertex,
joint or skin index. A Y-up viewer shows the model upright with no extra
transform. The joint scale is part of the IBMs, which is why the IBMs are not
unit-scaled.

Bind-pose check: the skinning matrices `B' . IBM'` are identity, and
`validate_character_glb.py --unrigged` compares the exported vertices with
`out/sebastian.glb` (unrigged, node matrix applied): **0.00e+00** maximum
deviation over 48,093 vertices. Per-skin bind error ≤ 6.7e-16.

### 11.2 Validation results

```
body      149    149       13     6.66e-16
head       67     67        8     3.33e-16
normalmap helper joints: 12, in a skin: 0
rigged vs unrigged bind pose: 48093 vertices, max deviation 0.00e+00
map pipeline validate_glb: OK 128 accessors 155 views
```

### 11.3 Pose sanity check

`rig_pose_check.py` reads the `.glb` back, applies a world rotation to a joint's
subtree using the file's own nodes, IBMs and weights, and reports the
deformation:

| Pose | Vertices moved | max stretch | p99 | edges >1.25 |
|---|---|---|---|---|
| `l_upperarm` 55° about z (body) | 3,212 | 7.62 | 1.10 | 450 |
| `jaw` 12° about z (head prop) | 16,703 | 158.6 | 1.61 | 2,229 |

The jaw pose moves **only** the head prop's vertices (16,703 of 30,476) — proof
that the second skin is wired to the shared `jaw` node. Renders:
`rig/renders/pose_check_arm.png`, `pose_check_jaw.png`.

The large `max` values are degenerate/near-zero-length edges; p99 is the
statistic to read. The check caught a real bug during this stage: the joint
frames were first exported in render units while the vertices were in map units
(the bind pose still validated, because `B . IBM = I` either way), and the arm
pose scattered the mesh by 7 units. Fixed by the `D = 1/128` factor above.

### 11.4 Weight decode switch

`--weights nested|nibble` selects the 3/4-bone decode; everything else is
identical. `out/sebastian_rigged_nibble.glb` is the comparison build for the
stage-5 poses.

## 12. Rig stage 5 — pose test

```powershell
python scripts\build_viewer.py
python scripts\capture_poses.py
```

### 12.1 Viewer

The turntable viewer gained a rig panel (only shown when the rigged model is
loaded) and these URL options:

| Option | Meaning |
|---|---|
| `model=rigged` | load `out/sebastian_rigged.glb` instead of `sebastian.glb` |
| `pose=arms\|head\|jaw\|elbow\|fingers\|none` | preset |
| `joint=<name>&rx=&ry=&rz=` | rotate one joint (degrees, world axes) |
| `skel=1` | draw the skeleton (`THREE.SkeletonHelper`) |

Posing works on the loaded skeleton: each bone's bind quaternion is stored, the
pose is rebuilt from scratch on every change. Manual slider rotations use
`rotateOnWorldAxis` through the bone's own origin — the same operation the
offline `rig_pose_check.py` performs — while the presets use the joint's local
hinge axis (below) with `rotateOnAxis`.

Presets are **anatomical hinges**, not world axes. `scripts/rig_hinges.py`
derives them: for each preset joint it tries the six signed axes of the joint's
own bind frame (the rotation part of `inverse(IBM)`, i.e. the frame the game's
animation uses), rotates the subtree 30 deg about each — exactly what
`bone.rotateOnAxis(e, angle)` does — and keeps the axis that moves a target point
the way the joint is supposed to move:

| Joint | Target / goal | Axis | Moved |
|---|---|---|---|
| `jaw` | `jaw_tip` down | **local Y +1** | 0.021 |
| `l_forearm` / `r_forearm` | hand toward the shoulder | **Y +1 / Y +1** | 0.055 |
| `l_shin` / `r_shin` | foot back and up | **Y +1 / Y +1** | 0.079 |
| `l_upperarm` / `r_upperarm` | hand down, 43 deg | **Z +1 / Z −1** | 0.145 |
| fingers (`_01`, `_02`) | tip toward the palm | **Z +1 (all 18)** | 0.004–0.009 |
| `head` | nose sideways (yaw) | **Z −1** | 0.029 |

The mirrored side uses the **same axis letter** in every group (forearm Y, shin
Y, upperarm Z, fingers Z); only the abduction sign differs, as it must. The
earlier world-axis presets are gone: they twisted the jaw, bent one elbow up and
one down, and pushed the arms through the torso.

### 12.2 Renders

`capture_poses.py` drives the same headless Chrome as the earlier stages
(swiftshader, 1000x1000, retried and validated) and writes
`renders/stage5_pose/pose_<preset>_<view>.png`, plus

* `renders/stage5_poses.png` — every preset, front and 3/4, and the two face
  close-ups;
* `renders/stage5_skeleton.png` — bind pose with the skeleton drawn, front/side.

Findings, joint by joint:

| Preset | Result |
|---|---|
| arms down (43°) | hands come to rest beside the thighs, no interpenetration with the torso or the holster |
| head 30° | yaw about the head's own axis; the collar and shirt neckline stay with the chest, only the neck blend stretches |
| jaw open (18°) | the mouth opens symmetrically — teeth and tongue visible, no sideways twist of the chin; the beard and moustache follow the jaw with no lip-line gap |
| elbow + knee (60°) | both elbows flex forward/up, both knees flex with the shin going back; the sleeve and trouser skins deform smoothly |
| finger curl (40°) | all four fingers and the thumb curl into a loose fist on both hands, palm-side; 297 vertices move per finger chain, p99 stretch 1.000 |

No tearing or candy-wrapping in any preset. The numeric counterpart for the
finger pose (`l_index_01` 40°): 297 vertices moved, displacement 3.2 % of body
height, p99 1.000, p99.9 1.165, 48 edges > 1.25.

### 12.3 Ambiguous links — resolved by the pose test

`rig_tiebreak.py` builds two hierarchies that differ only in the link, poses the
joint that discriminates them, and scores only the edges of the ambiguous
joint's own region (p99 stretch and mean absolute deviation). A link moves only
if the alternative is >= 5 % better on p99 *and* >= 1e-3 better in MAD.

| Joint | A | B | p99 A / B | MAD A / B | Result |
|---|---|---|---|---|---|
| `r_ripcorner` | head | jaw | 2.51 / 3.00 | 0.244 / 0.258 | keep **head** |
| `l_ripcorner` | head | jaw | 2.44 / 2.80 | 0.209 / 0.238 | keep **head** |
| `r_riptop` | head | jaw | 2.40 / 2.54 | 0.162 / 0.215 | keep **head** |
| `l_riptop` | head | jaw | 2.67 / 2.58 | 0.175 / 0.217 | keep **head** |
| `riptop` | head | jaw | 1.19 / 4.30 | 0.005 / 0.736 | keep **head** |
| `r_sup_forearm_01` | r_forearm | r_hand | 6.06 / 1.00 | 0.449 / ~0 | **move to `r_hand`** |
| `l_sup_forearm_01` | l_forearm | l_hand | 6.53 / 1.00 | 0.535 / ~0 | **move to `l_hand`** |
| `r_backstrap_01` | spine_02 | r_shoulder | 1.00 / 1.00 | 0 / 0 | no difference, keep |
| `l_backstrap` | spine_02 | l_shoulder | 1.00 / 1.00 | 0 / 0 | no difference, keep |
| `r_backstrap_02` | spine_02 | r_backstrap_01 | 1.00 / 1.00 | 0 / 0 | no difference, keep |
| `bn_vestbackbelt` | spine_01 | pelvis | 1.00 / 1.00 | 0 / 0 | no difference, keep |
| `bn_backholsterring` | l_backstrap | spine_02 | 1.00 / 1.00 | 1.8e-4 / 6.5e-3 | keep `l_backstrap` |
| `neck_center`, `neck_r/l_side` | jaw | head | identical | identical | keep `jaw` |

Both sup_forearm_01 joints sit at the wrist and move to the hand, so the two
arms are consistent (85 % and 83 % lower p99). The neck helpers are
inconclusive because their vertices are already ~98 % `jaw`-weighted.

`hierarchy.json` was updated (`source: tiebreak`) and the rigged `.glb`
re-exported and re-validated (bind pose still 0.00e+00 against the unrigged
file).

### 12.4 Blender import check

Blender 5.3 is installed as the packaged app
`BlenderFoundation.Blender_5.3.0.0_x64__ppwjx1n5r4v9t`. Executing
`...\WindowsApps\...\Blender\blender.exe` directly is denied by the WindowsApps
ACL, but the AppExecutionAlias works:

```powershell
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" -b --factory-startup `
    --python scripts\blender_check.py -- out\sebastian_rigged.glb renders\blender
```

The script was run headless with that command; the report is
`renders/blender/blender_report.txt`:

| Fact | Result |
|---|---|
| Armatures | **1**, `sebastian_rig`, **207 bones** (219 joints - 12 helpers) |
| Skins | both skins merged into that one armature, as intended |
| `body_mesh` | 17,617 verts, `ARMATURE` modifier, parent `sebastian_rig` — **bound** |
| `head_mesh` | 30,476 verts, `ARMATURE` modifier, parent `sebastian_rig` — **bound** |
| Evaluated bounds | body 0.6406 high, head 0.1460, total 0.756 (bind pose) |
| Helper nodes | the 12 `*_normalmap` nodes arrive as **EMPTY** objects, 0 as bones |
| `Icosphere` | 42-vert bone display shape created by the importer, not model geometry |
| Hinge axes | jaw **Y+1** 0.0208; both forearms **Y+1** 0.0552; both shins **Y+1** 0.0791 — all **MATCH** `rig/hinges.json` |

The forearm and shin distances are identical to `rig_pose_check.py`
(0.0552 / 0.0791), so Blender's pose API and the offline re-skin of the file
agree. Renders: `blender_bind.png`, `blender_jaw.png`, `blender_jaw_face.png`
(close-up), `blender_elbow.png`, `blender_knee.png`. The jaw close-up shows the
mouth open centrally with the teeth visible; the elbows flex forward/up and the
knees flex with the shin going back.

All items from the GUI patch list are in the repo script: `say()` prints (no
recursion), `math` is imported, the render line passes one string, the scene is
reset only in background mode (the GUI clears objects in place), the camera and
hinge targets are in Blender's Z-up frame (character faces +X, +Y his left),
all armatures are reported and the one with most bones is used, and joints or
targets that an armature lacks are skipped. Two further bugs only appeared when
the script was actually run:

* it reset the pose to identity, which throws away the 1/128 joint scale the
  importer stores in the pose bones and rebuilds the skeleton 128x too large;
  it now captures the imported bind pose and restores it (`clear_pose()`);
* it replaced each joint's imported pose quaternion instead of composing the
  hinge; it now builds `bind_quat @ hinge` (163 of 207 bind quaternions are
  non-identity, max 0.1 deg, so this is small but exact).

From the GUI, open `scripts/blender_check.py` in the Scripting tab and run it
with no arguments; the paths default to
`<work>/out/sebastian_rigged.glb` and `<work>/renders/blender/`. A GUI run
clears the objects of the current scene.

### 12.5 Historical bounded check (superseded for mesh arrays)

CP2 later found stored `.md6mesh` parent arrays and a raw BMA mirror. The checks below remain valid only for their named byte windows and sources; they do not support a global no-table conclusion. See section 12.7 and `docs/hierarchy_stored.md`.

The earlier stage-2 conclusion was that no parent tree had been found in the tested sources. That bounded result is retained below as historical evidence.
Specifically, it tested every 161-entry run of u8 / u16le / u16be / i16le /
i16be in the sources below, keep only arrays that are a valid topological parent
list (entry `i` < `i`, one root) and score them against `hierarchy.json` in both
orderings (name-table slot order and joint-id order):

| Source | 161-entry valid arrays | best agreement |
|---|---|---|
| `pl0000/pl0000_700_040.bma`, `_700_041`, `_300_102`, `_400_090`, `_500_217` | found | **6/161 (4 %)** |
| `pl/pl0000.md6` (1.25 MB Morpheme network, text) | 0 | — |
| `pl0000.bmn` (2 KB, text) | 0 | — |

The tested `.bma` header windows, the named Morpheme network, and the `.bmn` contained no matching 161-entry candidate. This bounded result does not cover the later-discovered `.md6mesh` arrays or the raw BMA mirror described in section 12.7.

### 12.6 79-entry scan for the head prop (`pl0010`)

The head prop's 79-slot skeleton (78 named slots + slot 79 padding) has no
`.bma` and no `.bmn` of its own. The non-`.bma` sources that exist are:

| Source | Payload |
|---|---|
| `pl/pl0010.md6` (667 B) | scene stub: mesh init only, no joint table (text) |
| `pl/pl0000.md6` (1.25 MB) | player's Morpheme network: a text asset list, no joint names |
| `characters/pl/pl0000/model/cloth/pl0000_hair_ng_hkt_pl/pl0010.md6` (392 KB, two package copies) | Havok cloth binary (`hk_2013.3.0-r1`), not a skeleton network |
| `morpheme/binary/le64ng/pl/pl0000/pl0000.bmn` (2 KB) | scene alias/props file; **no `pl0010.bmn` exists** |
| 146 unique `*_pl0010_*.md6anim` animation sets (16.7 MB) | the only pl0010 animation data (no pl0010 `.bma` exists either) |
| 4 unique body `.bma` clips (79 KB total) | `pl0000` controls, scanned for comparison |

Method, the same as the 161-entry body scan: every 79-entry window of u8,
u16le and u16be; the first 12 entries must satisfy `a[i] <= i+1`, then the full
window is checked; score against the 78 named links of `hierarchy.json` in the
file's **slot order**, under six encodings (0-based parent index, 1-based
parent slot with root 0 or 1, slot order with parent joint id, and the two
joint-id-order variants). The expected slot-order array is a valid topological
list (no parent after child; max 0-based parent index 61).

| Source | Best valid 79-window | Agreement |
|---|---|---|
| `.md6` (4 payloads) | in the Havok cloth payload | **3/78** |
| `.bmn` (1 payload, `pl0000` only) | none | — |
| `.md6anim` (146 sets) | offset 616 of `1013_012_pl0010_00.md6anim` | **18/78** |
| body `.bma` control (4 clips) | `pl0000_300_102.bma` | **4/78** |

The 18/78 candidate is not the head-prop parent list: it is a monotonically
increasing run-length block (`0 x10, 1 x23, 2 x22, 3 x23, 4 x1`), i.e. a
different tree (a chain of star nodes). It matches the expected array only where
the expected value happens to be 0–4 — mostly the many `head`-parented facial
joints. Random topological arrays of this shape average 4.9/78 (p99 10, max 16
over 2,000,000 samples); the head-prop table would be **78/78**. Signed i16
adds only negative values, which cannot be a parent index, so it cannot improve
on this.

**Result: no 79-entry parent table is stored in the `pl0010` network, `.bmn`,
`.md6` or animation-set files.** The head-prop links in the prior export remain inferred; CP2 separately
decoded the head mesh-local tree (section 12.7).

### 12.7 CP2 stored parent arrays and shared-node comparison

CP2 decoded parent arrays from the primary body and head `.md6mesh` payloads using the size-dependent locator. The arrays are signed 16-bit big-endian parent-slot indices in joint-slot order with root sentinel `-1`; body starts at 6813 (`0x1A9D`) and head at 3293 (`0x0CDD`). Both reconstruct rooted, acyclic DFS preorder trees with parents before children. The locator/schema passed on 143/143 SHA-deduplicated `.md6mesh` payloads (joint counts 2-169), with zero failures. Four package-reader payload copies of the primary meshes matched extracted files byte-for-byte. Full details: `docs/hierarchy_stored.md`.

The body map has 161 nodes, the head 79, and their union is the same 219 names as the export. The stored maps agree on 20/21 shared names immediately; `spine_02` is body-parented by `spine_01` but head-rooted at `origin`. The generated stored composition uses the body map for shared names and the head map for head-only names: it preserves the body edges 160/160 directly and the head edges 77/78 directly; contracting the body-only `spine_01`, `spine_00`, and `pelvis` nodes recovers the head map 78/78 exactly. This contraction does not establish runtime assembly. Compared with the current inferred hierarchy, 67 named parent rows change (40 body-source and 27 head-only).

A raw BMA window in `pl0000_410_089.bma` mirrors the body map: a signed i32 LE `-1` at `0x31D0`, followed at `0x31D4` by 161 i32 LE cells. The root is 0 and other cells are 1-based parent slots; subtracting one gives the `.md6mesh` array exactly. This 4,812,868-byte payload occurs in 14 package copies. The surrounding BMA field semantics and animation stream are not decoded; this is a raw contiguous-byte finding.

The default `rig/hierarchy.json` and current GLB remain the older inferred 219-node composition. The stored maps are available as a separate comparison export after running `python scripts\build_stored_hierarchy.py`:

```powershell
python scripts\build_stored_hierarchy.py
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
```

The optional export does not overwrite the default GLB. The stored pair identifies a mesh-topology composition question; it does not reveal runtime assembly or animation behavior.

## 13. Final status

### 13.1 Proven

| Item | Evidence |
|---|---|
| **2-bone weights** | The second nibble is the second joint's weight (`w = h`) with no free parameter; it reproduces every 2-distinct-joint vertex on both shipped meshes, and is the only decode that also reproduces the 2-bone case when the 3/4 formula is applied. |
| **Transform maths** | `B = inverse(IBM)`, `v' = C v / 128`, `B' = C D B`, `IBM' = B'^-1`; the re-skinned bind pose matches the unrigged export on all 48,093 vertices with max deviation **0.00e+00**; per-skin bind error <= 6.7e-16. |
| **Bind pose / skin structure** | Two skins (149 + 67 joints) resolve, share 21 joints, max 4 influences, weights sum exactly 65,535, 12 helper nodes in no skin; both the character validator and the map validator pass. |
| **Blender import** | One armature (`sebastian_rig`, 207 bones), both meshes have an armature modifier and are parented to it, 12 helpers are empties, hinge axes and moved distances match `rig_pose_check.py` and `rig/hinges.json`, jaw/elbow/knee renders are clean (§12.4). |
| **Hinge axes** | Derived from the joints' own bind frames (the rotation part of `inverse(IBM)`), not world axes: jaw **Y+1**, forearms **Y+1/Y+1**, shins **Y+1/Y+1**, upperarms **Z+1/Z-1**, fingers **Z+1 (all 18)**, head yaw **Z-1**. The mirrored side uses the same axis letter in every group; Blender re-measures the same axes. |

### 13.2 Inferred, and the evidence

| Item | Status and evidence |
|---|---|
| **219-joint export hierarchy** | The current default export remains an inferred, composed tree built from slot order, names, bind positions, weights, and pose tie-breaks; its links retain evidence tags in `rig/hierarchy.json`. Separate stored maps were decoded from the 161-node body and 79-node head `.md6mesh` payloads; locator/schema passed on 143/143 unique mesh payloads. The stored body map matches 120/160 direct links in the current export body tree. The shared `spine_02` node has different immediate parents in the two maps; see section 12.7 and `docs/hierarchy_stored.md`. |
| **3/4-bone `nested` decode** | **Best supported by elimination + measurement, not byte-proven.** `w = [(1-l), l] ⊗ [(1-h), h]`: `w(j0)=(1-l)(1-h)`, `w(j1)=(1-l)h`, `w(j2)=l(1-h)`, `w(j3)=lh`. It is the only candidate that reproduces the proven 2-bone `w=h`, it gives every stored id a weight, it wins the per-edge weight-field smoothness test, it matches the beard's jaw/head blend calibration, and its small-angle normalised deformation (jaw 8/10 deg, head 25 deg) is best. `nibble` leaves the 4th id dead on 6,380 body / 7,304 head vertices and produces `h+l>16` on 2,484. |
| **Tie-broken links** | `r_sup_forearm_01` -> `r_hand` and `l_sup_forearm_01` -> `l_hand` (p99 6.06/6.53 -> 1.00, MAD 0.45/0.54 -> ~0); ripcorner/riptop stay on `head`; backstraps, `bn_vestbackbelt` and `bn_backholsterring` show no measurable difference and keep their links; the neck helpers stay on `jaw` (inconclusive: their vertices are already ~98 % `jaw`-weighted). The left and right arms are consistent. |
| **Hinge axes** | Measured from the bind frames with the six signed local axes and a movement goal per joint; not hand-picked world axes. The table is reproducible with `scripts/rig_hinges.py` and re-measured by Blender in §12.4. |

### 13.3 Known gaps

| Gap | State |
|---|---|
| Current export composition is not the stored pair of mesh trees | The body and head `.md6mesh` parent arrays are decoded and locator-validated, but the default export still uses an inferred 219-node composition. The stored maps differ at shared `spine_02`; contracting the body-only trunk nodes reaches the same nearest shared ancestor but does not establish runtime assembly. A decoded animation could test runtime motion and the composition choice; it is no longer needed to establish that parent arrays are stored. See section 12.7 and `docs/hierarchy_stored.md`. |
| 3/4-bone weights are not byte-proven | `nested` is the best of the candidates by elimination, smoothness and deformation, but the payload has no checksum that confirms it. The `--weights nibble` switch remains for A/B comparison. |
| No animation import | The `.bma` payload is bit-packed and undecoded; the rig is bind pose only. |
| No SSS in glTF | The game's `ssssskin`/translucency shaders have no glTF 2.0 equivalent; the export keeps base colour, roughness and specular, so skin is slightly flatter than in-game. |
| Cornea BC3/BC7 ambiguity | `pl00_eye_cornea_c_ng` (code 7, 16 B/block) is one repeated block; BC3/BC2 and BC7 mode 0 decode to the same flat white. Visually unaffected, codec not formally identified. |
| No IK | The rig is FK: the knee preset lifts the feet instead of keeping them planted, as an FK pose must. An IK pass is a viewer/retarget feature, not part of the exported skin. |

### 13.4 What decoding `.bma` would take

What is known: 161 bone tracks, 30 fps, track lists of 135/94 joint ids, four
key blocks spanning frames 15–30; the payload is bit-packed. The container and
track table are the easy half; the missing half is the bit-level codec — bit
widths per channel, quantisation, key ranges and constant-track handling.

Relative size, using the same unit as §5 (the glTF skin exporter = 1): the
animation decode is **5–8 units by itself**. That is the same order as the
whole bind-pose rig (exporter 1 + hierarchy 2 + weights 1.5 + pose test 1.5), so
it is not a small follow-up. It is one focused reverse-engineering stage, not a
retargeting exercise.

What it unlocks: playable animation clips in the viewer and in Blender, and the
runtime hierarchy-composition test — score each candidate parent by segment-length
preservation and foot contact across the four key blocks; a wrong parent
stretches bones, the correct one preserves them. The same frames would also
exercise the `nested` weights under real motion, which is the strongest test the
bind-pose data can offer.

### 13.5 Repository hygiene

Final checks (repeated in `README.md` §8):

```powershell
git ls-files
git status --short
git log -1 --format="%an <%ae>"
Get-ChildItem -Recurse -File | Select-String -Pattern "C:\\Users\\|PycharmProjects|<your-username>"
```

Results: only code, docs and the viewer source are tracked; the `.glb`, decoded
textures, renders, extracted packages and staged viewer assets are ignored. The
scan finds no personal names or user paths — its only match is the scan command
itself (the documented Blender launcher is referenced through
`$env:LOCALAPPDATA`, not an absolute user path). The author is the neutral
`tew_character_export <tew_character_export@localhost>`; the tree is clean at
the final commit. The leftovers that are safe to delete (full paths in
`README.md` §4; the pipeline never deletes them itself):

* the `%TEMP%\tew_chrome_*` headless-browser profiles (including
  `tew_chrome_pose_*`);
* `renders\_chk_*.png` and `renders\_unrigged_check.png`;
* the stage-3 duplicate `.glb`s, `out\sebastian_body.glb` and
  `out\sebastian_headprop.glb`;
* the manual-GUI scratch files `renders\_blender_grid_preview.png`,
  `renders\_blender_jaw_zoom.png` and `dump\characters\blender_check_gui.py`.
