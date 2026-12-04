# .md6mesh format notes (The Evil Within, Tango / id Tech 5)

Derived from the 71 samples in `inputs/md6_samples/`. All 71 parse with the cursor landing exactly on the
trailing magic at EOF (`md6mesh_parse.py`). Mixed endianness is real: string lengths are u32 LE,
all counts / floats / indices are BE.

## File layout

| Offset | Size | Field | Notes |
|---|---|---|---|
| 0x00 | 4 | magic `1A 36 4D 4D` ("\x1a6MM") | same 4 bytes are repeated as the LAST 4 bytes of the file |
| 0x04 | 4 | u32 BE stamp `54 5C 0E xx` | 0x545C0Exx.. = unix time (Nov 2014): build timestamp, not structural |
| 0x08 | 24 | 6 x f32 BE | constant default bbox (-16,-16,-16)..(16,16,16); NOT the mesh bbox |
| 0x20 | 9 | `01 00 00 00 00 00 00 00 05` | constant |
| 0x29 | 4 | u32 BE `nameTblRel` | 0x1A0 / 0x300 / 0x470 / ... ; joint names start at `0x2D + nameTblRel` |
| 0x2D | 3 | `01 A0 00`-like | duplicate of the above (u16) + 0 |
| 0x30 | 1 | u8 `nJoints` | verified against name parse (2 .. 135) |
| 0x31 | 2 | hash-like | varies per file, not needed |
| 0x33.. | | misc table (offset tables of u16, floats 1.0 x N, zeros) up to `nameTblRel+0x2D` | all of it ignored; contains default-pose / constant data (same in every file of the same tier) |
| names | | `nJoints` x { u32 LE len, ASCII name } | e.g. origin, pelvis, prop_00, rotate_00, handle_rotate_00, trajectory |
| after names | `32t-4n+1` | zero padding | `t = ceil(nJoints/8)`, n = nJoints |
| | `8t-1` | u8 permutation-ish list (e.g. `01 03 04 05 02 06 07`) | meaning unknown (joint ordering?) |
| IBM table | `48 * 8t` | 8t x 12 x f32 BE | row-major 3x4 matrices, `[r00 r01 r02 tx / r10.. ty / r20.. tz]`. Entries >= nJoints are identity. These are INVERSE BIND matrices (model->joint): e.g. bg0309 "body" has tz = -384 and the stake spans z 0..384. |
| mesh bbox | 24 | 6 x f32 BE | model bbox (min xyz, max xyz) |
| | 4 | u32 BE `nSub` | |
| submeshes | | `nSub` records | below |
| mat table | 4 | u32 BE `nMat` (== nSub in all samples) | |
| | | `nMat` x { u32 LE len, material path, u32 BE index, 7 x 00, u8 ? } | the trailing u8 (e.g. 9A, C3, 7C, 25) looks like a hash/flag; unknown |
| end | 4 | magic `1A 36 4D 4D` | |

Total bytes between names-end and mesh bbox = `424*t - 4*nJoints` (validated on all 71 files, tiers t = 1..17).
(The header byte at 0x37 looks like a tier count but disagrees for n >= 34, so it is not used.)

## Submesh record

| Size | Field |
|---|---|
| 4 | u32 LE `nameLen`, then `name` (geometry/mesh name, e.g. `door_model__`) |
| 4 | u32 LE `matLen`, then `material` path (e.g. `models/envobjects/oda/prop/or_safebox_02_b_ng`) |
| 1 | u8 flags = 1 in every sample |
| 4 | u32 BE `vcount` |
| 4 | u32 BE `tricount` (NOT index count) |
| 24 | 6 x f32 BE submesh bbox (min, max); every vertex lies inside it (checked, all 170 submeshes) |
| 32*vcount | vertices (below) |
| 6*tricount | u16 BE indices, `3*tricount` of them, **triangle LIST**, no restart markers; max index < vcount everywhere |
| 11 | trailer: `00 00 00 00 | 00 nn | 00 00 00 00 00` where `nn` = nJoints (u16 BE at +4). Identical for every submesh of a file |

Earlier guess in the task text (u32 LE a, u32 LE vcount, u8 tris) was just a mis-read of this: `01 | vcount BE | tris BE`.

## Vertex (32 bytes)

| Off | Size | Field |
|---|---|---|
| 0  | 12 | x,y,z f32 BE, MODEL space, bind pose |
| 12 | 8  | u,v f32 BE (V not flipped, tiles beyond 0..1 e.g. v=-5.58 on bg0309) |
| 20 | 3  | packed normal `(b-128)/127` per axis (renormalise) |
| 23 | 1  | 0 for rigid verts; multiples of 16 (0x10..0xF0) on skin-blended verts -> probably packed secondary weights (UNVERIFIED) |
| 24 | 3  | packed tangent `(b-128)/127` |
| 27 | 1  | 0x00 or 0xFF -> bitangent sign (UNVERIFIED) |
| 28 | 4  | 4 x u8 joint indices, **1-based** into the joint-name / IBM list (0 = none). Rigid props: all four equal (bg0405 door = 4 = `rotate_00` (hinge), handle = 5 = `handle_rotate_00`, body = 1 = `origin`; bg0309 stake = 3 = `body`, whose IBM translation is -384z). Characters: mixed 4-tuples, weights not stored in an obvious place (see byte 23). |

Same 20-byte pos/uv + normal/tangent layout as LMB, but 3 bytes of normal/tangent instead of 4 meaningful ones, and the trailing 4 bytes are joint indices rather than colour.

## Spatial conventions

* Vertices are already in MODEL (bind-pose) space; do **not** apply IBMs. Evidence: submesh bboxes equal vertex extents; bg0405's door verts sit at the hinge position implied by `-IBM[rotate_00]` = (1.38, 42.5, 38.8); stake z 0..384 with IBM tz = -384; characters are a clean A-pose.
* Z is up. All 71 decls have `offset ( 0 0 0 )`.
* Units: not proven to be LMB render units. Examples: bg0405 locker 39.6 x 45.0 x 48.0 (x = depth), pl0000 (Sebastian, the player) 93 tall, pl4200 (a side character with sunglasses, not the player) 92 tall, bg0309 stake 384 tall (3*128). Ratio to LMB render units must be calibrated against a placed instance (open question).
* Winding / normals: stored normals are **opposite** to the geometric normal `cross(b-a, c-a)` of the stored triangle order in 99.7% of 99,144 triangles (mean signed dot -0.83, mean |dot| 0.83, 95% below -0.5; per-file mean|dot| 0.84-1.0; flat-shaded bg0523/24 = 1.000). So stored triangles are clockwise w.r.t. normals in a right-handed xyz frame; emit (a, c, b) to get CCW-outward. (Do not trust the normal sign convention if your target is mirrored, e.g. Y-up conversion.)

## Open questions

* Meaning of the 0x33..names header table, the `8t-1` byte list, byte 23 / 27 of the vertex, the last byte of each material entry.
* Skin weights for multi-joint verts (probably byte 23).
* Scale relation to LMB render units.
