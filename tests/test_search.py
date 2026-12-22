import os

from mnemo import cli
from mnemo.search import GLOBAL_TYPES, format_hits, recall
from mnemo.store import load, parse_frontmatter


def test_frontmatter_type_in_either_place(mkdir, memories):
    store = memories(mkdir("code/shop"), "data_fix_location", "user_workstyle")
    nested, top = load(store / "data_fix_location.md"), load(store / "user_workstyle.md")
    assert (nested.type, nested.agent) == ("feedback", "codex")
    assert top.type == "user"
    assert (top.name, top.title) == ("user_workstyle", "Work style")
    assert top.description == "How alice likes to work: small PRs, tests first"


def test_no_frontmatter():
    text = "Staging is reset every Monday.\n"
    assert parse_frontmatter(text) == ({}, text)


def test_ranking(mkdir, memories):
    store = memories(mkdir("code/shop"), "data_fix_location", "deploy_steps", "user_workstyle", "no_frontmatter")
    hits = recall("deploy", [store])
    assert [(s, e.name) for s, e in hits] == [(4, "deploy_steps"), (1, "data_fix_location")]


def test_ties_go_to_the_newest(tmp_path):
    for name, mtime in (("old", 1_000), ("new", 2_000)):
        (tmp_path / f"{name}.md").write_text("same words\n")
        os.utime(tmp_path / f"{name}.md", (mtime, mtime))
    assert [e.name for _, e in recall("words", [tmp_path])] == ["new", "old"]


def test_index_and_archive_are_skipped(tmp_path):
    (tmp_path / "MEMORY.md").write_text("- [kept](kept.md) — words\n")
    (tmp_path / "_archive").mkdir()
    (tmp_path / "_archive" / "old.md").write_text("words\n")
    (tmp_path / "kept.md").write_text("words\n")
    assert [e.name for _, e in recall("words", [tmp_path])] == ["kept"]


def test_frontmatter_title_and_non_ascii_keywords(mkdir, memories):
    store = memories(mkdir("code/shop"), "zh_note")
    assert [s for s, _ in recall("payment", [store])] == [3]
    assert [s for s, _ in recall("幂等", [store])] == [2]


def test_global_types_filter(mkdir, memories):
    store = memories(mkdir("code/shop"), "data_fix_location", "user_workstyle", "deploy_steps")
    assert {e.name for _, e in recall("s", [store], GLOBAL_TYPES)} == {"data_fix_location", "user_workstyle"}


def test_limit(tmp_path):
    for i in range(25):
        (tmp_path / f"m{i}.md").write_text("words\n")
    assert len(recall("words", [tmp_path])) == 20


def test_format_hits(mkdir, memories):
    store = memories(mkdir("code/shop"), "data_fix_location")
    out = format_hits(recall("migrations", [store]), "en")
    assert out.startswith("  3  data_fix_location  [feedback]  data_fix scripts go in")
    assert "\n     codex · " in out and out.endswith("data_fix_location.md")
    assert format_hits([], "zh") == "没有匹配的记忆。"


def test_cli_recall(capsys, home, mkdir, memories):
    shop = mkdir("code/shop", "code/shop/.git")
    memories(shop, "deploy_steps")
    assert cli.main(["recall", "deploy", "--project", str(shop)]) == 0
    assert "deploy_steps" in capsys.readouterr().out
    assert cli.main(["recall", "deploy", "--project", str(home)]) == 2
    assert cli.main(["recall", "deploy", "--project", str(home), "--scope", "all"]) == 0
    assert "deploy_steps" in capsys.readouterr().out
