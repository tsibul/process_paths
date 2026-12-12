"""Tests of the user guide: the `More` menu item, the window, the files, the
names in the text."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.example import FACTORY, example_name
from measure_twice.store import Store
from measure_twice.ui import guide
from measure_twice.ui.app import MainWindow

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "measure_twice" / "data"
ITEM = {"en": "Help", "ru": "Справка", "el": "Βοήθεια"}
OPEN_EXAMPLE = {
    "en": "Open example",
    "ru": "Открыть пример",
    "el": "Άνοιγμα παραδείγματος",
}
# The title of the text "what it is and how it works", which Help shows before
# the guide.
ABOUT = {
    lang: (DATA / f"about_{lang}.md")
    .read_text(encoding="utf-8")
    .splitlines()[0][2:]
    for lang in ("en", "ru", "el")
}
HEADING = {"en": "user guide", "ru": "руководство", "el": "οδηγός χρήσης"}
# The names of buttons, tabs and menu items the guide mentions, as the program
# has them.
NAMES = (
    "✦ Add with AI",
    "+ New ▾",
    "More ▾",
    "Paste AI answer…",
    "From file…",
    "Empty",
    "Example",
    "Export to file…",
    "Duplicate",
    "Replace from file…",
    "Delete…",
    "Dictionary",
    "Normalization && variants",
    "Comparison",
    "Step chains",
    "Copy prompt",
    "Next step",
    "Load file",
    "Load",
    "Compare steps",
    "Export table (Markdown)",
    "Export table (CSV)",
    "Copy table",
    "Report (PDF)…",
    "Side:",
    "All",
    "Back to table",
    "Add a process with AI",
    "Paste the AI’s answer",
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def lang(app, tmp_path, request):
    i18n.build_qm(out=tmp_path)
    i18n.apply_language(app, request.param, tmp_path)
    yield request.param
    i18n.apply_language(app, "en", tmp_path)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "p.db")
    yield s
    s.close()


def _window(store, tmp_path) -> MainWindow:
    return MainWindow(
        store, QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    )


def _translations(code: str) -> dict[str, set[str]]:
    """Source text to its shown texts: the source itself for English, else the
    `.ts` ones."""
    if code == "en":
        return {}
    out: dict[str, set[str]] = {}
    root = ET.parse(
        ROOT / "measure_twice" / "i18n" / f"measure_twice_{code}.ts"
    ).getroot()
    for message in root.iter("message"):
        text = message.find("translation").text
        if text:
            out.setdefault(message.find("source").text, set()).add(text)
    return out


def _shown(code: str, source: str) -> set[str]:
    texts = (
        {source} if code == "en" else _translations(code).get(source, set())
    )
    return {t.replace("&&", "&") for t in texts}


@pytest.mark.parametrize("lang", ["en", "ru", "el"], indirect=True)
def test_no_menu_item(lang, store, tmp_path):
    """Help opens from the ? button only, not from More."""
    w = _window(store, tmp_path)
    texts = [a.text() for a in w.more_menu.actions()]
    assert ITEM[lang] not in texts
    assert w.help_button.isEnabled()  # also with no project open
    w.close()


@pytest.mark.parametrize("lang", ["en", "ru", "el"], indirect=True)
def test_window_text(lang, store, tmp_path):
    w = _window(store, tmp_path)
    w.help_button.click()
    dialog = w.guide_dialog
    assert dialog.isVisible()
    text = dialog.browser.toMarkdown()
    assert HEADING[lang] in text.lower()
    assert len(text) > 2000  # the whole guide, not a part
    assert text.index(ABOUT[lang]) < text.lower().index(
        HEADING[lang]
    )  # about first
    assert dialog.windowTitle() == ITEM[lang]
    dialog.close()
    w.close()


def test_guide_file_by_language():
    assert guide.guide_file("el") == DATA / "user_guide_el.md"
    assert (
        guide.guide_file("xx") == DATA / "user_guide_en.md"
    )  # unknown: English
    assert guide.guide_file("ru") == DATA / "user_guide_ru.md"
    assert guide.guide_file("en") == DATA / "user_guide_en.md"


def test_files_in_build():
    for lang in i18n.LANGUAGES:
        assert (DATA / f"user_guide_{lang}.md").is_file()
    assert not list(
        (ROOT / "docs").glob("user_guide_*")
    )  # one copy, in the data folder
    spec = (ROOT / "packaging" / "measure_twice.spec").read_text(
        encoding="utf-8"
    )
    assert (
        '(PACKAGE / "data").iterdir()' in spec
    )  # every file of the data folder goes in


@pytest.mark.parametrize("code", list(i18n.LANGUAGES))
def test_names_match_program(code):
    text = (DATA / f"user_guide_{code}.md").read_text(encoding="utf-8")
    for line in text.splitlines():
        assert len(line) <= 100, line
    mentioned = set(re.findall(r"\*\*(.+?)\*\*", text, flags=re.DOTALL))
    mentioned = {" ".join(m.split()) for m in mentioned}
    known = set()
    for source in NAMES:
        known |= _shown(code, source)
    known |= {code.upper() + " ▾" for code in ("en", "ru", "el")}
    known |= {ITEM[code], "?", {"en": "New", "ru": "Новый", "el": "Νέα"}[code]}
    assert mentioned - known == set()
    for source in NAMES:
        assert _shown(code, source) & mentioned, source


@pytest.mark.parametrize(
    "code", [c for c in i18n.LANGUAGES if c != i18n.SOURCE]
)
def test_every_language_has_its_guide(code):
    english = (DATA / f"user_guide_{i18n.SOURCE}.md").read_text(
        encoding="utf-8"
    )
    path = DATA / f"user_guide_{code}.md"
    assert path.is_file()
    assert path.read_text(encoding="utf-8") != english
    assert guide.guide_file(code) == path


# The sentences of the Language section that said Greek shows the English
# guide.
FALLBACK = ("for Greek", "для греческого", "only in English", "английское")


@pytest.mark.parametrize("code", list(i18n.LANGUAGES))
def test_language_section_is_current(code):
    text = (DATA / f"user_guide_{code}.md").read_text(encoding="utf-8")
    section = re.split(r"^## ", text, flags=re.MULTILINE)[
        -1
    ]  # Language is the last section
    for name in i18n.LANGUAGES.values():
        assert name in section, name
    for phrase in FALLBACK:
        assert phrase not in section, phrase


@pytest.mark.parametrize("lang", ["en", "ru", "el"], indirect=True)
def test_help_button(lang, store, tmp_path):
    w = _window(store, tmp_path)
    assert w.help_button.text() == "?"
    assert w.help_button.toolTip() == ITEM[lang]
    w.help_button.click()
    assert w.guide_dialog.isVisible()
    assert w.guide_dialog.windowTitle() == ITEM[lang]
    w.guide_dialog.close()
    w.close()


@pytest.mark.parametrize("lang", ["en", "ru", "el"], indirect=True)
def test_help_opens_the_main_example(lang, store, tmp_path):
    w = _window(store, tmp_path)
    w.help_button.click()
    dialog = w.guide_dialog
    assert dialog.example_button.text() == OPEN_EXAMPLE[lang]
    dialog.example_button.click()
    assert store.get(w.current_id).name == example_name(lang, FACTORY)
    assert w.tabs.currentWidget() is w.comparison
    assert dialog.isVisible()  # Help stays beside the window
    dialog.close()
    w.close()


def test_about_file_by_language():
    for lang in i18n.LANGUAGES:
        assert guide.about_file(lang) == DATA / f"about_{lang}.md"
    assert guide.about_file("xx") == DATA / "about_en.md"
