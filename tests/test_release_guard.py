"""Tests of `packaging/release_guard.py` on real throwaway repositories."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parent.parent / "packaging" / "release_guard.py"
)


@pytest.fixture(scope="module")
def guard():
    # Loaded by path: the name `packaging` is taken by the library of the same
    # name.
    spec = importlib.util.spec_from_file_location(
        "measure_twice_guard", SCRIPT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(root, *args):
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-C",
            str(root),
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    """A clone on `main` at the same commit as its `origin/main`."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    work = tmp_path / "work"
    _git(tmp_path, "clone", str(origin), str(work))
    _git(work, "checkout", "-b", "main")
    (work / "a.txt").write_text("a", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "first")
    _git(work, "push", "-u", "origin", "main")
    return work


def test_clean_main_folder_passes(guard, repo):
    guard.check_release_tree(repo)


def test_other_branch_stops(guard, repo):
    _git(repo, "checkout", "-b", "develop")
    with pytest.raises(guard.ReleaseGuardError, match="'develop'"):
        guard.check_release_tree(repo)


def test_worktree_stops(guard, repo, tmp_path):
    _git(repo, "branch", "other")
    other = tmp_path / "other"
    _git(repo, "worktree", "add", str(other), "other")
    with pytest.raises(guard.ReleaseGuardError, match="worktree"):
        guard.check_release_tree(other)


def test_commit_not_pushed_stops(guard, repo):
    (repo / "b.txt").write_text("b", encoding="utf-8")
    _git(repo, "add", "b.txt")
    _git(repo, "commit", "-m", "second")
    with pytest.raises(guard.ReleaseGuardError, match="origin/main"):
        guard.check_release_tree(repo)


def test_uncommitted_change_stops(guard, repo):
    (repo / "a.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(guard.ReleaseGuardError, match="uncommitted"):
        guard.check_release_tree(repo)
