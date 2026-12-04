# CP5 integration checkpoint

**Outcome:** adopt `rig/hierarchy_stored.json` as the default export hierarchy. It preserves the bind model exactly while reducing helper-driven forearm motion in the tested wrist pose. The default rigged GLB and viewer now use the stored hierarchy and its matching hinge table; the inferred hierarchy remains available as a separately named comparison output.

## Evidence

- [Stored export verification](hierarchy_stored_export_verification.md): 222 named nodes resolve in both GLBs; world transforms match within `1e-6`. Skin sizes stay 149 body + 67 head joints. All 67 changed joints have identical influence counts, maximum weights, and weight sums. The only nonzero attachment in the called-out patterns is unchanged `attach_06`.
- [Pose comparison](stored_pose_comparison.md): both GLBs validate. Standard yaw and pitch metrics match. In the shared-world wrist stress test, moved body vertices fall 2,714 → 1,753; `sup_forearm`-dominant moved vertices fall 313/551 → 68/551; `l_forearm` falls 255/262 → 0/262, with `l_hand` remaining 98/98.
- [CPU rendered comparison](cp5_cpu_render_fallback.md): bind PNGs match pixel-for-pixel (66,181 foreground pixels; maximum RGBA delta 0). Head yaw and pitch also render identically old-to-stored while changing from bind. The wrist view visibly differs in 58,019 foreground pixels. The successful user-run Blender GUI check found 269 of 810,000 pixels changed, with maximum channel delta 23, while the CPU render remained identical (zero changed pixels). All five measured hinge checks matched, including jaw, elbow, and knee. See `docs/rigging_report.md` for the check details.
- `rig_hinges.py` accepts `--glb` and `--out` while preserving its positional argument. Stored hierarchy hinge axes and signs matched the inferred table for all 26 joints with zero movement delta; the viewer now embeds the stored values.

## Adoption and regeneration

From the repository root, with the project's existing virtual environment active, regenerate the stored hierarchy, rigged GLB and matching hinge table using dedicated paths. These commands do not write `rig/hierarchy.json`, the unrigged `out/sebastian.glb`, or `rig/hinges.json`:

```powershell
python scripts/build_stored_hierarchy.py
python scripts/export_character_rigged.py --hierarchy rig/hierarchy_stored.json --out out/sebastian_rigged_stored.glb
python scripts/validate_character_glb.py out/sebastian_rigged_stored.glb --unrigged out/sebastian.glb
python scripts/rig_hinges.py --glb out/sebastian_rigged_stored.glb --out rig/hinges_stored.json
python scripts/build_viewer.py
```

The stored hierarchy builder requires the hierarchy-search candidate manifest and extracted primary mesh payloads documented in `docs/hierarchy_stored.md`. To export the older inferred hierarchy separately, use `python scripts/export_character_rigged.py --hierarchy rig/hierarchy.json --out out/sebastian_rigged_inferred.glb`. `build_viewer.py` stages the tracked `viewer/index.html`, Three.js library, environment map, and stored hinge JSON into the configured work folder. From the repository root, start the server with `python -m http.server 8000 --directory ..\dump\characters`, then open <http://localhost:8000/viewer/> (or run `Command_console\dump\characters\viewer\serve.bat` from the game root). The pose menu includes **jaw open** (18°), **elbow bend** (60°), **knee bend** (60°), **head turn** (40°), and **wrist twist** (90° bilateral), plus arms down and finger curl. To pose one joint directly, choose it in **Joint** and use the X/Y/Z sliders; the wrist preset rotates each hand about its local forearm direction. The skeleton checkbox displays the rig, and `Reset` returns to bind pose.
