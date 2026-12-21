# Mnemo

[English](README.md) | 简体中文

给编码 Agent 用的共享记忆与交接。一个本地 MCP 服务，让 Claude Code、Codex、Antigravity CLI（agy），以及其他支持 MCP 的 Agent，在你所有的项目上共用同一套记忆，并能接手彼此的工作。

- **全局层**：一个精简文件 `~/.mnemo/global.md`，每个 Agent 每次开会话都会读到：你是谁、你怎么干活。
- **项目记忆**：普通的 markdown 文件，原地保存（装了 Claude Code 时就是它的记忆目录），任何 Agent 都能检索。
- **交接**：每个项目一页 `state.md`（在做 / 停在哪 / 下一步 / 未决问题），下一个 Agent 启动时自动注入。

Mnemo 不调用任何 LLM，也不需要配置文件。

**状态**：设计 v0.4；实现（P1）进行中，还不能使用。设计见 [docs/DESIGN.zh-CN.md](docs/DESIGN.zh-CN.md)。
