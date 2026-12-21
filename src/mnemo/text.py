"""Text that agents read, in the user's language (design §4.5, D9)."""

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
