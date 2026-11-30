"""Test that Inter is really loaded and its three weights are found."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
from PySide6.QtWidgets import QApplication

from measure_twice.ui import style


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_inter_is_the_family_of_the_window(app):
    assert QFontInfo(style.base_font()).family() == style.FONT_FAMILY


@pytest.mark.parametrize(
    ("bold", "weight"),
    [(False, QFont.Weight.Normal), (True, QFont.Weight.Bold)],
)
def test_regular_and_bold_files_are_used(app, bold, weight):
    info = QFontInfo(style.font(13, bold))
    assert info.family() == style.FONT_FAMILY
    assert info.bold() is bold
    assert info.weight() == int(weight)


def test_semibold_file_is_known(app):
    style.load_font()

    styles = QFontDatabase.styles(style.FONT_FAMILY)
    assert "SemiBold" in styles
