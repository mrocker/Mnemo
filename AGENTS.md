# Mnemo

Mnemo is an open-source local MCP server that lets coding agents share one set of memories and handoff state across projects. Claude Code, Codex and agy are built in. Design: `docs/DESIGN.md`.

## Status

**P1 done** (design v0.4; version 0.1.0). The GitHub repo is public; the PyPI package `mnemo-agents` is not published yet. Acceptance results are in `docs/ACCEPTANCE.md`. Publishing to PyPI and the next phase (P2, §13 of `docs/DESIGN.md`) wait for the maintainer. Commits use the repo's git identity (a GitHub no-reply address); keep it. Run tests with `uv run pytest`. The repo's `.mcp.json` registers the development server with Claude Code for this repo only. On a dev machine, install the command with `uv tool install --editable .` and run `mnemo install` from a normal shell, not `uv run`, so agents point at the installed `mnemo` rather than `.venv`. Show the maintainer the `install --dry-run` change list before changing what `install` writes.

## Rules

- **Language**: communicate, and write docs, code, comments and commit messages, in English. Text that Mnemo produces for agents at runtime follows the OS locale (design §4.5).
- **Translations**: `README.md` and `docs/DESIGN.md` have Simplified Chinese versions (`*.zh-CN.md`). English is the source of truth; any change to an English doc updates its translation in the same commit.
- **No personal data in the repo**: no real names, local paths, project names or memory content in code, docs, tests or commit messages. Examples use made-up ones (`alice`, `~/code/shop`). Memories, state and leases live in `~/.mnemo/` and the agents' own directories.
- **Generic by default**: nothing may depend on one user's machine or set of agents. Per-agent differences go in the adapter table (`agents.py`). Every config key is optional; Mnemo works with no config file.
- **Write only this repo**: never write to other repositories.
- **Write scope**: at runtime Mnemo writes only to `~/.mnemo/`, project memory stores (never those of `$HOME` or a root), and its generated sections in agents' global instruction files. `install` / `uninstall` write only the files listed in design §8. Agents' transcripts and internal databases are read-only.
- **Reversible external changes**: any code that changes an agent's config backs the file up first, and `uninstall` removes exactly what was added.
- **KISS**: the simplest design and code that work.
  - Before designing a mechanism, ask: "If we don't build this, will the problem go away on its own?"
  - Prefer existing signals such as mtime over new metadata tables.
  - Every piece of code maps to a feature in `docs/DESIGN.md`. Ask the maintainer before adding a mechanism the design doesn't have (cache, index, abstraction layer, new config key).
  - No abstractions with a single implementation, and no plugin system. No defensive code for cases that haven't happened; atomic writes and backups required by the design still apply.
  - If the code doubles without new features, it is most likely over-designed.
- **No LLM calls**: Mnemo never calls a model. Deciding what is relevant is the calling agent's job.
- **Current state only**: memories and state.md are overwritten in place; no history is appended.
- **Fake data in tests**: tests use only `tests/fixtures/`, with `HOME` pointed at a temp directory, and never touch real memories.
