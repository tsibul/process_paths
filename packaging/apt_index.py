# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Signed apt index of the Measure Twice package, built on the customer's machine.

Usage::

    python packaging/apt_index.py --key KEY --out FOLDER FILE.deb...

FOLDER gets what the site serves under ``/apt/measure-twice/``:
``dists/stable/Release``, ``InRelease`` and ``Release.gpg`` signed by the key,
the list of packages ``dists/stable/main/binary-amd64/Packages`` (and ``.gz``)
and the public key ``measure-twice.gpg``. The packages themselves are not
copied: each one is listed as ``pool/v<version>/<file>``, which the site
redirects to the asset of the GitHub release ``v<version>``. The index lists
only the packages given, so a release gives the files of that version.

The private key stays in the keyring of the customer: gpg signs with it, and
only the public key is exported; nothing of the private key is read, printed
or copied here. The same layout as the apt index of VATelse, in a folder of
its own.
"""

import argparse
import gzip
import hashlib
import subprocess
import sys
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path

#: Suite and component of the repository, as in the line of the user's
#: sources: ``deb ... https://vatelse.eu/apt/measure-twice stable main``.
SUITE = "stable"
COMPONENT = "main"
ARCHITECTURE = "amd64"
ORIGIN = "Measure Twice"
#: Public key file, beside ``dists`` in the folder of the index.
PUBLIC_KEY_FILE = "measure-twice.gpg"
#: The list of packages, relative to ``dists/<suite>``.
PACKAGES = f"{COMPONENT}/binary-{ARCHITECTURE}/Packages"
#: Piece of a file read at a time for the hashes.
CHUNK = 1024 * 1024


def release_tag(version: str) -> str:
    """Tag of the GitHub release of a version.

    :param version: ``1.2.3``.
    :rtype: str
    """
    return f"v{version}"


def pool_path(version: str, file_name: str) -> str:
    """Path of a package in the index, relative to the folder of the index.

    :param version: version of the package.
    :param file_name: name of the ``.deb`` file, the same as the asset of the
        release.
    :rtype: str
    """
    return f"pool/{release_tag(version)}/{file_name}"


def file_hashes(path: Path) -> tuple[int, str]:
    """Size and SHA-256 of a file.

    :param path: the file.
    :return: size in bytes and the hex digest.
    :rtype: tuple[int, str]
    """
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as file:
        while chunk := file.read(CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def control_text(deb: Path) -> str:
    """The control fields of a package as dpkg writes them.

    :param deb: the ``.deb`` file.
    :rtype: str
    """
    result = subprocess.run(
        ["dpkg-deb", "--field", str(deb)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.rstrip("\n")


def field(control: str, name: str) -> str:
    """Value of a one-line field of the control text.

    :param control: the control text.
    :param name: name of the field.
    :return: the value; empty if there is no such field.
    :rtype: str
    """
    prefix = f"{name}:"
    for line in control.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return ""


def package_stanza(deb: Path) -> str:
    """Entry of a package in the list of packages.

    :param deb: the ``.deb`` file.
    :rtype: str
    """
    control = control_text(deb)
    version = field(control, "Version")
    size, sha256 = file_hashes(deb)
    return "\n".join(
        [
            control,
            f"Filename: {pool_path(version, deb.name)}",
            f"Size: {size}",
            f"SHA256: {sha256}",
        ]
    )


def release_text(lists: dict[str, bytes], date: datetime) -> str:
    """The ``Release`` file of the suite.

    :param lists: path relative to ``dists/<suite>`` to the bytes of the file.
    :param date: time of the index.
    :rtype: str
    """
    lines = [
        f"Origin: {ORIGIN}",
        f"Label: {ORIGIN}",
        f"Suite: {SUITE}",
        f"Codename: {SUITE}",
        f"Date: {format_datetime(date, usegmt=True)}",
        f"Architectures: {ARCHITECTURE}",
        f"Components: {COMPONENT}",
        "SHA256:",
    ]
    for name, data in lists.items():
        digest = hashlib.sha256(data).hexdigest()
        lines.append(f" {digest} {len(data)} {name}")
    return "\n".join(lines) + "\n"


def gpg(key: str, *args: str) -> None:
    """Run gpg with the key of the customer, without questions on the
    terminal; gpg itself asks for the passphrase if the key has one.

    :param key: fingerprint or id of the key.
    :param args: the rest of the command.
    """
    subprocess.run(
        ["gpg", "--batch", "--yes", "--local-user", key, *args], check=True
    )


def export_public_key(key: str, path: Path) -> None:
    """Write the public key, binary, for ``signed-by`` of the user's sources.

    :param key: fingerprint or id of the key.
    :param path: the file to write.
    """
    result = subprocess.run(
        ["gpg", "--batch", "--export", key], check=True, capture_output=True
    )
    if not result.stdout:
        raise SystemExit(f"gpg has no public key {key}.")
    path.write_bytes(result.stdout)


def build_index(
    debs: list[Path], out: Path, key: str, date: datetime | None = None
) -> Path:
    """Write the signed index of the packages to a folder.

    :param debs: the ``.deb`` files of one release.
    :param out: folder of the index; created, and its ``dists`` replaced.
    :param key: fingerprint or id of the signing key.
    :param date: time of the index; now if not given.
    :return: the ``dists/<suite>`` folder.
    :rtype: Path
    """
    stanzas = [package_stanza(deb) for deb in debs]
    packages = ("\n\n".join(stanzas) + "\n").encode("utf-8")
    packages_gz = gzip.compress(packages, mtime=0)
    suite_dir = out / "dists" / SUITE
    list_dir = suite_dir / PACKAGES
    list_dir.parent.mkdir(parents=True, exist_ok=True)
    list_dir.write_bytes(packages)
    list_dir.with_name("Packages.gz").write_bytes(packages_gz)
    lists = {PACKAGES: packages, f"{PACKAGES}.gz": packages_gz}
    release = suite_dir / "Release"
    release.write_text(
        release_text(lists, date or datetime.now(UTC)),
        encoding="utf-8",
        newline="\n",
    )
    gpg(
        key,
        "--clearsign",
        "--output",
        str(suite_dir / "InRelease"),
        str(release),
    )
    gpg(
        key,
        "--armor",
        "--detach-sign",
        "--output",
        str(suite_dir / "Release.gpg"),
        str(release),
    )
    export_public_key(key, out / PUBLIC_KEY_FILE)
    return suite_dir


def main(argv: list[str] | None = None) -> int:
    """Command line: build the index and print its folder.

    :param argv: arguments; those of the command line if not given.
    :rtype: int
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--key", required=True, help="fingerprint of the key")
    parser.add_argument("--out", required=True, type=Path, help="index folder")
    parser.add_argument("debs", nargs="+", type=Path, help=".deb files")
    options = parser.parse_args(argv)
    for deb in options.debs:
        if deb.suffix != ".deb" or not deb.is_file():
            parser.error(f"not a .deb file: {deb}")
    suite_dir = build_index(options.debs, options.out, options.key)
    print(suite_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
