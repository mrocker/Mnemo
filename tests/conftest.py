import shutil
from pathlib import Path

import pytest

from mnemo.project import slug

FIXTURES = Path(__file__).parent / "fixtures" / "memories"


@pytest.fixture(autouse=True)
def english(monkeypatch):
    """A known locale; tests that need another one set it themselves."""
    for var in ("LC_ALL", "LC_MESSAGES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake $HOME, so tests never see the real one."""
    h = tmp_path.resolve() / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    return h


@pytest.fixture
def mkdir(home):
    """Create directories under the fake $HOME; returns the first one."""

    def make(*relative: str) -> Path:
        paths = [home / r for r in relative]
        for p in paths:
            p.mkdir(parents=True, exist_ok=True)
        return paths[0]

    return make


@pytest.fixture
def memories(home):
    """Copy fixture memories into a project's store ('claude' or 'mnemo'); returns the store."""

    def add(project: Path, *names: str, store: str = "claude") -> Path:
        base = home / f".{store}" / "projects" / slug(project) / "memory"
        base.mkdir(parents=True, exist_ok=True)
        for n in names:
            shutil.copy(FIXTURES / f"{n}.md", base / f"{n}.md")
        return base

    return add


@pytest.fixture
def config_toml(home):
    def write(text: str) -> None:
        (home / ".mnemo").mkdir(exist_ok=True)
        (home / ".mnemo" / "config.toml").write_text(text, encoding="utf-8")

    return write
