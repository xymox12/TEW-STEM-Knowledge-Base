# Comparer brief (shared by every rebuild prompt)

You check one builder's KB-only rebuild against the real tool, then close the gaps in the KB. You are a different agent from the builder. Your prompt file names the builder's run folder, the reference to compare with, and the pass criteria.

## The reference

- You may read and run the existing tools under `<Command_console>\tew_*`. **Never modify them.** To run one, use a fresh output folder under `<rebuild_test>\<run name>\reference\`, and set the game root to the stock install `<stock install>` (for the character exporter, `TEW_GAME_ROOT`; for the map exporter, `--game`).
- Make the reference in the same Python environment you compare in where you can. PNG and float output can differ in bytes between Python and Pillow versions while the content is the same (KB `pipelines/character_export.md` s.9a). So where bytes differ, compare content: the glTF JSON (excluding bufferViews/buffers), the accessor data, and decoded image pixels.
- Do not use `Command_console\dump\` outputs as the reference unless your prompt says so: they may be from older code.

## Compare

- Check every row of the pass criteria in your prompt. Record each as PASS, FAIL (with the first differing value and where) or TOLERATED (with the reason).
- For each FAIL, find out whether the builder's code is wrong against the KB, the KB is wrong or silent, or the tool itself has a bug.
- Read the builder's BUILD_LOG.md. Every GUESS, BLOCKER and CONFLICT is a KB gap even if the output passed.

## Close the gaps in the KB

- Fix the KB where it is wrong or silent, following `README.md`: one home per fact (the build step in the rebuild guide, or the topic file it links to), evidence tags with the source (code file and function, or data you measured), and corrections in place as `~~old~~ → new (date, source)`. Never edit `history\`.
- A tool bug goes in `registries/open_items.csv` as a new row. Do not fix the tool.
- Write `history/notes/rebuild_test_<run name>.md`: what was built, the criteria table with results, the gaps found and where each was filled. Add it to the README index.
- Do not commit the KB; the owner does.

## Finish

Your final message (under 300 words): the criteria table summary, the KB files you changed, the open items you added, and whether a second cold build is needed. It is needed whenever you filled a gap the builder hit, because the fix is untested until a builder uses it.
