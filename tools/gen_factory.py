"""Build the production example of Measure Twice from one structure.

Writes ``factory.json`` (English) and ``factory_ru.json`` (Russian) into
the folder given as the only argument, normally ``measure_twice/data``.
The example is described in ``docs/example_factory_ru.md``.

Usage: ``python tools/gen_factory.py measure_twice/data``
"""

import json
import sys
from pathlib import Path

# The name of every example starts with this word of its language.
PREFIX_RU = "Пример: "
PREFIX_EN = "Example: "

# ru text -> en text
EN = {
    "Настраивать склад или писать импорт?": (
        "Set up the warehouse or write an import?"
    ),
    "DESC": None,
    "наличие": "existence",
    "нет": "none",
    "Склад": "Warehouse",
    "работает": "running",
    "схема учёта": "accounting scheme",
    "старая": "old",
    "новая": "new",
    "обмен выгрузками": "exchange of exports",
    "не настроен": "not set up",
    "настроен": "set up",
    "параллельный учёт": "parallel accounting",
    "не идёт": "not running",
    "идёт": "running",
    "окончен": "finished",
    "персонал": "staff",
    "не обучен": "not trained",
    "обучен": "trained",
    "Старая система": "Old system",
    "выгрузка у поставщика ПО": "export at the software vendor",
    "не готова": "not ready",
    "готова": "ready",
    "отчёты CSV": "CSV reports",
    "выгружены": "exported",
    "Импорт": "Import",
    "написан": "written",
    "проверка на выборке": "sample check",
    "не проверен": "not checked",
    "проверен": "checked",
    "пробная работа": "trial run",
    "не шла": "not done",
    "прошла": "done",
    "работа за год": "work over the year",
    "шла": "done",
    "разбор ошибок за год": "error review over the year",
    "не шёл": "not done",
    "шёл": "done",
    "Номенклатура": "Item list",
    "карточка": "card",
    "загружена": "loaded",
    "остатки": "stock",
    "не сверены": "not reconciled",
    "сверены": "reconciled",
    "Спецификация": "Specification",
    "состав": "contents",
    "не сверен": "not reconciled",
    "сверен": "reconciled",
    "Настроить склад в отдельной базе": (
        "Set up the warehouse in a separate base"
    ),
    "Построить новую схему учёта": "Build a new accounting scheme",
    "Настроить обмен выгрузками": "Set up the exchange of exports",
    "Загрузить номенклатуру": "Load the item list",
    "Загрузить спецификации": "Load the specifications",
    "Обучить кладовщиков": "Train the storekeepers",
    "Вести параллельный учёт": "Keep parallel accounting",
    "Ждать окончания параллельного учёта": (
        "Wait for parallel accounting to end"
    ),
    "Ждать выгрузку от поставщика ПО": (
        "Wait for the export from the software vendor"
    ),
    "Выгрузить отчёты из старой системы": "Export reports from the old system",
    "Написать импорт CSV": "Write the CSV import",
    "Проверить импорт на выборке": "Check the import on a sample",
    "Пробная работа импорта": "Trial run of the import",
    "Выгружать отчёты и запускать импорт, год": (
        "Export reports and run the import, a year"
    ),
    "Разбирать ошибки импорта, год": "Sort out import errors, a year",
    "Сверить остатки выборочно": "Reconcile stock on a sample",
    "Сверить состав спецификаций": "Reconcile the contents of specifications",
    "Программист": "Programmer",
    "Аналитик": "Analyst",
    "Технолог": "Process engineer",
    "Кладовщик": "Storekeeper",
    "Программа": "Program",
    "стандартная загрузка из таблицы": "standard load from a table",
    "скрипт импорта CSV": "CSV import script",
    "бухгалтерская система": "accounting system",
    "старая система": "old system",
    "на позицию": "per item",
    "на весь справочник": "whole list",
    "TASK": None,
    "Б. Старая система остаётся, импорт её CSV": (
        "B. The old system stays, its CSV is imported"
    ),
    "Б без проверки импорта": "B without the import check",
    "А. Склад в отдельной базе, обмен выгрузками": (
        "A. Warehouse in a separate base, exchange of exports"
    ),
    "А без сверки остатков": "A without the stock reconciliation",
    "Выгрузить отчёты, ждать 5 дней": "Export the reports, wait 5 days",
    "Написать импорт": "Write the import",
    "Загрузить номенклатуру и спецификации скриптом": (
        "Load the item list and specifications by script"
    ),
    "Пробная работа, ждать 7 дней": "Trial run, wait 7 days",
    "Год ежедневной выгрузки и импорта": "A year of daily export and import",
    "Сверить остатки": "Reconcile stock",
    "Сверить состав": "Reconcile the contents",
    "Перенести спецификации вручную": "Move the specifications by hand",
    "Вести параллельный учёт и ждать его окончания, 180 дней": (
        "Keep parallel accounting and wait for its end, 180 days"
    ),
}

DESC_RU = (
    "Настраивать склад или писать импорт? Склад в бухгалтерской системе или "
    "импорт из CSV старой системы. "
    "Производственная компания, около 3000 позиций со "
    "спецификациями. Путь А: склад "
    "в отдельной базе бухгалтерской системы, новая схема учёта, "
    "перенос спецификаций "
    "вручную и полгода параллельного учёта. Путь Б: старая система "
    "остаётся, её отчёты "
    "CSV каждый день загружает импорт. Вес — на одну позицию; данные "
    "выдуманные."
)
DESC_EN = (
    "Set up the warehouse or write an import? The warehouse in the accounting "
    "system, or an import from the CSV of the old system. A "
    "manufacturing company, about 3000 items with specifications. "
    "Way A: "
    "the warehouse in a separate base of the accounting system, a "
    "new accounting scheme, "
    "specifications moved by hand and half a year of parallel "
    "accounting. Way B: the old "
    "system stays, an import loads its CSV reports every day. The "
    "weight is per item; the "
    "data are invented."
)
TASK_RU = (
    "Получить в бухгалтерской системе склад: остатки, движения и спецификации"
)
TASK_EN = (
    "Have the warehouse in the accounting system: stock, movements and "
    "specifications"
)

ENTITIES = [
    (
        "Склад",
        [
            ("наличие", ["нет", "работает"]),
            ("схема учёта", ["старая", "новая"]),
            ("обмен выгрузками", ["не настроен", "настроен"]),
            ("персонал", ["не обучен", "обучен"]),
            ("параллельный учёт", ["не идёт", "идёт", "окончен"]),
        ],
    ),
    (
        "Старая система",
        [
            ("выгрузка у поставщика ПО", ["не готова", "готова"]),
            ("отчёты CSV", ["нет", "выгружены"]),
        ],
    ),
    (
        "Импорт",
        [
            ("наличие", ["нет", "написан"]),
            ("проверка на выборке", ["не проверен", "проверен"]),
            ("пробная работа", ["не шла", "прошла"]),
            ("работа за год", ["не шла", "шла"]),
            ("разбор ошибок за год", ["не шёл", "шёл"]),
        ],
    ),
    (
        "Номенклатура",
        [
            ("карточка", ["нет", "загружена"]),
            ("остатки", ["не сверены", "сверены"]),
        ],
    ),
    (
        "Спецификация",
        [
            ("наличие", ["нет", "загружена"]),
            ("состав", ["не сверен", "сверен"]),
        ],
    ),
]

# name, entity, axis, from, to, extra
KINDS = [
    (
        "Настроить склад в отдельной базе",
        "Склад",
        "наличие",
        "нет",
        "работает",
        {},
    ),
    (
        "Построить новую схему учёта",
        "Склад",
        "схема учёта",
        "старая",
        "новая",
        {},
    ),
    (
        "Загрузить номенклатуру",
        "Номенклатура",
        "карточка",
        "нет",
        "загружена",
        {},
    ),
    (
        "Загрузить спецификации",
        "Спецификация",
        "наличие",
        "нет",
        "загружена",
        {"requires": [["Номенклатура", "карточка", "загружена"]]},
    ),
    (
        "Настроить обмен выгрузками",
        "Склад",
        "обмен выгрузками",
        "не настроен",
        "настроен",
        {},
    ),
    ("Обучить кладовщиков", "Склад", "персонал", "не обучен", "обучен", {}),
    (
        "Вести параллельный учёт",
        "Склад",
        "параллельный учёт",
        "не идёт",
        "идёт",
        {"requires": [["Склад", "обмен выгрузками", "настроен"]]},
    ),
    (
        "Ждать окончания параллельного учёта",
        "Склад",
        "параллельный учёт",
        "идёт",
        "окончен",
        {"waiting": 180, "waiting_unit": "days"},
    ),
    (
        "Ждать выгрузку от поставщика ПО",
        "Старая система",
        "выгрузка у поставщика ПО",
        "не готова",
        "готова",
        {"waiting": 5, "waiting_unit": "days"},
    ),
    (
        "Выгрузить отчёты из старой системы",
        "Старая система",
        "отчёты CSV",
        "нет",
        "выгружены",
        {
            "requires": [
                ["Старая система", "выгрузка у поставщика ПО", "готова"]
            ]
        },
    ),
    (
        "Написать импорт CSV",
        "Импорт",
        "наличие",
        "нет",
        "написан",
        {"requires": [["Старая система", "отчёты CSV", "выгружены"]]},
    ),
    (
        "Проверить импорт на выборке",
        "Импорт",
        "проверка на выборке",
        "не проверен",
        "проверен",
        {"check": True},
    ),
    (
        "Пробная работа импорта",
        "Импорт",
        "пробная работа",
        "не шла",
        "прошла",
        {"waiting": 7, "waiting_unit": "days"},
    ),
    (
        "Выгружать отчёты и запускать импорт, год",
        "Импорт",
        "работа за год",
        "не шла",
        "шла",
        {"requires": [["Импорт", "пробная работа", "прошла"]]},
    ),
    (
        "Разбирать ошибки импорта, год",
        "Импорт",
        "разбор ошибок за год",
        "не шёл",
        "шёл",
        {"requires": [["Импорт", "работа за год", "шла"]]},
    ),
    (
        "Сверить остатки выборочно",
        "Номенклатура",
        "остатки",
        "не сверены",
        "сверены",
        {"check": True},
    ),
    (
        "Сверить состав спецификаций",
        "Спецификация",
        "состав",
        "не сверен",
        "сверен",
        {"check": True},
    ),
]

COSTS = {
    "Настроить склад в отдельной базе": 1000,
    "Построить новую схему учёта": 6000,
    "Загрузить номенклатуру": 20,
    "Загрузить спецификации": 6,
    "Настроить обмен выгрузками": 200,
    "Обучить кладовщиков": 160,
    "Вести параллельный учёт": 3000,
    "Выгрузить отчёты из старой системы": 30,
    "Написать импорт CSV": 600,
    "Проверить импорт на выборке": 40,
    "Выгружать отчёты и запускать импорт, год": 500,
    "Разбирать ошибки импорта, год": 750,
    "Сверить остатки выборочно": 300,
    "Сверить состав спецификаций": 240,
}

EXECUTORS = {
    "Программист": 1,
    "Аналитик": 1,
    "Технолог": 1,
    "Кладовщик": 1.5,
    "Программа": 0,
}
INSTRUMENTS = [
    "бухгалтерская система",
    "стандартная загрузка из таблицы",
    "скрипт импорта CSV",
    "старая система",
]
ALL = "на весь справочник"
ONE = "на позицию"
ACC = "бухгалтерская система"
SCRIPT = "скрипт импорта CSV"

B_CALLS = [
    ("Ждать выгрузку от поставщика ПО", "Кладовщик", "старая система", ALL),
    ("Выгрузить отчёты из старой системы", "Кладовщик", "старая система", ALL),
    ("Написать импорт CSV", "Программист", SCRIPT, ALL),
    ("Проверить импорт на выборке", "Аналитик", SCRIPT, ALL),
    ("Загрузить номенклатуру", "Программа", SCRIPT, ALL),
    ("Загрузить спецификации", "Программа", SCRIPT, ALL),
    ("Пробная работа импорта", "Программа", SCRIPT, ALL),
    ("Выгружать отчёты и запускать импорт, год", "Кладовщик", SCRIPT, ALL),
    ("Разбирать ошибки импорта, год", "Аналитик", ACC, ALL),
    ("Сверить остатки выборочно", "Кладовщик", ACC, ALL),
    ("Сверить состав спецификаций", "Технолог", ACC, ALL),
]
B_STEPS = [
    ("Выгрузить отчёты, ждать 5 дней", 2),
    ("Написать импорт", 1),
    ("Проверить импорт на выборке", 1),
    ("Загрузить номенклатуру и спецификации скриптом", 2),
    ("Пробная работа, ждать 7 дней", 1),
    ("Год ежедневной выгрузки и импорта", 1),
    ("Разбирать ошибки импорта, год", 1),
    ("Сверить остатки", 1),
    ("Сверить состав", 1),
]
A_CALLS = [
    ("Настроить склад в отдельной базе", "Программист", ACC, ALL),
    ("Построить новую схему учёта", "Аналитик", ACC, ALL),
    (
        "Загрузить номенклатуру",
        "Аналитик",
        "стандартная загрузка из таблицы",
        ALL,
    ),
    ("Загрузить спецификации", "Технолог", ACC, ONE),
    ("Настроить обмен выгрузками", "Программист", ACC, ALL),
    ("Обучить кладовщиков", "Аналитик", ACC, ALL),
    ("Вести параллельный учёт", "Кладовщик", ACC, ALL),
    ("Ждать окончания параллельного учёта", "Кладовщик", ACC, ALL),
    ("Сверить остатки выборочно", "Кладовщик", ACC, ALL),
    ("Сверить состав спецификаций", "Технолог", ACC, ALL),
]
A_STEPS = [
    ("Настроить склад в отдельной базе", 1),
    ("Построить новую схему учёта", 1),
    ("Загрузить номенклатуру", 1),
    ("Перенести спецификации вручную", 1),
    ("Настроить обмен выгрузками", 1),
    ("Обучить кладовщиков", 1),
    ("Вести параллельный учёт и ждать его окончания, 180 дней", 2),
    ("Сверить остатки", 1),
    ("Сверить состав", 1),
]


def without(calls, steps, kind, step):
    calls = [c for c in calls if c[0] != kind]
    steps = [s for s in steps if s[0] != step]
    return calls, steps


VARIANTS = [
    (
        "B1",
        "Б. Старая система остаётся, импорт её CSV",
        "own",
        B_CALLS,
        B_STEPS,
    ),
    (
        "B2",
        "Б без проверки импорта",
        "own",
        *without(
            B_CALLS,
            B_STEPS,
            "Проверить импорт на выборке",
            "Проверить импорт на выборке",
        ),
    ),
    (
        "A1",
        "А. Склад в отдельной базе, обмен выгрузками",
        "other",
        A_CALLS,
        A_STEPS,
    ),
    (
        "A2",
        "А без сверки остатков",
        "other",
        *without(
            A_CALLS, A_STEPS, "Сверить остатки выборочно", "Сверить остатки"
        ),
    ),
]


def build(t, desc, task, prefix):
    def tt(x):
        return t(x)

    kinds = []
    for name, ent, axis, a, b, extra in KINDS:
        k = {
            "name": tt(name),
            "entity": tt(ent),
            "axis": tt(axis),
            "from": tt(a),
            "to": tt(b),
        }
        if extra.get("check"):
            k["check"] = True
        if "waiting" in extra:
            k["waiting"] = extra["waiting"]
            k["waiting_unit"] = extra["waiting_unit"]
        if "requires" in extra:
            k["requires"] = [[tt(x) for x in r] for r in extra["requires"]]
        kinds.append(k)
    variants = []
    for code, title, side, calls, steps in VARIANTS:
        variants.append(
            {
                "code": code,
                "title": tt(title),
                "side": side,
                "task": task,
                "calls": [[tt(x) for x in c] for c in calls],
                "steps": [{"text": tt(s), "calls": n} for s, n in steps],
            }
        )
    return {
        "format": 1,
        "name": prefix + tt("Настраивать склад или писать импорт?"),
        "description": desc,
        "existence_axis": {"name": tt("наличие"), "absent": tt("нет")},
        "entities": [
            {
                "name": tt(e),
                "axes": [
                    {"name": tt(a), "values": [tt(v) for v in vs]}
                    for a, vs in axes
                ],
            }
            for e, axes in ENTITIES
        ],
        "kinds": kinds,
        "executors": [tt(e) for e in EXECUTORS],
        "instruments": [tt(i) for i in INSTRUMENTS],
        "scopes": [tt(ONE), tt(ALL)],
        "batch_scope": tt(ALL),
        "variants": variants,
        "normalization": {
            "batch_size": 3000,
            "kind_costs": {tt(k): v for k, v in COSTS.items()},
            "executor_coefficients": {tt(k): v for k, v in EXECUTORS.items()},
            "scope_coefficients": {tt(ONE): 1, tt(ALL): 0.00033},
            "axis_skip_prices": {
                tt("Импорт"): {tt("проверка на выборке"): 0.8},
                tt("Номенклатура"): {tt("остатки"): 1.0},
                tt("Спецификация"): {tt("состав"): 1.5},
            },
            "labour_per_waiting_hour": 0.001,
        },
    }


def en(x):
    return EN[x]


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main():
    """Write both files into the folder named on the command line."""
    out = Path(sys.argv[1])
    ru = build(lambda x: x, DESC_RU, TASK_RU, PREFIX_RU)
    write(out / "factory_ru.json", ru)
    write(out / "factory.json", build(en, DESC_EN, TASK_EN, PREFIX_EN))


if __name__ == "__main__":
    main()
