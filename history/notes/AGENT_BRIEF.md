# Common brief for KB distillation agents

You are building part of a topic-organised knowledge base (KB) at `$HOME/mnt/games/TEW_Knowledge`
(Windows path <WORK_DIR>/TEW_Knowledge). Read `$KB/README.md` first: it defines the layout and the
conventions (one home per fact, evidence tags [static]/[data]/[in-game]/[assumption], corrections
marked in place, negative results recorded, exe build noted on addresses).

Shell: load with ToolSearch "select:mcp__remote-devices__device_bash", then call
mcp__remote-devices__device_bash. Each call is a fresh bash; use absolute paths:
  KB=$HOME/mnt/games/TEW_Knowledge
  CC=$HOME/mnt/games/Epic/TheEvilWithin_old/Command_console
Sources are READ-ONLY. Never modify, move or delete anything under $CC or the game folders.
Write only the KB files your assignment names. Write files with quoted heredocs (<<'EOF').

Project checkpoint docs (chronological, from the claude.ai project) are being copied to
$KB/history/claude_project/ ; if a file you need is not there yet, use the `Projects` tool
(method project_read, path "claude/<name>.md") if you have it, else wait a minute and retry.

How to write a topic file:
- Organise by topic, not by the order things were discovered. Start with a 3–6 line summary.
- Keep concrete detail: offsets, field tables, counts, addresses, flags, file paths, commit hashes,
  script names. Prefer tables for fields/values. Do not pad or speculate.
- Tag facts with evidence + source, e.g. `[data, bimage_format.md; commit 7b4a397]`.
- When sources disagree, the newer one usually wins; record it as
  `~~old~~ → new (date, source)`. If you cannot tell which is right, keep both and add an open item.
- Record failed attempts and dead ends explicitly ("Tried X → failed because Y").
- For how-to-run commands, link the repo doc (e.g. `tew_texture_import/docs/bimage_assets.md`)
  instead of copying long command lists.
- Every topic file ends with `## Sources` listing the files you used.

Registry rows: do NOT edit $KB/registries/*.csv directly. Write your rows to
$KB/registries/_parts/<your_agent_tag>__<registry>.csv with the exact same header row as
the matching file in $KB/registries/. Use ids prefixed with your tag (e.g. TEX-01).

Final report (your last message, under 300 words): files written with sizes, number of registry
rows per registry, contradictions you found between sources, anything you could not place.
