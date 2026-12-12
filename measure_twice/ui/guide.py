# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Help: what the program is and how it works, then the user guide; and the
first-run window.

The texts are Markdown files of ``measure_twice/data``, one for every language
of the window: ``about_<lang>.md`` (what it is and how it works) and
``user_guide_<lang>.md``. A language without a file would show the English one.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QSettings
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from measure_twice import i18n

DATA = Path(__file__).resolve().parent.parent / "data"
TITLE = QT_TRANSLATE_NOOP("MainWindow", "Help")
OPEN_EXAMPLE = QT_TRANSLATE_NOOP("GuideDialog", "Open example")
INTRO_HIDDEN = (
    "intro_hidden"  # QSettings key: the first-run window is not shown again
)


def text_file(stem: str, lang: str) -> Path:
    """A text of a language.

    :param stem: ``about`` or ``user_guide``.
    :param lang: the language code.
    :return: its file, or the English one when the language has none.
    :rtype: Path
    """
    path = DATA / f"{stem}_{lang}.md"
    return path if path.is_file() else DATA / f"{stem}_{i18n.SOURCE}.md"


def guide_file(lang: str) -> Path:
    """The guide of a language.

    :param lang: the language code.
    :return: its file, or the English one when the language has none.
    :rtype: Path
    """
    return text_file("user_guide", lang)


def about_file(lang: str) -> Path:
    """What the program is and how it works, in a language.

    :param lang: the language code.
    :return: its file, or the English one when the language has none.
    :rtype: Path
    """
    return text_file("about", lang)


def help_text(lang: str) -> str:
    """Help: what the program is and how it works, then the user guide.

    :param lang: the language code.
    :return: the Markdown text.
    :rtype: str
    """
    about = about_file(lang).read_text(encoding="utf-8").rstrip()
    guide = guide_file(lang).read_text(encoding="utf-8")
    return f"{about}\n\n---\n\n{guide}"


class GuideDialog(QDialog):
    """A Markdown text in a window; it does not hold the main window.

    :param title: the window title, already translated.
    :param parent: the parent window.
    :param text: the Markdown text; Help of the window language when absent.
    :param on_example: what `Open example` does; no such button when absent.
    """

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        text: str | None = None,
        on_example: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("userGuide")
        self.setWindowTitle(title)
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        if text is None:
            text = help_text(i18n.current())
        self.browser.setMarkdown(text)
        lay.addWidget(self.browser)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        lay.addLayout(self.buttons)
        self.close_button = self.add_button(self.tr("Close"), self.accept)
        self.on_example = on_example
        self.example_button = None
        if on_example is not None:
            label = QCoreApplication.translate("GuideDialog", OPEN_EXAMPLE)
            self.example_button = self.add_button(label, self.open_example, 0)

    def add_button(self, text: str, slot, index: int = -1) -> QPushButton:
        """A button in the row under the text.

        :param text: the button text, already translated.
        :param slot: what the button does.
        :param index: its place in the row; at the end when absent, at the left
            with ``0``.
        :return: the button.
        :rtype: QPushButton
        """
        button = QPushButton(text)
        button.clicked.connect(slot)
        self.buttons.insertWidget(index, button)
        return button

    def open_example(self) -> None:
        """Open the main example in the main window."""
        self.on_example()


class IntroDialog(GuideDialog):
    """The first-run window: what the program is and how it works.

    It comes at every start until `Don't show again`.

    :param settings: application settings holding :data:`INTRO_HIDDEN`.
    :param parent: the main window.
    :param on_example: what `Open example` does; no such button when absent.
    """

    def __init__(
        self,
        settings: QSettings,
        parent: QWidget | None = None,
        on_example: Callable[[], None] | None = None,
    ) -> None:
        text = about_file(i18n.current()).read_text(encoding="utf-8")
        super().__init__("Measure Twice", parent, text, on_example)
        self.setObjectName("intro")
        self.settings = settings
        self.close_button.setText(self.tr("Got it"))
        place = self.buttons.indexOf(self.close_button)  # before `Got it`
        self.hide_button = self.add_button(
            self.tr("Don't show again"), self.hide_for_good, place
        )
        self.close_button.setDefault(True)

    def open_example(self) -> None:
        """Open the main example and close the window: the example is the next
        thing to see."""
        super().open_example()
        self.accept()

    def hide_for_good(self) -> None:
        """Keep the choice and close the window."""
        self.settings.setValue(INTRO_HIDDEN, True)
        self.settings.sync()
        self.accept()


def show_intro(
    settings: QSettings,
    parent: QWidget | None = None,
    on_example: Callable[[], None] | None = None,
) -> IntroDialog | None:
    """Show the first-run window unless the user asked not to.

    :param settings: application settings.
    :param parent: the main window.
    :param on_example: what `Open example` does; no such button when absent.
    :return: the window shown, or ``None``.
    :rtype: IntroDialog | None
    """
    if settings.value(INTRO_HIDDEN) is not None:
        return None
    dialog = IntroDialog(settings, parent, on_example)
    dialog.show()
    return dialog
