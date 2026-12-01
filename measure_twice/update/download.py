"""Taking files from the site: the release description whole, the update file with resume.

The update file grows as ``<name>.part`` in the updates folder; a broken connection keeps
it, and the next attempt asks only for the rest (``Range``). Every request carries only
``User-Agent: MeasureTwice``: no cookies, no parameters; redirects are not followed. The
file appears under its name only when its size and SHA-256 match the release description.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from measure_twice.update.errors import UpdateError

USER_AGENT = "MeasureTwice"
PART_SUFFIX = ".part"
CHUNK_SIZE = 64 * 1024
TIMEOUT = 15.0
SMALL_FILE_LIMIT = 1024 * 1024  # the largest release description or signature taken
NETWORK_ERRORS = (urllib.error.URLError, OSError, http.client.HTTPException)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect: a file is taken only from its own address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """No new request; the redirect answer becomes an error.

        :return: nothing.
        :rtype: None
        """


_OPENER = urllib.request.build_opener(_NoRedirect)


def _check_request(url: str, name: str) -> None:
    """Refuse an address with parameters or not over HTTP, and a name that is not plain.

    :param url: the address of the file.
    :param name: the file name.
    :raises UpdateError: ``url``.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or parts.query or parts.fragment:
        raise UpdateError("url", f"not a plain web address {url!r}")
    if not name or name in (".", "..") or Path(name).name != name or "\\" in name:
        raise UpdateError("url", f"not a plain file name {name!r}")


def _open(url: str, headers: dict[str, str], timeout: float):
    """Send a request.

    :param url: the address.
    :param headers: the headers besides ``User-Agent``.
    :param timeout: seconds of waiting for the server.
    :return: the answer.
    :raises UpdateError: ``http`` for an error answer (its code in the message),
        ``network`` when the site is not reached.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    try:
        return _OPENER.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        error.close()
        raise UpdateError("http", f"answer {error.code}") from error
    except NETWORK_ERRORS as error:
        raise UpdateError("network", str(error)) from error


def fetch_bytes(
    url: str, limit: int = SMALL_FILE_LIMIT, timeout: float = TIMEOUT
) -> bytes:
    """Take a small file of the site whole: the release description or its signature.

    :param url: the address of the file.
    :param limit: the most bytes taken; a longer file is refused.
    :param timeout: seconds of waiting for the server.
    :return: the content of the file.
    :rtype: bytes
    :raises UpdateError: ``url``, ``network``, ``http`` (also for a redirect), ``size``.
    """
    _check_request(url, url.rsplit("/", 1)[-1])
    with _open(url, {}, timeout) as response:
        status = response.status
        try:
            content = response.read(limit + 1)
        except NETWORK_ERRORS as error:
            raise UpdateError("network", str(error)) from error
    if status != 200:
        raise UpdateError("http", f"answer {status}")
    if len(content) > limit:
        raise UpdateError("size", f"the file is larger than {limit} bytes")
    return content


def file_sha256(path: Path) -> str:
    """The SHA-256 of a file.

    :param path: the file.
    :return: lowercase hex.
    :rtype: str
    """
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy(response, part: Path, have: int, size: int, progress, cancel) -> int:
    """Write the answer into the part, after the bytes it keeps.

    :param response: the answer.
    :param part: the part file.
    :param have: the bytes of the part kept; ``0`` writes it anew.
    :param size: the size of the whole file.
    :param progress: called with the bytes done and the size, or ``None``.
    :param cancel: returns ``True`` to stop, or ``None``.
    :return: the bytes done.
    :rtype: int
    :raises UpdateError: ``cancelled``, ``network`` (part kept), ``size``.
    """
    done = have
    with part.open("ab" if have else "wb") as out:
        out.truncate(have)
        if progress:
            progress(done, size)
        while True:
            if cancel and cancel():
                raise UpdateError("cancelled", "download cancelled")
            try:
                chunk = response.read(min(CHUNK_SIZE, size - done + 1))
            except NETWORK_ERRORS as error:
                raise UpdateError("network", str(error)) from error
            if not chunk:
                return done
            done += len(chunk)
            if done > size:
                raise UpdateError("size", "the file is larger than the release says")
            out.write(chunk)
            if progress:
                progress(done, size)


def _fetch(url: str, part: Path, size: int, progress, cancel, timeout: float) -> None:
    """Add the rest of the file to the part.

    :param url: the address of the file.
    :param part: the part file; its length is what is already there.
    :param size: the size of the whole file.
    :param progress: called with the bytes done and the size, or ``None``.
    :param cancel: returns ``True`` to stop, or ``None``.
    :param timeout: seconds of waiting for the server.
    :raises UpdateError: ``network`` or ``cancelled`` (part kept), ``http`` or ``size``
        (part removed).
    """
    have = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    try:
        with _open(url, headers, timeout) as response:
            if have and response.status == 206:
                answer_range = response.headers.get("Content-Range") or ""
                if not answer_range.startswith(f"bytes {have}-"):
                    raise UpdateError("http", "the answer is not the rest of the file")
            elif response.status == 200:
                have = 0
            else:
                raise UpdateError("http", f"answer {response.status}")
            done = _copy(response, part, have, size, progress, cancel)
    except UpdateError as error:
        if error.code in ("http", "size"):
            part.unlink(missing_ok=True)
        raise
    if done < size:
        raise UpdateError("network", "the connection ended before the end of the file")


def download(
    url: str,
    folder: Path,
    name: str,
    size: int,
    sha256: str,
    progress: Callable[[int, int], None] | None = None,
    cancel: Callable[[], bool] | None = None,
    timeout: float = TIMEOUT,
) -> Path:
    """Download the update file, resuming a part left before, and check it.

    :param url: the address of the file from the release description.
    :param folder: the updates folder; created.
    :param name: the file name.
    :param size: the size from the release description.
    :param sha256: the hash from the release description, hex.
    :param progress: called with the bytes done and the size.
    :param cancel: returns ``True`` to stop; the part is kept for the next attempt.
    :param timeout: seconds of waiting for the server.
    :return: the checked file, ``<folder>/<name>``.
    :rtype: Path
    :raises UpdateError: ``url``, ``network``, ``cancelled``, ``http``, ``size`` or
        ``sha256``; after ``size`` and ``sha256`` nothing of the file is left.
    """
    _check_request(url, name)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (name + PART_SUFFIX)
    if part.exists() and part.stat().st_size > size:
        part.unlink()
    if not part.exists() or part.stat().st_size < size:
        _fetch(url, part, size, progress, cancel, timeout)
    if file_sha256(part) != sha256.lower():
        part.unlink(missing_ok=True)
        raise UpdateError("sha256", "the file does not match the release hash")
    target = folder / name
    os.replace(part, target)
    return target
