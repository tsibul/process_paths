"""Asking the site whether a newer release is published."""

from __future__ import annotations

import platform
import sys
from collections.abc import Callable

from measure_twice import __version__
from measure_twice.update.download import fetch_bytes
from measure_twice.update.manifest import (
    MANIFEST_FILE,
    SIGNATURE_FILE,
    UPDATES_URL,
    UpdateOffer,
    file_key,
    find_update,
)


def check(
    current: str = __version__,
    system: str = sys.platform,
    machine: str | None = None,
    fetch: Callable[[str], bytes] = fetch_bytes,
    keys: dict[str, str] | None = None,
) -> UpdateOffer | None:
    """Read the signed release description and offer its file for this system.

    :param current: the version of the running program.
    :param system: ``sys.platform``.
    :param machine: ``platform.machine()``; read when absent.
    :param fetch: reads a small file by its address.
    :param keys: the release keys; the built-in ones when absent.
    :return: the offer; ``None`` when the program is up to date.
    :rtype: UpdateOffer | None
    :raises UpdateError: when the description cannot be read or trusted.
    """
    raw = fetch(UPDATES_URL + MANIFEST_FILE)
    signature = fetch(UPDATES_URL + SIGNATURE_FILE).decode(
        "utf-8", errors="replace"
    )
    key = file_key(
        system, machine if machine is not None else platform.machine()
    )
    return find_update(raw, signature, current, key, keys)
