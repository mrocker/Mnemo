# Mnemo

[English](README.md) | 简体中文

给编码 Agent 用的共享记忆与交接。一个本地 MCP 服务，让 Claude Code、Codex、Antigravity CLI（agy），以及其他支持 MCP 的 Agent，在你所有的项目上共用同一套记忆，并能接手彼此的工作。

- **全局层**：一个精简文件 `~/.mnemo/global.md`，每个 Agent 每次开会话都会读到：你是谁、你怎么干活。
- **项目记忆**：普通的 markdown 文件，原地保存（装了 Claude Code 时就是它的记忆目录），任何 Agent 都能检索。
- **交接**：每个项目一页 `state.md`（在做 / 停在哪 / 下一步 / 未决问题），下一个 Agent 启动时自动注入。

Mnemo 不调用任何 LLM，也不需要配置文件。支持 macOS 和 Linux。

## 快速开始

需要 [uv](https://docs.astral.sh/uv/)（或 pipx），以及 Claude Code、Codex、agy 中至少一个。

```sh
uv tool install --python 3.13 mnemo-agents   # 3.11 以上任一版本均可，没有的话 uv 会自动下载
mnemo install --dry-run                      # 列出全部改动，什么都不写
mnemo install
```

Mnemo 还没发布到 PyPI。在那之前，请克隆本仓库，在仓库目录里运行 `uv tool install --python 3.13 .`。用 pipx 的话，运行 `pipx install`，并使用 Python 3.11 或更高版本。

然后：

1. 填写 `~/.mnemo/global.md`：你是谁、怎么干活、有哪些硬性规则。「记忆与交接（Mnemo）」那一段要保留，它告诉 Agent 怎么用 Mnemo。
2. 在 Codex 里运行一次 `/hooks`，信任 Mnemo 的 SessionStart hook。信任之前 Codex 照样能用：它的指令会让它先调用 `get_state`。
3. 在任意项目里开一个会话。Agent 会看到上一个会话停在哪，收工前用 `update_state` 留下交接。

## `install` 会改什么

只处理命令在 `PATH` 上的 Agent。每个文件改之前都先备份到 `~/.mnemo/backups/`，附 `manifest.json`。

| Agent | 全局指令 | SessionStart hook | MCP 服务 |
|---|---|---|---|
| Claude Code | 在 `~/.claude/CLAUDE.md` 里加一行 `@~/.mnemo/global.md` | `~/.claude/settings.json` | `claude mcp add --scope user` |
| Codex | 在 `~/.codex/AGENTS.md` 里放一段 `global.md` 的生成副本 | `~/.codex/hooks.json` | `codex mcp add` |
| agy | 在 `~/.gemini/AGENTS.md` 里放一段 `global.md` 的生成副本 | `~/.gemini/config/hooks.json` | `agy mcp add` |

生成副本夹在 `<!-- mnemo:begin -->` 和 `<!-- mnemo:end -->` 之间，文件的其余部分一概不动。Mnemo 每次启动都会刷新这些副本，所以要改就改 `global.md`，别改副本。想立刻刷新，运行 `mnemo sync`。

`mnemo uninstall` 只删掉 install 加上的东西，你自己改过的内容会保留。`~/.mnemo/` 不会删，需要的话自己删。最后运行 `uv tool uninstall mnemo-agents`。

## Agent 怎么用它

| MCP 工具 | 作用 |
|---|---|
| `recall` | 按关键词检索记忆（`scope`：`project`、`global` 或 `all`），最多返回 20 条排好序的候选 |
| `read` | 按路径或名字读一条记忆的全文 |
| `remember` | 保存或覆盖一条记忆；`scope=global` 时投进 `~/.mnemo/global.inbox.md`，等你合并 |
| `get_state` / `update_state` | 读取或重写项目的交接 |

其他 MCP Agent 也能接入：把 `mnemo serve --agent <名字>` 注册成 stdio 服务，再在它的指令里引用 `~/.mnemo/global.md`。

## 命令行

```sh
mnemo recall deploy release              # 检索本项目的记忆
mnemo state                              # 查看本项目的交接
mnemo state --doing "..." --next "..."   # 重写交接（没给的字段写成空）
mnemo sync                               # 刷新全局层的生成副本
mnemo install / uninstall [--dry-run]
```

`recall` 和 `state` 接受 `--project`，默认当前目录。

## 配置

可选。`~/.mnemo/config.toml` 里每个键都可以不写：

```toml
roots = ["~/code"]          # 项目都放在哪：支持 --project <名字>，也给项目识别设上限
language = "zh"             # Agent 读到的文本用哪种语言：en 或 zh；默认跟随系统 locale
global_sources = []         # 这些记忆目录里的 user/feedback 条目作为 scope=global 的来源
extra_sources = []          # 加进 scope=all 的只读记忆目录
```

## 更多

- [设计](docs/DESIGN.zh-CN.md)：决策、文件格式和路线图（P2 做租约和会话恢复，P3 做记忆整理）。
- [验收结果](docs/ACCEPTANCE.md)（英文），包括无界面运行各 Agent 的注意事项。
- 开发：`uv run pytest`。

## 许可证

[MIT](LICENSE)
