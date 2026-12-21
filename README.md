# Mnemo

English | [简体中文](README.zh-CN.md)

Shared memory and handoff for coding agents. One local MCP server lets Claude Code, Codex and Antigravity CLI (agy), and any other MCP-capable agent, use the same memories and pick up each other's work across all your projects.

- **Global layer**: one short file, `~/.mnemo/global.md`, that every agent reads at the start of every session: who you are and how you work.
- **Project memories**: plain markdown files, kept where they already live (Claude Code's memory directory when it's installed) and searchable from any agent.
- **Handoff**: one `state.md` per project (doing / stopped at / next / open questions), injected when the next agent starts.

Mnemo never calls an LLM and needs no config file. It runs on macOS and Linux.

## Quick start

You need [uv](https://docs.astral.sh/uv/) (or pipx) and at least one of Claude Code, Codex or agy.

```sh
uv tool install --python 3.13 mnemo-agents   # any Python 3.11+; uv downloads it if needed
mnemo install --dry-run                      # lists every change; writes nothing
mnemo install
```

Mnemo is not on PyPI yet. Until it is, install from a clone of this repository with `uv tool install --python 3.13 .`. With pipx, use `pipx install` and a Python 3.11 or later.

Then:

1. Fill in `~/.mnemo/global.md`: who you are, how you work, your hard rules. Keep the "Memory and handoff (Mnemo)" section; it tells agents how to use Mnemo.
2. In Codex, run `/hooks` once and trust Mnemo's SessionStart hook. Until you do, Codex still works: its instructions make it call `get_state` first.
3. Start a session in any project. The agent sees where the last one stopped, and saves the handoff with `update_state` before it stops.

## What `install` changes

Only for agents whose command is on `PATH`. Every file is backed up first to `~/.mnemo/backups/`, with a `manifest.json`.

| Agent | Global instructions | SessionStart hook | MCP server |
|---|---|---|---|
| Claude Code | `@~/.mnemo/global.md` line in `~/.claude/CLAUDE.md` | `~/.claude/settings.json` | `claude mcp add --scope user` |
| Codex | Generated copy of `global.md` in `~/.codex/AGENTS.md` | `~/.codex/hooks.json` | `codex mcp add` |
| agy | Generated copy of `global.md` in `~/.gemini/AGENTS.md` | `~/.gemini/config/hooks.json` | `agy mcp add` |

The generated copies sit between `<!-- mnemo:begin -->` and `<!-- mnemo:end -->`; the rest of each file is left alone. They are refreshed whenever Mnemo starts, so edit `global.md`, not the copies. Run `mnemo sync` to refresh them at once.

`mnemo uninstall` removes exactly what install added and keeps your own edits. `~/.mnemo/` stays; delete it yourself if you want. Then `uv tool uninstall mnemo-agents`.

## How agents use it

| MCP tool | What it does |
|---|---|
| `recall` | Search memories by keyword (`scope`: `project`, `global` or `all`); up to 20 ranked candidates |
| `read` | Read one memory in full, by path or by name |
| `remember` | Save or overwrite a memory; `scope=global` sends it to `~/.mnemo/global.inbox.md` for you to merge |
| `get_state` / `update_state` | Read or rewrite the project's handoff |

Any other MCP agent can join: register `mnemo serve --agent <name>` as a stdio server, and include `~/.mnemo/global.md` in its instructions.

## Command line

```sh
mnemo recall deploy release              # search this project's memories
mnemo state                              # show this project's handoff
mnemo state --doing "..." --next "..."   # rewrite it (fields left out are written empty)
mnemo sync                               # refresh the generated global sections
mnemo install / uninstall [--dry-run]
```

`recall` and `state` take `--project`, the current directory by default.

## Configuration

Optional. Every key in `~/.mnemo/config.toml` can be left out:

```toml
roots = ["~/code"]          # where projects live: enables --project <name> and caps project detection
language = "zh"             # text agents read: en or zh; follows the OS locale by default
global_sources = []         # memory folders whose user/feedback entries back scope=global
extra_sources = []          # read-only memory folders added to scope=all
```

## More

- [Design](docs/DESIGN.md): decisions, file formats and the roadmap (lease and session recovery in P2, memory cleanup in P3).
- [Acceptance results](docs/ACCEPTANCE.md), including notes on running agents headless.
- Development: `uv run pytest`.

## License

[MIT](LICENSE)
