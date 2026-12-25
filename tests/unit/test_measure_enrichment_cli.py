"""The measurement script: totals only, no accidental spending, nothing written."""

import asyncio
import csv
import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import measure_enrichment as cli  # noqa: E402

from apps.api.config import settings  # noqa: E402
from apps.api.services import enricher as enricher_mod  # noqa: E402
from apps.api.services.enricher import ProviderUnavailable  # noqa: E402


def write(path: Path, columns: str, rows) -> Path:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns.split(","))
        writer.writerows(rows)
    return path


def truth_file(tmp_path, n=30) -> Path:
    rows = [(f"person{i}@secret.example", f"Secret Name{i}", "CEO") for i in range(n)]
    return write(tmp_path / "truth.csv", "email,full_name,job_title", rows)


def results_file(tmp_path, n=30, correct=24) -> Path:
    rows = [
        ("pdl", f"PERSON{i}@secret.example", f"Secret Name{i}", "ceo" if i < correct else "Chef")
        for i in range(n)
    ]
    return write(tmp_path / "results.csv", "provider,email,full_name,job_title", rows)


# ─────────────────────────── report ───────────────────────────


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_n29_prints_no_rate(tmp_path, capsys, extra):
    files = [str(truth_file(tmp_path, 29)), "--results", str(results_file(tmp_path, 29))]
    assert cli.main([*files, *extra]) == 0
    out = capsys.readouterr().out
    assert "not enough data (n=29)" in out
    assert "%]" not in out and '"low"' not in out


def test_n30_prints_rate_interval_and_sample(tmp_path, capsys):
    files = [str(truth_file(tmp_path)), "--results", str(results_file(tmp_path))]
    assert cli.main(files) == 0
    assert "precision: 80.0% [62.7%, 90.5%] (n=30)" in capsys.readouterr().out
    assert cli.main([*files, "--json"]) == 0
    captured = capsys.readouterr()
    fields = json.loads(captured.out)["providers"]["pdl"]["fields"]
    assert fields["job_title"]["precision"] == {
        "n": 30,
        "rate": 0.8,
        "low": 0.6269,
        "high": 0.9049,
    }
    assert "secret" not in (captured.out + captured.err).lower()


def test_a_missing_answer_counts_as_not_found(tmp_path, capsys):
    results = results_file(tmp_path, n=15)
    assert cli.main([str(truth_file(tmp_path)), "--results", str(results), "--json"]) == 0
    fields = json.loads(capsys.readouterr().out)["providers"]["pdl"]["fields"]
    assert fields["job_title"]["coverage"]["rate"] == 0.5


def test_minimum_sample_cannot_be_lowered(tmp_path):
    with pytest.raises(SystemExit):
        cli.main([str(truth_file(tmp_path)), "--mock", "--min-sample", "5"])


def test_mock_run_on_the_fixture_says_it_is_synthetic(capsys):
    assert cli.main([str(cli.FIXTURE), "--mock"]) == 0
    out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "wrong person" in out and "conflict between providers" in out


def test_fixture_is_synthetic():
    rows, _ = cli.read_rows(cli.FIXTURE, required=("email",))
    assert len(rows) >= 30
    assert all(row["email"].endswith(".example") for row in rows)


# ─────────────────────────── files ───────────────────────────


@pytest.mark.parametrize(
    "columns,rows",
    [
        ("person0@secret.example,Secret Name0,CEO", []),  # no header line
        ("email,job_title", [("person0@secret.example", "CEO", "extra")]),
        ("email,job_title", [("person0@secret.example",)]),
        ("email,job_title", [("person0@secret.example", "a"), ("PERSON0@secret.example", "b")]),
        ("email,company_headcount", [("person0@secret.example", "Secret")]),
        ("email,email", []),
        ("job_title", [("Secret",)]),
        ("email", []),
    ],
)
def test_a_bad_file_is_refused_without_repeating_it(tmp_path, capsys, columns, rows):
    path = write(tmp_path / "bad.csv", columns, rows)
    assert cli.main([str(path), "--mock"]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "Refused" in captured.err
    assert "secret" not in captured.err.lower() and "person0" not in captured.err.lower()


def test_an_address_in_the_provider_column_is_not_printed(tmp_path, capsys):
    results = write(
        tmp_path / "r.csv", "email,provider", [("person0@secret.example", "x@secret.example")]
    )
    assert cli.main([str(truth_file(tmp_path)), "--results", str(results)]) == 2
    assert "secret" not in capsys.readouterr().err


def test_a_file_tracked_by_git_is_refused(tmp_path, capsys):
    path = truth_file(tmp_path)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    assert cli.main([str(path), "--mock"]) == 0
    subprocess.run(["git", "-C", str(tmp_path), "add", path.name], check=True)
    assert cli.main([str(path), "--mock"]) == 2
    assert "must not be in git" in capsys.readouterr().err


# ─────────────────────────── spending ───────────────────────────


@pytest.fixture
def ready(monkeypatch):
    """Everything set for a live run, except that this is a test."""
    for name, value in {
        "people_data_labs_api_key": "k",
        "apollo_api_key": "k",
        "apollo_enabled": True,
        "mock_external_apis": False,
        "app_env": "test",
    }.items():
        monkeypatch.setattr(settings, name, value)


def test_live_never_runs_in_tests(tmp_path, ready, capsys):
    args = [str(truth_file(tmp_path)), "--live", "--provider", "pdl", "--max-spend-usd", "5"]
    assert cli.main(args, ask=lambda _: "spend 5") == 2
    assert "inside tests" in capsys.readouterr().err


@pytest.mark.parametrize("cap", [None, 0, -1, float("nan"), float("inf")])
def test_live_needs_a_real_cap(monkeypatch, ready, cap):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    with pytest.raises(cli.Refused, match="max-spend-usd"):
        cli.check_live(["pdl"], cap)


@pytest.mark.parametrize(
    "providers,setting,value,message",
    [
        ([], None, None, "--provider"),
        (["apollo"], None, None, "No price"),  # recorded as 0 today
        (["pdl"], "app_env", "production", "production"),
        (["pdl"], "app_env", "prodd", "production"),
        (["pdl"], "mock_external_apis", True, "MOCK"),
        (["pdl"], "people_data_labs_api_key", "", "not configured"),
    ],
)
def test_live_refusals(monkeypatch, ready, providers, setting, value, message):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    cli.check_live(["pdl"], 5)  # allowed before the change
    if setting:
        monkeypatch.setattr(settings, setting, value)
    with pytest.raises(cli.Refused, match=message):
        cli.check_live(providers, 5)


def test_live_needs_typed_confirmation():
    def closed(_):
        raise EOFError

    cli.confirm(["pdl"], 3, 5.0, lambda _: "spend 5")
    for ask in (lambda _: "yes", lambda _: "", closed):
        with pytest.raises(cli.Refused, match="Nothing was sent"):
            cli.confirm(["pdl"], 3, 5.0, ask)


@pytest.mark.parametrize("cap,calls", [(0.27, 0), (0.28, 1), (0.84, 3), (1.11, 3), (99, 5)])
def test_stops_before_the_call_that_would_pass_the_cap(cap, calls):
    asked = []

    async def lookup(email):
        asked.append(email)
        # Failures count too: whether one was billed is not known.
        if len(asked) == 2:
            raise ProviderUnavailable("no")
        return {"job_title": "CEO"}

    emails = [f"p{i}@x.example" for i in range(5)]
    answers, spent, stopped = asyncio.run(cli.run_live(emails, {"pdl": lookup}, cap))
    assert len(asked) == calls and spent <= cap and spent == pytest.approx(0.28 * calls)
    assert stopped is (calls < 5)
    assert answers["pdl"].unavailable == (1 if calls >= 2 else 0)
    assert len(answers["pdl"].rows) == calls - answers["pdl"].unavailable


@pytest.mark.parametrize("status", [200, 404, 429])
def test_a_live_lookup_is_one_request_and_writes_nowhere(monkeypatch, ready, status):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(status, json={"data": {"full_name": "A B", "job_title": "CEO"}})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        enricher_mod.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(handler), **kw),
    )

    touched = []
    monkeypatch.setattr(enricher_mod, "get_redis", lambda: touched.append("redis"))
    monkeypatch.setattr(enricher_mod, "log_api_call", lambda **kw: touched.append("ledger"))

    answers, _, _ = asyncio.run(
        cli.run_live(["a@x.example"], {"pdl": cli.live_lookup("pdl")}, 5)
    )
    assert len(sent) == 1  # no hidden retry, which could be billed again
    assert touched == []
    if status == 200:
        row = answers["pdl"].rows["a@x.example"]
        assert row["job_title"] == "CEO" and set(cli.LIVE_FIELDS) <= set(row)
    elif status == 404:
        assert answers["pdl"].rows == {"a@x.example": {}}
    else:
        assert answers["pdl"].unavailable == 1
