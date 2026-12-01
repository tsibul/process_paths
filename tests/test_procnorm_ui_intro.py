"""Tests of the first-run window: what the program is, `Got it` and `Don't show again`."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.ui import guide

DATA = Path(__file__).resolve().parent.parent / "measure_twice" / "data"
BUTTONS = {
    "en": ("Got it", "Don't show again"),
    "ru": ("Понятно", "Больше не показывать"),
    "el": ("Κατάλαβα", "Να μην εμφανιστεί ξανά"),
}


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
def settings(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)


@pytest.mark.parametrize("lang", ["en", "ru", "el"], indirect=True)
def test_shows_the_about_text_with_two_buttons(lang, settings):
    dialog = guide.show_intro(settings)
    try:
        assert dialog.isVisible()
        title = (DATA / f"about_{lang}.md").read_text(encoding="utf-8").splitlines()[0]
        assert title[2:] in dialog.browser.toMarkdown()
        assert "---" not in dialog.browser.toMarkdown()  # the text alone, no guide
        got_it, hide = BUTTONS[lang]
        assert dialog.close_button.text() == got_it
        assert dialog.hide_button.text() == hide
    finally:
        dialog.close()


def test_got_it_shows_it_again_next_time(app, settings):
    dialog = guide.show_intro(settings)
    dialog.close_button.click()
    assert not dialog.isVisible()
    assert settings.value(guide.INTRO_HIDDEN) is None
    again = guide.show_intro(settings)
    assert again is not None
    again.close()


def test_dont_show_again_is_kept(app, settings, tmp_path):
    dialog = guide.show_intro(settings)
    dialog.hide_button.click()
    assert not dialog.isVisible()
    later = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    assert guide.show_intro(later) is None
