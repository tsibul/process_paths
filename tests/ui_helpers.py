"""Helpers shared by the window tests."""

import copy
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from measure_twice import i18n
from measure_twice.ui.app import MainWindow


def open_window(store, path=None, tab: str | None = None) -> MainWindow:
    """A main window of 1200 by 900, shown, with events processed.

    :param store: the project store of the window.
    :param path: a project file to load; ``None`` loads nothing.
    :param tab: the attribute name of the tab to choose (``"chains"``).
    :return: the window; the caller closes it.
    :rtype: MainWindow
    """
    w = MainWindow(store)
    if path is not None:
        assert w.load_path(path)
    w.resize(1200, 900)
    w.show()
    if tab is not None:
        w.tabs.setCurrentWidget(getattr(w, tab))
    QApplication.processEvents()
    return w


def click(button) -> None:
    """Click an enabled button and let the window react."""
    assert button.isEnabled()
    button.click()
    QApplication.processEvents()


def settle() -> None:
    """Let the window handle the events queued by the last action."""
    for _ in range(3):
        QApplication.processEvents()


def stored(store, pid) -> dict:
    """A copy of the data of a stored project."""
    return copy.deepcopy(store.get(pid).data)


def click_item(it) -> None:
    """Click the middle of a table item, then settle."""
    t = it.tableWidget()
    rect = t.visualItemRect(it)
    QTest.mouseClick(
        t.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
    )
    settle()


def alphas(img) -> set[int]:
    """The alpha values of every second pixel of every second row."""
    return {
        img.pixelColor(x, y).alpha()
        for y in range(0, img.height(), 2)
        for x in range(0, img.width(), 2)
    }


def mark_translations(tree, ts, folder) -> Path:
    """Translate every source string of ``tree`` to «string» and build the
    `.qm` of it.

    :param tree: the parsed `.ts` from ``pyside6-lupdate``.
    :param ts: the `.ts` file to write.
    :param folder: the folder of the `.ts` and the `.qm`.
    :return: ``folder``.
    :rtype: Path
    """
    for message in tree.iter("message"):
        source = message.find("source").text or ""
        translation = message.find("translation")
        translation.attrib.pop("type", None)
        if message.get("numerus") == "yes":
            for form in list(translation):
                translation.remove(form)
            for _ in range(3):
                ET.SubElement(translation, "numerusform").text = (
                    "«" + source + "»"
                )
        else:
            translation.text = "«" + source + "»"
    tree.write(ts, encoding="utf-8", xml_declaration=True)
    i18n.build_qm(folder, folder)
    return folder
