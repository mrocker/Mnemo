"""session-start: what an agent sees when a session starts (design §7).

This runs at every session start, so it imports the standard library only, never the MCP SDK.
"""

import json
import os

from . import agents, state
from .config import Config
from .project import ProjectError, resolve, store_dirs
from .store import INDEX, inbox_count
from .text import language, t

MAX_BYTES = 4096
INDEX_LINES = 30


def session_start(agent: str, hook_input: str, cfg: Config) -> str:
    """The injection in the agent's format, or "" when the directory isn't a project."""
    try:
        project = resolve(_cwd(hook_input) or os.getcwd(), cfg)
    except ProjectError:
        return ""
    adapter, lang = agents.get(agent), language(cfg)
    parts = [t("title", lang).format(name=project.name, path=project), state.get(project, cfg).strip()]
    if n := inbox_count():
        parts.append(t("inbox", lang).format(n=n))
    hint = t("hint", lang).format(path=project)
    index = next((d / INDEX for d in store_dirs(project) if (d / INDEX).is_file()), None)
    if index and not adapter.loads_index:
        # Whole index lines, only as many as fit, so the hint after them is never cut off.
        room = MAX_BYTES - len("\n\n".join([*parts, t("index", lang), hint]).encode())
        head = []
        for line in index.read_text(encoding="utf-8").splitlines()[:INDEX_LINES]:
            room -= len(line.encode()) + 1
            if room < 0:
                break
            head.append(line)
        if head:
            parts.append("\n".join([t("index", lang), *head]))
    parts.append(hint)
    text = _truncate("\n\n".join(parts), MAX_BYTES)  # still needed when the state alone is too long
    if adapter.output == "inject_steps":
        return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}, ensure_ascii=False)
    return text


def _cwd(hook_input: str) -> str | None:
    """The `cwd` field all three built-in agents send on stdin."""
    try:
        data = json.loads(hook_input)
    except ValueError:
        return None
    return data.get("cwd") if isinstance(data, dict) else None


def _truncate(text: str, limit: int) -> str:
    """Cut from the end to at most `limit` UTF-8 bytes, never mid-character."""
    data = text.encode()
    return text if len(data) <= limit else data[:limit].decode(errors="ignore")
