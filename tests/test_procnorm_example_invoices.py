# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the third built-in example: supplier invoices read by a program or
by a person with a language model."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

import pytest
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.calc import compare
from measure_twice.example import (
    EXAMPLES,
    INVOICES,
    INVOICES_NAME,
    add_example,
    example_file,
    example_name,
    load_example,
)
from measure_twice.project import load_file
from measure_twice.store import Store
from measure_twice.ui.app import MainWindow

INVOICES_RU = (
    "Пример 3: Счета поставщиков — программой или вручную с языковой моделью?"
)
INVOICES_EL = (
    "Παράδειγμα 3: Τιμολόγια προμηθευτών — με πρόγραμμα ή χειροκίνητα με"
    " γλωσσικό μοντέλο;"
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


def names(store):
    return [i.name for i in store.list()]


def test_invoices_come_third():
    assert EXAMPLES.index(INVOICES) == 2


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_invoices_load_strictly(lang):
    project, remarks = load_file(example_file(lang, INVOICES))
    assert remarks == []
    assert project.name == example_name(lang, INVOICES)


def test_invoices_names():
    assert example_name("en", INVOICES) == INVOICES_NAME
    assert INVOICES_NAME.startswith("Example 3: Supplier invoices")
    assert example_name("ru", INVOICES) == INVOICES_RU
    assert example_name("el", INVOICES) == INVOICES_EL


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_invoices_numbers(lang):
    rows = {r.code: r for r in compare(load_example(lang, INVOICES)).rows}
    assert {c: r.total for c, r in rows.items()} == {
        "A": Decimal("1013"),
        "B": Decimal("1516"),
    }
    assert {c: sorted(r.labour.values()) for c, r in rows.items()} == {
        "A": [Decimal("103"), Decimal("910")],
        "B": [Decimal("103"), Decimal("1413")],
    }
    assert {c: r.slices[-1].total for c, r in rows.items()} == {
        "A": Decimal("1"),
        "B": Decimal("7"),
    }
    assert {c: len(r.slices[-1].skips) for c, r in rows.items()} == {
        "A": 1,
        "B": 3,
    }
    assert {c: r.side for c, r in rows.items()} == {
        "A": "own",
        "B": "other",
    }


@pytest.mark.parametrize("lang", ["en", "ru", "el"])
def test_invoices_show_the_uncounted_errors(lang):
    result = compare(load_example(lang, INVOICES))
    assert result.both_sides
    assert {k: len(v) for k, v in result.uncounted_errors.items()} == {
        "no_state": 4,
        "no_axis": 3,
    }


def test_invoices_name_no_language_model():
    for lang in ("en", "ru", "el"):
        text = example_file(lang, INVOICES).read_text(encoding="utf-8")
        for brand in ("GPT", "Claude", "Gemini", "Copilot"):
            assert brand not in text


def test_translations_keep_the_structure():
    english = load_example("en", INVOICES)
    for lang in ("ru", "el"):
        other = load_example(lang, INVOICES)
        assert [v["code"] for v in other.data["variants"]] == [
            v["code"] for v in english.data["variants"]
        ]
        assert [len(v["calls"]) for v in other.data["variants"]] == [
            len(v["calls"]) for v in english.data["variants"]
        ]


def test_add_invoices_twice_gives_one_project(store):
    first = add_example(store, which=INVOICES)
    assert add_example(store, which=INVOICES) == first
    assert names(store) == [INVOICES_NAME]


def test_invoices_item_adds_invoices_in_the_window_language(
    app, store, monkeypatch
):
    monkeypatch.setattr(i18n, "_current", "el")
    win = MainWindow(store)
    try:
        assert INVOICES_EL in win.invoices_action.toolTip()
        actions = win.example_menu.actions()
        assert actions.index(win.invoices_action) == 2
        win.tabs.setCurrentWidget(win.dictionary)
        win.invoices_action.trigger()
        assert names(store) == [INVOICES_EL]
        assert win.projects.currentText() == INVOICES_EL
        assert win.tabs.currentWidget() is win.comparison
        win.invoices_action.trigger()
        assert names(store) == [INVOICES_EL]
    finally:
        win.close()
