# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""The built-in example projects: each seeded once, in every window language.

Three examples: the manufacturing company that chooses between a warehouse
and an import (``factory.json``), the main one, the tap (``example.json``) and
the supplier invoices read by a program or by a person with a language model
(``invoices.json``). Each is a file in English and ``<stem>_<lang>.json``
files with the same structure and numbers and the texts of another window
language.

Every start seeds each example in each window language it was never offered
in (:func:`seed_examples`), so an example of a new version comes by itself, a
deleted one does not come back and none is added twice; the list shows only
those of the window language, the main one first (:func:`shown`).

A copy of an example older than the file of this version is never overwritten
silently: the user is asked once for each new file (:func:`ask_updates`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSettings

from measure_twice.i18n import LANGUAGES
from measure_twice.project import Project, load_file
from measure_twice.store import ProjectInfo, Store, dumps

DATA = Path(__file__).parent / "data"
TAP = "example"  # the stem of the tap files
FACTORY = "factory"  # the stem of the manufacturing company files
INVOICES = "invoices"  # the stem of the supplier invoice files
EXAMPLES = (
    FACTORY,
    TAP,
    INVOICES,
)  # the main one first: the order of seeding and of the menu

EXAMPLE_FILE = DATA / f"{TAP}.json"
EXAMPLE_NAME = "Example 2: Fix a leaking tap"
FACTORY_FILE = DATA / f"{FACTORY}.json"
FACTORY_NAME = "Example 1: Set up the warehouse or write an import?"
INVOICES_NAME = (
    "Example 3: Supplier invoices — by a program, or by hand with a language"
    " model?"
)
SOURCE = "en"  # the language of the English files

# The name of each example in English and in the other languages, as in their
# files.
NAMES = {
    TAP: {
        SOURCE: EXAMPLE_NAME,
        "ru": "Пример 2: Починить подтекающий кран",
        "el": "Παράδειγμα 2: Επισκευή βρύσης που στάζει",
    },
    FACTORY: {
        SOURCE: FACTORY_NAME,
        "ru": "Пример 1: Настраивать склад или писать импорт?",
        "el": "Παράδειγμα 1: Να στηθεί η αποθήκη ή να γραφτεί εισαγωγή;",
    },
    INVOICES: {
        SOURCE: INVOICES_NAME,
        "ru": "Пример 3: Счета поставщиков — программой или вручную с"
        " языковой моделью?",
        "el": "Παράδειγμα 3: Τιμολόγια προμηθευτών — με πρόγραμμα ή"
        " χειροκίνητα με γλωσσικό μοντέλο;",
    },
}

# QSettings key of 0.1.3 and 0.1.4: the examples have been offered already.
# 0.1.3 seeded the tap in the window language only; 0.1.4 seeded every example
# in every language.
SEEDED = "example_seeded"
LEGACY = (TAP,)  # the examples the key of 0.1.3 stands for
# QSettings key of 0.1.4 and 0.1.5: this example has been offered, in some
# language.
SEEDED_EXAMPLE = "examples_seeded/{which}"
# The key in the store: this example has been offered in this language.
OFFERED = "example_offered/{which}/{lang}"
# QSettings key: the hash of the example file the user has, or was asked to
# update to.
UPDATE_ASKED = "examples_update_asked/{which}_{lang}"


def example_file(lang: str = SOURCE, which: str = TAP) -> Path:
    """The file of an example in a language.

    :param lang: the window language.
    :param which: the example: one of :data:`EXAMPLES`.
    :return: ``<stem>_<lang>.json``, or the English file when the language has
        none.
    :rtype: Path
    """
    english = DATA / f"{which}.json"
    path = DATA / f"{which}_{lang}.json"
    return path if lang != SOURCE and path.exists() else english


def example_name(lang: str = SOURCE, which: str = TAP) -> str:
    """The name of an example in a language.

    :param lang: the window language.
    :param which: the example.
    :return: the name of the project in :func:`example_file`.
    :rtype: str
    """
    if example_file(lang, which).stem == which:
        return NAMES[which][SOURCE]
    return NAMES[which][lang]


def example_names(lang: str = SOURCE, which: str = TAP) -> set[str]:
    """The names an example of a language may have in the store.

    :param lang: the window language.
    :param which: the example.
    :return: the name of :func:`example_name` and the names the examples had
        before: without the number ("Example: ...", up to 0.1.5) and without
        the first word too (up to 0.1.3). Such a copy keeps its name.
    :rtype: set[str]
    """
    name = example_name(lang, which)
    label, title = name.split(": ", 1)
    word = label.rsplit(" ", 1)[0]
    return {name, f"{word}: {title}", title}


def load_example(lang: str = SOURCE, which: str = TAP) -> Project:
    """Read the file of an example.

    :param lang: the window language.
    :param which: the example.
    :return: the example project.
    :rtype: Project
    :raises RuntimeError: if the file has remarks.
    """
    project, remarks = load_file(example_file(lang, which))
    if project is None or remarks:
        raise RuntimeError(f"The example project is broken: {remarks}")
    return project


def find_example(
    store: Store, lang: str = SOURCE, which: str = TAP
) -> int | None:
    """An example of a language in the store.

    :param store: the project store.
    :param lang: the window language.
    :param which: the example.
    :return: id of the project named as the example, now or before, or
        ``None``.
    :rtype: int | None
    """
    names = example_names(lang, which)
    return next((info.id for info in store.list() if info.name in names), None)


def add_example(store: Store, lang: str = SOURCE, which: str = TAP) -> int:
    """Add an example of a language to the store unless it is there already.

    An example of another language in the store is left as it is.

    :param store: the project store.
    :param lang: the window language.
    :param which: the example.
    :return: id of the example project.
    :rtype: int
    """
    present = find_example(store, lang, which)
    if present is not None:
        return present
    return store.add(load_example(lang, which))


def shown(infos: list[ProjectInfo], lang: str = SOURCE) -> list[ProjectInfo]:
    """The projects to show in a window language: the examples of the others
    are left out.

    :param infos: the projects of the store.
    :param lang: the window language.
    :return: the examples of ``lang`` in the order of :data:`EXAMPLES`, then
        the other projects in their order, without the examples of the other
        languages.
    :rtype: list[ProjectInfo]
    """
    own = set().union(*(example_names(lang, which) for which in EXAMPLES))
    others = set().union(
        *(
            example_names(code, which)
            for code in LANGUAGES
            for which in EXAMPLES
        )
    )
    rank = {
        name: n
        for n, which in enumerate(EXAMPLES)
        for name in example_names(lang, which)
    }
    kept = [i for i in infos if i.name in own or i.name not in others]
    return sorted(kept, key=lambda i: rank.get(i.name, len(EXAMPLES)))


def seeded_key(which: str) -> str:
    """The settings key of 0.1.4 and 0.1.5 that marks an example as
    offered.

    :param which: the example.
    :return: the key.
    :rtype: str
    """
    return SEEDED_EXAMPLE.format(which=which)


def store_key(which: str, lang: str) -> str:
    """The key, kept in the store, that marks an example of a language as
    offered.

    :param which: the example.
    :param lang: the language.
    :return: the key.
    :rtype: str
    """
    return OFFERED.format(which=which, lang=lang)


def deleted_before(store: Store, settings: QSettings, which: str) -> bool:
    """Whether the copies of an example missing now were deleted by the user
    under 0.1.3 to 0.1.5.

    Those versions marked in their settings that examples were offered, not
    each language. 0.1.4 and 0.1.5 seeded every language, so a missing copy
    was deleted. The tap of 0.1.3 is the exception: it was seeded in the
    window language only, so while a copy of it is left, the other languages
    never had one.

    :param store: the project store.
    :param settings: application settings with the marks of those versions.
    :param which: the example.
    :return: ``True`` if the missing copies must not come back.
    :rtype: bool
    """
    present = any(
        find_example(store, code, which) is not None for code in LANGUAGES
    )
    seeded = settings.value(SEEDED) is not None
    if which in LEGACY and seeded and present:
        return False
    if settings.value(seeded_key(which)) is not None:
        return True
    return seeded and (which in LEGACY or present)


def rename_examples(store: Store) -> None:
    """Give the copies named as an example was before its name of now.

    Only a name the program gave (:func:`example_names`) is changed: a name
    the user wrote is not one of them. A copy stays as it is when the name of
    now is taken.

    :param store: the project store.
    """
    for which in EXAMPLES:
        for code in LANGUAGES:
            name = example_name(code, which)
            infos = store.list()
            if any(i.name == name for i in infos):
                continue
            old = example_names(code, which) - {name}
            present = next((i.id for i in infos if i.name in old), None)
            if present is not None:
                store.rename(present, name)


def seed_examples(
    store: Store, settings: QSettings, lang: str = SOURCE
) -> int | None:
    """Seed, at every start, each example in each language it was never
    offered in.

    Each copy is offered once, marked in the store: a deleted one does not
    come back, and a copy already in the store is never added again. The
    marks of 0.1.3 to 0.1.5 in the settings tell only that an example was
    offered (:func:`deleted_before`). A store with no projects and no marks
    is new and gets every example.

    :param store: the project store.
    :param settings: application settings with the marks of older versions.
    :param lang: the window language: its main example is opened.
    :return: id of the main example of ``lang`` when the store was empty, or
        ``None``.
    :rtype: int | None
    """
    empty = not store.list()
    rename_examples(store)
    for which in EXAMPLES:
        deleted = not empty and deleted_before(store, settings, which)
        for code in LANGUAGES:
            key = store_key(which, code)
            if store.mark(key) is not None:
                continue
            if not deleted:
                add_example(store, code, which)
            store.set_mark(key, "1")
    if not empty:
        return None
    return find_example(store, lang, EXAMPLES[0])


def _content(data: dict) -> str:
    """The project data without its name: a name may have got a number in the
    store."""
    return dumps({k: v for k, v in data.items() if k != "name"})


def outdated_example(
    store: Store, lang: str = SOURCE, which: str = TAP
) -> int | None:
    """The stored copy of an example that differs from the file of this
    version.

    :param store: the project store.
    :param lang: the window language.
    :param which: the example.
    :return: id of the copy, or ``None`` when there is none or it is the same
        as the file.
    :rtype: int | None
    """
    present = find_example(store, lang, which)
    if present is None:
        return None
    if _content(store.get(present).data) == _content(
        load_example(lang, which).data
    ):
        return None
    return present


def ask_updates(
    store: Store,
    settings: QSettings,
    lang: str,
    ask: Callable[[str], bool],
) -> bool:
    """Ask once for each example file of this version whether to update an
    older copy.

    A copy the same as the file, or no copy, marks the file as had, so a later
    edit of the copy asks nothing until a newer file comes. Yes replaces the
    copy, keeping its id; no keeps it.

    :param store: the project store.
    :param settings: application settings holding the marks of
        :data:`UPDATE_ASKED`.
    :param lang: the window language: only its copies are looked at.
    :param ask: asks the user with the name of the example; ``True`` means yes.
    :return: ``True`` if a copy was replaced.
    :rtype: bool
    """
    replaced = False
    for which in EXAMPLES:
        key = UPDATE_ASKED.format(which=which, lang=lang)
        mark = hashlib.sha256(
            example_file(lang, which).read_bytes()
        ).hexdigest()
        if settings.value(key) == mark:
            continue
        present = outdated_example(store, lang, which)
        if present is not None and ask(
            example_name(lang, which).split(": ", 1)[-1]
        ):
            store.replace(present, load_example(lang, which))
            replaced = True
        settings.setValue(key, mark)
    settings.sync()
    return replaced
