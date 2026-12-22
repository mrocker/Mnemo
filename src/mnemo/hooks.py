"""session-start: what an agent sees when a session starts (design §7).

This runs at every session start, so it imports the standard library only, never the MCP SDK.
"""

import json
import os
from itertools import chain, islice

from . import agents, state
from .config import Config
from .project import ProjectError, resolve, store_dirs
from .store import INDEX, inbox_count
from .text import language, t

MAX_BYTES = 4096
INDEX_LINES = 30
SEP = "\n\n"


def session_start(agent: str, hook_input: str, cfg: Config) -> str:
    """The injection in the agent's format, or "" when the directory isn't a project."""
    try:
        project = resolve(_cwd(hook_input) or os.getcwd(), cfg)
    except ProjectError:
        return ""
    adapter, lang = agents.get(agent), language(cfg)
    title = t("title", lang).format(name=project.name, path=project)
    notes = [t("inbox", lang).format(n=n)] if (n := inbox_count()) else []
    hint = t("hint", lang).format(path=project)
    # The title, the inbox line and the hint always fit. The handoff gets the room left, then the index.
    room = MAX_BYTES - _size(title, *notes, hint)
    handoff = _fit(state.get(project, cfg).strip(), room - len(SEP), t("cut", lang).format(path=project))
    room -= len(SEP) + len(handoff.encode())
    if not adapter.loads_index:
        head = [t("index", lang)]  # whole lines only, as many as fit
        room -= len(SEP) + len(head[0].encode())
        indexes = (d / INDEX for d in store_dirs(project))
        lines = chain.from_iterable(p.read_text(encoding="utf-8").splitlines() for p in indexes if p.is_file())
        for line in islice(lines, INDEX_LINES):
            room -= len(line.encode()) + 1
            if room < 0:
                break
            head.append(line)
        if len(head) > 1:
            notes.append("\n".join(head))
    text = SEP.join([title, handoff, *notes, hint])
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


def _size(*parts: str) -> int:
    return len(SEP.join(parts).encode())


def _fit(text: str, limit: int, marker: str) -> str:
    """The text whole if it fits in `limit` UTF-8 bytes; else cut, never mid-character, and ended with `marker`."""
    data = text.encode()
    if len(data) <= limit:
        return text
    return data[: max(limit - len(marker.encode()) - 1, 0)].decode(errors="ignore") + "\n" + marker
