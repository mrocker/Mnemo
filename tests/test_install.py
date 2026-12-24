import json

import pytest

from mnemo import cli, install, sync
from mnemo.text import STRINGS

# A stand-in agent CLI: logs its arguments; `mcp remove` fails like the real ones do when nothing is registered.
FAKE_CLI = '#!/bin/sh\necho "${0##*/} $*" >> "$HOME/cli.log"\ncase "$*" in *remove*) exit 1;; esac\n'
SETTINGS = {"theme": "dark", "hooks": {"SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]}]}}


@pytest.fixture
def bin(home, tmp_path, monkeypatch):
    """PATH holds only `mnemo` and the fake agent CLIs passed to the returned function."""
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))

    def add(*names: str):
        for name in ("mnemo", *names):
            (directory / name).write_text(FAKE_CLI)
            (directory / name).chmod(0o755)
        return directory

    return add


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_dry_run_lists_every_change_and_writes_nothing(home, bin, capsys):
    b = bin("claude", "codex", "agy")
    assert cli.main(["install", "--dry-run"]) == 0
    out = capsys.readouterr().out
    for expected in [
        "create  ~/.mnemo/global.md",
        "+@~/.mnemo/global.md",
        "create  ~/.codex/AGENTS.md",
        "+<!-- mnemo:begin -->",
        f'+        "command": "{b}/mnemo session-start --agent agy"',
        f"run   {b}/claude mcp add --scope user mnemo -- {b}/mnemo serve --agent claude   (edits ~/.claude.json)",
        "Note: Codex runs a new hook only after you trust it",
    ]:
        assert expected in out
    assert list(home.iterdir()) == []  # nothing written, no agent CLI called


def test_install_then_uninstall_leaves_only_the_users_own_edits(home, bin):
    b = bin("claude", "codex", "agy")
    write(home / ".claude/CLAUDE.md", "# Mine\n")
    write(home / ".claude/settings.json", json.dumps(SETTINGS, indent=2) + "\n")
    write(home / ".codex/AGENTS.md", "Be brief.\n")
    assert cli.main(["install"]) == 0

    assert (home / ".mnemo/global.md").read_text() == STRINGS["en"]["global_md"]
    assert (home / ".claude/CLAUDE.md").read_text() == "# Mine\n\n@~/.mnemo/global.md\n"
    settings = json.loads((home / ".claude/settings.json").read_text())
    assert settings["theme"] == "dark" and settings["hooks"]["SessionStart"] == [
        SETTINGS["hooks"]["SessionStart"][0],
        {"hooks": [{"type": "command", "command": f"{b}/mnemo session-start --agent claude"}]},
    ]
    codex = (home / ".codex/AGENTS.md").read_text()
    assert codex.startswith("Be brief.\n\n<!-- mnemo:begin -->\n<!-- Copied by Mnemo") and codex.endswith("<!-- mnemo:end -->\n")
    assert "## Memory and handoff (Mnemo)" in codex
    hook = {"type": "command", "command": f"{b}/mnemo session-start --agent agy"}
    assert json.loads((home / ".gemini/config/hooks.json").read_text()) == {"mnemo": {"SessionStart": [hook]}}
    assert f"codex mcp add mnemo -- {b}/mnemo serve --agent codex" in (home / "cli.log").read_text()

    [backup] = (home / ".mnemo/backups").iterdir()
    assert (backup / ".claude/CLAUDE.md").read_text() == "# Mine\n"
    manifest = json.loads((backup / "manifest.json").read_text())
    assert {"path": str(home / ".codex/hooks.json"), "change": "Codex: SessionStart hook", "existed": False} in manifest

    assert [s for s in install.plan("install")[0] if s.text is not None] == []  # a second install changes no file

    with open(home / ".claude/CLAUDE.md", "a") as f:  # the user keeps editing after install
        f.write("\nMore notes.\n")
    assert cli.main(["uninstall"]) == 0
    assert (home / ".claude/CLAUDE.md").read_text() == "# Mine\n\nMore notes.\n"
    assert (home / ".claude/settings.json").read_text() == json.dumps(SETTINGS, indent=2) + "\n"
    assert (home / ".codex/AGENTS.md").read_text() == "Be brief.\n"
    assert json.loads((home / ".codex/hooks.json").read_text()) == {}
    assert json.loads((home / ".gemini/config/hooks.json").read_text()) == {}
    assert "agy mcp remove mnemo" in (home / "cli.log").read_text().splitlines()[-1]
    assert (home / ".mnemo/global.md").exists()  # the user's global memory stays


def test_only_agents_on_path_are_touched(home, bin):
    bin("codex")
    steps, _ = install.plan("install")
    assert {s.what.split(":")[0] for s in steps} == {"Mnemo", "Codex"}


def test_install_needs_mnemo_on_path(home, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(home))
    assert cli.main(["install", "--dry-run"]) == 1
    assert "mnemo is not on PATH" in capsys.readouterr().err


def test_global_md_changes_reach_generated_sections_on_the_next_start(home, bin):
    bin("codex", "agy")
    write(home / ".codex/AGENTS.md", "Be brief.\n")
    install.apply(install.plan("install")[0], "install")
    write(home / ".mnemo/global.md", "## Hard rules\n- Never force-push.\n")
    write(home / ".gemini/AGENTS.md", "No section here.\n")  # the user removed it: sync leaves the file alone

    assert cli.main(["session-start", "--agent", "codex"]) == 0
    assert "- Never force-push.\n<!-- mnemo:end -->" in (home / ".codex/AGENTS.md").read_text()
    assert (home / ".codex/AGENTS.md").read_text().startswith("Be brief.\n")
    assert (home / ".gemini/AGENTS.md").read_text() == "No section here.\n"
    assert sync.sync() == []  # already in step


def test_the_template_follows_the_locale(home, bin, monkeypatch):
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    bin("codex")
    install.apply(install.plan("install")[0], "install")
    assert "## 记忆与交接（Mnemo）" in (home / ".mnemo/global.md").read_text()


def test_agents_with_different_locales_leave_generated_sections_alone(home, bin, monkeypatch):
    bin("codex", "agy")
    install.apply(install.plan("install")[0], "install")
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    assert sync.sync() == []
