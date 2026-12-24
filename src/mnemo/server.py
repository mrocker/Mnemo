"""The MCP server and its five P1 tools (design §6). Only `mnemo serve` imports this module."""

import functools
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import config, state, store, sync
from .project import all_dirs, resolve, scope_dirs, store_dirs, write_dir
from .search import GLOBAL_TYPES, format_hits, recall
from .text import language, t


def build(agent: str) -> MCPServer:
    """A server whose writes are attributed to `agent`. Config is re-read on every call."""
    server = MCPServer("mnemo")
    started = time.time_ns()
    seen: dict[Path, int] = {}  # project -> mtime of the handoff this session last read or wrote

    def recall_tool(query: str, project: str, scope: str = "project") -> str:
        cfg = config.load()
        hits = recall(query, scope_dirs(scope, project, cfg), GLOBAL_TYPES if scope == "global" else None)
        return format_hits(hits, language(cfg))

    def read(path: str = "", name: str = "", project: str = "") -> str:
        return _find(path, name, project, config.load()).read_text(encoding="utf-8")

    def remember(name: str, description: str, type: str, body: str, project: str, scope: str = "project") -> str:
        cfg = config.load()
        if scope == "global":
            store.propose_global(name, description, type, body, agent)
            return t("added_to_inbox", language(cfg))
        if scope != "project":
            raise ValueError(f"unknown scope: {scope} (use project or global)")
        where = resolve(project, cfg)
        # An existing entry is overwritten where it is, so a project with both stores (D1) never holds two copies.
        store_dir = next((d for d in store_dirs(where) if (d / f"{name}.md").is_file()), write_dir(where))
        return str(store.write_entry(store_dir, name, description, type, body, agent))

    def get_state(project: str) -> str:
        sync.sync_quietly()
        cfg = config.load()
        where = resolve(project, cfg)
        seen[where] = state.mtime(where)
        return state.get(where, cfg)

    def update_state(project: str, doing: str, stopped_at: str, next: str, open_questions: str) -> str:
        cfg = config.load()
        where = resolve(project, cfg)
        # Before its first read, a session knows the page as it was at the start, from the session-start hook.
        if (changed := state.mtime(where)) > seen.get(where, started):
            seen[where] = changed
            raise ValueError(
                "not saved: the handoff changed after this session last read it. Merge what still holds "
                f"from the current page into yours, then call update_state again.\n\n{state.get(where, cfg)}"
            )
        fields = {"doing": doing, "stopped_at": stopped_at, "next": next, "open_questions": open_questions}
        text = state.update(where, agent, cfg, **fields)
        seen[where] = state.mtime(where)
        return text

    lang = language(config.load())  # tool descriptions are fixed when the agent connects
    tools = {"recall": recall_tool, "read": read, "remember": remember, "get_state": get_state, "update_state": update_state}
    for name, fn in tools.items():
        server.add_tool(_explained(fn), name=name, description=t(f"tool_{name}", lang))
    return server


def _explained(fn: Callable[..., str]) -> Callable[..., str]:
    """The SDK hides the text of any exception but ToolError; Mnemo's own errors tell the agent what to fix."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> str:
        try:
            return fn(*args, **kwargs)
        except (ValueError, store.IndexBusy) as e:
            raise ToolError(str(e)) from e

    return wrapper


def _find(path: str, name: str, project: str, cfg: config.Config) -> Path:
    """A memory file by path (only inside a known memory directory) or by name within the project."""
    if path:
        target = Path(path).expanduser().resolve()
        known = {d.resolve() for d in (*all_dirs(cfg), *cfg.global_sources)}
        if target.suffix != ".md" or target.parent not in known:
            raise ValueError(f"not a memory file in a directory Mnemo knows: {path}")
        if not target.is_file():
            raise ValueError(f"no such memory file: {path}")
        return target
    if not store.NAME.fullmatch(name):
        raise ValueError("pass `path`, or a `name` ([a-z0-9_-]) plus `project`")
    for d in store_dirs(resolve(project, cfg)):
        if (d / f"{name}.md").is_file():
            return d / f"{name}.md"
    raise ValueError(f"no memory named {name!r} in this project")
