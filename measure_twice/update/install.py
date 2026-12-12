"""Installing a downloaded update.

On Windows the update file is the installer: it is started and the program
closes. On Linux it is the archive of the program folder ``measure_twice``: it
is unpacked beside the program folder into ``<folder>.new``, then ``<folder>``
becomes ``<folder>.old`` and the unpacked folder takes its place; a failed
rename is renamed back. ``<folder>.old`` is removed at the next start. A
program run from the sources is not updated, nor one installed from a ``.deb``
package: the package manager updates it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tarfile
import zlib
from pathlib import Path, PurePosixPath

from measure_twice.update.errors import UpdateError

PROGRAM_NAME = (
    "measure_twice"  # the program folder in the archive and the program file
)
NEW_SUFFIX = ".new"
OLD_SUFFIX = ".old"
#: File in the program folder of a program installed from the ``.deb`` package
#: (``packaging/build_deb.py``); the package manager updates such a program.
PACKAGE_FILE = "package.txt"


def program_dir() -> Path | None:
    """The folder of the built program.

    :return: the folder; ``None`` for a program run from the sources.
    :rtype: Path | None
    """
    if not getattr(sys, "frozen", False):
        return None
    return Path(sys.executable).resolve().parent


def installed_by_package(folder: Path | None) -> bool:
    """Whether the program was installed from a package, so that the package
    manager, not the program, updates it.

    :param folder: the program folder, or ``None``.
    :rtype: bool
    """
    return folder is not None and (Path(folder) / PACKAGE_FILE).is_file()


def _beside(folder: Path, suffix: str) -> Path:
    """A folder beside the program folder.

    :param folder: the program folder.
    :param suffix: :data:`NEW_SUFFIX` or :data:`OLD_SUFFIX`.
    :return: the folder.
    :rtype: Path
    """
    return folder.with_name(folder.name + suffix)


def _remove_tree(folder: Path) -> None:
    """Remove a folder with everything in it; a missing one is nothing to do.

    :param folder: the folder.
    :raises UpdateError: ``disk`` if it cannot be removed.
    """
    try:
        if folder.is_symlink() or folder.is_file():
            folder.unlink()
        elif folder.exists():
            shutil.rmtree(folder)
    except OSError as error:
        raise UpdateError(
            "disk", f"cannot remove {folder}: {error}"
        ) from error


def _clean(folder: Path) -> None:
    """Remove a folder left by an attempt, as far as possible; what is left
    stays.

    :param folder: the folder.
    """
    try:
        _remove_tree(folder)
    except UpdateError:
        pass


def remove_old(folder: Path | None) -> None:
    """Remove the folder of the program before the update, if it is left.

    :param folder: the program folder, or ``None``.
    """
    if folder is not None:
        _clean(_beside(folder, OLD_SUFFIX))


def _extract(archive: Path, target: Path) -> None:
    """Unpack a ``tar.gz`` into a new folder, refusing anything that leads
    outside it.

    :param archive: the archive.
    :param target: the folder; created.
    :raises UpdateError: ``archive`` for a broken archive or a path out of the
        folder.
    """
    target.mkdir(parents=True)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                path = PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise UpdateError(
                        "archive", f"path outside the folder {member.name!r}"
                    )
            tar.extractall(target, filter="data")
    except (tarfile.TarError, OSError, EOFError, zlib.error) as error:
        raise UpdateError("archive", str(error)) from error


def prepare(archive: Path, folder: Path) -> Path:
    """Unpack the downloaded archive beside the program folder and check it.

    A folder left by an earlier attempt is removed first; on a failure the
    unpacked folder is removed and the program stays as it is.

    :param archive: the checked archive.
    :param folder: the program folder.
    :return: the unpacked program folder.
    :rtype: Path
    :raises UpdateError: ``archive``, or ``content`` when there is no program
        inside.
    """
    target = _beside(folder, NEW_SUFFIX)
    _remove_tree(target)
    try:
        _extract(Path(archive), target)
        if not (target / PROGRAM_NAME / PROGRAM_NAME).is_file():
            raise UpdateError(
                "content", f"no {PROGRAM_NAME}/{PROGRAM_NAME} in the update"
            )
    except BaseException:
        _clean(target)
        raise
    return target / PROGRAM_NAME


def swap(folder: Path) -> None:
    """Put the unpacked program in place of the program folder.

    :param folder: the program folder.
    :raises UpdateError: ``content`` if nothing is unpacked, ``disk`` if the
        folder of the program before cannot be removed, ``swap`` if a rename
        fails.
    """
    unpacked = _beside(folder, NEW_SUFFIX)
    prepared = unpacked / PROGRAM_NAME
    previous = _beside(folder, OLD_SUFFIX)
    if not (prepared / PROGRAM_NAME).is_file():
        raise UpdateError("content", "no unpacked update")
    try:
        _remove_tree(previous)
        try:
            folder.rename(previous)
        except OSError as error:
            raise UpdateError(
                "swap", f"cannot rename {folder}: {error}"
            ) from error
        try:
            prepared.rename(folder)
        except OSError as error:
            try:
                previous.rename(folder)
            except OSError:
                pass  # the program stays in the folder of the program before
            raise UpdateError(
                "swap", f"cannot rename {prepared}: {error}"
            ) from error
    finally:
        _clean(unpacked)


def install(
    path: Path, folder: Path, platform: str = sys.platform
) -> list[str]:
    """Install the downloaded update; the program then closes and starts the
    command.

    :param path: the checked update file.
    :param folder: the program folder.
    :param platform: ``sys.platform``.
    :return: the command to start after the program closes: the installer on
        Windows, the new program on Linux.
    :rtype: list[str]
    :raises UpdateError: ``package`` for a program installed from a package;
        ``archive``, ``content``, ``disk`` or ``swap``.
    """
    if installed_by_package(folder):
        raise UpdateError("package", "the package manager updates the program")
    if platform == "win32":
        return [str(path)]
    prepare(path, folder)
    swap(folder)
    return [str(folder / PROGRAM_NAME)]


def start(command: list[str]) -> None:
    """Start a program apart from this one.

    :param command: the program and its arguments.
    """
    subprocess.Popen(
        command, close_fds=True, start_new_session=sys.platform != "win32"
    )
