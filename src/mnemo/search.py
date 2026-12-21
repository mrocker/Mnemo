"""Full-scan search (design D4) with the scoring from §6 `recall`."""

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from .store import Entry, entries

LIMIT = 20
GLOBAL_TYPES = frozenset({"user", "feedback"})


def score(entry: Entry, keywords: list[str]) -> int:
    """Per keyword: name (file name or frontmatter name) 3, description 2, body 1; summed."""
    names = f"{entry.name}\n{entry.title}".lower()
    description, body = entry.description.lower(), entry.body.lower()
    return sum(3 * (k in names) + 2 * (k in description) + (k in body) for k in keywords)


def recall(query: str, dirs: Iterable[Path], types: frozenset[str] | None = None, limit: int = LIMIT) -> list[tuple[int, Entry]]:
    """The best matches, highest score first; ties go to the most recently modified."""
    keywords = query.lower().split()
    hits = []
    for entry in entries(dirs):
        if types and entry.type not in types:
            continue
        if s := score(entry, keywords):
            hits.append((s, entry))
    hits.sort(key=lambda hit: (-hit[0], -hit[1].mtime))
    return hits[:limit]


def summary(entry: Entry) -> dict[str, str]:
    """What a search result shows about an entry."""
    return {
        "name": entry.name,
        "description": entry.description,
        "type": entry.type,
        "agent": entry.agent,
        "modified": datetime.fromtimestamp(entry.mtime).astimezone().isoformat(timespec="seconds"),
        "path": str(entry.path),
    }
