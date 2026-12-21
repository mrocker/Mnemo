# Mnemo

English | [简体中文](README.zh-CN.md)

Shared memory and handoff for coding agents. One local MCP server lets Claude Code, Codex and Antigravity CLI (agy), and any other MCP-capable agent, use the same memories and pick up each other's work across all your projects.

- **Global layer**: one short file, `~/.mnemo/global.md`, that every agent reads at the start of every session: who you are and how you work.
- **Project memories**: plain markdown files, kept where they already live (Claude Code's memory directory when it's installed) and searchable from any agent.
- **Handoff**: one `state.md` per project (doing / stopped at / next / open questions), injected when the next agent starts.

Mnemo never calls an LLM and needs no config file.

**Status**: design v0.4; implementation (P1) in progress, not usable yet. See [docs/DESIGN.md](docs/DESIGN.md).
