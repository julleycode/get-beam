"""One home for intent thresholds and vocabulary (apps/api/definitions)."""

import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

import apps.api.main  # noqa: F401 — configures the SQLAlchemy mapper registry
from apps.api import definitions
from apps.api.definitions import predicates

pytestmark = pytest.mark.unit

_ROOT = Path(__file__).resolve().parents[2]
_API = _ROOT / "apps/api"
_BANDS = {20, 40, 60, 70}


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def test_band_values():
    values = {name: value for name, (value, _) in definitions.INTENT_BANDS.items()}
    assert values == {
        "RESOLUTION_FLOOR": 20,
        "HIGH_INTENT": 40,
        "DEEP_SIGNAL": 60,
        "DISPLAY_STRONG": 70,
    }
    for name, value in values.items():
        assert type(value) is int
        assert getattr(definitions, name) == value


def test_glossary_thresholds_are_registered_bands():
    for term, (meaning, threshold) in definitions.GLOSSARY.items():
        assert meaning, term
        assert threshold == "none" or threshold in definitions.INTENT_BANDS, term


@pytest.mark.parametrize("name", ["__init__", "intent_bands", "vocabulary"])
def test_leaf_modules_import_nothing_else(name):
    for node in ast.walk(_tree(_API / "definitions" / f"{name}.py")):
        assert not isinstance(node, ast.Import), ast.unparse(node)
        if isinstance(node, ast.ImportFrom):
            assert name == "__init__" and node.level == 1, ast.unparse(node)
            assert node.module in {"intent_bands", "vocabulary"}, ast.unparse(node)
        assert not (isinstance(node, ast.Name) and node.id in {"importlib", "__import__"})


def test_importing_the_package_loads_no_other_app_module():
    code = (
        "import sys, apps.api.definitions\n"
        "print([m for m in sys.modules if m.startswith('apps.api.')"
        " and not m.startswith('apps.api.definitions')])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=_ROOT, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"


def test_models_never_import_the_predicates():
    for path in (_API / "models").rglob("*.py"):
        for node in ast.walk(_tree(path)):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                text = ast.unparse(node)
                assert not ("definitions" in text and "predicates" in text), f"{path}: {text}"


@pytest.mark.parametrize("term,home", definitions.PREDICATE_HOMES.items())
def test_predicate_homes_resolve(term, home):
    module, attribute = home.split(":")
    assert callable(getattr(importlib.import_module(module), attribute)), term


@pytest.mark.parametrize(
    "build,expected",
    [
        (predicates.identified_filter, "visitors.identity_status = 'identified'"),
        (predicates.candidate_filter, "visitors.identity_status = 'candidate'"),
        (predicates.high_intent_filter, "visitors.intent_score >= 40"),
        (predicates.enriched_filter, "visitors.enrichment_status = 'enriched'"),
    ],
)
def test_sql_predicates(build, expected):
    assert str(build().compile(compile_kwargs={"literal_binds": True})) == expected


def test_assistant_states_the_real_resolution_floor():
    from apps.api.routers import ai

    assert str(definitions.RESOLUTION_FLOOR) in ai._RULES
    assert "40" not in ai._RULES
    assert "intent>=40" not in Path(ai.__file__).read_text(encoding="utf-8")


def _is_band(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value in _BANDS


def _mentions_intent_score(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Attribute) and n.attr == "intent_score" for n in ast.walk(node))


def _loose_thresholds(tree: ast.Module) -> list[int]:
    lines = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and _is_band(node.value):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any("INTENT" in ast.unparse(t) for t in targets):
                lines.append(node.lineno)
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if any(map(_is_band, sides)) and any(map(_mentions_intent_score, sides)):
                lines.append(node.lineno)
    return lines


def test_no_intent_threshold_is_written_outside_the_registry():
    skipped = {"definitions", "migrations", "scripts", "data"}
    hits = [
        f"{path.relative_to(_ROOT)}:{line}"
        for path in sorted(_API.rglob("*.py"))
        if path.relative_to(_API).parts[0] not in skipped
        for line in _loose_thresholds(_tree(path))
    ]
    assert hits == []
