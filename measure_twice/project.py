# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Project file: reading and checking with the full list of remarks.

The check runs in stages, and the remarks of all stages are given at once:

1. structure: fields, types, JSON numbers;
2. dictionary, variant names and normalization;
3. variant runs (step by step) and the split check.

A structure remark on a field the model is built from stops the later stages:
without it the
model cannot be built. A structure remark on a field nothing later reads (name,
description,
format, title, task, steps, side, out_of_comparison, zero_weight_note) does not
stop them.
After the dictionary check a later check is skipped only for the items that
depend on a broken
one (an entity, axis or kind with a remark), so that one mistake does not
produce a cascade of
false remarks.

The lenient read (``strict=False``) is for a project from the database and
after an edit: a missing
normalization number is no remark, and a variant that fails its run stays, with
the error kept in
``Project.errors``. Every other remark refuses the project in both modes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

from measure_twice.message import QT_TRANSLATE_NOOP, Message, joined, translate
from process_paths.analysis import decomposable_kinds, duplicate_kinds
from process_paths.engine import TransitionError, run_variant, variant_entities
from process_paths.model import (
    Axis,
    Call,
    Entity,
    Executor,
    Kind,
    Model,
    NamedSlice,
    SliceGroup,
    Variant,
)

FORMAT = 1
FINAL = "final"
SIDES = ("own", "other")

TOP_FIELDS = {
    "format",
    "name",
    "description",
    "existence_axis",
    "entities",
    "kinds",
    "executors",
    "instruments",
    "scopes",
    "batch_scope",
    "variant_params",
    "named_slices",
    "variants",
    "normalization",
}
ENTITY_FIELDS = {"name", "axes"}
AXIS_FIELDS = {"name", "values", "inherit"}
KIND_FIELDS = {
    "name",
    "entity",
    "axis",
    "from",
    "to",
    "requires",
    "check",
    "zero_weight",
    "zero_weight_note",
    "waiting",
    "waiting_unit",
}
VARIANT_FIELDS = {
    "code",
    "title",
    "side",
    "calls",
    "params",
    "entities",
    "initial",
    "out_of_comparison",
    "task",
    "steps",
}
STEP_FIELDS = {"text", "calls"}
NORM_FIELDS = {
    "batch_size",
    "kind_costs",
    "executor_coefficients",
    "scope_coefficients",
    "axis_skip_prices",
    "uncounted_errors",
    "labour_per_waiting_hour",
}
WAITING_UNITS = {"hours": 1, "days": 24}
BAD_WAITING = QT_TRANSLATE_NOOP(
    "Project",
    "waiting needs a number above 0 and the unit hours or days",
)

# Places in the file.
ENTITY = QT_TRANSLATE_NOOP("Project", "entity {name}")
AXIS = QT_TRANSLATE_NOOP("Project", "{where}, axis {name}")
KIND = QT_TRANSLATE_NOOP("Project", "kind {name}")
NAMED_SLICE = QT_TRANSLATE_NOOP("Project", "named slice {name}")
VARIANT = QT_TRANSLATE_NOOP("Project", "variant {code}")
STEP = QT_TRANSLATE_NOOP("Project", "{where}, step {number}")
CALL = QT_TRANSLATE_NOOP("Project", "{where}, call {number}")
NUMBER_EXPECTED = QT_TRANSLATE_NOOP("Project", "number expected")
TEXT_EXPECTED = QT_TRANSLATE_NOOP("Project", "text expected")
LIST_EXPECTED = QT_TRANSLATE_NOOP("Project", "list expected")
MUST_BE_TEXT = QT_TRANSLATE_NOOP("Project", "{field} must be a text")
UNKNOWN = QT_TRANSLATE_NOOP("Project", "unknown {entity}/{axis}={value}")
UNKNOWN_EXECUTOR = QT_TRANSLATE_NOOP("Project", "unknown executor {name}")
UNKNOWN_PARAMETER = QT_TRANSLATE_NOOP(
    "Project", "unknown variant parameter {name}"
)
RESERVED = QT_TRANSLATE_NOOP(
    "Project", "the name {name} is reserved for the final slice"
)


def field_of(where: str, name: str) -> Message:
    """The place of a field of a place: ``place, field``; the field is a key of
    the file."""
    return joined(", ", [where, name])


@dataclass(frozen=True)
class Remark:
    """One remark of the check.

    :ivar where: place in the file; a :class:`~measure_twice.message.Message`
        or a plain key.
    :ivar text: what is wrong; a :class:`~measure_twice.message.Message`.
    """

    where: str
    text: str

    def __str__(self) -> str:
        return f"{self.where}: {self.text}" if self.where else self.text


@dataclass
class Normalization:
    """Numbers of the project.

    :ivar kind_costs: ``{kind: cost}``; a zero-weight kind may be missing (its
        cost is 0).
    :ivar executor_coefficients: ``{executor: coefficient}``.
    :ivar scope_coefficients: ``{scope: coefficient}``.
    :ivar skip_prices: ``{(entity, check axis): price}``.
    :ivar uncounted_errors: ``{group: [text]}``, shown, never counted.
    :ivar batch_size: informational batch size, or ``None``.
    :ivar labour_per_waiting_hour: labour added per hour of waiting; 0 adds
        none.
    """

    kind_costs: dict[str, Decimal]
    executor_coefficients: dict[str, Decimal]
    scope_coefficients: dict[str, Decimal]
    skip_prices: dict[tuple[str, str], Decimal]
    uncounted_errors: dict[str, list[str]] = field(default_factory=dict)
    batch_size: Decimal | None = None
    labour_per_waiting_hour: Decimal = Decimal(0)


@dataclass
class Project:
    """A checked project.

    :ivar name: project name.
    :ivar description: project description, may be empty.
    :ivar model: dictionary and variants.
    :ivar sides: ``{variant code: "own" | "other"}``.
    :ivar norm: normalization.
    :ivar data: the parsed file, kept to store and export it unchanged.
    :ivar tasks: ``{variant code: task text as entered, or None}``.
    :ivar steps: ``{variant code: [(step text as entered, calls count)], or
        None}``; ``None`` when
        the variant has no ``steps``.
    :ivar errors: ``{variant code: (1-based number of the failed call,
        reason)}``; only a lenient
        read fills it.
    :ivar waiting: ``{kind: (waiting, unit)}`` of the waiting kinds; unit
        ``hours`` or ``days``.
    """

    name: str
    description: str
    model: Model
    sides: dict[str, str]
    norm: Normalization
    data: dict
    tasks: dict[str, str | None] = field(default_factory=dict)
    steps: dict[str, list[tuple[str, int]] | None] = field(
        default_factory=dict
    )
    errors: dict[str, tuple[int, str]] = field(default_factory=dict)
    waiting: dict[str, tuple[Decimal, str]] = field(default_factory=dict)


class _Remarks:
    """Collects remarks.

    :ivar blocking: number of structure remarks that stop the later stages.
    """

    def __init__(self) -> None:
        self.items: list[Remark] = []
        self.blocking = 0

    def add(self, where: str, text: str, soft: bool = False) -> None:
        """Add a remark; a soft one does not stop the later stages."""
        self.items.append(Remark(where, text))
        if not soft:
            self.blocking += 1

    def __len__(self) -> int:
        return len(self.items)


def _softly(r: _Remarks, check, *args) -> None:
    """Run a structure check whose remarks do not stop the later stages."""
    blocking = r.blocking
    check(r, *args)
    r.blocking = blocking


@dataclass
class _Broken:
    """Dictionary items with a remark, and the items that depend on them.

    :ivar entities: entities whose name repeats: no reference to them is sure.
    :ivar axes: ``(entity, axis)`` with a remark.
    :ivar kinds: kinds with a remark, or on a broken entity or axis.
    """

    entities: set[str] = field(default_factory=set)
    axes: set[tuple[str, str]] = field(default_factory=set)
    kinds: set[str] = field(default_factory=set)

    def axis(self, entity: str, axis: str) -> bool:
        """:return: whether the axis is broken or its entity is not sure.
        :rtype: bool
        """
        return entity in self.entities or (entity, axis) in self.axes

    def entity(self, entity: str) -> bool:
        """:return: whether the entity cannot take part in a run.
        :rtype: bool
        """
        return entity in self.entities or any(
            e == entity for e, _ in self.axes
        )


def _is_number(v: object) -> bool:
    return isinstance(v, (int, Decimal)) and not isinstance(v, bool)


def _is_text(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _text_list(r: _Remarks, where: str, v: object) -> bool:
    if not isinstance(v, list) or not all(_is_text(x) for x in v):
        r.add(where, QT_TRANSLATE_NOOP("Project", "list of names expected"))
        return False
    return True


def _unknown_fields(
    r: _Remarks, where: str, obj: dict, allowed: set[str]
) -> None:
    for k in obj:
        if k not in allowed:
            r.add(
                where,
                QT_TRANSLATE_NOOP("Project", "unknown field {field}").format(
                    field=repr(k)
                ),
            )


def _obj(r: _Remarks, where: str, v: object) -> bool:
    if not isinstance(v, dict):
        r.add(where, QT_TRANSLATE_NOOP("Project", "object expected"))
        return False
    return True


def _required(
    r: _Remarks, where: str, obj: dict, keys: tuple[str, ...]
) -> bool:
    ok = True
    for k in keys:
        if k not in obj:
            r.add(
                where,
                QT_TRANSLATE_NOOP(
                    "Project", "field {field} is missing"
                ).format(field=repr(k)),
            )
            ok = False
    return ok


def _triples(r: _Remarks, where: str, v: object, size: int) -> None:
    if not isinstance(v, list) or any(
        not isinstance(t, list)
        or len(t) != size
        or not all(isinstance(x, str) for x in t)
        for t in v
    ):
        names = ", ".join(["name"] * size)
        r.add(
            where,
            QT_TRANSLATE_NOOP("Project", "list of [{names}] expected").format(
                names=names
            ),
        )


def _numbers_map(r: _Remarks, where: str, v: object) -> None:
    if not _obj(r, where, v):
        return
    for k, x in v.items():
        if not _is_number(x):
            r.add(f"{where} {k!r}", NUMBER_EXPECTED)


def _good_waiting(k: dict) -> bool:
    """:return: whether a kind has both waiting fields, a number above 0 and a
        known unit.
    :rtype: bool
    """
    value = k.get("waiting")
    return (
        _is_number(value)
        and value > 0
        and k.get("waiting_unit") in WAITING_UNITS
    )


def _waiting(data: dict) -> dict[str, tuple[Decimal, str]]:
    """The waiting kinds of a file that passed stage 1: ``{kind: (waiting,
    unit)}``."""
    return {
        k["name"]: (Decimal(k["waiting"]), k["waiting_unit"])
        for k in data["kinds"]
        if "waiting" in k
    }


def _check_steps(r: _Remarks, w: str, v: dict) -> None:
    steps = v["steps"]
    if not isinstance(steps, list):
        r.add(w, QT_TRANSLATE_NOOP("Project", "steps must be a list"))
        return
    ok = True
    total = 0
    for i, s in enumerate(steps, 1):
        ws = STEP.format(where=w, number=i)
        if not _obj(r, ws, s):
            ok = False
            continue
        n = len(r)
        _unknown_fields(r, ws, s, STEP_FIELDS)
        _required(r, ws, s, ("text", "calls"))
        if "text" in s and not _is_text(s["text"]):
            r.add(ws, MUST_BE_TEXT.format(field="text"))
        if "calls" in s:
            if (
                isinstance(s["calls"], int)
                and not isinstance(s["calls"], bool)
                and s["calls"] >= 0
            ):
                total += s["calls"]
            else:
                r.add(
                    ws,
                    QT_TRANSLATE_NOOP(
                        "Project", "calls must be an integer, 0 or more"
                    ),
                )
        ok = ok and len(r) == n
    if ok and isinstance(v.get("calls"), list) and total != len(v["calls"]):
        text = translate(
            "Project",
            "steps cover %n calls, the variant has {count}",
            "",
            total,
        )
        r.add(w, text.format(count=len(v["calls"])))


def _check_structure(data: object, r: _Remarks) -> None:
    """Stage 1: fields, types, JSON numbers."""
    if not _obj(r, "file", data):
        return
    _unknown_fields(r, "file", data, TOP_FIELDS)
    _required(
        r,
        "file",
        data,
        (
            "format",
            "name",
            "existence_axis",
            "entities",
            "kinds",
            "executors",
            "instruments",
            "scopes",
            "batch_scope",
            "variants",
            "normalization",
        ),
    )
    if "format" in data and data["format"] != FORMAT:
        r.add(
            "format",
            QT_TRANSLATE_NOOP("Project", "must be {format}").format(
                format=FORMAT
            ),
            soft=True,
        )
    if "name" in data and not _is_text(data["name"]):
        r.add("name", TEXT_EXPECTED, soft=True)
    if "description" in data and not isinstance(data["description"], str):
        r.add("description", TEXT_EXPECTED, soft=True)
    ex = data.get("existence_axis")
    if ex is not None and _obj(r, "existence_axis", ex):
        _unknown_fields(r, "existence_axis", ex, {"name", "absent"})
        if _required(r, "existence_axis", ex, ("name", "absent")):
            if not _is_text(ex["name"]) or not _is_text(ex["absent"]):
                r.add(
                    "existence_axis",
                    QT_TRANSLATE_NOOP(
                        "Project", "name and absent must be texts"
                    ),
                )
    for i, e in enumerate(
        data.get("entities", [])
        if isinstance(data.get("entities"), list)
        else [],
        1,
    ):
        w = ENTITY.format(name=i)
        if not _obj(r, w, e):
            continue
        if _is_text(e.get("name")):
            w = ENTITY.format(name=e["name"])
        _unknown_fields(r, w, e, ENTITY_FIELDS)
        if not _required(r, w, e, ("name", "axes")):
            continue
        if not _is_text(e["name"]):
            r.add(w, MUST_BE_TEXT.format(field="name"))
        if not isinstance(e["axes"], list):
            r.add(w, QT_TRANSLATE_NOOP("Project", "axes: list expected"))
            continue
        for j, a in enumerate(e["axes"], 1):
            wa = AXIS.format(where=w, name=j)
            if not _obj(r, wa, a):
                continue
            if _is_text(a.get("name")):
                wa = AXIS.format(where=w, name=a["name"])
            _unknown_fields(r, wa, a, AXIS_FIELDS)
            if not _required(r, wa, a, ("name", "values")):
                continue
            if not _is_text(a["name"]):
                r.add(wa, MUST_BE_TEXT.format(field="name"))
            _text_list(r, field_of(wa, "values"), a["values"])
            if "inherit" in a:
                _triples(r, field_of(wa, "inherit"), a["inherit"], 2)
    if not isinstance(data.get("entities", []), list):
        r.add("entities", LIST_EXPECTED)
    if isinstance(data.get("kinds"), list):
        for i, k in enumerate(data["kinds"], 1):
            w = KIND.format(name=i)
            if not _obj(r, w, k):
                continue
            if _is_text(k.get("name")):
                w = KIND.format(name=k["name"])
            _unknown_fields(r, w, k, KIND_FIELDS)
            if _required(r, w, k, ("name", "entity", "axis", "from", "to")):
                for f in ("name", "entity", "axis", "from", "to"):
                    if not _is_text(k[f]):
                        r.add(w, MUST_BE_TEXT.format(field=f))
            if "requires" in k:
                _triples(r, field_of(w, "requires"), k["requires"], 3)
            for f in ("check", "zero_weight"):
                if f in k and not isinstance(k[f], bool):
                    r.add(
                        w,
                        QT_TRANSLATE_NOOP(
                            "Project", "{field} must be true or false"
                        ).format(field=f),
                    )
            if "zero_weight_note" in k and (
                not _is_text(k["zero_weight_note"])
                or k.get("zero_weight") is not True
            ):
                text = QT_TRANSLATE_NOOP(
                    "Project",
                    "zero_weight_note needs zero_weight true and a text",
                )
                r.add(w, text, soft=True)
            if ("waiting" in k or "waiting_unit" in k) and not _good_waiting(
                k
            ):
                r.add(w, BAD_WAITING)
    elif "kinds" in data:
        r.add("kinds", LIST_EXPECTED)
    for f in ("executors", "instruments", "scopes"):
        if f in data:
            _text_list(r, f, data[f])
    if "batch_scope" in data and not _is_text(data["batch_scope"]):
        r.add("batch_scope", TEXT_EXPECTED)
    if "variant_params" in data:
        _text_list(r, "variant_params", data["variant_params"])
    ns = data.get("named_slices", {})
    if _obj(r, "named_slices", ns):
        for name, spec in ns.items():
            w = NAMED_SLICE.format(name=name)
            if not _obj(r, w, spec):
                continue
            _unknown_fields(r, w, spec, {"any"})
            groups = spec.get("any")
            if not isinstance(groups, list) or not groups:
                r.add(
                    w,
                    QT_TRANSLATE_NOOP(
                        "Project", '"any": non-empty list of groups expected'
                    ),
                )
                continue
            for g in groups:
                if not _obj(r, w, g):
                    continue
                _unknown_fields(r, w, g, {"states", "params"})
                _triples(r, field_of(w, "states"), g.get("states", []), 3)
                _triples(r, field_of(w, "params"), g.get("params", []), 2)
                if not g.get("states") and not g.get("params"):
                    r.add(w, QT_TRANSLATE_NOOP("Project", "empty group"))
    if isinstance(data.get("variants"), list):
        for i, v in enumerate(data["variants"], 1):
            w = VARIANT.format(code=i)
            if not _obj(r, w, v):
                continue
            if _is_text(v.get("code")):
                w = VARIANT.format(code=v["code"])
            _unknown_fields(r, w, v, VARIANT_FIELDS)
            if _required(r, w, v, ("code", "title", "calls")):
                for f in ("code", "title"):
                    if not _is_text(v[f]):
                        r.add(
                            w,
                            MUST_BE_TEXT.format(field=f),
                            soft=(f == "title"),
                        )
                _triples(r, field_of(w, "calls"), v["calls"], 4)
            if "side" in v and v["side"] not in SIDES:
                r.add(
                    w,
                    QT_TRANSLATE_NOOP(
                        "Project", 'side must be "own" or "other"'
                    ),
                    soft=True,
                )
            if "params" in v and (
                not isinstance(v["params"], dict)
                or not all(isinstance(x, str) for x in v["params"].values())
            ):
                r.add(
                    field_of(w, "params"),
                    QT_TRANSLATE_NOOP(
                        "Project", "object {parameter: executor} expected"
                    ),
                )
            if "entities" in v:
                _text_list(r, field_of(w, "entities"), v["entities"])
            if "initial" in v and (
                not isinstance(v["initial"], dict)
                or not all(
                    isinstance(a, dict)
                    and all(isinstance(x, str) for x in a.values())
                    for a in v["initial"].values()
                )
            ):
                r.add(
                    field_of(w, "initial"),
                    QT_TRANSLATE_NOOP(
                        "Project", "object {entity: {axis: value}} expected"
                    ),
                )
            if "task" in v and not _is_text(v["task"]):
                r.add(w, MUST_BE_TEXT.format(field="task"), soft=True)
            if "steps" in v:
                _softly(r, _check_steps, w, v)
            if "out_of_comparison" in v and not _is_text(
                v["out_of_comparison"]
            ):
                r.add(
                    w,
                    QT_TRANSLATE_NOOP(
                        "Project", "out_of_comparison must be a reason text"
                    ),
                    soft=True,
                )
    elif "variants" in data:
        r.add("variants", LIST_EXPECTED)
    n = data.get("normalization")
    if n is not None and _obj(r, "normalization", n):
        _unknown_fields(r, "normalization", n, NORM_FIELDS)
        _required(
            r,
            "normalization",
            n,
            (
                "kind_costs",
                "executor_coefficients",
                "scope_coefficients",
                "axis_skip_prices",
            ),
        )
        for f in ("kind_costs", "executor_coefficients", "scope_coefficients"):
            if f in n:
                _numbers_map(r, f"normalization, {f}", n[f])
        sp = n.get("axis_skip_prices", {})
        if _obj(r, "normalization, axis_skip_prices", sp):
            for en, axes in sp.items():
                _numbers_map(r, f"normalization, axis_skip_prices, {en}", axes)
        if "batch_size" in n and not _is_number(n["batch_size"]):
            r.add("normalization, batch_size", NUMBER_EXPECTED)
        if "labour_per_waiting_hour" in n and not _is_number(
            n["labour_per_waiting_hour"]
        ):
            r.add("normalization, labour_per_waiting_hour", NUMBER_EXPECTED)
        ue = n.get("uncounted_errors", {})
        if _obj(r, "normalization, uncounted_errors", ue):
            for g, texts in ue.items():
                if not isinstance(texts, list) or not all(
                    isinstance(t, str) for t in texts
                ):
                    r.add(
                        f"normalization, uncounted_errors, {g}",
                        QT_TRANSLATE_NOOP("Project", "list of texts expected"),
                    )


def _build_model(data: dict) -> Model:
    """Build the model from a file that passed stage 1."""
    ex = data["existence_axis"]
    entities = [
        Entity(
            e["name"],
            tuple(
                Axis(
                    a["name"],
                    tuple(a["values"]),
                    tuple(tuple(s) for s in a.get("inherit", [])),
                )
                for a in e["axes"]
            ),
        )
        for e in data["entities"]
    ]
    kinds = [
        Kind(
            k["name"],
            k["entity"],
            k["axis"],
            k["from"],
            k["to"],
            None,
            {},
            k.get("check"),
            tuple(tuple(t) for t in k.get("requires", [])),
            k.get("zero_weight"),
            k.get("zero_weight_note"),
        )
        for k in data["kinds"]
    ]
    variants = [
        Variant(
            v["code"],
            v["title"],
            tuple(Call(*c) for c in v["calls"]),
            tuple(v.get("entities", [])),
            dict(v.get("initial", {})),
            v.get("out_of_comparison"),
            dict(v.get("params", {})),
        )
        for v in data["variants"]
    ]
    slices = [
        NamedSlice(
            name,
            tuple(
                SliceGroup(
                    tuple(tuple(s) for s in g.get("states", [])),
                    tuple(tuple(p) for p in g.get("params", [])),
                )
                for g in spec["any"]
            ),
        )
        for name, spec in data.get("named_slices", {}).items()
    ]
    return Model(
        entities,
        ex["name"],
        ex["absent"],
        kinds,
        [Executor(x) for x in data["executors"]],
        list(data["instruments"]),
        list(data["scopes"]),
        data["batch_scope"],
        variants,
        variant_params=list(data.get("variant_params", [])),
        named_slices=slices,
    )


def _repeats(r: _Remarks, where: str, names: list[str], what: Message) -> None:
    """A remark on every name met again.

    :param what: the template of the remark with ``{name}``.
    """
    seen: set[str] = set()
    for n in names:
        if n in seen:
            r.add(where, what.format(name=n))
        seen.add(n)


def _repeated(names: list[str]) -> set[str]:
    """:return: the names met more than once.
    :rtype: set[str]
    """
    return {n for n in names if names.count(n) > 1}


def _value_ok(model: Model, e: str, a: str, v: str | None = None) -> bool:
    ent = model.entity(e)
    ax = ent.axis(a) if ent else None
    return ax is not None and (v is None or v in ax.values)


def check_axes(model: Model) -> list[tuple[str, str]]:
    """Check axes: axes changed by a kind marked ``check``, in dictionary
    order.

    :param model: the model.
    :return: ``[(entity, axis)]``.
    :rtype: list[tuple[str, str]]
    """
    marked = {(k.entity, k.axis) for k in model.kinds if k.check}
    return [
        (e.name, a.name)
        for e in model.entities
        for a in e.axes
        if (e.name, a.name) in marked
    ]


def _check_dictionary(
    model: Model,
    r: _Remarks,
    waiting: dict[str, tuple[Decimal, str]] | None = None,
) -> _Broken:
    """Stage 2a: dictionary names and references.

    A reference to a broken entity or axis is not checked: the item that makes
    it is broken too.
    A waiting kind may not be a check.

    :return: the broken items.
    """
    broken = _Broken()
    names = [e.name for e in model.entities]
    _repeats(
        r,
        "entities",
        names,
        QT_TRANSLATE_NOOP("Project", "entity repeats: {name}"),
    )
    broken.entities = _repeated(names)
    for e in model.entities:
        w = ENTITY.format(name=e.name)
        axis_names = [a.name for a in e.axes]
        _repeats(
            r,
            w,
            axis_names,
            QT_TRANSLATE_NOOP("Project", "axis repeats: {name}"),
        )
        broken.axes |= {(e.name, a) for a in _repeated(axis_names)}
        for a in e.axes:
            before = len(r)
            wa = AXIS.format(where=w, name=a.name)
            if not a.values:
                r.add(wa, QT_TRANSLATE_NOOP("Project", "no values"))
            _repeats(
                r,
                wa,
                list(a.values),
                QT_TRANSLATE_NOOP("Project", "value repeats: {name}"),
            )
            for se, sa in a.inherit:
                if se in broken.entities:
                    broken.axes.add((e.name, a.name))
                elif not _value_ok(model, se, sa):
                    text = QT_TRANSLATE_NOOP(
                        "Project", "unknown inherit source {entity}/{axis}"
                    )
                    r.add(wa, text.format(entity=se, axis=sa))
            if len(r) > before:
                broken.axes.add((e.name, a.name))
        ex = e.axis(model.existence_axis)
        if ex is not None and model.absent_value not in ex.values:
            text = QT_TRANSLATE_NOOP(
                "Project", "existence axis lacks the value {value}"
            )
            r.add(w, text.format(value=repr(model.absent_value)))
            broken.axes.add((e.name, ex.name))
    kind_names = [k.name for k in model.kinds]
    _repeats(
        r,
        "kinds",
        kind_names,
        QT_TRANSLATE_NOOP("Project", "kind repeats: {name}"),
    )
    broken.kinds = _repeated(kind_names)
    _repeats(
        r,
        "executors",
        [x.name for x in model.executors],
        QT_TRANSLATE_NOOP("Project", "executor repeats: {name}"),
    )
    _repeats(
        r,
        "instruments",
        model.instruments,
        QT_TRANSLATE_NOOP("Project", "instrument repeats: {name}"),
    )
    _repeats(
        r,
        "scopes",
        model.scopes,
        QT_TRANSLATE_NOOP("Project", "scope repeats: {name}"),
    )
    if model.batch_scope not in model.scopes:
        text = QT_TRANSLATE_NOOP("Project", "{scope} is not among the scopes")
        r.add("batch_scope", text.format(scope=repr(model.batch_scope)))
    for k in model.kinds:
        w = KIND.format(name=k.name)
        before = len(r)
        ent = model.entity(k.entity)
        ax = ent.axis(k.axis) if ent else None
        if broken.axis(k.entity, k.axis):
            broken.kinds.add(k.name)
        elif ent is None:
            r.add(
                w,
                QT_TRANSLATE_NOOP("Project", "unknown entity {name}").format(
                    name=k.entity
                ),
            )
        elif ax is None:
            r.add(
                w,
                QT_TRANSLATE_NOOP(
                    "Project", "unknown axis {entity}/{axis}"
                ).format(entity=k.entity, axis=k.axis),
            )
        else:
            for v in (k.source, k.target):
                if v not in ax.values:
                    text = QT_TRANSLATE_NOOP(
                        "Project", "unknown value {entity}/{axis}={value}"
                    )
                    r.add(
                        w, text.format(entity=k.entity, axis=k.axis, value=v)
                    )
        if k.source == k.target:
            r.add(w, QT_TRANSLATE_NOOP("Project", "from equals to"))
        for re_, ra, rv in k.requires:
            if broken.axis(re_, ra):
                broken.kinds.add(k.name)
            elif not _value_ok(model, re_, ra, rv):
                text = QT_TRANSLATE_NOOP(
                    "Project", "condition: unknown {entity}/{axis}={value}"
                )
                r.add(w, text.format(entity=re_, axis=ra, value=rv))
            if (re_, ra) == (k.entity, k.axis):
                r.add(
                    w,
                    QT_TRANSLATE_NOOP("Project", "condition on its own axis"),
                )
        if k.check and waiting and k.name in waiting:
            r.add(
                w,
                QT_TRANSLATE_NOOP(
                    "Project", "a waiting kind cannot be a check"
                ),
            )
        if len(r) > before:
            broken.kinds.add(k.name)
    _repeats(
        r,
        "variant_params",
        model.variant_params,
        QT_TRANSLATE_NOOP("Project", "variant parameter repeats: {name}"),
    )
    execs = {x.name for x in model.executors}
    for ns in model.named_slices:
        w = NAMED_SLICE.format(name=ns.name)
        if ns.name == FINAL:
            r.add(w, RESERVED.format(name=repr(FINAL)))
        for g in ns.groups:
            for e, a, v in g.states:
                if not broken.axis(e, a) and not _value_ok(model, e, a, v):
                    r.add(w, UNKNOWN.format(entity=e, axis=a, value=v))
            for p, x in g.params:
                if p not in model.variant_params:
                    r.add(w, UNKNOWN_PARAMETER.format(name=p))
                if x not in execs:
                    r.add(w, UNKNOWN_EXECUTOR.format(name=x))
    return broken


def _sound(model: Model, broken: _Broken) -> Model:
    """:return: the model without the broken kinds.
    :rtype: Model
    """
    return replace(
        model, kinds=[k for k in model.kinds if k.name not in broken.kinds]
    )


def _check_variant_names(
    model: Model, broken: _Broken, r: _Remarks
) -> set[str]:
    """Stage 2b: names used by the variants; an initial value on a broken axis
    is not checked.

    :return: codes of variants with a remark.
    """
    bad: set[str] = set()
    _repeats(
        r,
        "variants",
        [v.code for v in model.variants],
        QT_TRANSLATE_NOOP("Project", "variant code repeats: {name}"),
    )
    execs = {x.name for x in model.executors}
    for v in model.variants:
        w = VARIANT.format(code=v.code)
        before = len(r)
        for p in model.variant_params:
            if p not in v.params:
                r.add(
                    w,
                    QT_TRANSLATE_NOOP(
                        "Project", "variant parameter {name} not set"
                    ).format(name=p),
                )
        for p, x in v.params.items():
            if p not in model.variant_params:
                r.add(w, UNKNOWN_PARAMETER.format(name=p))
            elif x not in execs:
                text = QT_TRANSLATE_NOOP(
                    "Project", "parameter {name}: unknown executor {executor}"
                )
                r.add(w, text.format(name=p, executor=x))
        for n in v.entities:
            if model.entity(n) is None:
                r.add(
                    w,
                    QT_TRANSLATE_NOOP(
                        "Project", "unknown entity {name}"
                    ).format(name=n),
                )
        for en, axes in v.initial.items():
            for an, val in axes.items():
                if not broken.axis(en, an) and not _value_ok(
                    model, en, an, val
                ):
                    r.add(
                        field_of(w, "initial"),
                        UNKNOWN.format(entity=en, axis=an, value=val),
                    )
        for i, c in enumerate(v.calls, 1):
            wc = CALL.format(where=w, number=i)
            if model.kind(c.kind) is None:
                r.add(
                    wc,
                    QT_TRANSLATE_NOOP("Project", "unknown kind {name}").format(
                        name=c.kind
                    ),
                )
            if c.executor not in execs:
                r.add(wc, UNKNOWN_EXECUTOR.format(name=c.executor))
            if c.instrument not in model.instruments:
                text = QT_TRANSLATE_NOOP(
                    "Project", "unknown instrument {name}"
                )
                r.add(wc, text.format(name=c.instrument))
            if c.scope not in model.scopes:
                r.add(
                    wc,
                    QT_TRANSLATE_NOOP(
                        "Project", "unknown scope {name}"
                    ).format(name=c.scope),
                )
        if len(r) > before:
            bad.add(v.code)
    return bad


def _check_norm(
    model: Model,
    n: dict,
    broken: _Broken,
    r: _Remarks,
    strict: bool = True,
    waiting: dict[str, tuple[Decimal, str]] | None = None,
) -> Normalization:
    """Stage 2c: normalization against the dictionary; a strict read needs
    every number.

    The cost of a broken kind is not checked; a skip price is not called a
    price of a non-check
    axis when a broken check kind may have meant that axis. A waiting kind has
    no labour: its
    cost is 0 or absent.
    """
    waiting = waiting or {}
    w = "normalization"
    costs = {k: Decimal(x) for k, x in n["kind_costs"].items()}
    ex = {k: Decimal(x) for k, x in n["executor_coefficients"].items()}
    sc = {k: Decimal(x) for k, x in n["scope_coefficients"].items()}
    prices = {
        (e, a): Decimal(x)
        for e, axes in n["axis_skip_prices"].items()
        for a, x in axes.items()
    }
    kinds = {k.name: k for k in model.kinds}
    for k in model.kinds:
        if k.name in broken.kinds:
            continue
        if k.name in waiting:
            if k.name in costs and costs[k.name] != 0:
                text = QT_TRANSLATE_NOOP(
                    "Project",
                    "kind {name} is a waiting kind, its cost must be "
                    "0 or absent",
                )
                r.add(f"{w}, kind_costs", text.format(name=k.name))
        elif k.zero_weight:
            if k.name in costs and costs[k.name] != 0:
                text = QT_TRANSLATE_NOOP(
                    "Project",
                    "kind {name} has zero_weight, its cost must be 0 "
                    "or absent",
                )
                r.add(f"{w}, kind_costs", text.format(name=k.name))
        elif strict and k.name not in costs:
            text = QT_TRANSLATE_NOOP("Project", "kind without cost: {name}")
            r.add(f"{w}, kind_costs", text.format(name=k.name))
    for name, x in costs.items():
        if name not in kinds:
            text = QT_TRANSLATE_NOOP("Project", "cost of unknown kind: {name}")
            r.add(f"{w}, kind_costs", text.format(name=name))
        elif name in broken.kinds or name in waiting:
            continue
        elif x < 0:
            text = QT_TRANSLATE_NOOP("Project", "kind {name}: cost below zero")
            r.add(f"{w}, kind_costs", text.format(name=name))
        elif x == 0 and not kinds[name].zero_weight:
            text = QT_TRANSLATE_NOOP(
                "Project",
                "{name} costs 0; a kind without labour needs zero_weight",
            )
            r.add(f"{w}, kind_costs", text.format(name=name))
    executor_texts = (
        QT_TRANSLATE_NOOP("Project", "executor without coefficient: {name}"),
        QT_TRANSLATE_NOOP(
            "Project", "coefficient of unknown executor: {name}"
        ),
        QT_TRANSLATE_NOOP(
            "Project", "executor {name}: coefficient below zero"
        ),
    )
    scope_texts = (
        QT_TRANSLATE_NOOP("Project", "scope without coefficient: {name}"),
        QT_TRANSLATE_NOOP("Project", "coefficient of unknown scope: {name}"),
        QT_TRANSLATE_NOOP("Project", "scope {name}: coefficient below zero"),
    )
    for what, have, names, texts in (
        ("executor", ex, [x.name for x in model.executors], executor_texts),
        ("scope", sc, model.scopes, scope_texts),
    ):
        f = f"{w}, {what}_coefficients"
        without, unknown, below = texts
        for name in names:
            if strict and name not in have:
                r.add(f, without.format(name=name))
        for name, x in have.items():
            if name not in names:
                r.add(f, unknown.format(name=name))
            elif x < 0:
                r.add(f, below.format(name=name))
    axes = check_axes(_sound(model, broken))
    for e, a in axes:
        if strict and (e, a) not in prices:
            text = QT_TRANSLATE_NOOP(
                "Project", "check axis without check price: {entity}/{axis}"
            )
            r.add(f"{w}, axis_skip_prices", text.format(entity=e, axis=a))
    broken_checks = [
        k for k in model.kinds if k.check and k.name in broken.kinds
    ]
    unsure = {k.entity for k in broken_checks}
    unsure_everywhere = any(
        model.entity(k.entity) is None for k in broken_checks
    )
    for (e, a), x in prices.items():
        if (e, a) not in axes:
            if unsure_everywhere or e in unsure or broken.axis(e, a):
                continue
            text = QT_TRANSLATE_NOOP(
                "Project", "{entity}/{axis} is not a check axis"
            )
            r.add(f"{w}, axis_skip_prices", text.format(entity=e, axis=a))
        elif x <= 0:
            text = QT_TRANSLATE_NOOP(
                "Project", "{entity}/{axis}: price must be above zero"
            )
            r.add(f"{w}, axis_skip_prices", text.format(entity=e, axis=a))
    batch = n.get("batch_size")
    if batch is not None and Decimal(batch) <= 0:
        r.add(
            f"{w}, batch_size",
            QT_TRANSLATE_NOOP("Project", "must be above zero"),
        )
    weight = Decimal(n.get("labour_per_waiting_hour", 0))
    if weight < 0:
        r.add(
            f"{w}, labour_per_waiting_hour",
            QT_TRANSLATE_NOOP("Project", "must not be below zero"),
        )
    return Normalization(
        costs,
        ex,
        sc,
        prices,
        {g: list(t) for g, t in n.get("uncounted_errors", {}).items()},
        Decimal(batch) if batch is not None else None,
        weight,
    )


def _on_broken(model: Model, v: Variant, broken: _Broken) -> bool:
    """:return: whether a variant with names all known calls a broken kind or
        has a broken
        entity.
    :rtype: bool
    """
    if any(c.kind in broken.kinds for c in v.calls):
        return True
    return any(broken.entity(e) for e in variant_entities(model, v))


def _check_runs(
    model: Model,
    skip: set[str],
    broken: _Broken,
    r: _Remarks,
    errors: dict[str, tuple[int, str]] | None = None,
) -> None:
    """Stage 3: run every variant step by step; the split check.

    A variant with a name remark or on a broken item is not run; the split
    check leaves the
    broken kinds out.

    :param errors: when given, a run error goes here as ``{code: (call number,
        reason)}`` instead
        of a remark.
    """
    for v in model.variants:
        if v.code in skip or _on_broken(model, v, broken):
            continue
        try:
            run_variant(model, v)
        except TransitionError as exc:
            if errors is None:
                r.add("", str(exc))
            else:
                errors[v.code] = (exc.number, exc.reason)
    sound = _sound(model, broken)
    for a, b in duplicate_kinds(sound):
        text = QT_TRANSLATE_NOOP(
            "Project", "same change of state: {kind} = {other}"
        )
        r.add("kinds", text.format(kind=a, other=b))
    for k, chain in decomposable_kinds(sound):
        text = QT_TRANSLATE_NOOP(
            "Project", "kind {name} repeats the chain {chain}"
        )
        r.add("kinds", text.format(name=k, chain=" + ".join(chain)))


def _require_tasks(data: object, r: _Remarks) -> None:
    """Stage 1, strict read only: every variant of a file has a task.

    A project from the database and an edit are read leniently, so a project
    saved before the
    task became required still opens and its variants without a task stay
    without a pair.
    """
    if not isinstance(data, dict) or not isinstance(
        data.get("variants"), list
    ):
        return
    for v in data["variants"]:
        if not isinstance(v, dict) or "task" in v:
            continue
        code = v.get("code")
        if _is_text(code):
            where = VARIANT.format(code=code)
        else:
            where = VARIANT.format(code=data["variants"].index(v) + 1)
        r.add(
            where, QT_TRANSLATE_NOOP("Project", "task is required"), soft=True
        )


def read_project(
    data: object, strict: bool = True
) -> tuple[Project | None, list[Remark]]:
    """Check a parsed project file and build the project.

    :param data: parsed JSON, numbers as ``int`` or ``Decimal``.
    :param strict: ``False`` for the lenient read: a missing normalization
        number is no remark,
        a run error goes to ``Project.errors``.
    :return: ``(project, [])`` or ``(None, remarks)``.
    :rtype: tuple[Project | None, list[Remark]]
    """
    r = _Remarks()
    _check_structure(data, r)
    if strict:
        _require_tasks(data, r)
    if r.blocking:
        return None, r.items
    model = _build_model(data)
    waiting = _waiting(data)
    broken = _check_dictionary(model, r, waiting)
    bad = _check_variant_names(model, broken, r)
    norm = _check_norm(
        model, data["normalization"], broken, r, strict, waiting
    )
    errors: dict[str, tuple[int, str]] = {}
    _check_runs(model, bad, broken, r, None if strict else errors)
    if r:
        return None, r.items
    sides = {v["code"]: v.get("side", "own") for v in data["variants"]}
    tasks = {v["code"]: v.get("task") for v in data["variants"]}
    steps = {
        v["code"]: [(s["text"], s["calls"]) for s in v["steps"]]
        if "steps" in v
        else None
        for v in data["variants"]
    }
    return Project(
        data["name"],
        data.get("description", ""),
        model,
        sides,
        norm,
        data,
        tasks,
        steps,
        errors,
        waiting,
    ), []


def parse_text(text: str) -> tuple[Project | None, list[Remark]]:
    """Read a project from JSON text.

    :param text: file contents.
    :return: ``(project, [])`` or ``(None, remarks)``.
    :rtype: tuple[Project | None, list[Remark]]
    """
    try:
        data = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        text = QT_TRANSLATE_NOOP(
            "Project", "not valid JSON: line {line}, column {column}: {reason}"
        )
        return None, [
            Remark(
                "file",
                text.format(line=exc.lineno, column=exc.colno, reason=exc.msg),
            )
        ]
    return read_project(data)


def load_file(path: Path) -> tuple[Project | None, list[Remark]]:
    """Read a project file.

    :param path: path to the file.
    :return: ``(project, [])`` or ``(None, remarks)``.
    :rtype: tuple[Project | None, list[Remark]]
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        text = QT_TRANSLATE_NOOP("Project", "cannot read: {reason}")
        return None, [Remark("file", text.format(reason=exc))]
    return parse_text(text)
