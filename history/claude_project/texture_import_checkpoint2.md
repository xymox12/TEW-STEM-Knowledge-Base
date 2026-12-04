Checkpoint 2 — sandbox, C0 and the console sheet
Sandbox (approved copy done)
robocopy copied 300 files / 58.349 GB in 4 min 39 s, 0 failed, 0 mismatched to <SANDBOX> (Command_console excluded; the game root's debug.log and chapter6_opening_map.html came along, 53 KB).
sandbox.py manifest immediately after: 300 files, 62.65 GB (decimal bytes; 58.35 GiB).
sandbox.py verify: changed 0 / missing 0 / extra 0. The manifest's EvilWithin.exe is the known 6310988039db58fc…14db, and no Command_console/ path is in it.
Ready for your launch test. Nothing was written to either real install.
C0 — the main results (docs/console_tools_check.md)
Every cvar on the plan list is console-locked. The registration (FUN_140d495c0 → FUN_140d4aab0) stores flags after flags |= 8 unless one of 0x1c010 is set; the set/toggle handlers (0x140D4D320/0x140D4D4A0) then run:

if (flags & 0x4000) "can only be set on the command line";
if (flags & 0x8000) "is read only";
if ((3 < productionMode) || (flags & 0x10)) { ...set... }   // else silent return
None of the eight carries 0x10, so they are refused from the console. productionMode (DAT_149c9ee40, set by idLib::SetProduction) is stored as 0 (dev) or 4 then 3 (production); the engine's own setter FUN_140d4c1a0 uses force=1 and bypasses the gate, the text set command does not.

item	verdict
resource_loadLooseFiles	live, 1 read site 0x140084D9F; default 1; belongs to the file-open wrapper
resource_showLoads	live, 8 sites; value 2 prints idResourceList::Load( type : name ); console-locked
resource_showLoadFileFromPackage	live, 2 sites; console-locked
resourceLoader_verbose	live, 2 sites; gates ResourceLoader: call load [%s]; console-locked
fs_debug / fs_reportReads	live, 11 / 1 sites; console-locked
image_allowreloads	live, 1 site 0x14022CAE0; only matters when production ≠ 0; console-locked
resource_packageStaysResident	live, 1 site; console-locked
vt_filePath, vt_filePathVmtrOverride	dead for override — the VT init writes both (force=1) and nothing reads them
vt_loadDevlopmentVMTRPages, vt_allowDevelopmentPages	live, but they only switch the whole atlas between common_vmtr and *_vmtr_ng_v29_<n>_C
vt_genMissingPages	live, writes page files; do not use
vt_setSource <name>	live command; loads ../virtualtextures/<name>_vmtr.pages; whole atlas
listImages, findImageInMaterial, writeImage, testImage, reloadNonVirtualMaterials	live handlers verified in FUN_1402377C0
conDump, Reload, Print, List, RenameResource	removed-in-retail; dropped, replacements given (qconsole.log, reloadNonVirtualMaterials, find, listImages)
writeImage correction: the second argument is the image name (the handler resolves it with the same lookup as findImageInMaterial), not a render program. It prints Writing <w>x<h> image to <file>.

Loose-file trace (FUN_140084D90):

if (loadLooseFiles == 0 || productionMode > 2)  loose_first = false;
else { f = fs->Open(name); if (f) return f; }        // loose wins
pkg = package_lookup(name);
if (!pkg && !loose_first) { f = fs->Open(name); if (f) { "Loose file missing from package: %s"; return f; } }
if (resource_dumpfiles && pkg) { copy package bytes OUT to the loose path }   // opposite direction
The path is the internal name unchanged under base\ — proven by the shipped constantcolor_1_1_1_1_.bimage (identical to the package entry). No extension filter; .bimage goes through it. **Static expectation: with production mode 3, loose-first is off and an existing package texture wins.** vt_* gives no per-material override, so a face edit still means rewriting the 348 page records in the 3.5 GB atlas.

Swap payloads (built and verified)
scripts/make_test_textures.py wrote to dump\texture_import\session\swap\; all are 5,592,646 B, exact geometry/codec (2048², 10 mips, BC3, fmt 10):

file	check
pl1010_hair_c_ng_donor.bimage	Kidman hair; mean RGB 63/44/30 vs target 24/20/18 — clearly blonde
pl9000_hair_c_ng_donor.bimage	Joseph hair; mean RGB 24/23/22 — close/grey, second choice
pl0010_hair_c_ng_magenta.bimage	header copied from the original, every record rebuilt from one repeated BC3 block; decoded back to (255,0,255,255)
pl9000_head_s_ng_donor.bimage	spec backup for pl0000_head_s_ng, exact match
Console sheet (docs/console_session_1.md)
One sitting, sandbox only, using only live handlers: baseline log → listImages files → findImageInMaterial → writeImage TGAs → donor swap at base\generated\textures\…\pl0010_hair_c_ng.bimage → magenta at the alternate root if needed → hot reload with +set image_allowreloads 1 + reloadNonVirtualMaterials → sandbox.py clean/restore. It tells you exactly what to send back and what each outcome means for stage 2.

What I need from you
Launch the sandbox copy to confirm it runs (if it refuses, §6 of docs/sandbox.md lists the options and I will not work around it).
Run the session when convenient and send the log(s), TGAs, screenshots and console text.
The static reading predicts the donor swap will not change the hair. If that is what happens, stage 2 (after your review) is a package patcher, not a loose-file importer — the session is the decisive proof, so it is still worth running.

Leftovers (not deleted): the sandbox test folder in %TEMP%, the _scratch decls, and the logs under dump\texture_import\. Repo is at f02baef with the neutral author.
