# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""The built-in example projects: seeded once on the very first start.

Two examples: the manufacturing company that chooses between a warehouse and an import
(``factory.json``), the main one, and the tap (``example.json``). Each is a file in English
and ``<stem>_<lang>.json`` files with the same structure and numbers and the texts of another
window language.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings

from measure_twice.project import Project, load_file
from measure_twice.store import Store

DATA = Path(__file__).parent / "data"
TAP = "example"  # the stem of the tap files
FACTORY = "factory"  # the stem of the manufacturing company files
EXAMPLES = (FACTORY, TAP)  # the main one first: the order of seeding and of the menu

EXAMPLE_FILE = DATA / f"{TAP}.json"
EXAMPLE_NAME = "Fix a leaking tap"
FACTORY_FILE = DATA / f"{FACTORY}.json"
FACTORY_NAME = "Set up the warehouse or write an import?"
SOURCE = "en"  # the language of the English files

# The name of each example in English and in the other languages, as in their files.
NAMES = {
    TAP: {
        SOURCE: EXAMPLE_NAME,
        "ru": "Починить подтекающий кран",
        "el": "Επισκευή βρύσης που στάζει",
    },
    FACTORY: {
        SOURCE: FACTORY_NAME,
        "ru": "Настраивать склад или писать импорт?",
        "el": "Να στηθεί η αποθήκη ή να γραφτεί εισαγωγή;",
    },
}

SEEDED = "example_seeded"  # QSettings key: the examples have been offered already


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
    :return: id of the project named as the example, or ``None``.
    :rtype: int | None
    """
    name = example_name(lang, which)
    return next((info.id for info in store.list() if info.name == name), None)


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


def first_run(store: Store, settings: QSettings, lang: str = SOURCE) -> int | None:
    """Seed the examples on the very first start, once.

    :param store: the project store.
    :param settings: application settings holding the ``SEEDED`` mark.
    :param lang: the window language: the language of the examples.
    :return: id of the added main example, or ``None`` if nothing was added.
    :rtype: int | None
    """
    if settings.value(SEEDED) is not None:
        return None
    settings.setValue(SEEDED, True)
    settings.sync()
    if store.list():
        return None
    ids = [add_example(store, lang, which) for which in EXAMPLES]
    return ids[0]
