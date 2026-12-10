Handoff — Leslie (pl3100) player-body swap, TEW1 chapter 6

Goal

Replace the player body pl0000_ng (Sebastian) with Leslie's mesh pl3100_ng for chapter 6 only (losing_grip_on_ourselves), the same package used for the Joseph test. This is a player-body swap, not an NPC-model swap. The tool rewrites the player body, both player decls, the prop decl, and selected material decls; it never edits NPC records or cutscenes.

Paths / environment

• Canonical tool: <WORK_DIR>/Epic\TheEvilWithin_old\Command_console\tew_body_swap
• Stock install (read-only source): <WORK_DIR>/Epic\TheEvilWithin_old
• Live install (install target): <WORK_DIR>/Epic\TheEvilWithin
• Profile: profiles\pl3100.json
• Builds/renders: out\pl3100\
• Installer state: state\2abad45e9dc2\manifest.json (live root; stock root is 1143c506ef27)
• Python: <WORK_DIR>/TEW_LookKit\tew_texture_import\.venv\Scripts\python.exe (numpy 2.5.5, Pillow 13). System python is absent; py is a WindowsApps stub.
• The tool is untracked in the Command_console git repo (?? tew_body_swap/); all edits are on disk. <WORK_DIR>/TEW_STEM\tew_body_swap is a separate copy — use the canonical path above.
• Knowledge base: <WORK_DIR>/TEW_Knowledge (read STATUS.md, pipelines/body_swap.md, formats/character_rig.md, engine/renderprogs.md, formats/virtual_textures.md).

Current installed state

• Live chapter 6 patched package: 95F58BDF4C23D373
• Original stock sha: 6911c451f8b1b81a…
• Backup: state\2abad45e9dc2\backups\losing_grip_on_ourselves.tangoresource (exists)
• status --profile pl3100 --game-root <WORK_DIR>/Epic\TheEvilWithin → installed
• Not yet tested in game. The previous install (05A6AB…) still had black lash/eye cards; this build changes the lash material + V flip and the eye material (details below).

Profile decisions (profiles\pl3100.json)

• Source: an_emergency_call, generated/nextgen/characters/pl/pl3100/model/pl3100_ng.bmd6model, source decl generated/decls/md6def/pl/pl3100.md6.decl.
• Target: losing_grip_on_ourselves, body pl0000_ng, player decl pl0000.md6.decl, prop pl0010_ng / pl0010.md6.decl.
• chapters: ["losing_grip_on_ourselves"].
• Submeshes: keep all 7; draws: flat; face sw_Mesh4; renames:
  • sw_Mesh4 → m_face
  • polySurface1 → m_eyelash_u_r
  • polySurface460 → m_hair
  • eye1 → m_eye
  • m_eyeoc → m_eye_occ
• submeshes.flip_v: ["polySurface1"] — flips the lash submesh's V coordinates (source V 0.021–0.644 → 1−V 0.356–0.979).
• Joints: map 6 entries (4 _sup_ helpers, 2 cheeks) + 29 overrides (semantic face map: eyes/eyelids/brows/nose/mouth/temples/tongue; cheeks by counterpart). 0 unmapped weighted slots, 0 review items.
• Scale pinned 1.048477 (body-bone fit; residual median 2.34, p90 3.60, max 3.90; fingers 82–87 %).
• Verdict is poor; build requires --accept-poor. The KB row says “risky” — the tool’s stock thresholds say poor; the KB label is stale.
• Decl: 8 kits, newlines: preserve, cloth stripped.
• Materials:
  • repoint (equal-length): pl3110_eye_occlusion_c_ng → pl0000_eye_occlusion_c_ng (Leslie’s near-white mask made the basicfilterocclusion card solid black; the stock gray mask is subtle).
  • override (length-changing, builder feature):
    • characters/pl/pl3100/model/texture/pl3110_eye_c_ng → characters/pl/pl0000/model/texture/pl00_eye_c_ng (Leslie’s eye is a chapter-atlas VT; the player body’s VT atlas is common → black. Stock common eye.)
    • characters/pl/pl3110/model/texture/pl3110_eyelash_c_ng → characters/pl/pl0010/model/texture/pl0010_eyelash_c_ng (the player lash pass recognizes the stock pl0010 lash material; the pl3110 material drew as an opaque black card. V flip corrects the stock texture’s vertical orientation.)
  • patch (material-decl text): hair only — pl3010_hair_c_ng.decl stageprogram lppalbedoalphaforwardanisotropic_leslie → lppalbedoalphaforwardanisotropic (the _leslie variant is CUTSCENE_LIGHTING/SKIP_CHARACTER_SPEC and rendered red/black in the player path). The lash decl patch was removed when the lash switched to the stock material.
• Prop: stock mesh, clean decl, far variant (trans [0,0,-10000]) so the stock head prop doesn’t interpenetrate Leslie’s head.

Tool code changes (do not undo)

• bswap\builder.py
  • _set_material(rec, new) — rewrites a submesh record’s material path with a different length.
  • materials.override list {from,to} applied to the submesh record and the flat draw path.
  • submeshes.flip_v list of source submesh names; flips the vertex V (offset 16 in the 32-byte vertex).
• bswap\installer.py
  • apply_decl_set(text, updates, drops) — set/replace/add top-level decl keys, drop lines; used by materials.patch.
  • plan() applies materials.patch entries as in-place package payload patches.
  • cmd_status no longer crashes without --profile (uses --package, profile chapters, else manifest packages).
  • install --force now preserves the recorded original_sha256 and verifies the backup (previously it overwrote the baseline with the patched sha, breaking uninstall).
• bswap\render.py — accepts renamed submesh names when parsing the built mesh (face/close-up no longer skipped).
• bswap\profile.py — materials defaults include repoint, patch, override. (The flip_v default was not added; the builder uses .get, and the profile supplies it.)

Workflow / commands

Run from the tool folder. Use the stock root for scan/build/decl, the live root for install/status.

$PY = "<WORK_DIR>/TEW_LookKit\tew_texture_import\.venv\Scripts\python.exe"
$TOOL = "<WORK_DIR>/Epic\TheEvilWithin_old\Command_console\tew_body_swap\bodyswap.py"
$STOCK = "<WORK_DIR>/Epic\TheEvilWithin_old"
$LIVE = "<WORK_DIR>/Epic\TheEvilWithin"

& $PY $TOOL scan  --profile pl3100 --game-root $STOCK
& $PY $TOOL map   --profile pl3100 --game-root $STOCK --write
& $PY $TOOL build --profile pl3100 --game-root $STOCK --accept-poor
& $PY $TOOL check --profile pl3100 --game-root $STOCK
& $PY $TOOL decl  --profile pl3100 --game-root $STOCK
& $PY $TOOL render --profile pl3100
& $PY $TOOL dry-run --profile pl3100 --game-root $LIVE --built --variant far
& $PY $TOOL install --profile pl3100 --game-root $LIVE --package losing_grip_on_ourselves --built --variant far

• Add --force only when the package is already installed and the new payloads fit the current slots.
• If a payload grows beyond the current slot, run uninstall → install (the stock slot is much larger):

& $PY $TOOL uninstall --profile pl3100 --game-root $LIVE --package losing_grip_on_ourselves
& $PY $TOOL install   --profile pl3100 --game-root $LIVE --package losing_grip_on_ourselves --built --variant far

• The game must be closed for install/uninstall (the .tangoresource is locked). Quitting to the main menu may release it; try, but the reliable path is a full close. status/dry-run are read-only.
• One character per install; uninstall restores the stock package and verifies 6911c451….

Verification

• check PASS: 0 inverted, weight/bbox error 0, skeleton identical, 294 decode-ambiguity verts (max 0.688), rigid median 6.94 / p90 8.83.
• Built mesh: out\pl3100\pl3100.bmd6model, 792,054 B, sha 0C8F480A0132648F (nowarp A4C10363…).
• Player decls: normal 1,245,160 B, far 1,245,165 B; prop clean 557 B.
• Stock-slot dry run: mesh 550,689 comp of 1,195,374; player decl 69,117 of 112,297; hair decl 676 of 737; lash decl 207 (unused); patched 95F58BDF.
• Renders: out\pl3100\renders\*.png (flat colours, bind/pose/close-up).

Known issues / next steps

1. Latest install untested. Launch chapter 6 and check hair (should be shaded brown), lashes (should be cut-out, right-side up), eyes (should show the stock common eye/iris).
2. If lashes are still a solid black card, the player lash pass still isn’t alpha-testing; fallback is to drop the lash submesh (keep remove polySurface1, add to drop) or investigate the lash pass. The stock material + V flip is the combination that previously produced cut-out (but upside-down) lashes.
3. If the eye is still black, the eye override may need the stock common eye texture/rect verified (the eye mesh/UVs are Leslie’s, texture is the stock eye); the eye occlusion is already the stock gray mask. If the black band remains, drop m_eye_occ to remove the occlusion card.
4. Poor verdict / body proportions: the tool applies one uniform scale, no per-bone warp; expect animation artifacts at joints. The rest pose/body look good.
5. Scan coverage bug: scan’s per-chapter coverage only checks the target package for the stand-alone-bimage fallback; it reported all 14 chapters OK, but chapters 3/8/12/14 ship no Leslie materials (10 packages do; ch6 has all). The eye’s chapter-vs-common VT issue is a separate atlas-binding problem.
6. Material decl patch slot: in-place only; patch_payload refuses if the new compressed payload exceeds the current entry’s comp. --force uses the current (already shrunk) slot; growing a payload needs uninstall→install. A tool improvement would use the original slot size from the backup.
7. KB/registry updates not done: record the _leslie hair/lash shader finding, the name-based player passes, the VT atlas eye issue, the coverage bug, and the pl3100 verdict correction (tool says poor, KB says risky) in <WORK_DIR>/TEW_Knowledge per its CLAUDE.md.
8. Do not install to the stock root; do not use TheEvilWithin_old as the live target. Keep the backup; uninstall restores stock.