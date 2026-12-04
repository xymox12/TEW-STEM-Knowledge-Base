# Stored hierarchy comparison for shared joints

The parent arrays were decoded independently from the primary `pl0000_ng.md6mesh` body mesh and `pl0010_ng.md6mesh` head mesh using the verified mesh locator. Nodes were matched by exact joint name, including the implicit `origin` root. The body array is at byte 6813 and the head array at byte 3293; both use signed 16-bit big-endian parent indices with root sentinel `-1`.

## Grouped comparison

| Classification across 21 shared names | Count | Meaning |
|---|---:|---|
| Same immediate parent | 20 | Includes `origin`, whose parent is absent in both maps; the other 19 non-root joints also agree exactly. |
| Body parent omitted from head | 1 | The body has additional ancestors between this shared joint and the nearest shared ancestor. |
| Head parent omitted from body | 0 | No instance found. |
| Genuine divergence | 0 | No shared joint has competing immediate parents that both belong to both skeletons. |

The sole discrepancy is `spine_02`:

| Mesh | Immediate parent | Path from `spine_02` to nearest shared ancestor |
|---|---|---|
| Body | `spine_01` | `spine_02 → spine_01 → spine_00 → pelvis → origin` |
| Head | `origin` | `spine_02 → origin` |

`spine_01`, `spine_00`, and `pelvis` are not present in the head mesh. Both stored paths therefore reach the same nearest shared ancestor, `origin`; the difference is the body's intervening trunk chain, omitted from the head skeleton. There are no other shared-name path disagreements.

## Related attachment evidence and composition implications

I checked the known declaration and scene-reference evidence relevant to this one difference. The `pl0010` declaration's `pl/pl0010.md6` reference resolves to a 667-byte scene stub with no joint table. The `player_floating.decl` / byte-identical `pl/pl0000.md6` payload contains a prop entry for `pl/pl0010.md6`; its `head` tag has zero translation, identity rotation, and `parent "origin"`. It also contains other prop attachment transforms, helper-expression joint references, and gear/attachment physics constraints, but no complete skeleton-parent data. This is an explicit attachment-tag parent reference, not an entry in either mesh's joint parent array. It is consistent with an origin-relative prop attachment but does not establish why the head mesh roots its shared `spine_02` node at `origin`. The shared-joint bind positions were already documented as agreeing closely across the two meshes.

For data composition, the two parent maps cannot both be represented by one tree node named `spine_02` with both immediate parents. A combined hierarchy must make an explicit choice about the shared node's parentage or preserve distinct mesh-local hierarchies and the separately declared `head`-to-`origin` attachment relationship. These files do not establish which arrangement an engine or runtime uses.

The alternate pl0010 payload hash `25b56bad2d4d3fee361c268f00fff4ff7bb04c481b611bf7c5a8837c99b837f6` has the same joint-name sequence and same parent map as the primary head hash `0f86898566c3863c523f1450a7eae8d82ef155f511645d4bef59d20b89f98eae`; it reproduces the same 20/1/0/0 grouped counts.

## Reproduction

With the configured work folder populated by the CP2 collector:

```powershell
python scripts\compare_shared_stored_hierarchies.py
```

The script decodes only the locator-derived arrays and mesh joint-name tables. It writes the full per-name comparison and provenance to `config.WORK\hierarchy_search\shared_hierarchy_comparison.json`.
