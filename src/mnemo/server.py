"""The MCP server and its five P1 tools (design §6). Only `mnemo serve` imports this module."""

import functools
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
    lang = language(config.load())
    server = MCPServer("mnemo")

    def recall_tool(query: str, project: str, scope: str = "project") -> str:
        cfg = config.load()
        dirs = scope_dirs(scope, resolve(project, cfg), cfg)
        return format_hits(recall(query, dirs, GLOBAL_TYPES if scope == "global" else None), lang)

    def read(path: str = "", name: str = "", project: str = "") -> str:
        return _find(path, name, project, config.load()).read_text(encoding="utf-8")

    def remember(name: str, description: str, type: str, body: str, project: str, scope: str = "project") -> str:
        if scope == "global":
            store.propose_global(name, description, type, body, agent)
            return t("added_to_inbox", lang)
        store_dir = write_dir(resolve(project, config.load()))
        return str(store.write_entry(store_dir, name, description, type, body, agent))

    def get_state(project: str) -> str:
        sync.sync_quietly()
        cfg = config.load()
        return state.get(resolve(project, cfg), cfg)

    def update_state(project: str, doing: str, stopped_at: str, next: str, open_questions: str) -> str:
        cfg = config.load()
        fields = {"doing": doing, "stopped_at": stopped_at, "next": next, "open_questions": open_questions}
        return state.update(resolve(project, cfg), agent, cfg, **fields)

    tools = {"recall": recall_tool, "read": read, "remember": remember, "get_state": get_state, "update_state": update_state}
    for name, fn in tools.items():
        server.add_tool(_explained(fn), name=name, description=t(f"tool_{name}", lang))
    return server


def _explained(fn: Callable[..., str]) -> Callable[..., str]:
    """The SDK hides the text of any exception but ToolError; Mnemo's ValueErrors tell the agent what to fix."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> str:
        try:
            return fn(*args, **kwargs)
        except ValueError as e:
            raise ToolError(str(e)) from e

    return wrapper


def _find(path: str, name: str, project: str, cfg: config.Config) -> Path:
    """A memory file by path (only inside a known memory directory) or by name within the project."""
    if path:
        target = Path(path).expanduser().resolve()
        if target.suffix != ".md" or target.parent not in {*all_dirs(cfg), *cfg.global_sources}:
            raise ValueError(f"not a memory file in a directory Mnemo knows: {path}")
        return target
    if not store.NAME.fullmatch(name):
        raise ValueError("pass `path`, or a `name` ([a-z0-9_-]) plus `project`")
    for d in store_dirs(resolve(project, cfg)):
        if (d / f"{name}.md").is_file():
            return d / f"{name}.md"
    raise ValueError(f"no memory named {name!r} in this project")
