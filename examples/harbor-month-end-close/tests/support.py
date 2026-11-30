"""Shared set-up for the tests: one clean September, built once."""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harbor import company as co            # noqa: E402
from harbor import dataset as ds            # noqa: E402
from harbor import errors as er             # noqa: E402
from harbor.close import run_close          # noqa: E402

MONTH = 9


@lru_cache(maxsize=None)
def world(seed: int = 2027, month: int = MONTH):
    books = co.Books(seed)
    return books, ds.truth_ledger(books, range(1, month)), er.Scenario.clean(books, month)


def run(scenario: er.Scenario, mode: str = "extended", seed: int = 2027, **changes):
    _books, closed, _clean = world(seed, scenario.month)
    inputs = ds.memory_inputs(scenario.books, scenario.month, mode, tables=scenario.tables, fx=scenario.fx,
                              budget_version=scenario.budget_version, closed=closed)
    for name, value in changes.items():
        setattr(inputs, name, value)
    return run_close(inputs)


def planted(error_id: str, seed: int = 2027, label=None):
    _books, _closed, clean = world(seed)
    scenario = clean.copy()
    item = er.plant(scenario, error_id, label if label is not None else seed)
    return scenario, item
