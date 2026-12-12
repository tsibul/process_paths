"""Tests of the built-in example project of Measure Twice."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice.example import (
    EXAMPLE_FILE,
    EXAMPLE_NAME,
    FACTORY,
    EXAMPLES,
    FACTORY_NAME,
    INVOICES,
    INVOICES_NAME,
    SEEDED,
    TAP,
    add_example,
    example_name,
    find_example,
    load_example,
    seed_examples,
    store_key,
    shown,
)
from measure_twice.i18n import LANGUAGES
from measure_twice.project import load_file
from measure_twice.store import Store
from measure_twice.ui.app import build_window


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


def names(store):
    return [i.name for i in store.list()]


def test_example_file_loads_strictly():
    project, remarks = load_file(EXAMPLE_FILE)
    assert remarks == []
    assert project.name == EXAMPLE_NAME
    assert load_example().name == EXAMPLE_NAME


def test_first_run_seeds_empty_store(store, settings):
    pid = seed_examples(store, settings)
    assert (
        len(names(store)) == 9
    )  # three examples in each of the three languages
    assert sorted(i.name for i in shown(store.list())) == sorted(
        [EXAMPLE_NAME, FACTORY_NAME, INVOICES_NAME]
    )
    assert pid == find_example(
        store, which=FACTORY
    )  # the main example opens first


def test_shown_leaves_out_the_examples_of_other_languages(store, settings):
    seed_examples(store, settings)
    other, _ = load_file(EXAMPLE_FILE)
    other.name = "Mine"
    store.add(other)
    for lang in ("en", "ru", "el"):
        own = {example_name(lang, which) for which in EXAMPLES}
        assert {i.name for i in shown(store.list(), lang)} == own | {"Mine"}


def test_deleted_example_does_not_return(store, settings):
    seed_examples(store, settings)
    for info in store.list():
        store.delete(info.id)
    assert seed_examples(store, settings) is None
    assert store.list() == []


def mine(store):
    """Add a project of the user, named Mine."""
    other, _ = load_file(EXAMPLE_FILE)
    other.name = "Mine"
    return store.add(other)


def seeded_by_0_1_4(store, settings):
    """The state 0.1.4 left: every example in every language and the one
    mark."""
    for which in (FACTORY, TAP):
        for lang in LANGUAGES:
            add_example(store, lang, which)
    settings.setValue(SEEDED, True)


def test_existing_projects_without_marks_get_the_examples(store, settings):
    mine(store)
    assert (
        seed_examples(store, settings) is None
    )  # the user's project stays open
    assert len(names(store)) == 10
    assert all(
        store.mark(store_key(which, lang)) is not None
        for which in EXAMPLES
        for lang in LANGUAGES
    )


def test_store_of_0_1_3_gets_every_example_once(store, settings):
    tap = load_example("ru")
    tap.name = example_name("ru").split(": ", 1)[1]  # the name 0.1.3 gave it
    store.add(tap)
    mine(store)
    settings.setValue(SEEDED, True)
    assert seed_examples(store, settings, "ru") is None
    factory = {example_name(lang, FACTORY) for lang in LANGUAGES}
    taps = {example_name(lang) for lang in ("en", "el")}
    invoices = {example_name(lang, INVOICES) for lang in LANGUAGES}
    assert sorted(names(store)) == sorted(
        [tap.name, "Mine", *factory, *taps, *invoices]
    )
    assert seed_examples(store, settings, "ru") is None
    assert len(names(store)) == 10


def test_tap_deleted_under_0_1_3_does_not_return(store, settings):
    mine(store)
    settings.setValue(SEEDED, True)
    seed_examples(store, settings)
    assert find_example(store, which=FACTORY) is not None
    assert all(find_example(store, lang) is None for lang in LANGUAGES)


def test_store_of_0_1_4_gets_no_duplicates(store, settings):
    seeded_by_0_1_4(store, settings)
    before = names(store)
    assert seed_examples(store, settings) is None
    invoices = [example_name(lang, INVOICES) for lang in LANGUAGES]
    assert sorted(names(store)) == sorted(before + invoices)


def test_example_deleted_under_0_1_4_does_not_return(store, settings):
    seeded_by_0_1_4(store, settings)
    store.delete(find_example(store, which=FACTORY))
    seed_examples(store, settings)
    assert find_example(store, which=FACTORY) is None
    assert len(names(store)) == 8


def test_the_marks_are_kept(store, settings, tmp_path):
    seed_examples(store, settings)
    store.delete(find_example(store, which=FACTORY))
    later = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    for info in store.list():
        store.delete(info.id)
    assert seed_examples(store, later) is None
    assert store.list() == []


def test_add_example_twice_gives_one_project(store):
    first = add_example(store)
    second = add_example(store)
    assert first == second
    assert names(store) == [EXAMPLE_NAME]


def test_window_opens_on_example_comparison(app, store, settings):
    pid = seed_examples(store, settings)
    window = build_window(store, settings, pid)
    assert window.current_id == pid
    assert sorted(window.project_names()) == sorted(
        [EXAMPLE_NAME, FACTORY_NAME, INVOICES_NAME]
    )
    assert window.projects.currentText() == FACTORY_NAME
    assert window.tabs.currentWidget() is window.comparison
    window.close()


def test_packaged_example_equals_docs_example():
    docs = Path(__file__).parent.parent / "docs" / "example_tap.json"
    assert EXAMPLE_FILE.read_bytes() == docs.read_bytes()


def test_example_item_adds_example(app, store, settings):
    other, _ = load_file(EXAMPLE_FILE)
    other.name = "Mine"
    store.add(other)
    window = build_window(store, settings)
    window.tabs.setCurrentWidget(window.dictionary)
    window.example_action.trigger()
    assert sorted(names(store)) == sorted(["Mine", EXAMPLE_NAME])
    assert window.projects.currentText() == EXAMPLE_NAME
    assert window.tabs.currentWidget() is window.comparison
    assert (
        window.statusBar().currentMessage()
        == "Added Example 2: Fix a leaking tap"
    )
    window.close()


def test_example_item_selects_existing_example(app, store, settings):
    pid = add_example(store)
    other, _ = load_file(EXAMPLE_FILE)
    other.name = "Mine"
    mine = store.add(other)
    window = build_window(store, settings, mine)
    window.tabs.setCurrentWidget(window.dictionary)
    window.example_action.trigger()
    assert sorted(names(store)) == sorted(["Mine", EXAMPLE_NAME])
    assert window.current_id == pid
    assert window.tabs.currentWidget() is window.comparison
    assert (
        window.statusBar().currentMessage() == "Example is already in the list"
    )
    window.close()
