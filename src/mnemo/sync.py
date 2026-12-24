"""Generated global sections: a copy of ~/.mnemo/global.md in agents that can't import it (design §4.1)."""

import re
import sys
from pathlib import Path

from . import agents
from .config import home, mnemo_dir
from .store import atomic_write

BEGIN, END = "<!-- mnemo:begin -->", "<!-- mnemo:end -->"
# Always English: agents with different locales share these files, and would keep rewriting a translated line.
NOTE = "<!-- Copied by Mnemo from ~/.mnemo/global.md: edit that file, not this section. -->"
SECTION = re.compile(re.escape(BEGIN) + ".*?" + re.escape(END), re.S)


def canonical() -> Path:
    return mnemo_dir() / "global.md"


def section(content: str) -> str:
    return f"{BEGIN}\n{NOTE}\n{content.strip()}\n{END}"


def put(text: str, block: str, pattern: re.Pattern[str]) -> str:
    """Replace the block where `pattern` matches, or append it after a blank line. Nothing else changes."""
    if m := pattern.search(text):
        return text[: m.start()] + block + text[m.end() :]
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"


def cut(text: str, pattern: re.Pattern[str]) -> str:
    """Remove the block `put` added, and the blank line before it."""
    if not (m := pattern.search(text)):
        return text
    before, after = text[: m.start()].rstrip("\n"), text[m.end() :].lstrip("\n")
    return before + ("\n\n" + after if before and after else "\n" if before else after)


def sync() -> list[Path]:
    """Rewrite every generated section that differs from the canonical file. Files without one are left alone."""
    if not canonical().is_file():
        return []
    block = section(canonical().read_text(encoding="utf-8"))
    changed = []
    for agent in agents.BUILT_IN.values():
        path = home() / agent.instructions
        if agent.include != "section" or not path.is_file():
            continue
        old = path.read_text(encoding="utf-8")
        if SECTION.search(old) and (new := put(old, block, SECTION)) != old:
            atomic_write(path, new)
            changed.append(path)
    return changed


def sync_quietly() -> None:
    """For serve, session-start and get_state: a failed sync must not stop them."""
    try:
        sync()
    except Exception as e:
        print(f"mnemo sync: {e}", file=sys.stderr)
