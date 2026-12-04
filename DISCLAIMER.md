# Disclaimer

**Read this before using anything in this knowledge base or the tools it describes.**

## Unofficial

This is an independent, unofficial research record. It is not affiliated with, endorsed by or supported by Tango Gameworks, Bethesda Softworks, ZeniMax Media, Microsoft or Epic Games. *The Evil Within* and all related names are trademarks of their owners and are used here only to identify the game the notes describe.

## No game content is included

The KB holds notes, file-format descriptions, measurements, open questions and agent prompts. It contains no game files, extracted assets, textures, models, audio or executables. Everything the tools export comes from **your own legally obtained copy** of the game, and what you may do with that output is governed by the game's licence terms, not by this KB. Do not redistribute game assets.

`reference_code/` holds copies of our own tool code (the virtual-texture page decoder and the character viewer), not game code. Exe addresses, field offsets and byte layouts are descriptions of the retail build, recorded for interoperability research.

## Back up your install first

- **The exporters only read** the game files. Point them at an **unmodified** install (`--game`, `TEW_GAME_ROOT`); exports from a modded install include the mods (MAPF-OI-50).
- **The texture-import tools write** to the game's packages and `virtualtextures\common_vmtr.pages` (about 3.5 GB). They keep a backup and check sha256 before and after, but a full copy of your install is the only reliable way back. Keep one untouched copy before installing anything ([pipelines/texture_import.md](pipelines/texture_import.md), [paths.md](paths.md)).
- Saves, config and the log live in your Windows *Saved Games* folder and are **shared by every install of the game** on the machine, including copies. Back that folder up too before testing ([paths.md](paths.md) s.2).
- A game update or a different store build will invalidate exe addresses and may break the tools. Everything here was measured on one build: Epic `EvilWithin.exe`, 39,395,328 bytes, sha256 prefix `6310988039db` (README convention 5).

## Licence

The KB and the three tool repos are released under the MIT licence ([LICENSE](LICENSE), "The TEW Knowledge authors"). The licence covers our own notes and code only; it grants nothing in the game, its files or anything exported from them.

## No warranty

Everything here is provided as is, without warranty of any kind. The notes are tagged by evidence (`[static]`, `[data]`, `[in-game]`, `[assumption]`, README convention 2): an `[assumption]` is unverified, and even verified facts were checked on one machine and one build. You use the KB, the tools and their output at your own risk; the authors are not liable for any damage to your install, saves, hardware or data.

## Paths and private references

Locations are written as placeholders (`<stock install>`, `<Command_console>`, `<rebuild_test>` and so on, defined in [paths.md](paths.md)); substitute your own folders. Only `history/` keeps the author's original absolute paths, verbatim. Links to claude.ai (the release tracker and the project) and to `Command_console\dump\` and `<rebuild_test>\` folders point at material that is **not part of this release**; copies of the cited project documents are in `history/claude_project/` ([paths.md](paths.md), "About the paths in this KB").
