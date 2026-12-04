# CP5 stored hierarchy GLB verification

Compared `sebastian_rigged.glb` against `sebastian_rigged_stored.glb`.

Named node names compared: **222**. World transforms differing beyond 1e-6 or absent: **0**.

## Skins

Joint count is the glTF skin joint list count. `Skeleton root` is the glTF skeleton node; `Joint roots` are joint-list nodes without a parent that is also in that skin.

| GLB | Skin | Joint count | Skeleton root | Joint roots |
|---|---|---:|---|---|
| Baseline | `body` | 149 | `sebastian_rig` | `origin` |
| Baseline | `head` | 67 | `sebastian_rig` | `origin`, `spine_02` |
| Stored | `body` | 149 | `sebastian_rig` | `origin` |
| Stored | `head` | 67 | `sebastian_rig` | `origin`, `spine_02` |

## Named node world transform differences

All names resolve in both files and every named node world matrix matches within 1e-6.

## Changed-joint skin influence table

Each joint has one row per mesh. Count is vertices with positive influence; max is the largest per-vertex aggregated weight; sum totals that joint's weights over all vertices. The baseline and stored values are both shown.

| Joint | Source | Mesh | Baseline count / max / sum | Stored count / max / sum |
|---|---|---|---:|---:|
| `attach_07` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_07` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_cam` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_cam` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em00` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em00` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em01` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em02` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_em02` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_l_hand` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `attach_l_hand` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `bag_01` | body | `body_mesh` | 54 / 1.000000 / 54.000000 | 54 / 1.000000 / 54.000000 |
| `bag_01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `bn_backholsterring` | body | `body_mesh` | 475 / 1.000000 / 475.000000 | 475 / 1.000000 / 475.000000 |
| `bn_backholsterring` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `bn_l_holsterring` | body | `body_mesh` | 479 / 1.000000 / 479.000000 | 479 / 1.000000 / 479.000000 |
| `bn_l_holsterring` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `bn_r_holsterring` | body | `body_mesh` | 479 / 1.000000 / 479.000000 | 479 / 1.000000 / 479.000000 |
| `bn_r_holsterring` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `bn_vestbackbelt` | body | `body_mesh` | 44 / 0.375006 / 16.500252 | 44 / 0.375006 / 16.500252 |
| `bn_vestbackbelt` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `cheek_l_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `cheek_l_middle` | head | `head_mesh` | 431 / 0.937499 / 92.570993 | 431 / 0.937499 / 92.570993 |
| `cheek_l_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `cheek_l_out` | head | `head_mesh` | 275 / 0.874998 / 57.918456 | 275 / 0.874998 / 57.918456 |
| `cheek_r_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `cheek_r_middle` | head | `head_mesh` | 444 / 0.874998 / 95.684260 | 444 / 0.874998 / 95.684260 |
| `cheek_r_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `cheek_r_out` | head | `head_mesh` | 290 / 0.874998 / 61.047395 | 290 / 0.874998 / 61.047395 |
| `event_pos` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `event_pos` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyebrow_l_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyebrow_l_middle` | head | `head_mesh` | 210 / 0.749996 / 60.257908 | 210 / 0.749996 / 60.257908 |
| `eyebrow_l_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyebrow_l_out` | head | `head_mesh` | 222 / 0.874998 / 71.410346 | 222 / 0.874998 / 71.410346 |
| `eyebrow_r_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyebrow_r_middle` | head | `head_mesh` | 211 / 0.749996 / 60.828168 | 211 / 0.749996 / 60.828168 |
| `eyebrow_r_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyebrow_r_out` | head | `head_mesh` | 228 / 0.937499 / 72.328389 | 228 / 0.937499 / 72.328389 |
| `eyelid_d_l_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_d_l_middle` | head | `head_mesh` | 99 / 1.000000 / 39.652338 | 99 / 1.000000 / 39.652338 |
| `eyelid_d_l_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_d_l_out` | head | `head_mesh` | 126 / 0.874998 / 51.835920 | 126 / 0.874998 / 51.835920 |
| `eyelid_d_r_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_d_r_middle` | head | `head_mesh` | 101 / 1.000000 / 41.671839 | 101 / 1.000000 / 41.671839 |
| `eyelid_d_r_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_d_r_out` | head | `head_mesh` | 131 / 0.937499 / 53.375051 | 131 / 0.937499 / 53.375051 |
| `eyelid_u_l_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_u_l_middle` | head | `head_mesh` | 114 / 1.000000 / 53.167926 | 114 / 1.000000 / 53.167926 |
| `eyelid_u_l_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_u_l_out` | head | `head_mesh` | 113 / 0.937499 / 46.277302 | 113 / 0.937499 / 46.277302 |
| `eyelid_u_r_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_u_r_middle` | head | `head_mesh` | 123 / 1.000000 / 53.878813 | 123 / 1.000000 / 53.878813 |
| `eyelid_u_r_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `eyelid_u_r_out` | head | `head_mesh` | 109 / 0.937499 / 43.382757 | 109 / 0.937499 / 43.382757 |
| `glabella_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `glabella_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `jawtip_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `jawtip_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_cheek_down` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_cheek_down` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eye_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eye_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eyebrow_01` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eyebrow_01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eyeside_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_eyeside_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_forehead_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_forehead_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_mouthside_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_mouthside_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sleeve` | body | `body_mesh` | 452 / 0.937499 / 423.749569 | 452 / 0.937499 / 423.749569 |
| `l_sleeve` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sup_elbow` | body | `body_mesh` | 50 / 0.562493 / 15.410132 | 50 / 0.562493 / 15.410132 |
| `l_sup_elbow` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sup_forearm_00` | body | `body_mesh` | 940 / 1.000000 / 302.909911 | 940 / 1.000000 / 302.909911 |
| `l_sup_forearm_00` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sup_forearm_01` | body | `body_mesh` | 226 / 1.000000 / 127.703273 | 226 / 1.000000 / 127.703273 |
| `l_sup_forearm_01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sup_knee` | body | `body_mesh` | 422 / 1.000000 / 195.437873 | 422 / 1.000000 / 195.437873 |
| `l_sup_knee` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `l_sup_upperarm_00` | body | `body_mesh` | 376 / 0.624994 / 138.456367 | 376 / 0.624994 / 138.456367 |
| `l_sup_upperarm_00` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_l_side` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_l_side` | head | `head_mesh` | 1562 / 0.351553 / 213.800107 | 1562 / 0.351553 / 213.800107 |
| `mouth_r_side` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_r_side` | head | `head_mesh` | 1491 / 0.507805 / 202.628046 | 1491 / 0.507805 / 202.628046 |
| `mouth_u_center` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_u_center` | head | `head_mesh` | 904 / 1.000000 / 284.187671 | 904 / 1.000000 / 284.187671 |
| `mouth_u_l_corner` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_u_l_corner` | head | `head_mesh` | 1565 / 0.937499 / 552.454215 | 1565 / 0.937499 / 552.454215 |
| `mouth_u_l_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_u_l_middle` | head | `head_mesh` | 1138 / 1.000000 / 305.175860 | 1138 / 1.000000 / 305.175860 |
| `mouth_u_r_middle` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `mouth_u_r_middle` | head | `head_mesh` | 1085 / 1.000000 / 292.214984 | 1085 / 1.000000 / 292.214984 |
| `neck_center` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `neck_center` | head | `head_mesh` | 1294 / 0.687495 / 238.303212 | 1294 / 0.687495 / 238.303212 |
| `neck_l_side` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `neck_l_side` | head | `head_mesh` | 1675 / 0.562493 / 302.672206 | 1675 / 0.562493 / 302.672206 |
| `neck_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `neck_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `neck_r_side` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `neck_r_side` | head | `head_mesh` | 1613 / 0.468742 / 297.492470 | 1613 / 0.468742 / 297.492470 |
| `nose_l_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `nose_l_out` | head | `head_mesh` | 1328 / 0.874998 / 334.422873 | 1328 / 0.874998 / 334.422873 |
| `nose_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `nose_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `nose_r_out` | head | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `nose_r_out` | head | `head_mesh` | 1309 / 0.937499 / 323.766827 | 1309 / 0.937499 / 323.766827 |
| `r_cheek_down` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_cheek_down` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eye_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eye_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eyebrow_01` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eyebrow_01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eyeside_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_eyeside_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_forehead_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_forehead_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_mouthside_normalmap` | body | `body_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_mouthside_normalmap` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sleeve` | body | `body_mesh` | 733 / 1.000000 / 643.218112 | 733 / 1.000000 / 643.218112 |
| `r_sleeve` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sup_elbow` | body | `body_mesh` | 70 / 0.624994 / 23.492226 | 70 / 0.624994 / 23.492226 |
| `r_sup_elbow` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sup_forearm_00` | body | `body_mesh` | 986 / 1.000000 / 225.329427 | 986 / 1.000000 / 225.329427 |
| `r_sup_forearm_00` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sup_forearm_01` | body | `body_mesh` | 229 / 1.000000 / 123.179904 | 229 / 1.000000 / 123.179904 |
| `r_sup_forearm_01` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sup_knee` | body | `body_mesh` | 434 / 1.000000 / 206.218921 | 434 / 1.000000 / 206.218921 |
| `r_sup_knee` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |
| `r_sup_upperarm_00` | body | `body_mesh` | 275 / 0.624994 / 86.695171 | 275 / 0.624994 / 86.695171 |
| `r_sup_upperarm_00` | body | `head_mesh` | 0 / 0.000000 / 0.000000 | 0 / 0.000000 / 0.000000 |

## Called-out helper and attachment nodes

Among changed joints, all `*_normalmap` nodes and changed `attach_*`, `event_pos`, and `attach_cam` have zero influenced vertices in both meshes and both exports. Searching all skin joints by these name patterns found one nonzero attachment: `attach_06` has 230 influenced vertices in `body_mesh`, maximum per-vertex weight 1.0, and summed weight 194.187381 in both exports; no matching helper or attachment has positive weight in `head_mesh`. Its parent did not change in CP5. The full per-joint table above includes every changed joint.

Machine-readable full results: `cp5_stored_export_verification.json`.
