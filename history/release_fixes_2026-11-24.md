# Release fixes, 2026-11-24

Follow-up to [release_build_test_2026-11-24.md](release_build_test_2026-11-24.md). Three
release blockers fixed on branches; the owner reviews and merges. Nothing was merged,
pushed, rebased or rewritten, and the "TEW release TODO" sheet was not edited.

## Environment and method

- Game root `<OLD_GAME_ROOT>` only (`virtualtextures\common_vmtr.pages`
  3,547,940,032 B checked before the runs). The modded live install was not used.
- One new work folder per run under `Command_console\dump\release_fixes_2026-11-24\`.
  Each was seeded with `rig\*`, `rig/hinges.js`,
  `hierarchy_search/package_inventory.json` copied from `dump\characters`, plus the
  `_inventory/` and `_textures/` caches from `dump\kb_release_test_2026-11-24\char_dmg`
  (both VT mips present). No write to `dump\characters`, `dump\chapters` or a game folder.
- All exports and the baseline used the same interpreter:
  `tew_texture_import\.venv\Scripts\python.exe` (Python 3.13.17, numpy 2.5.5,
  Pillow 13.0.0, unicorn 2.1.4). Baseline `main` was extracted with `git archive`
  into a scratch folder; `TEW_MAP_SCRIPTS` pointed at the canonical map scripts.
  Every run used `--no-render` and `--out` equal to `TEW_WORK`.
- Pillow 13 encodes PNGs differently from the 2026-11-24 release test's Pillow 12.3:
  fresh half `pl0000.glb` is 13,871,336 B here (the 17 Nov reference size), not
  13,896,036 B. Baseline and fixed runs were therefore compared in this one
  environment; where bytes differ, the glTF JSON without `bufferViews`/`buffers`
  and all decoded image pixels were compared.

## Branches and commits

| Repo | Branch (from) | Commit | Summary |
|---|---|---|---|
| `tew_character_export` | `release-fixes` (from `damage-export`) | `29c0672` | Fix texture-mode cache staleness and missing-texture validation (CHR-O29/CHR-O30) |
| `tew_map_export` | `release-docs` (from `main`) | `67dbea9` | Point README examples at the stock install (MAPF-OI-50) |

`29c0672` changes three scripts: `export_character.py` puts the texture mode in the
cache inputs of decode/prepare/glb/rigged/variants and passes the material table to
validate; `decode_character_textures.py` overwrites the VT PNGs it writes and copies
alias materials after the VT refresh; `validate_character_glb.py` compares the glb's
textured materials with `material_table.json`, excludes intentional non-textured
materials (placeholders, the unused eye-screen card, the legacy cornea) and fails with
the missing names. `67dbea9` changes only `tew_map_export/README.md` (s.3a): the four
`--game` examples use `TheEvilWithin_old`, plus one line requiring an unmodded install.

Default export output is unchanged (T1/T2 byte-identical to `main`).

## T1-T7 results

Sizes/hashes are the unrigged glb; rigged glbs follow the same pattern. "Textured" is
materials with a `baseColorTexture` out of the glb's total materials. Image sizes are
the distinct decoded PNG dimensions in the glb.

| # | Test | glb bytes / sha256 | textured | image sizes | Result |
|---|---|---|---|---|---|
| T1 | `pl0000` half, fresh: `main` vs `release-fixes` | both 13,871,336 / `7922c7e237064aa19fead2607d7054fd0a0f29071a4450ebb0524bd49eda3059` (rigged 14,523,644 / `33c22d8802eca47b`) | 11/12 both | 6×1024², 9×512², 6×960², 3×480×240, 2×480², 1×256×128 | **PASS** byte-identical; JSON and 27 image pixels identical |
| T2 | `em1100` half, fresh: `main` vs `release-fixes` | both 5,115,920 / `969205929842d8e9dab796ea8d9cc47884b18d5b76d547f21c960ad336fae24d` (rigged 5,271,272 / `a4892b47074a8ef8`) | 5/5 both | 4×960², 2×480², 2×240×120, 1×64² | **PASS** byte-identical; JSON and 9 image pixels identical |
| T3 | `pl0000` full, fresh: `release-fixes` | 16,198,216 / `9eaa83777b201b16378dc893999b6f780ed33506a5aa911d06371bf2f3961a89` (rigged 16,850,528 / `c255f9bda98f0a8b`); decode 43 PNG / 119.7 MB | 11/12 | 12×1024² (VT up from 960² after the prepare cap), 9×512², 2×960², 2×960×480, 1×512×256, 1×256×128 | **PASS** |
| T4 | `pl0000` half then full, same folder: full result vs T3 | 16,198,216 / `9eaa83777b201b16378dc893999b6f780ed33506a5aa911d06371bf2f3961a89` (rigged 16,850,528 / `c255f9bda98f0a8b`) | 11/12 | same as T3 | **PASS** byte-identical to T3, not to the half glb |
| T5 | T4 folder, half again: result vs T1 | 13,871,336 / `7922c7e237064aa19fead2607d7054fd0a0f29071a4450ebb0524bd49eda3059` (rigged 14,523,644 / `33c22d8802eca47b`) | 11/12 | same as T1 | **PASS** byte-identical to T1 |
| T6 | validate on the broken `main` fresh full export, with the fixed validator | 7,096,072 / `9a8d1c1ecee4d91c1680e7fb2265b9b0865689e69d6618a3c00acfbcb85bdaca` (release-test folder) | 4/12 | 10 images | **PASS** exit 1: "4/11 expected", names hand, teethtongue, tools, tools_metal, clothes, eye, pl0010_face |
| T7 | validate on T1-T5 outputs (7 glbs) | — | 11/11, 5/5, 11/11, 11/11, 11/11 | — | **PASS** all exit 0, no warnings |

T4 needed a second, identical half → full run in its own folder (`t4_full`) because the
first T4 folder went on to T5 and its full-stage glb was overwritten. Both full-stage
runs produced the same bytes and sha256.

## Registry / KB updates

`registries/open_items.csv` (CHR-O29, CHR-O30, MAPF-OI-50 → fixed on branch, pending
merge), `registries/bugs_fixed.csv` (CHR-B26, CHR-B27, MAPF-OI-50; count 80 → 83),
`README.md` (count), `pipelines/character_export.md` (VT mip, s.17.2, s.17.14),
`STATUS.md` (release-test bullets, repository state), and this file. The KB was not
committed; its pre-existing uncommitted review edits were left untouched.

## Evidence tags

All results are `[data]` (exports, hashes, pixel comparisons) and `[git]` (branch heads
and commits). Branch heads: `tew_character_export` `release-fixes` @ `29c0672`,
`tew_map_export` `release-docs` @ `67dbea9` (2026-11-24).
