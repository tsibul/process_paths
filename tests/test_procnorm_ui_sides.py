"""The own/other split is shown only when the project has variants of both sides."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from measure_twice.store import Store
from measure_twice.ui import style
from measure_twice.ui.app import MainWindow
from measure_twice.ui.comparison import OWN

LAUNDRY = Path(__file__).parent / "data" / "laundry.json"
SIDE_COLUMN = 2


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path):
    s = Store(tmp_path / "t.db")
    w = MainWindow(s)
    yield w
    w.close()
    s.close()


def _one_side(tmp_path: Path) -> Path:
    """The laundry project with no ``side``: every variant is ours."""
    data = json.loads(LAUNDRY.read_text(encoding="utf-8"))
    for v in data["variants"]:
        v.pop("side", None)
    p = tmp_path / "one_side.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def _split_shown(w: MainWindow) -> list[bool]:
    c = w.comparison
    c.open_steps(next(g for g in c._groups if g.kind == "task"))
    heads = [side for _, _, side in c.steps_view._heads]
    metas = [it.meta.text() for it in w.chains._items.values()]
    return [
        not c.tree.isColumnHidden(SIDE_COLUMN),
        not c.side_bar.isHidden(),
        all(not side.isHidden() for side in heads),
        all(
            style.side_text("own") in m or style.side_text("other") in m
            for m in metas
        ),
        not w.norm.variants.isColumnHidden(SIDE_COLUMN),
        any(it.data(0, OWN) for it in c._items.values()),  # the stripe of ours
        any(it.own for it in w.chains._items.values()),
        all(r.side for r in c.steps_view.scale.rows()),
    ]


def _csv_head(w: MainWindow, tmp_path: Path) -> str:
    path = tmp_path / "c.csv"
    w.comparison.export_path(path)
    return path.read_text(encoding="utf-8").splitlines()[0]


def test_both_sides_show_the_split(win, tmp_path):
    assert win.load_path(LAUNDRY)
    assert _split_shown(win) == [True] * 8
    assert "Side" in _csv_head(win, tmp_path)


def test_one_side_hides_the_split(win, tmp_path):
    assert win.load_path(_one_side(tmp_path))
    assert _split_shown(win) == [False] * 8
    head = _csv_head(win, tmp_path)
    assert "Side" not in head
    assert head.startswith("Group,Code,Title,Steps,")


def test_one_side_drops_the_side_filter(win, tmp_path):
    assert win.load_path(LAUNDRY)
    c = win.comparison
    c.set_side("other")
    assert c.codes() == ["Б", "В"]
    assert win.load_path(_one_side(tmp_path))
    assert sorted(c.codes()) == ["А", "Б", "В"]


def test_side_words_have_the_tooltip(win):
    w = win
    tip = style.side_tip()
    assert tip.startswith("Mine is the way you do it yourself")
    assert w.chains.ours_radio.toolTip() == tip
    tips = [b.toolTip() for b in w.comparison.side_buttons.buttons()]
    assert tips == ["", tip, tip]
