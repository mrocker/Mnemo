import os
import stat
import subprocess
import sys
import threading

import pytest

from mnemo import cli, config, state, store
from mnemo.project import slug, write_dir
from mnemo.store import atomic_write, load, propose_global, write_entry


def test_write_dir_prefers_claude_when_installed(home, mkdir):
    shop = home / "code/shop"
    assert write_dir(shop) == home / ".mnemo/projects" / slug(shop) / "memory"
    mkdir(".claude")
    assert write_dir(shop) == home / ".claude/projects" / slug(shop) / "memory"


def test_write_entry_round_trip(home):
    store_dir = write_dir(home / "code/shop")
    description = 'Tokens: "bearer" only, never cookies'
    path = write_entry(store_dir, "api_auth", description, "feedback", "Why: CSRF.\n", "codex")
    e = load(path)
    assert (e.name, e.title, e.description, e.type, e.agent) == ("api_auth", "api_auth", description, "feedback", "codex")
    assert e.body == "Why: CSRF.\n"
    assert (store_dir / "MEMORY.md").read_text() == f"- [api_auth](api_auth.md) — {description}\n"


def test_overwrite_replaces_the_index_line(tmp_path, home):
    (tmp_path / "MEMORY.md").write_text("# Index\n- [Deploy steps](deploy_steps.md) — old\n- [Other](other.md) — keep")
    write_entry(tmp_path, "deploy_steps", "new\ndescription", "project", "body", "agy")
    write_entry(tmp_path, "added", "appended", "project", "body", "agy")
    assert (tmp_path / "MEMORY.md").read_text().splitlines() == [
        "# Index",
        "- [deploy_steps](deploy_steps.md) — new description",
        "- [Other](other.md) — keep",
        "- [added](added.md) — appended",
    ]
    assert load(tmp_path / "deploy_steps.md").description == "new description"


def test_index_update_survives_a_concurrent_native_write(tmp_path, home, monkeypatch):
    index = tmp_path / "MEMORY.md"
    index.write_text("- [Old](old.md) — kept\n")
    real_read, raced = store._read, []

    def racing_read(path):
        text = real_read(path)
        if not raced:  # Claude Code appends its own line between Mnemo's read and replace
            raced.append(True)
            with open(path, "a") as f:
                f.write("- [Native](native.md) — written by Claude\n")
            os.utime(path, ns=(1, 1))
        return text

    monkeypatch.setattr(store, "_read", racing_read)
    write_entry(tmp_path, "new_entry", "desc", "project", "body", "codex")
    assert index.read_text().splitlines() == [
        "- [Old](old.md) — kept",
        "- [Native](native.md) — written by Claude",
        "- [new_entry](new_entry.md) — desc",
    ]


def test_same_name_writers_leave_file_and_index_in_step(tmp_path, home, monkeypatch):
    real, rival = store._upsert_index, []

    def slow_index(*args):
        if not rival:  # a second writer of the same entry arrives between the first one's file and index line
            rival.append(threading.Thread(target=write_entry, args=(tmp_path, "deploy", "second", "project", "b", "agy")))
            rival[0].start()
            rival[0].join(0.3)
        real(*args)

    monkeypatch.setattr(store, "_upsert_index", slow_index)
    write_entry(tmp_path, "deploy", "first", "project", "a", "codex")
    rival[0].join()
    saved = load(tmp_path / "deploy.md").description
    assert (tmp_path / "MEMORY.md").read_text() == f"- [deploy](deploy.md) — {saved}\n"


def test_parallel_writers_lose_no_index_lines(tmp_path, home):
    code = (
        "import sys; from pathlib import Path; from mnemo.store import write_entry\n"
        "for i in range(10): write_entry(Path(sys.argv[1]), f'w{sys.argv[2]}_{i}', 'd', 'project', 'b', 'codex')"
    )
    procs = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path), str(n)]) for n in range(6)]
    assert [p.wait() for p in procs] == [0] * 6
    assert len((tmp_path / "MEMORY.md").read_text().splitlines()) == 60


def test_atomic_write_keeps_mode_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "f.md"
    path.write_text("old")
    path.chmod(0o640)
    atomic_write(path, "new")
    assert (path.read_text(), stat.S_IMODE(path.stat().st_mode)) == ("new", 0o640)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(("name", "type"), [("Bad Name", "project"), ("../escape", "project"), ("memory", "project"), ("ok", "note")])
def test_rejects_bad_name_or_type(tmp_path, home, name, type):
    with pytest.raises(ValueError):
        write_entry(tmp_path / "memory", name, "d", type, "b", "codex")
    assert not (tmp_path / "memory").exists()


def test_memory_name_is_reserved_and_keeps_index_intact(tmp_path, home):
    index = tmp_path / "MEMORY.md"
    index.write_text("- [deploy_steps](deploy_steps.md) — kept\n")
    with pytest.raises(ValueError, match="reserved"):
        write_entry(tmp_path, "memory", "would wipe index", "project", "b", "codex")
    assert index.read_text() == "- [deploy_steps](deploy_steps.md) — kept\n"


def test_propose_global_appends_to_the_inbox(home):
    propose_global("small_prs", "Prefer small PRs", "feedback", "Why: easier review.", "codex")
    propose_global("tests_first", "Tests first", "feedback", "Why: fewer regressions.", "agy")
    headers = [line.split()[1] for line in (home / ".mnemo/global.inbox.md").read_text().splitlines() if line.startswith("## ")]
    assert headers == ["small_prs", "tests_first"]


def test_state_is_rewritten_whole(mkdir):
    shop, cfg = mkdir("code/shop"), config.load()
    assert state.get(shop, cfg) == "No handoff yet."
    state.update(shop, "codex", cfg, doing="auth", stopped_at="tests red", next="fix", open_questions="cookies?")
    text = state.update(shop, "agy", cfg, doing="auth", stopped_at="tests green", next="ship", open_questions="")
    assert state.get(shop, cfg) == text
    assert "agent: agy" in text and "cookies?" not in text and text.endswith("## Open questions\n")


def test_state_needs_all_four_fields(mkdir):
    with pytest.raises(ValueError, match="exactly these fields"):
        state.update(mkdir("code/shop"), "codex", config.load(), doing="auth")


def test_state_headings_follow_the_locale(mkdir, monkeypatch, config_toml):
    shop, empty = mkdir("code/shop"), dict.fromkeys(state.FIELDS, "")
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    assert "## 停在哪" in state.update(shop, "codex", config.load(), **empty)
    monkeypatch.setenv("LC_ALL", "C")  # LC_ALL wins over LANG
    assert "## Stopped at" in state.update(shop, "codex", config.load(), **empty)
    config_toml('language = "zh"')  # config.toml wins over the environment
    assert "## 停在哪" in state.update(shop, "codex", config.load(), **empty)


def test_cli_state(capsys, mkdir):
    shop = mkdir("code/shop")
    assert cli.main(["state", "--project", str(shop), "--agent", "codex", "--doing", "auth"]) == 0
    capsys.readouterr()
    assert cli.main(["state", "--project", str(shop)]) == 0
    out = capsys.readouterr().out
    assert "agent: codex" in out and "## Doing\nauth\n" in out


def test_atomic_write_goes_through_a_symlink(tmp_path):
    target, link = tmp_path / "dotfiles/AGENTS.md", tmp_path / "AGENTS.md"
    target.parent.mkdir()
    target.write_text("old")
    link.symlink_to(target)
    atomic_write(link, "new")
    assert link.is_symlink() and target.read_text() == "new"
