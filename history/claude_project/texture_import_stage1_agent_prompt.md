# Texture import project: kickoff brief and stage 1 prompt

Written 2026-11-15, revised 2026-11-16 after reviewing the console reference. This starts a new effort with
its own repo and stage numbering, separate from the map and character export work. Its docs live in the same
Claude project, prefixed `texture_import_`. Goal: take a texture that the export pipeline produced, edit it,
and get the game to display the edited version. First target: Sebastian's face.

## How to use this
The fenced block below is the prompt for the agent. Everything above the block is context for you.

Items marked **(assumed)** come from the export project's notes or the console reference, not from a fresh
check on the PC. Stage 1 verifies them before anything is built on top.

## Decisions already made
- **Native route.** We rebuild the game's own texture file and get the game to load it. No runtime
  injectors (Special K, Resorep).
- **Console first, Cheat Engine as fallback.** The game's console can likely answer the loader questions
  directly. Cheat Engine (run by the user only) is kept for whatever the console can't settle.
- **New repo, new stage numbering.** The export repos stay read-only references.

## Revision 2026-11-17
Added task C0: before the console sheet is written, the agent checks each command and cvar the plan uses in
the exe with the REA MCP (live or stub, how it can be set, expected output), and traces the
`resource_loadLooseFiles` lookup. Reason: earlier attempts found many retail commands are empty handlers or
can't be set from the console.

## What changed in revision 2026-11-16
The user's console reference (github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars, retail build)
shows:
- **`resource_loadLooseFiles` defaults to 1** and is referenced by the game, so the resource system probably
  checks for loose files before packaged ones. There is no `fs_game` or `mods` folder cvar (unlike RAGE).
- Load-tracing cvars exist: `resource_showLoads`, `resource_showLoadFileFromPackage`, `fs_debug`,
  `fs_reportReads`, plus `conDump` to save the console text.
- Image tools exist: `listImages files`, `findImageInMaterial`, `writeImage` (dumps a loaded image to TGA),
  `testImage`, `reloadNonVirtualMaterials` with `image_allowreloads`, and `RenameResource`.
- The engine contains a DXT compressor (`TestJobParallelHQDXTCompress`), a hint that character `.bimage`
  payloads are standard BCn under a wrapper.

So stage 1 now includes a **loose-file swap test that needs no encoder**: an original, unmodified `.bimage`
from another character placed at Sebastian's face path in the sandbox. If his face changes, loose-file
override works and the rest of the project is mostly the encoder.

## Open questions, in the order stage 1 answers them
1. What format is the face texture stored in, and is it a plain `.bimage` or virtual-texture pages?
2. Does a copied game folder launch, so that it can be the sandbox?
3. Where does the engine look for loose files, and does a loose `.bimage` override the packaged one?
4. Does our decoder match what the game itself decodes (`writeImage` ground truth)?
5. Which storage formats will the loader accept? (Decides whether we need a proprietary encoder.)
6. Only if loose files fail: can a package entry be patched in place, and is anything checksummed?

````markdown
# Texture import, stage 1: survey, sandbox, loose-file test and loader formats

## Background
Two existing repos export assets from The Evil Within (Epic build) and are your reference material.
Read their READMEs first; do not edit them.
- `tew_map_export\`: package (`.tangoresource`) reading,
  entity and mesh export, virtual-texture route for map surfaces.
- `tew_character_export\`: character meshes, materials and
  textures. Sebastian is `generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model`; material decls
  are at `generated/decls/material/<material>.decl`; textures at `generated/textures/<path>.bimage`.
  The texture decoder is the game's own code, emulated with Unicorn against one specific exe build.

A third reference is the user's console inventory, github.com/xymox12/The-Evil-Within-Console-Commands-and-CVars
(`console_cmds.md`, `cvars.md`): every command with its handler address, and all 3,326 cvars with defaults,
flags and a reference count. Use its addresses as starting points for static analysis.

This project does the reverse of the export: put an edited texture back so the game displays it. The first
target is Sebastian's face (the sheet that also carries hair, ears, teeth and tongue). Working name for the
repo: `Command_console\tew_texture_import\`.

Known from outside the repos:
- Community mods for this game replace whole `.tangoresource` files in `base\`, so modified packages load.
  Whether the game checks per-entry hashes is not known.
- `resource_loadLooseFiles` defaults to 1 and is referenced in the exe. No mod-folder cvar exists. The game's
  internal paths start with `generated/` and `fs_generatedPath` = `generated`, so the most likely loose
  location is `<game>\base\generated\textures\...\<name>.bimage`. (assumed; this stage tests it)
- `resource_packageStaysResident` = 1 ("entire package will get loaded into memory on startup"), so restart
  the game between tests rather than relying on hot reload until hot reload is shown to work.

## Overall plan (for orientation; this stage covers steps 1 to 4 only)
1. Survey the target textures offline.
2. Set up a sandbox copy of the game with backup and restore.
3. Console session in the sandbox: trace file loads, run the loose-file swap test, dump ground-truth images.
4. Loader format question (static analysis; Cheat Engine only for what the console can't settle).
5. Encoder with a round-trip test (decode original → encode → decode → compare, and against `writeImage`).
6. Package patcher, only if loose files don't work.
7. `import_texture.py`, a manifest and an uninstall step.

## Stage 1 tasks

### A. Target survey (offline)
1. Trace the face from `pl0000_ng` through its material decl(s) to every texture it uses: diffuse, normal,
   specular or gloss, and anything else the decl references. The export found 14 materials for Sebastian;
   identify which ones cover the head sheet.
2. For each texture record: package and entry, internal path, stored size and compression, and every
   header field you can name (width, height, mip count, format code, colour space flags, alpha).
   State clearly whether each is a plain `.bimage` or is delivered through virtual-texture pages. If the
   face is virtual-textured, stop and report at checkpoint 1, because that changes the whole plan.
3. List every other copy of the same textures: non-`_ng` variants, lower-detail or streamed copies, and
   copies in other packages (each chapter package may carry its own). Give counts and whether the copies
   are byte-identical.
4. Describe what the emulated decoder actually does: what goes in, what comes out (BCn blocks, RGBA or
   something else), and whether the stored payload is a standard block format under a wrapper or a
   proprietary codec. Give evidence.
5. Pick a **swap donor** for the loose-file test: an original `.bimage` from a different character with the
   same width, height, mip count and format code as the face diffuse, and visibly different (another face is
   ideal). Give two candidates in case one fails. If no exact match exists, report the closest and why.

(Task C0 below is offline static analysis. You may start it while working on A, but stop at checkpoint 1
regardless and report C0 progress there; finish it before checkpoint 2.)

### B. Sandbox
1. Confirm the two installs (`TheEvilWithin_old` and `<GAME_ROOT>`) and their exe sha256
   against the known-build fingerprint from the export project.
2. Propose a sandbox: a full third copy of the game in a folder the user chooses. Report the disk space
   needed and ask before copying. Do not copy until the user agrees.
3. Write `scripts\sandbox.py` with `manifest` (sha256 of every file under the game folder), `verify`,
   `restore` (copy originals back from the reference install) and `clean` (list, and after confirmation move
   to `_to_delete\`, every file not in the manifest). Never write outside the sandbox.
4. The user will test whether the sandbox copy launches. If it doesn't (launcher or DRM tie to the install
   path), report options; do not work around it yourself.

### C0. Static check of the console tools (REA, before writing the sheet)
Past experience on this game: many retail console commands are empty handlers that just return, and some
cvars can't be changed from the console. So before relying on any of them, check the code with the REA MCP.
Check only the items this plan uses, not the whole inventory:
- cvars: `resource_loadLooseFiles`, `resource_showLoads`, `resource_showLoadFileFromPackage`,
  `resourceLoader_verbose`, `fs_debug`, `fs_reportReads`, `image_allowreloads`, `resource_packageStaysResident`
- commands: `conDump`, `listImages`, `findImageInMaterial`, `writeImage`, `testImage`,
  `reloadNonVirtualMaterials`, `Reload`, `RenameResource`, `Print`, `List`
Start from the handler addresses in `console_cmds.md`, and find each cvar's registration and read sites.
For each item, record:
1. **Live or dead.** Command: real handler or stub, and what it actually does. Cvar: every read site and what
   it gates; flag it if it is never read or only read on a path retail can't reach.
2. **How it can be set.** Console, launch line only (`+set`), config file only, or not at all (read-only,
   cheat-protected, read once at startup). Decode the cvar flag bits from the registration code and document
   the meaning of each bit you use.
3. **Expected output**, so the sheet can tell the user what to look for.
Special case, `resource_loadLooseFiles`: it already defaults to 1, so the question is the loose-file lookup
itself. Trace from its read site: what path is built (root, `generated/` prefix, extension), the lookup
order against packages, any conditions (file types, startup only, dev-only flags), and whether `.bimage`
textures go through it. If the trace gives an exact override path, use it for the swap test.
Output: `docs\console_tools_check.md` (one table plus the loose-file trace). Drop dead or unsettable items
from the sheet, and say where a replacement exists. This is a filter: the swap test stays the proof.

### C. Console session (sandbox only, run by the user)
Write `docs\console_session_1.md`, a step-by-step sheet the user can follow in one sitting, using only items
C0 found live and settable, each with how to set it (console, launch line or config). Contents:
1. **Load trace.** Launch line and console settings (`resource_showLoads`, `resource_showLoadFileFromPackage`,
   `fs_debug`, `fs_reportReads`, `resourceLoader_verbose`, as available). Load a save where Sebastian is
   visible, then `conDump <file>`. The agent then parses the dump: which paths the engine probes for the
   face textures, in what order, and whether any loose path is tried.
2. **Image identification.** `listImages files` (and other modes if useful) and
   `findImageInMaterial <face image>`: confirm the image names the game uses for the face match task A.
3. **Ground truth.** `writeImage` for the face diffuse and normal (work out from the handler what
   `<imageProgram>` must be). The agent compares these TGAs with the decoder output and reports the
   difference.
4. **Loose-file swap test.** The agent copies the swap donor's original bytes, unmodified, to the loose path
   the load trace points to (or `<sandbox>\base\generated\textures\<face path>.bimage` if the trace shows
   nothing), after `sandbox.py manifest` has run. The user launches, loads the same save, and reports with a
   screenshot and a fresh `conDump`. If the face doesn't change, try the second candidate path the trace
   suggests; stop after two attempts.
5. **Hot reload (only if 4 worked).** With `image_allowreloads 1`, swap the loose file for the second donor
   while the game runs and try `reloadNonVirtualMaterials` (and `Reload` if relevant). Report whether the
   face updates without a restart.
6. **Do not use** `deleteGenerated`, `CleanupCasDirectory`, `copy`, `compressFile`, `decompressFile`,
   `writeEntitiesFile`, `reexportDecls`, `touchDecl` or any other command that writes or deletes files.
7. After the session: `sandbox.py clean` lists the loose file and any files the game created.

### D. Loader format question
1. Static analysis of the exe: locate the image loader that reads the `.bimage` header and find where it
   branches on the format field. List every format code it handles and what each path does, as far as you
   can tell. Mark anything that looks like plain BCn or uncompressed RGBA. (The loose-file lookup
   is traced in C0.)
2. Cross-check against the packages: histogram of format codes across all `.bimage` entries in the game,
   with one example path per code. A code the game ships with is a code the loader certainly accepts.
3. Only for questions the console session couldn't settle: write `docs\ce_session_1.md`, a Cheat Engine sheet
   for the user (module-relative addresses, breakpoints, conditions, what to read and write down, what each
   result would mean). One sitting. Assume the user knows Cheat Engine basics but not this exe.

## Rules
- **Never run `EvilWithin.exe`.** Only the user runs the game, the console and Cheat Engine.
- No third-party binary downloads or external modding tools. Python packages go into the user's PyCharm
  project venv only, never the global Python. Ask if you can't find it.
- **Never modify either real install or the save folders.** Writes into a game folder are allowed only
  inside the sandbox, only after `sandbox.py manifest` has run, and in this stage only the swap-test file.
- Don't delete files on the PC; list leftovers. Outputs go under `Command_console\dump\texture_import\`.
- Repo: code and docs only; anything extracted from the game is git-ignored. No personal names, user names
  or user paths in files or commit metadata (neutral git author). The README must say how to regenerate
  every output.
- Reuse the export repos by importing from them or citing them. Don't copy their scripts and don't edit them.
- Delegate bulk listing, grepping and doc writing to a cheaper model where it's up to the job.

## Checkpoints: STOP after each one and wait for the user's reply
Each gets a short report: findings, evidence (counts, offsets, examples), open questions, next step.
1. **Target survey:** the texture table, the list of copies, plain vs virtual-textured, what the decoder
   outputs, and the swap donors.
2. **Sandbox and console sheet:** build check, proposed location and size, `sandbox.py` ready,
   `console_tools_check.md` (live/dead/settable table and the loose-file trace), `console_session_1.md` ready. Wait for the user to approve the copy, test that it launches and run the
   console session.
3. **Results and loader formats:** load-trace findings, swap-test and hot-reload results, `writeImage`
   comparison, the format-code table and histogram, and `ce_session_1.md` if needed. Recommend stage 2:
   loose files or package patching, and a standard format or a matching encoder.

Checkpoint 3 ends stage 1. Do not start any stage 2 work (encoder, package patcher, import tool), even if the
next step looks obvious. Stage 2 gets its own prompt after the user has reviewed checkpoint 3.
````

## After stage 1
Stage 2 depends on checkpoint 3. Best case: the swap test works and the loader takes a standard BCn format,
so stage 2 is a simple encoder with the round-trip test, delivered as loose files with hot reload for quick
iteration. If loose files fail, stage 2 adds the package patcher. If the loader only takes a proprietary
codec, stage 2 is reverse engineering it, and it is worth pausing to decide whether the project is still
worth the effort.
