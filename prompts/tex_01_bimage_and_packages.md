# Rebuild prompt: `.bimage` writer and package payload replacement (hair route)

Depends on: map_01_package_reader (the package reader rules; its code is not reused, builder brief)   Run name: tex_01_bimage_packages_<date>

Scope: the two offline halves of the package route that put Sebastian's hair and beard in game (route E, TEX-T33/T38/T54): write a `.bimage` from a PNG, and replace one `.bimage` payload inside `.tangoresource` packages so the game still loads them. Every write goes to copies in the run folder. Installing into a game folder is out of scope (live installs are user-only, DECISIONS.md 2026-11-19).

## Builder

Follow [prompts/_builder_brief.md](_builder_brief.md). Extra library allowed for this prompt: `etcpak` (the BC1/BC3 block encoder the KB names in [formats/bimage.md](../formats/bimage.md) s.9). `zlib` from the Python standard library.

Read, in order:
1. [formats/bimage.md](../formats/bimage.md): summary, s.1 (header), s.2 (mip records), s.3 (codecs), s.5 (mip layout), s.7 (colour convention), s.8 (loader), s.9 (writer and round trip).
2. [formats/tangoresource.md](../formats/tangoresource.md): s.1 (layout), s.3 (entry location and decompression), s.8 (reader rules), s.9 (entry order and replacing a payload, including `--stack`).
3. [pipelines/texture_import.md](../pipelines/texture_import.md): s.1 route E row, s.1.2 (why all 21 packages), s.7 (load validation rules).
4. [experiments/texture_import_tests.md](../experiments/texture_import_tests.md) rows TEX-T33, TEX-T38, TEX-T40, TEX-T43, TEX-T54 (what was installed and what passed in game; read for the facts, not as instructions).

Inputs (read only):
- Stock install `<stock install>\base\*.tangoresource` (stock check in the builder brief).
- Writer sources, from the texture work folder `<Command_console>\dump\texture_import\` (data only; this is the one `dump\` exception for this prompt): `bimage\bake\diffuse_baked.png` (2048^2 RGBA, the baked clothes diffuse) and `hair_pristine_colour\pl0010_hair_c_ng_new_color.png` (2048^2 RGB).
- Payloads, same folder: `hair_pristine_colour\pl0010_hair_c_ng_new.bimage` (the installed grey hair, 5,592,646 B, sha256 `b86166a1dbd36b72549ef164d7c1a6ddb31bcbbdf0a5101659c678e7c0351d20`) and `beard_new\pl0010_beard_c_ng_new.bimage` (the installed grey beard, 5,592,646 B, sha256 prefix `7358d9ff`). Check both shas first.
- `package_original_sha256.json`, same folder: the stock sha256 of the 21 packages that hold the hair.

Build:
1. **Writer.** A `.bimage` writer: header and records built from fields, not copied from a donor; codec BC1 or BC3; full mip chain; box-filtered mips with no gamma (texture_import.md s.5, 2026-11-17 stage 2).
   - Case W1: `diffuse_baked.png` as a diffuse, BC1, 2048^2, every mip down to the smallest the KB's mip rule gives → `w1_clothes_diffuse.bimage`.
   - Case W2: a hair-style BC3 map: RGB from `pl0010_hair_c_ng_new_color.png`, alpha taken from the stock `pl0010_hair_c_ng.bimage` top mip of the base-game group (your own package reader and decoder). Save the exact RGBA image you encode as `w2_input.png`, then write `w2_hair.bimage`.
   - Decode both of your files back with your own reader and record the PSNR per mip against the image you encoded.
2. **Discovery.** Find every package that holds `generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage` and group them by the sha256 of the stored payload.
3. **Replace (in place).** For one package per group, copy it into your run folder and replace that entry's payload with the hair payload. Write the new stream the way the KB says the shipped streams end (s.9 and texture_import.md s.7: `Z_SYNC_FLUSH`, not `Z_FINISH`). Use the in-place rule when the new stream fits the old slot. Record per package: entry index, old and new `compSize`, `uncompSize`, mode, file size delta.
4. **Stack.** On the patched copy of the base-group package, also replace `pl0010_beard_c_ng.bimage` with the beard payload. Both entries must read back as the new payloads and every other entry must be unchanged.
5. **Insert.** On a fresh copy of `modelviewer_dlc2.tangoresource`, replace the hair entry with a payload that cannot fit: the hair payload followed by 700,000 bytes of `0x5A`. Use insert-at-position (s.9); the entry table must stay sorted and the directory must move to the new end.
6. **Verify** each patched file with your own reader: magic, sorted entry table, `dir_off + dir_size == file size`, the replaced entries inflate to exactly the new payloads, every other entry's stored bytes unchanged, stream tail.
7. **Restore.** Show that keeping the original bytes restores each copy to its stock sha256 from `package_original_sha256.json` (a byte compare of your backup is enough; the point is that nothing else was touched).

Outputs (in `<rebuild_test>\tex_01_bimage_packages_<date>\`): `w1_clothes_diffuse.bimage`, `w2_input.png`, `w2_hair.bimage`, `writer_report.json` (header fields, records, PSNR per mip), `packages\<package>.tangoresource` (one per group), `packages\<base package>_stack.tangoresource`, `packages\modelviewer_dlc2_insert.tangoresource`, `patch_report.json`, `counts.json`, `BUILD_LOG.md`.

`counts.json` keys: `w1` (`size`, `levels`, `codec_f21`, `header_hex`), `w2` (same), `hair_packages`, `hair_groups`, `group_members` (group → package names), `in_place` (per package: `entry`, `old_comp`, `new_comp`, `uncomp`, `file_delta`), `stack_entries_changed`, `insert` (`entry`, `old_comp`, `new_comp`, `file_delta`, `dir_off_old`, `dir_off_new`), `other_entries_changed` (should be 0 everywhere), `stream_tail_hex`.

Known traps:
- The shipped streams end with an empty stored block (`00 00 ff ff`, `Z_SYNC_FLUSH`). A `Z_FINISH` stream loads offline but hung the game in every B1-B8f run (s.9, TEX-T34/T35): the offline check cannot catch it, so follow the rule, not the reader.
- An entry must not be appended at the end of the file and repointed: the background loader stops on an out-of-order table (`FileTable is out of order`, s.9).
- The hair payload is the base-game group's copy for all 21 packages; the four groups differ in pixel content and stamp (TEX-T33). That is what the in-game install did; do not build per-group payloads.
- 21 packages, not only the chapter packages: texture_import.md s.1.2.

Acceptance:

| Area | Number |
|---|---|
| Payload inputs | hair 5,592,646 B `b86166a1…`; beard 5,592,646 B `7358d9ff…` |
| Discovery | 21 packages hold the hair entry; 4 payload groups (14 / 2 / 3 / 2) |
| In place | the hair payload fits every group's slot (mode in-place, file size delta 0) |
| Stack | exactly 2 entries differ from stock on the stack copy; both inflate to the new payloads |
| Insert | file delta = new stream size − old `compSize`; entry table sorted; `dir_off` moved by the same delta |
| Other entries | 0 changed in every patched file |
| Writer | W1: 2048^2 BC1 (`f21` 10); W2: 2048^2 BC3 (`f21` 11), 10 levels each per s.5; top-mip PSNR against the encoded image ≥ 50 dB for W1 |

## Comparer

Follow [prompts/_comparer_brief.md](_comparer_brief.md).

Reference: `tew_texture_import` on `master`, in its own `.venv`, with `TEW_WORK=<rebuild_test>\tex_01_bimage_packages_<date>\reference\work` and the game root `<stock install>`.
- Writer: `python scripts\bimage_writer.py --in <diffuse_baked.png> --out <ref>\w1.bimage --role diffuse --codec bc1` and, for W2, the builder's `w2_input.png` with `--role diffuse --codec bc3`. Inspect both with `--inspect <file> --json`.
- Packages: `python scripts\patch_packages.py self-test --game-root <stock install> --replace-bimage generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage --payload <hair payload>` writes one patched copy per group plus a forced-insert copy under `<TEW_WORK>\package_selftest_pl0010_hair_c_ng\` and a `self_test.json`. If `self-test` refuses the stock root, import `patch_packages.build_replaced_bytes(path, name, payload, force_insert=...)` in a small harness of your own instead (reading and calling the tool's functions is allowed; never edit them). For the stack and the 0x5A insert case, call `build_replaced_bytes` the same way on the builder's packages with the builder's payloads.

Pass criteria:

| Area | Criterion |
|---|---|
| Writer headers | W1 and W2: all header fields and every record (size, dims, `dataSize`) equal to the reference |
| Writer payloads | block bytes equal (same `etcpak`); otherwise decoded pixels PSNR ≥ 50 dB per mip (record the `etcpak` versions) |
| Discovery and groups | package list and group membership equal |
| Patched packages | byte-identical to the reference per package (FAIL on any difference you cannot trace to the zlib build: if the deflate bytes differ only because of the zlib version, compare inflated payloads, sizes and every other byte, and TOLERATE with both zlib versions recorded) |
| Stack and insert | byte-identical to the harness output (same zlib rule) |
| Stream tail | `00 00 ff ff` on every new stream |
| Restore | stock sha256 recovered for every copy |

## History

- Not run yet (prompt written 2026-12-04).
