"""The autonomy decision is pure, evidence-only and unreachable (Phase 3a)."""

import ast
from pathlib import Path

import pytest

from apps.api.services.engage_autonomy import AutonomyDecision, autonomy_gate
from apps.api.services.engage_track_record import PlaybookStats

pytestmark = pytest.mark.unit

_API = Path(__file__).resolve().parents[2] / "apps" / "api"
_MODULE = _API / "services" / "engage_autonomy.py"


def _stats(sample: int, positive: int, *, rate_known: bool = True) -> PlaybookStats:
    return PlaybookStats(
        strategy="direct",
        sends=sample,
        replies_back=positive,
        positive_outcomes=positive,
        sample_size=sample,
        positive_contacts=positive,
        positive_rate=positive / sample if sample and rate_known else None,
    )


@pytest.mark.parametrize(
    "stats,allowed,reason,sample_n,rate",
    [
        (None, False, "insufficient_history", 0, 0.0),
        (_stats(0, 0), False, "insufficient_history", 0, 0.0),
        (_stats(19, 19), False, "insufficient_history", 19, 1.0),
        (_stats(20, 7), False, "below_positive_rate", 20, 0.35),
        (_stats(20, 8), True, "threshold_met", 20, 0.4),
        (_stats(50, 50), True, "threshold_met", 50, 1.0),
    ],
)
def test_autonomy_gate_pure_function_of_outcome_history(
    stats, allowed, reason, sample_n, rate
):
    expected = AutonomyDecision(allowed, reason, sample_n, rate)
    assert autonomy_gate(stats, 20, 0.4) == expected
    assert autonomy_gate(stats, 20, 0.4) == expected, "not deterministic"


@pytest.mark.parametrize("stats", [None, _stats(0, 0), _stats(1, 0, rate_known=False)])
def test_zero_thresholds_still_refuse_without_evidence(stats):
    decision = autonomy_gate(stats, 0, 0.0)
    assert (decision.allowed, decision.reason) == (False, "insufficient_history")


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


def test_autonomy_gate_module_is_pure():
    assert _imports(_MODULE) == {
        "dataclasses.dataclass",
        "typing.Optional",
        "apps.api.services.engage_track_record.PlaybookStats",
    }
    tree = ast.parse(_MODULE.read_text())
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Global, ast.Await))]
    assert not [n for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))]


def test_autonomy_gate_has_no_production_caller():
    scanned = 0
    for path in _API.rglob("*.py"):
        if path == _MODULE:
            continue
        scanned += 1
        hits = [n for n in _imports(path) if "engage_autonomy" in n.split(".")]
        assert not hits, f"{path} imports the autonomy gate before Phase 3b"
    assert scanned > 100, "the walk did not cover the API package"
