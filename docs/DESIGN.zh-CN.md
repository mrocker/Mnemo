# Mnemo 设计 v0.4

[English](DESIGN.md) | 简体中文

> 2026-12-21 · 状态：**P1 已完成**：版本 0.1.0，包名 `mnemo-agents`，尚未发布到 PyPI。验收结果见 [ACCEPTANCE.md](ACCEPTANCE.md)（英文）。实施顺序见第 10 节。
> 本文译自英文版，两者不一致时以英文版为准。

## 0. 一句话

Mnemo 让编码 Agent 在你所有的项目上共用一套记忆和交接状态。Claude Code、Codex、Antigravity CLI（agy）开箱即用，其他支持 MCP 的 Agent 也能接入。

记忆仍然是普通的 markdown 文件，原地不动。Mnemo 只提供"找、读、写、交接"的统一入口：一个本地 MCP 服务，加一个同名命令行。

## 1. 目标与验收

### 要解决的问题

1. **换个 Agent 就失忆。** 每个 Agent 各记各的，或者根本不记。Claude Code 对一个项目了解到的东西，Codex 看不到。
2. **全局偏好在各项目里复制，越改越不一致。** 同一份"我怎么干活"的说明，散落在好几个项目里，版本各不相同。
3. **交接只能事后翻记录。** 想接手另一个 Agent 的工作，只能去翻它的会话记录，而且是它私有的格式。

### 北极星

任何一个 Agent 进入任何一个项目，第一句回复时就知道三件事，不用用户再交代：

- 用户是谁、怎么干活；
- 这个项目的约定和要点；
- 上次做到哪、下一步做什么。

### 验收线

| # | 验收项 | 怎么验 |
|---|---|---|
| V1 一致 | 同一项目里分别启动 Claude Code、Codex、agy，开场拿到的全局层和项目状态相同 | 三家各开一次会话，对比开场注入的内容 |
| V2 接手 | A 做到一半退出，B 进来后第一句就能说出"上次停在哪、下一步是什么" | 在一个笔记类项目和一个代码项目里各跑一次，用户不补充背景 |
| V3 不漂移 | 全局偏好改一次，每个 Agent 下次会话都生效 | 改 `global.md` 中的一行，各家各问一次 |
| V4 够轻 | 约 1,400 个记忆文件时，缓存热的一次检索少于 200ms；开场注入少于 4KB | 统计耗时和注入长度 |
| V5 可移植 | 没有配置文件也能用；机器上只装了部分内置 Agent 也能用；`install` 不碰没装的 Agent | 在全新的 macOS 和 Linux 机器（或容器）上，各装不同的 Agent 组合来验 |

## 2. 已定决策

| # | 决策 | 结论 | 没选的方案及原因 |
|---|---|---|---|
| D1 | 记忆放哪 | **原地不动。** 项目的记忆库就是一个放 Claude Code 格式 markdown 文件的目录。装了 Claude Code 时，就用该项目的 Claude 记忆目录，这样 Claude 原生的自动记忆和 Mnemo 共用同一批文件；没装时用 `~/.mnemo/projects/<slug>/memory/` | 集中库再迁移：Claude 原生记忆还会继续写自己的目录，变成两个事实源 |
| D2 | 交接状态放哪 | **集中放**在 `~/.mnemo/projects/<slug>/state.md`，一个项目一页，有变化就原地覆盖 | 放进项目仓库：每个仓库都要写，还会污染 `git status`。放进 Claude 记忆目录：Claude 整理记忆时可能把它改掉 |
| D3 | 全局层的形态 | **一份精简正本** `~/.mnemo/global.md`（8KB 以内），各家的全局指令都引用它。Agent 想改全局层只能先投进收件箱，由用户合并 | 直接用全部 user/feedback 记忆：会超出 agy 单文件 24KB 的上限和规则总量预算 |
| D4 | 检索方式 | **查询时用纯 Python 全文扫描**（实测数据见附录 A）。返回候选，读哪条由调用方的模型判断 | ripgrep：多一个依赖，没有实际收益。索引或向量库：当前体量用不上，等总量涨到 10 倍或者召回明显不准时再考虑 |
| D5 | 并发控制 | **轻量租约**，只提示，不拦截（P2）。写文件一律原子替换。写记忆和它在 MEMORY.md 里的索引行，共用一把文件锁，替换索引前再比一次它的 mtime。state.md 整页重写，不用加锁，但如果这一页在本会话上次看到之后又变过，`update_state` 不会覆盖它（见 4.3） | 强制锁：要处理死锁和过期，Agent 崩溃后锁会残留 |
| D6 | 开场读、收工写、项目识别 | **开场读**：有 hook 的用 hook，否则靠全局层里的指令。**收工写**：各家都靠指令。**项目识别**：所有工具都显式传 `project` | 用 Stop hook 强制写回：每次停下都要多跑一轮 |
| D7 | 技术栈 | **Python ≥ 3.11 + 官方 MCP SDK**（v2，`MCPServer`），走 stdio。发布到 PyPI，用 `uv tool install` 或 `pipx` 安装，命令叫 `mnemo` | TypeScript 或 Rust：看不到明显收益 |
| D8 | Agent 支持方式 | **一张适配器表**，每个 Agent 一条数据：全局指令文件、怎么引用全局层、MCP 注册方式、hook 配置和输出格式、原生记忆位置。新增一个 Agent 就是加一条数据 | 插件机制：一张数据表就够了，用不着这套机制 |
| D9 | 运行时语言 | **跟随系统 locale**，范围是 Agent 会读到的文本（见 4.5）。P1 内置英文和中文，其他语言一律回落到英文 | 只用英文：非英文用户的 Agent 会拿到中英混杂的上下文。完整的 i18n 框架：几十条字符串用不上 |
| D10 | 平台 | P1 支持 **macOS 和 Linux** | Windows：文件锁和路径都不一样，以后再做 |

## 3. 内置 Agent 的接入点

2026-12-20 按官方文档核对（附录 B）。

| | Claude Code | Codex | agy |
|---|---|---|---|
| 全局指令 | `~/.claude/CLAUDE.md`，支持 `@` 引入 | `~/.codex/AGENTS.md`，上限 32KiB | `~/.gemini/AGENTS.md`，单文件上限 24KB |
| 项目指令 | `CLAUDE.md` | `AGENTS.md`（从 git 根往下找） | `AGENTS.md` / `GEMINI.md` |
| 原生记忆 | `~/.claude/projects/<slug>/memory/*.md` | 有单独的 memories 功能，Mnemo 不读 | 无 |
| 会话记录 | `~/.claude/projects/<slug>/*.jsonl` | `~/.codex/sessions/YYYY/…/*.jsonl` 加 `session_index.jsonl` | `~/.gemini/antigravity-cli/conversations/<id>.db`（SQLite） |
| MCP 注册 | `claude mcp add --scope user` | `codex mcp add` | `agy mcp add` |
| Hooks | `~/.claude/settings.json`：SessionStart 的 stdout 会进上下文 | `~/.codex/hooks.json`：SessionStart 的 stdout 作为 developer context；要先用 `/hooks` 信任一次 | `~/.gemini/config/hooks.json`：SessionStart 用 `injectSteps` 注入 |

结论：

- 三家都支持 MCP，所以 MCP 是唯一能用一份实现接入所有 Agent 的通道。
- 三家都能用 hook 在开场注入上下文。收工写回和会话中途检索，各家都只能靠指令。
- 其他 Agent 只走 MCP：注册 `mnemo serve --agent <名字>`，并在自己的指令里引用 `~/.mnemo/global.md`。没有 hook 的，靠全局层里的指令先调用 `get_state`。

## 4. 架构

```
   Claude Code        Codex            agy          其他 MCP Agent
       │                │               │                  │
       ├─ SessionStart hook：mnemo session-start（内置适配器）
       └─ MCP：recall / read / remember / get_state / update_state（所有 Agent）
                                │
       ┌──── mnemo serve --agent <名字>（stdio，每个 Agent 各起一个进程）────┐
       │  项目识别 │ 记忆库 │ 检索 │ 交接 │ 适配器 │ 文本                          │
       └───────┬───────────────────────┬──────────────────────────┬────────┘
               ▼                       ▼                          ▼
     ~/.mnemo/global.md      项目记忆库（原地）                 ~/.mnemo/projects/<slug>/
        全局层                Claude 的记忆目录，或               state.md  任务层
                              ~/.mnemo/projects/<slug>/memory/
```

| 层 | 内容 | 规模 | 机制 |
|---|---|---|---|
| 全局 | 用户是谁、怎么干活、硬性规则、Mnemo 使用约定 | 8KB 以内，每次会话都要 | 一份正本，各家的全局指令引用它。这一层不需要服务 |
| 项目 | 各项目的决定、约定、踩过的坑 | 几百到几千条，不能全部加载 | `recall` / `read` / `remember`，用到时再检索 |
| 任务 | 做到哪了、谁在做 | 每个项目一页 | `get_state` / `update_state`，开场由 hook 注入 |

### 4.1 全局层

- **正本和引用方式。** 正本是 `~/.mnemo/global.md`，属于个人数据，不进仓库。内置 Agent 这样引用它：
  - Claude Code：在 `~/.claude/CLAUDE.md` 里加一行 `@~/.mnemo/global.md`。
  - Codex 和 agy：在各自的全局指令文件里维护一段生成区，用 `<!-- mnemo:begin -->` 和 `<!-- mnemo:end -->` 包起来，内容是正本的副本。其中说明“这是副本”的那一行固定用英文：不同 locale 的 Agent 共用这些文件，如果跟着翻译，每换一个 Agent 启动就会重写一次。标记以外的内容一概不动。不用软链接：用户的这些文件里往往已经有内容，而且 Windows 上建软链接要额外权限。
  - 其他 Agent 自己引用或读取 `~/.mnemo/global.md`。
- **同步。** mnemo 每次启动（`serve`、`session-start`）和每次 `get_state` 时，把各个生成区和正本比一下，不一致就重写生成区。比内容而不比 mtime，因为文件的其他部分也可能被改。改动在各 Agent 的下次会话生效。`mnemo sync` 用来手动触发。
- **模板。** `global.md` 不存在时，`install` 按用户的 locale 从模板创建它：几段留空的小节（我是谁、我怎么干活、硬性规则、设计原则），后面跟着下面的使用约定。第一行写明"和项目记忆冲突时，以本文件为准"，因为各项目里可能还留着全局偏好的旧副本。
- **使用约定。** 这一段就是 D6 里说的"指令"。中文版草稿：

  ```markdown
  ## 记忆与交接（Mnemo）
  - 开工：开场如果没看到「Mnemo 交接」段，先调用 mnemo.get_state(project=当前项目路径)。
  - 开场提示全局收件箱有待合并的内容时，在第一句回复里顺带告诉用户。
  - 需要背景：先 mnemo.recall，按描述挑出相关的，再 mnemo.read。
    query 用空格分开的几个关键词，记忆里用到的每种语言都给上同义词。
    默认只查当前项目；要跨项目，得明确决定。
  - 值得长期记住的：用 mnemo.remember，同名覆盖，只记当前状态。
    name 就是文件名；要改旧条目，用 recall 返回的 name。
    原生记忆写的就是同一批文件的 Agent（Claude Code），照常用原生记忆即可。
  - 想改全局偏好：用 remember(scope=global)，内容进收件箱，等用户合并。
  - 收工前：调用 mnemo.update_state，四段（在做 / 停在哪 / 下一步 / 未决问题）整页重写，过时的内容删掉。
  - 接手时：对方最后一条回复只当线索，不当结论；对方还在跑时只读；
    记忆可能过期，用之前先核实；不复述密钥。
  ```

- **写入。** `remember(scope=global)` 只追加到 `~/.mnemo/global.inbox.md`。全局层每次都会进入每个 Agent 的上下文，影响面最大，所以这是唯一一道人工关。收件箱不为空时，session-start 会提示一行，免得被忘掉（见第 7 节）。

### 4.2 项目层

- **项目识别。** `project` 可以是路径，也可以是某个 `roots` 下的目录名。Mnemo 按下面的顺序把它归一成一个目录：
  1. 如果是目录名，就在各个 root 的直接子目录里找，大小写不敏感。找不到就报错，并列出相近的候选。没配 `roots` 时只能传路径。
  2. `$HOME`、每个 root 以及它们的上级目录，都不算项目，直接报错。系统临时目录（`$TMPDIR`、`/tmp`、`/var/tmp`）里、`$HOME` 之外的文件夹也不算：脚本化的 Agent 运行和草稿目录都在那里，给用完即弃的文件夹留交接只会添乱。
  3. 往上找的上限，取离路径最近的那个：git 根，或者 root 的直接子目录（路径在某个 root 下时）。位于 `$HOME` 或更上层的 git 根不算。两者都没有，上限就是路径本身。
  4. 从路径往上找到上限为止，第一个已经有记忆库的目录就是项目。这样 `mono/app` 这种有自己记忆的子项目也能认对，又不会越过项目边界。都没有，上限本身就是项目。
  5. slug 规则和 Claude Code 一致：绝对路径里的非字母数字字符都换成 `-`。
- **读的来源。**
  - `scope=project`：该项目的记忆库，不含 `_archive/`。如果 D1 的两个位置都存在（Claude Code 是后来才装的），两处都读。新记忆写进 Claude 的那个；已有的记忆在原处覆盖，所以一个项目里同一个名字不会有两份。
  - `scope=global`：配置项 `global_sources` 列出的目录里 `user` 和 `feedback` 类的条目，默认为空。`global.md` 本身已经在上下文里，不重复检索。
  - `scope=all`：所有项目的记忆库（跳过第 2 步里那些不算项目的目录），加上配置项 `extra_sources` 列出的只读目录，比如另一个 Agent 自己的记忆。
- **条目身份。** 一条记忆以文件名（去掉 `.md`）为准，下文的 name 都指它。frontmatter 里的 `name` 不作依据，因为 Claude Code 自己写的文件，frontmatter 的 name 经常和文件名对不上（附录 A）。
- **写的规则。**
  - `remember` 把 `<name>.md` 写进项目的记忆库，name 必须符合 `[a-z0-9_-]+`，且 `memory` 保留给 `MEMORY.md`。格式见 5.2。
  - 同名就覆盖：先写临时文件，再原子替换。
  - 然后更新 MEMORY.md 里对应的索引行。两步共用一把文件锁，两个 Agent 同时存同一个名字时，文件和索引行都以后写的那个为准。文件锁只挡得住其他 Mnemo 进程，挡不住 Claude Code 的原生写入，所以替换前再比一次 MEMORY.md 的 mtime；变了就重新读、重新改。一直在变的话，告诉 Agent 记忆已经存好、索引行没更新，让它再存一次。
  - 项目还没有记忆库时，自动创建。
- **来源标识。** Mnemo 写入时会带上 `agent` 字段。没有这个字段的条目，视为 Claude Code 原生记忆写的。

### 4.3 任务层（交接）

- **`state.md`。** 一个项目一页，格式见 5.3。`update_state` 每次整页重写，四段都必填，可以为空。不做分段合并：合并会把前一个 Agent 已经过时的段落留在新的时间戳下面，看起来像新内容。每次写入都是原子替换，不用加锁。
- **不盲目覆盖。** 两个 Agent 同时做一个项目时，后写的会冲掉对方刚存的内容，试用中真的发生过。所以每个 MCP 服务进程（一个 Agent 会话一个）会记住自己上次读或写这一页时的 mtime，还没读写过就用进程的启动时间。如果这一页比它新，`update_state` 就不保存，返回错误并附上当前内容，由 Agent 合并后再调用一次。这个记录只在内存里。命令行的 `mnemo state` 每次单独运行，没有会话，所以不做这个检查。
- **开场注入。** 由 `mnemo session-start` 生成，见第 7 节。
- **收工写回。** 靠指令，不用 Stop hook 强制。
- **兜底：`recover`（P2）。**
  - 用于来不及写状态的情况，比如额度用完或者崩溃。
  - 只读地翻各 Agent 的会话记录，生成接手简报。每个内置 Agent 一个读取器：Claude Code（jsonl）、Codex（jsonl）、agy（SQLite）。
  - 规则：最后一条回复只当线索，不当结论；对方还在跑时只读；记忆可能过期，用之前先核实；密钥一律打码。

### 4.4 Mnemo 不做判断

Mnemo 不调用任何 LLM。哪条记忆相关、该不该采信，都由调用它的 Agent 判断。Mnemo 只负责宽口径取候选、读写文件、计时计数。

### 4.5 运行时语言

- Agent 会读到的文本跟随系统 locale：开场注入、state.md 的段落标题、MCP 工具描述、`global.md` 模板。错误信息和命令行输出保持英文。
- locale 的查找顺序：`LC_ALL`，然后 `LC_MESSAGES`，然后 `LANG`。以 `zh` 开头的用中文，其他一律用英文。config.toml 里的 `language` 优先于系统设置。
- hook 和 MCP 服务继承 Agent 的环境变量，可能拿不到 locale（比如 Agent 是从图形界面启动的）。这时回落到英文，配上 `language` 就能解决。
- P1 内置 `en` 和 `zh` 两张字符串表。新增一种语言就是加一张表。
- 没有任何地方解析 state.md 的标题，所以切换语言不会出问题，下次 `update_state` 会整页重写。
- 记忆内容是 Agent 写什么就是什么，Mnemo 不做翻译。

## 5. 数据布局与文件格式

### 5.1 `~/.mnemo/`

```
~/.mnemo/
  config.toml           可选，见下
  global.md             全局层正本（8KB 以内）
  global.inbox.md       Agent 提交的全局层候选，等用户合并
  projects/<slug>/
    state.md            交接状态
    memory/             项目记忆（没装 Claude Code 时）
    lease.json          租约（P2）
  locks/                每个记忆库一个锁文件，写记忆和它的 MEMORY.md 索引行时加锁
  backups/<时间戳>-<命令>/  install / uninstall 时备份的文件，附 manifest.json
```

`config.toml` 的每一项都是可选的，没有这个文件 Mnemo 也能运行：

```toml
roots = ["~/code"]          # 项目都放在哪：用于按目录名找项目，并限定项目识别的范围
language = "zh"             # 覆盖系统 locale：en 或 zh
global_sources = []         # 这些记忆目录里 user/feedback 类的条目，作为 scope=global 的来源
extra_sources = []          # 加进 scope=all 的只读记忆目录
```

### 5.2 记忆条目

和 Claude Code 的格式兼容，在 `metadata` 下多两个字段。写入时 frontmatter 的 `name` 和文件名保持一致：

```markdown
---
name: data_fix_location
description: data_fix 脚本不放 migrations，放 scripts/data_fix/
metadata:
  type: feedback
  agent: codex
  modified: 2026-12-20T22:30:00+08:00
---
<正文：Why / How to apply>
```

读取时：`type` 可能在顶层，也可能在 `metadata` 下，两处都认。没有 frontmatter 的文件照样参与检索，描述和类型留空。

MEMORY.md 的索引行写成 `- [<name>](<name>.md) — <description>`。按链接里的文件名找已有的行，找到就替换，没有就追加到末尾。

### 5.3 `state.md`

段落标题跟随运行时语言（见 4.5）。中文 locale 下是这样：

```markdown
---
project: /home/alice/code/shop
updated: 2026-12-20T22:30:00+08:00
agent: codex
---
## 在做
## 停在哪
## 下一步
## 未决问题
```

## 6. 接口

### MCP 工具

调用方身份在注册时固定：`mnemo serve --agent <名字>`，工具参数里不用再传。名字可以随便取，只有内置适配器的名字会影响 install 和开场注入的输出格式。

| 工具 | 期 | 输入 | 输出 |
|---|---|---|---|
| `recall` | P1 | `query`，空格分开的关键词；`project`（必填，只有 `scope=project` 用到）；`scope`，默认 `project` | 候选列表，最多 20 条，每条含 name、描述、类型、agent、修改时间、路径。打分：每个关键词不分大小写做子串匹配，命中名称（文件名或 frontmatter 的 `name`）记 3 分、描述记 2 分、正文记 1 分，各词分数相加，同分按修改时间倒序 |
| `read` | P1 | `path`，必须在已知来源内；或 `name` 加 `project` | 全文 |
| `remember` | P1 | `name`（文件名，不含 `.md`）、`description`、`type`（`user`、`feedback`、`project` 或 `reference`，和 Claude Code 一致）、`body`；`project`；`scope`，`project`（默认）或 `global` | 写入路径；`scope=global` 时返回"已进收件箱" |
| `get_state` | P1 | `project` | state.md 全文，没有就返回"还没有交接记录" |
| `update_state` | P1 | `project`；`doing`、`stopped_at`、`next`、`open_questions`，都必填，可以为空；整页重写 | 写入后的全文；如果这一页在本会话上次看到之后又变过，就返回错误并附上当前内容，不保存 |
| `claim` / `release` | P2 | `project`、`intent`、`ttl`（默认 2h） | 租约信息 |
| `recover` | P2 | `project`，可选 `agent` | 接手简报的文件路径 |

### 命令行

| 命令 | 用途 |
|---|---|
| `mnemo serve --agent <名字>` | 启动 MCP 服务（stdio） |
| `mnemo session-start --agent <名字>` | 输出开场注入内容，供 hook 调用 |
| `mnemo recall <query> [--scope …]`、`mnemo state [--agent …] [--doing … --stopped-at … --next … --open-questions …]` | 和 MCP 工具对应，供调试，也给没接 MCP 的 Agent 用。两者都接受 `--project`，默认当前目录。`state` 只要给了任一字段就整页重写，没给的字段写成空 |
| `mnemo sync` | 刷新各 Agent 全局指令文件里的生成区。平时会自动刷新（见 4.1），这个命令用来手动触发 |
| `mnemo install [--dry-run]` / `mnemo uninstall [--dry-run]` | 为本机已装的 Agent 写入或撤销配置，见第 8 节 |

## 7. 开场注入（session-start）

- **项目从哪来。** 从 stdin 读 hook 的输入 JSON，取其中的 `cwd`；取不到就用进程的当前目录。然后按 4.2 归一。不属于任何项目时（比如 Agent 是在 `$HOME` 或某个 root 下启动的），什么都不输出，以 0 退出，免得挡住会话启动。
- **内容。** 总长控制在 4KB 以内，按下面的顺序拼。标题、收件箱那一行和提示行一定保留；交接内容放不下时截断（不截半个字），末尾加一行，提示用 `get_state` 读完整内容：
  1. 标题行：`## Mnemo 交接 · <项目名>（<路径>）`。
  2. state.md 全文，包括 frontmatter 里的 `updated` 和 `agent`，接手方据此判断记录是否过时；没有就写"还没有交接记录"。
  3. 租约提示（P2）。
  4. 全局收件箱不为空时，加一行"全局收件箱有 N 条待合并"。
  5. Codex 和 agy 会看到项目的 MEMORY.md 索引预览，合计最多 30 行，只放整行，并给后面的提示留出空间。两个记忆库都有索引时，先放 Claude Code 的索引，还有空间再接着放 Mnemo 的。Claude Code 会自动加载自己的索引，不重复给。
  6. 一句话提示："细节用 mnemo.recall(project=…)；收工前调用 mnemo.update_state。"
- **启动要快。** 每次开会话都会跑 session-start，所以这条路径不导入 MCP SDK，只用标准库。
- **各适配器的输出格式：**

| Agent | 格式 |
|---|---|
| Claude Code | stdout 纯文本 |
| Codex | stdout 纯文本 |
| agy | JSON：`{"injectSteps":[{"systemMessage":{"systemMessage":"<内容>"}}]}`，这是官方文档里唯一的写法（2026-12-21 核对过） |
| 其他 | 没有 hook，靠全局层里的指令先调用 `get_state` |

## 8. 安装与撤销

先用 `mnemo install --dry-run` 列出全部改动，确认后再执行 `mnemo install`。只处理本机上找得到的 Agent：它的命令行在 `PATH` 上（注册 MCP 离不开它）。各家 CLI 都按绝对路径调用；hook 和 MCP 注册里写的，是 `PATH` 上找到的 `mnemo` 的绝对路径。

| 对象 | 改动 | 方式 |
|---|---|---|
| Mnemo | 建 `~/.mnemo/`；`global.md` 不存在时从模板创建 | 直接写文件。Mnemo 本身事先用 `uv tool install` 或 `pipx` 装好 |
| Claude Code | `~/.claude/CLAUDE.md` 加一行 `@~/.mnemo/global.md`；注册 MCP；在 `~/.claude/settings.json` 里合并一条 SessionStart hook | `claude mcp add --scope user mnemo -- mnemo serve --agent claude` |
| Codex | 在 `~/.codex/AGENTS.md` 里加生成区；注册 MCP；在 `~/.codex/hooks.json` 里合并一条 SessionStart hook | `codex mcp add mnemo -- mnemo serve --agent codex`；装完要在 Codex 里用 `/hooks` 信任一次 |
| agy | 在 `~/.gemini/AGENTS.md` 里加生成区；注册 MCP；在 `~/.gemini/config/hooks.json` 里合并一条 SessionStart hook | `agy mcp add mnemo -- mnemo serve --agent agy`。加 `--` 是为了不让 agy 把 `--agent` 当成自己的参数（已核对） |

- **备份。** 每个要改的文件先备份到 `~/.mnemo/backups/<时间戳>-<命令>/`，各家 `mcp add` / `mcp remove` 会改的文件（`~/.claude.json`、`~/.codex/config.toml`、`~/.gemini/config/mcp_config.json`）也一样。`manifest.json` 记录每个文件的路径、做了什么改动、原来是否存在。
- **重复执行。** 每次注册 MCP 都是先 `mcp remove`（没有这一项也没关系）再 `mcp add`，因为 Claude Code 的 `add` 遇到同名会拒绝。再跑一次 `install`，已经配好的文件不会改动，`mnemo` 换了路径也能跟上。
- **撤销。** `uninstall` 只删掉 install 加上的东西：标记包起来的生成区、那行 `@` 引用、命令为 `mnemo session-start` 的 hook 条目，以及 MCP 注册（用各家的 `mcp remove`）。用户在安装之后做的修改会保留。install 新建的文件撤销后留空（JSON 文件留 `{}`），不删除，因为 Mnemo 分不清它和用户自己留空的文件。备份只用于手动恢复，不会被直接拷回去。
- **写入范围。**
  - 运行时只写三处：`~/.mnemo/`；各项目的记忆库（`$HOME` 和 root 的除外）；各 Agent 全局指令文件里的生成区。
  - `install` / `uninstall` 只写上表列出的文件，只针对本机已装的 Agent，并且先备份。
  - 其他一律不写。特别是，Mnemo 从不在项目目录里写东西；各 Agent 的会话记录和内部数据库只读。

## 9. 代码结构与规模

```
mnemo/
  pyproject.toml          依赖只有官方 mcp SDK
  src/mnemo/
    config.py             可选配置（config.toml）、home 路径     约 40 行
    project.py            项目识别、slug                       约 70 行
    store.py              frontmatter 解析、原子写、索引行      约 150 行
    search.py             全文扫描与打分                       约 80 行
    state.py              state.md 读写                        约 50 行
    server.py             5 个 MCP 工具                        约 120 行
    cli.py                命令行入口                           约 100 行
    hooks.py              开场注入内容、各适配器输出格式         约 70 行
    agents.py             适配器表                             约 60 行
    sync.py               全局层生成区同步                      约 50 行
    text.py               locale 判断、中英文字符串表           约 100 行
    install.py            安装、撤销、备份                      约 220 行
  tests/
    fixtures/             假数据，不放真实记忆
```

P1 估算约 1,110 行，只作参考，不设上限。实际明显超出时，按 KISS 检查是不是做了设计里没有的东西。

所有路径都从 `~` 推出来，不另设路径配置。测试时把 `HOME` 指向一个放好 fixtures 的临时目录，就碰不到真实数据。

## 10. P1 实施步骤

| 步 | 内容 | 完成标志 |
|---|---|---|
| 1 | 骨架：pyproject、项目识别、记忆读取和检索 | 在开发机上，`mnemo recall` 能查到真实记忆，耗时达到 V4 |
| 2 | 写入：`remember`、state 读写、原子替换、索引锁加 mtime 复核 | 单元测试把 `HOME` 指向放了 fixtures 的临时目录，全部通过，没碰真实记忆 |
| 3 | MCP 服务、开场注入及各适配器输出格式、适配器表、中英文文本 | 用仓库里的 `.mcp.json`（project scope）在 Claude Code 里注册测试，5 个工具都能调用；不改 `~/.claude.json` |
| 4 | 安装：生成区和同步、`global.md` 模板、`install --dry-run` 清单 → **维护者过目** → `install` | 开发机上各内置 Agent 配置到位，`uninstall` 能删掉 Mnemo 加的全部内容 |
| 5 | 验收 V1–V5 | 验收记录写进 `docs/`，不含个人数据 |
| 6 | 发布：选一个 PyPI 上没被占用的包名（`mnemo` 已被占用）、README 快速上手、许可证 | 在干净的机器上 `uv tool install <包名>` 之后 `mnemo install` 能跑通 |

## 11. 不做什么

- 不合并各 Agent 的会话历史。交接靠 state.md，以及 `recover` 生成的简报。
- 不做向量检索、不做 Web UI、不做跨机器同步（只支持单机）。
- 不替代各 Agent 原生的记忆功能。Claude Code 的自动记忆照常运行，和 Mnemo 读写的是同一批文件。
- 不做任务看板。
- 不做插件机制（D8），不做 i18n 框架（D9）。
- 不调用 LLM（见 4.4）。

## 12. 风险与应对

| 风险 | 应对 |
|---|---|
| Claude Code 改了记忆目录的路径或格式 | 条目身份只认文件名，frontmatter 只依赖 `description` 和 `type`；路径规则集中在 `project.py` 一处 |
| Codex、agy 的会话格式不公开，随时可能变 | 只有 `recover`（P2）会读它们，属于兜底功能，坏了不影响主路 |
| 多个 Agent 或 Claude Code 原生记忆同时写同一个文件 | 原子替换；每个记忆库一把文件锁，罩住记忆和它的 MEMORY.md 索引行，挡住其他 Mnemo 进程，替换前的 mtime 复核挡住 Claude Code 的原生写入；会话没看过的 state.md，`update_state` 不会覆盖（见 4.3） |
| 全局层超出上下文预算 | 正本 8KB 以内，开场注入 4KB 以内 |
| `global.md` 和项目记忆里的旧副本冲突 | 正本里写明"冲突时以本文件为准" |
| 各 Agent 写出来的记忆质量参差不齐 | 每条标明来源 agent；发现过期就当场覆盖；全局层的改动走收件箱 |
| 大项目候选太多 | `recall` 最多返回 20 条，按打分排序 |
| MEMORY.md 太长：按 Claude Code 文档，开场只加载前 200 行，追加在末尾的新条目开场看不到 | P1 靠 `recall` 查到；P3 报告过长的索引 |
| 中文、日文这类不用空格分词的语言，查询不会被拆词 | 指令和工具描述都要求传空格分开的多个关键词 |
| Codex 的 hook 还没被信任 | 退回到靠指令：先调用 `get_state` |
| 冷启动首次检索约 0.4s | 可以接受；真影响使用时再加缓存 |
| hook 和 MCP 服务拿不到 locale 环境变量 | 回落到英文；在 config.toml 里设 `language` |
| Mnemo 会改用户全局指令文件的一部分 | 只改自己标记的那段，改前先备份；uninstall 只删那一段 |

## 13. 分期

| 期 | 内容 | 验收 |
|---|---|---|
| P1 最小闭环 | 全局层和同步；5 个 MCP 工具；内置 Agent 的 SessionStart hook；install / uninstall；中英文文本；发布到 PyPI | V1、V3、V4、V5；V2 在一个项目跑通 |
| P2 接手兜底 | `recover`，每个内置 Agent 一个读取器；租约 | V2 在一个代码项目跑通 |
| P3 记忆整理 | 报告跨项目重复的条目，以及超过 200 行的 MEMORY.md 索引；合并与否由用户或 Agent 决定 | 报告列出所有重复的 name 和所有过长的索引 |

## 附录 A 实测数据

2026-12-20 在作者的机器上实测（macOS，Python 3.13）：

- 纯 Python 全文扫描约 1,400 个记忆文件（360 万字符）：缓存热时 54ms，冷启动 396ms。
- 约 1,000 个 Claude Code 记忆文件里，45% 的 frontmatter `name` 和文件名不一致：有的只差 `_` 和 `-`，有的是随手写的标题。`type` 有的在顶层，有的在 `metadata` 下。所以 4.2 规定以文件名作为条目身份。

## 附录 B 参考

- Claude Code hooks：https://code.claude.com/docs/en/hooks
- Codex hooks、AGENTS.md、skills、MCP：https://learn.chatgpt.com/codex/hooks 、/codex/agent-configuration/agents-md 、/codex/build-skills 、/codex/extend/mcp
- Antigravity hooks、rules、MCP：https://antigravity.google/docs/hooks 、/docs/rules 、/docs/mcp
- Antigravity 第三方调用条款：https://antigravity.google/docs/faq
