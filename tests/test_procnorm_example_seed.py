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


def old_names(lang, which):
    """The names the program gave an example before: without the number,
    and without the first word too."""
    label, title = example_name(lang, which).split(": ", 1)
    return [f"{label.rsplit(' ', 1)[0]}: {title}", title]


def add_named(store, lang, which, name):
    project = load_example(lang, which)
    project.name = name
    return store.add(project)


@pytest.mark.parametrize("old", [0, 1])
@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("which", EXAMPLES)
def test_copies_under_the_names_before_get_the_name_of_now(
    store, settings, lang, which, old
):
    """A copy named as the program named the example before takes the name
    of now, and no new copy is added beside it."""
    before = old_names(lang, which)[old]
    pid = add_named(store, lang, which, before)
    updated = {i.id: i.updated for i in store.list()}[pid]
    mine(store)
    settings.setValue(seeded_key(which), True)
    seed_examples(store, settings, lang)
    seed_examples(store, settings, lang)
    assert find_example(store, lang, which) == pid
    assert store.get(pid).name == example_name(lang, which)
    assert {i.id: i.updated for i in store.list()}[pid] == updated
    assert before not in names(store)
    assert "Mine" in names(store)
    assert [i.name for i in shown(store.list(), lang)][0] == (
        example_name(lang, FACTORY)
    )


def test_name_the_user_wrote_stays(store, settings):
    """A copy the user renamed is not an example any more by its name."""
    add_named(store, "en", TAP, "Our tap")
    seed_examples(store, settings)
    assert "Our tap" in names(store)


def test_old_copy_beside_the_name_of_now_stays(store, settings):
    """When the name of now is taken, the old copy keeps its name."""
    before = old_names("en", TAP)[0]
    add_named(store, "en", TAP, before)
    add_named(store, "en", TAP, example_name("en", TAP))
    seed_examples(store, settings)
    assert before in names(store)
    assert names(store).count(example_name("en", TAP)) == 1


def test_store_of_0_1_6_gets_the_numbers(store, settings):
    """The copies 0.1.6 kept under the names of 0.1.5 get the numbers in
    every language; a project of the user named as a new one stays."""
    for lang in LANGUAGES:
        for which in EXAMPLES:
            name = example_name(lang, which)
            if which != INVOICES and not (which == TAP and lang != "en"):
                name = old_names(lang, which)[0]
            add_named(store, lang, which, name)
    add_named(store, "en", TAP, "New project")
    seed_examples(store, settings)
    for lang in LANGUAGES:
        assert [i.name for i in shown(store.list(), lang)][:3] == [
            example_name(lang, which) for which in EXAMPLES
        ]
    assert "New project" in names(store)
