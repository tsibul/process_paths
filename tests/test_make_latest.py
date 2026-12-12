"""Tests of `packaging/make_latest.py`; `gh` and the guard are replaced."""

import datetime
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parent.parent / "packaging" / "make_latest.py"
)


@pytest.fixture(scope="module")
def maker():
    # Loaded by path: the name `packaging` is taken by the library of the same
    # name.
    spec = importlib.util.spec_from_file_location("measure_twice_make", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _release(maker, version="1.2.3", skip=None):
    assets = [
        {"name": name, "digest": "sha256:" + "ab" * 32, "size": 100 + index}
        for index, name in enumerate(maker.asset_names(version).values())
        if name != skip
    ]
    return {"assets": assets}


def test_description_has_urls_hashes_and_sizes(maker):
    latest = maker.build_latest(
        "1.2.3",
        _release(maker),
        {"en": "Notes"},
        datetime.date(2026, 12, 12),
    )
    assert latest["format"] == 1
    assert latest["version"] == "1.2.3"
    assert latest["date"] == "2026-12-12"
    assert latest["notes"] == {"en": "Notes"}
    linux = latest["files"]["linux-x86_64"]
    assert linux["url"].endswith("/v1.2.3/measure-twice_1.2.3_amd64.deb")
    assert linux["sha256"] == "ab" * 32
    assert linux["size"] == 100


def test_missing_asset_is_named(maker):
    name = maker.asset_names("1.2.3")["windows-x86_64"]
    with pytest.raises(KeyError, match=name):
        maker.build_latest(
            "1.2.3",
            _release(maker, skip=name),
            {},
            datetime.date(2026, 12, 12),
        )


def test_main_writes_the_file(maker, tmp_path, monkeypatch):
    monkeypatch.setattr(maker, "check_release_tree", lambda root: None)
    monkeypatch.setattr(maker, "read_release", lambda tag: _release(maker))
    notes = tmp_path / "notes.json"
    notes.write_text('{"ru": "Заметки"}', encoding="utf-8")
    out = tmp_path / "latest.json"
    args = ["1.2.3", "--notes", str(notes), "--out", str(out)]
    assert maker.main(args) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["notes"] == {"ru": "Заметки"}


def test_main_stops_before_anything_when_tree_is_not_fit(
    maker, tmp_path, monkeypatch, capsys
):
    def refuse(root):
        raise maker.ReleaseGuardError("the branch is 'develop'")

    monkeypatch.setattr(maker, "check_release_tree", refuse)
    out = tmp_path / "latest.json"
    args = ["1.2.3", "--notes", str(tmp_path / "n.json"), "--out", str(out)]
    assert maker.main(args) == 1
    assert "STOP: the branch is 'develop'" in capsys.readouterr().err
    assert not out.exists()


def test_asset_without_digest_is_named(maker):
    release = _release(maker)
    release["assets"][0]["digest"] = None
    with pytest.raises(KeyError, match="no digest"):
        maker.build_latest("1.2.3", release, {}, datetime.date(2026, 12, 12))


def test_assets_option_names_both_platforms(maker, monkeypatch, capsys):
    monkeypatch.setattr(maker, "check_release_tree", lambda root: None)
    assert maker.main(["1.2.3", "--assets"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "linux-x86_64 measure-twice_1.2.3_amd64.deb",
        "windows-x86_64 measure_twice-1.2.3-windows-x86_64-setup.exe",
    ]


def test_notes_and_out_are_needed_without_assets(maker, monkeypatch):
    monkeypatch.setattr(maker, "check_release_tree", lambda root: None)
    with pytest.raises(SystemExit):
        maker.main(["1.2.3"])
