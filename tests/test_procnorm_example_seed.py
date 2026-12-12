"""Each window language has the two examples, the factory first, and no
example copy is ever added twice: repeated start, upgrade, reinstall."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings

from measure_twice.example import (
    EXAMPLES,
    FACTORY,
    INVOICES,
    SEEDED,
    TAP,
    add_example,
    example_name,
    find_example,
    load_example,
    seed_examples,
    seeded_key,
    shown,
)
from measure_twice.i18n import LANGUAGES
from measure_twice.store import Store

ALL = len(EXAMPLES) * len(LANGUAGES)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


def ini(tmp_path, name="s.ini"):
    return QSettings(str(tmp_path / name), QSettings.Format.IniFormat)


@pytest.fixture
def settings(tmp_path):
    return ini(tmp_path)


def names(store):
    return sorted(i.name for i in store.list())


def mine(store):
    """A project of the user."""
    project = load_example("en", TAP)
    project.name = "Mine"
    store.add(project)


def assert_every_language_complete(store):
    """Each language shows the examples first, in their order, once."""
    for lang in LANGUAGES:
        listed = [i.name for i in shown(store.list(), lang)]
        assert listed[:3] == [
            example_name(lang, FACTORY),
            example_name(lang, TAP),
            example_name(lang, INVOICES),
        ]
        for which in EXAMPLES:
            assert listed.count(example_name(lang, which)) == 1


def state_of_0_1_5(store, settings):
    """What 0.1.5 left after 0.1.3: the tap of the window language only."""
    add_example(store, "en", TAP)
    for lang in LANGUAGES:
        add_example(store, lang, FACTORY)
    settings.setValue(SEEDED, True)
    settings.setValue(seeded_key(TAP), True)
    settings.setValue(seeded_key(FACTORY), True)


def test_new_store_gets_every_example(store, settings):
    assert seed_examples(store, settings, "ru") == find_example(
        store, "ru", FACTORY
    )
    assert len(names(store)) == ALL
    assert_every_language_complete(store)


def test_repeated_start_adds_nothing(store, settings):
    seed_examples(store, settings)
    before = names(store)
    for lang in LANGUAGES:
        assert seed_examples(store, settings, lang) is None
    assert names(store) == before


def test_upgrade_from_0_1_5_completes_the_tap(store, settings):
    state_of_0_1_5(store, settings)
    assert seed_examples(store, settings) is None
    assert len(names(store)) == ALL
    assert_every_language_complete(store)
    seed_examples(store, settings, "el")
    assert len(names(store)) == ALL


def test_upgrade_from_0_1_4_adds_only_the_new_example(store, settings):
    for which in (FACTORY, TAP):
        for lang in LANGUAGES:
            add_example(store, lang, which)
    settings.setValue(SEEDED, True)
    before = names(store)
    seed_examples(store, settings)
    invoices = [example_name(lang, INVOICES) for lang in LANGUAGES]
    assert names(store) == sorted(before + invoices)
    assert_every_language_complete(store)
    seed_examples(store, settings)
    assert len(names(store)) == ALL


def test_deleted_copy_does_not_return(store, settings):
    seed_examples(store, settings)
    store.delete(find_example(store, "ru", TAP))
    seed_examples(store, settings, "ru")
    assert find_example(store, "ru", TAP) is None
    assert len(names(store)) == ALL - 1


def test_reinstall_keeping_store_and_settings_adds_nothing(
    store, settings, tmp_path
):
    seed_examples(store, settings)
    store.close()
    again = Store(tmp_path / "t.db")
    before = names(again)
    seed_examples(again, ini(tmp_path))
    assert names(again) == before
    again.close()


def test_reinstall_without_settings_adds_nothing(store, settings, tmp_path):
    seed_examples(store, settings)
    store.delete(find_example(store, "el", FACTORY))
    before = names(store)
    seed_examples(store, ini(tmp_path, "new.ini"))
    assert names(store) == before


def test_reinstall_without_store_gets_every_example(settings, tmp_path):
    state_of_0_1_5(Store(tmp_path / "old.db"), settings)
    fresh = Store(tmp_path / "new.db")
    seed_examples(fresh, settings)
    assert len(names(fresh)) == ALL
    assert_every_language_complete(fresh)
    fresh.close()


def test_projects_of_the_user_follow_the_examples(store, settings):
    mine(store)
    seed_examples(store, settings)
    for lang in LANGUAGES:
        listed = [i.name for i in shown(store.list(), lang)]
        assert listed[len(EXAMPLES) :] == ["Mine"]


def test_store_of_0_1_5_without_settings_gets_no_duplicates(
    store, settings, tmp_path
):
    state_of_0_1_5(store, settings)
    fresh = ini(tmp_path, "new.ini")
    seed_examples(store, fresh)
    seed_examples(store, fresh, "ru")
    assert len(names(store)) == ALL
    assert not any("(2)" in name for name in names(store))
    assert_every_language_complete(store)


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("which", EXAMPLES)
def test_copies_under_the_names_before_the_number_are_found(
    store, settings, lang, which
):
    """A copy named before the examples got a number is the example: it
    keeps its name, and no new copy is added beside it."""
    label, title = example_name(lang, which).split(": ", 1)
    old = f"{label.rsplit(' ', 1)[0]}: {title}"
    project = load_example(lang, which)
    project.name = old
    store.add(project)
    mine(store)
    settings.setValue(seeded_key(which), True)
    seed_examples(store, settings, lang)
    seed_examples(store, settings, lang)
    assert find_example(store, lang, which) is not None
    assert names(store).count(old) == 1
    assert example_name(lang, which) not in names(store)
    assert "Mine" in names(store)
    assert [i.name for i in shown(store.list(), lang)][0] == (
        old if which == FACTORY else example_name(lang, FACTORY)
    )
