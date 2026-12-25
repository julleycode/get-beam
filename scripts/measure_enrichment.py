"""Measure enrichment against people whose details you already know.

    python scripts/measure_enrichment.py TRUTH.csv --results ANSWERS.csv
    python scripts/measure_enrichment.py tests/fixtures/enrichment_truth.csv --mock
    python scripts/measure_enrichment.py TRUTH.csv --live --provider pdl --max-spend-usd 10

Offline unless --live is given. Prints totals only, never an address or a name.
Full instructions: docs/measure-enrichment.md
"""

import argparse
import asyncio
import csv
import json
import logging
import math
import os
import re
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import structlog  # noqa: E402

from apps.api.config import _KNOWN_NONPROD_ENVS, settings  # noqa: E402
from apps.api.services.api_pricing import price_for  # noqa: E402
from apps.api.services.enricher import Enricher, ProviderUnavailable  # noqa: E402
from apps.api.services.enrichment_evidence import _NUMBER_FIELDS  # noqa: E402
from apps.api.services.enrichment_scoring import (  # noqa: E402
    MIN_SAMPLE,
    SCORED_FIELDS,
    ProviderAnswers,
    Rate,
    Row,
    score,
)

FIXTURE = ROOT / "tests" / "fixtures" / "enrichment_truth.csv"
VALUE_COLUMNS = ("full_name", *SCORED_FIELDS)
# What a lookup without a site visitor returns. The headline and company facts are
# added only for a real visitor, so a live run cannot measure them.
LIVE_FIELDS = (
    "job_title",
    "company_name",
    "company_size",
    "industry",
    "seniority_level",
    "linkedin_url",
    "twitter_handle",
    "facebook_url",
    "github_url",
)
METRICS = """\
coverage      answered / asked people with a known value
precision     correct / answered people with a known value
wrong person  returned name contradicts the known name / people with both names
conflict      providers disagree / people with two or more answers
Each rate shows a 95% Wilson interval and its sample size (n)."""

Lookup = Callable[[str], Awaitable[Row | None]]


class Refused(Exception):
    """Shown to the operator. Never holds a value from a file."""


# ─────────────────────────── files ───────────────────────────


def refuse_if_tracked(path: Path) -> None:
    """Truth and answer files hold real people, and this repository is public."""
    path = path.resolve()
    if path == FIXTURE.resolve():
        return
    try:
        git = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", path.name],
            cwd=path.parent,
            env={**os.environ, "LC_ALL": "C"},
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise Refused("Could not check whether the file is tracked by git.") from exc
    if git.returncode == 0:
        raise Refused("A file with real people must not be in git. Move it out first.")
    if git.returncode != 1 and "not a git repository" not in git.stderr:
        raise Refused("Could not check whether the file is tracked by git.")


def read_rows(path: Path, *, required: tuple[str, ...]) -> tuple[list[Row], list[str]]:
    """Cleaned rows and the value columns present. Errors name positions, never
    content: the first line of a file without a header is somebody's details."""
    refuse_if_tracked(path)
    allowed = (*required, *VALUE_COLUMNS)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, strict=True)
        columns = [(c or "").strip().lower() for c in reader.fieldnames or []]
        reader.fieldnames = columns
        for position, column in enumerate(columns, 1):
            if column not in allowed or columns.count(column) > 1:
                raise Refused(
                    f"Column {position} is unknown or repeated. Allowed: {', '.join(allowed)}."
                )
        if missing := [c for c in required if c not in columns]:
            raise Refused(f"Missing column: {', '.join(missing)}.")
        rows = []
        for number, raw in enumerate(reader, 2):
            if None in raw or None in raw.values():
                raise Refused(f"Row {number} does not have one value per column.")
            row: Row = {k: v.strip() for k, v in raw.items() if v.strip()}
            if any(c not in row for c in required):
                raise Refused(f"Row {number} has no {' or no '.join(required)}.")
            row["email"] = row["email"].lower()
            for name in _NUMBER_FIELDS.intersection(row):
                try:
                    row[name] = float(row[name])
                except ValueError:
                    raise Refused(f"Row {number}: {name} is not a number.") from None
            rows.append(row)
    return rows, [c for c in columns if c in VALUE_COLUMNS]


def read_truth(path: Path) -> dict[str, Row]:
    rows, _ = read_rows(path, required=("email",))
    truth = {row["email"]: row for row in rows}
    if not rows:
        raise Refused("The truth file has no rows.")
    if len(truth) != len(rows):
        raise Refused("An address appears twice in the truth file.")
    return truth


def read_results(path: Path, truth: dict[str, Row]) -> dict[str, ProviderAnswers]:
    """One row per provider and person. Someone in the truth file with no row for a
    provider counts as asked and not found."""
    rows, columns = read_rows(path, required=("email", "provider"))
    answers: dict[str, ProviderAnswers] = {}
    seen = set()
    for number, row in enumerate(rows, 2):
        provider = row["provider"].lower()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,29}", provider):
            raise Refused(f"Row {number}: provider must be a short name such as pdl.")
        if (provider, row["email"]) in seen:
            raise Refused(f"Row {number} repeats a provider and address.")
        seen.add((provider, row["email"]))
        given = answers.setdefault(
            provider, ProviderAnswers(fields=columns, rows={email: {} for email in truth})
        )
        if row["email"] in truth:
            given.rows[row["email"]] = row
    if not answers:
        raise Refused("The results file has no rows.")
    return answers


def mock_answers(truth: dict[str, Row]) -> dict[str, ProviderAnswers]:
    """Invented answers that exercise every part of the report."""

    def answer(index: int, row: Row) -> Row:
        if index % 5 == 0:
            return {}
        given = {k: v for k, v in row.items() if k in VALUE_COLUMNS}
        if index % 7 == 0 and "job_title" in given:
            given["job_title"] = "Synthetic wrong title"
        if index % 11 == 0:
            given["full_name"] = "Somebody Else"
        return given

    return {
        name: ProviderAnswers(
            fields=SCORED_FIELDS,
            rows={e: answer(i + shift, row) for i, (e, row) in enumerate(truth.items())},
        )
        for name, shift in (("mock_a", 0), ("mock_b", 3))
    }


# ─────────────────────────── live ───────────────────────────


class _NothingStored(Enricher):
    """A lookup that cannot write anywhere: no database, and no shared cache, because
    the configured Redis may be production's."""

    def __init__(self) -> None:
        super().__init__(None, cache_scope="measure")  # type: ignore[arg-type]

    @staticmethod
    async def _cache_get(key: str | None) -> tuple[bool, dict | None]:
        return False, None

    @staticmethod
    async def _cache_set(key: str | None, data: dict | None) -> None:
        return None


def live_lookup(provider: str) -> Lookup:
    """``__wrapped__`` skips the automatic retries, so one lookup is one request and
    the spending cap counts every one."""
    enricher = _NothingStored()
    if provider == "pdl":
        return lambda email: Enricher._enrich_pdl.__wrapped__(enricher, email)
    return lambda email: Enricher._enrich_apollo.__wrapped__(enricher, email, strict=True)


def check_live(providers: list[str], cap: float | None) -> None:
    if "PYTEST_CURRENT_TEST" in os.environ:
        raise Refused("Live measurement does not run inside tests.")
    if not providers:
        raise Refused("--live needs --provider.")
    if cap is None or not math.isfinite(cap) or cap <= 0:
        raise Refused("--live needs --max-spend-usd with an amount above 0.")
    if settings.app_env not in _KNOWN_NONPROD_ENVS:
        raise Refused("Live measurement does not run in a production environment.")
    if settings.mock_external_apis:
        raise Refused("MOCK_EXTERNAL_APIS is on, so a live run would measure invented data.")
    configured = {
        "pdl": bool(settings.people_data_labs_api_key),
        "apollo": bool(settings.apollo_api_key and settings.apollo_enabled),
    }
    for provider in providers:
        if price_for(provider) <= 0:
            raise Refused(
                f"No price is recorded for {provider} in api_pricing.py, so spending "
                "cannot be capped. Enter the real price first."
            )
        if not configured[provider]:
            raise Refused(f"{provider} is not configured.")


def confirm(providers: list[str], people: int, cap: float, ask: Callable[[str], str]) -> None:
    phrase = f"spend {cap:g}"
    print(
        f"This sends up to {people} real addresses to {', '.join(providers)} and may cost "
        f"up to ${cap:g}. It writes to no database or cache.",
        file=sys.stderr,
    )
    try:
        typed = ask(f'Type "{phrase}" to continue: ')
    except EOFError:
        typed = ""
    if typed.strip() != phrase:
        raise Refused("Not confirmed. Nothing was sent.")


async def run_live(
    emails: list[str], lookups: dict[str, Lookup], cap: float
) -> tuple[dict[str, ProviderAnswers], float, bool]:
    """Answers, the most this can have cost, and whether the cap ended it early.

    Every request counts at full price, answered or not. All providers are asked
    about one person before the next, so a stopped run still compares them fairly.
    """
    answers = {p: ProviderAnswers(fields=LIVE_FIELDS) for p in lookups}
    cost = sum(price_for(p) for p in lookups)
    spent = 0.0
    for email in emails:
        if round(spent + cost, 6) > cap:
            return answers, spent, True
        spent = round(spent + cost, 6)
        for provider, lookup in lookups.items():
            try:
                answers[provider].rows[email] = await lookup(email) or {}
            except (ProviderUnavailable, httpx.HTTPError):
                # The error text can hold the address, so only a count is kept.
                answers[provider].unavailable += 1
    return answers, spent, False


# ─────────────────────────── report ───────────────────────────


def as_json(result: Any, min_sample: int) -> Any:
    if isinstance(result, Rate):
        return result.report(min_sample)
    if isinstance(result, dict):
        return {key: as_json(value, min_sample) for key, value in result.items()}
    return result


def as_text(report: dict[str, Any]) -> str:
    def shown(rate: dict[str, Any]) -> str:
        if rate["rate"] is None:
            return rate["note"]
        return f"{rate['rate']:.1%} [{rate['low']:.1%}, {rate['high']:.1%}] (n={rate['n']})"

    lines = [f"Data: {report['data']}", "", METRICS]
    if "spent_at_most_usd" in report:
        lines += ["", f"Spent at most ${report['spent_at_most_usd']:.2f}."]
        if report["stopped_at_cap"]:
            lines.append("Stopped at the spending cap: not everyone was asked.")
    for provider, found in report["providers"].items():
        lines += ["", f"{provider}: answered or missed {found['asked']}, failed {found['unavailable']}"]
        lines.append(f"  wrong person: {shown(found['wrong_person'])}")
        for name, rates in found["fields"].items():
            lines.append(f"  {name}")
            lines += [f"    {metric}: {shown(rate)}" for metric, rate in rates.items()]
    if report["conflicts"]:
        lines += ["", "conflict between providers"]
        lines += [f"  {name}: {shown(rate)}" for name, rate in report["conflicts"].items()]
    return "\n".join(lines)


def _sample(value: str) -> int:
    if not value.isdigit() or int(value) < MIN_SAMPLE:
        raise argparse.ArgumentTypeError(f"must be {MIN_SAMPLE} or more")
    return int(value)


def main(argv: list[str] | None = None, ask: Callable[[str], str] = input) -> int:
    parser = argparse.ArgumentParser(
        description="Measure enrichment against people whose details you already know."
    )
    parser.add_argument("truth", type=Path, help="CSV: email, full_name, then known fields")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--results", type=Path, help="score a CSV of answers you already have")
    mode.add_argument("--mock", action="store_true", help="invented answers, to try the report")
    mode.add_argument("--live", action="store_true", help="ask providers; costs money")
    parser.add_argument("--provider", action="append", choices=("pdl", "apollo"), default=[])
    parser.add_argument("--max-spend-usd", type=float)
    parser.add_argument("--min-sample", type=_sample, default=MIN_SAMPLE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    details: dict[str, Any] = {}
    try:
        truth = read_truth(args.truth)
        if args.live:
            providers = list(dict.fromkeys(args.provider))
            check_live(providers, args.max_spend_usd)
            confirm(providers, len(truth), args.max_spend_usd, ask)
            # Keep stdout for the report, and httpx quiet: it logs PDL's URL, which
            # contains the address.
            structlog.configure(logger_factory=structlog.PrintLoggerFactory(sys.stderr))
            logging.getLogger("httpx").setLevel(logging.WARNING)
            lookups = {p: live_lookup(p) for p in providers}
            answers, spent, stopped = asyncio.run(
                run_live(list(truth), lookups, args.max_spend_usd)
            )
            data = "live provider answers"
            details = {"spent_at_most_usd": spent, "stopped_at_cap": stopped}
        elif args.mock:
            answers, data = mock_answers(truth), "SYNTHETIC. These numbers mean nothing."
        else:
            answers, data = read_results(args.results, truth), "answers from a file"
    except Refused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"Could not read the file ({type(exc).__name__}).", file=sys.stderr)
        return 2

    report = {
        "data": data,
        "min_sample": args.min_sample,
        **details,
        **as_json(score(truth, answers), args.min_sample),
    }
    print(json.dumps({"metrics": METRICS, **report}, indent=2) if args.json else as_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
