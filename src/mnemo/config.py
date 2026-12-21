"""Optional settings in ~/.mnemo/config.toml (design §5.1). Every key is optional."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


def home() -> Path:
    return Path.home().resolve()


def mnemo_dir() -> Path:
    return home() / ".mnemo"


def claude_dir() -> Path:
    return home() / ".claude"


@dataclass(frozen=True)
class Config:
    roots: tuple[Path, ...] = ()
    language: str | None = None
    global_sources: tuple[Path, ...] = ()
    extra_sources: tuple[Path, ...] = ()


def load() -> Config:
    path = mnemo_dir() / "config.toml"
    if not path.is_file():
        return Config()
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    def paths(key: str) -> tuple[Path, ...]:
        return tuple(Path(p).expanduser().resolve() for p in data.get(key, []))

    return Config(paths("roots"), data.get("language"), paths("global_sources"), paths("extra_sources"))
