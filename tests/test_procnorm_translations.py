"""Tests of the translations of the window, Russian (piece 29) and Greek
(piece 32).

`lrelease` finds no unfinished or untranslated string in
``measure_twice_<language>.ts``; every translation keeps the placeholders of
its source; every message with a number has the plural forms of its language:
three in Russian, two in Greek.
"""

import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

from measure_twice import i18n

FOLDER = Path(__file__).parent.parent / "measure_twice" / "i18n"
# The language and the number of its plural forms.
LANGUAGES = [("ru", 3), ("el", 2)]
CODES = [code for code, _ in LANGUAGES]
# {name}, {} and %n, %1: what the code fills in.
PLACEHOLDER = re.compile(r"\{[A-Za-z_]*\}|%n|%\d")


def ts_file(language: str) -> Path:
    """The `.ts` file of a language.

    :param language: ``"ru"`` or ``"el"``.
    :rtype: Path
    """
    return FOLDER / f"measure_twice_{language}.ts"


def messages(language: str) -> list[ET.Element]:
    """The messages of the `.ts` file of a language.

    :param language: ``"ru"`` or ``"el"``.
    :rtype: list[ET.Element]
    """
    return list(ET.parse(ts_file(language)).getroot().iter("message"))


def forms(message: ET.Element) -> list[str]:
    """The translation of a message, one text per plural form.

    :param message: a ``message`` element of a `.ts` file.
    :rtype: list[str]
    """
    translation = message.find("translation")
    if message.get("numerus") == "yes":
        return [form.text or "" for form in translation.findall("numerusform")]
    return [translation.text or ""]


@pytest.mark.parametrize("language", CODES)
def test_lrelease_finds_nothing_untranslated(
    tmp_path: Path, language: str
) -> None:
    tool = i18n._lrelease()
    if tool is None:
        pytest.skip("pyside6-lrelease is not installed")
    done = subprocess.run(
        [tool, str(ts_file(language)), "-qm", str(tmp_path / "t.qm")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert re.search(r"\(\d+ finished and 0 unfinished\)", out), out
    assert "untranslated" not in out, out


@pytest.mark.parametrize("language", CODES)
def test_every_message_is_finished(language: str) -> None:
    unfinished = [
        m.findtext("source")
        for m in messages(language)
        if m.find("translation").get("type")
        in ("unfinished", "vanished", "obsolete")
    ]
    assert unfinished == []


@pytest.mark.parametrize("language", CODES)
def test_translations_keep_the_placeholders(language: str) -> None:
    wrong = []
    for m in messages(language):
        source = Counter(PLACEHOLDER.findall(m.findtext("source")))
        for form in forms(m):
            if (
                not form.strip()
                or Counter(PLACEHOLDER.findall(form)) != source
            ):
                wrong.append((m.findtext("source"), form))
    assert wrong == []


@pytest.mark.parametrize(("language", "count"), LANGUAGES)
def test_numerus_messages_have_their_forms(language: str, count: int) -> None:
    wrong = [
        m.findtext("source")
        for m in messages(language)
        if m.get("numerus") == "yes"
        and len([f for f in forms(m) if f.strip()]) != count
    ]
    assert wrong == []
