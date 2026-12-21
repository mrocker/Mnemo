import asyncio
import os
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from mnemo.server import build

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


def test_bad_input_comes_back_as_a_tool_error(home, mkdir):
    shop = mkdir("code/shop")
    (home / "secret.md").write_text("top secret")
    server = build("codex")
    for tool, args, reason in [
        ("read", {"path": str(home / "secret.md")}, "not a memory file"),
        ("read", {"name": "../secret", "project": str(shop)}, "[a-z0-9_-]"),
        ("recall", {"query": "x", "project": str(home)}, "not a project"),
        ("recall", {"query": "x", "project": str(shop), "scope": "everything"}, "unknown scope"),
        ("remember", {"name": "Bad Name", "description": "d", "type": "project", "body": "", "project": str(shop)}, "name must match"),
    ]:
        result = call(server, tool, **args)
        assert result.is_error and reason in text(result), (tool, args, text(result))
        assert "top secret" not in text(result)


def test_mnemo_serve_over_stdio(home):
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "mnemo.cli", "serve", "--agent", "codex"], env=dict(os.environ)
    )
    assert sorted(tool.name for tool in list_tools(params)) == TOOLS
