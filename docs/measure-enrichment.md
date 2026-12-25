# Measuring enrichment

`scripts/measure_enrichment.py` compares provider answers with details you already know. It prints totals only, never an address or a name. No accuracy figure exists until someone runs it on real people. Quote a figure only with its sample size and interval.

## 1. Prepare the known answers

- Use at least 30 people who agreed to this. Fewer gives no rate at all. 100 or more gives a useful interval.
- Save a CSV **outside this repository**, which is public. The script refuses a file tracked by git.
- Columns: `email` (required), `full_name`, then any of `job_title`, `company_name`, `company_size`, `industry`, `seniority_level`, `linkedin_url`, `linkedin_headline`, `twitter_handle`, `facebook_url`, `github_url`, `personal_website`, `company_headcount`, `company_revenue_range`, `company_funding_total_usd`, `company_funding_stage`.
- Leave a cell empty when you do not know the answer. It then counts in no rate.
- Without `full_name`, the wrong-person rate cannot be measured.

## 2. Run it

Try the report first. The numbers are invented:

```bash
python scripts/measure_enrichment.py tests/fixtures/enrichment_truth.csv --mock
```

Score answers you already have. This is offline and free. Use the same columns plus `provider`, one row per provider and person. A person without a row counts as not found:

```bash
python scripts/measure_enrichment.py ~/truth.csv --results ~/answers.csv
```

Ask a provider. This costs money and sends real addresses to that provider:

```bash
python scripts/measure_enrichment.py ~/truth.csv --live --provider pdl --max-spend-usd 10
```

Add `--json` for machine-readable output, or `--min-sample 100` for a stricter minimum.

## 3. What a live run does

- It asks you to type the amount before anything is sent.
- It stops before the request that would pass the cap. Every request counts at the full price in `apps/api/services/api_pricing.py`, even a failed one. Check that price against your plan first.
- It refuses when the price is missing or 0. Apollo is recorded as 0 today, so enter its real price before measuring it.
- It writes to no database, cost ledger or Redis, so running it twice pays twice. It refuses to run with a production `APP_ENV`, in mock mode, or inside tests.
- Failed lookups are counted separately and are in no rate.
- It cannot measure the headline, company facts or phone. Use `--results` for the first two.

## 4. Read the result

| Metric | Meaning |
|---|---|
| Coverage | Of the people asked whose answer you know, how many got a value |
| Precision | Of those values, how many match yours |
| Wrong person | Of the people with both names, how many came back with a contradicting name |
| Conflict | Of the people with answers from two or more providers, how many disagree |

- `[low, high]` is the 95% interval. If two providers' intervals overlap a lot, this sample does not separate them.
- Wrong person is separate because it is the worst error, and coverage counts such an answer as found.
- Nicknames ("Bob" for "Robert") count as a wrong person, so read that rate as an upper limit and check the cases by hand.
- Text must match after ignoring case and spacing. "VP Sales" and "Vice President of Sales" count as different, and so do the providers' different words for seniority. Precision for those fields is a lower limit.
- Someone who changed jobs after you wrote the list counts against the provider. Date your list.

## 5. Afterwards

Delete the CSV files, or keep them only where personal data may be kept.
