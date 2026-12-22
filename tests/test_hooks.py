import json
import subprocess
import sys

import pytest

from mnemo import config, state
from mnemo.hooks import MAX_BYTES, session_start
from mnemo.store import propose_global


def start(agent: str, cwd) -> str:
    return session_start(agent, json.dumps({"cwd": str(cwd)}), config.load())


def test_outside_a_project_prints_nothing(home):
    assert start("claude", home) == ""


def test_claude_gets_the_state_but_not_the_index(mkdir, memories):
    shop = mkdir("code/shop", "code/shop/.git")
    store = memories(shop, "deploy_steps")
    (store / "MEMORY.md").write_text("- [deploy_steps](deploy_steps.md) — release steps\n")
    out = start("claude", shop)
    assert out.startswith(f"## Mnemo handoff · shop ({shop})")
    assert "No handoff yet." in out and "mnemo.update_state" in out and "release steps" not in out
    assert "release steps" in start("codex", shop)  # Codex doesn't load MEMORY.md on its own


def test_agy_gets_inject_steps_json(mkdir):
    data = json.loads(start("agy", mkdir("code/shop")))
    assert data["injectSteps"][0]["systemMessage"]["systemMessage"].startswith("## Mnemo handoff · shop")


@pytest.mark.parametrize("agent", ["codex", "agy"])
@pytest.mark.parametrize("claude_lines", [0, 1])
def test_preview_shares_the_line_limit_across_both_indexes(mkdir, memories, agent, claude_lines):
    shop = mkdir("code/shop")
    lines = [f"- [entry_{i}](entry_{i}.md)" for i in range(31)]
    (memories(shop) / "MEMORY.md").write_text("\n".join(lines[:claude_lines]))
    (memories(shop, store="mnemo") / "MEMORY.md").write_text("\n".join(lines[claude_lines:]))
    out = start(agent, shop)
    if agent == "agy":
        out = json.loads(out)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert [line for line in out.splitlines() if line.startswith("- [entry_")] == lines[:30]


def test_state_and_inbox_are_included(mkdir):
    shop = mkdir("code/shop")
    state.update(shop, "codex", config.load(), doing="auth refactor", stopped_at="", next="", open_questions="")
    propose_global("small_prs", "Prefer small PRs", "feedback", "## not a header of its own", "codex")
    out = start("claude", shop)
    assert "agent: codex" in out and "auth refactor" in out and "Global inbox: 1 item" in out


def test_a_long_handoff_is_cut_but_the_inbox_line_and_hint_survive(mkdir, monkeypatch):
    shop = mkdir("code/shop")
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    state.update(shop, "codex", config.load(), doing="长" * 3000, stopped_at="", next="ship it", open_questions="")
    propose_global("small_prs", "Prefer small PRs", "feedback", "", "codex")
    out = start("codex", shop)
    assert len(out.encode()) <= MAX_BYTES and out.startswith("## Mnemo 交接 · shop")
    *_, handoff, inbox, hint = out.split("\n\n")
    kept, cut = handoff.rsplit("\n", 1)
    assert kept.endswith("长") and "mnemo.get_state" in cut and "全局收件箱有 1 条" in inbox
    assert hint.endswith("收工前调用 mnemo.update_state。") and "ship it" not in out


def test_falls_back_to_the_working_directory(mkdir, monkeypatch):
    monkeypatch.chdir(mkdir("code/shop"))
    assert session_start("claude", "not json", config.load()).startswith("## Mnemo handoff · shop")


def test_cli_session_start_skips_the_mcp_sdk_and_never_fails(mkdir, config_toml):
    shop = mkdir("code/shop")
    code = "import sys; from mnemo import cli; cli.main(['session-start', '--agent', 'claude']); print('mcp' in sys.modules)"
    run = subprocess.run([sys.executable, "-c", code], cwd=shop, input="{}", capture_output=True, text=True)
    assert run.returncode == 0 and "## Mnemo handoff · shop" in run.stdout and run.stdout.endswith("False\n")

    config_toml("this is not toml")
    cmd = [sys.executable, "-m", "mnemo.cli", "session-start", "--agent", "claude"]
    run = subprocess.run(cmd, cwd=shop, input="", capture_output=True, text=True)
    assert (run.returncode, run.stdout) == (0, "") and "mnemo session-start:" in run.stderr


def test_a_long_index_is_cut_at_a_line_and_the_hint_survives(mkdir, memories):
    shop = mkdir("code/shop")
    lines = [f"- [entry_{i}](entry_{i}.md) — {'a long description ' * 8}" for i in range(30)]
    (memories(shop) / "MEMORY.md").write_text("\n".join(lines) + "\n")
    out = start("codex", shop)
    assert len(out.encode()) <= MAX_BYTES and out.endswith('before you stop: mnemo.update_state.')
    shown = [line for line in out.splitlines() if line.startswith("- [entry_")]
    assert 10 < len(shown) < 30 and all(line in lines for line in shown)
