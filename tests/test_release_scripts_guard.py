"""The shell release scripts stop at the guard before anything else."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the release scripts are Linux only"
)


@pytest.fixture
def feature_repo(tmp_path):
    """A repository on a branch other than main with a copy of packaging."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "feature", str(repo)], check=True)
    shutil.copytree(PACKAGING, repo / "packaging")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-C",
            str(repo),
            "commit",
            "-m",
            "first",
        ],
        check=True,
        capture_output=True,
    )
    return repo


@pytest.mark.parametrize("script", ["release.sh", "publish_apt.sh"])
def test_script_stops_outside_main(feature_repo, script):
    result = subprocess.run(
        ["bash", str(feature_repo / "packaging" / script), "1.2.3", "n.json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 1
    assert "STOP: the branch is 'feature'" in result.stderr
