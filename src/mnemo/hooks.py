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
    index = next((d / INDEX for d in store_dirs(project) if (d / INDEX).is_file()), None)
    if index and not adapter.loads_index:
        head = "\n".join(index.read_text(encoding="utf-8").splitlines()[:INDEX_LINES])
        parts.append(f"{t('index', lang)}\n{head}")
    parts.append(t("hint", lang).format(path=project))
    text = _truncate("\n\n".join(parts), MAX_BYTES)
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
