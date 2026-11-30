"""The worked example: Harbor's September 2027 close, delivered twice.

Submission 1 is what the three entities send first. Ten errors are planted in
it. The workflow runs, stops, and returns an exception log.

Submission 2 is what comes back. It is built by a rule, not by hand: every
planted error the first run raised is corrected at source, and every error it
did not raise is still there. The second run therefore shows two things: a
close that is ready for review, and what is still wrong in it.
"""
from __future__ import annotations

from pathlib import Path

from . import company as co
from . import dataset as ds
from . import errors as er
from .close import load_inputs, run_close
from .model import write_rows

SEED, MONTH = 2027, 9
PERIOD = co.period_label(MONTH)
# (error, seed). The seeds were chosen to spread the errors over the three entities.
# The two listed first are planted first, so later picks cannot move them.
PLAN = [("P19", "example-6"), ("P21", "example-2"), ("P01", "example-1"), ("P06", "example-2"),
        ("P05", "example-2"), ("P12", "example-2"), ("P13", "example-1"), ("P15", "example-4"),
        ("P17", "example-6"), ("P11", "example-4")]


def scenarios():
    books = co.Books(SEED)
    clean = er.Scenario.clean(books, MONTH)
    first = clean.copy()
    for error_id, seed in PLAN:
        er.plant(first, error_id, seed)
    return books, clean, first


def write_submission(folder, scenario: er.Scenario) -> None:
    folder = Path(folder)
    co.write_exports(scenario.tables, folder / "exports")
    write_rows(scenario.fx, list(scenario.fx[0]), folder / "fx_rates.csv")


def build(root) -> dict:
    """Write ``config/`` and ``data/`` for the worked example and return the answer key."""
    root = Path(root)
    books, clean, first = scenarios()
    ds.write_config(root / "config", PERIOD)
    ds.write_data(root / "data", books, MONTH)
    one = root / "data" / PERIOD / "submission-1"
    write_submission(one, first)
    result = run_close(load_inputs(root / "config", root / "data", one))
    missed = [p for p in first.planted if er.outcome(p, result.exceptions)[0] == "missed"]
    second = er.replant(clean, missed)
    write_submission(root / "data" / PERIOD / "submission-2", second)
    return {"books": books, "clean": clean, "first": first, "second": second}
