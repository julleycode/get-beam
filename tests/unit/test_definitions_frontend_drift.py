"""The dashboard's copy of the registry must match apps/api/definitions."""

import json
import re
from pathlib import Path

import pytest

from apps.api import definitions
from apps.api.definitions.metric_names import METRICS

pytestmark = pytest.mark.unit

_ROOT = Path(__file__).resolve().parents[2]
_WEB = _ROOT / "apps/web/src"
_MIRROR = _WEB / "lib/definitions.ts"
_VISITOR_LIST = _WEB / "app/dashboard/visitors/page.tsx"
_VISITOR_DETAIL = _WEB / "app/dashboard/visitors/[visitorId]/page.tsx"

_BAND_LINE = re.compile(
    r"^export const (RESOLUTION_FLOOR|HIGH_INTENT|DEEP_SIGNAL|DISPLAY_STRONG) = (\d+);$",
    re.MULTILINE,
)


def _band_mismatches(ts: str) -> set[str]:
    web = {name: int(value) for name, value in _BAND_LINE.findall(ts)}
    api = {name: value for name, (value, _) in definitions.INTENT_BANDS.items()}
    return {name for name in api if web.get(name) != api[name]}


def _hits(pattern: str, files, flags: int = 0) -> list[str]:
    return [
        f"{path.relative_to(_ROOT)}: {match.group(0)}"
        for path in files
        for match in re.finditer(pattern, path.read_text(encoding="utf-8"), flags)
    ]


def _web_files() -> list[Path]:
    return [p for p in sorted(_WEB.rglob("*")) if p.suffix in {".ts", ".tsx"}]


def test_bands_match():
    assert _band_mismatches(_MIRROR.read_text(encoding="utf-8")) == set()


def test_a_changed_or_missing_band_is_reported():
    ts = _MIRROR.read_text(encoding="utf-8")
    line = "export const HIGH_INTENT = 40;"
    assert line in ts
    assert _band_mismatches(ts.replace(line, "export const HIGH_INTENT = 45;")) == {"HIGH_INTENT"}
    assert _band_mismatches(ts.replace(line, "")) == {"HIGH_INTENT"}


@pytest.mark.parametrize("name", ["IDENTITY_STATUSES", "RETIRED_IDENTITY_STATUSES"])
def test_identity_statuses_match(name):
    ts = _MIRROR.read_text(encoding="utf-8")
    match = re.search(rf"^export const {name} = (\[.*\]) as const;$", ts, re.MULTILINE)
    assert match and tuple(json.loads(match.group(1))) == getattr(definitions, name)


def test_contact_label_matches():
    label = definitions.RECENTLY_ACTIVE_CONTACT_LABEL
    line = f'export const RECENTLY_ACTIVE_CONTACT_LABEL = "{label}";'
    assert line in _MIRROR.read_text(encoding="utf-8").splitlines()


def test_visitor_detail_copy_uses_the_mirror():
    source = _VISITOR_DETAIL.read_text(encoding="utf-8")
    assert '"@/lib/definitions"' in source
    assert not re.search(r"Intent \d+\+", source)


def test_visitor_pages_compare_against_named_bands():
    assert _hits(r">=\s*(20|40|60|70)\b", [_VISITOR_LIST, _VISITOR_DETAIL]) == []


def test_no_web_copy_spells_out_a_band():
    files = [p for p in _web_files() if p != _MIRROR and not p.name.endswith(".test.ts")]
    assert _hits(r"\b(20|40|60|70)\+", files) == []


def test_recently_active_contacts_are_not_called_hot():
    files = [*sorted((_ROOT / "apps/api").rglob("*.py")), *_web_files()]
    assert _hits(r"\bHot(Imported)?Contact(sSummary)?\b|getHotImportedContacts", files) == []
    assert _hits(r"hot imported contact", files, re.IGNORECASE) == []


def test_metric_labels_match_and_are_used():
    ts = _MIRROR.read_text(encoding="utf-8")
    match = re.search(r"^export const METRIC_LABELS = (\{.*?\}) as const;$", ts, re.M | re.S)
    labels = json.loads(match.group(1))
    assert labels == {key: METRICS[key]["label"] for key in labels}
    # The trend chart draws the same numbers per day under the same names.
    for name in ("visitors", "identified", "high_intent"):
        assert labels[f"kpi.{name}"] == METRICS[f"trend.{name}"]["label"]

    shown = {
        "components/kpi-strip.tsx": ("kpi.visitors", "kpi.identified", "kpi.high_intent"),
        "components/funnel-trend-chart.tsx": ("kpi.visitors", "kpi.identified", "kpi.high_intent"),
        "app/dashboard/costs/page.tsx": ("costs.owned_coverage",),
    }
    for file, keys in shown.items():
        source = (_WEB / file).read_text(encoding="utf-8")
        for key in keys:
            assert f'METRIC_LABELS["{key}"]' in source, (file, key)
