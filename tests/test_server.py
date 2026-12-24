import asyncio
import os
import sys
from pathlib import Path

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from mnemo import state, store
from mnemo.server import build

FIXTURES = Path(__file__).parent / "fixtures" / "memories"

TOOLS = ["get_state", "read", "recall", "remember", "update_state"]


def call(server, tool, /, **arguments):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(go())


def text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


def list_tools(server):
    async def go():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return asyncio.run(go())


def test_five_tools_with_descriptions_in_the_users_language(home, monkeypatch):
    assert sorted(tool.name for tool in list_tools(build("codex"))) == TOOLS
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    recall = next(tool for tool in list_tools(build("codex")) if tool.name == "recall")
    assert "关键词" in recall.description


def test_remember_recall_read_round_trip(home, mkdir):
    mkdir(".claude")  # Claude Code is installed, so entries go to its memory directory
    shop = mkdir("code/shop", "code/shop/.git")
    server = build("codex")
    args = {"name": "api_auth", "description": "Bearer tokens only", "type": "feedback", "body": "Why: CSRF."}
    path = text(call(server, "remember", project=str(shop / "src/.."), **args))
    assert path.startswith(str(home / ".claude/projects"))
    hits = text(call(server, "recall", query="bearer", project=str(shop)))
    assert "api_auth  [feedback]" in hits and "codex ·" in hits
    by_path = text(call(server, "read", path=path))
    assert by_path == text(call(server, "read", name="api_auth", project=str(shop)))
    assert "agent: codex" in by_path


def test_global_remember_goes_to_the_inbox(home, mkdir):
    args = {"name": "small_prs", "description": "Prefer small PRs", "type": "feedback", "body": "", "scope": "global"}
    out = text(call(build("agy"), "remember", project=str(mkdir("code/shop")), **args))
    assert out.startswith("Added to the global inbox")
    assert "## small_prs (feedback) · agy · " in (home / ".mnemo/global.inbox.md").read_text()


def test_state_round_trip(home, mkdir):
    shop, server = str(mkdir("code/shop")), build("claude")
    assert text(call(server, "get_state", project=shop)) == "No handoff yet."
    call(server, "update_state", project=shop, doing="auth", stopped_at="tests", next="ship", open_questions="")
    assert "agent: claude" in text(call(server, "get_state", project=shop))


@pytest.mark.parametrize("last_seen", ["start", "read", "write"])
def test_update_state_never_replaces_a_page_the_session_has_not_seen(home, mkdir, last_seen):
    shop = mkdir("code/shop")
    page = state.path(shop)

    def save(server, doing):
        return call(server, "update_state", project=str(shop), doing=doing, stopped_at="", next="", open_questions="")

    save(build("claude"), "plan")
    agy, claude = build("agy"), build("claude")
    if last_seen == "read":
        call(agy, "get_state", project=str(shop))
    if last_seen == "write":
        assert not save(agy, "review").is_error  # an older page is no conflict
        call(claude, "get_state", project=str(shop))
    save(claude, "push pending")
    later = page.stat().st_mtime_ns + 10**9  # some file systems have coarse timestamps
    os.utime(page, ns=(later, later))

    refused = save(agy, "review done")
    assert refused.is_error and "not saved" in text(refused) and "push pending" in text(refused)
    assert "push pending" in page.read_text()
    assert not save(agy, "push pending; review done").is_error  # it has seen the page now
    assert "push pending; review done" in page.read_text()


def test_global_and_all_scopes_work_outside_a_project(home, mkdir, memories, config_toml):
    config_toml('global_sources = ["~/notes"]')
    memories(mkdir("code/shop"), "deploy_steps")
    (mkdir("notes") / "user_workstyle.md").write_text((FIXTURES / "user_workstyle.md").read_text())
    server = build("codex")
    for project in (str(home), str(home.parent / "scratch")):
        assert "deploy_steps" in text(call(server, "recall", query="deploy", project=project, scope="all"))
        assert "user_workstyle" in text(call(server, "recall", query="small", project=project, scope="global"))


def test_an_existing_entry_is_overwritten_where_it_is(home, mkdir, memories):
    shop = mkdir("code/shop")
    own = memories(shop, "deploy_steps", store="mnemo")  # saved before Claude Code was installed
    mkdir(".claude")
    args = {"name": "deploy_steps", "description": "new steps", "type": "project", "body": "b", "project": str(shop)}
    server = build("codex")
    assert text(call(server, "remember", **args)) == str(own / "deploy_steps.md")
    assert text(call(server, "recall", query="deploy", project=str(shop))).count("deploy_steps  [") == 1


def test_replies_follow_a_language_set_after_the_server_started(home, mkdir, config_toml):
    server = build("codex")
    config_toml('language = "zh"')
    assert text(call(server, "recall", query="nothing", project=str(mkdir("code/shop")))) == "没有匹配的记忆。"


def test_a_busy_index_is_explained(home, mkdir, monkeypatch):
    ticks = iter(range(100))
    monkeypatch.setattr(store, "_mtime", lambda path: next(ticks))  # MEMORY.md changes on every look
    args = {"name": "api_auth", "description": "d", "type": "project", "body": "b", "project": str(mkdir("code/shop"))}
    result = call(build("codex"), "remember", **args)
    assert result.is_error and "save the entry again" in text(result)


def test_bad_input_comes_back_as_a_tool_error(home, mkdir, memories):
    shop = mkdir("code/shop")
    known = memories(shop, "deploy_steps")
    (known / "MEMORY.md").write_text("- [deploy_steps](deploy_steps.md) — kept\n")
    tmp_store = memories(Path("/tmp"), "user_workstyle")
    (home / "secret.md").write_text("top secret")
    server = build("codex")
    for tool, args, reason in [
        ("read", {"path": str(home / "secret.md")}, "not a memory file"),
        ("read", {"path": str(tmp_store / "user_workstyle.md")}, "not a memory file"),
        ("read", {"name": "../secret", "project": str(shop)}, "[a-z0-9_-]"),
        ("recall", {"query": "x", "project": str(home)}, "not a project"),
        ("recall", {"query": "x", "project": str(shop), "scope": "everything"}, "unknown scope"),
        ("read", {"path": str(known / "gone.md")}, "no such memory file"),
        ("remember", {"name": "n", "description": "d", "type": "project", "body": "", "project": str(shop), "scope": "team"}, "unknown scope"),
        ("remember", {"name": "Bad Name", "description": "d", "type": "project", "body": "", "project": str(shop)}, "name must match"),
        ("remember", {"name": "memory", "description": "d", "type": "project", "body": "", "project": str(shop)}, "reserved"),
    ]:
        result = call(server, tool, **args)
        assert result.is_error and reason in text(result), (tool, args, text(result))
        assert "top secret" not in text(result)


def test_mnemo_serve_over_stdio(home):
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "mnemo.cli", "serve", "--agent", "codex"], env=dict(os.environ)
    )
    assert sorted(tool.name for tool in list_tools(params)) == TOOLS
