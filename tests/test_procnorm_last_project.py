"""The project opened at start is one the user chose; the one the older
versions wrote for the first of the list is replaced once with example 1."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice.example import FACTORY, TAP, find_example, seed_examples
from measure_twice.store import Store
from measure_twice.ui.app import LAST, MainWindow, reset_last


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)


def window(qapp, store, settings):
    return MainWindow(store, settings)


def test_first_of_the_list_is_not_remembered(qapp, store, settings):
    seed_examples(store, settings)
    win = window(qapp, store, settings)
    assert win.current_id == find_example(store, "en", FACTORY)
    assert settings.value(LAST) is None


def test_project_the_user_chose_is_remembered(qapp, store, settings):
    seed_examples(store, settings)
    win = window(qapp, store, settings)
    tap = find_example(store, "en", TAP)
    win.projects.setCurrentIndex(win.projects.findData(tap))
    assert settings.value(LAST, type=int) == tap
    again = window(qapp, store, settings)
    assert again.current_id == tap


def test_old_last_project_is_replaced_once(qapp, store, settings):
    seed_examples(store, settings)
    tap = find_example(store, "en", TAP)
    factory = find_example(store, "en", FACTORY)
    settings.setValue(LAST, tap)
    reset_last(store, settings, "en")
    assert window(qapp, store, settings).current_id == factory
    settings.setValue(LAST, tap)
    reset_last(store, settings, "en")
    assert window(qapp, store, settings).current_id == tap
