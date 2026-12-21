"""Memory entries: frontmatter parsing and reading (design §5.2)."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

INDEX = "MEMORY.md"


@dataclass(frozen=True)
class Entry:
    name: str  # identity: the file name without .md (design §4.2)
    path: Path
    title: str  # frontmatter `name`, which often differs from the file name
    description: str
    type: str
    agent: str
    body: str
    mtime: float


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Split `key: value` frontmatter from the body.

    Keys nested under `metadata:` are flattened, and a top-level key wins over a nested
    one, so `type` is found in either place. Without frontmatter, returns ({}, text).
    """
    end = text.find("\n---", 3) if text.startswith("---\n") else -1
    if end == -1:
        return {}, text
    top: dict[str, str] = {}
    nested: dict[str, str] = {}
    for line in text[4:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip():
            (nested if line[0].isspace() else top)[key.strip()] = _unquote(value.strip())
    return nested | top, text[end + 4 :].lstrip("\n")


def load(path: Path) -> Entry:
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    fm, body = parse_frontmatter(text)
    return Entry(
        name=path.stem,
        path=path,
        title=fm.get("name", ""),
        description=fm.get("description", ""),
        type=fm.get("type", ""),
        agent=fm.get("agent", ""),
        body=body,
        mtime=path.stat().st_mtime,
    )


def entries(dirs: Iterable[Path]) -> Iterator[Entry]:
    """Every entry in these directories; subdirectories such as _archive/ are skipped."""
    for d in dirs:
        for path in sorted(d.glob("*.md")):
            if path.name != INDEX:
                yield load(path)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value
