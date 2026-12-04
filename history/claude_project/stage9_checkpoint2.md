Checkpoint 2 — general character export
Stopped here as requested. Branch stage9-generalise (not merged to main). Full report is also saved at dump\characters\_inventory\checkpoint2.md.

Commits
commit	subject
0482ad2	Generalise the character table, rig and exports beyond Sebastian
c35403a	Document the general character export and add the per-id pipeline driver
8444101	List assembly-only materials in the character query and finish the docs
ceee904	Use the stored root joint name instead of assuming origin
What changed
script	change
pkgscan.py (new)	One content-keyed package scan: meshes + submeshes, material decls, md6defs (expressions), entityDefs, entity records, .bimage names/packages, VMTR rects. Cached re-read is 0.2 s.
character_table.py (new)	209-id table, 1,157 meshes, display names, spawns, variants/LODs, materials, assemblies, attachments. --summary, --character, --assemblies.
material_resolver.py (new)	Decl-driven storage/alpha/cut-off/placeholder/hair-map resolution; no package rescans.
char_rig.py (new)	Stored parent-array locator for any mesh, name merge with master-parent rule, bind globals, attachment transforms.
extract_character_meshes.py	--character: exact per-id/assembly/attachment set under <id>/extract; legacy --family untouched.
collect_materials.py	--character/--assembly; resolver-based; <id>/materials/<id>.json; damage off by default.
build_texture_jobs.py	--character/--assembly/--attachments; exact material set; decl storage/alpha/hair maps; removes the ~50 s rescan.
decode_character_textures.py	--character; per-job package; decl-driven extra maps; generic cut-out sheet; Sebastian’s four legacy maps kept.
prepare_export_textures.py	--character; generic MASK/BLEND/cornea/hair rules; Sebastian’s legacy branch byte-identical.
export_character.py	--character/--assembly/--attachments; part replacement; per-id paths; legacy flags kept.
export_character_rigged.py	Generic merged skeleton, one skin per source mesh, helper nodes, attachments, empty-skin pruning; pl0000 still uses hierarchy_stored.json/sebastian_rig.
validate_character_glb.py	Per-primitive bind check for every skin.
rig_pose_check.py	Skips unused skins, reports min stretch, full activity data.
render_meshes.py	--character/--assembly/--attachments.
glb_render.py (new)	Textured CPU renderer, four views, --pose JOINT:AXIS:DEG, MASK/BLEND.
helpers_report.py (new)	Helper joints, expression rule counts, 3-pose metrics for every helper id.
materials_report.py (new)	Per-character material report + manifest materials block.
export_one.py (new)	Resumable full per-id pipeline driver with logs/timings.
make_contact_sheet.py (new)	Stacks views + pose into <id>/renders/contact_sheet.png.
docs	docs/character_table.md, docs/character_export.md, docs/stage9_regression.md; README updated.
Character table
character_table.py --summary:

209 ids, 1157 meshes, 97 spawned, 781 materials
families: animal 5, enemy 69, npc 68, player 64, zombie 2, zombie_boss 1
4 ids have assemblies (76 extra assembly rows)
1,172 per-id material entries (the Part 1 figure); 781 distinct names.
965 per-id VT entries; 1,172 per-id entries with a decl.
110 ids have helper-like joints; 47 ids have an expressions table.
--character np00xx now lists the assembly-only np00xx_0053_head_c_ng and np00xx_eye0050_c_ng (Step 1 check).
Against Part 1: 209 / 1,157 / 97 and the per-id spawns match exactly. Two material figures differ because the new scan is broader: 965 vs 964 VT and 1,172 vs 1,163 decls — the extras are shared non-character materials (leslie_mirror, sd_glass_00_*, pl8300_eye_occlusion-style). 81 md6defs mention expressions; 76 parse to rules (Part 1 counted 80 by substring). No mesh or spawn number changed.

Regression
Byte-identical:

out/sebastian.glb = pl0000/out/pl0000.glb (13,871,336 B, 7922c7e237064aa1…).
out/sebastian_rigged_stored.glb = pl0000/out/pl0000_rigged.glb (14,523,644 B, 33c22d8802eca47b…).
All 43 textures/char files and 43 textures/export images.
material_config.json (after restoring the legacy key order).
The extracted pl0000_ng / pl0010_ng / pl0020_ng payloads and report rows.
Explained differences:

sebastian_rigged.glb (inferred): the new character path uses the stored hierarchy; the legacy --hierarchy rig/hierarchy.json switch reproduces the old file byte-identically.
sebastian_builtin_head.glb is a stale stage-3 file (source_submesh in extras); current code writes source_material, and the runtime untextured export is byte-identical.
material_config.json differed only in key order before the final fix.
Legacy untextured, stored-rigged and inferred-rigged commands were re-run to temporary outputs and all match. Details: docs/stage9_regression.md.

Six exports
id	name	meshes / prims	joints	skins	mats	placeholders	glb MB (unrig/rig)	validate	time	warnings
pl1000	Kidman	1 / 13	127	body:127	11	none	7.64 / 7.92	pass	5.3 s	none
np00xx	Haunted ch6 assembly	3 / 17	128	head:109, upper:120, lower:125	4	none	1.44 / 1.55	pass	7.9 s	none
np00xx	Haunted default	1 / 4	125	body:125	3	none	1.45 / 1.52	pass	5.0 s	none
em8400	Keeper	1 / 8	111	body:111	6	none	7.26 / 7.72	pass	6.7 s	none
pl9000	Joseph	1 / 16	114	body:114	11	none	9.56 / 9.89	pass	5.3 s	none
em1000	Laura	1 / 7	199	body:199	3	none	6.72 / 6.87	pass	6.2 s	none
em1100	Sadist	1 / 5	113	body:113	5	none	4.05 / 4.20	pass	5.2 s	none
Full pipeline times: pl1000 48.6 s, np00xx (both) 32.8 s, em8400 49.7 s, pl9000 54.8 s, em1000 68.2 s, em1100 51.2 s. No validator warnings. The map validator is run on the unrigged file because it rejects skinned meshes; validate_character_glb covers both.

Keeper --attachments: 9 prims, 7 materials, 8.23/8.72 MB, validates; the wp8401 hammer is at attach_01 (right hand).

Material checks: Kidman hair and lashes are MASK with base textures, cornea is a textured BLEND; Haunted 0053 head and eye0050 both have base+normal. All six glbs have zero placeholders. Sebastian still has his two factor-only cornea entries and the eye_screen video card.

Helpers
_inventory/helpers_report.md + helper_pose_metrics.json.

110 ids have helpers; 47 have an expressions table (76 md6defs parse to rules).
110 ids pose-tested (elbow 60°, knee 60°, upper arm 43°); 50 need rules by the metric (>1.25 edges, max ≥3×, or min ≤0.30×): 32 pl, 13 em, 5 np.
Sebastian is flagged by the static test but keeps his parsed rules and is reported separately.
Laura em1000 has 20 helpers and an 8-rule table but stayed under the threshold; the other five exports are flagged.
18 ids have no poseable limb joints (head/arm props, part folders), recorded as such.
All bind-pose renders remain continuous; the flagged distortions are at l_sup_* sleeve/knee helpers.
Assemblies and attachments
76 extra assemblies over 4 base models: np00xx 63, np10xx 7, np03xx 5, em0600 1.
Rule: slot 0 = 00xx/50xx head, 1 = 01xx/51xx upper, 2 = 02xx/52xx lower; 3xxx/6xxx extras; _btm/_d damage excluded.
Ambiguous “model kit” records (several alternatives in one slot) create no assembly: np00xx 45, np03xx 2, em0600 54. Foreign parts from another base: np00xx 13, np10xx 2.
25 partial outfits keep the base piece for unnamed slots (intended). No part slot covered a base piece that did not exist.
Spot checks: ch6 np00xx__0053_0150_0250 drops exactly the four base pieces (no doubled shirt/barbs, textured 0053 head); the SWAT assembly np00xx__5001_5100_5200 also replaces all three slots cleanly.
Attachments resolved for 10 ids; cp0376 parents to pelvis (holstered), weapon submeshes use attach_01, with attach_00/r_hand/origin fallbacks. This is a documented heuristic.
Renders
Contact sheets (front, 3/4, side, back + pose):

dump\characters\pl1000\renders\contact_sheet.png
dump\characters\np00xx\renders\contact_sheet.png (default + assembly)
dump\characters\em8400\renders\contact_sheet.png
dump\characters\pl9000\renders\contact_sheet.png
dump\characters\em1000\renders\contact_sheet.png
dump\characters\em1100\renders\contact_sheet.png
Helper evidence for the six: <id>\renders\helper_elbow60.png, helper_knee60.png, helper_upperarm43.png. Keeper attachment views: em8400\renders\views_attachments.png.

Open questions / risks for Part 3
Ambiguous model kits — 45 np00xx + 54 em0600 records list alternatives; exporting cross-products would explode. Need a policy/GUI choice.
Helper rules — 50 ids need rules and 47 have tables; applying them needs rule→merged-skeleton mapping and validation.
Attachment target — item names are shipped, joint names are not; current choice is heuristic.
Cross-base parts — 13 np00xx records use np01xx legs; excluded as foreign.
--all scale — 209 ids × VT textures can be 10–20 GB and hours of decoding; needs a shared VT/material cache and resumable chunks (export_one.py is the unit).
Variants/LODs — default picks _ng; decide whether --all also exports every outfit/variant.
GUI tab — table/manifest already carry display name, assemblies, materials and attachments; needs progress/log streaming and an assembly picker.
Leftovers under dump\ (safe to delete)
path	size	why
characters\_p1_pl1000\	59.6 MB	Part 1 run
characters\_p1_np00xx\	54.2 MB	Part 1 run
characters\_p1_em8400\	105.0 MB	Part 1 run
characters\_inventory\helper_poses\	59.5 MB (110 glb)	untextured rigged files used only by the pose metrics
characters\_inventory\renders\	1.3 MB	Part 1 probe renders
characters\_inventory\scratch_scripts\*.sh	<4 KB	Part 1 shell helpers
characters\out\sebastian_body.glb, out\sebastian_headprop.glb	3.6 MB	README-listed stage-3 duplicates
characters\materials\pl0000_allpkg.json	52 KB	README-listed duplicate
characters\textures\probe\	0.4 MB	README-listed codec probes
characters\_scratch\	14.1 MB	pre-existing, not created here
Kept: _inventory\characters.json, pkgscan.cache.json, pkgsignatures.cache.json, regression_baseline.json, helpers_report.md, helper_pose_metrics.json, checkpoint2.md, the Part 1 JSONs. characters_fixed\ was not touched.
