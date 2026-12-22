from pathlib import Path

import pytest

from mnemo import config
from mnemo.project import ProjectError, resolve, scope_dirs, slug, store_dirs


def test_slug_matches_claude_code():
    assert slug(Path("/Users/alice.b/code/my_app")) == "-Users-alice-b-code-my-app"


def test_git_root_is_the_project(mkdir):
    shop = mkdir("code/shop", "code/shop/.git", "code/shop/src/api")
    assert resolve(str(shop / "src/api"), config.load()) == shop


def test_subproject_with_its_own_memories(mkdir, memories):
    mono = mkdir("code/mono", "code/mono/.git", "code/mono/app/src", "code/mono/lib")
    memories(mono / "app", "deploy_steps")
    assert resolve(str(mono / "app/src"), config.load()) == mono / "app"
    assert resolve(str(mono / "lib"), config.load()) == mono


def test_root_child_caps_the_walk(home, mkdir, memories, config_toml):
    config_toml('roots = ["~/code"]')
    src = mkdir("code/shop/src")  # not a git repo
    memories(home / "code", "deploy_steps")  # a store at the root itself must never be picked up
    assert resolve(str(src), config.load()) == src.parent


def test_git_repo_at_home_does_not_count(mkdir):
    mkdir(".git")  # a dotfiles repo
    notes = mkdir("notes/x")
    assert resolve(str(notes), config.load()) == notes


def test_home_roots_and_above_are_never_projects(home, mkdir, config_toml):
    config_toml('roots = ["~/code"]')
    mkdir("code")
    cfg = config.load()
    for path in (home, home / "code", home.parent, Path("/")):
        with pytest.raises(ProjectError, match="not a project"):
            resolve(str(path), cfg)


def test_folders_in_a_temp_directory_are_not_projects(home, tmp_path):
    # pytest's tmp_path is inside the system temp directory; the fake $HOME is too, which keeps it usable
    scratch = tmp_path / "scratchpad" / "judge-1"
    (scratch / ".git").mkdir(parents=True)
    with pytest.raises(ProjectError, match="temporary directory"):
        resolve(str(scratch), config.load())
    shop = home / "code/shop"
    shop.mkdir(parents=True)
    assert resolve(str(shop), config.load()) == shop


def test_a_symlinked_project_has_one_slug_by_name_or_path(home, mkdir, config_toml):
    config_toml('roots = ["~/code"]')
    real = mkdir("elsewhere/shop", "code")
    (home / "code/shop").symlink_to(real)
    assert resolve("shop", config.load()) == resolve(str(home / "code/shop"), config.load()) == real


def test_bare_name_lookup(mkdir, config_toml):
    shop = mkdir("code/shop")
    with pytest.raises(ProjectError, match="pass a path"):
        resolve("shop", config.load())
    config_toml('roots = ["~/code"]')
    cfg = config.load()
    assert resolve("SHOP", cfg) == shop
    with pytest.raises(ProjectError, match="did you mean: shop"):
        resolve("shp", cfg)


def test_missing_directory(home):
    with pytest.raises(ProjectError, match="not a directory"):
        resolve(str(home / "nope"), config.load())


def test_store_dirs_reads_both_locations(mkdir, memories):
    shop = mkdir("code/shop")
    claude = memories(shop, "deploy_steps")
    own = memories(shop, "zh_note", store="mnemo")
    assert store_dirs(shop) == [claude, own]


def test_scope_all_skips_home_roots_and_temp_folders(home, mkdir, memories, config_toml):
    config_toml('roots = ["~/code"]\nextra_sources = ["~/agent-memory"]')
    extra = mkdir("agent-memory")
    shop_store = memories(mkdir("code/shop"), "deploy_steps")
    memories(home, "user_workstyle")
    memories(home / "code", "user_workstyle")
    memories(Path("/tmp"), "user_workstyle")
    memories(Path("/tmp").resolve(), "user_workstyle")
    memories(home.parent / "scratch", "user_workstyle")  # a session in a temp folder, outside $HOME
    for project in ("~/code/shop", "~", str(home.parent / "scratch")):  # project doesn't matter for scope=all
        assert scope_dirs("all", project, config.load()) == [shop_store, extra]
