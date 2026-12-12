# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Make the ``.deb`` package of Measure Twice from the built program folder.

Run after ``packaging/build.py``, on Linux with ``dpkg-deb``::

    python packaging/build_deb.py dist/measure_twice 0.1.5 dist

The package puts the program folder to ``/opt/measure-twice``, the command to
``/usr/bin/measure-twice``, the menu entry and the icon to ``/usr/share``. The
file :data:`PACKAGE_FILE` in the program folder tells the program that the
package manager installs and updates it. The data of the user is not in the
package: removing the package leaves it. The result is
``measure-twice_<version>_amd64.deb`` in the output folder; its path is printed.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Name of the package, of the command and of the menu entry.
PACKAGE = "measure-twice"
#: Title in the menu.
TITLE = "Measure Twice"
# : The program folder and the program file inside it, as
# ``packaging/build.py`` makes them.
PROGRAM = "measure_twice"
INSTALL_DIR = f"/opt/{PACKAGE}"
#: The icon inside the program folder.
ICON = f"_internal/{PROGRAM}/data/icon.svg"
#: Written to the program folder; the program reads it
#: (``measure_twice.update.install.PACKAGE_FILE``).
PACKAGE_FILE = "package.txt"
PACKAGE_MARK = "deb"
ARCHITECTURE = "amd64"
MAINTAINER = "VATelse <noreply@vatelse.eu>"
HOMEPAGE = "https://vatelse.eu"
#: System libraries the build takes from the system (found by ``ldd`` of the Qt
# : libraries and of the xcb and wayland plugins). ``a | b``: the name before
# and : after the 64-bit time rename of Debian 13 and Ubuntu 24.04.
DEPENDS = (
    "libglib2.0-0t64 | libglib2.0-0",
    "libpng16-16t64 | libpng16-16",
    "libegl1",
    "libgl1",
    "libfontconfig1",
    "libfreetype6",
    "libdbus-1-3",
    "libx11-6",
    "libx11-xcb1",
    "libxkbcommon0",
    "libxkbcommon-x11-0",
    "libxcb1",
    "libxcb-cursor0",
    "libxcb-icccm4",
    "libxcb-image0",
    "libxcb-keysyms1",
    "libxcb-randr0",
    "libxcb-render-util0",
    "libxcb-shape0",
    "libxcb-xfixes0",
    "libxcb-xkb1",
    "libwayland-client0",
    "libwayland-cursor0",
    "libwayland-egl1",
)
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


def deb_name(version: str) -> str:
    """Name of the package file.

    :param version: ``1.2.3``.
    :rtype: str
    """
    return f"{PACKAGE}_{version}_{ARCHITECTURE}.deb"


def summary(root: Path = ROOT) -> str:
    """The one-line description of the project, from ``pyproject.toml``.

    :param root: the project folder.
    :rtype: str
    """
    with open(root / "pyproject.toml", "rb") as file:
        return tomllib.load(file)["project"]["description"]


def desktop_entry() -> str:
    """The menu entry.

    :rtype: str
    """
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={TITLE}",
        f"Comment={summary()}",
        f"Exec={INSTALL_DIR}/{PROGRAM}",
        f"Icon={PACKAGE}",
        f"StartupWMClass={PROGRAM}",
        "Terminal=false",
        "Categories=Office;",
    ]
    return "\n".join(lines) + "\n"


def control(version: str, installed_size: int) -> str:
    """The control file of the package.

    :param version: ``1.2.3``.
    :param installed_size: size of the files in KiB.
    :rtype: str
    """
    lines = [
        f"Package: {PACKAGE}",
        f"Version: {version}",
        f"Architecture: {ARCHITECTURE}",
        f"Maintainer: {MAINTAINER}",
        f"Installed-Size: {installed_size}",
        f"Depends: {', '.join(DEPENDS)}",
        "Section: misc",
        "Priority: optional",
        f"Homepage: {HOMEPAGE}",
        f"Description: {TITLE}: {summary()}",
    ]
    return "\n".join(lines) + "\n"


def _size_kib(folder: Path) -> int:
    """Size of the files under a folder in KiB, rounded up.

    :param folder: the folder.
    :rtype: int
    """
    total = 0
    for path in folder.rglob("*"):
        if path.is_file() and not path.is_symlink():
            total += path.stat().st_size
    return (total + 1023) // 1024


def fill_root(source: Path, root: Path) -> None:
    """Lay out the files of the package under a folder.

    :param source: the built program folder.
    :param root: the folder that stands for ``/``.
    """
    program = root / INSTALL_DIR.lstrip("/")
    shutil.copytree(source, program, symlinks=True)
    (program / PACKAGE_FILE).write_text(PACKAGE_MARK + "\n", encoding="utf-8")
    bin_dir = root / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / PACKAGE).symlink_to(f"{INSTALL_DIR}/{PROGRAM}")
    applications = root / "usr" / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / f"{PACKAGE}.desktop").write_text(
        desktop_entry(), encoding="utf-8", newline="\n"
    )
    icons = root / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
    icons.mkdir(parents=True)
    shutil.copyfile(source / ICON, icons / f"{PACKAGE}.svg")
    _normalize_modes(root)


def _normalize_modes(root: Path) -> None:
    """Make the files writable by the owner only, whatever the umask of the
    build.

    :param root: the folder that stands for ``/``.
    """
    for path in [root, *root.rglob("*")]:
        if path.is_symlink():
            continue
        mode = path.stat().st_mode & 0o7777
        mode &= ~0o022
        if path.is_dir() or mode & 0o100:
            mode |= 0o755
        else:
            mode |= 0o644
        path.chmod(mode)


def build(source: Path, version: str, out: Path) -> Path:
    """Make the package.

    :param source: the built program folder.
    :param version: ``1.2.3``.
    :param out: folder of the package file; created when absent.
    :return: the package file.
    :rtype: Path
    :raises ValueError: for a wrong version or a folder without the program.
    """
    if not _VERSION.fullmatch(version):
        raise ValueError(f"The version {version} is not of the form 1.2.3.")
    if not (source / PROGRAM).is_file():
        raise ValueError(f"The program file {source / PROGRAM} is not found.")
    if not (source / ICON).is_file():
        raise ValueError(f"The icon {source / ICON} is not found.")
    out.mkdir(parents=True, exist_ok=True)
    deb = out / deb_name(version)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "root"
        fill_root(source, root)
        size = _size_kib(root)
        debian = root / "DEBIAN"
        debian.mkdir()
        (debian / "control").write_text(
            control(version, size), encoding="utf-8", newline="\n"
        )
        # Files owned by root whoever builds; xz keeps the package smaller than
        # gzip.
        subprocess.run(
            [
                "dpkg-deb",
                "--root-owner-group",
                "-Zxz",
                "--build",
                str(root),
                str(deb),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    return deb


def main(argv: list[str] | None = None) -> int:
    """Command line: make the package and print its path.

    :param argv: arguments; those of the command line if not given.
    :rtype: int
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="the built program folder")
    parser.add_argument("version", help="version, 1.2.3")
    parser.add_argument("out", type=Path, help="folder of the package file")
    options = parser.parse_args(argv)
    try:
        deb = build(options.source, options.version, options.out)
    except ValueError as error:
        parser.error(str(error))
    print(deb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
