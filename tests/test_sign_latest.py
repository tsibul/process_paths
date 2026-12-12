"""Tests of `packaging/sign_latest.py` with a key made for the test."""

import base64
import importlib.util
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from measure_twice.update.errors import UpdateError
from measure_twice.update.manifest import (
    RELEASES_URL,
    find_update,
    verify_manifest,
)

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "packaging" / "sign_latest.py"
SHA = "0" * 64


@pytest.fixture(scope="module")
def signer():
    # Loaded by path: the name `packaging` is taken by the library of the same
    # name.
    spec = importlib.util.spec_from_file_location("measure_twice_sign", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def tree_is_fit(signer, monkeypatch):
    """The release guard has its own tests; here the tree is fit."""
    monkeypatch.setattr(signer, "check_release_tree", lambda root: None)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@pytest.fixture
def key(tmp_path):
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(
        Encoding.Raw, PrivateFormat.Raw, NoEncryption()
    )
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    path = tmp_path / "release.env"
    path.write_text(
        f"MT_UPDATE_SIGNING_KEY={_b64(seed)}\nMT_UPDATE_KEY_ID=t1\n",
        encoding="utf-8",
    )
    return path, {"t1": _b64(public)}


def _latest(folder: Path, version: str = "9.0.0") -> Path:
    data = {
        "format": 1,
        "version": version,
        "date": "2026-12-02",
        "notes": {"en": "New."},
        "files": {
            "linux-x86_64": {
                "url": f"{RELEASES_URL}v{version}/measure_twice-"
                f"{version}.tar.gz",
                "sha256": SHA,
                "size": 10,
            }
        },
    }
    path = folder / "latest.json"
    path.write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return path


def test_signature_is_accepted_by_the_program(signer, key, tmp_path):
    key_path, keys = key
    manifest = _latest(tmp_path)
    target = signer.sign(manifest, key_path, keys)
    assert target == tmp_path / "latest.json.sig"
    text = target.read_text(encoding="utf-8")
    assert text.startswith("t1.")
    assert text.endswith("\n")
    raw = manifest.read_bytes()
    verify_manifest(raw, text, keys)
    offer = find_update(raw, text, "0.1.3", "linux-x86_64", keys)
    assert offer.version == "9.0.0"


def test_changed_file_breaks_the_signature(signer, key, tmp_path):
    key_path, keys = key
    manifest = _latest(tmp_path)
    text = signer.sign(manifest, key_path, keys).read_text(encoding="utf-8")
    changed = manifest.read_bytes().replace(b"New.", b"Old.")
    with pytest.raises(UpdateError):
        verify_manifest(changed, text, keys)


def test_key_unknown_to_the_program_is_refused(signer, key, tmp_path):
    key_path, _keys = key
    manifest = _latest(tmp_path)
    with pytest.raises(signer.SignError):
        signer.sign(manifest, key_path)
    assert not (tmp_path / "latest.json.sig").exists()


def test_broken_description_is_refused(signer, key, tmp_path):
    key_path, keys = key
    manifest = tmp_path / "latest.json"
    manifest.write_text('{"format": 1}', encoding="utf-8")
    with pytest.raises(signer.SignError):
        signer.sign(manifest, key_path, keys)
    assert not (tmp_path / "latest.json.sig").exists()


def test_key_file_without_the_key_is_refused(signer, tmp_path):
    path = tmp_path / "release.env"
    path.write_text("MT_UPDATE_KEY_ID=t1\n", encoding="utf-8")
    with pytest.raises(signer.SignError):
        signer.read_key(path)
    path.write_text(
        "MT_UPDATE_SIGNING_KEY=abc\nMT_UPDATE_KEY_ID=t1\n", encoding="utf-8"
    )
    with pytest.raises(signer.SignError):
        signer.read_key(path)


def test_main_needs_the_key_variable(signer, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(signer.KEY_PATH_VARIABLE, raising=False)
    assert signer.main([str(_latest(tmp_path))]) == 2
    assert signer.KEY_PATH_VARIABLE in capsys.readouterr().err
    assert signer.main([]) == 2


def test_main_signs_with_the_key_from_the_variable(
    signer, key, tmp_path, monkeypatch
):
    key_path, keys = key
    monkeypatch.setenv(signer.KEY_PATH_VARIABLE, str(key_path))
    monkeypatch.setattr(signer, "RELEASE_PUBLIC_KEYS", keys)
    manifest = _latest(tmp_path)
    assert signer.main([str(manifest)]) == 0
    text = (tmp_path / "latest.json.sig").read_text(encoding="utf-8")
    verify_manifest(manifest.read_bytes(), text, keys)


def test_main_stops_when_the_tree_is_not_fit(
    signer, key, tmp_path, monkeypatch, capsys
):
    key_path, _ = key
    monkeypatch.setenv(signer.KEY_PATH_VARIABLE, str(key_path))

    def refuse(root):
        raise signer.ReleaseGuardError("the branch is 'develop'")

    monkeypatch.setattr(signer, "check_release_tree", refuse)
    assert signer.main([str(_latest(tmp_path))]) == 1
    assert "STOP: the branch is 'develop'" in capsys.readouterr().err
    assert not (tmp_path / "latest.json.sig").exists()
