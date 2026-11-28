"""Test of the Greek translation of the window (piece 32), beyond the tests
of every translation in ``test_procnorm_translations``: the words are Greek,
the fonts of the window and of the PDF report draw every Greek letter of the
translation, and the report written in Greek holds the Greek text.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
from pathlib import Path

import pytest
from PySide6.QtGui import QFontDatabase, QRawFont
from PySide6.QtWidgets import QApplication

from measure_twice import i18n, report
from measure_twice.project import load_file
from measure_twice.ui.tables import mono
from tests.test_procnorm_translations import forms, messages

LAUNDRY = Path(__file__).parent / "data" / "laundry.json"
GREEK = re.compile(r"[Ͱ-Ͽἀ-῿]")
LATIN_WORD = re.compile(r"[A-Za-z]{3,}")
# Kept in Latin letters: a key name and the filters of file kinds.
LATIN = {"Esc", "Markdown (*.md)", "CSV (*.csv)", "PDF (*.pdf)"}
# A translation kept in Latin letters: «OK» of the narrow button, as in Greek
# Windows.
LATIN_TRANSLATION = {"OK"}


def _greek_letters() -> set[str]:
    return {
        c
        for m in messages("el")
        for form in forms(m)
        for c in GREEK.findall(form)
    }


@pytest.fixture
def greek(app, tmp_path):
    """The application in Greek, from a `.qm` built into a temporary folder."""
    if i18n._lrelease() is None:
        pytest.skip("pyside6-lrelease is not installed")
    assert i18n.build_qm(out=tmp_path)
    i18n.apply_language(app, "el", tmp_path)
    yield app
    i18n.apply_language(app, i18n.SOURCE, tmp_path)


def test_words_are_greek() -> None:
    """A source with an English word is not left in Latin letters."""
    latin = [
        m.findtext("source")
        for m in messages("el")
        if LATIN_WORD.search(m.findtext("source"))
        and m.findtext("source") not in LATIN
        and not all(
            GREEK.search(f) or f in LATIN_TRANSLATION for f in forms(m)
        )
    ]
    assert latin == []


def test_fonts_draw_every_greek_letter(app) -> None:
    letters = _greek_letters()
    assert letters
    fonts = {
        "window": QApplication.font(),
        "mono": mono(),
        "report": report.font(report.BODY),
        "report bold": report.font(report.TITLE, True),
    }
    for name, f in fonts.items():
        raw = QRawFont.fromFont(f, QFontDatabase.WritingSystem.Greek)
        assert raw.isValid(), name
        # No family: Qt found no font file and draws boxes, which "support"
        # every letter.
        assert raw.familyName(), (
            name,
            "Qt has no fonts: the platform plugin found none",
        )
        missing = sorted(
            c for c in letters if not raw.supportsCharacter(ord(c))
        )
        assert missing == [], (name, raw.familyName())


def test_pdf_report_holds_greek_text(greek, tmp_path) -> None:
    from PySide6.QtPdf import QPdfDocument

    project, remarks = load_file(LAUNDRY)
    assert project is not None, remarks
    heading = next(
        t.text for t in report.pages(project)[0].texts if GREEK.search(t.text)
    )
    path = tmp_path / "report.pdf"
    report.write(project, path)
    doc = QPdfDocument(None)
    assert doc.load(str(path)) == QPdfDocument.Error.None_
    text = "".join(doc.getAllText(i).text() for i in range(doc.pageCount()))
    doc.close()
    assert GREEK.search(text)
    assert heading.split()[0] in text
