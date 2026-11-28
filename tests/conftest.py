"""Shared test setup: the windows of a test are deleted after it.

A closed window is only hidden, so the windows, dialogs and menus of every test
stayed alive till the end of the run. Qt then deleted them all at the exit,
which took longer the more there were: over two minutes after the summary of
the full run. Deleted test by test, they cost little.
"""

import pytest


@pytest.fixture(autouse=True)
def _delete_windows():
    """Delete every top-level widget left after a test, when a ``QApplication``
    runs.

    Deleted, not closed: a close could run the window's own close handling.
    """
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(scope="module")
def app():
    """The one ``QApplication`` of the run, created on first use."""
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def db(tmp_path):
    """The path of the test's database file."""
    return tmp_path / "t.db"


@pytest.fixture
def store(db):
    """An empty project store in the test's own folder."""
    from measure_twice.store import Store

    s = Store(db)
    yield s
    s.close()


@pytest.fixture
def lang(app, tmp_path, request):
    """The language of the test, its `.qm` built from the sources; English
    again after."""
    from measure_twice import i18n

    i18n.build_qm(out=tmp_path)
    i18n.apply_language(app, request.param, tmp_path)
    yield request.param
    i18n.apply_language(app, "en", tmp_path)


@pytest.fixture
def empty(app, store, monkeypatch):
    """A window with a new empty project."""
    from tests.ui_helpers import open_window, settle

    w = open_window(store)
    monkeypatch.setattr(w, "ask_name", lambda text: "Garden shed")
    w.new_action.trigger()
    settle()
    yield w
    w.close()


@pytest.fixture
def opened(monkeypatch):
    """Replace the modal exec by a stub that records the window and runs a
    given action."""
    from PySide6.QtWidgets import QDialog

    log = {"dialogs": [], "act": None}

    def exec_(dialog):
        log["dialogs"].append(dialog)
        if log["act"] is not None:
            log["act"](dialog)
        return dialog.result()

    monkeypatch.setattr(QDialog, "exec", exec_)
    return log


@pytest.fixture
def system(app):
    """Puts back the palette, the language and the light tokens after a
    test."""
    from PySide6.QtGui import QPalette

    from measure_twice import i18n
    from measure_twice.ui import style

    palette = QPalette(app.palette())
    yield app
    app.setPalette(palette)
    i18n.apply_language(app, "en")
    style.use(False)


@pytest.fixture
def russian(app, marked):
    """Russian from the module's ``marked`` translations, for one test."""
    from PySide6.QtCore import QLocale

    from measure_twice import i18n

    old = QLocale()
    i18n.apply_language(app, "ru", marked)
    yield
    i18n.apply_language(app, "en", marked)
    QLocale.setDefault(old)
