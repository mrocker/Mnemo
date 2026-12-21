"""The adapter table: what differs between agents is data, not code (design D8, §3)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    name: str
    output: str = "text"  # how session-start prints: "text" on stdout, or agy's "inject_steps" JSON
    loads_index: bool = False  # True if the agent loads MEMORY.md itself, so session-start skips it


BUILT_IN = {
    "claude": Agent("claude", loads_index=True),
    "codex": Agent("codex"),
    "agy": Agent("agy", output="inject_steps"),
}


def get(name: str) -> Agent:
    """Any name works; unknown agents get plain text and the memory index."""
    return BUILT_IN.get(name, Agent(name))
