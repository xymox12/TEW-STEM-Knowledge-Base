# Stage 8b: emissive materials and map lights (before characters)

Problem: in the fly-through, light bulbs, lamps and screens render as dull surfaces, and nothing in the scene casts the game's light. There are probably two separate gaps:
1. **Emissive materials.** The glTF materials may not carry the decls' self-illumination (an emissive or glow map or a factor), so bulbs don't look lit.
2. **Light entities.** Lights (`idLight` and related, e.g. 272 in chapter 8) are classed as non-render and skipped, so no light sources are exported.

Rules: unchanged from stage 8 (never run `EvilWithin.exe`; no third-party binaries or modding tools; venv only; no deleting user files; neutral author; don't touch `flythrough/serve.bat` or `sebastian*.glb`; delegate bulk work to a cheaper model; STOP at every checkpoint).

## Part 1: survey (no changes yet)
1. Material decls across all 14 packages: list every key or stage that looks like self-illumination (e.g. emissive/glow/light/bloom maps, `emissive` colours or scales, additive blends) with counts and 3–5 example materials each, including obvious bulbs, lamps, neon and screens.
2. For those examples: does the current glb have `emissiveTexture` / `emissiveFactor`? Is the texture in the VMTR atlas or a standalone `.bimage`?
3. Light entities: list the light classes and counts per chapter, and the spawnargs that matter (colour, intensity, radius or falloff, type such as point, spot or projected, shadows, any link to a bulb mesh or material). Give 3 decoded examples.

**Checkpoint 1:** stop.

## Part 2: export
1. Map decl emission to glTF `emissiveTexture` / `emissiveFactor` (plus `KHR_materials_emissive_strength` if values exceed 1). Report per chapter how many materials became emissive.
2. Export lights as `KHR_lights_punctual` (point/spot) in a separate `lights` node group, with the colour, intensity and range converted (document the unit conversion). Make it a cache-keyed option, default on in the glb.
3. Validate all 14 with `--all --skip-uptodate`; only the changed steps should re-run.

## Part 3: fly-through
1. Add a bloom post-pass (three.js's own `UnrealBloomPass` from the three examples, served locally; no new downloads beyond the three.js that is already used) so emissive surfaces glow, plus a toggle.
2. Lights toggle and a cap: three.js forward rendering can't take hundreds of dynamic point lights, so enable only the nearest N lights to the camera (N configurable, default about 16) and say what frame rate you get.
3. Before/after screenshots of one interior with bulbs (chapter 1 or 6) and one with neon or screens.

**Final checkpoint:** commit, update the docs, list leftovers, stop.
