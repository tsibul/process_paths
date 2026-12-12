"""Tests of the update: the signed description, the download, the install, the
setting."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import base64
import hashlib
import http.server
import io
import json
import tarfile
import threading
import tomllib
from functools import partial
from pathlib import Path
from typing import ClassVar

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QWidget

from measure_twice import __version__
from measure_twice.store import Store
from measure_twice.ui import updates
from measure_twice.ui.app import MainWindow
from measure_twice.update import download as download_module
from measure_twice.update import install
from measure_twice.update.check import check
from measure_twice.update.download import (
    PART_SUFFIX,
    REDIRECT_LIMIT,
    download,
    fetch_bytes,
    redirect_allowed,
)
from measure_twice.update.errors import UpdateError
from measure_twice.update.manifest import (
    MANIFEST_FILE,
    RELEASE_PUBLIC_KEYS,
    RELEASES_URL,
    SIGNATURE_FILE,
    UPDATES_URL,
    file_key,
    find_update,
)

ROOT = Path(__file__).resolve().parent.parent
KEY_ID = "test1"
CONTENT = b"new program " * 5000


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@pytest.fixture(scope="module")
def signer():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return private, {KEY_ID: _b64(public)}


def _manifest(version="9.0.0", files=None) -> bytes:
    if files is None:
        files = {
            "linux-x86_64": {
                "url": _asset(version),
                "sha256": hashlib.sha256(CONTENT).hexdigest(),
                "size": len(CONTENT),
            }
        }
    data = {
        "format": 1,
        "version": version,
        "date": "2026-12-01",
        "notes": {"en": "Faster.", "ru": "Быстрее."},
        "files": files,
    }
    return json.dumps(data).encode("utf-8")


def _asset(version: str) -> str:
    return (
        f"{RELEASES_URL}v{version}/measure_twice-{version}-linux-x86_64.tar.gz"
    )


def _sign(private, raw: bytes) -> str:
    return f"{KEY_ID}.{_b64(private.sign(raw))}\n"


def test_runtime_version_is_the_project_version():
    project = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert __version__ == project["project"]["version"]


def test_release_key_is_built_in():
    assert list(RELEASE_PUBLIC_KEYS) == ["mt1"]
    raw = base64.urlsafe_b64decode(RELEASE_PUBLIC_KEYS["mt1"] + "=")
    assert len(raw) == 32


def test_file_keys():
    assert file_key("linux", "x86_64") == "linux-x86_64"
    assert file_key("win32", "AMD64") == "windows-x86_64"
    assert file_key("darwin", "arm64") is None


def test_signed_newer_release_is_offered(signer):
    private, keys = signer
    raw = _manifest()
    offer = find_update(
        raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys
    )
    assert offer.version == "9.0.0"
    assert offer.notes["ru"] == "Быстрее."
    assert offer.file.url == _asset("9.0.0")
    assert offer.file.name == "measure_twice-9.0.0-linux-x86_64.tar.gz"
    assert offer.file.size == len(CONTENT)


def test_same_version_or_other_system_offers_nothing(signer):
    private, keys = signer
    raw = _manifest(version="0.1.3")
    assert (
        find_update(raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys)
        is None
    )
    raw = _manifest()
    assert (
        find_update(raw, _sign(private, raw), "0.1.3", "windows-x86_64", keys)
        is None
    )
    assert find_update(raw, _sign(private, raw), "0.1.3", None, keys) is None


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda raw, sig: (raw + b" ", sig), "signature"),
        (
            lambda raw, sig: (raw, "other." + sig.split(".", 1)[1]),
            "unknown_key",
        ),
        (lambda raw, sig: (raw, "not a signature"), "format"),
    ],
)
def test_untrusted_description_is_refused(signer, change, code):
    private, keys = signer
    raw = _manifest()
    raw, sig = change(raw, _sign(private, raw))
    with pytest.raises(UpdateError) as caught:
        find_update(raw, sig, "0.1.3", "linux-x86_64", keys)
    assert caught.value.code == code


def test_built_in_keys_refuse_everything_while_empty(signer):
    private, _ = signer
    raw = _manifest()
    with pytest.raises(UpdateError) as caught:
        find_update(raw, _sign(private, raw), "0.1.3", "linux-x86_64")
    assert caught.value.code == "unknown_key"


@pytest.mark.parametrize(
    "url",
    [
        "v9.0.0/x.tar.gz",
        UPDATES_URL + "v9.0.0/x.tar.gz",
        "https://github.com/other/repo/releases/download/v9.0.0/x.tar.gz",
        "http://github.com/tsibul/process_paths/releases/download/v9.0.0/x.tar.gz",
        RELEASES_URL + "x.tar.gz",
        RELEASES_URL + "v9.0.0/../x.tar.gz",
        RELEASES_URL + "v9.0.0/a/x.tar.gz",
        RELEASES_URL + "v9.0.0//x.tar.gz",
        RELEASES_URL + "v9.0.0/x.tar.gz?c",
    ],
)
def test_file_that_is_not_a_release_asset_is_refused(signer, url):
    private, keys = signer
    raw = _manifest(
        files={"linux-x86_64": {"url": url, "sha256": "0" * 64, "size": 1}}
    )
    with pytest.raises(UpdateError) as caught:
        find_update(raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys)
    assert caught.value.code == "url"


def test_check_reads_the_two_files(signer):
    private, keys = signer
    raw = _manifest()
    files = {
        UPDATES_URL + MANIFEST_FILE: raw,
        UPDATES_URL + SIGNATURE_FILE: _sign(private, raw).encode("ascii"),
    }
    offer = check("0.1.3", "linux", "x86_64", files.__getitem__, keys)
    assert offer.version == "9.0.0"


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Serves a folder; answers a Range request from its start byte."""

    ranges: ClassVar[list[str]] = []  # the Range headers that reached the file

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        if self.path.startswith("/moved"):
            # /moved3 is redirected three times before the file.
            left = int(self.path.removeprefix("/moved") or "1") - 1
            self.send_response(302)
            self.send_header(
                "Location", f"/moved{left}" if left else "/file.bin"
            )
            self.end_headers()
            return
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        start = 0
        wanted = self.headers.get("Range")
        if wanted:
            _Handler.ranges.append(wanted)
            start = int(wanted.split("=")[1].split("-")[0])
            self.send_response(206)
            self.send_header(
                "Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}"
            )
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:])


@pytest.fixture
def server(tmp_path):
    served = tmp_path / "served"
    served.mkdir()
    (served / "file.bin").write_bytes(CONTENT)
    handler = partial(_Handler, directory=str(served))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()
    httpd.server_close()


def test_download_checks_the_hash(server, tmp_path):
    seen = []
    target = download(
        server + "file.bin",
        tmp_path / "updates",
        "file.bin",
        len(CONTENT),
        hashlib.sha256(CONTENT).hexdigest(),
        progress=lambda done, size: seen.append(done),
    )
    assert target.read_bytes() == CONTENT
    assert seen[-1] == len(CONTENT)
    assert not (tmp_path / "updates" / ("file.bin" + PART_SUFFIX)).exists()


def test_download_resumes_the_part(server, tmp_path):
    folder = tmp_path / "updates"
    folder.mkdir()
    (folder / ("file.bin" + PART_SUFFIX)).write_bytes(CONTENT[:1000])
    target = download(
        server + "file.bin",
        folder,
        "file.bin",
        len(CONTENT),
        hashlib.sha256(CONTENT).hexdigest(),
    )
    assert target.read_bytes() == CONTENT


def test_download_with_a_wrong_hash_keeps_nothing(server, tmp_path):
    with pytest.raises(UpdateError):
        download(
            server + "file.bin", tmp_path, "file.bin", len(CONTENT), "0" * 64
        )
    assert not (tmp_path / "file.bin").exists()


def test_redirect_is_refused(server):
    with pytest.raises(UpdateError) as caught:
        fetch_bytes(server + "moved")
    assert caught.value.code == "http"


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://release-assets.githubusercontent.com/a/b?sig=1", True),
        ("https://objects.githubusercontent.com/a", True),
        ("https://githubusercontent.com/a", True),
        ("http://release-assets.githubusercontent.com/a", False),
        ("https://githubusercontent.com.example.org/a", False),
        ("https://evilgithubusercontent.com/a", False),
        (
            "https://github.com/tsibul/process_paths/releases/download/v1/x",
            False,
        ),
        ("https://user@objects.githubusercontent.com/a", False),
        ("file:///etc/passwd", False),
    ],
)
def test_asset_redirect_only_to_github_asset_hosts(url, allowed):
    assert redirect_allowed(url) is allowed


def _download(url: str, folder: Path, sha256: str | None = None) -> Path:
    return download(
        url,
        folder,
        "file.bin",
        len(CONTENT),
        sha256 or hashlib.sha256(CONTENT).hexdigest(),
    )


def test_asset_redirect_to_other_host_is_refused(server, tmp_path):
    with pytest.raises(UpdateError) as caught:
        _download(server + "moved", tmp_path)
    assert caught.value.code == "url"
    assert not (tmp_path / "file.bin").exists()


@pytest.fixture
def local_asset_host(monkeypatch):
    # The test server stands for the asset host: its plain-HTTP address is
    # allowed.
    monkeypatch.setattr(
        download_module,
        "redirect_allowed",
        lambda url: url.startswith("http://127."),
    )


def test_asset_redirect_is_followed_and_checked(
    server, tmp_path, local_asset_host
):
    target = _download(server + f"moved{REDIRECT_LIMIT}", tmp_path)
    assert target.read_bytes() == CONTENT
    with pytest.raises(UpdateError) as caught:
        _download(server + "moved", tmp_path / "other", "0" * 64)
    assert caught.value.code == "sha256"


def test_asset_redirect_resumes_the_part(server, tmp_path, local_asset_host):
    (tmp_path / ("file.bin" + PART_SUFFIX)).write_bytes(CONTENT[:1000])
    _Handler.ranges.clear()
    assert _download(server + "moved2", tmp_path).read_bytes() == CONTENT
    assert _Handler.ranges == ["bytes=1000-"]


def test_too_many_asset_redirects_are_refused(
    server, tmp_path, local_asset_host
):
    with pytest.raises(UpdateError) as caught:
        _download(server + f"moved{REDIRECT_LIMIT + 1}", tmp_path)
    assert caught.value.code == "http"


def _archive(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))
    return path


@pytest.fixture
def program(tmp_path):
    folder = tmp_path / "app" / "measure_twice"
    folder.mkdir(parents=True)
    (folder / "measure_twice").write_bytes(b"old")
    return folder


def test_linux_install_swaps_the_folder(program, tmp_path):
    archive = _archive(
        tmp_path / "u.tar.gz",
        {"measure_twice/measure_twice": b"new", "measure_twice/lib.so": b"x"},
    )
    command = install.install(archive, program, "linux")
    assert command == [str(program / "measure_twice")]
    assert (program / "measure_twice").read_bytes() == b"new"
    old = program.with_name("measure_twice.old")
    assert (old / "measure_twice").read_bytes() == b"old"
    assert not program.with_name("measure_twice.new").exists()
    install.remove_old(program)
    assert not old.exists()


@pytest.mark.parametrize(
    "members",
    [
        {"../evil": b"x", "measure_twice/measure_twice": b"new"},
        {"other/measure_twice": b"new"},
    ],
)
def test_bad_archive_leaves_the_program(program, tmp_path, members):
    archive = _archive(tmp_path / "u.tar.gz", members)
    with pytest.raises(UpdateError):
        install.install(archive, program, "linux")
    assert (program / "measure_twice").read_bytes() == b"old"
    assert not program.with_name("measure_twice.new").exists()
    assert not (tmp_path / "evil").exists()


def test_windows_install_starts_the_installer(program, tmp_path):
    setup = tmp_path / "measure_twice-9.0.0-windows-x86_64-setup.exe"
    assert install.install(setup, program, "win32") == [str(setup)]
    assert (program / "measure_twice").read_bytes() == b"old"


def test_sources_are_not_updated():
    assert install.program_dir() is None


def test_package_install_is_not_replaced(program, tmp_path):
    assert not install.installed_by_package(program)
    assert not install.installed_by_package(None)
    (program / install.PACKAGE_FILE).write_text("deb\n", encoding="utf-8")
    assert install.installed_by_package(program)
    archive = _archive(
        tmp_path / "u.tar.gz", {"measure_twice/measure_twice": b"new"}
    )
    with pytest.raises(UpdateError) as caught:
        install.install(archive, program, "linux")
    assert caught.value.code == "package"
    assert (program / "measure_twice").read_bytes() == b"old"
    assert not program.with_name("measure_twice.new").exists()


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


def _settings(tmp_path, on=None) -> QSettings:
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    if on is not None:
        settings.setValue(updates.ENABLED, on)
    return settings


def test_updates_on_by_default(tmp_path):
    assert updates.enabled(_settings(tmp_path))
    assert not updates.enabled(None)


def test_updates_off_leaves_no_item(app, store, tmp_path):
    assert not updates.enabled(_settings(tmp_path, False))
    w = MainWindow(store, _settings(tmp_path, False))
    texts = [a.text() for a in w.more_menu.actions()]
    assert w.updater is None
    assert w.update_action is None
    assert "Check for updates…" not in texts
    w.close()


def test_updates_on_adds_the_item(app, store, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(
        updates.Updater, "start", lambda self, quiet: asked.append(quiet)
    )
    w = MainWindow(store, _settings(tmp_path, True))
    assert updates.enabled(w.settings)
    assert w.update_action in w.more_menu.actions()
    assert w.update_action.text() == "Check for updates…"
    w.update_action.trigger()
    assert asked == [False]
    w.close()


def _updater(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(
        updates.QMessageBox, "information", lambda *a: shown.append(a[2])
    )
    monkeypatch.setattr(
        updates.Updater, "_ask", lambda self, text: shown.append(text) or False
    )
    return updates.Updater(QWidget(), tmp_path / "updates"), shown


def test_quiet_check_shows_no_error(app, tmp_path, monkeypatch):
    updater, shown = _updater(tmp_path, monkeypatch)
    updater.quiet = True
    updater._on_checked(UpdateError("network"))
    updater._on_checked(None)
    assert shown == []
    assert not updater.busy


def test_check_by_hand_says_up_to_date(app, tmp_path, monkeypatch):
    updater, shown = _updater(tmp_path, monkeypatch)
    updater.quiet = False
    updater._on_checked(None)
    assert shown == [f"You have the latest version, {__version__}."]


def test_offer_shows_version_and_notes(app, signer, tmp_path, monkeypatch):
    private, keys = signer
    raw = _manifest()
    offer = find_update(
        raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys
    )
    updater, shown = _updater(tmp_path, monkeypatch)
    updater._on_checked(offer)
    assert "9.0.0" in shown[0] and "Faster." in shown[0]
    assert updater.progress is None  # declined: nothing is downloaded
    assert not updater.busy


@pytest.mark.parametrize("quiet", [True, False])
def test_package_install_is_told_of_apt(
    app, signer, program, tmp_path, monkeypatch, quiet
):
    (program / install.PACKAGE_FILE).write_text("deb\n", encoding="utf-8")
    monkeypatch.setattr(install, "program_dir", lambda: program)
    private, keys = signer
    raw = _manifest()
    offer = find_update(
        raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys
    )
    updater, shown = _updater(tmp_path, monkeypatch)
    updater.quiet = quiet
    updater.busy = True
    updater._on_checked(offer)
    if quiet:
        assert shown == []  # the system tells of the new package
    else:
        assert len(shown) == 1
        assert "9.0.0" in shown[0] and updates.PACKAGE_UPDATE in shown[0]
    assert updater.offer is None and updater.progress is None
    assert not updater.busy


class _Catch:
    """Stands for a signal: keeps what is sent and tells when it came."""

    def __init__(self) -> None:
        self.sent = []
        self.came = threading.Event()

    def emit(self, value) -> None:
        self.sent.append(value)
        self.came.set()


@pytest.mark.parametrize(
    ("failure", "code"),
    [(OSError("disk full"), "disk"), (ValueError("bad"), "error")],
)
def test_thread_failure_still_ends_the_wait(failure, code):
    catch = _Catch()

    def work():
        raise failure

    updates.Updater._run(work, catch)
    assert catch.came.wait(5)
    assert isinstance(catch.sent[0], UpdateError)
    assert catch.sent[0].code == code


def test_failed_download_closes_the_progress_and_is_shown(
    app, signer, tmp_path, monkeypatch
):
    private, keys = signer
    raw = _manifest()
    offer = find_update(
        raw, _sign(private, raw), "0.1.3", "linux-x86_64", keys
    )
    updater, shown = _updater(tmp_path, monkeypatch)
    monkeypatch.setattr(updates.Updater, "_ask", lambda self, text: True)
    monkeypatch.setattr(
        updates.Updater, "_run", staticmethod(lambda work, signal: None)
    )
    updater.quiet = True  # asked at start
    updater.busy = True
    updater._on_checked(offer)
    assert updater.progress is not None
    updater._on_loaded(UpdateError("disk", "full"))
    assert updater.progress is None
    assert not updater.busy
    assert shown == ["The update failed: disk"]


def test_folder_that_cannot_be_removed_leaves_the_program(
    program, tmp_path, monkeypatch
):
    archive = _archive(
        tmp_path / "u.tar.gz", {"measure_twice/measure_twice": b"new"}
    )
    install.prepare(archive, program)
    program.with_name("measure_twice.old").mkdir()

    def refuse(path, *args, **kwargs):
        raise PermissionError(path)

    monkeypatch.setattr(install.shutil, "rmtree", refuse)
    with pytest.raises(UpdateError) as caught:
        install.swap(program)
    assert caught.value.code == "disk"
    assert (program / "measure_twice").read_bytes() == b"old"
    install.remove_old(program)  # at start: what cannot be removed stays


def test_install_failure_is_shown_not_raised(
    app, program, tmp_path, monkeypatch
):
    updater, shown = _updater(tmp_path, monkeypatch)
    updater.busy = True
    updater.quiet = False  # the user agreed to the download
    monkeypatch.setattr(install, "program_dir", lambda: program)
    monkeypatch.setattr(install, "install", lambda path, folder: ["x"])

    def refuse(command):
        raise PermissionError("no")

    monkeypatch.setattr(install, "start", refuse)
    updater.install(tmp_path / "u.tar.gz")
    assert shown == ["The update failed: disk"]
    assert not updater.busy
