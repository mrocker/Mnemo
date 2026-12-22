"""Memory entries: reading and writing (design §4.2 write rules, §5.2 format)."""

import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import mnemo_dir

INDEX = "MEMORY.md"
INBOX = "global.inbox.md"
TYPES = ("user", "feedback", "project", "reference")
NAME = re.compile(r"[a-z0-9_-]+")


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


# --- reading -------------------------------------------------------------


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


# --- writing -------------------------------------------------------------


def write_entry(store: Path, name: str, description: str, type: str, body: str, agent: str) -> Path:
    """Create or overwrite <name>.md, then update its line in MEMORY.md."""
    _check(name, type)
    description = " ".join(description.split())
    store.mkdir(parents=True, exist_ok=True)
    path = store / f"{name}.md"
    with _lock(store):  # one lock over the file and its index line, so the last writer wins in both
        atomic_write(
            path,
            f"---\nname: {name}\ndescription: {yaml_scalar(description)}\nmetadata:\n"
            f"  type: {type}\n  agent: {yaml_scalar(agent)}\n  modified: {_now()}\n---\n{body.strip()}\n",
        )
        _upsert_index(store, name, description)
    return path


def propose_global(name: str, description: str, type: str, body: str, agent: str) -> Path:
    """Append a proposed global-layer change to the inbox for the user to merge (design §4.1)."""
    _check(name, type)
    path = mnemo_dir() / INBOX
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"## {name} ({type}) · {agent} · {_now()}\n{' '.join(description.split())}\n\n{body.strip()}\n\n")
    return path


def inbox_count() -> int:
    """Proposals waiting in the global inbox, counted by the header line propose_global writes."""
    path = mnemo_dir() / INBOX
    if not path.is_file():
        return 0
    header = re.compile(rf"^## [a-z0-9_-]+ \(({'|'.join(TYPES)})\) · ", re.M)
    return len(header.findall(path.read_text(encoding="utf-8")))


def atomic_write(path: Path, text: str) -> None:
    """Write a temp file beside `path`, keep the old file's mode, then replace in one step.

    A symlink (dotfiles often are) is written through, not replaced by a regular file.
    """
    path = path.resolve()
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        if path.exists():
            os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def yaml_scalar(value: str) -> str:
    """Plain when obviously safe in YAML, else double-quoted (a JSON string is valid YAML)."""
    return value if re.fullmatch(r"[\w./@+-]+", value) else json.dumps(value, ensure_ascii=False)


class IndexBusy(RuntimeError):
    """MEMORY.md kept changing under Mnemo; the entry itself is already saved."""


def _upsert_index(store: Path, name: str, description: str) -> None:
    """Replace the entry's MEMORY.md line, found by the file name in its link, or append it.

    The caller holds the lock, which only stops other Mnemo processes. Claude Code's native memory
    writes MEMORY.md without it, so re-check mtime right before replacing and redo the edit if it moved.
    """
    index = store / INDEX
    line = f"- [{name}]({name}.md) — {description}"
    link = re.compile(rf"^.*\]\({re.escape(name)}\.md\).*$", re.M)
    for _ in range(5):
        before = _mtime(index)
        text = _read(index)
        new, found = link.subn(lambda _: line, text, count=1)
        if not found:
            new = text + ("\n" if text and not text.endswith("\n") else "") + line + "\n"
        if _mtime(index) == before:
            atomic_write(index, new)
            return
    raise IndexBusy(f"saved {name}.md, but {index} kept changing, so its line there is not updated; save the entry again")


@contextmanager
def _lock(store: Path) -> Iterator[None]:
    locks = mnemo_dir() / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(str(store).encode()).hexdigest()[:16]  # a slug of a deep path can pass 255 bytes
    with open(locks / f"{key}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _read(index: Path) -> str:
    return index.read_text(encoding="utf-8") if index.exists() else ""


def _mtime(path: Path) -> int | None:
    return path.stat().st_mtime_ns if path.exists() else None


def _check(name: str, type: str) -> None:
    if not NAME.fullmatch(name):
        raise ValueError(f"name must match [a-z0-9_-]+ (it becomes the file name): {name!r}")
    if name == INDEX.removesuffix(".md").lower():
        raise ValueError(f"{name!r} is reserved for {INDEX}")
    if type not in TYPES:
        raise ValueError(f"type must be one of {', '.join(TYPES)}: {type!r}")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value
