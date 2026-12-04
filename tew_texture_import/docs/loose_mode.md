# Loose-file (development) mode: the real gate and how to open it

Date: 2026-11-20. State: **attempted; no visible loose override. The
production=2 write crashed; the gate-only run is negative as tested.** Memory
only; no file changes.

## Result (2026-11-20)

- Loose blue hair: **no visible change**. The FileCache was backed up and
  removed, so the cache is not the explanation for that run; the loose file was
  present at the correct path. The hair may have been preloaded at the menu
  before the gate was applied, or the gate was not active during the run.
- `production=2` (the broader switch) **crashed the game**; the tool now
  refuses `--production` without `--force-production`.
- The photo/visual memory of blue was not confirmed by any dump. Treat the
  loose route as **not usable as tested**; B7 remains the pixel route.


## 1. The gate

`FUN_140084d90` (resource open) is:

```c
if ((resource_loadLooseFiles == 0) || (2 < productionMode)) {
    loose_first = false;
} else {
    loose_first = true;
    ... try the loose file before the package ...
}
pkg = package_lookup(name);
if (pkg == 0 && !loose_first) {
    ... try the loose file ...
    log("Loose file missing from package: %s", name);
}
```

- `productionMode` is `DAT_149c9ee40`, set to **3** by `idLib::SetProduction`
  (`FUN_140086060`); the retail branch logs `PROD_PRODUCTION` and writes 4 then 3.
- `resource_loadLooseFiles` is `DAT_1428cd4d8` (cvar default 1).
- `com_production` and `com_forcePreproduction` are registered but **never read**
  (the only xrefs are to the cvar table). The console `set` path is gated in
  retail, so the cvars cannot switch it.
- The branch is `JGE` at `FUN_140084d90+0x22` (`0x140084db2`, bytes `7D 74`):
  production >= 3 skips the loose-first block.

So there are two memory-only switches:

1. **Gate patch (default, narrow):** `7D 74` -> `90 90`. The production test is
   skipped; the `resource_loadLooseFiles != 0` test still gates the block.
   This is the CE "patch A" and leaves the rest of the engine's production state
   at 3.
2. **Production global (broad):** write `DAT_149c9ee40 = 2` (or 0). The whole
   engine sees a non-production build; more side effects. Optional.

The earlier 2026-11-17 loose test failed because production was 3, not because
loose files are impossible. With the gate patched, a loose file **wins over a
packaged name**; a loose `.decl` wins over the packaged decl.

## 2. Tool

`scripts/dev_mode.py`:

```text
python scripts\dev_mode.py status                  # production, loose, gate bytes
python scripts\dev_mode.py enable                  # patch the gate
python scripts\dev_mode.py enable --production 2   # also write the global
python scripts\dev_mode.py restore                 # put the gate bytes back
```

- Run it with the game at the **main menu**, before loading the save; resources
  already opened stay cached.
- `enable` saves the current values/bytes to
  `dump/texture_import/dev_mode.json`; `restore` uses them. A restart resets
  everything.
- The tool checks the process, the module path and the `EvilWithin.exe` hash
  before writing.

## 3. What was tried before

- The **CE patch A** in `docs/ce_session_1.md` s.2 is the same `7D 74` -> `90 90`
  patch, but that sheet was **never run**: it targets the sandbox, which does not
  launch (CON-08). It is a plan, not a result.
- `com_production` and `com_forcePreproduction` were tried/analyzed as cvars;
  both are registered but never read, and the console `set` path is gated, so
  they do nothing.
- The 2026-11-17 loose test (`tew_addfiles.py`, real install) failed because the
  production gate was still 3; no memory patch was applied.
- The production global has exactly three writers, all in the startup
  initializer (`idLib::SetProduction`); no launch option or cvar lowers it.

So `dev_mode.py` is the first actual gate patch, not a repeat of a known result.

## 4. First test (blue hair, no package patch)

The blue hair payload is a plain `.bimage`; the hair material is not VT, so a
loose file is directly visible.

1. Copy the payload to the loose path:

   ```text
   <GAME_ROOT>\base\generated\textures\characters\pl\pl0010\model\texture\pl0010_hair_c_ng.bimage
   ```

   (source: `dump\texture_import\hair_test\pl0010_hair_c_ng_blue_rb.bimage`).

2. Start the game and stop at the main menu.
3. `python scripts\dev_mode.py enable`
4. Load the save where the hair is visible. Blue hair = loose-first works.
5. `python scripts\dev_mode.py restore`, remove the loose file, restart.

If the hair stays brown, check `status`: `loose` must be non-zero and the gate
must be `9090`. If the game was already in a level, return to the main menu and
reload.

## 5. What this changes for the texture work

- A loose **decl** can override the packaged one, so decl variants can be
  iterated without patching 21 packages (the 8.1 GB backup).
- A loose **image** can override a packaged image with the same name, so the
  clothes maps can be tested without package payloads.
- It does **not** remove the VT bind: the material is still associated with its
  atlas by name (`engine/resource_loading.md` s.6). The `.vmtr` probe and the
  slot question still apply.
- The loose lookup applies to every resource, so remove test files afterwards;
  a stale loose file can change unrelated assets.

## 6. Checks

- Gate bytes verified statically: `0x140084db2` = `7D 74` (`JGE 0x140084e28`).
- `dev_mode.py` compiles; `status` on a closed game reports
  "EvilWithin.exe is not running". The live read/write path is the same
  `Target` class used by `ew_layer_log.py`.
