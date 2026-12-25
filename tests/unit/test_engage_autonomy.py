"""The autonomy gate: arithmetic, purity, and that nothing calls it yet."""

import ast
import inspect
import pathlib

import pytest

from apps.api.services import engage_autonomy
from apps.api.services.engage_autonomy import autonomy_gate
from apps.api.services.engage_track_record import POSITIVE_OUTCOMES, StrategyStats

pytestmark = pytest.mark.unit

API = pathlib.Path(engage_autonomy.__file__).resolve().parents[1]


def _stats(sample_n: int, positive: int) -> StrategyStats:
    return StrategyStats("direct", sample_n=sample_n, positive_contacts=positive)


@pytest.mark.parametrize(
    "stats, allowed, reason",
    [
        (None, False, "insufficient_history"),
        (_stats(0, 0), False, "insufficient_history"),
        (_stats(19, 19), False, "insufficient_history"),
        (_stats(20, 7), False, "below_positive_rate"),
        (_stats(20, 8), True, "track_record_met"),
        (_stats(200, 200), True, "track_record_met"),
    ],
)
def test_autonomy_gate_pure_function_of_outcome_history(stats, allowed, reason):
    decision = autonomy_gate(stats, 20, 0.4)
    assert decision == {
        "allowed": allowed,
        "reason": reason,
        "sample_n": stats.sample_n if stats else 0,
        "positive_rate": stats.positive_rate if stats else 0.0,
    }


def test_zero_history_is_refused_even_with_zero_thresholds():
    assert autonomy_gate(None, 0, 0.0)["allowed"] is False


def test_likes_are_not_a_positive_outcome():
    assert POSITIVE_OUTCOMES == ("reply_received", "attributed_visit")


def test_autonomy_gate_module_is_pure():
    assert list(inspect.signature(autonomy_gate).parameters) == [
        "stats",
        "min_outcomes",
        "min_positive_rate",
    ]
    tree = ast.parse(inspect.getsource(engage_autonomy))
    type_only = {
        id(n)
        for block in ast.walk(tree)
        if isinstance(block, ast.If) and getattr(block.test, "id", "") == "TYPE_CHECKING"
        for n in ast.walk(block)
    }
    runtime = {
        n.module if isinstance(n, ast.ImportFrom) else n.names[0].name
        for n in ast.walk(tree)
        if isinstance(n, (ast.Import, ast.ImportFrom)) and id(n) not in type_only
    }
    assert runtime == {"__future__", "typing"}


def test_autonomy_gate_has_no_production_caller():
    callers = []
    for path in API.rglob("*.py"):
        if path.name == "engage_autonomy.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(a.name for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            if any(n.split(".")[-1] == "engage_autonomy" for n in names):
                callers.append(str(path))
    assert callers == []
