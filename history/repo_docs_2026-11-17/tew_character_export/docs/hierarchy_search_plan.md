# Hierarchy search - checkpoint 1

## Inventory

Inventory output is local and git-ignored under
`dump/characters/hierarchy_search/`:

- `package_inventory.json` records package entry names, file types, compressed
  and uncompressed sizes, and package offsets. It covers all 29 package files,
  every `characters/` entry, every `.decl` entry (including generic paths),
  and exact `pl0000` / `pl0010` paths for Morpheme networks and animation data.
  Package payloads were not decompressed.
- `extracted_inventory.json` records every file already present under the
  configured character extract directory, using paths relative to that
  directory. It includes six package folders and the standalone `_probe.bimage`.
- `count_interpretation.json` records the known-field check on five cited body
  `.bma` clips and the existing body/head joint-count facts.

Current inventory counts: 193,786 selected package entries across 29 packages
(42,497 `characters/` paths, 141,835 `.decl` entries, and 18,558 exact
`pl0000` / `pl0010` paths; these tags overlap). Types include 141,835 `.decl`,
6,126 `.md6mesh`, 216 `.md6`, 531 `.md6anim`, and 15,736 `.bma` entries. The
six package folders currently contain 254 `.md6mesh` files (113,794,043
bytes); the separate probe is one `.bimage` (2,796,446 bytes). No `.decl`
files are present in the extracted-file tree; their package entries remain
visible in `package_inventory.json`. Generic `.decl` resources are included
because their names do not always begin with `characters/`.

The JSON also records unique resource-path and basename counts by type. The
6,126 mesh entries are 1,696 unique paths; the 141,835 decl entries are 37,225
unique paths and 32,663 unique basenames.

Representative archives and primary mesh payload sizes:

| Package | Archive bytes | Body mesh bytes | Head mesh bytes |
|---|---:|---:|---:|
| `an_evil_within` | 577,118,934 | 1,804,406 | 1,188,278 |
| `dlc2_chapter3` | 513,053,226 | - | 1,188,278 |
| `dlc2_chapter4` | 559,117,206 | - | 1,188,278 |
| `inner_recesses` | 500,400,779 | 1,804,406 | 1,188,278 |
| `losing_grip_on_ourselves` | 496,707,829 | 1,804,406 | 1,188,278 |
| `the_cruelest_intentions` | 468,719,581 | 1,804,406 | 1,188,278 |

The body mesh is stored as 1,195,374 compressed bytes and the head mesh as
786,637 compressed bytes in the package entries. The table reports extracted
uncompressed payload sizes.

Use the configured paths from `config.py`; do not copy local absolute paths
into reports. Example: list character-path entries from one archive with the
sibling package reader, without extracting payloads:

```powershell
$PY = '<existing PyCharm venv>\Scripts\python.exe'
$cfg = & $PY config.py
$G = ($cfg | Select-String '^GAME_ROOT\s+' | ForEach-Object { $_.Line.Split()[-1] })
& $PY ..\tew_map_export\scripts\tango_extract.py list `
  (Join-Path $G 'base\losing_grip_on_ourselves.tangoresource') characters
```

To reproduce `package_inventory.json`, use `tango_extract.Package` over every
archive in `config.BASE`; retain `characters/` entries, all `.decl` entries,
and exact `pl0000` / `pl0010` resource paths. Record each selected entry's
package, name, type, package index, offset, `compSize`, `uncompSize`, and
selection tags. Payloads are not needed for that inventory.

## Count interpretation

| Value | Supported meaning | Search interpretation |
|---:|---|---|
| 161 | Body has 161 named joints; four of the five sampled `.bma` files have `numBones=161` at offset `0x30`. | Structural count when read from that known header field. The fifth sample reads 5,874,176 at that offset, outside the plausible bone-count range; its header variant/field is unknown, so that value is not treated as a count. The previous hierarchy scan's best valid body parent-list candidate agreed at 6/161. |
| 162 | First padded slot ID in the 167-slot body table (padding occupies IDs 162-167). | Not a separate 162-joint count. Other byte hits are incidental unless a known field establishes meaning. |
| 79 | `facts.json` records 79 head-prop joints. The earlier head scan used 79-entry windows and compared 78 named links. | Keep joint count and scan-window length distinct; prior best candidate agreed at 18/78 and was identified as a run-length block, not a tree. |
| 80 | No 80-joint or 80-slot count is established by the cited rig facts/report sections. | Unknown; no match in the sampled `.bma` `numBones` fields. Do not treat raw matches as structural evidence. |

The prior scan outcomes and scope are documented in
`docs/rigging_report.md` sections 12.5-12.6 and 13.2. This checkpoint adds
package coverage and metadata only; it does not rescan candidate arrays,
validate hierarchies, or decode animation streams.

## Planned validation stages

1. Reconcile the package-entry inventory against the six existing extraction
   folders, especially `pl0010` meshes, generic declarations, and the body
   `.bmn` / `.md6` network paths.
2. From known-format headers only, verify structural count fields for the
   primary body and head assets. Keep all unanchored byte matches marked raw,
   incidental, or unknown.
3. If a later stage needs parent-list candidates, run a separately scoped
   topology scan and report its candidate rule, comparison ordering, and
   chance-level matches without changing the current inventory.
