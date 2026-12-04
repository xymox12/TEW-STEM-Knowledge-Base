# Stage 3: declaring the clothes material non-virtual inside the packages

Status: installed 2026-11-19, then **uninstalled** after the chapter-6 load
hung on the loading screen. The offline analysis of the wait is
`docs/vt_wait_analysis.md`; the packages were restored byte-for-byte. The rest
of this document records the package analysis, the writer and the validation.

The change is one line, same length:

```text
usevirtualmapping	1.000000      ->      usevirtualmapping	0.000000
```

in

```text
generated/decls/material/characters/pl/pl0000/model/texture/pl00_clothes_c_ng.decl
```

## 1. Which package holds the decl

The real install is `<GAME_ROOT>` (not the `_old` folder that
contains this repository). Its `EvilWithin.exe` hash is
`6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`, the same
retail build as the reference install.

A full directory scan of all 29 `.tangoresource` files finds the decl in
**21 packages**. The `.streamed` siblings are a different container (their
first directory word would be tens of millions) and are not resource packages.

| package | entry | file offset | stored | raw | payload sha256 | package size |
|---|---:|---:|---:|---:|---|---:|
| `a_planted_seed_will_grow` | 2041 | `0x5f6891a` | 796 | 2405 | `0f0da73f0d52d001` | 283,408,949 |
| `an_emergency_call` | 3334 | `0x656b64c` | 798 | 2405 | `3bef563c40aef670` | 491,185,513 |
| `an_evil_within` | 7545 | `0xa20213c` | 799 | 2405 | `bb8786d1b91bf21a` | 577,118,934 |
| `casualties` | 5346 | `0x72a0e54` | 799 | 2405 | `bb8786d1b91bf21a` | 355,375,068 |
| `claws_of_the_horde` | 6203 | `0x845bc08` | 798 | 2405 | `3bef563c40aef670` | 344,181,133 |
| `dlc1_chapter1` | 19460 | `0x1815caef` | 798 | 2405 | `d5468904a18612cb` | 481,736,617 |
| `dlc1_chapter2` | 23320 | `0x19695d0c` | 798 | 2405 | `d5468904a18612cb` | 472,387,239 |
| `dlc2_chapter3` | 22240 | `0x1a87ca40` | 800 | 2405 | `9139b8895ae772d6` | 513,053,226 |
| `dlc2_chapter4` | 24546 | `0x1c469c49` | 800 | 2405 | `9139b8895ae772d6` | 559,117,206 |
| `dlc_box_stage_0_main` | 4588 | `0x49a0779` | 799 | 2405 | `5c850ce5b200977e` | 332,186,332 |
| `inner_recesses` | 7397 | `0xafb7cdb` | 798 | 2405 | `3bef563c40aef670` | 500,400,779 |
| `losing_grip_on_ourselves` | 7972 | `0xa94cb63` | 798 | 2405 | `3bef563c40aef670` | 496,707,829 |
| `modelviewer` | 2416 | `0x21be5de` | 799 | 2405 | `5c850ce5b200977e` | 345,377,736 |
| `modelviewer_dlc2` | 1448 | `0x2ea4fb3` | 800 | 2405 | `9139b8895ae772d6` | 115,627,138 |
| `remnants` | 6505 | `0x9b717d3` | 798 | 2405 | `3bef563c40aef670` | 395,638,343 |
| `reunion` | 7388 | `0xa7e1002` | 796 | 2405 | `0f0da73f0d52d001` | 426,287,577 |
| `the_craftsmans_tools` | 7451 | `0xa540c19` | 796 | 2405 | `0f0da73f0d52d001` | 457,153,769 |
| `the_cruelest_intentions` | 6902 | `0x9ca71a6` | 796 | 2405 | `0f0da73f0d52d001` | 468,719,581 |
| `the_keeper` | 6487 | `0xa86e925` | 796 | 2405 | `0f0da73f0d52d001` | 385,840,202 |
| `the_ride` | 5663 | `0x7cb78b5` | 799 | 2405 | `bb8786d1b91bf21a` | 328,412,508 |
| `ulterior_motives` | 6971 | `0xa0f935c` | 799 | 2405 | `bb8786d1b91bf21a` | 363,836,027 |

All 21 store the entry **deflate-compressed** (`stored < raw`); none is raw.
The 21 payloads are only **6 distinct texts**, differing in `virtualmapping`
(the per-chapter VT rectangle) and `materialid`:

| payload sha256 | packages |
|---|---|
| `0f0da73f0d52d001` | a_planted_seed_will_grow, reunion, the_craftsmans_tools, the_cruelest_intentions, the_keeper |
| `3bef563c40aef670` | an_emergency_call, claws_of_the_horde, inner_recesses, losing_grip_on_ourselves, remnants |
| `bb8786d1b91bf21a` | an_evil_within, casualties, the_ride, ulterior_motives |
| `d5468904a18612cb` | dlc1_chapter1, dlc1_chapter2 |
| `9139b8895ae772d6` | dlc2_chapter3, dlc2_chapter4, modelviewer_dlc2 |
| `5c850ce5b200977e` | dlc_box_stage_0_main, modelviewer |

The decl the user had returned is the `3bef563c` variant. Every variant carries
the identical `usevirtualmapping	1.000000` line.

`common.tangoresource` and `init.tangoresource` hold
`generated/decls/hierarchy.dcf` but **not** the decl itself; that 2.1 MB file is
a name/type index (it contains the string
`material / characters/pl/pl0000/model/texture/pl00_clothes_c_ng`), not a body.
`p1.tangoresource` is a small patch package (203 entries: localization strings,
a font, two render-program decls and their shader binaries) and has no clothes
entry.

## 2. Which copy the engine uses

### 2.1 The package array and the lookup order

`FUN_140084D90` is the resource-open wrapper. In production it calls
`package_lookup` first and only falls back to a loose file when the package
lookup fails (`docs/console_tools_check.md` section 3). `package_lookup` is
`FUN_1400866D0(&DAT_1428cd310, name)`, and its loop is the decisive part:

```c
iVar9 = *(int *)(manager + 0x68) - 1;      /* count - 1 */
for (i = iVar9; i >= 0; i--) {
    pkg = *(void **)(*(longlong *)(manager + 0x60) + i * 8);
    if (pkg != 0 && FUN_140084F60(pkg, name) >= 0)
        break;                              /* first hit, from the top down */
}
```

So the **highest-numbered occupied slot that contains the name wins**. The
array is fixed at 8 pointers (`manager + 0x60`, count at `+0x68`); the startup
loader (`FUN_140087D60`) caps the count at 8.

### 2.2 The slot assignment

`FUN_140087D60` (startup) fills:

| slot | contents | call |
|---:|---|---|
| 0 | `init.tangoresource` | `FUN_1400876B0(manager, "init", 0, 0, -1)` |
| 5 | `common.tangoresource` | `FUN_1400876B0(manager, "common", 1, 0, -1)` |
| 1 | `common.streamed` | `FUN_1400876B0(manager, "common", 1, 1, -1)` |
| 2 | `common.streamed` | `FUN_1400876B0(manager, "common", 1, 1, index)` |
| 7 | `p1.tangoresource` | `FUN_1400876B0(manager, "p1", 0, 0, -1)`, then `[+0x119] = 1` ("patch file") |

`FUN_140087220` (per map, called from the map-load path `FUN_140084170` and the
menu loader `FUN_140052D80`) fills:

| slot | contents | call |
|---:|---|---|
| 6 | `<map>.tangoresource` | `FUN_1400876B0(manager, map, 1, 0, -1)` (extension selector 0) |
| 3 | `<map>.streamed` | selector 1, no index |
| 4 | `<map>.streamed` | selector 1, with a residency index |

`FUN_1400876B0` appends `.tangoresource` when its 4th argument is 0 and
`.streamed` when it is non-zero. Slot 6 is therefore the current map package.

Search order for a gameplay resource is **7, 6, 5, 4, 3, 2, 1, 0**: the `p1`
patch, then the map `.tangoresource`, then `common.tangoresource`, then the two
map `.streamed` archives, then the two `common.streamed` archives, then `init`.
Because `p1` has no clothes entry, the map package's copy is the one used.

### 2.3 When the decl body is read

`FUN_14039B2C0` is the decl-body loader. In production it builds
`generated/decls/<type>/<name>.decl`, asks `idResourceList::LoadResource`
(`FUN_140081060`) for the resource, and, if that returns nothing, installs
`FUN_140084D90` as the file-open callback and retries. The body is created on
first reference and cached in the resource list; it is not parsed during
`idDeclManagerLocal::Init` (`FUN_1403AB0A0`), which only registers the decl
types and their folders.

A cross-check: the decl exists only in the map packages, not in `init`,
`common` or `p1`. If the body were read at startup, before a map package is
mounted, the lookup would fail and the game would report a missing decl. It
does not, so the body is read after the map package is mounted.

The material decl is therefore read while the map that uses it is loaded, and
the map package is in slot 6 at that point. For a chapter-6 save that package
is `losing_grip_on_ourselves.tangoresource` (chapter-to-map name from the
install's `nextmap.md (not in this repo)` table); the other occupied slots are
`init.tangoresource`, `common.tangoresource`, the two `common.streamed`
archives, `p1.tangoresource` and the two `losing_grip_on_ourselves.streamed`
archives. DLC maps use the same per-map call, so `dlc1_chapter1` /
`dlc1_chapter2` / `dlc2_chapter3` / `dlc2_chapter4` /
`dlc_box_stage_0_main` take slot 6 in their own chapters.

### 2.4 Why every package is patched anyway

The resource list keeps a decl instance for as long as it is referenced. If a
player decl from an earlier chapter is still cached when another chapter is
loaded in the same game process, the cached body (from the earlier package)
would be reused. Patching all 21 copies with the same edit makes the result
independent of the chapter and of the cache state. It also covers every map a
save could be in without having to know the save's chapter.

The backup cost is the sum of the 21 package sizes: **8,693,751,706 bytes
(8.10 GiB)**.

## 3. Package layout

A `.tangoresource` is:

```text
u32   magic                 0xCDAB9423  (bytes 23 94 AB CD)
u32   nameCount             big-endian
nameCount x {
    u32  lenA               little-endian
    char nameA[lenA]
    u32  lenB               little-endian
    char nameB[lenB]
    u32  hash               little-endian
}
u32   dataDirOffset         big-endian, absolute
u32   dataDirSize           big-endian
      payload region         headerEnd + 8 .. dataDirOffset
dataDirOffset:
u32   c0..c5                big-endian (c0 = payload record count)
u16   (c3 + c4) values      big-endian
      string pool: u32 BE count, then `count` NUL-terminated names
c0 x {
    u32 nameIdx             big-endian, index into the string pool
    u32 offset              big-endian, absolute file offset
    u32 compSize            big-endian
    u32 uncompSize          big-endian
}
```

If `compSize == uncompSize` the payload is stored verbatim; otherwise it is a
bare RFC1951 deflate stream (windowBits -15, no zlib or gzip header). The
payloads tile the region between `headerEnd + 8` and `dataDirOffset` **exactly**
in the sampled packages (gap 0), but offsets are not aligned (every `mod 16`
occurs), so no alignment rule needs to be preserved.

`hash` is read into a name hash table but is not compared with a recomputed
value on load. Entry lookup hashes the pool string itself and then compares the
string.

## 4. What is validated on load

Static reading of `PackedResourceFile` (`FUN_140087F80`) and the open wrapper:

* **magic** must be `0x2394abcd`; otherwise the loader aborts with
  `resourceFileMagic != RESOURCE_FILE_MAGIC`;
* **uncompressed size**: after inflate, `FUN_1400866D0` requires the produced
  byte count to equal `uncompSize`; a mismatch aborts that load;
* **stored size sanity**: `compSize != 0` and `compSize <= uncompSize` are
  required by the table scan in our reader; the engine trusts the table;
* **no file checksum**, **no per-entry hash check**, **no signature**. The
  directory is parsed from the stored counts and offsets; the payload region is
  never checksummed. `FUN_140091980` is an asynchronous-read helper, not a
  verifier.

Outside the executable, the Epic launcher/EOS layer is not part of this
reader; no package-integrity check was observed. That is an
**assumption, not a verified fact** for the outer launcher.

## 5. Chosen patch method

### 5.1 In-place (method a) applies

The edited text is exactly the same length (2405 B), and recompressing it with
zlib level 9 gives a stream **75-79 bytes shorter** than the shipped one, so it
fits the old slot for all six variants:

| variant | old stored | new stored | delta |
|---|---:|---:|---:|
| `0f0da73f` | 796 | 721 | -75 |
| `3bef563c` | 798 | 723 | -75 |
| `bb8786d1` | 799 | 724 | -75 |
| `d5468904` | 798 | 721 | -77 |
| `9139b889` | 800 | 725 | -75 |
| `5c850ce5` | 799 | 724 | -75 |

The patch writes the new stream at the entry's existing file offset, updates
only the 4-byte `compSize` in the entry table, and leaves the old tail (the
75-79 unused bytes) untouched. The file size does not change. A small gap
appears between that entry and the next one; the engine reads entries by their
table offsets, so gaps are irrelevant, and our own reader accepts gaps up to
0x1000 bytes.

Method (b) (append and repoint) and (c) (full rebuild) are not needed.

### 5.2 Exact write set

For each package exactly two ranges change:

```text
[entry_offset, entry_offset + new_comp_size)          new deflate stream
[table_offset + 8, table_offset + 12)                 new compSize (BE)
table_offset = dataDirOffset + entryTableOffset + entryIndex * 16
```

Everything else, including the header name table, the string pool, the u16
tables and every other entry record, is byte-identical.

## 6. Offline verification (done)

`python scripts/patch_packages.py self-test --game-root <GAME_ROOT>`

copies one package per distinct variant into `<work>/package_selftest/`,
patches the copy, and checks:

* the new entry decompresses to the edited text and hashes to the expected
  value (for the `3bef563c` variant, `05317b3434951c82...`, matching the
  user's original file plus the one-line edit);
* the entry's `uncompSize` is still 2405 and `compSize` is the new size;
* the file length is unchanged;
* **the byte diff against the original lies entirely inside the two patch
  ranges** (714-723 bytes differ; the allowed ranges are 725-729 bytes);
* a spread of untouched entries still decodes identically.

Result: 6/6 variants pass; `package_selftest/self_test.json` holds the numbers.

`python scripts/patch_packages.py install --dry-run --game-root <GAME_ROOT>`
then discovered all 21 packages, built and compressed every patch in memory,
and reported the backup size without writing anything. Log:
`<work>/patch_dryrun.log`.

The install/status/skip/uninstall cycle was also exercised on a throwaway game
root (a copy of `modelviewer_dlc2.tangoresource` plus the exe, with the module's
allow-list pointed at the copy): install wrote the backup and patched file,
`status` reported `patched`, a second `install` skipped it, `uninstall`
restored the original sha256 `8df900024cee67af...` byte-for-byte, and `status`
then reported `original`. Nothing under `<GAME_ROOT>` was
touched.

The retail install and the reference install were also compared byte-for-byte:
all 21 packages in `<GAME_ROOT>\base` hash identically to the
same files in `<OLD_GAME_ROOT>\base`. The full hashes are in
`<work>/package_original_sha256.json`; this is also the proof that the dry runs
did not modify the real install.

### 6.1 Install result (2026-11-19)

Pre-flight: no `EvilWithin` process, no `.tmp` files, and all 21 current hashes
matched `package_original_sha256.json`.

`install` then copied **21 packages (8.10 GiB)** to
`<work>/package_backup/`, patched each one through a temp file, and wrote
`manifest.json`. `status` reported `patched` for all 21 with `backup ok`.

An independent audit re-opened every patched package and its backup:

* installed sha256 == manifest `patched_sha256`; backup sha256 ==
  `original_sha256`;
* file size unchanged;
* the decl entry decompresses to the expected edited text, with
  `usevirtualmapping	0.000000` exactly once and `1.000000` absent;
* `compSize`/`uncompSize` are the recorded values;
* the byte diff against the backup is **714-723 bytes**, all inside the
  recorded ranges (725-729 bytes).

Result: **21/21 pass**. The install log is `<work>/patch_install.log`.

The in-game chapter-6 load then **hung** on the loading screen with the patch
in place (disk 0, one thread busy). The packages were restored with
`uninstall`; `status` now reports `original` for all 21 and their hashes match
the checkpoint-1 values. The offline analysis of the hang and the next
variants are in `docs/vt_wait_analysis.md`.

The script also carries **B2**
(`usevirtualmapping 0` plus `virtualpagefilename "none"`) as
`--variant b2`. It grows the text from 2405 to 2409 B, so the entry's
`uncompSize` is updated together with `compSize`; the stream still fits the old
slot and the file size stays the same. B2 is self-tested 6/6 and dry-run on all
21.

B2 was then installed on all 21 and tested on the chapter-5 save: it **hung at
`BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]`**, before
`SpecificationComplete`, with no `Couldn't open page file '.../none.pages'`
line. It was uninstalled and all 21 hashes were restored. The wait is in the
player background resource load, not in `FinishFeedback`; see
`docs/vt_wait_analysis.md` section 2.6. The next test is B8 (redirect the six
unshipped maps to shipped textures), not another B1/B2-style decl edit.

B8 is `--variant b8`: B2 plus six name replacements, all in the same in-place
slot. `self-test --variant b8` is 6/6 and the full dry run is 21/21, with
`compSize` 707-710 B (old 796-800) and `uncompSize` 2419 B (old 2405).

B8 was then installed on all 21 and tested on the chapter-5 save: it **hung at
the same `BeginBackgroundLoads() package[Inner_Recesses], numFiles[2931]`** and
was uninstalled. The six unshipped names are therefore not the trigger;
`usevirtualmapping 0` is the common factor. See `docs/vt_wait_analysis.md`
section 2.6 and `docs/nonvirtual_requests.md`.

## 7. Install rules in the script

`scripts/patch_packages.py` implements `install`, `status`, `uninstall` and
`--dry-run`:

1. refuses any game root except `<GAME_ROOT>`;
2. requires `EvilWithin.exe` to hash to
   `6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db`;
3. copies each original to `<work>/package_backup/` and checks its sha256
   before touching the install;
4. writes the patched image to `<package>.patch.tmp`, re-opens and verifies it,
   then `os.replace()`s it into place;
5. records original/patched sha256, entry, offsets, sizes and the backup path
   in `<work>/package_backup/manifest.json` after every package;
6. `uninstall` refuses unless the installed file still hashes to what install
   wrote, restores the backup, and checks the restored file against the
   original sha256.

`status` prints `patched` / `original` / `UNKNOWN` for every recorded package.

## 8. What is still open

1. The package patch is installed and offline-verified. The in-game result is
   negative: B1 and B2 both hang in the player background batch, before
   `SpecificationComplete`. The test sheet is `docs/package_test_sheet.md`; the
   analysis and the next test (B8) are in `docs/vt_wait_analysis.md`.
2. The 8.10 GiB backup exists at `<work>/package_backup/` and every backup hash
   was checked before its package was replaced.
3. No file-integrity check was found in the resource reader. The Epic/EOS
   launcher layer was not reverse engineered.
4. The `.streamed` files were not fully parsed. They are mounted in slots 3/4
   but are not resource packages (their first directory word is not a plausible
   entry count) and are not part of this patch.
5. **The damage variant is not patched.** `pl00_clothes_damage_c_ng.decl` (15
   packages, 4 payload variants) also uses
   `usevirtualmapping	1.000000` and the same six `pl0000_Clothes_*` names. A
   save with the damaged outfit will still use the virtual texture. This stage
   changes only the decl named in the request; adding the same one-line edit to
   the damage decl would be a second, independent patch.
6. `scripts/check_clothes_log.py` archives the post-run `qconsole.log` as
   `<work>\logs\qconsole_<timestamp>_<variant>.log`, then turns it into a
   PASS/PARTIAL/NO-lines verdict and reports an unmatched
   `BeginBackgroundLoads()` (the B2 hang). It has been run on the real B2 log;
   the six loose-file counts there are correctly zero.

