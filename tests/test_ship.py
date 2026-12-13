"""Tests of `packaging/ship.sh` and `full_test.sh` on throwaway repositories.

`release.sh` and `uv` are replaced by stubs; nothing leaves the machine.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the release scripts are Linux only"
)
VERSION = "1.2.3"
STUB_RELEASE = '#!/usr/bin/env bash\necho "$@" >"$STUB_LOG"\n'


def _git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


def _write(path, text, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode:
        path.chmod(mode)


class Release:
    """A main folder with `develop` one commit ahead of `main`."""

    def __init__(self, tmp_path):
        self.work = tmp_path / "work"
        self.origin = tmp_path / "origin.git"
        self.state = tmp_path / "state"
        self.log = tmp_path / "release.log"
        notes = self.state / f"notes-{VERSION}.json"
        _write(notes, "{}")
        _git(tmp_path, "init", "--bare", "-b", "main", str(self.origin))
        _git(tmp_path, "clone", str(self.origin), str(self.work))
        _git(self.work, "config", "user.name", "t")
        _git(self.work, "config", "user.email", "t@example.com")
        _git(self.work, "checkout", "-b", "main")
        packaging = self.work / "packaging"
        packaging.mkdir()
        for name in ("ship.sh", "full_test.sh", "lib.sh", "release_guard.py"):
            shutil.copy(PACKAGING / name, packaging / name)
        _write(packaging / "release.sh", STUB_RELEASE, 0o755)
        self.commit("first")
        _git(self.work, "push", "-u", "origin", "main")
        _git(self.work, "checkout", "-b", "develop")
        _write(
            self.work / "pyproject.toml",
            f'[project]\nversion = "{VERSION}"\n',
        )
        _write(
            self.work / "measure_twice" / "__init__.py",
            f'__version__ = "{VERSION}"\n',
        )
        self.commit("version")
        self.record(_git(self.work, "rev-parse", "develop"))
        _git(self.work, "checkout", "main")

    def commit(self, message):
        _git(self.work, "add", "-A")
        _git(self.work, "commit", "-m", message)

    def record(self, commit):
        _write(self.state / "tested-develop", commit + "\n")

    def env(self, **more):
        return {
            **os.environ,
            "MEASURE_TWICE_STATE": str(self.state),
            "STUB_LOG": str(self.log),
            **more,
        }

    def run(self, script, *args, answer="y\n", **env):
        return subprocess.run(
            ["bash", str(self.work / "packaging" / script), *args],
            input=answer,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env(**env),
        )

    def ship(self, answer="y\n", version=VERSION):
        return self.run("ship.sh", version, answer=answer)

    def origin_refs(self):
        return _git(self.origin, "for-each-ref", "--format=%(refname)")


@pytest.fixture
def release(tmp_path):
    return Release(tmp_path)


def _stops(release, result, reason):
    assert result.returncode == 1, result.stderr
    assert f"STOP: {reason}" in result.stderr
    assert "refs/tags" not in release.origin_refs()
    assert not release.log.exists()


def test_ship_pushes_merges_tags_and_releases(release):
    result = release.ship()
    assert result.returncode == 0, result.stderr
    develop = _git(release.work, "rev-parse", "develop")
    for ref in ("main", "develop", f"v{VERSION}"):
        assert _git(release.origin, "rev-parse", ref) == develop
    args = release.log.read_text(encoding="utf-8").split()
    assert args == [VERSION, str(release.state / f"notes-{VERSION}.json")]


def test_ships_when_develop_is_merged_already(release):
    _git(release.work, "merge", "--ff-only", "develop")
    _git(release.work, "push", "origin", "main", "develop")
    result = release.ship()
    assert result.returncode == 0, result.stderr
    assert "0 commits" in result.stdout
    assert f"refs/tags/v{VERSION}" in release.origin_refs()
    assert release.log.exists()


def test_no_answer_changes_nothing(release):
    before = _git(release.work, "rev-parse", "main")
    _stops(release, release.ship(answer="\n"), "not confirmed")
    assert _git(release.work, "rev-parse", "main") == before
    assert "develop" not in release.origin_refs()


def test_stops_without_a_full_run_of_the_develop_head(release):
    release.record("0" * 40)
    _stops(release, release.ship(), "no full test run for")


def test_stops_on_another_version(release):
    _stops(release, release.ship(version="9.9.9"), "the version in pyproject")


def test_stops_when_the_tag_exists(release):
    _git(release.work, "tag", f"v{VERSION}")
    result = release.ship()
    assert result.returncode == 1
    assert "exists already" in result.stderr


def test_stops_when_main_has_its_own_commit(release):
    _write(release.work / "fix.txt", "urgent")
    release.commit("urgent")
    _git(release.work, "push", "origin", "main")
    _stops(release, release.ship(), "develop is not a descendant of main")


def test_stops_without_the_notes(release):
    (release.state / f"notes-{VERSION}.json").unlink()
    _stops(release, release.ship(), "no notes file")


def test_guard_runs_first(release):
    _write(release.work / "junk.txt", "x")
    _stops(release, release.ship(), "there are uncommitted changes")


@pytest.mark.parametrize(("code", "recorded"), [(0, True), (1, False)])
def test_full_test_records_only_a_passed_run(
    release, tmp_path, code, recorded
):
    _git(release.work, "checkout", "develop")
    (release.state / "tested-develop").unlink()
    stub = tmp_path / "bin" / "uv"
    _write(stub, f"#!/usr/bin/env bash\nexit {code}\n", 0o755)
    result = release.run(
        "full_test.sh", PATH=f"{stub.parent}{os.pathsep}{os.environ['PATH']}"
    )
    assert result.returncode == code, result.stderr
    assert (release.state / "tested-develop").exists() == recorded
