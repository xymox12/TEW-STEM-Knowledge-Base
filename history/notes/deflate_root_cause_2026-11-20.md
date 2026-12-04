# Deflate root cause of the decl hangs; hair blue passes in game (2026-11-20)

Raw session note. Distilled into `formats/tangoresource.md` s.3, `engine/resource_loading.md`
s.9, `experiments/texture_import_tests.md` (TEX-T33, TEX-T34), `STATUS.md` and `DECISIONS.md`.

## 1. Hair blue: PASS in game

- Payload mode of `patch_packages.py`, in-place overwrite of
  `generated/textures/characters/pl/pl0010/model/texture/pl0010_hair_c_ng.bimage` in all 21
  packages.
- Step 1: pixel-identical control (recompressed original). Loaded normally.
- Step 2: R/B blue tint with the green/flow channel and alpha preserved
  (`pl0010_hair_c_ng_blue_rb.bimage`, sha256 `5c5f8ad9...`). Loaded; blue hair visible, flow
  and alpha intact.
- Uninstalled afterwards. `patch_packages.py status`: 21 packages `original`;
  `patch_vt_pages.py status`: atlas `not installed`.
- Superseded: the full-blue payload and the `--pad-to-old` variant (the padded control froze;
  padding was not the fix).
- Recent progress as reported by the user: "That worked for the control and the blue hair".

## 2. Root cause: `Z_FINISH` vs `Z_SYNC_FLUSH`

- Shipped package streams end with `00 00 00 ff ff`, a `Z_SYNC_FLUSH` empty stored block, not
  `Z_FINISH`.
- The engine's background loader keeps **one inflate state across files**. A `Z_FINISH` stream
  returns `Z_STREAM_END` (status 1); the shipped and `Z_SYNC_FLUSH` streams return status `-5`
  with `avail_in = 0` and the same total (5,592,646 bytes in the test).
- Every B1-B8f decl variant used the old `deflate` helper (`Z_FINISH`). The load stopped at
  `183 -> 184`, immediately after the patched decl, in every run. The materialmap failures were
  symptoms.
- Fix: `zlib.compressobj(9, zlib.DEFLATED, -15)` + `flush(zlib.Z_SYNC_FLUSH)`
  (`patch_packages.py`, commit `c33ec8c`). The helper is shared, so it also fixes the B8 decl
  variants and payload mode.

## 3. B8c rebuilt with the fix (not installed)

- Edits unchanged: `usevirtualmapping 0`, `virtualpagefilename ""`, the six shipped
  substitutes, `materialmap` unchanged.
- Self-test 6/6 (one package per distinct decl payload): 707-715 bytes changed, all inside the
  patch, every other entry identical; `compSize` 714-717, `uncompSize` 2405.
- Dry run: 21 packages, `compSize` 796-800 -> 714-717, backup 8.10 GB, file +0, nothing
  written.
- Image check unchanged: `pl0000_head_s_ng` in 20 of 21 packages (`pl00_clothes_m` 256^2
  low-res also unchanged); not new.
- Install command (user-run):
  `python scripts\patch_packages.py install --game-root <GAME_ROOT> --variant b8c`
- Result pending. This is the test that decides whether the non-virtual route works or whether
  the material completion is a real, separate issue.

## 3b. B8c load result and the magenta probe (2026-11-20)

- B8c installed by the user: ch4, ch5 and a ch6 autosave load normally. The `183 -> 184`
  stall is gone. The clothes look unchanged.
- Logged run 2026-11-20 13:35 (`Saved Games\TangoGameworks\The Evil Within (Epic)\base\
  qconsole.log`, 1,430 lines): Reunion (ch6) and Inner_Recesses (ch5) all pair
  `BeginBackgroundLoads` with `EndBackgroundLoads ... [n/n]`; no stall, no new image failure.
  B8c was fully installed 13:32-13:33 (manifest timestamps), before the log; uninstall after.
  The old 2,931-file player batch is absent because ch5 followed ch6 (player assets already
  resident); the earlier ch4/ch5 run covers the fresh case.
- The unchanged look is expected only if the material is still atlas-backed: the substitutes
  are the wrong kind of map, and the diffuse substitute `hand_p_ng` is a light-grey hand power
  map. Decoded for reference: `hand_p_ng` is a mostly uniform light-grey map.
- Built `scripts/make_magenta_probe.py`: copies the `hand_p_ng.bimage` header and record
  table byte for byte (BC1 2048^2, 10 mips) and fills every mip with solid magenta.
  Payload `dump/texture_import/magenta_probe/hand_p_ng_magenta.bimage`, 2,796,446 B,
  sha256 `fab08fa4...`; all mips decode solid magenta; 21 packages, 4 distinct source copies.
- Payload self-test 8/8 (in-place comp 2,043,821-823 -> 4,204; forced insert -> 705,176-177);
  `--stack` sandbox test installs B8c then the payload, one uninstall restores the original;
  dry run 21 packages, comp -> 4,204, file +0.
- Tool: `--stack` added (payload on top of an installed variant, keeps the original backup);
  `--pad-to-old` refused (superseded, and its padded stream could not decode); payload
  self-test output uses `package_selftest_<stem>`.
- Interpretation: magenta clothes = the decl diffuse is bound; unchanged = the material still
  samples the VT atlas (consistent with the name-based `.vmtr` bind, s.6 of
  `engine/resource_loading.md`).
- **Result (2026-11-20): no change.** The probe was verified installed (decl b8c, image sha
  `fab08fa4...` in the packages); Sebastian's clothes stayed normal in ch5. The load screen
  flashed briefly on the first loads, which fits the decl changing the load path (the six
  ordinary images are requested) but not the sampled texture.
- Conclusion: the decl's `diffusemap` is not sampled; the material stays atlas-backed. The
  `usevirtualmapping 0` route is load-only. The atlas route (B7) is the pixel route. TEX-OI-18
  closed with this answer.
- Static follow-up (2026-11-20): `FUN_1401d14e0` binds only when `material+0x120` (a page-source
  string) is set; `FUN_1402db780` opens `<name>.pages`. `useVirtualMapping` and
  `virtualPageFileName` are render parameters (`FUN_1401beaf0`), not the bind string. The
  name -> rect association is the text index `common_vmtr.vmtr` (`FUN_1402ccc70`, table at
  `VTsystem+0x148`). The clean clothes record is line 448.
- Built `scripts/patch_vmtr.py` (rename the record to `..._novt`, backup, dry run, uninstall)
  as TEX-T36 / TEX-OI-25: B8c + magenta `hand_p_ng` + record rename. Self-test and dry run pass
  (1143 records, 122,728 -> 122,733 B). Not installed. Caveat: `FUN_1401cbab0` may set
  `material+0x120` for a preload list.
- In-game result (16:18-16:21, all three installed): head fine, jacket wall/turquoise,
  legs skin with eyes, no magenta. Not the atlas at rect 0 and not the expected grey substitutes;
  either the bind remained with a lost rect, or the decl substitutes are visible but the base
  slot is not `diffusemap`. Follow-up: `findImageInMaterial` with the probe installed.
- In a loaded chapter-5 save, `findImageInMaterial characters/pl/pl0000/model/texture/hand_p_ng`
  printed the header and no materials. The command scans normal stages 1-3; the B8c decl names
  `hand_p_ng` as diffusemap but the material does not expose it as a normal stage. Consistent
  with the VT bind / magenta result (with the stage-filter caveat).
- B7 real (untinted) PASS 2026-11-20: the baked-diffuse tiles are installed; the bespoke
  diffuse is visible on Sebastian's clothes in chapter 5. Atlas `a7b9d242...` (+7.89 MB),
  original backup `b24681fc...`; atlas left installed as the mod. TEX-T32 / TEX-OI-19.
- New custom hair/clothes PASS 2026-11-20: grey hair payload (R/G/B new, shipped alpha) in all
  21 packages; new clothes sheet tiles installed (atlas `739707...`, +6,205,760 B). Screenshots show
  the teal/gold waistcoat and dark trousers. TEX-T38/TEX-T39.
- Loose test (2026-11-20): blue hair from the loose path showed no visible change; the FileCache
  was backed up and removed, so the cache is not the explanation. The gate-only run may have been
  confounded by a preloaded hair image. The broader `--production 2` write **crashed the game**;
  the tool now refuses `--production` without `--force-production`. Loose route not usable as
  tested; CON-02 closed negative.
- Loose-file dev gate (source review 2026-11-20): `FUN_140084d90` takes loose-first only when
  `productionMode <= 2` and `resource_loadLooseFiles != 0`; `FUN_140086060` sets
  `DAT_149c9ee40 = 3` in retail. `com_production`/`com_forcePreproduction` are never read.
  The branch is `JGE` at `0x140084DB2` (`7D 74`). Built `scripts/dev_mode.py` (NOP the branch,
  optional production write; memory only) and `docs/loose_mode.md`; TEX-T37. Not run.

## 4. State at the end

- Game: all 21 packages `original`; VT atlas not installed.
- Repo: `c33ec8c` (sync flush), `128af24` (hair/test-register docs); doc edits of this session
  committed separately.
- KB: hair PASS, deflate rule, non-virtual corrections, TEX-T33/TEX-T34, registry updates.
