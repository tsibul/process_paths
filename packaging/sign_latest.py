# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Sign the release description ``latest.json``: write ``latest.json.sig`` next
to it.

The private key is never in the repository. It is the env file made once for
the release key, with the lines
``MT_UPDATE_SIGNING_KEY=<raw Ed25519 seed, base64url>`` and
``MT_UPDATE_KEY_ID=<key id>``; its path is given in the variable
``MEASURE_TWICE_RELEASE_KEY``::

    MEASURE_TWICE_RELEASE_KEY=~/.config/measure-twice-release/release.env \\
        .venv/bin/python packaging/sign_latest.py path/to/latest.json

The signature is over the exact bytes of the file, as the program checks it:
``<key id>.<signature, base64url without padding>``. Before writing, the
description is read as the program reads it and the signature is checked
against the keys built into the program, so a wrong key or a broken file is
caught here, not by the users.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from measure_twice.update.errors import UpdateError  # noqa: E402 (after sys.path)
from measure_twice.update.manifest import (  # noqa: E402 (after sys.path)
    RELEASE_PUBLIC_KEYS,
    SIGNATURE_FILE,
    parse_manifest,
    verify_manifest,
)

from release_guard import (  # noqa: E402 (after sys.path)
    ReleaseGuardError,
    check_release_tree,
)

KEY_PATH_VARIABLE = "MEASURE_TWICE_RELEASE_KEY"
KEY_LINE = "MT_UPDATE_SIGNING_KEY"
KEY_ID_LINE = "MT_UPDATE_KEY_ID"


class SignError(Exception):
    """The description cannot be signed; the message says why."""


def _b64(data: bytes) -> str:
    """Encode bytes as base64url without padding.

    :param data: the bytes.
    :return: the text.
    :rtype: str
    """
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def read_key(path: Path) -> tuple[str, Ed25519PrivateKey]:
    """Read the release key from its env file.

    :param path: the env file.
    :return: the key id and the private key.
    :rtype: tuple[str, Ed25519PrivateKey]
    :raises SignError: when a line is missing or the key is not a 32-byte seed.
    """
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep:
            values[name.strip()] = value.strip()
    if KEY_LINE not in values or KEY_ID_LINE not in values:
        raise SignError(
            f"{path}: needs the lines {KEY_LINE}= and {KEY_ID_LINE}="
        )
    text = values[KEY_LINE]
    try:
        seed = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError as error:
        raise SignError(f"{path}: {KEY_LINE} is not base64url") from error
    if len(seed) != 32:
        raise SignError(f"{path}: {KEY_LINE} is not a 32-byte key")
    return values[KEY_ID_LINE], Ed25519PrivateKey.from_private_bytes(seed)


def sign(
    manifest: Path, key_path: Path, keys: dict[str, str] | None = None
) -> Path:
    """Sign ``latest.json`` and write the signature next to it.

    :param manifest: the ``latest.json`` to sign.
    :param key_path: the env file of the release key.
    :param keys: the public keys to check the signature with; the keys built
        into the program when absent.
    :return: the written signature file.
    :rtype: Path
    :raises SignError: for a bad key, a description the program would not read,
        or a key the program does not know.
    """
    key_id, private = read_key(key_path)
    raw = manifest.read_bytes()
    signature = f"{key_id}.{_b64(private.sign(raw))}\n"
    try:
        parse_manifest(raw)
        verify_manifest(
            raw, signature, RELEASE_PUBLIC_KEYS if keys is None else keys
        )
    except UpdateError as error:
        raise SignError(
            f"{manifest}: the program would refuse it: {error}"
        ) from error
    target = manifest.with_name(SIGNATURE_FILE)
    target.write_text(signature, encoding="utf-8", newline="\n")
    return target


def main(argv: list[str]) -> int:
    """Sign the file given on the command line.

    :param argv: the arguments after the script name: the path of
        ``latest.json``.
    :return: the exit code.
    :rtype: int
    """
    if len(argv) != 1:
        print("usage: sign_latest.py path/to/latest.json", file=sys.stderr)
        return 2
    key_path = os.environ.get(KEY_PATH_VARIABLE)
    if not key_path:
        print(
            f"set {KEY_PATH_VARIABLE} to the release key file", file=sys.stderr
        )
        return 2
    try:
        check_release_tree(ROOT)
    except ReleaseGuardError as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    try:
        target = sign(Path(argv[0]), Path(key_path).expanduser())
    except (OSError, SignError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"written {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
