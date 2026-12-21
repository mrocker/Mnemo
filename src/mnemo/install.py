"""install / uninstall for the built-in agents found on PATH (design §8).

`plan` only reads and lists every change; `apply` backs up each file it touches, then makes the changes.
"""

import difflib
import json
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import agents, config, sync
from .agents import Agent
from .config import home, mnemo_dir
from .store import atomic_write
from .text import language, t

IMPORT = "@~/.mnemo/global.md"
IMPORT_LINE = re.compile(rf"^{re.escape(IMPORT)}$", re.M)


@dataclass(frozen=True)
class Step:
    what: str  # one line in the change list
    path: Path  # the file that changes, backed up first
    text: str | None = None  # its new content, when Mnemo writes the file itself
    argv: tuple[str, ...] = ()  # otherwise the agent's own command that changes it
    check: bool = True  # False for a removal that may find nothing to remove


def plan(command: str) -> tuple[list[Step], list[str]]:
    """The steps for `install` or `uninstall`, and notes for the user. Writes nothing."""
    installing = command == "install"
    exe = shutil.which("mnemo") or ""
    if installing and not exe:
        raise RuntimeError("mnemo is not on PATH; install it first with `uv tool install` or `pipx`")
    lang = language(config.load())
    canonical = sync.canonical()
    steps, notes = [], []
    if installing and not canonical.exists():
        steps.append(Step(f"Mnemo: create the global memory from the {lang} template", canonical, t("global_md", lang)))
    content = canonical.read_text(encoding="utf-8") if canonical.exists() else t("global_md", lang)

    for agent in agents.BUILT_IN.values():
        if not (cli := shutil.which(agent.cli)):
            continue
        path = home() / agent.instructions
        old = _read(path)
        if agent.include == "import":
            what, new = "include ~/.mnemo/global.md", sync.put(old, IMPORT, IMPORT_LINE) if installing else sync.cut(old, IMPORT_LINE)
        else:
            block = sync.section(content, lang)
            what, new = "generated copy of ~/.mnemo/global.md", sync.put(old, block, sync.SECTION) if installing else sync.cut(old, sync.SECTION)
        if new != old:
            steps.append(Step(f"{agent.label}: {what}", path, new))

        path = home() / agent.hooks
        before = json.loads(_read(path) or "{}")
        data = json.loads(_read(path) or "{}")
        _remove_hook(data, agent)
        if installing:
            _add_hook(data, agent, f"{shlex.quote(exe)} session-start --agent {agent.name}")
        if data != before:
            steps.append(Step(f"{agent.label}: SessionStart hook", path, json.dumps(data, indent=2, ensure_ascii=False) + "\n"))

        path = home() / agent.mcp_config
        steps.append(Step(f"{agent.label}: remove the MCP server named mnemo, if any", path, argv=(cli, *agent.mcp_remove), check=False))
        if installing:
            server = (cli, *agent.mcp_add, exe, "serve", "--agent", agent.name)
            steps.append(Step(f"{agent.label}: register the MCP server", path, argv=server))
            notes += [agent.note] if agent.note else []
    if not installing:
        notes.append("~/.mnemo/ (global memory, handoff state, backups) is kept; delete it yourself if you want.")
    return steps, notes


def show(steps: list[Step]) -> str:
    """The change list: one line per step, and for file edits the lines added and removed."""
    lines = []
    for s in steps:
        lines.append(f"- {s.what}")
        if s.argv:
            lines.append(f"    run   {_tilde(shlex.join(s.argv))}   (edits {_tilde(s.path)})")
            continue
        lines.append(f"    {'edit' if s.path.exists() else 'create'}  {_tilde(s.path)}")
        diff = difflib.unified_diff(_read(s.path).splitlines(), (s.text or "").splitlines(), lineterm="", n=0)
        lines += [f"      {d}" for d in diff if not d.startswith(("---", "+++", "@@"))]
    return "\n".join(lines)


def apply(steps: list[Step], command: str) -> Path:
    """Back up every file the steps touch, record them in manifest.json, then make the changes in order."""
    backup = mnemo_dir() / "backups" / f"{datetime.now():%Y%m%d-%H%M%S}-{command}"
    existed: dict[Path, bool] = {}
    for s in steps:
        if s.path in existed:
            continue
        existed[s.path] = s.path.exists()
        if existed[s.path]:
            copy = backup / s.path.relative_to(home())
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s.path, copy)
    backup.mkdir(parents=True, exist_ok=True)
    manifest = [{"path": str(s.path), "change": s.what, "existed": existed[s.path]} for s in steps]
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for s in steps:
        if s.text is not None:
            s.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(s.path, s.text)
            continue
        run = subprocess.run(s.argv, capture_output=True, text=True)
        if s.check and run.returncode:
            output = (run.stderr or run.stdout).strip()
            raise RuntimeError(f"{shlex.join(s.argv)} failed: {output}; backups are in {_tilde(backup)}")
    return backup


def _add_hook(data: dict, agent: Agent, command: str) -> None:
    handler = {"type": "command", "command": command}
    if agent.hook_style == "named":
        data["mnemo"] = {"SessionStart": [handler]}
    else:
        data.setdefault("hooks", {}).setdefault("SessionStart", []).append({"hooks": [handler]})


def _remove_hook(data: dict, agent: Agent) -> None:
    """Drop Mnemo's handlers, and the containers that held only them. Everything else stays as it was."""
    if agent.hook_style == "named":
        data.pop("mnemo", None)
        return
    groups = data.get("hooks", {}).get("SessionStart")
    if not groups:
        return
    kept = []
    for group in groups:
        handlers = group.get("hooks", [])
        rest = [h for h in handlers if not _ours(h)]
        if len(rest) == len(handlers):
            kept.append(group)
        elif rest:
            kept.append({**group, "hooks": rest})
    data["hooks"]["SessionStart"] = kept
    if not kept:
        del data["hooks"]["SessionStart"]
        if not data["hooks"]:
            del data["hooks"]


def _ours(handler: dict) -> bool:
    try:
        words = shlex.split(handler.get("command", ""))
    except ValueError:
        return False
    return len(words) >= 2 and Path(words[0]).name == "mnemo" and words[1] == "session-start"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _tilde(text: object) -> str:
    return str(text).replace(str(home()), "~")
