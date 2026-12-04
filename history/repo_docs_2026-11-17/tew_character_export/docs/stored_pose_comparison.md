# Stored hierarchy pose comparison

Reproduce from the configured work directory with the project PyCharm venv:

```powershell
$py = Join-Path $env:USERPROFILE 'PycharmProjects\PythonProject\.venv\Scripts\python.exe'
& $py scripts/compare_pose_exports.py
```

The script reads `out/sebastian_rigged.glb` and
`out/sebastian_rigged_stored.glb`, then writes the machine-readable report to
`renders/stored/pose_metrics.json`. It does not rewrite either export. World
axes are computed once from the old GLB bind pose and reused unchanged for both
exports:

| Pose | Joint/pivot | World axis | Angle |
|---|---|---:|---:|
| Wrist twist test | `l_hand` | (0.306423, -0.613592, -0.727743) | 90° |
| Head yaw | `head` | (0, -1, 0) | 40° |
| Head pitch (nose down) | `head` | (1, 0, 0) | 25° |

The wrist axis follows the bind-pose vector from `l_forearm` to `l_hand`, while
the rotation is applied at the `l_hand` pivot to test how the hand subtree
meets the forearm/helper geometry. This is a stress test, not evidence that
the source uses this exact wrist control or that the wrist is a single hinge. Head yaw is
the old hinge table's local Z-negative direction transformed into world space.
Pitch sign was selected to lower `nose_center` in the old bind frame. Axes are
rounded above; the JSON preserves full precision.

## Whole-skin results

Counts and displacement are vertices; displacement units are glTF model units.
Stretch ratios use triangle edges longer than 5% of their own skin's median
bind edge length. Results are effectively identical between the two exports
for the head poses; small arm/sleeve edge differences remain for the forearm
stress test.

| Pose | Export | Body moved / total | Body p99 / max | Head moved / total | Head p99 / max |
|---|---|---:|---:|---:|---:|
| Wrist twist 90° | inferred | 2,714 / 17,617 | 0.04351 / 0.05124 | 0 / 30,476 | 0 / 0 |
| Wrist twist 90° | stored | 1,753 / 17,617 | 0.04281 / 0.05124 | 0 / 30,476 | 0 / 0 |
| Head yaw 40° | inferred | 0 / 17,617 | 0 / 0 | 30,340 / 30,476 | 0.03330 / 0.03765 |
| Head yaw 40° | stored | 0 / 17,617 | 0 / 0 | 30,340 / 30,476 | 0.03330 / 0.03765 |
| Head pitch 25° | inferred | 0 / 17,617 | 0 / 0 | 30,340 / 30,476 | 0.03118 / 0.03371 |
| Head pitch 25° | stored | 0 / 17,617 | 0 / 0 | 30,340 / 30,476 | 0.03118 / 0.03371 |

The dominant-joint proxies show the head poses move all 28,876 face-dominated
head-skin vertices, plus 393/414 neck-dominated collar vertices and 1,082/1,082
forearm/hand-dominated vertices in the head skin. Body-skin collar and sleeve
proxies stay still under head motion. In the wrist test, 2,253/4,482 inferred
versus 1,753/4,482 stored forearm/hand-dominated body vertices move. The
dominant `sup_forearm_*` helper subset changes from 313/551 moved (max
displacement 0.03410) to 68/551 (max 0.00445); the named `l_forearm` joint's
255/262 moved vertices become 0/262. `l_hand` remains 98/98 moved in both.
The sleeve/upperarm proxy stays at 0/1,580, while the head skin and collar
proxy stay still. These subsets are
assigned by the largest single skin weight, so they are useful diagnostics but
not anatomical segmentation. The face proxy uses exact underscore-delimited
joint-name tokens to avoid matching `ear` inside `forearm`.

## Stretch outliers and limits

The wrist test's largest edge ratios are 12.33 (inferred) and 6.02 (stored).
They occur at distinct short transitions: `l_sup_forearm_00`/`l_forearm` (bind
edge 0.00215) and `l_sup_forearm_01`/`l_hand` (0.00326). Overall p99 stretch
falls from 1.090 to 1.000, and edges above 1.25 fall from 509 to 232. The
dominant-joint helper subset's maximum ratio falls from 4.12 to 1.35 (edges
above 1.25: 106 to 6). These ratios flag tiny transition edges, not broad
forearm collapse; the JSON includes edge lengths and joint labels. Head yaw's maximum edge ratio is 3.12 on a short
`neck_01`/`head` boundary edge (0.00466 units); pitch's maximum is 2.73 on that
same boundary. Both poses retain p99 stretch 1.000. This is a known weakness of
using per-edge ratios at tiny transition edges; the script reports the largest
examples, their joint labels, and bind lengths so they can be inspected.

The head skin has 136 vertices below the movement threshold in head turns; the
script's per-joint detail identifies them: 115 are dominated by `spine_02`
(115/120 of that joint's vertices) and 21 by `neck_00` (21/74). Both joints are
outside the rotated `head` subtree. None of the 136 has any nonzero facial-joint
weight, and the face-dominated proxy has 0 stationary vertices (28,876 total)
in both yaw and pitch. Their median/max distance from the yaw axis is 0.02291 /
0.03916 for `spine_02` and 0.01423 / 0.03364 for `neck_00`; for pitch it is
0.05063 / 0.06975 and 0.03896 / 0.04003. They are off-axis, but stay below
1e-4 because their dominant joints are outside the subtree. That points to
neck-base/torso vertices rather than facial vertices being left behind. A zero
displacement count in the separate body skin means the `head` subtree rotation
did not deform that skin in this test. The stored composition and inferred composition produce the same head
pose metrics here; this does not establish runtime hierarchy choice or
animation behavior. No claims about facial expression quality, cloth physics,
or wrist anatomy follow from these bind-pose stress tests.

## Standard stored-export sweep

`scripts/rig_pose_sweep.py` applies all documented viewer presets through the
existing `rig_pose_check.py` calculations, with local hinge axes transformed
into each GLB's world bind frame. The stored run is recorded at
`renders/stored/rig_pose_sweep.json`. It covers both upperarms, head, jaw,
bilateral forearms and shins, one index finger, plus the historical 55° arm and
12° jaw checks from section 11.3. The 136 stationary head-skin vertices and
their joint/axis breakdown above are the same for head 30° and the separate
40° yaw / 25° pitch A/B tests. Jaw and upperarm poses move the expected head
and body skins respectively; the jaw max ratios are dominated by tiny edges
(p99 remains 1.0 at 18°), so they should not be read as broad tearing.
