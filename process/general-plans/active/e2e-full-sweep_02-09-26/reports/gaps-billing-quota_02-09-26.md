# Untested edge cases — billing, quota, and credit ledger

Date: 02-09-26
Mode: RESEARCH (read-only adversarial hunt). No file outside this report was modified; no tests
were run; no `.env*` file was read.

Surface swept: `apps/api/services/billing.py`, `apps/api/routers/billing.py` (Gumroad + legacy
Lemon Squeezy), `apps/api/routers/webhooks.py`, `apps/api/routers/costs.py`,
`apps/api/services/usage_limits.py`, `apps/api/services/usage_logger.py`,
`apps/api/services/api_pricing.py`, `apps/api/services/identity_coop.py`,
`apps/api/services/coop_expiry_sweep.py`, `apps/api/models/identity_coop.py`, the three quota
call sites (`routers/visitors.py`, `services/resolution_runner.py`, `tasks/resolution_tasks.py`),
`routers/sites.py` delete cascade, `apps/web/src/lib/plans.ts`.

Tests read before calling anything a gap: `tests/integration/test_gumroad_webhook.py`,
`test_billing_gumroad_routes.py`, `test_usage_limits.py`, `test_resolution_budget.py`,
`test_referrals.py`, `test_identity_coop_contribution.py`, `test_identity_coop_ledger.py`,
`test_costs.py`; `tests/unit/test_identity_coop.py`, `test_identity_coop_hook.py`,
`test_coop_expiry_guard.py`, `test_site_limit.py`, `test_team_seats.py`;
`tests/e2e_disposable/test_expiry_index_guard.py`.

---

## Part 1 — Regression cover for the four already-shipped defects

| Known defect | Regression test exists? | Notes |
|---|---|---|
| Site delete resurrected credit | **YES** | `tests/integration/test_identity_coop_contribution.py:750 test_site_delete_removes_coop` asserts BOTH spendable tables reach 0, and `:770 test_site_delete_retains_consent` pins the deliberate non-deletion of the consent trail. Both keyed to `routers/sites.py:355-356`. A reintroduction (dropping either table from the cascade tuple) goes red. |
| Erasure enqueue→sweep window minting permanent credit | **YES** | `test_identity_coop_contribution.py:825 test_erasure_window_race_blocked` plus the discriminating control at `:852`, `:893 test_enqueue_writes_tombstone`, `:917 test_sweep_tombstone_idempotent`, and `:944 test_tombstone_db_failure_preserves_erasure_request`. The savepoint at `services/graph_erasure.py:227` is directly covered. |
| `_EXPIRE_INSERT_SQL` arbiter index missing → silent no-op sweep | **YES, but in the lane least likely to run** | Covered at three tiers: the index is mirrored into the `create_all` schema (`models/identity_coop.py:140-145`) and proven present by `test_identity_coop_ledger.py:652 test_coop_duplicate_expire_rejected_by_db`; the systemic-abort counter by `tests/unit/test_coop_expiry_guard.py` (G3a–G3e); the guard itself by `tests/e2e_disposable/test_expiry_index_guard.py` (G1 raises + writes nothing, G2 healthy idempotent, G4 systemic abort with the guard neutralised, G5a wrapper swallow, G5b negative result not cached). **Residual:** every test that exercises the *absent-index* case lives in `tests/e2e_disposable/`, which needs a disposable container and does not run in the ordinary unit or integration lane. The production half is also still open — migration `b7e4d21a9c58` has never been applied to prod, so the guard would fail-closed there today (correct behaviour, but it means the sweep is inert in prod, not merely unproven). |
| Bulk write that was a silent no-op (swallowed `InvalidRequestError`) | **NO equivalent cover on this surface** | The same class is live and uncovered here — see finding **B7** (`increment_usage` / `reset_monthly_usage` never assert `rowcount`) and **B12** (`increment_osint_paid_usage` swallows every exception). |

---

## Part 2 — Findings, most severe first

### B1 — Gumroad webhook applies plan changes from ANY product in the seller's account

**Location:** `apps/api/routers/billing.py:544-686` (whole handler); tier mapping
`:486-500`; revoke branch `:591-628`.

**What is missing:** the handler reads `token`, `seller_id`, `email`/`user_email`,
`subscription_id`, `refunded`, `disputed`, `cancelled`, `ended_*`, `price`, `recurrence` and the
`variants[...]` tier — and **never reads `product_id`, `product_permalink`, or
`short_product_id`.** `settings.gumroad_product_permalink` exists (`config.py:1203`) but is
referenced only once, at `billing.py:143`, to build a *fallback checkout URL*. A Gumroad Settings
Ping fires for every product on the seller account, on one URL.

**Why it is currently untested:** every case in `tests/integration/test_gumroad_webhook.py`
(`test_sale_provisions_new_user_and_is_idempotent`, `test_sale_upgrades_existing_user`,
`test_tier_mapping_falls_back_to_price`, `test_refund_revokes_plan`, `test_unmapped_tier_is_noop`,
`test_cancellation_keeps_plan_until_period_end`, `test_subscription_ended_revokes`,
`test_dispute_won_does_not_revoke`, `test_test_ping_does_not_mutate`) posts a form that contains
no product field at all. No test asserts that a ping for a non-Beam product is ignored. The
seller-id check at `:573-577` proves the ping came from the right *seller*, never the right
*product*.

**Concrete failing scenario (downgrade direction):** Beam's Gumroad account also sells any second
product — a template, an ebook, a one-off consulting slot. `pro@customer.com` is a paying Beam Pro
subscriber (`plan="pro"`, `current_period_end` 20 days out). They bought a $9 template with the
same email and ask for a refund. Gumroad POSTs to the ping URL with
`email=pro@customer.com, refunded=true, product_id=<template>`. Line 591 sets `refunded=True`,
599 sets `hard_revoke=True`, `_gumroad_find_user` matches by email at `:536-540`, and `:621-626`
executes `UPDATE users SET plan='free', subscription_status='refunded'`. **A paying Pro customer
is downgraded to the 10/month free tier by a $9 refund on an unrelated product.** They will not
recover until the next recurring-charge ping, up to a month later.

**Concrete failing scenario (free-upgrade direction):** the same account sells a $49 one-time
product. A buyer purchases it: `price=4900`, no `variants[...]` key, `recurrence` absent.
`_gumroad_extract_tier` returns `""`; `_gumroad_tier_to_plan("", 4900)` falls to the price table at
`:496` and returns `"max"`; `_gumroad_period_end(start, "")` resolves `_GUMROAD_PERIOD_DAYS.get("", 31)`
→ 31 days. If the buyer has no account, `:662-670` **creates a user row with `plan="max"`** which
Clerk will later link on first sign-in. Net: 31 days of the unlimited $49/mo tier granted for a
one-time purchase of something else.

**Severity: HIGH.** Blast radius is every paying subscriber whose email also appears on any other
transaction in the seller account, in both directions (revenue lost on wrongful downgrade, product
given away on wrongful grant). Silent — both paths log `info` and return `{"received": True}`.

**Exact test that would catch it:**
`tests/integration/test_gumroad_webhook.py`, integration lane.
```
async def test_refund_for_a_different_product_does_not_revoke(...):
    # user: plan="pro", current_period_end=+20d
    POST /api/v1/billing/gumroad/webhook?token=sekret
      data={"email": email, "refunded": "true",
            "product_id": "not_the_beam_product",
            "product_permalink": "some-other-thing"}
    assert user.plan == "pro"             # currently FAILS: becomes "free"
    assert user.subscription_status == "active"

async def test_sale_of_a_different_49_dollar_product_grants_nothing(...):
    POST ... data={"email": new_email, "price": "4900",
                   "product_permalink": "some-other-thing"}
    assert user_row_for(new_email) is None   # currently FAILS: created with plan="max"
```
Both require the handler to gain a product allow-list check (against
`gumroad_product_permalink` / a configured product id set) before any state mutation.

---

### B2 — Leadpipe push webhook creates identities that bypass the monthly plan quota entirely

**Location:** `apps/api/services/leadpipe_webhook.py:288` →
`IdentityResolver._save_identified(visitor, person, "leadpipe")`, reached from
`apps/api/routers/webhooks.py:114-160`.

**What is missing:** `check_usage_allowed` / `increment_usage` appear at exactly three call sites
in the whole codebase — `routers/visitors.py:965/975`, `services/resolution_runner.py:161/178`,
`tasks/resolution_tasks.py:120/135` — all on the *pull* resolver path. The Leadpipe **push**
webhook calls the shared write path `_save_identified` directly and touches neither. The
docstring at `leadpipe_webhook.py:286-288` reasons carefully about quality gates and status
mapping living "in there, not here" — the *billing* gate does not live in there either, and
nothing notices.

**Why it is currently untested:** `grep -n "increment_usage|monthly_identified_count|check_usage"`
over `tests/integration/test_leadpipe_webhook_persistence.py` and
`tests/unit/test_leadpipe_webhook.py` returns nothing. Those tests assert identity attachment
tiers (marker / email / IP-window), the weak-match confidence ceiling, and the redelivery
collapse — never the counter.

**Concrete failing scenario:** a free-plan customer (`plan="free"`, limit 10,
`monthly_identified_count=10`, so the resolver sweep correctly reports
`skipped_plan_limit`). `leadpipe_webhook_secret` is configured, and the Leadpipe pixel is live
(`leadpipe_enabled` defaults **True** at `config.py:984`; the webhook path is gated only by the
secret, not by `leadpipe_pull_enabled`). Leadpipe pushes 40 identifications that month in First
Match mode. Each one reaches `ingest_identification` → `_attach_visitor` returns a Tier-1 marker
match → `_save_identified` writes an `IdentifiedVisitor` row. Result: **50 identified visitors
delivered on a 10/month plan, `monthly_identified_count` still reads 10**, `/billing/status`
reports `10 / 10` while the Visitors dashboard shows 50 identified people. The plan gate is
structurally unenforceable on this path.

**Severity: HIGH.** Full paid-tier value delivered on the free tier, plus vendor spend on the
operator's Leadpipe org, with the customer-facing usage meter reporting a number that is simply
wrong. Currently mitigated only by the operator's Leadpipe key being expired
(`LEADPIPE_ENABLED=false` per the environment note) — that is a configuration accident, not a
guard.

**Exact test that would catch it:**
`tests/integration/test_leadpipe_webhook_persistence.py`, integration lane.
```
async def test_webhook_identification_consumes_monthly_quota(...):
    # user plan="free", monthly_identified_count=0, site + visitor seeded with a marker
    POST /api/v1/webhooks/identity/leadpipe?token=sekret  json={<tier-1 marker record>}
    assert (await db.get(User, uid)).monthly_identified_count == 1   # currently 0

async def test_webhook_refuses_when_monthly_limit_reached(...):
    # monthly_identified_count = 10 on the free plan
    resp = POST ... ; assert resp.json()["limit_reached"] == 1
    assert IdentifiedVisitor count for the site == 0   # currently 1 row is written
```

---

### B3 — Lazy monthly reset is a cross-request lost update that wipes real usage

**Location:** `apps/api/services/billing.py:139-149`, with `reset_monthly_usage` at `:174-183`.

```python
elif (now.year, now.month) != (anchor.year, anchor.month):
    await reset_monthly_usage(db, user_id)      # blind UPDATE count=0, anchor=now, COMMITs
    user.monthly_identified_count = 0           # ORM object left DIRTY in the caller's session
```

Two separate defects share these eleven lines:

**(a) The reset UPDATE is unconditional.** `reset_monthly_usage` writes
`monthly_identified_count=0, billing_cycle_reset_at=now` with no guard on the anchor's month, so a
second caller that read the stale anchor before the first caller committed will reset again —
discarding every increment written in between.

**(b) Line 149 mutates the ORM object and leaves it dirty.** The session is created with
`expire_on_commit=False` (`apps/api/models/database.py:78`), so this pending
`monthly_identified_count = 0` survives until the caller's next autoflush — which happens inside
`IdentityResolver.resolve()`, many statements later — and is then written as an absolute
`SET monthly_identified_count = 0`, clobbering whatever the DB holds at that moment.

**Why it is currently untested:** `tests/integration/test_billing_gumroad_routes.py:103
test_status_applies_lazy_monthly_reset` exercises the reset **once, single-threaded, through
`GET /billing/status`** — which immediately calls `await db.refresh(user)` at
`routers/billing.py:318`, masking (b) entirely at that one call site. No test calls
`check_usage_allowed` twice concurrently, and no test calls it on the reset path followed by other
session work. `tests/integration/test_referrals.py:238` calls it twice but with a fresh anchor, so
the reset branch never fires.

**Concrete failing scenario (trace, defect b):** 1st of the month, 00:04 UTC.
`POST /visitors/site_a/v-1/resolve` arrives. `routers/visitors.py:965` calls
`check_usage_allowed(db, site.user_id)`; anchor is last month, so `reset_monthly_usage` sets DB
`count=0` and line 149 marks the in-session `User` dirty with `0`. `IdentityResolver.resolve()`
then runs its ~8 provider round-trips over ~6 seconds. Meanwhile the APScheduler sweep
(`resolution_runner.py`, its own session) resolves 3 visitors on `site_b` for the same user,
driving the DB counter to 3. Back in the request, the first autoflush inside `resolve()` emits
`UPDATE users SET monthly_identified_count=0 WHERE id=...` — **the sweep's 3 increments are
gone.** `increment_usage` then bumps it to 1. Net: the user consumed 4 identifications and is
billed for 1, every month, on the first day of the month.

**Concrete failing scenario (trace, defect a):** same instant, no ORM involvement needed. The
dashboard polls `GET /billing/status` (which calls `check_usage_allowed`) while the sweep is at
`resolution_runner.py:161`. Both read `anchor = last month`. Sweep resets → 0, resolves → 1.
Status handler, still holding the stale anchor, resets → **0**. The sweep's identification is
free.

**Severity: HIGH.** Recurs deterministically on the 1st of every month, on the exact surface that
decides how much of a paid plan a customer has consumed. Under-billing is silent and permanent
(the counter never reconciles against `identified_visitors`).

**Exact test that would catch it:**
`tests/integration/test_usage_limits.py` (new class), integration lane, real Postgres, two
sessions.
```
async def test_reset_does_not_clobber_a_concurrent_increment(test_engine):
    # user: plan="free", monthly_identified_count=7, billing_cycle_reset_at = last month
    s1, s2 = two independent sessions from test_engine
    await check_usage_allowed(s1, uid)          # s1 takes the reset branch, leaves user dirty
    await increment_usage(s2, uid)              # s2 -> DB count = 1
    await s1.execute(select(Visitor).limit(1))  # forces s1's autoflush
    await s1.commit()
    assert (fresh read) monthly_identified_count == 1   # currently 0

async def test_two_concurrent_resets_do_not_double_reset(test_engine):
    s1, s2 both read the stale anchor, then:
    await reset_monthly_usage(s1, uid); await increment_usage(s1, uid)
    await reset_monthly_usage(s2, uid)
    assert monthly_identified_count == 1        # currently 0
```
The fix shape both tests pin: make the reset a conditional UPDATE
(`WHERE date_trunc('month', billing_cycle_reset_at) < date_trunc('month', now())`) and delete the
line-149 ORM mutation in favour of re-reading the row.

---

### B4 — `check_usage_allowed` → `increment_usage` is a plain TOCTOU with no atomic guard

**Location:** `apps/api/services/billing.py:151` (`allowed = user.monthly_identified_count < limit`)
and `:165-170` (unconditional `SET count = count + 1`). Call sites:
`routers/visitors.py:965`/`:975`, `resolution_runner.py:161`/`:178`,
`tasks/resolution_tasks.py:120`/`:135`.

**What is missing:** there is no row lock (`FOR UPDATE`), no conditional increment
(`... + 1 WHERE monthly_identified_count < :limit`), and no post-increment re-check. Between the
read and the write sits `IdentityResolver.resolve()` — a multi-second provider waterfall — so the
window is wide, not theoretical.

**Why it is currently untested:** no test in either lane runs two quota checks concurrently.
`test_referrals.py:238` and `test_resolution_budget.py:150` are strictly sequential;
`test_ai_resolution_priority.py:143/277` monkeypatches `check_usage_allowed` to a constant `True`
and `increment_usage` to an `AsyncMock`, so it asserts nothing about either.

**Concrete failing scenario:** free plan, limit 10, `monthly_identified_count = 9`. The site owner
clicks Identify on four visitor rows in the dashboard within the same second. All four requests
reach `visitors.py:965`, all four read 9 < 10 → allowed, all four run `resolve()`, all four reach
`:975`. Final DB value: **13 identified visitors on a 10/month plan** — 3 free identifications,
each having burned a paid provider lookup (`rb2b` at $0.09, `pdl` at $0.01 per
`services/api_pricing.py:15-17`). The same interleaving occurs between the APScheduler sweep and
any manual Identify: `run_resolution_sweep`'s advisory lock (`resolution_runner.py:240`) is
sweep-vs-sweep only and does not exclude API traffic.

**Severity: MEDIUM.** Overshoot is bounded by concurrency (small per event) but unbounded in
aggregate over time, and it is exactly the "both pass the gate before either increments" case.

**Exact test that would catch it:**
`tests/integration/test_usage_limits.py`, integration lane, real Postgres.
```
async def test_concurrent_checks_cannot_exceed_the_plan_limit(test_engine):
    # plan="free", monthly_identified_count = 9, fresh anchor
    async def one(session):
        if await check_usage_allowed(session, uid):
            await increment_usage(session, uid)
    await asyncio.gather(*(one(s) for s in four_independent_sessions))
    assert monthly_identified_count == 10        # currently 13
```

---

### B5 — `DELETE /{site_id}/{visitor_id}/data` resets the daily budget and the 30-day no-retry rule

**Location:** `apps/api/routers/visitors.py:409-470`; the deletion tuple begins at `:453` with
`"resolution_logs"`, `"identified_visitors"`. Budget readers:
`services/usage_limits.py:69-89` (`get_resolution_attempts_today` → `COUNT(DISTINCT
ResolutionLog.visitor_id) WHERE created_at >= today`) and `:92-101` (`get_identify_usage` →
`COUNT(IdentifiedVisitor) WHERE resolved_at >= today`).

**What is missing:** both daily meters are derived by counting **live rows**, and this endpoint
deletes those rows. `api_usage_logs` — the money ledger — is deliberately *not* in the tuple, so
the spend is recorded while the two counters that bound it are erased. The 30-day cooldown
(`routers/visitors_helpers.py:276-281`, `recently_attempted`) reads the latest `ResolutionLog` for
the visitor and is cleared by the same delete.

**Why it is currently untested:** `tests/integration/test_resolution_budget.py` seeds
`ResolutionLog` / `IdentifiedVisitor` rows and asserts the meters, but never deletes anything.
The two existing tests that call this endpoint —
`tests/integration/test_job_change_detection.py:465` and
`tests/integration/test_graph_erasure_flow.py:311` — assert erasure completeness and the
enqueue ordering, never a budget or cooldown consequence.

**Concrete failing scenario:** `site_x` on the Max plan (`PLAN_LIMITS["max"] = None`, so
`check_usage_allowed` returns `True` at `billing.py:133` before any counting happens — the monthly
gate is *absent*, not just permissive). Daily budget is the default 50
(`get_site_daily_budget`). The owner burns all 50 attempts by 10:00 UTC; the sweep and the
Identify button both start reporting `daily_budget_exhausted`. The owner then deletes 50 visitors
through the dashboard's per-visitor delete. `get_resolution_attempts_today` now returns 0 →
`check_resolution_attempt_budget` returns True → 50 more paid lookups the same day. Repeat.
`api_usage_logs` faithfully records every call, so the operator can reconstruct the spend
afterwards — but nothing stops it. Worse, because the deleted visitors' `resolution_logs` are gone,
the *same people* (returning with the same client-side `visitor_id`) are re-resolved immediately
rather than after 30 days, so the repeated spend lands on identities already proven unresolvable —
directly defeating the stated guardrail "never retry failed identity resolution within 30 days".

**Severity: HIGH** for a Max-plan or BYOK site (no monthly ceiling above the daily one), MEDIUM
for free/pro (the monthly counter is not decremented by the delete, so successful identifications
stay bounded — but *failed* lookups never touch `increment_usage` at all, and those are exactly
the ones the 30-day cooldown exists to stop repeating).

**Exact test that would catch it:**
`tests/integration/test_resolution_budget.py`, integration lane.
```
async def test_deleting_a_visitor_does_not_refund_todays_attempt_budget(test_client, test_db):
    site.daily_resolution_budget = 2
    seed ResolutionLog rows for v-1 and v-2 today
    assert await check_resolution_attempt_budget(db, sid) is False
    await test_client.delete(f"/api/v1/visitors/{sid}/v-1/data")
    assert await check_resolution_attempt_budget(db, sid) is False   # currently True

async def test_delete_does_not_clear_the_30_day_cooldown(...):
    seed a failed ResolutionLog for v-1 dated today
    delete v-1's data; re-create the Visitor row (same visitor_id, as the pixel would)
    assert await _skip_reason(db, site, visitor) == "recently_attempted"  # currently "awaiting_next_run"
```
The fix shape: derive the daily meters from `api_usage_logs` (which survives the erasure and holds
no PII beyond `visitor_id`), or write an attempt tombstone that the erasure keeps.

---

### B6 — `resolution_tasks.py` passes a `str` user id, silently defeating the ORM's in-session sync

**Location:** `apps/api/tasks/resolution_tasks.py:120` (`check_usage_allowed(db, str(site_user_id))`)
and `:135` (`increment_usage(db, str(site_user_id))`), inside the `for visitor in visitors:` loop
over a `LIMIT 50` batch on a single `AsyncSession`.

**Mechanism (verified against the installed SQLAlchemy 2.0.35 source):**
`increment_usage` issues an ORM-enabled `update(User)`, whose default
`synchronize_session="auto"` resolves to `"evaluate"`
(`sqlalchemy/orm/bulk_persistence.py:757-758`). The evaluator compares the criteria in Python:
`visit_bindparam` returns the raw bind value with **no type coercion**
(`sqlalchemy/orm/evaluator.py:361-366`) and `visit_eq_binary_op` is a plain `operator.eq`
(`evaluator.py:294`). The session holds `User.id` as a `uuid.UUID`; the bind is a `str`;
`uuid.UUID(...) == "..."` is `False`, so `_do_post_synchronize_evaluate`
(`bulk_persistence.py:1740-1753`) matches nothing and the in-session object is never updated. The
session is built with `expire_on_commit=False` (`models/database.py:78`), so the commit does not
expire it either, and the next `select(User)` returns the identity-mapped instance without
refreshing already-loaded attributes.

The sibling path `services/resolution_runner.py:161/178` passes `site.user_id`, which is a real
`uuid.UUID` (`models/site.py:16`) — so the evaluator matches and the loop is correct **there**.
That asymmetry is precisely why the bug is invisible: the primary path is right, the secondary one
is wrong, and they share the same helper.

**Why it is currently untested:** the only test that would catch the mechanism,
`tests/integration/test_referrals.py:238 test_check_usage_allowed_honors_bonus`, does the
check → UPDATE → check dance but passes `referral_pair["referrer_id"]`, which is
`referrer.id` — a `uuid.UUID` (`test_referrals.py:58`). It therefore proves the *working* half and
gives false assurance about the broken half. `tests/unit/test_agent_company_resolution.py:444`
calls `resolution_tasks._process_site` but asserts only agent-row exclusion, with a stubbed db.

**Concrete failing scenario:** free plan, `monthly_identified_count = 0`, limit 10.
`_process_site(db, site_id)` selects 50 anonymous visitors. Iteration 1: check reads 0 → allowed;
resolve succeeds; `increment_usage` writes DB `count=1` but leaves the in-session `User` at 0.
Iteration 2: `select(User)` returns the same stale object → 0 < 10 → allowed. …Iteration 50: still
0 < 10 → allowed. **50 identifications on a 10/month plan in a single task invocation**, with the
DB counter correctly showing 50 the whole time and no code ever reading it.

**Severity: MEDIUM (HIGH if revived).** Currently dormant: `services/celery_app.py:32-54` documents
that no Celery beat process exists anywhere, so `process-pending-visitors-hourly` never fires —
but the same file records the beat-vs-APScheduler decision as still owed, and the task remains
directly invocable via `send_task`. This is a landmine, not a live leak, and the underlying
hazard (the quota helpers silently accepting a `str`) is live for any future caller.

**Exact test that would catch it:**
`tests/integration/test_usage_limits.py`, integration lane.
```
async def test_increment_usage_syncs_the_in_session_user_for_a_str_id(test_db):
    user = seed(plan="free", monthly_identified_count=0)
    assert await check_usage_allowed(test_db, str(user.id)) is True   # loads into identity map
    await increment_usage(test_db, str(user.id))
    reread = (await test_db.execute(select(User).where(User.id == user.id))).scalar_one()
    assert reread.monthly_identified_count == 1        # currently 0 (stale identity-map object)
```
Cheapest fix the test pins: coerce at the top of both helpers
(`user_id = uuid.UUID(str(user_id))`), or add `.execution_options(synchronize_session="fetch")`.

---

### B7 — `increment_usage` / `reset_monthly_usage` never assert `rowcount`

**Location:** `apps/api/services/billing.py:165-171` and `:177-183`.

Both issue an `UPDATE ... WHERE User.id == user_id`, discard the `CursorResult`, and log at
`debug` / `info` unconditionally. A zero-row update — user deleted mid-sweep, a mis-typed id from
a future caller, a wrong-tenant id — is indistinguishable from success. This is the same class as
the `icp_fit` silent no-op: a billing write whose effect is never asserted.

**Why it is currently untested:** `increment_usage` has **no direct test anywhere**. Every
reference in `tests/` is either a monkeypatched `AsyncMock`
(`test_ai_resolution_priority.py:279`) or an indirect assertion on the counter after a route call.
No test exercises it against a non-existent user id.

**Concrete failing scenario:** a user deletes their account (or an admin removes the row) while the
resolution sweep is mid-batch on one of their sites. `check_usage_allowed` returns `False` at
`:126-128` for a missing user, so the sweep stops — good. But the *reverse* order also occurs:
`check_usage_allowed` passes, `resolve()` runs for 6 seconds, the user row is deleted, then
`increment_usage` updates 0 rows and logs `billing_usage_incremented`. The identification is
delivered, the cost row lands in `api_usage_logs`, and nothing anywhere records that the quota
write was lost.

**Severity: MEDIUM-LOW.** Small blast radius today, but it is the only thing standing between a
future id-shape mistake (see B6) and a completely silent quota failure.

**Exact test that would catch it:** `tests/integration/test_usage_limits.py`, integration lane.
```
async def test_increment_usage_on_a_missing_user_is_reported_not_swallowed(test_db):
    with pytest.raises(ValueError):          # or: assert returns False
        await increment_usage(test_db, uuid.uuid4())
```
Requires `increment_usage` to check `result.rowcount` and surface a miss.

---

### B8 — Unknown/absent Gumroad `recurrence` silently grants a 31-day period

**Location:** `apps/api/routers/billing.py:478-484` (`_GUMROAD_PERIOD_DAYS`) and `:512-514`
(`_gumroad_period_end`, `.get(..., 31)`).

**Why it is currently untested:** `test_gumroad_webhook.py` never posts a `recurrence` field at
all in any case, so every existing test exercises the 31-day default and none of them notices.
There is no case for `recurrence=yearly`, no case for a misspelled value, and no assertion on
`current_period_end` distance in the activation tests.

**Concrete failing scenario:** a customer buys **Pro yearly** ($180). Gumroad's ping carries
`recurrence=yearly` today, so `_gumroad_period_end` returns `sale_timestamp + 366d` — correct. If
Gumroad renames the value (`"annually"`), omits it on a particular ping shape, or the tier is
configured with a recurrence not in the five-key table, the `.get(..., 31)` fallback silently
returns `sale_timestamp + 31d`. `get_effective_plan` (`services/billing.py:114`) then lapses the
plan to free 32 days later, and the next recurring-charge ping for a yearly plan is **eleven
months away**. The customer paid $180 and loses their tier after a month, with the only trace a
correct-looking `current_period_end`.

**Severity: MEDIUM.** Low likelihood, total loss of paid entitlement per affected customer, and
completely silent (no warning is logged for the fallback, unlike the sibling
`gumroad_checkout_tier_url_missing` at `:148`).

**Exact test that would catch it:** `tests/integration/test_gumroad_webhook.py`, integration lane.
```
@pytest.mark.parametrize("recurrence,days", [("yearly", 366), ("monthly", 31)])
async def test_period_end_matches_the_recurrence(...):
    POST ... data={..., "recurrence": recurrence, "sale_timestamp": "2026-01-01T00:00:00Z"}
    assert (user.current_period_end - date(2026,1,1)).days == days

async def test_unknown_recurrence_is_not_silently_31_days(...):
    POST ... data={..., "recurrence": "annually"}
    # must log a warning and/or refuse, not quietly grant 31 days
```

---

### B9 — Gumroad soft-cancel writes `cancelled_at` verbatim into `current_period_end` (UNVERIFIED semantics)

**Location:** `apps/api/routers/billing.py:638-643`.

```python
values = {"subscription_status": "cancelled"}
period_end = _parse_dt(form.get("cancelled_at"))
if period_end is not None:
    values["current_period_end"] = period_end
```

The code's stated intent (`:600-602`) is "the buyer cancelled but keeps access until the paid
period ends". That is only true if Gumroad's `cancelled_at` is the *end of the paid period*. If it
is the moment the cancellation was **requested** — which is the more common reading of the field
name — this **shortens** an already-paid period to now, and `get_effective_plan` drops the user to
free after the 1-day `ENTITLEMENT_GRACE`.

**Why it is currently untested:**
`test_gumroad_webhook.py:169 test_cancellation_keeps_plan_until_period_end` posts
`cancelled_at: "2099-06-01T00:00:00Z"` — a date 73 years in the future. It asserts
`current_period_end.year == 2099`, which proves the field is parsed and stored and proves nothing
about the real payload's semantics. If Gumroad sends "now", this test still passes and production
still overwrites a valid future `current_period_end` with a past one.

**Concrete failing scenario:** a Pro-yearly customer 8 months into their year
(`current_period_end` = +4 months) cancels auto-renew on day 240. Gumroad POSTs
`cancelled=true, cancelled_at=<now>`. Line 641 overwrites `current_period_end` with today.
Tomorrow, `get_effective_plan("pro", today)` → `now > today + 1d` → **"free"**. The customer loses
four months of a year they already paid for, and the only correct value (the original
`current_period_end`) has been destroyed, so there is nothing to restore from.

**Severity: MEDIUM, and UNVERIFIED** — I could not confirm Gumroad's `cancelled_at` semantics from
the repo, and this report does no network access. The gap is real regardless of which way the
semantics fall: nothing in the code or tests pins the assumption, and the write is destructive.

**Exact test that would catch it:** `tests/integration/test_gumroad_webhook.py`, integration lane.
```
async def test_cancellation_never_shortens_an_existing_paid_period(...):
    paid = User(plan="pro", current_period_end=now + 120d, ...)
    POST ... data={"subscription_id": ..., "user_email": ..., "cancelled": "true",
                   "cancelled_at": now.isoformat()}          # request-time semantics
    assert paid.current_period_end >= now + 119d   # currently becomes `now`
    assert get_effective_plan(paid.plan, paid.current_period_end) == "pro"
```
The fix shape it pins: `values["current_period_end"] = max(existing, parsed)` — never an
unconditional overwrite.

---

### B10 — No ordering or dedup guard on Gumroad pings: a replay re-activates a revoked plan

**Location:** `apps/api/routers/billing.py:544-686`. The docstring at `:473-474` claims "State is
set absolutely, so redelivery and recurring-charge Pings are idempotent."

**What is missing:** absolute-state writes are idempotent only for *the same* event. There is no
event id, no delivered-at comparison against the stored `current_period_end`, and no `stripe_event`-
style dedup table (one exists at `apps/api/models/stripe_event.py` and is unused here). A ping that
arrives **out of order** is applied as if it were current.

**Why it is currently untested:** `test_sale_provisions_new_user_and_is_idempotent` sends the
*same* sale ping twice in a row, which is the easy case. No test sends `subscription_ended` and
then an older `sale`.

**Concrete failing scenario:** Gumroad retries a delivery that timed out. Timeline: (1) recurring
`sale` ping for 2026-08-01 times out at Beam's edge and is queued for retry; (2) the buyer
disputes, `disputed=true` arrives and `:621-626` sets `plan="free"`; (3) Gumroad's retry of the
2026-08-01 sale lands. `hard_revoke` is False, `plan` maps to `"pro"`,
`period_end = 2026-08-01 + 31d = 2026-09-01`, and `:683-684` writes
`plan="pro", subscription_status="active", current_period_end=2026-09-01`. **A charged-back
subscriber is restored to the paid tier for a full month**, and `subscription_status` no longer
records the dispute.

**Severity: MEDIUM.** Requires provider retry ordering, which does happen; the outcome is
delivering a paid tier to someone who took their money back, with the audit trail overwritten.

**Exact test that would catch it:** `tests/integration/test_gumroad_webhook.py`, integration lane.
```
async def test_a_late_sale_ping_does_not_resurrect_a_disputed_subscription(...):
    POST dispute ping   -> plan == "free", status == "disputed"
    POST sale ping with sale_timestamp EARLIER than the dispute
    assert user.plan == "free"                     # currently "pro"
    assert user.subscription_status == "disputed"  # currently "active"
```

---

### B11 — `_gumroad_find_user`'s email fallback can raise `MultipleResultsFound` (500 → provisioning never completes)

**Location:** `apps/api/routers/billing.py:536-540`.

```python
result = await db.execute(select(User).where(func.lower(User.email) == email))
return result.scalar_one_or_none()
```

`User.email` is `unique=True` (`models/user.py:16`) but Postgres uniqueness is **case-sensitive**,
so `Alice@x.com` and `alice@x.com` can both exist. `func.lower(...)` matches both;
`scalar_one_or_none()` then raises `MultipleResultsFound`, producing a 500. Gumroad retries a
failing ping a bounded number of times and then gives up.

**Why it is currently untested:** every fixture in `test_gumroad_webhook.py` uses a single
already-lowercase email (`_email()`), so the branch never sees two rows. There is no test for
mixed-case account emails at all.

**Concrete failing scenario:** a user signs up via Clerk with `Founder@Startup.com` (Clerk
preserves the local-part case it was given). Later a Gumroad sale arrives for the same address;
`billing.py:582` lowercases it to `founder@startup.com`. If any second row exists whose lowered
email collides — e.g. a Gumroad-provisioned stub from an earlier purchase, which
`:662-670` inserts already-lowercased — the lookup raises and the webhook 500s. **A customer who
just paid never gets provisioned**, and after Gumroad exhausts its retries there is no automatic
recovery path.

**Severity: MEDIUM.** Requires a case-variant duplicate, which the Gumroad provisioning path can
itself create (it inserts lowercased rows alongside Clerk's case-preserved ones).

**Exact test that would catch it:** `tests/integration/test_gumroad_webhook.py`, integration lane.
```
async def test_sale_with_case_variant_duplicate_emails_does_not_500(...):
    db.add(User(email="Founder@Startup.com", plan="free"))
    db.add(User(email="founder@startup.com", plan="free"))
    resp = POST ... data={"email": "Founder@Startup.com", "price": "1900", ...}
    assert resp.status_code == 200      # currently 500 (MultipleResultsFound)
```
Fix shape: `.order_by(User.created_at).limit(1)` with a warning log, plus a citext/functional
unique index on `lower(email)`.

---

### B12 — `increment_osint_paid_usage` swallows every exception: the paid-credit cap can go unbounded

**Location:** `apps/api/services/usage_limits.py:224-232`, read side at `:215-221`.

The read side is carefully fail-**closed** (`except: return settings.osint_paid_daily_budget`,
documented at `:220`). The write side is fail-**open and silent**: `except Exception:
logger.debug(...)`. Redis is reachable for `GET` but the `INCR` fails — a `MOVED`/`READONLY`
during failover, a per-key OOM eviction policy rejecting writes, a socket timeout on the write
round-trip only — and the counter never advances while `osint_paid_budget_left` keeps returning
`True`.

**Why it is currently untested:** `grep` finds no test exercising `increment_osint_paid_usage`'s
failure branch, and `tests/integration/test_osint_scan_endpoint.py` covers the endpoint, not the
meter's error path. The asymmetry between the fail-closed read and the fail-open write is
undocumented and unasserted.

**Concrete failing scenario:** `osint_paid_daily_budget = 5`, provider is OSINT Industries at
**$1.00/credit** (`services/api_pricing.py:27` — by far the most expensive provider in the table).
Redis enters a degraded state where reads succeed from a replica and writes are rejected. Every
`osint_paid_budget_left()` reads `0 < 5` → True; every `increment_osint_paid_usage()` swallows the
`ReadOnlyError` at `debug` level. The auto-triggered paid fallback runs on every eligible visitor
for as long as the degradation lasts. At one lookup per eligible visitor, a site with a few
hundred eligible visitors burns **hundreds of dollars** against a cap of $5/day, and the only
trace is `debug`-level log lines that structlog will not emit at the default level.

**Severity: MEDIUM.** Low likelihood, but the highest per-unit cost on the surface and the cap it
guards is the operator's own money, not the customer's.

**Exact test that would catch it:** `tests/unit/test_osint_scanner.py` (or a new
`tests/unit/test_usage_limits_paid_meter.py`), unit lane, fake Redis.
```
async def test_paid_meter_fails_closed_when_incr_fails(monkeypatch):
    redis = FakeRedis(get_ok=True, incr_raises=redis.exceptions.ReadOnlyError)
    monkeypatch.setattr(usage_limits, "get_redis", lambda: redis)
    await increment_osint_paid_usage("site_x")
    assert await osint_paid_budget_left("site_x") is False   # currently True, forever
```

---

### B13 — `_gumroad_tier_to_plan`'s price table has no drift guard against the pricing surfaces

**Location:** `apps/api/routers/billing.py:496-499`
(`4900/46800 → max`, `1900/18000 → pro`) versus `apps/web/src/lib/plans.ts:18-52`
(`pro 19/15`, `max 49/39`), `apps/web/src/app/pricing/page.tsx`, and the hand-maintained JSON-LD in
`apps/web/public/beam/index.html`.

The two neighbouring maps in `services/billing.py` — `PLAN_SITE_LIMITS` (`:26-30`) and
`PLAN_SEAT_LIMITS` (`:40-44`) — each carry an explicit "MUST stay in sync with the pricing page"
comment **and** a drift-guard test (`tests/unit/test_site_limit.py:143`,
`tests/unit/test_team_seats.py:43`). The price table that decides whether a paying customer gets
provisioned at all has neither.

**Why it is currently untested:** `test_gumroad_webhook.py:107
test_tier_mapping_falls_back_to_price` posts one hardcoded price and asserts one plan. It pins the
mapping to itself, not to the pricing page. Nothing anywhere reads `plans.ts` from a test.

**Concrete failing scenario:** Beam raises Pro to $24/mo. The operator updates the Gumroad product,
`plans.ts`, and `pricing/page.tsx`, and forgets `billing.py:499`. If the tier is also renamed
(say to "Starter"), `_gumroad_tier_to_plan("Starter", 2400)` misses both the name check and the
price table and returns `"free"`. `:653-655` then logs
`gumroad_webhook_unmapped_tier` at **warning** and returns `{"received": True}` — a 200. **Every
new Pro subscriber pays and is silently left on the free plan**, and Gumroad sees only successes,
so nothing retries and nothing alerts.

**Severity: MEDIUM.** Zero likelihood until the next price change; on that day it affects 100% of
new paid signups until someone reads the warning log.

**Exact test that would catch it:** `tests/unit/test_billing_price_drift.py` (new), unit lane —
same shape as the two existing drift guards, which already establish the precedent of a Python test
reading the TS pricing source.
```
def test_gumroad_price_table_matches_plans_ts():
    plans = parse_plans_ts(Path("apps/web/src/lib/plans.ts"))   # id -> (monthly, yearly)
    for plan_id, (monthly, yearly) in plans.items():
        if plan_id == "free": continue
        assert _gumroad_tier_to_plan("", monthly * 100) == plan_id
        assert _gumroad_tier_to_plan("", yearly * 12 * 100) == plan_id

def test_unmapped_tier_is_loud_not_a_silent_200():
    # a paid ping that maps to "free" must not return {"received": True} unlogged-as-error
```

---

### B14 — FIFO lot ordering has no tiebreaker on equal `expires_at`

**Location:** `apps/api/services/identity_coop.py:479`
(`.order_by(CreditLedgerEntry.expires_at.asc())`), consumed by the Phase 2b draw and by
`expire_lapsed_lots`.

**Why it is currently untested:** `tests/integration/test_identity_coop_ledger.py:345
test_coop_spendable_lots_fifo_order_and_drawn_subtraction` deliberately inserts three lots out of
order — but with `expires_at` at +10d / +20d / +30d, i.e. three **distinct** values. The tie case
is never constructed, and a tie would make `[lot.amount for lot in result] == [30, 10, 20]`
non-deterministic.

**Concrete failing scenario:** two ACCRUE lots for one site carrying an identical `expires_at`.
`spendable_lots` returns them in Postgres' physical/plan order, which can change between runs
(after a VACUUM, an index-only scan flip, or a plan change). Phase 2b's draw would then debit lot A
on one request and lot B on the next for the same input state, and `expire_lapsed_lots` would emit
its EXPIRE rows in a different order — making the audit trail non-reproducible. Balances stay
correct (both lots belong to the same site and the same window); attribution does not.

**Severity: LOW, reachability UNVERIFIED.** `record_contribution` computes
`now = datetime.now(timezone.utc)` per call at `identity_coop.py:148`, so microsecond-identical
`expires_at` values are essentially unreachable from the production accrual path. A backfill, a
data-migration script, or a test fixture reusing one `now` would produce them. Reported because the
brief asks specifically about shared-timestamp FIFO, and because the fix is one clause.

**Exact test that would catch it:** `tests/integration/test_identity_coop_ledger.py`, integration
lane.
```
async def test_fifo_is_deterministic_when_two_lots_share_an_expiry(test_db):
    shared = now + timedelta(days=10)
    a = _accrue(site, 10, spendable_at=past, expires_at=shared)
    b = _accrue(site, 20, spendable_at=past, expires_at=shared)
    first = [l.id for l in await coop.spendable_lots(test_db, site)]
    second = [l.id for l in await coop.spendable_lots(test_db, site)]
    assert first == second == sorted-by-(expires_at, created_at, id)
```
Fix shape: `.order_by(expires_at.asc(), created_at.asc(), id.asc())`.

---

### B15 — Two more `IdentifiedVisitor` write paths sit outside quota accounting

**Location:** `apps/api/routers/visitors.py:1223` (manual identify — site owner types an email) and
`apps/api/services/contact_importer.py:234` (CSV / CRM contact import).

Neither calls `check_usage_allowed` or `increment_usage`. Together with **B2** this makes the
quota model **call-site-based rather than write-based**: four code paths create the billable
artefact and only one family of them meters it. Both of these are defensible (no paid provider is
touched, the data is the customer's own) — but both rows are counted by the *daily* meter
`get_identify_usage` (`usage_limits.py:92-101`), so a bulk CSV import silently consumes the site's
daily identification budget and starves the real resolver for the rest of the UTC day.

**Why it is currently untested:** `tests/integration/test_contact_import.py` asserts merge and
dedup behaviour; nothing asserts the daily meter before/after an import.

**Concrete failing scenario:** an owner imports a 200-row CSV at 09:00 UTC. Each row writes an
`IdentifiedVisitor` with `resolved_at = now`. `check_identify_budget` now reports
`used=200, limit=50, allowed=False`. The resolver sweep and the Identify button both report
"Daily identification budget used up for this site" for the rest of the day, on a budget the
customer never spent on a provider lookup.

**Severity: LOW-MEDIUM.** No money is lost; a paid capability is denied for a day, with a message
that names the wrong cause.

**Exact test that would catch it:** `tests/integration/test_contact_import.py`, integration lane.
```
async def test_csv_import_does_not_consume_the_daily_identify_budget(...):
    before = await check_identify_budget(db, sid, uid)
    POST /api/v1/contacts/import  (60 rows)
    after = await check_identify_budget(db, sid, uid)
    assert after["used"] == before["used"]      # currently before + 60
```
Fix shape: exclude imported/manual rows from `get_identify_usage`, e.g. by filtering on
`resolution_provider NOT IN ('manual', 'import')`.

---

## Boundary cases checked and found SAFE (recorded so they are not re-hunted)

- **`SuppressionEntry.email_hash` NULL in `consumption_count`'s `NOT IN`** — the classic
  three-valued-logic total wipeout. `models/suppression.py:41` is `nullable=False`, so unreachable.
- **`get_effective_plan` after a hard revoke** — the revoke sets `plan="free"` but leaves
  `current_period_end` in the future; `billing.py:108` short-circuits on `plan == "free"` before
  reading the date, so no entitlement leaks.
- **`_variant_to_plan` empty-variant → Max** — already fixed and regression-tested
  (`billing.py:108-118`, `test_billing_gumroad_routes.py:224`).
- **Site delete freeing the monthly counter** — `routers/sites.py:322-357` deletes
  `identified_visitors` and `api_usage_logs` but never touches `users.monthly_identified_count`, so
  deleting a site cannot refund monthly quota. (It *does* reset the daily meters — same mechanism
  as B5, one tier up.)
- **`run_resolution_sweep` cross-site quota** — `resolution_runner.py:264-270` opens a **fresh
  session per site**, so the identity-map staleness of B6 cannot span sites within one sweep.
- **Coop `spendable_balance` window symmetry** — `expire_lapsed_lots` selects `expires_at <= now`
  while `spendable_balance` counts `expires_at > now`; the two are disjoint, so no double-count
  window exists. Lot-symmetric stamping is covered by `test_coop_expiry_never_negative`.
- **Coop once-per-identity accrual race** — enforced by `uq_coop_accrued_site_email`, mirrored into
  the `create_all` schema (`models/identity_coop.py:85-91`) and proven by
  `test_accrued_partial_unique_index_exists_and_blocks_second_credit`.

---

## Summary (10 lines)

1. The Gumroad webhook is scoped by **seller**, never by **product** — any refund on any product in
   the account downgrades a paying subscriber, and any $49 sale grants 31 days of Max (B1, HIGH).
2. The Leadpipe **push** webhook writes identities through `_save_identified` without ever touching
   `check_usage_allowed` / `increment_usage` — a complete monthly-quota bypass (B2, HIGH).
3. The lazy monthly reset is a two-part lost update: an unconditional `SET count=0` plus a dirty
   ORM mutation that autoflushes over concurrent increments, every 1st of the month (B3, HIGH).
4. Check-then-increment has no atomic guard; four concurrent Identify clicks at count 9 land at 13
   on a limit of 10 (B4, MEDIUM).
5. The per-visitor GDPR delete erases `resolution_logs`, resetting the daily attempt budget and the
   30-day no-retry rule while the money ledger survives (B5, HIGH for uncapped plans).
6. `resolution_tasks.py` passes a `str` user id; SQLAlchemy's evaluate-sync silently no-ops on the
   UUID/str mismatch, so the plan gate never advances inside that loop (B6, latent — beat is dormant).
7. Neither billing UPDATE asserts `rowcount`; `increment_usage` has no direct test at all (B7).
8. Gumroad period math (`recurrence` default 31d, `cancelled_at` overwrite, replayed pings, the
   undrift-guarded price table, the case-variant email lookup) is five separate untested gaps
   (B8–B11, B13, MEDIUM).
9. The paid-OSINT meter fails **closed** on read and **open** on write, so a Redis write outage
   uncaps the $1/credit provider for the day (B12, MEDIUM).
10. All four previously-shipped defects now have regression tests; the only residual is that every
    absent-index test for the co-op sweep lives in the disposable-container lane, and migration
    `b7e4d21a9c58` is still unapplied in production.

**Status:** DONE_WITH_CONCERNS

**Summary:** 15 findings on the billing / quota / credit surface, 4 HIGH (Gumroad product scoping,
Leadpipe quota bypass, monthly-reset lost update, delete-resets-daily-budget), 1 latent HIGH
(str-uuid sync no-op, currently dormant behind a dead Celery beat), the rest MEDIUM/LOW. All four
previously-shipped defects named in the brief DO have regression cover; the co-op ledger itself is
the best-tested part of this surface, and the weak spots are the two provider webhooks and the
monthly counter — the places where money and quota are decided by a single unguarded UPDATE.

**Concerns/Blockers:**
- B9 (Gumroad `cancelled_at` semantics) is marked **UNVERIFIED** — confirming it requires reading a
  real Gumroad cancellation payload, which this read-only pass cannot do. The gap (a destructive
  unconditional overwrite with no `max()` guard) stands either way.
- B6's mechanism was verified against the installed SQLAlchemy 2.0.35 source
  (`orm/evaluator.py:361-366`, `:294`; `orm/bulk_persistence.py:757-758`, `:1740-1753`) but not
  executed; the proposed test is the cheap way to confirm it.
- B14's production reachability is UNVERIFIED and probably nil; reported only because the brief
  named shared-timestamp FIFO explicitly.
- Several findings (B1, B2, B5) are currently masked by configuration rather than by code — a
  single-product Gumroad account, an expired Leadpipe key, low delete volume. None of those are
  guards, and none are asserted anywhere.
