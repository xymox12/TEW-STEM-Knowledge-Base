# Builder brief (shared by every rebuild prompt)

You are rebuilding one function of The Evil Within export tools from this knowledge base (KB) alone, then producing output that a separate comparer will check against the real tools. Your prompt file names the function, the exact KB sections to read, the inputs, the outputs and the acceptance numbers. This brief gives the rules that apply to every build.

## Read only what you are pointed to

- Read `README.md` (conventions and evidence tags), then **only** the KB sections your prompt lists, in the order given. Open another KB file only when one of those sections links to it for a fact you need, and note it in your log.
- `reference_code\` may be used as code where your prompt says so (the virtual-texture page decoder needs it: `vt_extract.py`, `tew_page_emu.py`, and the retail `EvilWithin.exe`).
- Do **not** read: `history\` (old and superseded wording), the tool code under `Command_console\tew_*`, anything in `Command_console\dump\`, or earlier `<rebuild_test>\` folders. The point is to prove the KB is enough.
- **One exception, for chained prompts.** "Depends on" means that prompt should have passed first. Where your prompt's Depends on or Inputs line names an earlier prompt, you may read its output **files as data** (for example a placements JSON). Never import or copy its code: every run writes its own readers, so each run tests the KB again.
- **One exception, for named input files (2026-12-04).** A prompt may name exact files under `Command_console\dump\` as input data, for example the texture-import prompts' edited images, recorded tiles and masks, which are the user's art and cannot be rebuilt from the KB. Read only the files it names, as data.
- Game data, read only: `<stock install>\` (`base\*.tangoresource`, `virtualtextures\`, `EvilWithin.exe`). Check it is the stock install first: `EvilWithin.exe` 39,395,328 B, sha256 prefix `6310988039db`, and `virtualtextures\common_vmtr.pages` 3,547,940,032 B. Never use `<live install>`, which is the live install and may be modded.

## Build from scratch

- Write new code. Do not reuse code from earlier rebuilds. Python 3.9 or newer; numpy and Pillow; `unicorn` and `pefile` only for the VT page decoder.
- Write only to `<rebuild_test>\<run name>\`, where your prompt gives the run name. Never write to the KB, the game folders or `Command_console`.
- If your shell caps how long a command may run, or stops background jobs between calls, work in chunks and cache intermediate results on disk so each chunk resumes.

## Keep a BUILD_LOG.md in your run folder

One line per decision, each with the KB file and section it came from. Mark:
- `GUESS:` where the KB was silent or ambiguous and you chose something. Say what you chose and why.
- `BLOCKER:` where you could not continue without information the KB does not have.
- `CONFLICT:` where two KB statements disagree. Say which one you followed.

Guesses and conflicts are the most useful output of a rebuild. Do not hide them to make a run look clean.

## Finish

Your run folder holds the outputs your prompt lists, a `counts.json` with every acceptance number the prompt names, and BUILD_LOG.md. Every value in `counts.json` and every PASS in BUILD_LOG.md must be **measured from your own output files**. Never copy an expected value from the KB into `counts.json`; write `null` and say why when you cannot measure it. Check the worked values in your prompt against the files you wrote, not against your in-memory data. A builder that copied expected values on 2026-11-29 reported 30/30 image slots, slot order 0 and bind deviation 0, against measured 23/30, 47,280 and 0.747. Your final message (under 300 words) gives the counts against the acceptance table, every GUESS, BLOCKER and CONFLICT, and anything you could not build.
