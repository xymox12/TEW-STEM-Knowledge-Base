# Mesh formats used by map objects: LMB (`.bmodel`) and MD6 (`.md6mesh` / `.bmd6model`)

Summary. Static map meshes are LMB blobs (`\x18LMB`, `generated/models/**/*.bmodel`). Animated props, doors,
gimmicks and characters are MD6 blobs (`\x1a6MM`, `.bmd6model` in the package; `.md6mesh` on disk in the
dev samples). MD6 vertices are 32 bytes [data]; LMB vertices are 32 bytes as well ~~[assumption]~~ → [data] (all 684 cached LMBs parse; placed glTF matches `(M @ v + origin) / 128` with 0 error over 3,853 placements, s.1 and s.1b) (2026-11-24, review); that the MD6 layout is "the same as LMB" plus a 4-byte joint block is the MD6 doc's wording. Vertices are in render units
(128 render units = 1 map unit). The LMB header and material table are only partly documented here; the
parsers are the reference (`lmb_parse.py`, `md6mesh_parse.py`, and the exporter `tew_gltf_export.py`).
Character meshes (`generated/nextgen/characters/**`) are covered by `character_rig.md`.

Evidence tags: [data] checked on shipped files, [static] exe, [assumption] unverified.

## 1. LMB (`\x18LMB`, static mesh)

Magic `18 4C 4D 42` [data]. Empty stubs are 16 bytes with 0 submeshes (`_area0.bmodel`, `proc`) [data].
Parser: `lmb_parse.py`; `SubMesh` has `.topology` and `.triangles()`. All 684 cached LMBs parse [data, save_entity_pipeline 2026-11-11].

### 1a. Submesh record (corrected 2026-11-11)

~~Submesh metadata is a 72-byte block~~ → metadata is **40 bytes**, followed by the vertices, the u16 index buffer and a
**32-byte footer**. The 72 bytes were 40 + 32, so the next submesh was still found, but every vertex was shifted by one
byte, the index buffer was read 16 indices late and the last "vertex" was index data. Fix commit recorded as the
`lmb_parse.py` change with backups `*.bak_20261111` [data, save_entity_pipeline].

| Part | Notes |
|---|---|
| 16-byte header before the metadata | ~~`flags` (31 or 543) is read from the 40-byte metadata~~ → BE u32 `marker`, `vertexCount`, `indexCount`, `flags`, in that order, right after the LE name (2026-11-17, [code, lmb_parse.py l.110-118]). |
| 40-byte metadata | skipped by the reader; field contents not documented [assumption] |
| second header variant | `marker = 1` instead of `0xFFFFFFFF`; accepted since 2026-11-11 (fixed 5 save-room prefabs: `cell_00_ng`, `kt_chairroom`, `archway_frame`, `reception_counter`, archive newspapers) [data] |
| vertices | 32 bytes each (layout 1b) [data] |
| u16 index buffer | see 1c |
| 32-byte footer | skipped [data] |

Submeshes with non-finite vertices are skipped (NaN fix) [data]. Occluder submeshes are dropped by the exporter [data].

### 1b. Vertex (32 bytes)

| Offset | Size | Field | Evidence |
|---|---:|---|---|
| 0 | 12 | x, y, z float32 (render units, model space) | [data] |
| 12 | 8 | u, v float32 (raw, **not** flipped; V is not flipped) | [data, plaster/floor check] |
| 20 | 3 | normal, `(b - 128) / 127` per byte; renormalise | [data, mean |dot| 0.85-0.997 vs face normals] |
| 23 | 1 | padding (not in this table) | [assumption] |
| 24 | 4 | tangent bytes; **not exported** (bytes 24..27) | [data] |
| 28 | 4 | not exported; read as colour in the LMB layout | [assumption] |

Note: the MD6 vertex uses bytes 23-27 differently (section 2b). Do not reuse one reader for both without a flag.

### 1c. Index buffer and topology

| flags | topology | index count | notes |
|---:|---|---|---|
| 31 | triangle **list** | ~~index count == vertex count~~ → index count is 3 × triangle count, unrelated to vertex count: 165 of 222 list submeshes in ch8 have ic ≠ vc, all ic are multiples of 3 and no index is out of range (2026-11-17, rebuild test BUILD_LOG D1) [data] | no `0xFFFF` restart [data] |
| 543 | triangle **strip** | - | `0xFFFF` restarts [data] |

- `flags == 31` lists are stored with the **opposite winding** to their normals; `tew_gltf_export.py` reverses them [data].
- Saveroom shell check: naive strip reading gave 18,507 bogus triangles; with the topology fix, 5,952 clean triangles [data].

### 1d. Units and transform

- Exporter divides by 128 (`world = axis * vertex + origin`, then `/128`), giving map units. The axis is applied as
  **rows** (see `entitysource.md` 4) [data].
- Checks: placed glTF vs `(M @ v + origin) / 128` gives 0 error over 3,853 placements [data, save_entity_pipeline].

## 2. MD6 (`\x1a6MM`, animated prop / door / gimmick / character)

Magic `1A 36 4D 4D` at offset 0 and as the last 4 bytes [data]. Parser: `md6mesh_parse.py`. All 71 dev samples parse with the
cursor landing exactly on the trailing magic [data, md6mesh_format]. Mixed endianness: string lengths are u32 LE; counts,
floats and indices are BE [data].

### 2a. File layout

| Offset | Size | Field | Notes |
|---|---:|---|---|
| 0x00 | 4 | magic `1A 36 4D 4D` | repeated at EOF |
| 0x04 | 4 | u32 BE stamp `54 5C 0E xx` | Unix time (Nov 2014): build stamp, not structure |
| 0x08 | 24 | 6 x f32 BE | constant default bbox (-16..16); **not** the mesh bbox |
| 0x20 | 9 | `01 00 00 00 00 00 00 00 05` | constant |
| 0x29 | 4 | u32 BE `nameTblRel` | joint names start at `0x2D + nameTblRel` |
| 0x30 | 1 | u8 `nJoints` | 2..135 in samples [data] |
| 0x31 | 2 | hash-like | not needed |
| 0x33.. | | misc table (u16 offsets, 1.0 floats, zeros) | ignored |
| names | | `nJoints` x {u32 LE len, ASCII} | e.g. `origin`, `pelvis`, `prop_00`, `rotate_00`, `handle_rotate_00`, `trajectory` |
| after names | `32t-4n+1` bytes | zero padding | `t = ceil(nJoints / 8)` |
| | `8t-1` bytes | u8 list (e.g. `01 03 04 05 02 06 07`) | meaning unknown |
| IBM table | `48 * 8t` bytes | 8t x 12 f32 BE (3x4 row-major) | inverse bind matrices (model -> joint); entries >= nJoints are identity |
| mesh bbox | 24 | 6 x f32 BE | model bbox |
| | 4 | u32 BE `nSub` | |
| submeshes | | `nSub` records | 2b |
| material table | 4 + | u32 BE `nMat` (draw entries, usually > `nSub`) then `nMat` x {u32 LE len, path, u32 BE submesh index, u32 BE first vertex, u32 BE last vertex} | a draw list, not one entry per submesh; see s.2c-bis (2026-12-01) |
| end | 4 | magic | |

Check: bytes between names end and mesh bbox = `424 * t - 4 * nJoints` (all 71 files) [data].

### 2b. Submesh record

| Size | Field |
|---:|---|
| 4 + n | u32 LE `nameLen`, geometry name (e.g. `door_model__`) |
| 4 + m | u32 LE `matLen`, material path (e.g. `models/envobjects/oda/prop/or_safebox_02_b_ng`) |
| 1 | flags = 1 in every sample |
| 4 | u32 BE `vcount` |
| 4 | u32 BE `tricount` (triangle count, not index count) |
| 24 | 6 x f32 BE submesh bbox; every vertex lies inside (170 submeshes checked) |
| 32 * vcount | vertices (2c) |
| 6 * tricount | u16 BE indices, `3 * tricount` of them, **triangle list**, no restarts; max index < vcount |
| 11 | trailer `00 00 00 00 | 00 nn | 00 00 00 00 00`, `nn` = nJoints (u16 BE at +4), same for every submesh of a file |

### 2c. Vertex (32 bytes)

| Off | Size | Field |
|---:|---:|---|
| 0 | 12 | x, y, z float32 BE, **model space, bind pose** |
| 12 | 8 | u, v float32 BE (V not flipped; tiles beyond 0..1, e.g. v = -5.58 on `bg0309`) |
| 20 | 3 | packed normal, `(b - 128) / 127` per axis (renormalise) |
| 23 | 1 | 0 on rigid verts; multiples of 16 on skin-blended verts; ~~probably packed secondary weights [assumption]~~ → the weight byte for characters (`formats/character_rig.md` s.3 and s.13.2, [data]; the 3/4-bone decode is CHR-O01, best supported) (2026-11-24, review) |
| 24 | 3 | packed tangent `(b - 128) / 127` |
| 27 | 1 | bitangent sign, 0x00 or 0xFF [assumption] |
| 28 | 4 | 4 x u8 joint indices, **1-based** into the joint-name / IBM list (0 = none) |

Rigid props: all four indices equal (e.g. `bg0405` door = 4 `rotate_00`, handle = 5 `handle_rotate_00`, body = 1 `origin`).
Characters: mixed 4-tuples; ~~weights are not in an obvious place~~ → weight byte 23 and the id-to-slot permutation (`formats/character_rig.md` s.3; the map doc stays correct for props) (2026-11-24, review) [data, md6mesh_format].

### 2c-bis. Material table = draw list (2026-12-01)

~~`nMat` is the submesh count and each entry ends with `7 x 00, u8`.~~ → `nMat` is the
number of **draw entries** and is usually greater than `nSub`; the last 8 bytes are two
`u32 BE` vertex bounds. Entry:

```
u32 LE  path length
char[]  material path
u32 BE  submesh index
u32 BE  first vertex (inclusive)
u32 BE  last vertex (inclusive)
```

Evidence: in all 47 MD6 meshes under
`Command_console\dump\texture_import\survey\accessories\md6\`, each entry's vertex range
tiles its submesh exactly (0..vcount-1, contiguous, no overlap) and its triangles are a
contiguous block of the index buffer (0 failures). `pl0000_ng` has 31 submeshes and 60
draw entries; the four boot draws are `m_boots2__bt` ranges 0..247, 248..495, 496..633,
634..868. The submesh record (s.2b) repeats the same material path. The 8-byte tail is
consumed by every existing parser, so only the interpretation changes, not the cursor.
[data; `survey/shoes/shoes_model_audit.py`]

Consequence: a surface can be given its own material by editing its draw entry's path
(this is how the shoes isolation works; `experiments/shoes_isolation_2026-12-01.md`).
The exporters read only the submesh record path; record and draw paths are identical in
every sampled model, so no current export is wrong, but a model with per-draw materials
would be merged (TEX-OI-55).

### 2d. Spatial conventions

- Vertices are already in **model (bind-pose) space**. Do **not** apply the IBMs. Evidence: submesh bboxes equal vertex
  extents; `bg0405` door verts sit at the hinge implied by `-IBM[rotate_00]` = (1.38, 42.5, 38.8); the `bg0309` stake spans
  z 0..384 with IBM tz = -384 [data].
- The exporter writes the bind pose only [data, save_entity_pipeline].
- Z up. All 71 decls have `offset (0 0 0)` [data].
- Winding: stored normals are opposite to the geometric normal `cross(b - a, c - a)` in 99.7% of 99,144 triangles.
  Emit (a, c, b) to get CCW outward. Do not trust the sign if the target is mirrored (Y-up conversion) [data].
- Units: not proven to equal LMB render units. Examples: `bg0405` locker 39.6 x 45.0 x 48.0; `pl0000` 93 tall; `bg0309` stake
  384 tall (3 x 128). Ratio to LMB render units needs calibration against a placed instance [open].

### 2e. Where md6 is used in the map export

- Key lockers (`idGimmick_ItemBox`, `bg0405`), doors, gimmicks and damageables use `.md6` decls -> `.md6mesh` [data].
- `build_placements.py` puts 155 md6 placements in chapter 6 (~~3,929 LMB + 155 md6 = 4,084 placements, 638 meshes~~ → save-route figures of 2026-11-11; the package route places 6,290 mesh placements in chapter 6, pipelines/map_export.md s.2.3 (2026-11-24, review)) [data].
- The exporter detects the magic and writes the bind pose [data].
- ~~Resolver order for `.md6`: `.bmd6model`, `<stem>_ng`, then the `mesh` line of `generated/decls/md6def/<stem>.md6.decl` [data].~~ → not a sequence with fallbacks: the base and `_ng` names are one candidate pool, and the md6def `mesh` line is used only when that pool is empty (next line; formats/entitysource.md s.6 animated block) (2026-11-25, cold-read resolver).
- Coded rule (2026-11-17, `extract_md6`): the md6 names are matched by basename in any folder (`<base>.bmd6model`, `<base>.md6mesh`, and `<base>_ng.*`, all in one pool); a full-path match only ranks first; no folder is derived from the model string. The md6def decl is looked up at its exact folder path. Cache file: `<entry basename without extension>.md6mesh`. Full order: formats/entitysource.md s.6 (animated) and s.6a.

## 3. Open items

- LMB header and the material table (only the submesh path is documented here).
- LMB bytes 23 and 28-31: the colour meaning is not confirmed.
- MD6: meaning of the `0x33..names` table, the `8t-1` byte list, ~~byte 23 and~~ byte 27 of the vertex (byte 23 is the weight byte, see 2c), the last byte of each material entry.
- MD6 skin weights for multi-joint vertices.
- MD6 unit relation to LMB render units.

## Sources

- `tew_map_export/docs/md6mesh_format.md` (identical in both copies, 2026-11-12)
- `save_entity_pipeline.md (not in this repo)` (LMB fix 2026-11-11, glTF export, md6 section)
- `history/claude_project/stage5_agent_prompt.md`, `stage7_agent_prompt.md` (resolver rules, magic table)
- `history/claude_project/save_free_entities_finding.md` (md6 resolver, package layout)
- `history/claude_project/fileroom_review_2026-11-16.md` (saveroom shell and rendering checks)
- Character meshes: `formats/character_rig.md`


## Character-side additions (2026-11-17)

Character `.bmd6model` files use this same container (`\x1a6MM`, BE floats and indices, LE name lengths). The fields the character reader adds are in `formats/character_rig.md` section 13:

- Joint names, a slot permutation (`8t-1` bytes at `IBM - (8t-1)`), 8t IBM entries (48 bytes each at `bbox - 384t`), and a stored parent array (`int16 BE`) at the absolute locator `0x5D + 40 x 8t`. The parent array lies in the header block before the name table, not after the IBM.
- Vertex byte 23 is the weight byte for characters (2-bone: `(b >> 4)/16` is the second joint's weight). Bytes 28..31 are 1-based joint ids, mapped to slots through the permutation.
- Submesh and material-table layout here is the one the character reader uses unchanged (`md6mesh_parse.py`), checked on `pl0000_ng` (1,804,406 B, 161 joints) on 2026-11-17.

## 4. Parser rules as coded (2026-11-17)

Sources: `tew_map_export/scripts/lmb_parse.py`, `md6mesh_parse.py`, `tew_gltf_export.py`. [code] unless marked.

### 4a. LMB (`\x18LMB`)
- Header: magic at 0; u32 at 4 (version/flags, unused); **BE u32 `numSubmeshes` at 8**; submeshes start at **12**. The
  material table after the last submesh is not parsed. [code, lmb_parse.py l.101-109, 138]
- Per submesh: LE u32 `nameLen` (0 < n < 512), name (latin-1; this is the material path used for decl lookup);
  then 4 BE u32: `marker` (not checked; `FFFFFFFF` or `1`), `vertexCount`, `indexCount`, `flags`; then 40 bytes of metadata
  (skipped); then `vertexCount` x 32 bytes; then `indexCount` x **BE u16** indices; then a 32-byte footer.
  Validity: counts below 10,000,000 / 50,000,000, flags below 1,000,000, a name length of 1..511, and the submesh must end inside the file. [code l.110-134] A failed check raises `ValueError` from `lmb_parse.parse` for the **whole file**; it is not a per-submesh skip. `tew_gltf_export.build_mesh` catches it, counts `bad_lmb`, and the placement is dropped at stage B (`tew_gltf_export.py` l.142-145, `mesh_for` l.457-472) (2026-11-25, cold-read resolver). So "no LMB submesh is skipped except skip_material or non-finite" holds for every file that passes these checks; whether any shipped file fails them is not recorded in the KB (the 1,341 stage B skips are all accounted for as 1,235 `skip_material` plus 106 `no_vertices`, pipelines/map_export.md s.5.1, so a `bad_lmb` count is not expected) [assumption].
- Vertex (32 bytes): BE f32 x, y, z (render units, Z-up, mesh-local) at 0-11; BE f32 u, v at 12-19 (no flip); bytes
  20-22 are the normal, `(b-128)/127` per byte, then renormalised (read by `tew_gltf_export.read_normals`, l.73-86);
  bytes 23-27 (tangent) and 28-31 (RGBA) are not used. [code lmb_parse l.130; tew_gltf_export l.73-86]
  **The three normal bytes belong to each 32-byte vertex** — a vectorised reader must index `off + 32*i + 20` for vertex `i`; a single contiguous read of `3*n` bytes from `off+20` mixes tangent/colour bytes and later vertices. A 2026-11-27b rebuild made that stride error and every one of the 1,591 ch9 NORMAL accessors differed (POSITION, UV and indices still exact); the same applies to MD6 vertices (s.2c). [code, `lmb_parse`/`tew_gltf_export.read_normals`; data, `<rebuild_test>\map_06_full_exporter_2026-11-27b\comparer\report.json`]
- Topology: `flags == 31` is a triangle list. `flags == 543`, or any `0xFFFF` in the index buffer, is a strip with
  restarts. Order of tests as coded (2026-11-25, cold-read resolver) (`lmb_parse.topology_of` l.86-94): (1) any `0xFFFF` in the indices: strip, whatever the flags; (2) `flags == 31` and index count a multiple of 3: list; (3) `flags == 543`: strip; (4) any other flags: list when the index count is a multiple of 3, else strip. Strip winding: triangles restart at `0xFFFF`; within a run, the i-th triangle is ~~`(a,b,c)` when `i` is even and `(a,c,b)` when odd~~ → `(a,c,b)` when `i` is even and `(a,b,c)` when `i` is odd. `i` counts from 0 at the run start and dropped triangles still count (2026-11-17). Evidence: `lmb_parse.triangles` tests `len(strip)`, which equals `i + 3`, so its first triangle is `(a,c,b)` [code lmb_parse.py l.96-118]. The exporter's output agrees with the stored normals on 446,562 of 446,683 triangles in the 595 strip primitives of ch8, and the opposite parity disagrees on the same triangles [data, rebuild test]. Clarified (2026-11-25, map_03 rebuild comparison): the 595 strip primitives hold **447,085** triangles; 446,683 is the subset whose three vertex-normal dots are not all zero — 446,562 agree, 121 disagree, 402 have all three dots zero; a sum-of-dots sign rule over all 447,085 reproduces the recorded numbers exactly, and the 2026-11-25 comparison found 0 index mismatches against the fresh reference glb on all 783 ch8 primitives [data, `sign_rules.py` reproduction, comparer]. Triangles with a repeated index or an index >= vertexCount are dropped.
- Exporter: list triangles are written as `(a,c,b)` (`tris[:, [0,2,1]]`); strip triangles are written as yielded. Positions
  are `vertex/128`. Submeshes whose material name contains `clip`, `occluder`, `heathaze`, starts with `textures/common/`,
  or is a leak, splatter or bloodshader decal are skipped (`skip_material` l.88-96; the test runs on the lowercased name, case-insensitive — map_export.md s.5.1 is the rule's home; 2026-11-25, map_03 rebuild comparison). Submeshes with a non-finite vertex are
  skipped. [code tew_gltf_export.py l.124-195]

### 4b. MD6 (`\x1a6MM`, `.bmd6model` / `.md6mesh`)
- Magic at 0 and as the last 4 bytes; the parse must end at `file_size - 4` (strict). [code md6mesh_parse.py l.67-145]
- Header: BE stamp at 4; two BE f32 x3 default bounds at 8 and 20; `nJoints = d[0x30]`; joint names start at
  file offset `names_off = BE_u32(d, 0x29) + 0x2D` (read the u32 at 0x29, then add 0x2D; `md6mesh_parse.py` l.77), each LE u32 length (0 < n < 256) and ASCII (decoded latin-1). `p` below is the offset after the last name, as the name loop leaves it (l.78-85). Other header fields the reader uses: the stamp BE u32 at 4, bounds BE f32 x3 at 8 and 20, and `d[-4:]` must equal the magic. Limits: `vcount <= 1,000,000`, `tricount <= 5,000,000` (l.106) (2026-11-25, cold-read resolver). [code l.73-85]
- Tiers: `tier = ceil(nJoints/8)`, `cap = 8*tier`. The mesh bounds start at `p + 424*tier - 4*nJoints`, where `p` is the end
  of the names. Inverse bind matrices are at `bounds - 48*cap`, 12 BE f32 each. They are read but **not applied**. [code l.86-94]
- Mesh bounds: 6 BE f32; `nSub` = BE u32 at bounds+24; submeshes from bounds+28. [code l.94-96]
- Submesh: LE u32 `nameLen` + name; LE u32 `matLen` + **material path** (the path used for decl lookup; it is per submesh,
  not from the table); u8 flags; BE u32 `vcount`, BE u32 `tricount`; 24-byte bounds (6 BE f32); `vcount` x 32-byte vertices;
  `3*tricount` BE u16 indices (a list, no restarts); an 11-byte trailer. [code l.98-128]
- Vertex: BE f32 x, y, z (bind pose, model space) at 0; BE f32 u, v at 12; normal bytes 20-22; byte 23 = skin byte
  (unused by the map export); tangent 24-26; joint bytes 28-31, 1-based (not used by the map export). [code l.114-122]
- Material table after the submeshes: BE count, then per entry LE length, path, BE index, 8 extra bytes (7 zero bytes plus one unknown byte, s.2a). Consume the table so the cursor lands exactly at `file_size - 4`; the parse must end there. [code l.129-138; the 2026-11-28 builder's `LE length + path + BE index + 8 bytes` consumption matched every cached ch9 MD6 payload]
- Exporter: list winding `(a,c,b)`; positions `/128` (the same divisor as LMB; the units are not calibrated, see section 3); rebuild check 2026-11-17: md6 positions equal the exporter's exactly for every md6 mesh in ch8 (a reproduction check, not a calibration);
  normals renormalised; `JOINTS_0` and `WEIGHTS_0` dropped; written as static bind pose. [code tew_gltf_export.py l.124-195]

## 5. Submesh material names (E2E test A, 2026-11-18)
- LMB: submesh name = decl material path (1,516 of 1,516 in chapter 9). MD6: submesh name = LWO surface name (no decl); the decl key is the submesh `material` field (75 of 75 path-style in chapter 9). Full rule and evidence: `formats/decl_material.md` s.10.
