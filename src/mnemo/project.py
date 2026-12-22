"""Project resolution (design §4.2) and where each project's memories live (D1)."""

import difflib
import re
import tempfile
from pathlib import Path

from .config import Config, claude_dir, home, mnemo_dir


class ProjectError(ValueError):
    """The project can't be resolved; the message says why."""


def slug(path: Path) -> str:
    """Claude Code's rule: every non-alphanumeric character of the absolute path becomes '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def store_dirs(project: Path) -> list[Path]:
    """The project's existing memory stores: Claude's, Mnemo's, or both."""
    s = slug(project)
    candidates = (claude_dir() / "projects" / s / "memory", mnemo_dir() / "projects" / s / "memory")
    return [d for d in candidates if d.is_dir()]


def write_dir(project: Path) -> Path:
    """Where new entries go (D1): Claude's memory dir when Claude Code is installed, else Mnemo's."""
    base = claude_dir() if claude_dir().is_dir() else mnemo_dir()
    return base / "projects" / slug(project) / "memory"


def resolve(project: str, cfg: Config) -> Path:
    """Turn a path or a bare name into the project directory."""
    path = _lookup(project, cfg) if _is_name(project) else Path(project).expanduser().resolve()
    if not path.is_dir():
        raise ProjectError(f"not a directory: {path}")
    if _never_project(path, cfg):
        raise ProjectError(f"{path} is $HOME, a root, or above them, so it is not a project")
    if _in_temp(path):
        raise ProjectError(f"{path} is in a temporary directory, so it is not a project; Mnemo keeps nothing for it")
    ceiling = _ceiling(path, cfg)
    for d in (path, *path.parents):  # the ceiling is the path or one of its parents
        if store_dirs(d) or d == ceiling:
            return d
    return ceiling


def scope_dirs(scope: str, project: str, cfg: Config) -> list[Path]:
    """The memory directories a search in this scope reads; only scope=project needs `project`."""
    if scope == "project":
        return store_dirs(resolve(project, cfg))
    if scope == "global":
        return [d for d in cfg.global_sources if d.is_dir()]
    if scope == "all":
        return all_dirs(cfg)
    raise ValueError(f"unknown scope: {scope} (use project, global or all)")


def all_dirs(cfg: Config) -> list[Path]:
    """Every project memory store, except those of non-projects ($HOME, roots, temp folders), plus extra_sources."""
    temp_dirs = {t for t in _temp_dirs() if not t.is_relative_to(home())}
    banned = {slug(p) for h in (home(), *cfg.roots) for p in (h, *h.parents)} | {slug(t) for t in temp_dirs}
    temp, mine = tuple(f"{slug(t)}-" for t in temp_dirs), f"{slug(home())}-"
    stores = [
        d
        for base in (claude_dir(), mnemo_dir())
        for d in sorted((base / "projects").glob("*/memory"))
        if d.is_dir()
        and d.parent.name not in banned
        and not (d.parent.name.startswith(temp) and not d.parent.name.startswith(mine))
    ]
    return stores + [d for d in cfg.extra_sources if d.is_dir()]


def _is_name(project: str) -> bool:
    return "/" not in project and not project.startswith(("~", "."))


def _lookup(name: str, cfg: Config) -> Path:
    if not cfg.roots:
        raise ProjectError(f"'{name}' is a bare name, but no roots are configured; pass a path instead")
    children: dict[str, Path] = {}
    for root in cfg.roots:
        if root.is_dir():
            for child in root.iterdir():
                if child.is_dir():
                    children.setdefault(child.name.lower(), child)
    if name.lower() in children:
        return children[name.lower()].resolve()  # a symlinked project gets the same slug as by path
    close = difflib.get_close_matches(name.lower(), list(children), n=3)
    hint = f"; did you mean: {', '.join(children[c].name for c in close)}" if close else ""
    raise ProjectError(f"no project named '{name}' under the configured roots{hint}")


def _never_project(path: Path, cfg: Config) -> bool:
    """$HOME, each root, and their ancestors are never projects."""
    return any(p.is_relative_to(path) for p in (home(), *cfg.roots))


def _in_temp(path: Path) -> bool:
    """Throwaway folders (scripted agent runs, scratchpads) live in a temp directory, outside $HOME."""
    return not path.is_relative_to(home()) and any(path.is_relative_to(t) for t in _temp_dirs())


def _temp_dirs() -> set[Path]:
    """The system temp directories, as named and resolved (on macOS /tmp is /private/tmp)."""
    named = [Path(d) for d in (tempfile.gettempdir(), "/tmp", "/var/tmp")]
    return {*named, *(d.resolve() for d in named)}


def _ceiling(path: Path, cfg: Config) -> Path:
    """The nearest of the git root and the root's direct child; with neither, the path itself."""
    candidates = [r / path.relative_to(r).parts[0] for r in cfg.roots if path.is_relative_to(r)]
    git = next((d for d in (path, *path.parents) if (d / ".git").exists()), None)
    if git and not _never_project(git, cfg):
        candidates.append(git)
    return max(candidates, key=lambda p: len(p.parts), default=path)
