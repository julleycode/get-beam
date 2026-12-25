"""Each headline number has one calculation, one predicate and its own name.

The scans compare exact ``file:function -> hits`` maps, so a new copy, a changed
count and an entry that no longer matches anything all fail.
"""

import ast
import importlib
import inspect
from collections import Counter
from collections.abc import Callable
from itertools import combinations
from pathlib import Path

import pytest

import apps.api.main  # noqa: F401 — configures the SQLAlchemy mapper registry
from apps.api.definitions.metric_names import METRICS

pytestmark = pytest.mark.unit

_API = Path(__file__).resolve().parents[2] / "apps/api"
_SKIPPED_DIRS = {"migrations", "data"}


def _outer_functions(tree: ast.Module):
    """(name, node) per outermost function; a closure belongs to its container."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield f"{node.name}.{item.name}", item
                else:
                    yield node.name, item
        else:
            yield "<module>", node


def _count(source: str, matches: Callable[[ast.Compare], bool]) -> Counter:
    return Counter(
        name
        for name, root in _outer_functions(ast.parse(source))
        for node in ast.walk(root)
        if isinstance(node, ast.Compare) and matches(node)
    )


def _hits(matches: Callable[[ast.Compare], bool], *excluded: str) -> dict[str, int]:
    found = {}
    for path in sorted(_API.rglob("*.py")):
        rel = path.relative_to(_API)
        if rel.parts[0] in _SKIPPED_DIRS or rel.as_posix().startswith(excluded):
            continue
        for name, hits in _count(path.read_text(encoding="utf-8"), matches).items():
            found[f"{rel.as_posix()}:{name}"] = hits
    return found


def _is_attr(node: ast.AST, attr: str, owner: str | None = None) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == attr
        and (owner is None or (isinstance(node.value, ast.Name) and node.value.id == owner))
    )


def _equals(attr: str, literal: str, ops: tuple) -> Callable[[ast.Compare], bool]:
    def matches(node: ast.Compare) -> bool:
        sides = [node.left, *node.comparators]
        return (
            isinstance(node.ops[0], ops)
            and any(_is_attr(s, attr) for s in sides)
            and any(isinstance(s, ast.Constant) and s.value == literal for s in sides)
        )

    return matches


def _since(owner: str, attr: str) -> Callable[[ast.Compare], bool]:
    return lambda node: isinstance(node.ops[0], ast.GtE) and _is_attr(node.left, attr, owner)


def _pending_draft(node: ast.Compare) -> bool:
    sides = [node.left, *node.comparators]
    return (
        isinstance(node.ops[0], ast.Eq)
        and any(_is_attr(s, "status", "Draft") for s in sides)
        and any(_is_attr(s, "pending", "DraftStatus") for s in sides)
    )


def test_identified_is_never_compared_inline():
    matches = _equals("identity_status", "identified", (ast.Eq, ast.NotEq))
    assert _hits(matches, "definitions/", "services/identity_classification.py") == {}


def test_identified_scan_sees_an_inline_comparison():
    source = "def f():\n    return Visitor.identity_status == 'identified'\n"
    assert _count(source, _equals("identity_status", "identified", (ast.Eq,))) == {"f": 1}


def test_enriched_is_compared_inline_in_the_four_known_places_only():
    # Outside every phase of the registry work; see the known-exceptions note.
    assert _hits(_equals("enrichment_status", "enriched", (ast.Eq,)), "definitions/") == {
        "routers/segments.py:trigger_segmentation": 1,
        "tasks/segmentation_tasks.py:_check_triggers": 1,
        "tasks/segmentation_tasks.py:_run_segmentation_for_site": 1,
        "services/segmentation_trigger.py:check_and_trigger_segmentation": 1,
    }


@pytest.mark.parametrize(
    "matches,expected",
    [
        pytest.param(
            _since("IdentifiedVisitor", "resolved_at"),
            # Both list rows, neither counts.
            {
                "services/daily_digest.py:_visitor_details": 1,
                "services/outcome_digest.py:_top_visitors_this_week": 1,
            },
            id="identified-since",
        ),
        pytest.param(
            _since("Conversion", "occurred_at"),
            # Per goal and per campaign (a third hit means the totals copy is
            # back), and per company.
            {
                "routers/outcomes.py:outcomes_report": 2,
                "services/account_rollup.py:_rollup": 1,
            },
            id="conversions-since",
        ),
        pytest.param(
            _pending_draft,
            # Claim or reject single drafts, never count them.
            {
                "services/draft_approval.py:claim_draft_for_approval": 1,
                "services/draft_approval.py:reject_pending_draft": 1,
                "services/draft_approval.py:auto_reject_siblings": 1,
                "services/identity_history.py:_set_drafts_aside": 1,
            },
            id="pending-drafts",
        ),
    ],
)
def test_shared_counts_are_not_copied(matches, expected):
    assert _hits(matches, "services/metrics.py") == expected


def test_monthly_usage_is_read_in_three_files_only():
    readers = {
        path.relative_to(_API).as_posix()
        for path in _API.rglob("*.py")
        if path.relative_to(_API).parts[0] not in _SKIPPED_DIRS
        and "monthly_identified_count" in path.read_text(encoding="utf-8")
    }
    assert readers == {"services/billing.py", "routers/billing.py", "models/user.py"}


@pytest.mark.parametrize("key", METRICS)
def test_every_metric_names_the_code_that_computes_it(key):
    metric = METRICS[key]
    module, name = metric["source"].split(":")
    function = getattr(importlib.import_module(module), name)
    assert callable(function)
    if "tool" in metric:
        assert f'name="{metric["tool"]}"' in inspect.getsource(function)


def _reused_labels(metrics: dict) -> list[tuple[str, str]]:
    same = ("family", "population", "window", "predicate")
    return [
        (a, b)
        for (a, x), (b, y) in combinations(metrics.items(), 2)
        if x["label"] == y["label"]
        and x["source"] != y["source"]
        and not (all(x[f] == y[f] for f in same) and x["grain"] != y["grain"])
    ]


def test_a_label_never_names_two_calculations():
    assert _reused_labels(METRICS) == []


def test_a_reused_label_is_reported():
    kpi = METRICS["kpi.identified"]
    clash = {**kpi, "source": "elsewhere:f", "population": "someone else"}
    assert _reused_labels({"a": kpi, "b": clash}) == [("a", "b")]
    same_grain = {**kpi, "source": "elsewhere:f"}
    assert _reused_labels({"a": kpi, "b": same_grain}) == [("a", "b")]
