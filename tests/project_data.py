# Copyright (C) 2026 Ilia Tsigelnitskii
# SPDX-License-Identifier: GPL-3.0-or-later

"""Builders of made-up project files for the tests.

Each builder returns a fresh dict, as :func:`json.loads` of the same text
would; the tests change copies of it freely.
"""


def axis(name: str, *values: str, **extra) -> dict:
    """An axis of an entity.

    :param name: the axis name.
    :param values: the values, the initial one first.
    :param extra: more keys of the axis (``inherit``).
    :return: the axis as written in a file.
    :rtype: dict
    """
    return {"name": name, "values": list(values), **extra}


def entity(name: str, *axes: dict) -> dict:
    """An entity with its axes, made by :func:`axis`.

    :param name: the entity name.
    :param axes: the axes.
    :return: the entity as written in a file.
    :rtype: dict
    """
    return {"name": name, "axes": list(axes)}


def kind(name: str, where: str, start: str, end: str, **extra) -> dict:
    """A transition kind.

    :param name: the kind name.
    :param where: ``"entity/axis"``.
    :param start: the value the kind goes from.
    :param end: the value the kind goes to.
    :param extra: more keys of the kind (``check``, ``requires``).
    :return: the kind as written in a file.
    :rtype: dict
    """
    owner, name_of_axis = where.split("/")
    return {
        "name": name,
        "entity": owner,
        "axis": name_of_axis,
        "from": start,
        "to": end,
        **extra,
    }


def variant(code: str, title: str, *calls: list, **extra) -> dict:
    """A variant of the side ``own``.

    :param code: the variant code.
    :param title: the variant title.
    :param calls: the transitions,
        ``[kind, executor, instrument, scope]`` each.
    :param extra: more keys or other values (``side``, ``task``,
        ``params``).
    :return: the variant as written in a file.
    :rtype: dict
    """
    return {
        "code": code,
        "title": title,
        "side": "own",
        **extra,
        "calls": [list(call) for call in calls],
    }


def normalization(**tables) -> dict:
    """The normalization with empty tables, the given ones filled.

    :param tables: ``kind_costs``, ``executor_coefficients``,
        ``scope_coefficients``, ``axis_skip_prices``.
    :return: the normalization as written in a file.
    :rtype: dict
    """
    return {
        "kind_costs": {},
        "executor_coefficients": {},
        "scope_coefficients": {},
        "axis_skip_prices": {},
        **tables,
    }


def shipping(entities, kinds, variants, **extra) -> dict:
    """The made-up project ``Shipping``: the existence axis ``presence``,
    the executors Clerk and Robot, the instrument Hands, the scopes Each and
    Batch (the batch scope), no variant parameters, empty normalization.

    :param entities: the entities, made by :func:`entity`.
    :param kinds: the kinds, made by :func:`kind`.
    :param variants: the variants, made by :func:`variant`.
    :param extra: more keys or other values of the project.
    :return: the project as written in a file.
    :rtype: dict
    """
    return {
        "format": 1,
        "name": "Shipping",
        "existence_axis": {"name": "presence", "absent": "none"},
        "entities": entities,
        "kinds": kinds,
        "executors": ["Clerk", "Robot"],
        "instruments": ["Hands"],
        "scopes": ["Each", "Batch"],
        "batch_scope": "Batch",
        "variant_params": [],
        "variants": variants,
        "normalization": normalization(),
        **extra,
    }


def shipping_variant(code: str, title: str, *kinds: str, **extra) -> dict:
    """A variant of the task Ship whose transitions are done by Clerk with
    Hands, Each.

    :param code: the variant code.
    :param title: the variant title.
    :param kinds: the kinds of the transitions, in order.
    :param extra: more keys of the variant (``params``).
    :return: the variant as written in a file.
    :rtype: dict
    """
    calls = [[name, "Clerk", "Hands", "Each"] for name in kinds]
    return variant(code, title, *calls, task="Ship", **extra)


def box() -> dict:
    """The entity Box with the existence axis only.

    :rtype: dict
    """
    return entity("Box", axis("presence", "none", "present"))


def pack() -> dict:
    """The kind Pack of the order status, new to packed.

    :rtype: dict
    """
    return kind("Pack", "Order/status", "new", "packed")


def send() -> dict:
    """The kind Send of the order status, packed to sent.

    :rtype: dict
    """
    return kind("Send", "Order/status", "packed", "sent")


def counted(kind_costs: dict, **tables) -> dict:
    """The normalization of :func:`shipping` with every number set: Clerk 1,
    Robot 0, Each and Batch 1.

    :param kind_costs: the costs of the kinds.
    :param tables: other tables (``axis_skip_prices``).
    :return: the normalization as written in a file.
    :rtype: dict
    """
    return normalization(
        kind_costs=kind_costs,
        executor_coefficients={"Clerk": 1, "Robot": 0},
        scope_coefficients={"Each": 1, "Batch": 1},
        **tables,
    )
