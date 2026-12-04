# history/: the record behind the topic files

Everything in `history/` is **source material**, kept so that any fact in the topic files can be traced back to where it was found. It is not the place to look things up: start at [../STATUS.md](../STATUS.md) and the topic files (`formats/`, `engine/`, `pipelines/`, `registries/`), which hold the current, corrected version of every fact.

## Rules

- **Never edited.** Files here are copied verbatim or written once. A later correction goes into the topic file (README convention 3), never back into history. The only additions are new files and, for a rebuild-test note, extra sections appended by a later fix round of the same run (the earlier text stays as it was). One release exception (2026-11-30): five developer email addresses that the retail exe ships as cvar defaults are replaced by `<email redacted>` in `repo_docs_2026-11-17/root/cvars.md`, and the byte-identical duplicate `early_command_console_2026-11-05/cvars.md` was deleted. Also removed for the release: the six `_tmp_*` drafts in `raincoat_2026-11-23_drafts/` (already distilled into the topic files) and nine files in `repo_docs_2026-11-17/root/` that were byte-identical to their `tew_map_export/docs/` copies.
- **Superseded text stays.** Old numbers, wrong guesses and abandoned routes are kept on purpose: they show how a conclusion was reached. Do not take a statement here as current without checking its topic file.
- **Rebuild builders must not read this folder** ([../prompts/_builder_brief.md](../prompts/_builder_brief.md)): a KB-only rebuild has to work from the topic files alone.

## What the files are

| Kind | Where | What it is |
|---|---|---|
| Agent prompts | `claude_project/*_prompt.md` | The briefs given to an agent for one stage of work (export stage, texture-import stage). They say what was asked, not what was found. |
| Checkpoints | `claude_project/*checkpoint*.md`; the dated files at the top level: texture-import sessions (`raincoat_2026-11-23.md`, `head_stage_2026-11-24.md`, `pl0011_face_record_2026-11-24.md`, `full_real_c6_2026-11-24.md`, `shader_swap_tweed_2026-11-28.md`) and static exe sessions (`vt_decl_route_2026-11-21.md`, `offatlas_2026-11-22.md`, `meshkit_trigger_2026-11-22.md`, `renderprog_binding_2026-11-28.md`) | An agent's or a session's report at the end of a stage: what was built, measured and decided, with open questions. Distilled into the topic files afterwards (README convention 7). |
| Findings | `claude_project/save_free_entities_finding.md`, `claude_project/texture_import_b7_success_2026-11-19.md`, `claude_project/fileroom_review_2026-11-16.md`, `notes/deflate_root_cause_2026-11-20.md`, `notes/loose_files_v2_*.md` | One result worked out in detail (a root cause, a route proven or ruled out). |
| Rebuild tests | `notes/rebuild_test_*.md` | One note per builder/comparer run of a [../prompts/](../prompts/README.md) rebuild prompt: criteria, PASS/FAIL, what the comparer fixed in the KB. Fix rounds are appended as sections. The verdicts are summarised in each prompt's History table and in STATUS.md. |
| Cold reads | `notes/cold_read_*.md` | Planning-only reads of the rebuild guides by a fresh agent (`prompts/review_00_cold_read.md`) and how each item was resolved from the code. |
| Folds and audits | `notes/rebuild_guide_fold_2026-11-25.md`, `notes/verification_report.md`, `notes/rebuild_gaps_*.md`, `notes/repo_docs_*.md`, `notes/root_scripts_inventory.md` | Logs of reorganising the KB: what moved where, what was checked, what was missing. |
| Release work | `release_build_test_2026-11-24.md`, `release_fixes_2026-11-24.md`, `chr_o45_fallback_2026-12-04.md` | The release build test of the exporters and the three fixes it led to (merged 2026-11-30); the CHR-O45 fix for rigged `pl0000` without `hierarchy_stored.json` (2026-12-04). |
| Status snapshots | `status_2026-11-30.md` | STATUS.md as it stood before the 2026-11-30 trim to one page; per-test results and the texture-import history that the short STATUS now links to. |
| Repo doc snapshots | `repo_docs_2026-11-17/`, `repo_docs_2026-11-19/` | Copies of the docs that lived in the code repos before they were moved into the KB (the repos now keep only how-to-run docs). |
| Early console work | `early_command_console_2026-11-05/` | The first console and layer-logging notes and script, from the early copy of `Command_console` under the live install (CON-17). |
| Agent tooling | `notes/AGENT_BRIEF.md`, `notes/scripts/` | The common brief and helper scripts used by the agents that distilled the KB. |

`claude_project/` is a verbatim copy of documents from the owner's claude.ai project "Character and Map" (private; see [../paths.md](../paths.md), "About the paths in this KB"); its [INDEX.md](claude_project/INDEX.md) lists every file with its date and purpose.

## Finding the note behind a fact

Topic-file facts cite their source in brackets, for example `[data, history/release_build_test_2026-11-24.md s.2]` or `(2026-11-29 comparer, char_02)`. The dated comparer and fold notes are listed with one-line summaries in the history section of [../README.md](../README.md).
