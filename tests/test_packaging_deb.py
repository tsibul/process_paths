"""Tests of the ``.deb`` package (``packaging/build_deb.py``) and of the signed
apt index (``packaging/apt_index.py``), on a stand-in program folder with a
throwaway key. The last test runs apt-get as the user against a local server
that redirects the package, as the site redirects it to the GitHub release."""

import http.server
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
from functools import partial
from pathlib import Path

import pytest

from measure_twice.update import install

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging"
APT_INDEX = PACKAGING / "apt_index.py"
VERSION = "0.1.99"
NAME = "measure-twice"

pytestmark = [
    pytest.mark.skipif(sys.platform != "linux", reason="packages for Linux"),
    pytest.mark.skipif(
        not all(shutil.which(tool) for tool in ("dpkg-deb", "gpg", "gpgv")),
        reason="dpkg-deb and gpg are needed",
    ),
]


@pytest.fixture(scope="module")
def build_deb():
    # Loaded by path: the name `packaging` is taken by the library of the same
    # name.
    spec = importlib.util.spec_from_file_location(
        "measure_twice_build_deb", PACKAGING / "build_deb.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    """A stand-in of the built program folder ``dist/measure_twice``."""
    folder = tmp_path_factory.mktemp("dist") / "measure_twice"
    data = folder / "_internal" / "measure_twice" / "data"
    data.mkdir(parents=True)
    (data / "icon.svg").write_text("<svg/>\n", encoding="utf-8")
    (folder / "measure_twice").write_text(
        "#!/bin/sh\necho started\n", encoding="utf-8"
    )
    (folder / "measure_twice").chmod(0o755)
    return folder


@pytest.fixture(scope="module")
def deb(build_deb, program, tmp_path_factory):
    return build_deb.build(program, VERSION, tmp_path_factory.mktemp("out"))


def _field(deb: Path, name: str) -> str:
    return subprocess.run(
        ["dpkg-deb", "--field", str(deb), name],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _file_text(deb: Path, path: str) -> str:
    """Text of one file of the package."""
    listing = subprocess.run(
        ["dpkg-deb", "--fsys-tarfile", str(deb)],
        check=True,
        capture_output=True,
    ).stdout
    return subprocess.run(
        ["tar", "-xOf", "-", f".{path}"],
        input=listing,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8")


def test_package_is_named_by_version(deb):
    assert deb.name == f"{NAME}_{VERSION}_amd64.deb"
    assert _field(deb, "Package") == NAME
    assert _field(deb, "Version") == VERSION
    assert _field(deb, "Architecture") == "amd64"
    assert "libxcb-cursor0" in _field(deb, "Depends")


def test_package_holds_program_command_menu_entry_and_icon(deb):
    listing = subprocess.run(
        ["dpkg-deb", "--contents", str(deb)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "root/root" in listing
    assert "rwxrwx" not in listing.replace("lrwxrwxrwx", "")
    assert f"./opt/{NAME}/measure_twice\n" in listing
    assert f"./usr/bin/{NAME} -> /opt/{NAME}/measure_twice" in listing
    assert f"./usr/share/icons/hicolor/scalable/apps/{NAME}.svg" in listing
    entry = _file_text(deb, f"/usr/share/applications/{NAME}.desktop")
    assert f"Exec=/opt/{NAME}/measure_twice\n" in entry
    assert f"Icon={NAME}\n" in entry


def test_package_mark_is_the_one_the_program_reads(build_deb, deb, program):
    assert build_deb.PACKAGE_FILE == install.PACKAGE_FILE
    assert _file_text(deb, f"/opt/{NAME}/{install.PACKAGE_FILE}") == "deb\n"
    # The built folder, packed as the .tar.gz, stays without the mark.
    assert not install.installed_by_package(program)


def test_wrong_version_makes_no_package(build_deb, program, tmp_path):
    with pytest.raises(ValueError):
        build_deb.build(program, "0.1", tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture(scope="module")
def keyring(tmp_path_factory):
    """A throwaway gpg home with one signing key without a passphrase.

    :return: the environment with ``GNUPGHOME`` and the key fingerprint.
    :rtype: tuple[dict[str, str], str]
    """
    home = tmp_path_factory.mktemp("gnupg")
    home.chmod(0o700)
    env = {**os.environ, "GNUPGHOME": str(home)}
    subprocess.run(
        [
            "gpg",
            "--batch",
            "--passphrase",
            "",
            "--quick-generate-key",
            "Test packages <test@example.invalid>",
            "ed25519",
            "sign",
            "never",
        ],
        env=env,
        check=True,
        capture_output=True,
    )
    colons = subprocess.run(
        ["gpg", "--batch", "--with-colons", "--list-secret-keys"],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    fingerprint = next(
        line.split(":")[9]
        for line in colons.splitlines()
        if line.startswith("fpr")
    )
    yield env, fingerprint
    subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, check=False)


@pytest.fixture(scope="module")
def index(deb, keyring, tmp_path_factory):
    """The signed index of the package.

    :return: the folder of the index.
    :rtype: Path
    """
    env, fingerprint = keyring
    out = tmp_path_factory.mktemp("apt")
    subprocess.run(
        [
            sys.executable,
            str(APT_INDEX),
            "--key",
            fingerprint,
            "--out",
            str(out),
            str(deb),
        ],
        env=env,
        check=True,
        capture_output=True,
    )
    return out


def test_index_lists_the_package_in_the_pool_of_its_release(index, deb):
    packages = (index / "dists/stable/main/binary-amd64/Packages").read_text(
        encoding="utf-8"
    )
    assert f"Package: {NAME}\n" in packages
    assert f"Filename: pool/v{VERSION}/{deb.name}\n" in packages
    assert f"Size: {deb.stat().st_size}\n" in packages


def test_index_is_signed_and_exports_only_the_public_key(index, keyring):
    env, _fingerprint = keyring
    suite = index / "dists/stable"
    in_release = (suite / "InRelease").read_text(encoding="utf-8")
    assert in_release.startswith("-----BEGIN PGP SIGNED MESSAGE-----")
    assert "Origin: Measure Twice\n" in in_release
    public_key = index / f"{NAME}.gpg"
    subprocess.run(
        [
            "gpgv",
            "--keyring",
            str(public_key),
            str(suite / "Release.gpg"),
            str(suite / "Release"),
        ],
        check=True,
        capture_output=True,
    )
    exported = subprocess.run(
        ["gpg", "--batch", "--list-packets", str(public_key)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert ":public key packet:" in exported
    assert "secret key packet" not in exported


#: The path of the index on the site, as in ``packaging/publish_apt.sh``.
SITE_PATH = "/apt/measure-twice/"


class _Site(http.server.SimpleHTTPRequestHandler):
    """The site and GitHub in one: the index under :data:`SITE_PATH`, its
    ``pool/`` redirected to ``/releases/<tag>/<file>``, which gives the
    package."""

    def do_GET(self):
        pool = SITE_PATH + "pool/"
        if self.path.startswith(pool):
            self.send_response(302)
            self.send_header("Location", "/releases/" + self.path[len(pool) :])
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, format, *args):
        pass


@pytest.mark.skipif(not shutil.which("apt-get"), reason="apt-get is needed")
def test_apt_downloads_from_the_index_through_the_redirect(
    index, deb, tmp_path
):
    served = tmp_path / "served"
    shutil.copytree(index, served / SITE_PATH.strip("/"))
    release = served / "releases" / f"v{VERSION}"
    release.mkdir(parents=True)
    shutil.copy(deb, release / deb.name)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(_Site, directory=str(served))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        state = tmp_path / "state"
        cache = tmp_path / "cache"
        (state / "lists" / "partial").mkdir(parents=True)
        (cache / "archives" / "partial").mkdir(parents=True)
        sources = tmp_path / "sources.list"
        sources.write_text(
            f"deb [signed-by={index / f'{NAME}.gpg'}] "
            f"http://127.0.0.1:{server.server_port}{SITE_PATH.rstrip('/')} "
            "stable main\n",
            encoding="utf-8",
        )
        options = [
            f"-oDir::Etc::sourcelist={sources}",
            "-oDir::Etc::sourceparts=-",
            f"-oDir::State={state}",
            "-oDir::State::status=/var/lib/dpkg/status",
            f"-oDir::Cache={cache}",
            "-oDebug::NoLocking=1",
            "-oAPT::Architecture=amd64",
        ]
        subprocess.run(
            ["apt-get", *options, "update"], check=True, capture_output=True
        )
        downloads = tmp_path / "downloads"
        downloads.mkdir()
        subprocess.run(
            ["apt-get", *options, "download", NAME],
            cwd=downloads,
            check=True,
            capture_output=True,
        )
    finally:
        server.shutdown()
    assert (downloads / deb.name).read_bytes() == deb.read_bytes()
