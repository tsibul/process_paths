# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""The built-in example projects: each seeded once, in every window language.

Two examples: the manufacturing company that chooses between a warehouse and an import
(``factory.json``), the main one, and the tap (``example.json``). Each is a file in English
and ``<stem>_<lang>.json`` files with the same structure and numbers and the texts of another
window language.

Every start seeds the examples this user has never had, in every window language
(:func:`seed_examples`), so an example of a new version comes by itself and a deleted one does
not come back; the list shows only those of the window language (:func:`shown`).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings

from measure_twice.i18n import LANGUAGES
from measure_twice.project import Project, load_file
from measure_twice.store import ProjectInfo, Store

DATA = Path(__file__).parent / "data"
TAP = "example"  # the stem of the tap files
FACTORY = "factory"  # the stem of the manufacturing company files
EXAMPLES = (FACTORY, TAP)  # the main one first: the order of seeding and of the menu

EXAMPLE_FILE = DATA / f"{TAP}.json"
EXAMPLE_NAME = "Example: Fix a leaking tap"
FACTORY_FILE = DATA / f"{FACTORY}.json"
FACTORY_NAME = "Example: Set up the warehouse or write an import?"
SOURCE = "en"  # the language of the English files

# The name of each example in English and in the other languages, as in their files.
NAMES = {
    TAP: {
        SOURCE: EXAMPLE_NAME,
        "ru": "Пример: Починить подтекающий кран",
        "el": "Παράδειγμα: Επισκευή βρύσης που στάζει",
    },
    FACTORY: {
        SOURCE: FACTORY_NAME,
        "ru": "Пример: Настраивать склад или писать импорт?",
        "el": "Παράδειγμα: Να στηθεί η αποθήκη ή να γραφτεί εισαγωγή;",
    },
}

# QSettings key of 0.1.3 and 0.1.4: the examples have been offered already. 0.1.3 seeded the
# tap in the window language only; 0.1.4 seeded every example in every language.
SEEDED = "example_seeded"
LEGACY = (TAP,)  # the examples the key of 0.1.3 stands for
SEEDED_EXAMPLE = (
    "examples_seeded/{which}"  # QSettings key: this example has been offered
)


def example_file(lang: str = SOURCE, which: str = TAP) -> Path:
    """The file of an example in a language.

    :param lang: the window language.
    :param which: the example: :data:`TAP` or :data:`FACTORY`.
    :return: ``<stem>_<lang>.json``, or the English file when the language has none.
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
    :return: the name of :func:`example_name` and the same name without its first word
        ("Example: "), which the examples had before.
    :rtype: set[str]
    """
    name = example_name(lang, which)
    return {name, name.split(": ", 1)[1]}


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


def find_example(store: Store, lang: str = SOURCE, which: str = TAP) -> int | None:
    """An example of a language in the store.

    :param store: the project store.
    :param lang: the window language.
    :param which: the example.
    :return: id of the project named as the example, now or before, or ``None``.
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
    """The projects to show in a window language: the examples of the others are left out.

    :param infos: the projects of the store.
    :param lang: the window language.
    :return: ``infos`` without the examples of the other languages.
    :rtype: list[ProjectInfo]
    """
    own = set().union(*(example_names(lang, which) for which in EXAMPLES))
    others = set().union(
        *(example_names(code, which) for code in LANGUAGES for which in EXAMPLES)
    )
    return [i for i in infos if i.name in own or i.name not in others]


def seeded_key(which: str) -> str:
    """The settings key that marks an example as offered.

    :param which: the example.
    :return: the key.
    :rtype: str
    """
    return SEEDED_EXAMPLE.format(which=which)


def had_example(store: Store, settings: QSettings, which: str) -> bool:
    """Whether this user has had an example: offered, in the store or seeded by 0.1.3.

    0.1.4 seeded every language, and the copies of the other languages stay hidden in the store
    when the user deletes the one of the window language.

    :param store: the project store.
    :param settings: application settings.
    :param which: the example.
    :return: ``True`` if the example must not be seeded.
    :rtype: bool
    """
    if settings.value(seeded_key(which)) is not None:
        return True
    if any(find_example(store, code, which) is not None for code in LANGUAGES):
        return True
    return which in LEGACY and settings.value(SEEDED) is not None


def seed_examples(store: Store, settings: QSettings, lang: str = SOURCE) -> int | None:
    """Seed, at every start, the examples this user has never had, in every language.

    Each example is offered once: a deleted one does not come back.

    :param store: the project store.
    :param settings: application settings holding the marks of :func:`seeded_key`.
    :param lang: the window language: its main example is opened.
    :return: id of the main example of ``lang`` when the store was empty, or ``None``.
    :rtype: int | None
    """
    empty = not store.list()
    for which in EXAMPLES:
        if not had_example(store, settings, which):
            for code in LANGUAGES:
                add_example(store, code, which)
        settings.setValue(seeded_key(which), True)
    settings.sync()
    if not empty:
        return None
    return find_example(store, lang, EXAMPLES[0])
