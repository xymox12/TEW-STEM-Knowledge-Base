# Stored mesh hierarchy candidate

`scripts/build_stored_hierarchy.py` reads the verified locator-derived parent arrays from the primary body and head meshes and writes a separate `config.WORK/rig/hierarchy_stored.json`. It does not modify `config.WORK/rig/hierarchy.json`. The generated file keeps the exporter-facing hierarchy schema (`joints` and `parent` fields) and adds the two exact source parent maps and merge/restriction metadata. Each joint and link records `stored_parent_source_tree` and the source resource/hash/offset/encoding. The link rows intentionally omit CP1 parent-dependent bone lengths, blend-adjacency counts, and preorder flags; consult the untouched `rig/hierarchy.json` for that inferred-edge evidence. The stored tree's leaf count is recomputed as **149**.

The source arrays contain 161 body nodes and 79 head nodes, including `origin`. Their name union is exactly 219 nodes, with 21 shared names. The merge uses the body table for body nodes and all shared names, and the head table for the 58 head-only names. The result is a single-root, connected, acyclic named tree.

## Restriction checks

The body source restriction matches all **160/160** non-root source parent edges directly. The head source restriction matches all **78/78** edges after contracting nodes outside the head source set. Its direct-parent count in the unified tree is 77/78 because `spine_02` has different immediate parents in the two source files: body says `spine_01`, head says `origin`. In the unified body-master tree, the head restriction suppresses body-only `spine_01`, `spine_00`, and `pelvis`, recovering head's `spine_02 → origin` edge exactly. Both root entries are `origin` with no parent. The generator fails if either contracted restriction does not match exactly.

The primary arrays are signed 16-bit big-endian with root sentinel `-1`, located at body byte 6813 and head byte 3293. Primary payload SHA-256 values are:

| Source | SHA-256 | Nodes |
|---|---|---:|
| `characters/pl/pl0000/model/pl0000_ng.md6mesh` | `1ac4beb5b2d2aed2ea06bf117906eac5ce17aca5783c19db796e834f0b63e385` | 161 |
| `characters/pl/pl0010/model/pl0010_ng.md6mesh` | `0f86898566c3863c523f1450a7eae8d82ef155f511645d4bef59d20b89f98eae` | 79 |

## Full parent diff from the current hierarchy

The ignored work-folder file `config.WORK/hierarchy_search/hierarchy_stored_full_diff.json` contains the complete machine-readable list, including source set, old parent, and stored parent. There are **67 changed joints** versus the current `rig/hierarchy.json`: 40 body-source rows and 27 head-source rows. `∅` denotes no parent.

### Body source changes (40)

| Joint | Current parent → stored parent |
|---|---|
| `attach_07` | `r_hand` → `attach_00` |
| `attach_cam` | `pelvis` → `origin` |
| `attach_em00` | `origin` → `trajectory` |
| `attach_em01` | `origin` → `trajectory` |
| `attach_em02` | `origin` → `trajectory` |
| `attach_l_hand` | `r_hand` → `attach_00` |
| `bag_01` | `bag_00` → `pelvis` |
| `bn_backholsterring` | `l_backstrap` → `spine_02` |
| `bn_l_holsterring` | `l_shoulder` → `bn_l_shoulder` |
| `bn_r_holsterring` | `r_shoulder` → `bn_r_shoulder` |
| `bn_vestbackbelt` | `spine_01` → `spine_00` |
| `event_pos` | `pelvis` → `origin` |
| `glabella_normalmap` | `head` → `origin` |
| `jawtip_normalmap` | `head` → `origin` |
| `l_cheek_down` | `jaw` → `head` |
| `l_eye_normalmap` | `head` → `origin` |
| `l_eyebrow_01` | `l_eyebrow_00` → `head` |
| `l_eyeside_normalmap` | `head` → `origin` |
| `l_forehead_normalmap` | `head` → `origin` |
| `l_mouthside_normalmap` | `head` → `origin` |
| `l_sleeve` | `l_sup_forearm_00` → `l_forearm` |
| `l_sup_elbow` | `l_forearm` → `l_upperarm` |
| `l_sup_forearm_00` | `l_hand` → `l_forearm` |
| `l_sup_forearm_01` | `l_hand` → `l_forearm` |
| `l_sup_knee` | `l_shin` → `l_thigh` |
| `l_sup_upperarm_00` | `l_upperarm` → `l_shoulder` |
| `neck_normalmap` | `head` → `origin` |
| `nose_normalmap` | `head` → `origin` |
| `r_cheek_down` | `jaw` → `head` |
| `r_eye_normalmap` | `head` → `origin` |
| `r_eyebrow_01` | `r_eyebrow_00` → `head` |
| `r_eyeside_normalmap` | `head` → `origin` |
| `r_forehead_normalmap` | `head` → `origin` |
| `r_mouthside_normalmap` | `head` → `origin` |
| `r_sleeve` | `r_sup_forearm_00` → `r_forearm` |
| `r_sup_elbow` | `r_forearm` → `r_upperarm` |
| `r_sup_forearm_00` | `r_hand` → `r_forearm` |
| `r_sup_forearm_01` | `r_hand` → `r_forearm` |
| `r_sup_knee` | `r_shin` → `r_thigh` |
| `r_sup_upperarm_00` | `r_upperarm` → `r_shoulder` |

### Head-only source changes (27)

| Joint | Current parent → stored parent |
|---|---|
| `cheek_l_middle` | `cheek_l_in` → `head` |
| `cheek_l_out` | `cheek_l_middle` → `head` |
| `cheek_r_middle` | `cheek_r_in` → `head` |
| `cheek_r_out` | `cheek_r_middle` → `head` |
| `eyebrow_l_middle` | `eyebrow_l_in` → `head` |
| `eyebrow_l_out` | `eyebrow_l_middle` → `head` |
| `eyebrow_r_middle` | `eyebrow_r_in` → `head` |
| `eyebrow_r_out` | `eyebrow_r_middle` → `head` |
| `eyelid_d_l_middle` | `eyelid_d_l_in` → `eyelid_d_l` |
| `eyelid_d_l_out` | `eyelid_d_l_middle` → `eyelid_d_l` |
| `eyelid_d_r_middle` | `eyelid_d_r_in` → `eyelid_d_r` |
| `eyelid_d_r_out` | `eyelid_d_r_middle` → `eyelid_d_r` |
| `eyelid_u_l_middle` | `eyelid_u_l_in` → `eyelid_u_l` |
| `eyelid_u_l_out` | `eyelid_u_l_middle` → `eyelid_u_l` |
| `eyelid_u_r_middle` | `eyelid_u_r_in` → `eyelid_u_r` |
| `eyelid_u_r_out` | `eyelid_u_r_middle` → `eyelid_u_r` |
| `mouth_l_side` | `jaw` → `head` |
| `mouth_r_side` | `jaw` → `head` |
| `mouth_u_center` | `mouth_u_r_middle` → `head` |
| `mouth_u_l_corner` | `mouth_u_l_middle` → `head` |
| `mouth_u_l_middle` | `mouth_u_center` → `head` |
| `mouth_u_r_middle` | `mouth_u_r_corner` → `head` |
| `neck_center` | `jaw` → `head` |
| `neck_l_side` | `jaw` → `head` |
| `neck_r_side` | `jaw` → `head` |
| `nose_l_out` | `nose_l_in` → `head` |
| `nose_r_out` | `nose_r_in` → `head` |

The affected attachments and helper nodes are also taken directly from their source mesh arrays; their new parents should be treated as the stored hierarchy, not as a statement about how a runtime uses each helper. For the separate prop relationship, `player_floating.decl` declares the `pl/pl0010.md6` prop's `head` tag at zero translation / identity rotation with `parent "origin"`. That is attachment metadata, distinct from skeletal parent edges.

## Export command

The exporter retains its existing inferred-hierarchy default. To explicitly select the generated alternative, the exact proposed command is:

```powershell
python scripts\export_character_rigged.py --hierarchy rig\hierarchy_stored.json --out out\sebastian_rigged_stored.glb
```

No export was run as part of this checkpoint. To reproduce only the stored hierarchy and diff:

```powershell
python scripts\build_stored_hierarchy.py
```
