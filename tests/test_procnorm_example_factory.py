# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the second built-in example: a manufacturing company, warehouse or
import."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.calc import compare
from measure_twice.example import (
    EXAMPLE_NAME,
    FACTORY,
    FACTORY_FILE,
    FACTORY_NAME,
    add_example,
    example_file,
    example_name,
    find_example,
    load_example,
    seed_examples,
)
from measure_twice.project import load_file
from measure_twice.store import Store
from measure_twice.ui.app import MainWindow

FACTORY_RU = "Пример 1: Настраивать склад или писать импорт?"
FACTORY_EL = "Παράδειγμα 1: Να στηθεί η αποθήκη ή να γραφτεί εισαγωγή;"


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


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_factory_loads_strictly(lang):
    project, remarks = load_file(example_file(lang, FACTORY))
    assert remarks == []
    assert project.name == example_name(lang, FACTORY)
    assert load_example(lang, FACTORY).name == project.name


def test_factory_names():
    assert (
        example_name("en", FACTORY)
        == FACTORY_NAME
        == "Example 1: Set up the warehouse or write an import?"
    )
    assert example_name("ru", FACTORY) == FACTORY_RU
    assert example_name("el", FACTORY) == FACTORY_EL
    assert (
        example_file("xx", FACTORY) == FACTORY_FILE
    )  # no file: the English one


def test_factory_description_is_the_approved_one():
    description = load_example("ru", FACTORY).description
    assert description.startswith("Склад в бухгалтерской системе или импорт")
    assert description.endswith(" Данные выдуманные.")
    for lang in ("en", "ru", "el"):
        assert "(≈10 " in load_example(lang, FACTORY).description


def test_factory_never_names_the_accounting_product():
    for lang in ("en", "ru", "el"):
        text = example_file(lang, FACTORY).read_text(encoding="utf-8")
        assert "1С" not in text and "1C" not in text


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_factory_numbers(lang):
    rows = {r.code: r for r in compare(load_example(lang, FACTORY)).rows}
    assert {c: r.total for c, r in rows.items()} == {
        "B1": Decimal("0.948750"),
        "A1": Decimal("10.068900"),
    }
    assert {c: r.waiting for c, r in rows.items()} == {
        "B1": 288,
        "A1": 4320,
    }
    assert {c: r.slices[-1].total for c, r in rows.items()} == {
        "B1": 0,
        "A1": Decimal("1.5"),
    }
    assert {c: r.side for c, r in rows.items()} == {
        "B1": "own",
        "A1": "own",
    }


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_factory_has_no_side_split(lang):
    data = example_file(lang, FACTORY).read_text(encoding="utf-8")
    assert '"side"' not in data
    assert not load_example(lang, FACTORY).both_sides


def test_first_run_seeds_every_example_in_every_language(store, settings):
    pid = seed_examples(store, settings)
    assert sorted(names(store)) == sorted(
        example_name(lang, which)
        for lang in ("en", "ru", "el")
        for which in (FACTORY, "example", "invoices")
    )
    assert pid == find_example(store, which=FACTORY)
    assert EXAMPLE_NAME in names(store)


def test_add_factory_twice_gives_one_project(store):
    first = add_example(store, which=FACTORY)
    assert add_example(store, which=FACTORY) == first
    assert names(store) == [FACTORY_NAME]


def test_factory_item_adds_factory_in_the_window_language(
    app, store, monkeypatch
):
    monkeypatch.setattr(i18n, "_current", "ru")
    win = MainWindow(store)
    try:
        assert FACTORY_RU in win.factory_action.toolTip()
        win.tabs.setCurrentWidget(win.dictionary)
        win.factory_action.trigger()
        assert names(store) == [FACTORY_RU]
        assert win.projects.currentText() == FACTORY_RU
        assert win.tabs.currentWidget() is win.comparison
        win.factory_action.trigger()
        assert names(store) == [FACTORY_RU]
    finally:
        win.close()


PREFIX = {"en": "Example ", "ru": "Пример ", "el": "Παράδειγμα "}


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
@pytest.mark.parametrize("which", ["example", FACTORY, "invoices"])
def test_example_names_start_with_the_word_example(lang, which):
    name = example_name(lang, which)
    assert name.startswith(PREFIX[lang])
    assert load_example(lang, which).name == name
