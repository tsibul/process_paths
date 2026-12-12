# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""The check every publishing script runs before it starts.

A release goes out only from the main folder of the repository, on the branch
``main``, at the same commit as ``origin/main``, with nothing uncommitted. Any
other state stops the script with a message that says what to fix.

From Python::

    from release_guard import ReleaseGuardError, check_release_tree

From a shell script (exit code 1 stops it, the message is on stderr)::

    python3 "$here/release_guard.py" || exit 1
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BRANCH = "main"
REMOTE_REF = "origin/main"


class ReleaseGuardError(Exception):
    """The tree is not fit for a release; the message says why."""


def _git(root: Path, *args: str) -> str:
    """Run git in ``root`` and return its output without the final newline.

    :param root: the folder to run in.
    :param args: the git arguments.
    :return: the output.
    :rtype: str
    :raises ReleaseGuardError: when git fails.
    """
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise ReleaseGuardError(
            f"git {' '.join(args)} failed: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def check_release_tree(root: Path, fetch: bool = True) -> None:
    """Check that ``root`` is the main folder of a clean, published ``main``.

    :param root: any folder inside the repository.
    :param fetch: read ``origin/main`` from the remote first (no push).
    :raises ReleaseGuardError: with the reason, when a rule is broken.
    """
    git_dir = Path(_git(root, "rev-parse", "--absolute-git-dir")).resolve()
    common = _git(root, "rev-parse", "--git-common-dir")
    common_dir = (Path(root) / common).resolve()
    if git_dir != common_dir:
        raise ReleaseGuardError(
            "this is a worktree, not the main folder of the repository; "
            "release from the main folder only"
        )
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if branch != BRANCH:
        raise ReleaseGuardError(
            f"the branch is '{branch}', a release goes from '{BRANCH}'"
        )
    if fetch:
        _git(root, "fetch", "origin", BRANCH)
    if _git(root, "rev-parse", "HEAD") != _git(root, "rev-parse", REMOTE_REF):
        raise ReleaseGuardError(
            f"HEAD differs from {REMOTE_REF}; push or pull '{BRANCH}' first"
        )
    if _git(root, "status", "--porcelain"):
        raise ReleaseGuardError("there are uncommitted changes")


def main() -> int:
    """Check the repository of this file; print STOP and fail when unfit.

    :return: the exit code, 0 when the tree is fit.
    :rtype: int
    """
    try:
        check_release_tree(Path(__file__).resolve().parent)
    except ReleaseGuardError as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
