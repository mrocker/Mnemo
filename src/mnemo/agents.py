"""The adapter table: what differs between agents is data, not code (design D8, §3, §8)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    name: str
    output: str = "text"  # how session-start prints: "text" on stdout, or agy's "inject_steps" JSON
    loads_index: bool = False  # True if the agent loads MEMORY.md itself, so session-start skips it
    # The rest is used by install and sync, for built-in agents only. Paths are relative to $HOME.
    label: str = ""
    cli: str = ""  # looked up on PATH; an agent counts as present when it is found
    instructions: str = ""  # global instruction file
    include: str = "section"  # how it includes ~/.mnemo/global.md: an "import" line, or a generated "section"
    hooks: str = ""  # file holding the SessionStart hook
    hook_style: str = "groups"  # "groups": {"hooks": {"SessionStart": [{"hooks": [h]}]}}; "named": {"mnemo": {"SessionStart": [h]}}
    mcp_config: str = ""  # the file the agent's `mcp add` / `mcp remove` edits, backed up first
    mcp_add: tuple[str, ...] = ("mcp", "add", "mnemo", "--")  # followed by the server command
    mcp_remove: tuple[str, ...] = ("mcp", "remove", "mnemo")
    note: str = ""  # what the user still has to do after install


BUILT_IN = {
    "claude": Agent(
        "claude",
        loads_index=True,
        label="Claude Code",
        cli="claude",
        instructions=".claude/CLAUDE.md",
        include="import",
        hooks=".claude/settings.json",
        mcp_config=".claude.json",
        mcp_add=("mcp", "add", "--scope", "user", "mnemo", "--"),
        mcp_remove=("mcp", "remove", "--scope", "user", "mnemo"),
    ),
    "codex": Agent(
        "codex",
        label="Codex",
        cli="codex",
        instructions=".codex/AGENTS.md",
        hooks=".codex/hooks.json",
        mcp_config=".codex/config.toml",
        note="Codex runs a new hook only after you trust it: open Codex and run /hooks once.",
    ),
    "agy": Agent(
        "agy",
        output="inject_steps",
        label="agy",
        cli="agy",
        instructions=".gemini/AGENTS.md",
        hooks=".gemini/config/hooks.json",
        hook_style="named",
        mcp_config=".gemini/config/mcp_config.json",
    ),
}


def get(name: str) -> Agent:
    """Any name works; unknown agents get plain text and the memory index."""
    return BUILT_IN.get(name, Agent(name))
