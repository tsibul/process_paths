"""Updates of the program: the check, the download and the install, behind a
setting.

The setting :data:`ENABLED` is on by default: the program asks the site once at
start, quietly, and `More → Check for updates…` asks on demand. When it is off,
the program never asks the site.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QProgressDialog,
    QWidget,
)

from measure_twice import __version__, i18n
from measure_twice.update import install
from measure_twice.update.check import check
from measure_twice.update.download import download
from measure_twice.update.errors import UpdateError
from measure_twice.update.manifest import UpdateOffer

ENABLED = "updates/enabled"
PROGRESS_STEPS = 1000
# The command that updates a program installed from the .deb package.
PACKAGE_UPDATE = "sudo apt update && sudo apt upgrade"


def enabled(settings: QSettings | None) -> bool:
    """Whether the program may ask the site for updates.

    :param settings: the application settings, or ``None``.
    :return: ``True`` unless the setting is off; ``False`` without settings.
    :rtype: bool
    """
    if settings is None:
        return False
    return str(settings.value(ENABLED, "true")).lower() in ("true", "1")


class Updater(QObject):
    """The update dialogs over one window; the network work runs beside the
    interface.

    :param parent: the window.
    :param folder: where downloads are kept.
    """

    checked = Signal(object)  # an UpdateOffer, None or an UpdateError
    loaded = Signal(object)  # a Path or an UpdateError
    moved = Signal(int, int)  # bytes done, size

    def __init__(self, parent: QWidget, folder: Path) -> None:
        super().__init__(parent)
        self.window = parent
        self.folder = folder
        self.quiet = True
        self.busy = False
        self.offer: UpdateOffer | None = None
        self.progress: QProgressDialog | None = None
        self.stop = threading.Event()
        self.checked.connect(self._on_checked)
        self.loaded.connect(self._on_loaded)
        self.moved.connect(self._on_moved)

    @staticmethod
    def _run(work: Callable[[], object], signal: Signal) -> None:
        """Run the work in a thread and send its result, or its error, by the
        signal.

        The signal is sent always, so the dialogs never wait for a thread that
        failed.
        """

        def target() -> None:
            try:
                result = work()
            except UpdateError as error:
                result = error
            except OSError as error:
                result = UpdateError("disk", str(error))
            except Exception as error:  # noqa: BLE001 - any failure ends the wait
                result = UpdateError("error", str(error))
            signal.emit(result)

        threading.Thread(target=target, daemon=True).start()

    def start(self, quiet: bool) -> None:
        """Ask the site for a newer release.

        :param quiet: ``True`` at start: only an offer is shown, not "up to
            date" or errors.
        """
        if self.busy:
            return
        self.busy = True
        self.quiet = quiet
        self._run(check, self.checked)

    def _say(self, text: str) -> None:
        QMessageBox.information(self.window, self.tr("Updates"), text)

    def _fail(self, error: UpdateError) -> None:
        self.busy = False
        if not self.quiet:
            self._say(
                self.tr("The update failed: %1").replace("%1", error.code)
            )

    def _on_checked(self, result: object) -> None:
        if isinstance(result, UpdateError):
            self._fail(result)
            return
        if result is None:
            self.busy = False
            if not self.quiet:
                self._say(
                    self.tr("You have the latest version, %1.").replace(
                        "%1", __version__
                    )
                )
            return
        if install.installed_by_package(install.program_dir()):
            self._by_package(result)
            return
        self.offer = result
        self._offer(result)

    def _by_package(self, offer: UpdateOffer) -> None:
        """Tell of the new version of a program the package manager updates.

        At start nothing is said: the system tells of the new package itself.

        :param offer: the newer release.
        """
        self.busy = False
        if self.quiet:
            return
        text = self.tr(
            "Version %1 is available; you have %2. It comes with the system "
            "updates, or run:\n%3"
        )
        text = text.replace("%1", offer.version).replace("%2", __version__)
        self._say(text.replace("%3", PACKAGE_UPDATE))

    def _offer(self, offer: UpdateOffer) -> None:
        notes = offer.notes.get(i18n.current()) or offer.notes.get(
            i18n.SOURCE, ""
        )
        text = self.tr("Version %1 is available; you have %2. Download it?")
        text = text.replace("%1", offer.version).replace("%2", __version__)
        if notes:
            text += "\n\n" + notes
        if not self._ask(text):
            self.busy = False
            return
        self.quiet = False  # the user waits for this download now
        self.stop.clear()
        self.progress = QProgressDialog(
            self.tr("Downloading version %1…").replace("%1", offer.version),
            self.tr("Cancel"),
            0,
            PROGRESS_STEPS,
            self.window,
        )
        self.progress.setWindowTitle(self.tr("Updates"))
        self.progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.progress.canceled.connect(self.stop.set)
        self.progress.show()
        file = offer.file
        self._run(
            lambda: download(
                file.url,
                self.folder,
                file.name,
                file.size,
                file.sha256,
                progress=self.moved.emit,
                cancel=self.stop.is_set,
            ),
            self.loaded,
        )

    def _ask(self, text: str) -> bool:
        answer = QMessageBox.question(self.window, self.tr("Updates"), text)
        return answer == QMessageBox.StandardButton.Yes

    def _on_moved(self, done: int, size: int) -> None:
        if self.progress is not None and size > 0:
            self.progress.setValue(done * PROGRESS_STEPS // size)

    def _on_loaded(self, result: object) -> None:
        if self.progress is not None:
            self.progress.close()
            self.progress = None
        if isinstance(result, UpdateError):
            if result.code == "cancelled":
                self.busy = False
                return
            self._fail(result)
            return
        text = self.tr(
            "Version %1 is downloaded. The program will close to install it."
        )
        if not self._ask(text.replace("%1", self.offer.version)):
            self.busy = False
            return
        self.install(Path(result))

    def install(self, path: Path) -> None:
        """Install the downloaded file and close the program.

        :param path: the checked update file.
        """
        folder = install.program_dir()
        if folder is None:
            self._say(
                self.tr("A program run from the sources is not updated.")
            )
            self.busy = False
            return
        try:
            command = install.install(path, folder)
            install.start(command)
        except UpdateError as error:
            self._fail(error)
            return
        except OSError as error:
            self._fail(UpdateError("disk", str(error)))
            return
        QApplication.quit()
