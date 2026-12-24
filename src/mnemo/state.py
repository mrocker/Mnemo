"""Handoff state: one state.md per project, always rewritten whole (design §4.3, §5.3)."""

from datetime import datetime
from pathlib import Path

from .config import Config, mnemo_dir
from .project import slug
from .store import atomic_write, yaml_scalar
from .text import language, t

FIELDS = ("doing", "stopped_at", "next", "open_questions")


def path(project: Path) -> Path:
    return mnemo_dir() / "projects" / slug(project) / "state.md"


def get(project: Path, cfg: Config) -> str:
    p = path(project)
    return p.read_text(encoding="utf-8") if p.is_file() else t("no_state", language(cfg))


def mtime(project: Path) -> int:
    p = path(project)
    return p.stat().st_mtime_ns if p.is_file() else 0


def update(project: Path, agent: str, cfg: Config, **fields: str) -> str:
    """Rewrite the whole page. All four fields are required and may be empty: no merging,
    so nothing stale from the previous agent survives under a fresh timestamp."""
    if set(fields) != set(FIELDS):
        raise ValueError(f"update_state needs exactly these fields: {', '.join(FIELDS)}")
    lang = language(cfg)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    sections = [f"## {t(f, lang)}\n{fields[f].strip()}\n" if fields[f].strip() else f"## {t(f, lang)}\n" for f in FIELDS]
    text = f"---\nproject: {yaml_scalar(str(project))}\nupdated: {now}\nagent: {yaml_scalar(agent)}\n---\n" + "\n".join(sections)
    p = path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(p, text)
    return text
