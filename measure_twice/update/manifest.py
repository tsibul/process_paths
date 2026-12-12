"""The release description ``latest.json`` and its signature
``latest.json.sig``.

``latest.json`` (UTF-8)::

    {"format": 1, "version": "0.1.4", "date": "2026-12-01",
     "notes": {"en": "...", "ru": "...", "el": "..."},
     "files": {"linux-x86_64": {"url": "<RELEASES_URL>v0.1.4/<file name>",
                                "sha256": "<64 hex>", "size": 123456789}, ...}}

``latest.json.sig`` holds one line ``<key_id>.<base64url Ed25519 signature>``
over the exact bytes of ``latest.json``. The description and its signature are
taken from :data:`UPDATES_URL`; the ``url`` of a file is an asset of a release
of the project on GitHub, under :data:`RELEASES_URL`, and nothing is taken from
another place.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from measure_twice.update.errors import UpdateError

UPDATES_URL = "https://vatelse.eu/updates/measure-twice/"
# The release files: the assets of the GitHub releases, ``<tag>/<file name>``
# under it.
RELEASES_URL = "https://github.com/tsibul/process_paths/releases/download/"
MANIFEST_FILE = "latest.json"
SIGNATURE_FILE = "latest.json.sig"
MANIFEST_FORMAT = 1
# ``sys.platform`` to the system in the names of the files.
SYSTEMS = {"linux": "linux", "win32": "windows"}
# ``platform.machine()``, lowercased, to the machine in the names of the files.
MACHINES = {"x86_64": "x86_64", "amd64": "x86_64"}
# The release keys: ``key_id`` to the raw Ed25519 public key, base64url. A
# description signed by a key that is not listed is refused. ``mt1``: made on 2
# Dec 2026; its private half is kept outside any repository and signs with
# ``packaging/sign_latest.py``.
RELEASE_PUBLIC_KEYS: dict[str, str] = {
    "mt1": "sn6RROAzGnkHPBmrC3tGQq3onXFmiYxAhzU2FNP35PM",
}

_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_SIGNATURE = re.compile(r"^([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)$")
_SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ReleaseFile:
    """The file of a release for this system.

    :ivar name: the file name, the last part of the url.
    :ivar url: the full address under :data:`RELEASES_URL`.
    :ivar sha256: the content hash, lowercase hex.
    :ivar size: the size in bytes.
    """

    name: str
    url: str
    sha256: str
    size: int


@dataclass(frozen=True)
class UpdateOffer:
    """A newer release that has a file for this system.

    :ivar version: the version of the release.
    :ivar notes: language code to the description of the changes.
    :ivar file: the file to download.
    """

    version: str
    notes: dict[str, str]
    file: ReleaseFile


def parse_version(text: object) -> tuple[int, int, int]:
    """The numbers of a version ``X.Y.Z``.

    :param text: the version text.
    :return: the three numbers.
    :rtype: tuple[int, int, int]
    :raises UpdateError: ``format`` if it is not three numbers.
    """
    match = _VERSION.match(text) if isinstance(text, str) else None
    if not match:
        raise UpdateError("format", f"bad version {text!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _unb64(text: str) -> bytes:
    """Decode base64url without padding.

    :param text: the text.
    :return: the bytes.
    :rtype: bytes
    :raises ValueError: if it is not base64url.
    """
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as error:
        raise ValueError("not base64url") from error


def verify_manifest(
    raw: bytes, signature_text: str, keys: dict[str, str]
) -> None:
    """Check that the description is signed by a listed release key.

    :param raw: the exact bytes of ``latest.json``.
    :param signature_text: the text of ``latest.json.sig``; space and a BOM
        around it are ignored.
    :param keys: ``key_id`` to the raw public key, base64url.
    :raises UpdateError: ``format`` for a signature of a wrong shape,
        ``unknown_key`` for a key that is not listed, ``signature`` for a wrong
        signature.
    """
    match = _SIGNATURE.match(signature_text.strip().strip("﻿").strip())
    if not match:
        raise UpdateError("format", "not a release signature")
    key_id = match.group(1)
    if key_id not in keys:
        raise UpdateError("unknown_key", f"unknown release key {key_id!r}")
    try:
        key = Ed25519PublicKey.from_public_bytes(_unb64(keys[key_id]))
        signature = _unb64(match.group(2))
    except ValueError as error:
        raise UpdateError("format", "bad key or signature") from error
    try:
        key.verify(signature, raw)
    except InvalidSignature as error:
        raise UpdateError("signature", "bad release signature") from error


def _notes(value: object) -> dict[str, str]:
    """The descriptions of the changes by language.

    :param value: the ``notes`` field or ``None``.
    :return: language code to text.
    :rtype: dict[str, str]
    :raises UpdateError: ``format`` if it is not texts by language.
    """
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise UpdateError("format", "bad notes")
    for language, text in value.items():
        if not isinstance(language, str) or not isinstance(text, str):
            raise UpdateError("format", "bad notes")
    return dict(value)


def parse_manifest(raw: bytes) -> tuple[str, dict[str, str], dict]:
    """Read the release description; its signature is checked before.

    :param raw: the bytes of ``latest.json``.
    :return: the version, the notes and the files as written.
    :rtype: tuple[str, dict[str, str], dict]
    :raises UpdateError: ``format`` for anything that is not a release
        description.
    """
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as error:
        raise UpdateError("format", "not JSON") from error
    if not isinstance(data, dict):
        raise UpdateError("format", "not a JSON object")
    manifest_format = data.get("format")
    if isinstance(manifest_format, bool) or manifest_format != MANIFEST_FORMAT:
        raise UpdateError("format", "bad format")
    version = data.get("version")
    parse_version(version)
    date = data.get("date")
    files = data.get("files")
    if not isinstance(date, str) or not _DATE.match(date):
        raise UpdateError("format", "bad date")
    if not isinstance(files, dict):
        raise UpdateError("format", "bad files")
    return version, _notes(data.get("notes")), files


def file_key(platform: str, machine: str) -> str | None:
    """The key of the file of this system in ``files``.

    :param platform: ``sys.platform``.
    :param machine: ``platform.machine()``.
    :return: ``linux-x86_64`` or ``windows-x86_64``; ``None`` for another
        system.
    :rtype: str | None
    """
    system = SYSTEMS.get(platform)
    machine = MACHINES.get(machine.lower())
    if system is None or machine is None:
        return None
    return f"{system}-{machine}"


def _release_url(url: object) -> str:
    """Check that the address of a file is an asset of a release of the
    project.

    :param url: the ``url`` of the entry: :data:`RELEASES_URL`, then the tag
        and the file name, plain names.
    :return: the address.
    :rtype: str
    :raises UpdateError: ``url`` for any other address.
    """
    if not isinstance(url, str) or not url.startswith(RELEASES_URL):
        raise UpdateError("url", f"not a release asset {url!r}")
    segments = url.removeprefix(RELEASES_URL).split("/")
    if len(segments) != 2:
        raise UpdateError("url", f"not a release asset {url!r}")
    for segment in segments:
        if segment in (".", "..") or not _SEGMENT.match(segment):
            raise UpdateError("url", f"not a release asset {url!r}")
    return url


def release_file(files: dict, key: str | None) -> ReleaseFile | None:
    """The checked file of a release under a key.

    :param files: the ``files`` of the release.
    :param key: the key from :func:`file_key`.
    :return: the file; ``None`` if the release has none under the key.
    :rtype: ReleaseFile | None
    :raises UpdateError: ``format`` for a wrong entry, ``url`` for an address
        that is not a release asset.
    """
    if key is None or key not in files:
        return None
    entry = files[key]
    if not isinstance(entry, dict):
        raise UpdateError("format", f"bad entry {key}")
    sha256 = entry.get("sha256")
    size = entry.get("size")
    if not isinstance(sha256, str) or not _SHA256.match(sha256):
        raise UpdateError("format", f"bad sha256 of {key}")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise UpdateError("format", f"bad size of {key}")
    url = _release_url(entry.get("url"))
    return ReleaseFile(
        name=url.rsplit("/", 1)[1], url=url, sha256=sha256, size=size
    )


def find_update(
    raw: bytes,
    signature_text: str,
    current: str,
    key: str | None,
    keys: dict[str, str] | None = None,
) -> UpdateOffer | None:
    """Verify the release description and find a newer file for this system.

    :param raw: the exact bytes of ``latest.json``.
    :param signature_text: the text of ``latest.json.sig``.
    :param current: the version of the running program.
    :param key: the key of the file of this system (:func:`file_key`).
    :param keys: the release keys; :data:`RELEASE_PUBLIC_KEYS` when absent.
    :return: the offer; ``None`` if the release is not newer or has no file
        here.
    :rtype: UpdateOffer | None
    :raises UpdateError: ``format``, ``unknown_key``, ``signature`` or ``url``.
    """
    verify_manifest(
        raw, signature_text, RELEASE_PUBLIC_KEYS if keys is None else keys
    )
    version, notes, files = parse_manifest(raw)
    if parse_version(version) <= parse_version(current):
        return None
    chosen = release_file(files, key)
    if chosen is None:
        return None
    return UpdateOffer(version=version, notes=notes, file=chosen)
