# Review prompt: cold read of a rebuild guide

Depends on: none   Run name: `review_00_cold_read_<guide>_<date>`, where `<guide>` is `map` or `char`

Run this before a round of builds, and again after a guide has been edited. It is a planning read: no code is written. It finds the blockers and guesses cheaply, before a builder spends hours on them. The 2026-11-17 cold read found 4 blockers and 33 guesses across both guides (`history/notes/cold_read_test_2026-11-17.md`, resolved in `cold_read_resolution_2026-11-17.md`).

## Reader

Follow the read-only rules in `prompts/_builder_brief.md`: no `history\`, no tool code, no `dump\`. You may not run anything against the game data either; this is a read of the documents only.

Read, in order:
1. `README.md`
2. The guide: `pipelines/map_export_rebuild.md` or `pipelines/character_export_rebuild.md`
3. Every topic-file section that the guide's steps list under "Read with:". Read nothing else.

For each build step, write down, as if you had to implement it tomorrow:
- `BLOCKER:` a fact you would need and cannot find (a field offset, a rule, an input file, a command).
- `GUESS:` a place where you would have to choose, because the text allows two readings or is silent.
- `CONFLICT:` two statements that disagree, with both locations.
- `STALE:` text that is struck through without a replacement, or a step that says "see section N" where section N no longer holds the rule.
- `INPUT:` any input the step needs that the KB says is not included (for example, the character rig files).

Write `<rebuild_test>\<run name>\COLD_READ.md` with one section per step, each item quoting the exact location (file, section, line). End with the counts per kind and the five items most likely to break a build.

## Resolver

A second agent, following `prompts/_comparer_brief.md`, answers each item from the tool code and the pass reports, fills the KB in place, and writes `history/notes/cold_read_resolution_<guide>_<date>.md` recording where each item is now answered.

Before closing an item, the resolver searches the guide and every topic file the guide names for other statements of the same rule (same function, constant, field or path) and corrects or strikes each one in the same pass. Round 2 (2026-11-25b) found 13 regressions, all of them a rule fixed in one place with its twin left unchanged.

## History

| Date | Guides | Result | Notes |
|---|---|---|---|
| 2026-11-17 | both | 4 blockers, 33 guesses; all filled from the code | `history/notes/cold_read_test_2026-11-17.md`, `cold_read_resolution_2026-11-17.md` |
| 2026-11-25 | map (after the fold) | 53 items (4 blockers); 41 valid, fixed from the code; 11 already answered; 1 invalid | `history/notes/cold_read_resolution_map_2026-11-25.md` |
| 2026-11-25 | character (after the fold) | 56 items (6 blockers); 49 valid, fixed from the code (7 have no code answer, now stated); 4 already answered; 3 invalid | `history/notes/cold_read_resolution_char_2026-11-25.md` |
| 2026-11-25b | map (round 2) | 33 items (2 blockers); 26 valid, fixed from the code; 2 known-open; 5 already answered; 0 invalid; 5 were regressions from round 1 | `history/notes/cold_read_resolution_map_2026-11-25b.md` |
| 2026-11-25b | character (round 2) | 41 items (3 blockers); 25 valid, fixed from the code; 4 known-open; 7 already answered; 5 invalid; 8 were regressions from round 1 | `history/notes/cold_read_resolution_char_2026-11-25b.md` |
