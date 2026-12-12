# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Write ``latest.json`` of a release from the notes and the GitHub assets.

Run from the main folder after the GitHub release ``v<version>`` is made by the
Build workflow (needs the ``gh`` program, logged in)::

    python3 -I packaging/make_latest.py <version> \\
        --notes notes.json --out latest.json

The notes file is the input: a JSON object of release notes by language. The
sizes and hashes are the ones GitHub reports for the assets, so the description
matches what the users download. Sign the result with ``sign_latest.py``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from release_guard import (  # noqa: E402 (after sys.path)
    ReleaseGuardError,
    check_release_tree,
)

ROOT = Path(__file__).resolve().parent.parent
REPO = "tsibul/process_paths"
FORMAT = 1


def asset_names(version: str) -> dict[str, str]:
    """Name the release assets by platform.

    :param version: the version, ``1.2.3``.
    :return: the asset file name for each platform key.
    :rtype: dict[str, str]
    """
    return {
        "linux-x86_64": f"measure-twice_{version}_amd64.deb",
        "windows-x86_64": (
            f"measure_twice-{version}-windows-x86_64-setup.exe"
        ),
    }


def read_release(tag: str) -> dict:
    """Read the GitHub release of a tag.

    :param tag: the tag, ``v1.2.3``.
    :return: the release as GitHub gives it.
    :rtype: dict
    :raises subprocess.CalledProcessError: when ``gh`` fails.
    """
    result = subprocess.run(
        ["gh", "api", f"repos/{REPO}/releases/tags/{tag}"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(result.stdout)


def build_latest(
    version: str, release: dict, notes: dict, today: datetime.date
) -> dict:
    """Make the description of a release.

    :param version: the version, ``1.2.3``.
    :param release: the GitHub release of the tag ``v<version>``.
    :param notes: the release notes by language.
    :param today: the release date.
    :return: the content of ``latest.json``.
    :rtype: dict
    :raises KeyError: with the file name, when an asset is missing.
    """
    tag = f"v{version}"
    assets = {asset["name"]: asset for asset in release["assets"]}
    files = {}
    for key, name in asset_names(version).items():
        if name not in assets:
            raise KeyError(f"no {name} in the release {tag}")
        asset = assets[name]
        if not asset.get("digest"):
            raise KeyError(f"{name} of the release {tag} has no digest")
        files[key] = {
            "url": f"https://github.com/{REPO}/releases/download/{tag}/{name}",
            "sha256": asset["digest"].removeprefix("sha256:"),
            "size": asset["size"],
        }
    return {
        "format": FORMAT,
        "version": version,
        "date": today.isoformat(),
        "notes": notes,
        "files": files,
    }


def main(argv: list[str]) -> int:
    """Write the description given on the command line.

    :param argv: the arguments after the script name.
    :return: the exit code.
    :rtype: int
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", help="the version, 1.2.3")
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--assets",
        action="store_true",
        help="only print '<platform> <asset name>' lines and stop",
    )
    try:
        check_release_tree(ROOT)
    except ReleaseGuardError as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    args = parser.parse_args(argv)
    if args.assets:
        for key, name in asset_names(args.version).items():
            print(key, name)
        return 0
    if args.notes is None or args.out is None:
        parser.error("--notes and --out are required")
    try:
        notes = json.loads(args.notes.read_text(encoding="utf-8"))
        latest = build_latest(
            args.version,
            read_release(f"v{args.version}"),
            notes,
            datetime.date.today(),
        )
        text = json.dumps(latest, ensure_ascii=False, indent=2) + "\n"
        args.out.write_text(text, encoding="utf-8")
    except KeyError as error:
        print(f"STOP: {error.args[0]}", file=sys.stderr)
        return 1
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    print(f"written {args.out} for v{args.version}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
