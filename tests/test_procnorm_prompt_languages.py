"""Tests of the prompts and instructions for the AI chat in the languages of
the window: Russian (piece 31) and Greek (piece 34).

The file is chosen by the window language; a language without its file gets the
English one. The prompts of a language keep the steps and the placeholders of
the English ones, and the keys of the file format stay English.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import re
from pathlib import Path
from typing import NamedTuple

import pytest

from measure_twice import ai, i18n
from measure_twice.ai import (
    PROMPT_LIMIT,
    extract_json,
    instructions,
    instructions_file,
    prompts,
    prompts_file,
    remarks_prompt,
    task_limit,
    task_prompt,
)
from measure_twice.project import parse_text
from measure_twice.store import Store
from measure_twice.ui.ai_scenario import AiScenarioDialog
from measure_twice.ui.app import MainWindow

DATA = Path(ai.__file__).parent / "data"
DOCS = Path(__file__).parent.parent / "docs"
PLACEHOLDER = re.compile(r"\{[a-z_]+\}")
FILE_PROMPT_LIMIT = 5000
TASK_FIELD_CAP = 1000


class Language(NamedTuple):
    """What the tests of one language need.

    :ivar code: the language code.
    :ivar letters: a letter of the language.
    :ivar task: a task text.
    :ivar remarks: two remark texts.
    :ivar remark: the start of a long remark.
    :ivar tail: the last line of cut remarks.
    """

    code: str
    letters: re.Pattern
    task: str
    remarks: list[str]
    remark: str
    tail: str


RUSSIAN = Language(
    "ru",
    re.compile(r"[А-Яа-яЁё]"),
    "Течёт кран.",
    ["первое", "второе"],
    "замечание номер",
    r"^и ещё \d+$",
)
GREEK = Language(
    "el",
    re.compile(r"[Ͱ-Ͽἀ-῿]"),
    "Η βρύση στάζει.",
    ["πρώτη", "δεύτερη"],
    "παρατήρηση αριθμός",
    r"^και \d+ ακόμη$",
)
LANGUAGES = pytest.mark.parametrize(
    "lang", [RUSSIAN, GREEK], ids=lambda lang: lang.code
)


def _example(text: str) -> dict:
    """The example object of prompt 5."""
    return json.loads(extract_json(text[text.index('{"format"') :]))


def _keys(value, path="") -> set[str]:
    """The keys of the format in an example: object keys under the format's own
    fields."""
    out = set()
    if isinstance(value, dict):
        for key, item in value.items():
            named = path.endswith(
                (
                    "kind_costs",
                    "executor_coefficients",
                    "scope_coefficients",
                    "axis_skip_prices",
                    "axis_skip_prices/*",
                    "named_slices",
                    "uncounted_errors",
                )
            )
            if not named:
                out.add(key)
            out |= _keys(item, path + "/" + ("*" if named else key))
    elif isinstance(value, list):
        for item in value:
            out |= _keys(item, path)
    return out


@LANGUAGES
def test_files_are_chosen_by_language(lang):
    assert prompts_file(lang.code) == DATA / f"ai_prompts_{lang.code}.md"
    assert (
        instructions_file(lang.code)
        == DATA / f"ai_instructions_{lang.code}.md"
    )
    assert prompts_file("en") == DATA / "ai_prompts_en.md"
    assert instructions_file("en") == DATA / "ai_instructions_en.md"


def test_language_without_files_falls_back_to_english():
    assert prompts_file("xx") == DATA / "ai_prompts_en.md"
    assert instructions_file("xx") == DATA / "ai_instructions_en.md"
    assert [p.text for p in prompts("xx")] == [p.text for p in prompts()]


def test_russian_instructions_are_the_russian_format_text():
    assert instructions("ru") == (DOCS / "input_format_ru.md").read_text(
        encoding="utf-8"
    )
    assert instructions() == (DOCS / "input_format_en.md").read_text(
        encoding="utf-8"
    )


@LANGUAGES
def test_prompts_have_the_same_steps_and_placeholders(lang):
    english = prompts("en")
    translated = prompts(lang.code)
    assert [p.number for p in translated] == [p.number for p in english]
    for en, other in zip(english, translated):
        assert sorted(PLACEHOLDER.findall(other.text)) == sorted(
            PLACEHOLDER.findall(en.text)
        )
        assert (
            lang.letters.search(other.name)
            and lang.letters.search(other.note)
            and lang.letters.search(other.text)
        )


@LANGUAGES
def test_prompts_fit_the_limits(lang):
    translated = prompts(lang.code)
    for prompt in translated:
        assert len(prompt.text) <= PROMPT_LIMIT, prompt.number
    assert len(translated[4].text) <= FILE_PROMPT_LIMIT
    assert task_limit(lang.code) >= TASK_FIELD_CAP


@LANGUAGES
def test_example_keeps_the_english_keys_and_loads(lang):
    english = _example(prompts("en")[4].text)
    translated = _example(prompts(lang.code)[4].text)
    assert _keys(translated) == _keys(english)
    project, remarks = parse_text(json.dumps(translated, ensure_ascii=False))
    assert remarks == []
    assert lang.letters.search(project.name)


@LANGUAGES
def test_task_and_remarks_prompts(lang):
    text = task_prompt(lang.task, lang.code)
    assert lang.task in text and "{task}" not in text
    text = remarks_prompt(lang.remarks, lang.code)
    assert "\n".join(lang.remarks) in text and "{remarks}" not in text


@LANGUAGES
def test_remarks_are_cut_with_a_tail_of_the_language(lang):
    many = [f"{lang.remark} {i} " + "x" * 80 for i in range(200)]
    text = remarks_prompt(many, lang.code)
    assert len(text) <= PROMPT_LIMIT
    assert re.search(lang.tail, text, re.MULTILINE)
    assert "more" not in text


@LANGUAGES
def test_scenario_shows_prompts_of_the_window_language(lang, app, monkeypatch):
    monkeypatch.setattr(i18n, "_current", lang.code)
    dialog = AiScenarioDialog(lambda text: (False, []))
    try:
        translated = prompts(lang.code)
        assert dialog.cards[1].title.text() == f"2. {translated[1].name}"
        assert dialog.prompt_text(2) == translated[1].text
        dialog.task.setPlainText(lang.task)
        assert dialog.prompt_text(1) == task_prompt(lang.task, lang.code)
    finally:
        dialog.close()


def test_scenario_in_english_keeps_english_prompts(app):
    dialog = AiScenarioDialog(lambda text: (False, []))
    try:
        assert dialog.prompt_text(2) == prompts("en")[1].text
    finally:
        dialog.close()


@LANGUAGES
def test_step_six_carries_the_remarks_in_the_language(lang, app, tmp_path):
    built = i18n.build_qm(out=tmp_path)
    if not built:
        pytest.skip("pyside6-lrelease is not installed")
    store = Store(tmp_path / "t.db")
    i18n.apply_language(app, lang.code, tmp_path)
    try:
        win = MainWindow(store)
        dialog = win.ai_scenario()
        broken = (DOCS / "example_tap.json").read_text(encoding="utf-8")
        broken = broken.replace(
            '"entity": "Tap"', '"entity": "No such entity"', 1
        )
        dialog.answer.setPlainText(broken)
        dialog.load()
        text = dialog.prompt_text(6)
        assert text.startswith(
            prompts(lang.code)[5].text.split("{remarks}")[0]
        )
        assert "No such entity" in text
        remark_lines = text.split("\n")
        assert any(
            "No such entity" in line and lang.letters.search(line)
            for line in remark_lines
        )
        dialog.close()
        win.close()
    finally:
        i18n.apply_language(app, "en", tmp_path)
        store.close()


@pytest.mark.parametrize("code", ["en", "ru", "el"])
def test_file_prompt_marks_code_as_required(code):
    """The loader refuses a variant without a code, so prompt 5 says the field
    is required."""
    text = prompts(code)[4].text
    assert 'variants: {"code"*' in text
    assert len(text) <= FILE_PROMPT_LIMIT
