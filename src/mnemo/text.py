"""Text that agents read, in the user's language (design §4.5, D9). CLI output and errors stay English."""

import os

from .config import Config

STRINGS = {
    "en": {
        "doing": "Doing",
        "stopped_at": "Stopped at",
        "next": "Next",
        "open_questions": "Open questions",
        "no_state": "No handoff yet.",
        "no_matches": "No matches.",
        "added_to_inbox": "Added to the global inbox; the user will review and merge it.",
        "title": "## Mnemo handoff · {name} ({path})",
        "inbox": "Global inbox: {n} item(s) waiting to be merged into ~/.mnemo/global.md.",
        "index": "Memory index (first lines of MEMORY.md):",
        "hint": 'Details: mnemo.recall(project="{path}"); before you stop: mnemo.update_state.',
        "cut": '[Handoff cut to fit. Read the whole page with mnemo.get_state(project="{path}").]',
        "tool_recall": (
            "Search this project's memories by keyword. Pass several space-separated keywords, including "
            "synonyms in each language the memories use. project: the current project path. scope: project "
            "(default), global (the user's own preferences), or all (every project). Returns up to 20 "
            "candidates with name, description and path; read the relevant ones with `read`."
        ),
        "tool_read": "Read one memory in full: by `path` from recall, or by `name` plus `project`.",
        "tool_remember": (
            "Save something worth remembering across sessions and agents. name becomes the file name "
            "([a-z0-9_-]); the same name overwrites, so reuse the name recall returned to update an entry. "
            "type: user, feedback, project or reference. description: one line, used for search. Record "
            "the current state only. scope=global sends it to the user's inbox for review instead."
        ),
        "tool_get_state": (
            "Get the project's handoff state: what is being done, where the last session stopped, what is "
            "next, open questions. Call it first if the session started without a Mnemo handoff section."
        ),
        "tool_update_state": (
            "Rewrite the project's handoff state before you stop. All four sections are required (empty "
            "strings are fine); the whole page is replaced, so leave out anything outdated."
        ),
        "generated": "<!-- Copied by Mnemo from ~/.mnemo/global.md: edit that file, not this section. -->",
        "global_md": """\
Global memory, shared by all your coding agents through Mnemo. When a project memory disagrees with this file, \
this file wins: projects may still hold stale copies of global preferences.

## Who I am

## How I work

## Hard rules

## Design principles

## Memory and handoff (Mnemo)
- Starting: if you don't see a "Mnemo handoff" section at the start, call mnemo.get_state(project=<current project path>) first.
- If the start says the global inbox has items to merge, mention it to the user in your first reply.
- Need background: call mnemo.recall, pick the relevant hits by description, then mnemo.read them.
  Pass several space-separated keywords, including synonyms in each language your memories use.
  Search the current project only, unless you explicitly decide to search across projects.
- Worth remembering long-term: mnemo.remember. The same name overwrites; record the current state only.
  The name is the file name; to update an entry, reuse the name recall returned.
  Agents whose native memory writes the same files (Claude Code) can keep using it.
- Changing a global preference: remember(scope=global). It goes to the inbox until the user merges it.
- Before you stop: call mnemo.update_state and rewrite all four sections
  (doing / stopped at / next / open questions); drop anything outdated.
- Taking over: the other agent's last reply is a lead, not a conclusion; stay read-only while it is still running;
  memories may be stale, so verify before relying on them; never repeat secrets.
""",
    },
    "zh": {
        "doing": "在做",
        "stopped_at": "停在哪",
        "next": "下一步",
        "open_questions": "未决问题",
        "no_state": "还没有交接记录。",
        "no_matches": "没有匹配的记忆。",
        "added_to_inbox": "已进全局收件箱，等用户审阅合并。",
        "title": "## Mnemo 交接 · {name}（{path}）",
        "inbox": "全局收件箱有 {n} 条待合并到 ~/.mnemo/global.md。",
        "index": "记忆索引（MEMORY.md 前几行）：",
        "hint": '细节用 mnemo.recall(project="{path}")；收工前调用 mnemo.update_state。',
        "cut": '[交接太长，这里截断了。完整内容用 mnemo.get_state(project="{path}") 读取。]',
        "tool_recall": (
            "按关键词检索本项目的记忆。query 用空格分开的几个关键词，记忆里用到的每种语言都给上同义词。"
            "project：当前项目路径。scope：project（默认）、global（用户自己的偏好）或 all（所有项目）。"
            "最多返回 20 条候选，含 name、描述和路径；相关的再用 `read` 读全文。"
        ),
        "tool_read": "读一条记忆的全文：用 recall 返回的 `path`，或者 `name` 加 `project`。",
        "tool_remember": (
            "记下值得跨会话、跨 Agent 保留的内容。name 就是文件名（[a-z0-9_-]），同名覆盖；要更新旧条目，"
            "用 recall 返回的 name。type：user、feedback、project 或 reference。description：一行，用于检索。"
            "只记当前状态。scope=global 时改为投进用户的收件箱，等用户审阅。"
        ),
        "tool_get_state": (
            "读取项目的交接状态：在做什么、上次停在哪、下一步、未决问题。开场没看到「Mnemo 交接」段时，先调用它。"
        ),
        "tool_update_state": "收工前重写项目的交接状态。四段都必填（可以传空字符串）；整页替换，过时的内容不要再写。",
        "generated": "<!-- 由 Mnemo 从 ~/.mnemo/global.md 复制而来：请改那个文件，不要改这一段。 -->",
        "global_md": """\
全局记忆，通过 Mnemo 由你所有的编码 Agent 共享。和项目记忆冲突时，以本文件为准：各项目里可能还留着全局偏好的旧副本。

## 我是谁

## 我怎么干活

## 硬性规则

## 设计原则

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
""",
    },
}


def language(cfg: Config) -> str:
    """`language` from config.toml, else the first set of LC_ALL, LC_MESSAGES, LANG; English by default."""
    if cfg.language in STRINGS:
        return cfg.language
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(var):
            return "zh" if value.lower().startswith("zh") else "en"
    return "en"


def t(key: str, lang: str) -> str:
    return STRINGS[lang][key]
