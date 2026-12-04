# CP2 hierarchy encoding search

## Result

The CP2 scan found a replicated parent array in the `.md6mesh` misc-table area. It is an exact parent map in joint-slot order, stored as signed 16-bit big-endian values with root sentinel `-1`. The scan does not infer this solely from agreement with the CP1 rig: the map is rooted, reconstructs strict slot-order depth-first preorder, follows the same size-dependent locator in every unique mesh payload, and reproduces 61/61 frozen body anchors.

| Set | N | Candidate array start | Bytes | Root convention | Anchor agreement | CP1 pre-tiebreak parent agreement |
|---|---:|---:|---:|---|---:|---:|
| Body | 161 | `0x1A9D` (6813) | 322 | `-1`; other entries are 0-based parent slots | 61/61 | 122/160 |
| Head | 79 | `0x0CDD` (3293) | 158 | `-1`; other entries are 0-based parent slots | 4/4 head-local | 39/78 |

For the body, the containing `N+1` scalar candidate begins at byte 6811 (`0x1A9B`); its extra leading signed 16-bit value is `0`. For the head, it begins at byte 3291; the extra leading value is also `0`. The arrays begin two bytes later. This resolves the apparent one-based window-shift: the actual parent arrays themselves are not offset by one node. The body array raw SHA-256 is `44387551392402e17a49efe7e8b70723953f07c572f60cdf4ef851e92e483cc0`; the head array SHA-256 is `6bc8181ce2c75c48d38def90f669f69bbaad23eacd0fe42f2f554c5bb25bb9b3`.

The parent-array locator is `0x5D + 40 * (8 * ceil(N/8))`, where `N` is the joint count at mesh byte `0x30`. `scripts/verify_mesh_parent_locator.py` applies this independently to all 143 SHA-deduplicated `.md6mesh` payloads (joint counts 2–169): 143/143 are in bounds, start with `-1`, have only earlier-slot parents, and reconstruct exact slot-order DFS preorder; zero failed. This validates the schema and locator; it does not decode other mesh fields. The arrays sit before the joint-name table in the misc-table region, not among the later IBM values. Four independent package-reader payloads for the primary meshes matched their local extracted files byte-for-byte.

The same body parent map is encoded again in a `.bma` payload. At BMA raw byte `0x31D0` (12752), a signed i32 little-endian `-1` precedes an array starting at `0x31D4` (12756). The array is 161 signed i32 little-endian cells: root value `0`; for every other node, the stored value is the 1-based parent slot. Subtracting one from non-root entries yields the `.md6mesh` parent array exactly, cell-for-cell. Its source is `pl0000_410_089.bma`, SHA-256 `eb10af0682b055af308a07c853ca6075dce71bbdb99b89d1ec1a788369943805`, 4,812,868 bytes, found in 14 package copies. This is a raw contiguous-window observation only. The BMA animation stream was not decoded, so the native semantic field surrounding this window remains unknown.

This discovery supersedes the earlier CP1 report statement that no shipped parent table was found in `.md6mesh`. It does not resolve every CP1-vs-stored difference: the stored body tree matches 122/160 links before the pose-test tiebreak and 120/160 links in the current exported hierarchy. A correct structural tree may differ from an inferred tree; the mismatch is not evidence against the candidate. The array's full edge diff is intentionally not reproduced here.

## Frozen evidence and controls

Before searching, 61 body anchors were frozen from the known hierarchy: spine/torso, limbs, and finger/thumb chains. The denominator is restricted to edges supported as direct adjacency in the body slot order. The head denominator is independently resolved by head preorder (`head_slot`, including shared joints); only four direct edges have both endpoints in this local 79-node set. The head's 4/4 score is therefore weaker evidence than the body's 61/61.

Two million uniformly generated rooted preorder trees per set (seed `20261113`, each node chooses uniformly among earlier slots) provide chance controls. Body random trees averaged 1.81/61 anchors (p99 5; max 12) and 5.66/160 full-tree matches (p99 11; max 18). The exact random-parent probability of all 61 body anchors is approximately `3.66e-105`. Head controls averaged 1.11/4 anchors (p99 3; max 4); all four by chance is approximately `9.92e-4`. Thus the head score alone is not decisive; the repeated locator and independently valid structure are the useful head checks.

## Scalar validator results

The raw-byte scalar pass covered nine families at every byte alignment: absolute parent indices (0- and 1-based), relative parent distances (back/forward), depth, subtree size, descendant count, subtree-end inclusive, and subtree-end exclusive. For each family it tried integer widths 1/2/4, little/big endian, signed/unsigned, N and N+1 cells with allowed prefix/suffix padding, and arbitrary candidate preorder trees. A sound necessary-condition sieve preserved arbitrary tree candidates; the definitive validator then checked root, acyclicity, preorder, and family semantics. Retention was top five valid windows per source/encoding row, ranked by frozen-anchor hits before whole-tree score.

| Validator | Body best (anchors; full links) | Head best (anchors; full links) |
|---|---|---|
| `parent_abs0` | **61/61; 122/160**, `.md6mesh`, i16 BE, array at 6813 | 4/4; 39/78, `.md6mesh`, i16 BE, array at 3293 |
| `parent_abs1` | 61/61; 122/160, `.bma`, i32 LE, array at 12756; decoded map identical to `parent_abs0` above | 3/4; 37/78, BMA control window |
| `parent_rel_back` | 47/61; 61/160, `.md6mesh`, i8 LE, byte 7471 | 3/4; 37/78, `.md6mesh`, i8 LE, byte 3611 |
| `parent_rel_forward` | 47/61; 61/160, BMA, i8 LE, byte 136318 | 3/4; 37/78, BMA control window |
| `depth` | 47/61; 61/160, BMA, i16 BE, byte 201 | 3/4; 37/78, BMA control window |
| `descendant_count` | 1/61; 5/160, BMA, u8 LE, byte 1003 | 0/4; 1/78, `.md6anim` control window |
| `subtree_size`, `subtree_end_inclusive`, `subtree_end_exclusive` | No valid candidates retained | No valid candidates retained |

The scan processed 2,343 unique candidate payloads and 2,361 target-tree scans; 142,872,652 deduplicated bytes (146,008,980 per-target bytes) were searched in about 294 seconds. The nine families produced 11,226 source/encoding format rows and 5,233,240 sieved window offsets. The output retains 10,772 validated records after the top-five-per-row cap; this is a retention count, not the count of every valid window. Of the collector's 2,472 payload hashes, 129 additional mesh payloads were excluded from scalar target scans because their header joint count did not match either target tree. `.bma` payloads were searched as raw bytes, with no bitstream decoding.

## FCNS and balanced-parentheses pass

The structured encodings were searched at all byte offsets in bounded format-relevant prefixes, not over complete animation streams. Limits were `.md6mesh` through the bbox boundary, `.bma` through byte `0x400`, `.md6anim`/`.bmd6anim` through `0x1000`, and `.md6`/`.bmn` through `0x10000`. Total scanned header bytes across target-set scans were 5,208,736; runtime 57.902 seconds. The pass covered 2,357 target scans over 14 mesh payload/tree matches, 1,553 `.bma`, 388 `.md6anim`, 385 `.bmd6anim`, 16 `.md6`, and one `.bmn` scan.

FCNS checked split and interleaved first-child/next-sibling arrays, widths 1/2/4, both endians and signedness, 0/1 index bases, and N/N+1 layouts: 96,677,832 candidate windows were checked and none passed. Byte/bit balanced-parentheses checked both bit orders and open polarities: 19,181,312 windows, 1,652 preliminary candidates, 322 valid occurrences, 248 retained records (top five per source/tree/family). The top retained BP windows were in cinematic `.md6anim` headers, not the primary mesh misc-table field: body best 55/160 full edges and 43/61 anchors; head best 37/78 and 3/4. Neither structured family supersedes the scalar parent-array discovery.

## Corpus and coverage bounds

The collector reads the configured archive directory tables using the sibling package reader, then reads the selected payloads through that reader and SHA-256 deduplicates content. It combines this with extracted `.md6mesh` payloads. It covered all 29 package archives, 16,861 package resource references / 621,891,242 decompressed bytes, and 2,472 unique payload hashes, plus 254 extracted mesh files (113,794,043 bytes); duplicate meshes collapse to 143 unique mesh payloads. The two primary character meshes and related character candidates are labeled separately in the local manifest. The scanner did not substitute CP1-derived historical offsets for unrestricted byte-aligned scalar scans.

The full directory-table pass found 278 unique `_pl0010_` cinematic resource paths: 146 `.md6anim` (16,731,798 bytes; 146 hashes, five packages) and 132 `.bmd6anim` (4,042,660 bytes; 128 hashes, ten packages). Across both suffix sets there are 274 unique payload hashes; four content collisions occur across distinct paths. Their bodies were included in raw scalar byte searches; structured searches were limited to the header prefixes above. The declaration-linked `pl0010` candidates and direct refs were also included; the two `pl0010` declaration literals naming `.md6anim` correspond to same-stem `.bmd6anim` resources in the DLC packages. The declaration source `generated/decls/projectileimpacteffect/footsteps/player_floating.decl` is byte-identical to the 1,246,436-byte `pl/pl0000.md6` Morpheme network (SHA-256 `40596282961644dd78f1e6daf05629ab202a8ce38d7fa582d8b608241f819d18`). Its `parent`/`joint` mentions describe props, expression/physics targets, and gear constraints, not a complete skeleton parent list.

Known bounds: scalar searches are byte-aligned and cover the nine named scalar families, widths and endian/signedness combinations above; they do not prove no other encoding exists. FCNS and parentheses are complete only within their bounded prefixes. No packed BMA or animation bitstream was decoded. The collector's declared-size/payload limits and any malformed or unavailable resources are represented in its local manifest; this report's counts are for payloads successfully read and deduplicated by the collector.

## Reproduction

With `config.py` pointing at the same game/work folders and the sibling package reader available:

```powershell
python scripts\hierarchy_search_collect.py
python scripts\hierarchy_search_scan.py
python scripts\hierarchy_search_structured.py
python scripts\verify_mesh_parent_locator.py
```

The generated manifests, raw candidate payloads, complete per-source scan records, and chance controls live under `config.WORK\hierarchy_search` and are not committed. The scripts perform offline file reads only.
