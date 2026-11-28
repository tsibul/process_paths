"""Tests of the Greek instructions for the AI chat (piece 34), beyond the
tests of every language in ``test_procnorm_prompt_languages``: the Greek
instructions keep the structure of the English ones and their example keeps
the English keys.
"""

import json
import re

from measure_twice.ai import instructions
from measure_twice.project import parse_text
from tests.test_procnorm_prompt_languages import DATA, GREEK, _keys

JSON_BLOCK = re.compile(r"^```json\n(.*?)^```", re.DOTALL | re.MULTILINE)


def _outline(text: str) -> list[str]:
    """The skeleton of a Markdown text: heading levels and numbers, table rows,
    code fences."""
    out = []
    for line in text.splitlines():
        heading = re.match(r"^(#+) ([\d.]*)", line)
        if heading:
            out.append(heading.group(1) + " " + heading.group(2))
        elif line.startswith("|"):
            out.append("|" * line.count(" | "))
        elif line.startswith("```"):
            out.append(line)
    return out


def test_greek_instructions_keep_the_english_structure():
    english = instructions("en")
    greek = instructions("el")
    assert greek == (DATA / "ai_instructions_el.md").read_text(
        encoding="utf-8"
    )
    assert GREEK.letters.search(greek)
    assert _outline(greek) == _outline(english)
    assert len(greek.splitlines()) == len(english.splitlines())


def test_greek_instructions_example_keeps_the_english_keys_and_loads():
    english_blocks = JSON_BLOCK.findall(instructions("en"))
    greek_blocks = JSON_BLOCK.findall(instructions("el"))
    assert len(greek_blocks) == len(english_blocks)
    english = json.loads(english_blocks[-1])
    greek = json.loads(greek_blocks[-1])
    assert _keys(greek) == _keys(english)
    project, remarks = parse_text(json.dumps(greek, ensure_ascii=False))
    assert remarks == []
    assert GREEK.letters.search(project.name)
