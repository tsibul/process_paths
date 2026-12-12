"""An older copy of an example: the user is asked once whether to update it."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import copy
import json
from decimal import Decimal

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.example import (
    FACTORY,
    TAP,
    UPDATE_ASKED,
    add_example,
    ask_updates,
    example_name,
    outdated_example,
    seed_examples,
)
from measure_twice.store import Store
from measure_twice.ui.app import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)


class Asker:
    """Answers every question the same way and keeps the names asked about."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.names: list[str] = []

    def __call__(self, name: str) -> bool:
        self.names.append(name)
        return self.answer


def older_copy(store: Store, lang: str = "ru") -> int:
    """A copy of the factory example as an older version left it: one more
    variant."""
    id = add_example(store, lang, FACTORY)
    data = json.loads(store.text(id), parse_float=Decimal)
    extra = copy.deepcopy(data["variants"][0])
    extra["code"] = "A2"
    data["variants"].append(extra)
    store.save(id, data)
    return id


def variant_codes(store: Store, id: int) -> list[str]:
    return [v["code"] for v in json.loads(store.text(id))["variants"]]


def test_fresh_examples_ask_nothing(store, settings):
    seed_examples(store, settings, "ru")
    asker = Asker(True)
    assert not ask_updates(store, settings, "ru", asker)
    assert asker.names == []
    keys = {UPDATE_ASKED.format(which=w, lang="ru") for w in (FACTORY, TAP)}
    assert keys <= set(settings.allKeys())


def test_older_copy_is_found(store):
    id = older_copy(store)
    assert outdated_example(store, "ru", FACTORY) == id
    assert outdated_example(store, "ru", TAP) is None


def test_no_keeps_the_copy_and_asks_once(store, settings):
    id = older_copy(store)
    asker = Asker(False)
    assert not ask_updates(store, settings, "ru", asker)
    short = example_name("ru", FACTORY).split(": ", 1)[1]
    assert asker.names == [short]
    assert variant_codes(store, id) == ["B1", "A1", "A2"]
    assert not ask_updates(store, settings, "ru", asker)
    assert asker.names == [short]


def test_yes_replaces_the_copy_and_keeps_its_id(store, settings):
    id = older_copy(store)
    assert ask_updates(store, settings, "ru", Asker(True))
    assert variant_codes(store, id) == ["B1", "A1"]
    assert outdated_example(store, "ru", FACTORY) is None
    assert store.get(id).name == example_name("ru", FACTORY)


def test_edit_of_a_current_copy_asks_nothing(store, settings):
    seed_examples(store, settings, "ru")
    ask_updates(store, settings, "ru", Asker(True))
    older_copy(store)  # the same copy, edited by the user
    asker = Asker(True)
    assert not ask_updates(store, settings, "ru", asker)
    assert asker.names == []


def test_a_newer_file_asks_again(store, settings):
    older_copy(store)
    ask_updates(store, settings, "ru", Asker(False))
    settings.setValue(
        UPDATE_ASKED.format(which=FACTORY, lang="ru"), "an older file"
    )
    asker = Asker(False)
    ask_updates(store, settings, "ru", asker)
    assert len(asker.names) == 1


def test_only_the_window_language_is_asked(store, settings):
    older_copy(store, "en")
    asker = Asker(True)
    assert not ask_updates(store, settings, "ru", asker)
    assert asker.names == []


def test_window_shows_the_updated_example(app, store, settings, monkeypatch):
    id = older_copy(store, "en")
    w = MainWindow(store, settings)
    asked: list[str] = []
    monkeypatch.setattr(w, "confirm", lambda text: asked.append(text) or True)
    i18n.apply_language(app, "en")
    w.ask_example_updates()
    assert len(asked) == 1
    assert "Set up the warehouse or write an import?" in asked[0]
    assert variant_codes(store, id) == ["B1", "A1"]
    w.close()


def test_language_switch_asks_for_that_language(
    app, store, settings, monkeypatch
):
    id = older_copy(store, "ru")
    asked: list[str] = []
    monkeypatch.setattr(
        MainWindow, "confirm", lambda self, text: asked.append(text) or False
    )
    i18n.apply_language(app, "en")
    w = MainWindow(store, settings)
    w.ask_example_updates()
    assert asked == []
    new = w.choose_language("ru")
    try:
        assert len(asked) == 1
        assert variant_codes(store, id) != ["B1", "A1"]  # No keeps the copy
    finally:
        new.choose_language("en").close()
