---
name: plan:definitions-registry-metrics-layer-phase-3-daily-gate-successes
description: "Definitions Registry + Metrics Layer — Phase 3: one daily_budget_state function for the meter, the resolver gate and the skip reason; counting basis switched to successful identifications behind a default-OFF flag, with a per-site daily lookup rail. Billing/credits HIGH-RISK. Entry-gated on explicit founder confirmation of provisional decisions D1–D3 and D5–D8."
date: 12-10-26
metadata:
  node_type: memory
  type: plan
  feature: none
  phase: phase-3
---

# Phase 3 — Daily Gate Counts Successes

**Date:** 12-10-26
**Complexity:** COMPLEX (phase of a phase program)
**Status:** ⏳ PLANNED — entry-gated (Step 0)
**Risk class:** billing / credits — HIGH-RISK (manual-first evidence pack required)
**Program:** definitions-registry-metrics-layer
**Umbrella plan:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer-umbrella_PLAN_12-10-26.md
**SPEC:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/definitions-registry-metrics-layer_SPEC_10-10-26.md
**Phase status:** ⏳ PLANNED
**Report destination:** process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-daily-gate-successes_REPORT_12-10-26.md (flat in the program task folder)

**TL;DR:** Today the dashboard meter counts successful identifications but the gate that blocks resolution counts attempts, so a site can be blocked while the meter shows room. This phase puts both behind one function and adds a flag that makes both count successes, plus a rail that caps how many paid lookups a site can run in a day. The flag ships OFF. With it OFF, nothing changes. Turning it ON is a separate operator step, after a founder sign-off this plan does not yet have — seven decisions are still provisional.

---

## Overview

`daily_budget_state` becomes the only place that answers "may this site identify another visitor today, and how much has it used?". Three surfaces read it: the meter, the resolver gate and the skip reason. A new default-OFF flag selects the counting basis inside that one function.

**This phase must not EXECUTE until Step 0 passes.** The decisions below were applied by the orchestrator and the planner as defaults after the founder said "go" without answering. They change what customers are charged against and what Beam spends on providers. **The founder has confirmed none of them.**

## Purpose

Deliver SPEC OQ-2 (meter and gate both mean successes) without removing the only per-site daily spend bound that exists today (umbrella erratum E2), and without widening the repeat-lookup hole that bound already has (umbrella erratum E10).

---

## Step 0 — Hard Entry Gate (founder confirmation)

EXECUTE is forbidden until the founder answers **each** decision below explicitly, in their own words, and each answer is recorded with a date in the "Confirmed (founder, date)" column of the umbrella's "Provisional Founder Decisions" section. **"go" does not count.** An orchestrator or agent may not accept on the founder's behalf, under /goal, Autopilot or any other mode. If any answer differs from the provisional default, this plan returns to PLAN-SUPPLEMENT before any code is written (checklist A1).

There are seven open decisions: D1, D2, D3, D5, D6, D7, D8. (D4 was merged into D7.) The text between the two rules below is identical in the umbrella; the umbrella copy is where answers are recorded.

---

`C` below is the site's daily cap (`Site.daily_resolution_budget`, default 50). A **lookup** is one run of the paid provider waterfall for one visitor; each lookup makes between 2 and 8 provider calls (`services/usage_limits.py:72-74`). "Today" means the current UTC day.

**Where things stand today (flag OFF), for comparison.** One counter — the number of *distinct visitors* looked up today — is both the gate and the only per-site daily bound on provider spend. It stops at `C` distinct visitors. It does **not** bound lookups: looking up the same visitor again does not move it, so the per-row Retry button, bulk reset-and-resolve and the agent sweep can each repeat lookups on already-attempted visitors without limit until the `C`-th distinct visitor has been tried. The retry cooldown that would stop this ships at 0 days (`config.py:1505`). In ordinary operation a sweep reaches `C` distinct visitors quickly and the gate then closes for everyone, which is what has kept this hole small.

**D1 — Keep a spend rail once failed lookups stop using up the budget?** (SPEC risk R-1)

With the flag ON the gate counts successes. Without a second bound, a site whose lookups mostly find nobody would keep looking up all day.

| Option | Lookups per site per day, worst case | Plain effect |
|---|---|---|
| (a) No rail | No bound. Stops only when `C` successes are reached | Cheapest to build; Beam's provider bill for a low-match site is open-ended |
| (b) Rail at 3 × `C` | 150 at the default cap, if D6 = (b) or (c). What exactly the rail counts is D6 | A site can spend up to three times its cap in lookups to find its `C` identifications |
| (c) Rail at 1 × `C` | 50 at the default cap, if D6 = (b) or (c) | A low-match site stops after 50 lookups, much as today; the flag then mostly changes what the meter says |

Provisional default: **(b)**. The multiplier is a setting (`DAILY_BUDGET_ATTEMPT_CEILING_MULTIPLIER`, default 3).

Correction: earlier text asked the founder to accept "worst case = 3× today's". That was false twice over. Today's worst case in lookups is not `C` (see the paragraph above), and the rail as first designed counted distinct visitors, so it did not bound lookups at all. The numbers in this table are lookups and hold only together with D6.

Separate operator step, whatever is chosen: set `RESOLUTION_RETRY_COOLDOWN_DAYS=30` in production before the flag is turned ON (runbook step 1).

**D2 — Do imported contacts and agent-origin leads count toward "budget used"?**

| Option | Plain effect |
|---|---|
| (a) No | With the flag ON, importing a contact list no longer fills the day's meter. The agent sweep's successes never fill the budget either, so that sweep is held only by the rail |
| (b) Yes, as the meter does today | With the flag ON, importing 50 contacts would use the whole day's budget **and close the gate** for paid identification that day. Today the import only fills the meter; the gate does not look at it |

Provisional default: **(a)**.

**D3 — When the rail (not the budget) blocks, tell the user so?**

| Option | Plain effect |
|---|---|
| (a) Yes — a new message | The Identify button says lookups are paused until tomorrow because too many found no match |
| (b) No — reuse the "daily budget used up" message | The user is told the budget is used up while the meter shows room |

Provisional default: **(a)**.

**D5 — Do candidate-tier matches (unconfirmed graph guesses) count as successful identifications?**

| Option | Plain effect |
|---|---|
| (a) Yes, as today | Every paid match uses one unit of the budget, confirmed or not |
| (b) No — only confirmed identities count | Every paid person-graph match (rb2b, leadpipe, capturify) lands as a candidate (`services/identity_classification.py:55-60`), so almost no paid success would ever fill the budget. The rail would become the only real limit |

Provisional default: **(a)**.

**D6 — What does the rail bound?** (new, raised by validation)

| Option | Lookups per site per day, worst case (with D1 = b) | Plain effect |
|---|---|---|
| (a) Distinct visitors only; accept the repeat-lookup loops as a documented, pre-existing hole | No bound. Up to 150 distinct visitors, each of which can be looked up again and again | Nothing new to build. The hole is wider than today, because the gate now stays open until `C` successes or 150 distinct visitors instead of closing at 50 distinct visitors |
| (b) Count every lookup, in a counter that does not go down when log rows are deleted | **150, hard.** Every repeat counts; concurrent writers cannot overshoot it | Retry, reset-and-resolve and the agent sweep all stop at the same number. Needs Redis for the counter; if Redis is unreachable the gate falls back to the distinct-visitor count and logs it |
| (c) (b) plus a per-user request limit on the two resolve endpoints | 150, hard; and a single user cannot fire the endpoints faster than the limit | Also protects against a script hammering the Identify button. Adds two rate-limit decorators and their tests |

Provisional default: **(b)**.

**D7 — Bring-your-own-keys (BYOK) owners under the flag** (new; replaces the earlier D4)

Fact found in validation: the identity waterfall never reads a customer's own keys. It uses Beam's keys for every provider, including rb2b, which is on the BYOK list (`services/identity_resolver.py:824-826`). So a BYOK owner's identity lookups are paid for by Beam, and "unlimited" on their meter has never been true of the gate.

| Option | Plain effect on a BYOK owner's site, flag ON | Beam's spend |
|---|---|---|
| (a) The gate ignores BYOK, as it does today | Stops at `C` successes and at the rail, like any other site. The meter still shows "unlimited" — a mismatch that exists today and is not fixed here | Same bound as a non-BYOK site |
| (b) BYOK lifts the success cap but not the rail (the earlier D4 default) | No success cap; up to 150 lookups a day | Up to 150 lookups a day on Beam's keys with no success cap (today: 50 distinct visitors) |
| (c) BYOK lifts both | No limit of any kind | Open-ended, on Beam's keys |

Provisional default: **(a)**.

**D8 — Do free and manual identifications use up the paid-lookup budget?** (new, raised by validation)

Some identifications cost Beam nothing: a visitor typing their email into a form, a fingerprint or server-cookie match, a hit in Beam's own identity network, an owner typing an identity in by hand. Today none of these touches the gate, because the gate counts lookups. With the flag ON the gate counts identifications, so the question is new.

| Option | Plain effect |
|---|---|
| (a) No — only identifications that are not known to be free count | A busy sign-up form cannot close the gate for paid lookups. Leadpipe webhook pushes are stored under the same provider name as Leadpipe's paid pulls and cannot be told apart without a schema change, so they **do** count |
| (b) Yes — every new identification counts (except those excluded by D2) | A visitor who fills in a form uses one unit of the paid-lookup budget. Simplest rule to explain; a site with a popular form may never get a paid lookup |

Provisional default: **(a)**.

Exact rule either way (`resolution_provider` can be empty, `models/visitor.py:214`; an empty provider is counted in both, because an unknown origin must not be treated as free):

- (a): count rows where `source_agent_visit_id IS NULL` **and** (`resolution_provider IS NULL` **or** `resolution_provider NOT IN` the free set). Free set = `OWNED_FREE_PROVIDERS` (`form_capture`, `fingerprint_match`, `beam_identity_network`, `svid_reconcile`; `services/identity_classification.py:74-79`) plus `manual` plus the import provider.
- (b): count rows where `source_agent_visit_id IS NULL` **and** `resolution_provider IS DISTINCT FROM` the import provider.

Accepted undercount under both options: a paid success that updates an **existing** identification row does not move `resolved_at` (the column is set once, at insert, on purpose — `models/visitor.py:258-264`), and an email-merge success writes no new row. Neither is counted as "used". Both are still held by the rail (D6).

---

**What each default means for this plan's design** (so the founder can see what moves if an answer differs):

| Decision | Default built into this plan | If the founder chooses otherwise |
|---|---|---|
| D1 (b) | A rail at multiplier × cap, multiplier setting default 3 | (a): drop the rail and the new skip reason — the plan's security analysis no longer holds and returns to PLAN. (c): set the default to 1 |
| D2 (a) | Agent-origin rows never count (`source_agent_visit_id IS NULL`); imports never count | (b): remove both exclusions from `budget_countable` |
| D3 (a) | Skip reason `attempt_ceiling_reached` with its own message | (b): map the rail to `daily_budget_exhausted`; no new key |
| D5 (a) | Candidate rows count | (b): add an identity-status condition — needs a join to `visitors`; returns to PLAN |
| D6 (b) | Redis day counter of lookups, seeded from the database (D-2b) | (a): remove the counter, keep distinct visitors, rewrite S16 as an accepted hole. (c): add two `@limiter.limit` decorators and tests |
| D7 (a) | The gate surface never reads BYOK; the meter surface still does | (b) or (c): the gate reads `is_full_byok` with the flag ON; S7/S8 flip; the flag-ON messages keep their BYOK sentence |
| D8 (a) | `budget_countable` excludes the free set; an empty provider counts | (b): the simpler predicate given in the decision text |

Step 0 also requires, before the flag is ever turned ON (operator task, production read-only, **not an agent task**, and not a precondition for EXECUTE):

- How often any site reaches the attempts cap per day (count of days per site where distinct attempted visitors ≥ the site's cap).
- The per-site no-match rate (attempted visitors with no resulting `IdentifiedVisitor`, per day), and the average number of lookups per attempted visitor per day (repeat rate).
- `SHOW timezone;` on the production database. The day boundary compares a Python UTC midnight with database-side `now()` on naive columns (`models/visitor.py:257`, `:281`); it is only correct if the session time zone is UTC.

These size the real effect of D1 and D6. Code may be built and proven with the flag OFF in production while they are gathered.

### BYOK finding (verified by validation, 13-10-26)

- `check_resolution_attempt_budget` (`services/usage_limits.py:86-89`) ignores BYOK. So today the resolver gate caps a BYOK owner at 1 × the site cap of distinct attempts, even though the meter shows "unlimited".
- The identity waterfall never reads a per-owner key. It reads `settings.*` only (`services/identity_resolver.py:824-826`), including rb2b, which is in `BYOK_REQUIRED_PROVIDERS` (`usage_limits.py:24-31`). `UserApiKey` is imported only by `enricher.py`, `ai_reply.py`, `usage_limits.py` and `routers/api_keys.py`.
- Consequence: every identity lookup, for every owner, spends Beam's keys. That is the fact behind D7.

---

## Entry Gate

- Step 0 passed and recorded (seven dated founder answers in the umbrella).
- Phase 2 is ✅ VERIFIED and committed; its Forward Preview gives the final names of `identified_since_by_site`, `identify_usage_by_site`, `budget_population`, the snapshot fixture builder's import path, and current line anchors.
- PVL has written this plan's validate-contract with `Gate: PASS` (or a CONDITIONAL the user accepted after at least one supplement cycle), including the high-risk pack requirement.
- RESEARCH re-anchored every `file:line` below. Anchors here were re-verified against the working tree on 13-10-26.
- No file in the blast radius is dirty from another session (`routers/visitors.py` and `routers/dashboard.py` were on 13-10-26). The user commits or parks that work; **no agent may stash, checkout or reset.**

---

## Phase Completion Rules

A phase is NOT complete until:

1. **Integration Test** — flag-OFF and flag-ON gate behaviour proven against real Postgres + Redis on a disposable stack.
2. **Manual Test** — on a local site, with the flag ON, the founder (or operator) sees the meter fill only on successes and the Identify button report the rail message when the rail is hit.
3. **Data Verification** — for each boundary fixture, the report shows the `resolution_logs` and `identified_visitors` counts and the Redis lookup counter next to the function's `used`, `attempts` and `allowed`.
4. **Error Handling** — unknown site, missing owner, cap of 0, cap of NULL and Redis unreachable all return a defined state; no exception path silently allows or silently blocks.
5. **User Confirmation** — the founder signs `review-decision.json` in the evidence pack.

Status meanings: ⏳ PLANNED · 🔨 CODE DONE · 🧪 TESTING · ✅ VERIFIED (tested AND user confirmed working) · 🚧 BLOCKED. **This phase can reach ✅ VERIFIED with the flag OFF in production.** Turning the flag ON is outside the phase.

---

## Design (locked, subject to Step 0)

### D-1. Flag and setting (`apps/api/config.py`, appended next to `default_daily_resolution_budget`, currently `:1499`)

| Setting | Type / default | Env name | Meaning |
|---|---|---|---|
| `daily_budget_counts_successes_enabled` | bool, `False` | `DAILY_BUDGET_COUNTS_SUCCESSES_ENABLED` | OFF: today's behaviour exactly. ON: meter and gate count successes; the lookup rail is active |
| `daily_budget_attempt_ceiling_multiplier` | int, `3` | `DAILY_BUDGET_ATTEMPT_CEILING_MULTIPLIER` | Rail = multiplier × site cap, in lookups. Read only when the flag is ON |

Naming follows the existing `*_enabled: bool = False` convention. Both are read at call time, not import time, so tests can patch them.

### D-2. `daily_budget_state` (`apps/api/services/usage_limits.py`)

Signature: `daily_budget_state(db, site_id, owner_id=None, *, surface)` where `surface` is `"meter"` or `"gate"`. Returns a dict with keys `used`, `limit`, `allowed`, `is_byok` (the Decision Summary's four) plus `attempts`, `attempt_ceiling` and `blocked_by` (`None`, `"daily_budget"` or `"attempt_ceiling"`). Extra keys are additive; existing callers read only the four.

**Why a `surface` argument (deviation from the Decision Summary's one-basis wording, flagged as F-3).** With the flag OFF the two surfaces count *different things* today — the meter counts successes and honours BYOK; the gate counts distinct attempts and ignores BYOK. One function can only reproduce both exactly if it knows which surface is asking. With the flag ON `used` is the same on both surfaces; under D7 (a) `limit` still differs for BYOK owners only, as it does today.

| | Flag OFF, `surface="meter"` | Flag OFF, `surface="gate"` | Flag ON, `surface="meter"` | Flag ON, `surface="gate"` |
|---|---|---|---|---|
| `used` | Successes today, population `all_resolved` (= `get_identify_usage` today) | Distinct visitors attempted today (= `get_resolution_attempts_today`) | Successes today, population `budget_countable` | Same as the meter |
| `limit` | Site cap, or `None` if BYOK | Site cap (BYOK ignored) | Site cap, or `None` if BYOK | Site cap (BYOK ignored — D7 a) |
| `attempts` | `None` | `None` | Lookups today (D-2b) when read; `None` when not supplied | Lookups today (D-2b) |
| `attempt_ceiling` | `None` | `None` | multiplier × site cap when `attempts` is not `None`, else `None` | multiplier × site cap |
| `allowed` | BYOK, or `used < limit` | `used < limit` | (BYOK or `used < limit`) **and** (`attempts` is `None` or `attempts < attempt_ceiling`) | `used < limit` **and** `attempts < attempt_ceiling` |
| `blocked_by` | `"daily_budget"` or `None` | `"daily_budget"` or `None` | `"daily_budget"` first, else `"attempt_ceiling"`, else `None` | Same order |
| Equivalent today | `check_identify_budget` (`:128-138`) | `check_resolution_attempt_budget` (`:86-89`) | — new | — new |

- **Owner, never caller.** `owner_id` is the site owner's id. When omitted, the function reads `Site.user_id` in the same query that reads `Site.daily_resolution_budget`. No call site may pass the requesting user's id; `routers/visitors.py:391-394` and `:1391-1394` already pass `site.user_id` and their comments say why.
- **No extra queries with the flag OFF, and no BYOK read on the gate in either state.** `surface="gate"` never calls `is_full_byok` (flag OFF: as today; flag ON: D7 a), so a `resolve()` issues no `user_api_keys` SELECT. With the flag OFF, `surface="meter"` does not read attempts and neither surface touches Redis. Asserted by statement and Redis-command counts (S27).
- **Nothing is deleted.** `get_resolution_attempts_today`, `check_resolution_attempt_budget`, `get_identify_usage` and `check_identify_budget` all stay. The two `check_*` functions become thin delegates so existing tests keep exercising them. `_budget_result` (`:116-125`) keeps its shape and logic unchanged — `check_enrich_budget`, `check_osint_budget` and `check_site_analysis_budget` use it.
- **A pure assembler** (`assemble_budget_state(used, limit, is_byok, attempts=None, ceiling=None)`) holds the comparison logic so the Overview can use batched inputs without per-site queries. **When `attempts` is `None` the rail is not evaluated**: `attempt_ceiling` is returned as `None` and `blocked_by` can only be `"daily_budget"` or `None`. The Overview always passes `None` (the meter does not display the rail), so its query count is unchanged.
- **Unknown site:** cap falls back to `settings.default_daily_resolution_budget` as today (`:66`); owner unknown ⇒ `is_byok` false.
- **Cap of 0:** `allowed` false on both surfaces (`0 < 0` is false), `blocked_by="daily_budget"` — today's behaviour, pinned by a test.
- **Cooldown warning.** With the flag ON and `resolution_retry_cooldown_days <= 0`, the function logs `daily_budget_flag_on_with_zero_cooldown` once per process (site id only). The rail holds regardless of the cooldown; the warning exists because the runbook requires the cooldown to be restored first and this makes a skipped step loud.

### D-2b. The lookup rail (decision D6, default b)

**Why distinct visitors were not enough.** `get_resolution_attempts_today` (`:69-83`) counts DISTINCT visitors with a log row today. A second, tenth or hundredth lookup on the same visitor does not move it. Three loops re-run the paid waterfall on the same visitors:

| Loop | Mechanism | Evidence |
|---|---|---|
| Per-row Retry | Resets `unresolvable` to `anonymous` and passes `force_retry`, which skips the recency gate at any cooldown value | `routers/visitors.py:923-926`, `:972`; `services/identity_resolver.py:628` |
| Bulk reset + resolve | Flips every `unresolvable` visitor back to `anonymous`; the recency gate is off while the cooldown is 0, the shipped default | `routers/visitors.py:1407-1419`; `config.py:1505`; `identity_resolver.py:169-172` |
| Agent sweep | Re-selects every agent visit whose `resolved_company_id` is still NULL on every run; no status check | `services/agent_company_resolution.py:110-116`, `:130-132` |

Neither resolve endpoint carries a rate limit (`routers/visitors.py:889`, `:1374`).

**`resolution_logs` are not immutable.** The comment at `routers/visitors.py:1408-1414` says they are; three code paths delete rows: the IP-change revive (`services/visitor_aggregator.py:427-432`), per-visitor erasure (`routers/visitors.py:452-474`) and the proxy PTR sweep (`services/proxy_ptr_sweep.py:241`). Any count derived from that table can go **down** during the day. The rail therefore does not live there.

**Design.** Two new functions in `usage_limits.py`, used only when the flag is ON:

| Function | Behaviour |
|---|---|
| `lookups_today(db, site_id) -> int` | Reads the day counter. Read-only apart from seeding |
| `reserve_lookup(db, site_id, ceiling) -> bool` | Atomically increments the day counter and returns whether the new value is `<= ceiling` |

- **Store:** Redis key `beam:budget:lookups:{site_id}:{YYYY-MM-DD}` (UTC date from `_today_start()`), expiring after 48 hours. Redis is already a hard dependency for rate limits and caches.
- **Seed:** before any read or increment, `SET key <get_resolution_attempts_today(db, site_id)> NX EX 172800`. A fresh key, a key lost to a Redis restart, and a mid-day flag flip all start from today's distinct-visitor count rather than from zero. The seed is a lower bound on lookups already made, not an exact count — recorded as a residual.
- **Increment:** one `INCR`. It is atomic, so two concurrent writers cannot both take the last slot. Lookups admitted per site per day are `<= ceiling`, exactly, at any concurrency.
- **What is counted:** every pass through the paid-waterfall gate. That is a superset of paid lookups (a visitor with no IP passes the gate and returns at `identity_resolver.py:638` without calling a provider). Over-counting is the safe direction. A refused call also increments; the counter may exceed the ceiling, which changes nothing.
- **Redis unreachable:** both functions catch the error, log `lookup_rail_degraded` (site id only) and fall back to `get_resolution_attempts_today` compared with the same ceiling — the old distinct-visitor rail, not an open gate and not a closed one. They never raise.
- **Where it is called:** `IdentityResolver.check_daily_budget` (D-3). `daily_budget_state` itself only *reads* (`lookups_today`), so the skip-reason path and the meter never consume a slot.

**Resulting bound (flag ON, defaults):** at most `3 × C` lookups per site per day (150 at the default cap), each lookup 2–8 provider calls, so at most 1,200 provider calls per site per day; successes at most `C` plus one in-flight resolve per concurrent writer. The bound does not depend on the cooldown, on log deletion, or on which of the six writers is running.

### D-3. Call sites

| Surface | Site (13-10-26 lines) | Today | After |
|---|---|---|---|
| Meter — per-site stats | `routers/visitors.py:394` | `check_identify_budget` | **Unchanged call.** `check_identify_budget` is now a delegate to `daily_budget_state(..., surface="meter")` and returns the extra keys. No edit at `:391-394` and none to the import at `:59` |
| Meter + pre-check — bulk resolve | `routers/visitors.py:1394-1405` | `check_identify_budget`, then a fixed limit message | Call at `:1394` unchanged. In the `not budget["allowed"]` branch (`:1395-1405`): when `budget.get("blocked_by") == "attempt_ceiling"` return the rail message; otherwise the limit message — byte-identical with the flag OFF, the flag-ON variant (D-4) with it ON |
| Meter — Overview | `routers/dashboard.py:205-226` | Hand-assembled from batched maps | `assemble_budget_state` with the batched usage map (Phase 2) and BYOK map, `attempts=None`; query count unchanged |
| Gate — resolver | `services/identity_resolver.py:156-167` (`check_daily_budget`), called at `:634` | `check_resolution_attempt_budget` | Flag OFF: unchanged delegate. Flag ON: read `daily_budget_state(self.db, site_id, surface="gate")`; if not allowed, log `resolution_gate_blocked` (site id and `blocked_by` only) and return `False`; otherwise return `reserve_lookup(...)`, logging the same event with `blocked_by="attempt_ceiling"` when it refuses. **The existing log line at `:635` is outside this phase's region and is not edited** |
| Skip reason | `routers/visitors_helpers.py:282-283` | `check_resolution_attempt_budget` → `daily_budget_exhausted` | `daily_budget_state(..., surface="gate")`; `blocked_by` maps to `daily_budget_exhausted` or the new `attempt_ceiling_reached` |

**Why the two `visitors.py` calls stay on `check_identify_budget`.** `tests/integration/test_ai_resolution_priority.py:214-220` does `monkeypatch.setattr(visitors, "check_identify_budget", …)`. Replacing the call would either raise `AttributeError` (import removed) or silently bypass the patch (import kept). Keeping the call and widening the delegate avoids both.

**Remaining bulk-resolve arithmetic** (`visitors.py:1439`, `remaining = limit - used`): unchanged in form; with the flag ON `used` is successes of the `budget_countable` population.

### D-4. New skip reason (D3) and flag-ON message variants

- Key `attempt_ceiling_reached` added to `_SKIP_REASON_MESSAGES` (`visitors_helpers.py:293-304`) and to `_SKIP_REASON_LIMIT_KIND` (`:310-313`) with kind `daily_budget` — it must **not** trigger the upgrade modal, which only reacts to `monthly_plan` (`visitors/page.tsx:297-298`).
- Message default: "Too many lookups found no match for this site today. Identification pauses until tomorrow (UTC) to protect your provider budget." Founder may edit at Step 0.
- The frontend needs no change: `skip_reason` is typed as a plain string (`apps/web/src/lib/api.ts:1178`), `LimitKind` already contains `daily_budget` (`api-types.ts:1146`), and the server `message` is what is shown. Verified by validation.
- **Copy that becomes wrong with the flag ON.** Two backend strings promise that adding your own API keys lifts the daily cap. Under D7 (a) that is false with the flag ON. Each gets a flag-ON variant selected at call time; **with the flag OFF both stay byte-identical**:

  | String | Flag OFF (unchanged) | Flag ON (D7 a) |
  |---|---|---|
  | `daily_budget_exhausted` message (`visitors_helpers.py:301`) | "Daily identification budget used up for this site. Resets tomorrow (UTC). Add your own API keys in Settings to lift the daily cap." | New dict entry `daily_budget_exhausted_successes`, used only as a message key (the `skip_reason` value stays `daily_budget_exhausted`): "Daily identification budget used up for this site. Resets tomorrow (UTC)." |
  | Bulk-resolve limit message (`routers/visitors.py:1398-1401`) | "Daily identification limit reached ({used}/{limit}). Add your own API keys in Settings to unlock unlimited identifications." | "Daily identification limit reached ({used}/{limit}). Resets tomorrow (UTC)." |

- **Copy that is wrong under the flag and is NOT edited in this phase** (editing it would change what users see with the flag OFF, or it is a comment). Listed in the runbook as "update when the flag is flipped", with a backlog stub:

  | Where | What it says | Why it is left |
  |---|---|---|
  | `apps/web/src/components/site-settings-dialog.tsx:472` | "{n} lookups/day" | Static frontend text; the frontend cannot see the flag. With the flag ON the cap counts identifications |
  | `apps/web/src/lib/api.ts:1171-1172` | Comment: "Burns one paid lookup; backend enforces the daily + monthly budgets" | Comment only |
  | `routers/visitors.py:1408-1414` | Comment: "resolution_logs are immutable" | False today (D-2b); outside this phase's region (`:1395-1405`) |

- `services/usage_limits.py:1-6` (module docstring, this phase's region) is rewritten to describe both flag states.

### D-5. Population (decisions D2, D5, D8)

Phase 2 created `budget_population()` returning `all_resolved`. This phase changes its body: flag OFF → `all_resolved`; flag ON → a third population, `budget_countable`, added to `services/metrics.py::identified_since_by_site`.

`budget_countable`, with the provisional defaults (D2 a, D5 a, D8 a):

- `IdentifiedVisitor.source_agent_visit_id IS NULL`, **and**
- `IdentifiedVisitor.resolution_provider IS NULL` **or** `resolution_provider NOT IN BUDGET_FREE_PROVIDERS`.

`BUDGET_FREE_PROVIDERS` = `OWNED_FREE_PROVIDERS` (imported read-only from `services/identity_classification.py:74-79`) ∪ {`"manual"`, `contact_importer.IMPORT_PROVIDER`}. It is defined inside the `budget_countable` branch of `metrics.py` (this phase's extension point), with the two imports made inside the function so `metrics.py` gains no module-level dependency.

- **NULL-safe on purpose.** `resolution_provider` is nullable (`models/visitor.py:214`). A bare `!=` or `NOT IN` evaluates to NULL for an empty provider and would silently drop the row. An empty provider means "origin unknown" and is counted.
- **Deny-list, not allow-list.** A provider added later counts by default. Forgetting to register a new *free* provider makes the budget fill slightly early (safe); forgetting to register a new *paid* one under an allow-list would let it spend without filling the budget (unsafe).
- Candidate rows stay counted (D5 a): the predicate has no identity-status condition.

**Writers that create an identification without passing the resolver gate** (so with the flag ON they move `used` without a lookup):

| Writer | Provider string | Counted under the defaults? |
|---|---|---|
| Leadpipe webhook — calls `_save_identified` directly (`services/leadpipe_webhook.py:288`) | `leadpipe` | **Yes.** Same string as Leadpipe's paid pull; cannot be separated without a schema change |
| Manual identify (`routers/visitors.py:1150`, write at `:1216-1230`) | `manual` | No |
| Contact import (`services/contact_importer.py`) | `IMPORT_PROVIDER` | No |
| First-party capture and other prior signals — run before the gate (`identity_resolver.py:606-615`) | `form_capture`, `fingerprint_match`, `beam_identity_network`, `svid_reconcile` | No |

**Accepted undercount (documented, not changed).** `resolved_at` is set once, at insert, and deliberately never updated (`models/visitor.py:257-264`). So a paid success that updates an existing `IdentifiedVisitor` row (the upsert branch, `identity_resolver.py:1176-1190`) and an email-merge success that writes no new row (`:1270-1296`, `:1515-1540`) are never counted in `used`. Both still pass the gate and are held by the rail. One scenario each (S24, S25) pins this.

### D-6. Concurrent writers and the overshoot bound

Every paid lookup passes the resolver gate at `identity_resolver.py:634`. Six paths reach it:

| # | Writer | Lock | Where | State |
|---|---|---|---|---|
| 1 | APScheduler `run_resolution_sweep` | Postgres advisory lock, single-flight across replicas | `services/resolution_runner.py:39-41`, `:201-245` | Live |
| 2 | Celery beat `process_all_pending_visitors` (hourly at :15) | None | `tasks/resolution_tasks.py:30-100`; schedule `services/celery_app.py:60-63` | **Probably dormant** — `celery_worker_enabled` defaults to False (`config.py:114`) and the file's own comment calls the entry "dead; likely superseded … (unproven)" (`celery_app.py:46-54`). **Not verified on Railway**; treated as live for the bound |
| 3 | Per-row Identify / Retry | None | `routers/visitors.py:972` | Live |
| 4 | Bulk `/resolve` | None; pre-checked at `:1394` | `routers/visitors.py:1394-1405` → `run_resolution_for_site` | Live |
| 5 | Agent company-resolution sweep | Shares the resolver gate; "no separate bucket" | `services/agent_company_resolution.py:101-103`, `run_company_resolution_sweep` (`:89`), scheduled in `jobs/scheduler.py:222` | Live when agent detection is on |
| 6 | Promotion sweep | Its own advisory lock | `services/promotion_sweep_runner.py:112-117` (`run_promotion_sweep_once`, `:72`) | Flag-gated OFF (`promotion_sweep_enabled`, `config.py:713`) |

The Decision Summary lists four writers; 5 and 6 were found later (F-4, erratum E13). No writer is edited: the gate they call is.

**Two bounds, stated separately:**

- **Lookups.** With the flag ON the rail admits at most `ceiling` lookups per site per day at any concurrency, because the increment is atomic (D-2b). This is tighter than today.
- **Successes.** The success check is still read-then-act with no row lock, today and after. Each in-flight `resolve()` that has passed the gate may complete, so `used` can exceed the cap by at most the number of concurrent in-flight resolves. This bound is unchanged in kind and is accepted. Successes are written at the end of `resolve()`, so the window is somewhat longer than for attempt rows.

Under D2 (a), writer 5's successes are agent-origin and never count toward `used`. With the flag ON that sweep is held only by the rail and its own batch size. Stated here so the founder confirms it knowingly.

No lock is added. Adding one is out of scope and would be a new design decision.

**Sweeps swallow exceptions.** Every sweep wraps `resolve()` in a catch-all (`services/resolution_runner.py:171-183`, `services/agent_company_resolution.py:160-169`). If the flag-ON gate raised, every visitor would error, the sweep would log warnings and resolve nothing — a silent no-op of the kind this repository has shipped twice. S26 runs a sweep, not just the function.

### D-7. Paid calls that this gate does not cover (explicit non-goals)

| Paid call | Where | Why it is not in scope |
|---|---|---|
| ipinfo lookups in the hourly aggregator | `services/visitor_aggregator.py:915` → `services/company_resolver.py:173-196` | Runs for every aggregated visitor IP, outside `resolve()`. Bounded by its Redis cache, not by any daily budget. A separate spend surface with its own design |
| Tier-1 enrichment after each successful identification | `services/enricher.py:206-260` | Runs once per success, so the success cap bounds it incidentally. Not changed here |

Neither is fixed, capped or measured by this phase. Both are named in the runbook so the operator does not read "daily budget" as "all provider spend".

### D-8. Edge cases the fixtures must cover

Every scenario pins `settings.daily_budget_counts_successes_enabled` and `settings.resolution_retry_cooldown_days` explicitly inside the test — including flag-OFF scenarios, so a developer's environment cannot change the result. `tests/conftest.py` sets the cooldown with `setdefault`, which an exported value overrides (erratum E1).

| # | Scenario | Flag | Expected |
|---|---|---|---|
| S1 | Successes exactly at cap | ON | Meter full; gate blocks; `blocked_by="daily_budget"` |
| S2 | Distinct attempts at cap, successes below cap, lookups below the rail | ON | Meter shows room; gate **allows** (the behaviour change) |
| S3 | Same data as S2 | OFF | Gate blocks (today) |
| S4 | N no-match lookups driven through the real `resolve()` | ON | `used` stays 0; no-match `resolution_logs` rows exist (asserted — otherwise the test is vacuous); the lookup counter equals N; the next attempt is allowed until the rail |
| S5 | Lookup counter exactly at multiplier × cap, successes below cap | ON | Gate blocks; `blocked_by="attempt_ceiling"`; skip reason `attempt_ceiling_reached` |
| S6 | Lookup counter at the rail − 1 | ON | Gate allows; the pass takes the counter to the rail |
| S7 | BYOK owner, successes at cap | ON | Gate **blocks** (D7 a); meter `limit` is `None` and `allowed` true |
| S8 | BYOK owner, lookup counter at the rail | ON | Gate blocked by the rail |
| S9 | Team member (not the owner, no keys) calls the meter for a BYOK owner's site | both | `is_byok` true — owner's entitlement |
| S10 | BYOK caller on a non-BYOK owner's shared site | both | `is_byok` false |
| S11 | Imported contacts resolved today | ON vs OFF | Not counted ON; counted OFF |
| S12 | Agent-origin lead resolved today | ON vs OFF | Not counted ON; counted OFF |
| S13 | Candidate-tier match today | ON | Counted (D5 a) |
| S13b | `IdentifiedVisitor` with `resolution_provider` NULL, resolved today | ON | **Counted** (NULL-safe predicate) |
| S13c | `manual` and `form_capture` rows resolved today | ON vs OFF | Not counted ON (D8 a); counted OFF |
| S13d | Row written through the Leadpipe webhook path (`provider="leadpipe"`) | ON | Counted |
| S14 | Success at yesterday 23:59:59 UTC and at today 00:00:00 UTC | ON | Only the second counts |
| S15 | Cooldown pinned to 30: a visitor attempted today is skipped by the recency gate before the budget gate | ON | Recency gate unchanged; the lookup counter does not move |
| S16a | **Per-row Retry loop, cooldown 0.** Call the real per-row resolve endpoint on one no-match visitor until it refuses | ON | Exactly `ceiling` calls reach the provider seams; the next returns `attempt_ceiling_reached`; the seam call count does not rise again |
| S16b | **Bulk reset + resolve loop, cooldown 0.** Repeat reset-and-resolve over a fixed set of no-match visitors | ON | Total gate passes across all rounds `<= ceiling`; a later request returns the rail message |
| S16c | **Agent sweep re-selection.** Run `run_company_resolution_sweep` repeatedly over unresolved agent visits | ON | Provider seam calls stop after `ceiling` gate passes in total |
| S16d | After the rail is reached, delete the site's `resolution_logs` rows the way the three delete paths do | ON | Gate still blocked — the counter survives |
| S16e | Delete the Redis counter key mid-day | ON | Re-seeded from today's distinct-visitor count, not from zero |
| S16f | Redis client patched to raise | ON | Falls back to the distinct-visitor rail; nothing raises; `lookup_rail_degraded` logged |
| S17 | Unknown site id | both | Default cap; not-BYOK; no exception |
| S18 | Site cap 0; site cap NULL | both | 0 ⇒ blocked, `blocked_by="daily_budget"`; NULL ⇒ default cap |
| S19 | Flag flipped ON mid-day when distinct attempts ≥ cap and successes < cap | OFF→ON | Counter seeds at today's distinct attempts; gate reopens for `ceiling − seed` lookups — expected, recorded |
| S20 | Flag flipped OFF mid-day after attempts passed the old cap | ON→OFF | Gate blocks immediately — rollback is safe-direction |
| S21 | Two concurrent sessions each pass the gate one below a limit | ON | Lookups admitted `<= ceiling` exactly; final successes `<= cap + 1`, asserted as the accepted bound |
| S22 | Foreign site id through the meter endpoint | both | 404, no counts |
| S23 | Free prior-signal identification (form capture) when the gate is closed | ON | Still identified (prior signals run before the gate, `identity_resolver.py:606-615`); **not** counted in `used` (D8 a); the lookup counter does not move |
| S24 | Paid success that updates an existing `IdentifiedVisitor` row | ON | `used` unchanged (accepted undercount); the lookup counter rises by one |
| S25 | Email-merge success that writes no new row | ON | `used` unchanged (accepted undercount); the lookup counter rises by one |
| S26 | `run_resolution_for_site` over a site with one resolvable visitor | ON | `resolved >= 1` and no `resolve_visitor_error` log — the gate does not raise inside a sweep |
| S27 | Statement and Redis-command counts on the gate surface | OFF, then ON | OFF: the same statements as before the phase, zero Redis commands, no `user_api_keys` SELECT. ON: no `user_api_keys` SELECT |
| S28 | Flag ON with the cooldown at 0 | ON | `daily_budget_flag_on_with_zero_cooldown` logged once per process |

The earlier S16 ("a retry does not raise `attempts`; the ceiling counts visitors, not calls") pinned the hole as expected behaviour. It is replaced by S16a–S16f.

**How S4, S16a–c and S26 reach the waterfall without a live call (the earlier "MOCK_EXTERNAL_APIS conventions" instruction was wrong — only `hunter.py:42` and `apollo.py:84` have a mock branch, and `tests/conftest.py` does not set it):**

- set a sentinel key for each provider on `settings` inside the test, so the waterfall does not skip the provider for want of a key (with no keys it writes no log row and the test would be vacuous);
- patch each provider call seam to return no-match. The seams are the callables in the provider list at `identity_resolver.py:820-827` and the later tiers; RESEARCH enumerates them and the test carries the list explicitly, with an assertion that the list matches what the waterfall actually builds so a new provider cannot be missed;
- install a guard that fails the test on any real outbound HTTP request (patch `httpx.AsyncClient.send`). Settings load the repo `.env`, which holds real keys; a test that can reach a real provider must never run.

**How S21 gets two sessions.** The `test_db` fixture is a single session (`tests/conftest.py:147-154`). S21 builds its own `async_sessionmaker` on the `test_engine` fixture (`:82`), commits its setup rows so both sessions see them, opens two sessions, and deletes its rows in a `finally`.

---

## Blast Radius

**Risk class: billing / credits (HIGH-RISK).** Evidence pack mandatory. Also touches a trust boundary (owner vs caller BYOK entitlement).

**Created (3 + evidence pack + 1 backlog note):**

- `tests/integration/test_daily_budget_gate.py`
- `tests/unit/test_daily_budget_state.py`
- `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-flag-flip_RUNBOOK_12-10-26.md` (operator steps; written during EXECUTE)
- Evidence pack directory `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/` with the five files named by `vc-risk-evidence-pack`: `risk-gate.json`, `context-snippets.json`, `verification.json`, `review-decision.json`, `adversarial-validation.json`
- `process/general-plans/backlog/daily-budget-gate-residuals_NOTE_13-10-26.md` (multi-process interleaving; UTC day-boundary assumption; lookup-counter seed is a lower bound; flag-conditional copy not edited; `/stats` candidates bug inherited from Phase 2; the two non-goal spend surfaces)

**Modified (8), by region:**

| File | Region owned by Phase 3 |
|---|---|
| `apps/api/config.py` | Two new settings appended after `default_daily_resolution_budget` (`:1499`). No other line |
| `apps/api/services/usage_limits.py` | `:86-89` and `:128-138` (delegation; `_budget_result` at `:116-125` is **not** changed); new `assemble_budget_state`, `daily_budget_state`, `lookups_today`, `reserve_lookup` appended after `check_identify_budget`; body of `budget_population()` (declared extension point on a Phase 2 function); module docstring `:1-6` |
| `apps/api/services/metrics.py` | The `population` branch of `identified_since_by_site` only (adds `budget_countable` and `BUDGET_FREE_PROVIDERS`; declared extension point on a Phase 2 file) |
| `apps/api/services/identity_resolver.py` | `:156-167` only. `:634-636` is not edited |
| `apps/api/routers/visitors.py` | `:1395-1405` only (the `not budget["allowed"]` branch). `:59` and `:391-394` are **no longer** edited |
| `apps/api/routers/visitors_helpers.py` | `:37` (import), `:282-283`, two new entries in `_SKIP_REASON_MESSAGES` (`:293-304`) and one in `_SKIP_REASON_LIMIT_KIND` (`:310-313`) |
| `apps/api/routers/dashboard.py` | `:205-226` (budget fields assembly) + one import |
| `scripts/seed_changelog.py` | One new `_SEED_ENTRIES` item (AC-19), added in a second executor pass after the orchestrator supplies the execution commit hash |

**Flag-conditional copy, not edited (runbook + backlog):** `apps/web/src/components/site-settings-dialog.tsx:472`, `apps/web/src/lib/api.ts:1171-1172`, `apps/api/routers/visitors.py:1408-1414`. No frontend file is in this phase's blast radius.

**Must stay green with no edit:** `tests/integration/test_resolution_budget.py`. Validation read `test_resolver_method_delegates_to_shared_gate` (`:103-112`): it asserts only the boolean result, not the identity of the delegated function. **Zero edits to that file are permitted.** Also unedited: `tests/integration/test_ai_resolution_priority.py`, `tests/integration/test_usage_limits.py`.

**Hard-forbidden:** `apps/api/services/identity_classification.py` (read and import only); `apps/api/services/billing.py` (monthly plan counter); every migration; `apps/api/services/resolution_runner.py`, `apps/api/tasks/resolution_tasks.py`, `apps/api/services/agent_company_resolution.py`, `apps/api/services/promotion_sweep_runner.py`, `apps/api/services/leadpipe_webhook.py` (writers are not changed — the gate they call is); `apps/api/services/visitor_aggregator.py`, `apps/api/services/company_resolver.py`, `apps/api/services/enricher.py` (D-7 non-goals); deleting or renaming `get_resolution_attempts_today`.

---

## Touchpoints

- Read-only: `services/resolution_runner.py`, `tasks/resolution_tasks.py`, `services/agent_company_resolution.py`, `services/promotion_sweep_runner.py`, `services/leadpipe_webhook.py`, `services/celery_app.py`, `jobs/scheduler.py`, `services/contact_importer.py` (`IMPORT_PROVIDER`), `services/identity_classification.py:74-79` (`OWNED_FREE_PROVIDERS`), `services/redis_client.py:19` (`get_redis`), `models/visitor.py:214,257-264,270-281`, `services/billing.py:117-170`, `tests/conftest.py`, `scripts/e2e-disposable.sh`, `tests/e2e_disposable/`.
- Written: the files in Blast Radius.
- Context: `process/context/all-context.md` (§Business Guardrails 2, §Open Questions — `.env` points at production), `process/context/tests/all-tests.md`.

## Public Contracts

- **Flag OFF (the shipped state): nothing changes.** Meter values, gate decisions, skip reasons, messages, response shapes, statement counts and Redis usage are identical to today.
- **Flag ON:** the meter counts the `budget_countable` population; the gate allows while successes are below the cap and lookups are below the rail; a new `skip_reason` value `attempt_ceiling_reached` can appear; `limit_kind` stays `daily_budget`; two limit messages lose their BYOK sentence (D-4); one new Redis key per site per day.
- **Unchanged in both states:** daily cap values; monthly plan limit and counter; resolution waivers; the recency gate; who is emailable; tenant scoping; response keys of `/visitors/{site_id}/stats`, `/dashboard/overview` and `/visitors/{site_id}/resolve`.
- **Additive:** three extra keys in the internal budget dict (not exposed by any response model).

## Security Notes (STRIDE pass on the changed flow)

| Threat | Where | Mitigation in this plan |
|---|---|---|
| Elevation of privilege — a team member with BYOK keys lifts another owner's cap | `daily_budget_state` owner argument | Owner id only; S9/S10 fixtures; scan test that no caller passes `user.id` |
| Tampering / abuse — Retry, reset + resolve or the agent sweep re-burning credits on the same visitors | `routers/visitors.py:923-926`, `:1407-1419`; `agent_company_resolution.py:110-116` | The lookup rail counts every gate pass in a counter that log deletion cannot lower (D-2b); S16a–S16d. **The earlier claim that the ceiling "counts immutable `resolution_logs`" was false on both counts**: it counted distinct visitors, and the logs are deletable |
| Denial of service on Beam's provider budget — no-match floods, including from BYOK owners | Resolver gate | The rail applies to every owner and the gate ignores BYOK (D7 a); S5, S7, S8 |
| Tampering — the rail's own store | Redis day key | Seeded from the database when absent (S16e); Redis failure degrades to the distinct-visitor rail, never to open (S16f) |
| Information disclosure — counts for a foreign site | Meter endpoints | Existing `_verify_site_access` 404; S22 |
| Repudiation | Flag flip | Runbook records who flipped it and when; `resolution_gate_blocked` log carries site id and `blocked_by` only (no PII) |

**Residual, stated plainly:** with Redis down, the rail is the distinct-visitor count again and the three loops reopen for as long as the outage lasts. With the flag ON and D6 = (b) the request rate on the two resolve endpoints is still unlimited (that is option (c)); the rail caps the total, not the speed.

---

## Implementation Checklist

### Step A — Preconditions

- [ ] A1. Confirm Step 0 is recorded in the umbrella: seven dated founder answers (D1, D2, D3, D5, D6, D7, D8). **Stop if any "Confirmed" cell is empty; do not fill it.** If any answer differs from the provisional default, stop and route to PLAN-SUPPLEMENT before writing code.
- [ ] A2. Run `git status --short` on every file in Blast Radius; if any is dirty from other work, stop and report BLOCKED (no stash, checkout or reset). Re-anchor lines from the Phase 2 Forward Preview. Record `git rev-parse HEAD` as `PHASE3_BASE_SHA`.
- [ ] A3. RESEARCH facts to record: (a) the full list of provider call seams the waterfall builds (D-8); (b) whether the promotion sweep's `resolve()` call reaches the paid gate (it passes no `deterministic_only`, `promotion_sweep_runner.py:117`); (c) whether `IdentifiedVisitor.resolution_provider` for imports is always `IMPORT_PROVIDER`. Already closed by validation and not re-opened: the BYOK key path (waterfall uses Beam's keys only); the frontend renders an unknown skip reason from `message`; `test_resolver_method_delegates_to_shared_gate` asserts only the boolean.
- [ ] A4. **Gate G3-0 (dry run) on the unmodified tree, before any product edit.** `scripts/e2e-disposable.sh` has only ever run `tests/e2e_disposable/`. If it cannot run an integration file, stop and report; do not fall back to `:5433` on your own.
- [ ] A5. Create `harness/risk-gate.json` (manual-first; schema from `vc-risk-evidence-pack`; approver = the founder; `mustStopBeforeFinalize: true`) **before** any product edit.
- [ ] A6. Record baselines: full unit and integration lane counts.

### Step B — Flag-OFF equivalence first

- [ ] B1. Add the two settings to `config.py` (D-1).
- [ ] B2. Write `tests/unit/test_daily_budget_state.py` for `assemble_budget_state` (pure): every cell of the D-2 table, `attempts=None`, cap 0, cap None, BYOK, rail boundaries, `blocked_by` precedence; the cooldown warning (S28); `lookups_today` / `reserve_lookup` with `get_redis` **mocked** (the unit lane must not need a Redis server) including the seed, the increment and the failure fallback.
- [ ] B3. Add `assemble_budget_state`, `daily_budget_state`, `lookups_today` and `reserve_lookup` to `usage_limits.py`; make `check_identify_budget` and `check_resolution_attempt_budget` delegate. Do not change `_budget_result`.
- [ ] B4. Run G3-1, G3-2 (flag OFF). `tests/integration/test_resolution_budget.py` and the Phase 2 value snapshot green with no edit to either.

### Step C — Switch call sites (still flag OFF)

- [ ] C1. `services/identity_resolver.py:156-167` (D-3), including the `resolution_gate_blocked` log.
- [ ] C2. `routers/visitors.py:1395-1405` only (D-3, D-4). Keep `check_identify_budget` imported and called at `:394` and `:1394`.
- [ ] C3. `routers/dashboard.py:205-226`.
- [ ] C4. `routers/visitors_helpers.py:282-283` and the dict entries (D-4).
- [ ] C5. Run G3-2 and G3-3 (flag OFF). Green.

### Step D — Flag-ON behaviour

- [ ] D1. Add the `budget_countable` population to `metrics.py` (D-5); make `budget_population()` consult the flag.
- [ ] D2. Write `tests/integration/test_daily_budget_gate.py` (marker `integration`), reusing the Phase 2 fixture builder. Scenarios S1–S28. Every test pins the flag and the cooldown on `settings` and restores them. S4, S16a–c and S26 follow the three rules under D-8 (sentinel keys, patched seams, no-real-HTTP guard). S21 uses its own session factory (D-8).
- [ ] D3. Add a scan test (in the unit file): every call to `daily_budget_state` or `check_identify_budget` under `apps/api/` passes an owner expression (`site.user_id`, or omits the argument), never `user.id`.
- [ ] D4. Run G3-4 on the disposable stack (flag-ON and flag-OFF cases in one run, `-rs`, 0 skipped). Green.

### Step E — Evidence, changelog, close

- [ ] E1. Fill `context-snippets.json` (every call site in D-3 and the six writers, with file and line) and `verification.json` (exact commands and outputs for G3-0 to G3-12, per-scenario row counts and counter values, at least one failing-boundary case).
- [ ] E2. Spawn an independent adversarial review told to refute each of: "with the flag ON, paid lookups per site per day cannot exceed multiplier × cap, at any cooldown, through any of the six writers, after log deletion"; "flag OFF is identical to pre-phase behaviour, including statement counts and Redis usage"; "a BYOK owner cannot spend more of Beam's keys than a non-BYOK owner". Record in `adversarial-validation.json`.
- [ ] E3. Write `phase-3-flag-flip_RUNBOOK_12-10-26.md` (contents below).
- [ ] E4. **First pass ends here.** Report "ready to commit" and stop. The executor does not commit, stash, rebase or checkout. The orchestrator spawns `vc-git-manager` for the execution commit and supplies its short hash.
- [ ] E5. **Second pass, after the hash exists.** Add the changelog seed entry to `scripts/seed_changelog.py` with that hash as `source_ref`: customer-facing wording for "the daily identification limit now counts successful identifications" and the renames. **Do not run the seed script** — it writes to whatever `DATABASE_URL` resolves to, and the repo `.env` points at production. Running it is an operator step in the runbook.
- [ ] E6. Run G3-5 to G3-9. Write the residuals backlog note. Present `review-decision.json` to the founder for sign-off. **Do not report DONE until all five `harness/` files exist; if the pack is incomplete, say so explicitly.**
- [ ] E7. Phase report; program closeout notes for the umbrella.

**Runbook contents (E3) — operator steps, never agent steps:**

1. **Stop unless `RESOLUTION_RETRY_COOLDOWN_DAYS` is 30 in production.** Check the Railway variable. If it is 0 or unset, set it to 30 and redeploy first. Do not flip the flag while it is 0. (The rail holds at any cooldown, and the code logs `daily_budget_flag_on_with_zero_cooldown` if this step is skipped — treat that log line as an incident.)
2. Run `SHOW timezone;` on the production database. Stop unless it is UTC.
3. Record the three pre-flip measurements from Step 0 (attempts-cap days, no-match rate, repeat rate). Decide the multiplier from them.
4. Confirm the legacy and concurrent state: is a Celery worker running on Railway (writer 2)?
5. Set `DAILY_BUDGET_COUNTS_SUCCESSES_ENABLED=true`. Record who and when.
6. Watch for `resolution_gate_blocked` (with `blocked_by`), `lookup_rail_degraded` and `resolve_visitor_error`. A sweep that resolves nothing for an hour after the flip is a rollback trigger.
7. Copy to update once the flag is ON: `site-settings-dialog.tsx:472` ("lookups/day"), the `api.ts:1171-1172` comment, the `visitors.py:1408-1414` comment.
8. Run `scripts/seed_changelog.py` with `DATABASE_URL` set deliberately.
9. Not covered by this flag: ipinfo lookups in the hourly aggregator and tier-1 enrichment after each success (D-7).
10. Rollback: set the flag to false. Immediate at the next gate read. No data repair. The Redis day keys expire on their own.

---

## Acceptance Criteria

| SPEC AC | What this phase delivers | proven by | strategy |
|---|---|---|---|
| AC-12 | Meter and gate both count successes; both boundary fixtures; meter value equals gate count | G3-4 (S1, S2, S3) | Hybrid (real PG + Redis, flag ON) |
| AC-13 | A no-match lookup does not raise budget used; recency rule unchanged | G3-4 (S4, S15) | Hybrid (real PG + Redis, flag ON) |
| AC-15 | Population rule for "identified today" stated and tested | G3-4 (S11, S12, S13, S13b, S13c, S13d); literal digest parity is erratum E7 | Hybrid |
| AC-16 | Outreach guard untouched | G3-7 | Fully-Automated |
| AC-17 | Cap values, waivers and recency rule unchanged; flag OFF identical; only the counting basis moves | G3-2 (`test_resolution_budget.py` unedited), G3-4 (S17, S18, S27) | Hybrid |
| AC-18 | Lanes at or above baseline | G3-5, G3-6 | Fully-Automated / Hybrid |
| AC-19 | Changelog entry recorded; no in-product note | G3-8 review of the seed entry | Agent-Probe (review-only) |
| R-1 (SPEC open risk) | Paid lookups per site per day are bounded with the flag ON, at cooldown 0, through every repeat-lookup loop, and after log deletion | G3-10 (S5, S6, S8, S16a–S16f, S21) | Hybrid |

- SPEC AC-13 and AC-17 mention "per-provider budget caps". None exist for the identity waterfall (erratum E2), so there is nothing to assert for that clause; the lookup rail (R-1 row) is what replaces it.
- **AC-12 holds for `used` on every site, and for `limit` on every site except those of BYOK owners**, where the meter says "unlimited" and the gate applies the cap (D7 a). That mismatch exists today and is a founder decision, not an oversight.
- SPEC marks AC-12/13 "Fully-Automated". They are deterministic but need live Postgres and Redis, so this plan tags them **Hybrid** with the precondition named — the high-risk minimum tier.

---

## Test Gates

Run from the repo root. Never rely on `.env`. One pytest process at a time. `PIN` means this exact inline prefix: `DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15"`. Precondition for every `PIN` gate: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both ports.

**G3-2 and G3-3 depend on files Phase 2 creates** — `tests/integration/test_metrics_value_snapshot.py`, `tests/integration/test_metrics_tenant_isolation.py` and `apps/api/services/metrics.py` do not exist until Phase 2 is ✅ VERIFIED. Those two gates are conditional on that, and their file names are taken from the Phase 2 report's Forward Preview if Phase 2 renamed anything.

| ID | Command | Tier | What it proves | What it does NOT prove |
|---|---|---|---|---|
| G3-0 | `./scripts/e2e-disposable.sh budget-dry -- .venv/bin/python3.11 -m pytest tests/integration/test_resolution_budget.py -q` on the unmodified tree — expect all passed, 0 skipped; precondition: Docker daemon up, fewer than 2 `e2e-*` lanes running | Hybrid | The disposable stack can run an integration file at all | That the full lane fits on it |
| G3-1 | `.venv/bin/python3.11 -m pytest tests/unit/test_daily_budget_state.py -q` | Fully-Automated | The pure state table in both flag states; rail helpers with Redis mocked; owner-not-caller scan | Any database or real-Redis behaviour |
| G3-2 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_resolution_budget.py tests/integration/test_usage_limits.py tests/integration/test_metrics_value_snapshot.py -q`, and `git diff --exit-code "$PHASE3_BASE_SHA" -- tests/integration/test_resolution_budget.py` exits 0 | Hybrid (conditional on Phase 2) | Flag OFF is identical to before | Flag ON |
| G3-3 | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_dashboard_overview.py tests/integration/test_metrics_tenant_isolation.py tests/integration/test_ai_resolution_priority.py tests/test_resolve_skip_messages.py -q` | Hybrid (conditional on Phase 2) | Call-site switch changed nothing with the flag OFF; the `check_identify_budget` monkeypatch still bites; isolation holds | Flag ON |
| G3-4 | `./scripts/e2e-disposable.sh budget-gate -- .venv/bin/python3.11 -m pytest tests/integration/test_daily_budget_gate.py tests/integration/test_resolution_budget.py -q -rs` — 0 skipped; output lists the flag-ON test ids | Hybrid — disposable Postgres **and** Redis on ephemeral ports; the script refuses non-local DSNs and tears down unconditionally | S1–S28 with the flag ON and OFF against real infra; peer-proof (no shared test DB) | Production data shapes; real provider responses; behaviour across Railway replicas |
| G3-5 | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | Fully-Automated | Unit lane at or above baseline | — |
| G3-6 | `./scripts/e2e-disposable.sh budget-full -- .venv/bin/python3.11 -m pytest tests/ -m integration -q`; fallback **only** if G3-0 failed for an infrastructure reason: `PIN .venv/bin/python3.11 -m pytest tests/ -m integration -q` | Hybrid | Integration lane at or above baseline | Schema is built by `create_all`, not alembic |
| G3-7 | `git diff --exit-code "$PHASE3_BASE_SHA" -- apps/api/services/identity_classification.py && .venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | Fully-Automated | Outreach guard file byte-identical and behaving | That no other outreach call site changed (covered by the lanes) |
| G3-8 | Reviewer reads the `scripts/seed_changelog.py` entry and the runbook against SPEC OQ-4 | Agent-Probe | Changelog wording is accurate and customer-facing; no in-product note was added | That the entry is live (operator step) |
| G3-9 | Operator: with the flag ON on a **local** site, click Identify past the rail and confirm the new message | Agent-Probe / manual | The message reaches the UI | Blocked for Playwright by the Clerk auth-harness gap; manual instead |
| G3-10 | The S5, S6, S8, S16a–S16f and S21 tests in `tests/integration/test_daily_budget_gate.py`, run by G3-4 | Hybrid | A repeated lookup on the same visitor is bounded with the flag ON: Retry loop, reset + resolve loop and agent-sweep re-selection each stop at the rail with the cooldown at 0; the bound survives log deletion | Request *rate* (D6 c); behaviour during a Redis outage beyond the fallback |
| G3-11 | The S26 test in the same file, run by G3-4 | Hybrid | A sweep resolves with the flag ON rather than swallowing a raised gate | Scheduler start-up (lifespan is not run by `ASGITransport`) |
| G3-12 | The S27 test in the same file, run by G3-4 | Hybrid | The flag-OFF gate surface issues no extra statement, no Redis command and no `user_api_keys` SELECT per `resolve()` | Latency |

**High-risk class table**

| Area | High-risk class | Minimum tier | Gap rationale if known-gap accepted |
|---|---|---|---|
| Daily budget gate basis | billing / credits | Hybrid (G3-4, flag ON, real PG + Redis) | — |
| Lookup rail | billing / credits | Hybrid (G3-10, real Redis) | — |
| Owner vs caller BYOK entitlement | permission / trust boundary | Hybrid (G3-4 S9, S10) + scan (G3-1) | — |
| Concurrent writers overshoot | billing / credits | Hybrid (S21, two sessions) | Multi-replica and Celery-vs-APScheduler interleaving is **not** reproduced — recorded as a residual with a backlog stub; the gate stays CONDITIONAL on that scenario only |

**Flag-OFF-only evidence is vacuous.** This repository has shipped two silent no-ops that survived green flag-OFF gates (ip-org G8/G10; the icp_fit bulk write). G3-4 must execute the flag-ON path against real infrastructure, and EVL must confirm from the `-rs` output that the flag-ON tests ran. A run with any skipped test in `test_daily_budget_gate.py` is a failed gate.

**Known-Gap handling.** Three residuals, each recorded in the residuals backlog note and each keeping only its own scenario CONDITIONAL: (1) multi-process writer interleaving; (2) authenticated-browser proof of the rail message; (3) the UTC day-boundary assumption (operator `SHOW timezone` check). None is the sole proof of any acceptance criterion.

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| G3-0 disposable stack dry run | Hybrid | AC-18 (infrastructure precondition) |
| G3-1 pure budget-state table + rail helpers + owner scan | Fully-Automated | AC-12 (logic), AC-17 |
| G3-2 flag-OFF equivalence (`test_resolution_budget.py` unedited + value snapshot) | Hybrid | AC-17, AC-9 (regression) |
| G3-3 call-site switch, flag OFF | Hybrid | AC-11, AC-17 |
| G3-4 S1–S3 meter equals gate at both boundaries, flag ON | Hybrid | AC-12 |
| G3-4 S4, S15 no-match does not consume budget; recency unchanged | Hybrid | AC-13 |
| G3-4 S9, S10 owner entitlement | Hybrid | AC-11 |
| G3-4 S11–S13d, S23–S25 population rule and accepted undercounts | Hybrid | AC-15 |
| G3-5 / G3-6 full lanes | Fully-Automated / Hybrid | AC-18 |
| G3-7 guard file diff + guard tests | Fully-Automated | AC-16 |
| G3-8 changelog entry review | Agent-Probe | AC-19 |
| G3-9 rail message manual check | Agent-Probe | Decision D3 |
| G3-10 lookup rail: S5–S8, S16a–S16f, S21 | Hybrid | SPEC risk R-1 (decisions D1, D6, D7) |
| G3-11 sweep resolves with the flag ON (S26) | Hybrid | AC-12 (non-vacuity) |
| G3-12 flag-OFF statement and Redis-command counts (S27) | Hybrid | AC-17 |

## Test Infra Improvement Notes

- No test today drives two concurrent resolver sessions; S21 is the first. If it proves flaky, keep it as a bounded-assertion test rather than deleting it.
- `tests/conftest.py` pins the cooldown with `setdefault`; an exported developer value silently overrides it. Consider a hard pin in a later infra pass.
- `scripts/e2e-disposable.sh` was built for `tests/e2e_disposable/`; using it for an integration file is new. G3-0 is the dry run.
- The lifespan / scheduler path is not exercised by `ASGITransport`; writers 1, 5 and 6 are therefore covered at the function level only.
- No shared helper exists for "patch every identity provider to no-match and forbid real HTTP". S4 builds the first; keep it importable.
- The unit lane assumes no local Redis; any unit test of the rail helpers must mock `get_redis`.

---

## Exit Gate

```bash
# Flag-ON and flag-OFF gate behaviour on disposable Postgres + Redis
./scripts/e2e-disposable.sh budget-gate -- .venv/bin/python3.11 -m pytest tests/integration/test_daily_budget_gate.py tests/integration/test_resolution_budget.py -q -rs
# Expected: all pass, 0 skipped; output shows the flag-ON scenarios executed

# Pure state table + rail helpers + owner scan
.venv/bin/python3.11 -m pytest tests/unit/test_daily_budget_state.py -q
# Expected: all pass
```

- All five evidence-pack files exist; `review-decision.json` signed by the founder.
- `daily_budget_counts_successes_enabled` defaults to `False` in `config.py`; no deployment env sets it.
- Runbook written; changelog seed entry present and **not executed**.
- Phase report written; execution changes committed by the orchestrator.

**What green proves:** with the flag ON, on real Postgres and Redis, the meter and the gate count the same successes, no-match lookups do not consume the budget, and paid lookups stop at the rail even when the same visitors are retried; with the flag OFF, behaviour is as before. **What it does not prove:** behaviour in production (the flag is OFF there), the real-world rate at which sites hit the rail, multi-replica interleaving, or anything about the two spend surfaces in D-7.

## Rollback

1. **Flag ON in production and something is wrong:** set `DAILY_BUDGET_COUNTS_SUCCESSES_ENABLED=false`. Effect is immediate at the next gate read; the attempts gate resumes (S20). No data repair: this phase writes no new rows or columns, and the Redis day keys expire on their own.
2. **Code defect with the flag OFF:** `git revert` the Phase 3 execution commit. Phases 1 and 2 are unaffected (`budget_population()` returns to its Phase 2 body).
3. The cooldown env change is independent; reverting it is setting `RESOLUTION_RETRY_COOLDOWN_DAYS=0`.

## Blockers That Would Justify BLOCKED Status

- Step 0 not passed (the expected state today).
- The founder's answer to D2, D5 or D8 needs a schema change (for example a stored "counts toward budget" marker, or separating Leadpipe webhook rows from Leadpipe pulls) — returns to SPEC as a gap, per the SPEC's own Out-of-Scope rule.
- G3-0 fails, or G3-4 cannot run because the Docker daemon is down (ports absent, not merely CLI off PATH). Restart is a user action; use the native Postgres + Redis fallback recipe only with both URLs pinned and never the dev database.
- A flag-ON test cannot be written without a path to a real provider (D-8 rules cannot be met).
- Any file in the blast radius is dirty from another session.

---

## Phase Loop Progress

Orchestrator reads this before deciding which subagent to spawn next. The canonical 7-step inner loop `R → I → P → PVL → E → EVL → UP` SKIPS SPEC.

- [ ] 0. ENTRY GATE — founder confirmed D1, D2, D3, D5, D6, D7 and D8 explicitly; answers recorded and dated in the umbrella. Until ticked: **Dependency-BLOCKED** for step 5 (steps 1–4 may proceed)
- [ ] 1. RESEARCH — research-agent: Phase 2 report read in full; provider seam list, promotion-sweep gate reach and import-provider facts recorded
- [ ] 2. INNOVATE — innovate-agent: confirm or revise the `surface` seam and the lookup rail against the founder's Step 0 answers
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: this plan updated to the confirmed decisions; Inner Loop Refresh Note written
- [ ] 4. PVL — vc-validate-agent: full V1-V7 with the high-risk pack requirement; validate-contract written per `.claude/skills/vc-validate-findings/references/example-validate-output.md`
- [ ] 5. EXECUTE — two passes (changelog entry after the orchestrator's commit); flag-OFF equivalence green before flag-ON work; evidence pack produced
- [ ] 6. EVL — vc-tester re-runs the contract gates independently and confirms the flag-ON tests executed; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, context docs updated (new flag, runbook), commit done

**Validate-contract required before execute.** If step 4 (PVL) is unchecked or `## Validate Contract` reads "(placeholder — vc-validate-agent writes this section before EXECUTE)", the orchestrator must spawn vc-validate-agent first. A partial contract missing Plan updates applied / Execute-agent instructions / Test gates / High-risk pack is treated as a placeholder. A contract whose gate is BLOCKED or first-pass CONDITIONAL does not license EXECUTE. **Step 0 is additional to, not a substitute for, the contract.** Under a standing /goal or Autopilot, Step 0 is a hard stop: no agent may tick it.

---

## Resume and Execution Handoff

- Selected plan file path: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-daily-gate-successes_PLAN_12-10-26.md`
- Last completed step: not started; Step 0 open (seven decisions, none confirmed). Outer PVL pass 1 on 13-10-26 returned `Gate: BLOCKED` (1 FAIL, 10 CONCERN). PVL supplement cycle 1 was applied to the plan body on 13-10-26; the contract below is the pass-1 contract and is rewritten by the next validation.
- Validate-contract status: written 13-10-26, BLOCKED; re-validation from V1 pending
- Supporting context loaded at plan time: `process/context/all-context.md`, `process/context/tests/all-tests.md`, the SPEC, the Decision Summary, the Phase 1 and Phase 2 plans, `.claude/skills/vc-risk-evidence-pack/SKILL.md` (artifact names only)
- Next step for a fresh agent: check Step 0 in the umbrella. If open, the only valid work is steps 1–4 and presenting the seven decisions to the founder. After Step 0 and a passing contract, the user says ENTER EXECUTE MODE with this exact plan path.
- Order rule a resumed executor must not break: **flag-OFF equivalence (Steps B–C) green before any flag-ON code (Step D).**
- Validators: `node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs <this file>` and `node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs <this file>`

---

## Validate Contract

Status: BLOCKED
Date: 13-10-26
date: 2026-10-13
generated-by: outer-pvl
Gate: BLOCKED — 1 unresolved FAIL (V-F1: the attempt ceiling is not a bound on paid lookups) plus 10 CONCERNs. First pass; no supplement cycle has run. Not accepted by anyone. Do not route to EXECUTE.

**TL;DR:** The plan's entry gate (Step 0), flag-OFF design, evidence pack, rollback and file partition hold up. The spend rail does not: the ceiling counts distinct visitors, so re-running the same visitors costs nothing against it, and the plan's own scenario S16 pins that as expected. D1 asks the founder to sign "worst case = 3× today's" and that statement is false in code. Fix the rail (or its claim) in a plan supplement, then re-validate from V1.

Method note: this validator has no Agent tool. Layer 1 (4 dimensions) and Layer 2 (per-section) were run by one agent, sequentially, by reading code. No test suite, DB, Docker, alembic or provider call was run. A separate adversarial verifier ran in parallel and its result is not merged here.

### Parallel strategy

Parallel strategy: sequential
Rationale: 4/7 signals (S2 billing surface, S4 phase program, S6 high-risk class, S7 8 files). Score says HIGH, but the edits share `usage_limits.py` and one invariant (flag-OFF equivalence before flag-ON code), so EXECUTE is one vc-execute-agent (opus), then one vc-tester (opus) for EVL. One pytest process at a time on this machine.

### V1 pre-check

- `validate-plan-artifact.mjs` and `validate-phase-stub.mjs`: 0 failures, 0 warnings.
- No prior contract, no Inner Loop Refresh Note, no `results.tsv` — first pass.
- Umbrella carries `## Stable Program Goal` → BRANCH B; no autonomous goal block section is written to this phase plan (the umbrella's goal governs).
- Paths that do not resolve yet (expected, Phase 2 creates them): `apps/api/services/metrics.py`, `tests/integration/test_metrics_value_snapshot.py`, `tests/integration/test_metrics_tenant_isolation.py`. Gates G3-2 and G3-3 cannot run until Phase 2 is verified.
- Umbrella `## Pre-PVL Conflict Resolution` is still a placeholder; it has no `Action:` items, so nothing is incomplete.

### Dimension findings

- Infra fit: CONCERN — the disposable-stack command is sound on reading but has never been used for an integration file; needs a dry-run step (V-C8).
- Test coverage: FAIL — no test proves the ceiling stops the reset / Retry loop; S16 asserts the opposite (V-F1). The flag-ON gate itself is designed non-vacuously (S4 drives the real `resolve()`, 0 skipped required).
- Breaking changes: CONCERN — an existing test patches a name the plan stops calling (V-C4); the D2 predicate drops NULL-provider rows (V-C2).
- Security surface: FAIL — spend bound is not real (V-F1); BYOK owners spend Beam's keys with no success cap under the flag (V-C1).
- Step 0 entry gate: PASS — explicit, dated, founder-only, "go" excluded, repeated in A1, Phase Loop Progress step 0 and the umbrella hard stops. Needs two more rows (V-C1, V-C3).
- D-1 flag and setting: PASS — names free in `config.py`; default `False`; read at call time.
- D-2 `daily_budget_state`: CONCERN — `attempts=None` undefined for the Overview path; NULL-provider predicate; `_budget_result` is shared by three other meters and must not change.
- D-3 call sites: CONCERN — V-C4; the `blocked_by` log field needs an edit outside the owned region `:156-167` (V-C7).
- D-4 skip reason: PASS — frontend types `skip_reason` as a plain string (`apps/web/src/lib/api.ts:1178`), `LimitKind` already contains `daily_budget` (`api-types.ts:1146`), and only `monthly_plan` opens the upgrade modal (`visitors/page.tsx:297-298`). No frontend file needed.
- D-5 writers and overshoot: FAIL — V-F1.
- D-6 scenarios: CONCERN — missing scenarios listed under V-F1, V-C2, V-C3, V-C6.
- Blast radius vs registry: PASS — every edit region matches `phase-blast-radius-registry.md`; forbidden files untouched.
- Implementation checklist: CONCERN — E4 tells the executor to commit (V-C9); S4's patching instruction is wrong on a fact (V-C5).
- Test gates: CONCERN — G3-3 and G3-7 are not exact commands; rewritten below.
- Evidence pack and rollback: PASS — five artifacts named, risk-gate first (A4), rollback is flag OFF with no data repair, flag flip and cooldown restore are separate operator steps, pre-flip measurement is an operator task.

Totals: 1 FAIL finding (surfacing in 3 rows) / 10 CONCERNs / 5 PASS rows → Net Gate: BLOCKED.

### Findings (with evidence)

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| V-F1 | FAIL | The attempt ceiling does not bound paid lookups. `attempts` is a count of DISTINCT visitors with a log row today, so a second, tenth or hundredth lookup on the same visitor does not move it. Three loops re-run the paid waterfall on the same visitors: (a) per-row Retry resets `unresolvable` to `anonymous` and passes `force_retry`, which skips the recency gate at any cooldown value; (b) bulk reset + resolve, which is unguarded while the cooldown is 0 — the shipped default; (c) the agent sweep, which re-selects every agent visit whose `resolved_company_id` is still NULL on every run and has no status check. Neither resolve endpoint has a rate limit. Today these loops stop once distinct attempts reach 1 × cap, which a normal sweep reaches. With the flag ON they stay open until successes reach the cap or distinct attempts reach 3 × cap. The plan states the reverse in four places: D1 ("worst-case provider spend … 3× today's"), the STRIDE row ("Attempt ceiling counts immutable `resolution_logs`; S16"), AC row R-1, and E2's refutation target. S16 pins the hole as expected behaviour ("a retry does not raise `attempts`"). Also, `resolution_logs` are not immutable: three code paths delete rows, so the counter can go down | `apps/api/services/usage_limits.py:69-83`; `apps/api/routers/visitors.py:924-926`, `:972` (`force_retry=is_retry`), `:1407-1419`; `apps/api/services/identity_resolver.py:169-172`, `:627-636`; `apps/api/config.py:1505`; `apps/api/services/agent_company_resolution.py:110-116`, `:131-133`; no `@limiter.limit` on `routers/visitors.py:889` or `:1374`; deletions at `apps/api/services/visitor_aggregator.py:426-432`, `apps/api/routers/visitors.py:452-472`, `apps/api/services/proxy_ptr_sweep.py:241` |
| V-C1 | CONCERN | BYOK fact verified (closes checklist A3a): the identity waterfall never reads a per-owner key. It reads `settings.*` only, including rb2b, which is in the BYOK set. `UserApiKey` is imported only by `enricher.py`, `ai_reply.py`, `usage_limits.py`, `routers/api_keys.py`. So under the flag a full-BYOK owner gets no success cap and up to 3 × cap distinct attempts on Beam's keys, against 1 × cap today. D4 says only "the ceiling applies"; it does not tell the founder that spend on Beam's keys triples for these owners, and it does not offer the safer option (gate stays BYOK-blind, as today) | `apps/api/services/identity_resolver.py:824-826`, `:1027`; `apps/api/services/usage_limits.py:24-31`, `:86-89` |
| V-C2 | CONCERN | `IdentifiedVisitor.resolution_provider` is nullable. `resolution_provider != 'contact_import'` evaluates to NULL for those rows, so the `budget_countable` population would silently drop every NULL-provider row. Needs a NULL-safe predicate and a fixture | `apps/api/models/visitor.py:214`; plan D-2 "Population (D2)" |
| V-C3 | CONCERN | D2 and D5 do not cover four populations the flag changes: (1) manual identifications (`resolution_provider="manual"`) are free but would consume the paid-lookup gate; (2) free first-party captures write an `IdentifiedVisitor` and no `ResolutionLog`, so today they do not touch the gate and under the flag they do (S23 notes it; no founder row asks it); (3) a re-resolution after reject-candidate updates the existing row and leaves `resolved_at` unchanged, so that paid success never counts; (4) an email-merge returns a success and writes no new row, so it never counts. (3) and (4) are paid successes bounded only by the ceiling | `apps/api/routers/visitors.py:1220-1228`; `apps/api/services/identity_resolver.py:1176-1190`, `:1270-1296`, `:1515-1540`; `models/visitor.py:257-264` |
| V-C4 | CONCERN | `tests/integration/test_ai_resolution_priority.py:214-220` does `monkeypatch.setattr(visitors, "check_identify_budget", …)`. Checklist C2 replaces that call with `daily_budget_state` and edits the import at `:59`. Import removed → `AttributeError`; import kept → the patch is silently bypassed. The file is in no Phase 3 gate except the full lane | that test file; plan D-3 rows 1-2 |
| V-C5 | CONCERN | S4 says to patch providers "under MOCK_EXTERNAL_APIS conventions". Only `hunter.py:42` and `apollo.py:84` have a mock branch; leadpipe, capturify, rb2b, pdl and ipinfo do not, and `tests/conftest.py` does not set `MOCK_EXTERNAL_APIS`. Settings load the repo `.env`, so an incompletely patched S4 could make live billed calls. Separately, with no keys set the waterfall skips every provider and writes no log row, which would make S4 vacuous | `apps/api/services/identity_providers/`; `apps/api/services/identity_resolver.py:824-826`; `tests/conftest.py:18-64` |
| V-C6 | CONCERN | Every sweep wraps `resolve()` in a swallowing `except`. If the flag-ON gate raises (for example a bad `budget_countable` branch), every visitor errors, the sweep logs warnings and resolves nothing — a silent no-op of the class this repo has shipped twice. S1–S23 call the function or `resolve()` directly, so none would catch it at the sweep level | `apps/api/services/resolution_runner.py:171-183`; `apps/api/services/agent_company_resolution.py:160-169` |
| V-C7 | CONCERN | Two spec gaps in D-2/D-3: `assemble_budget_state(…, attempts, ceiling)` has no defined result when the Overview passes no attempts; and the Security Notes promise a `blocked_by` field on the `resolution_budget_exhausted` log, which is emitted at `identity_resolver.py:635`, outside the owned region `:156-167` | plan D-2, D-3, Security Notes |
| V-C8 | CONCERN | `scripts/e2e-disposable.sh <lane> -- <cmd>` exports `DATABASE_URL`, `REDIS_URL` and `E2E_DISPOSABLE=1`; `tests/conftest.py` uses `setdefault`, so the exported URLs win and `create_all` builds the schema in the empty `e2e` database. The command shape parses. It has only ever been used for `tests/e2e_disposable/`, needs the Docker daemon, allows 2 lanes, and three validators share this 8 GB machine. Unproven → dry-run required | `scripts/e2e-disposable.sh:22-31`, `:44-63`, `:104-113`; `tests/conftest.py:24-28` |
| V-C9 | CONCERN | E4 tells the executor to commit and then add the changelog entry carrying that commit's hash. Sub-agents are read-only on git (umbrella Global Constraints). The sequence needs the orchestrator / vc-git-manager between two executor passes | plan E4; umbrella "Global Constraints" |
| V-C10 | CONCERN | Smaller test-design gaps: flag-OFF tests in the new file rely on the ambient flag value (a developer `.env` could set it); S21 needs two committed sessions and the `test_db` fixture is one session; S14 does not exercise the DB-side `now()` default that production rows use (`resolved_at` and `created_at` are `server_default=func.now()` on naive columns, compared with a Python UTC midnight — correct only while the DB session time zone is UTC) | `apps/api/services/usage_limits.py:34-39`; `models/visitor.py:257`, `:281`; `tests/conftest.py:149-154` |

Confirmed sound (no change needed):

- Flag-OFF equivalence by caller: `visitors.py:394` and `:1394` (success meter, BYOK honoured), `dashboard.py:205-226` (hand-assembled, same rule), `identity_resolver.py:156-167` → `:634` (attempts, BYOK ignored), `visitors_helpers.py:282` (attempts). All five reproduce exactly if the delegates keep `_budget_result`'s shape.
- `tests/integration/test_resolution_budget.py` passes unedited: `test_resolver_method_delegates_to_shared_gate` (`:103-112`) asserts only the boolean, not the identity of the delegated function. **No edit to that file is permitted** (closes checklist A3c).
- Team member vs owner: both router call sites pass `site.user_id`; `_verify_site_access` returns the site.
- Unit tests that replace `resolver.check_daily_budget` keep working because the method stays.

### Plan updates applied

None. This validator does not edit plan text. Required updates are in the SUPPLEMENT REQUEST at the end of this section.

### Execute-agent instructions

Binding once the gate is PASS or an accepted CONDITIONAL. EXECUTE is illegal while Status is BLOCKED or Step 0 is open.

| # | Instruction | Trigger |
|---|---|---|
| E-1 | Stop if the umbrella's "Confirmed (founder, date)" column has any empty row. Do not fill it. | Entry |
| E-2 | Run the dry-run gate G3-0 on the unmodified tree before any product edit. If it fails, stop and report; do not fall back to `:5433` on your own. | Before Step B |
| E-3 | Do not change the return shape or logic of `_budget_result`; `check_enrich_budget`, `check_osint_budget` and `check_site_analysis_budget` use it. | Step B3 |
| E-4 | With the flag OFF, `surface="gate"` must not call `is_full_byok` and `surface="meter"` must not query attempts. | Step B3 |
| E-5 | Keep `check_identify_budget` importable from `apps.api.routers.visitors` and keep calling it at `:394` and `:1394`; let the delegate return the extra keys. | Step C2 |
| E-6 | Zero edits to `tests/integration/test_resolution_budget.py`. | Whole phase |
| E-7 | Every flag-ON test sets provider keys and the flag on `settings` inside the test, patches the provider call seams, and installs a guard that fails the test on any real outbound HTTP request. Never run a test that can reach a real provider. | Step D2 |
| E-8 | Every flag-OFF test in the new files pins the flag to `False` explicitly. Every test touching the recency gate pins the cooldown explicitly. | Step D2 |
| E-9 | Read-only git only. Do not commit, stash, rebase or checkout. Report "ready to commit" and stop; the changelog entry is a second pass after the orchestrator supplies the commit hash. | Step E4 |
| E-10 | Never run `scripts/seed_changelog.py`, any alembic command, or any command that reads the repo `.env` database URL. Never set the flag in a deployed environment. | Whole phase |
| E-11 | Do not report DONE until all five `harness/` files exist. `risk-gate.json` names the founder as approver and sets `mustStopBeforeFinalize: true`. `review-decision.json` is signed by the founder, not an agent. If the pack is incomplete, say so explicitly. | Step E |
| E-12 | No PII in the new log field: site id and `blocked_by` only. | Step C1 |

### Test gates

Run from the repo root. One pytest process at a time. `PIN` below means this exact inline prefix:
`DATABASE_URL="postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test" REDIS_URL="redis://localhost:6379/15"`
Precondition for every `PIN` gate: `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` shows both ports.

| criterion id | behavior | strategy | proving test | gap-resolution |
|---|---|---|---|---|
| G3-0 | The disposable stack can run an integration file at all | Hybrid | `./scripts/e2e-disposable.sh budget-dry -- .venv/bin/python3.11 -m pytest tests/integration/test_resolution_budget.py -q` on the unmodified tree — expect 8 passed, 0 skipped; precondition: Docker daemon up, fewer than 2 `e2e-*` lanes running | B |
| G3-1 | Pure state table in both flag states; owner-not-caller scan | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit/test_daily_budget_state.py -q` | B |
| G3-2 | Flag OFF is identical to before | Hybrid | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_resolution_budget.py tests/integration/test_usage_limits.py tests/integration/test_metrics_value_snapshot.py -q` — `git diff --stat tests/integration/test_resolution_budget.py` must be empty | B |
| G3-3 | Call-site switch changed nothing with the flag OFF | Hybrid | `PIN .venv/bin/python3.11 -m pytest tests/integration/test_dashboard_overview.py tests/integration/test_metrics_tenant_isolation.py tests/integration/test_ai_resolution_priority.py tests/test_resolve_skip_messages.py -q` | B |
| G3-4 | Flag-ON and flag-OFF gate behaviour on real Postgres + Redis | Hybrid | `./scripts/e2e-disposable.sh budget-gate -- .venv/bin/python3.11 -m pytest tests/integration/test_daily_budget_gate.py tests/integration/test_resolution_budget.py -q -rs` — 0 skipped; output lists the flag-ON test ids | B |
| G3-5 | Unit lane at or above baseline | Fully-Automated | `.venv/bin/python3.11 -m pytest tests/unit -m unit -q` | A |
| G3-6 | Integration lane at or above baseline | Hybrid | `./scripts/e2e-disposable.sh budget-full -- .venv/bin/python3.11 -m pytest tests/ -m integration -q`; fallback only if G3-0 failed for an infra reason: `PIN .venv/bin/python3.11 -m pytest tests/ -m integration -q` | A |
| G3-7 | Outreach guard untouched | Fully-Automated | `git diff --stat apps/api/services/identity_classification.py` empty, the Phase 1 A0.3 `shasum -a 256` of the `is_emailable_identity` body unchanged, and `.venv/bin/python3.11 -m pytest tests/unit/test_agent_origin_exclusion.py tests/unit/test_identity_classification.py -q` | A |
| G3-8 | Changelog wording accurate; no in-product note | Agent-Probe | Reviewer reads the `scripts/seed_changelog.py` entry and the runbook against SPEC OQ-4 | B |
| G3-9 | Ceiling message reaches the UI | Agent-Probe | Operator, local site, flag ON, clicks Identify past the ceiling | D |
| G3-10 (new, required by V-F1) | A repeated lookup on the same visitor is bounded with the flag ON | Hybrid | New tests in `tests/integration/test_daily_budget_gate.py`, run by G3-4: per-row Retry loop, reset + resolve loop, and agent-sweep re-selection each stop at the bound the supplement defines, with the cooldown pinned to 0 | B |
| G3-11 (new, required by V-C6) | A sweep resolves with the flag ON (not a swallowed error) | Hybrid | New test in the same file, run by G3-4: `run_resolution_for_site` with the flag ON returns `resolved >= 1` and no `resolve_visitor_error` log | B |

Failing stubs (Fully-Automated rows added by this phase):

```
test("should return the D-2 table values for every flag state and surface", () => { throw new Error("NOT IMPLEMENTED — TDD stub: pure state table, both flag states") })
test("should find no caller passing user.id as owner", () => { throw new Error("NOT IMPLEMENTED — TDD stub: owner-not-caller scan") })
```

Legacy line form:
- daily budget gate basis: hybrid: G3-4 + G3-10 + G3-11 (disposable Postgres + Redis, flag ON)
- flag-OFF equivalence: hybrid: G3-2, G3-3 (PIN, `:5433` + `:6379`)
- pure state + owner scan: Fully-automated: G3-1
- lanes: Fully-automated: G3-5 | hybrid: G3-6
- outreach guard: Fully-automated: G3-7
- changelog, UI message: agent-probe: G3-8, G3-9

EVL must confirm from G3-4's output that the flag-ON tests ran. A run with any skipped test in `test_daily_budget_gate.py` is a failed gate.

### What this coverage does NOT prove

- G3-0: that the full lane fits on the disposable stack.
- G3-1: any database behaviour.
- G3-2, G3-3: anything with the flag ON; production data shapes.
- G3-4, G3-10, G3-11: real provider responses; behaviour across Railway replicas; APScheduler-vs-Celery interleaving; the DB-side `now()` day boundary when the DB time zone is not UTC; production volume.
- G3-5, G3-6: anything about the flag-ON path beyond the new files.
- G3-7: that no other outreach call site changed (covered by tests, not by the hash).
- G3-8, G3-9: that the changelog entry is live; that the message renders in an authenticated browser session.

### High-risk pack

Risk class: billing / credits, plus trust boundary (owner vs caller). Pack path: `process/general-plans/active/definitions-registry-metrics-layer_10-10-26/harness/`.

- `risk-gate.json` — before any product edit; approver = founder; `mustStopBeforeFinalize: true`.
- `context-snippets.json` — every call site in D-3 plus the five writers, with file and line.
- `verification.json` — exact commands and outputs for G3-0 to G3-11, including per-scenario row counts; at least one failing-boundary case.
- `adversarial-validation.json` — independent refutation attempts for: "paid lookups per site per day can exceed the stated bound with the flag ON", "flag OFF differs from pre-phase behaviour", "a BYOK owner can spend more of Beam's keys than a non-BYOK owner".
- `review-decision.json` — APPROVE or REJECT, written rationale, founder signature, ISO date.

Rollback: set the flag false; no data repair. Operator steps, never agent steps: flag flip, cooldown restore, changelog seed run, pre-flip production measurement.

### Backlog artifacts to create during durable capture

- Multi-replica and Celery-vs-APScheduler interleaving of the gate (already named in the plan).
- Authenticated-browser proof of the ceiling message (existing Clerk auth-harness stub).
- Day-boundary assumption: counts compare a Python UTC midnight with DB-side `now()` on naive columns.
- `resolution_logs` deletions (IP-change revive, per-visitor erasure, proxy PTR sweep) lower the attempt count.

### Open gaps

- V-F1 (FAIL) — unresolved; blocks the gate.
- V-C1 to V-C10 — unresolved CONCERNs; see SUPPLEMENT REQUEST.
- Step 0 (founder decisions D1–D5, plus the two rows requested below) — open. This is an EXECUTE entry condition, not a validate FAIL.
- Phase 2 not yet verified; three gate files do not exist yet.

### Accepted by

Accepted by: nobody. Gate is BLOCKED; no concern has been accepted by the user, the orchestrator or this validator.

### SUPPLEMENT REQUEST

- Gap 1: Section design-(locked,-subject-to-step-0) | Concern: V-F1 — the ceiling counts distinct visitors, so repeat lookups on the same visitor are unbounded; D1, the STRIDE row, AC row R-1, S16 and E2 state the opposite | Severity: FAIL | Suggested addition: redefine the rail so it bounds lookups (for example a second ceiling on today's `resolution_logs` row count, or make the flag-ON gate refuse a visitor already attempted today), correct the four false statements, replace S16 with tests that the Retry loop, the reset + resolve loop and the agent-sweep re-selection each stop at the bound with the cooldown at 0, and restate D1's worst case in lookups per site per day.
- Gap 2: Section step-0-—-hard-entry-gate-(founder-confirmation) | Concern: V-C1 — BYOK owners spend Beam's keys; D4 hides the 3× increase and the missing success cap | Severity: CONCERN | Suggested addition: record the verified fact in the BYOK finding, and reword D4 to offer "gate ignores BYOK, as today" beside the current default, with the spend effect of each.
- Gap 3: Section step-0-—-hard-entry-gate-(founder-confirmation) | Concern: V-C3 — manual identifications, free first-party captures, re-resolution upserts and email-merges are not covered by D2 or D5 | Severity: CONCERN | Suggested addition: add a founder row for "do free and manual identifications consume the paid-lookup gate?" and state how upsert and merge successes are counted, with one scenario each.
- Gap 4: Section design-(locked,-subject-to-step-0) | Concern: V-C2 — the import exclusion drops NULL-provider rows | Severity: CONCERN | Suggested addition: specify a NULL-safe predicate for `budget_countable` and add a NULL-provider fixture that must be counted.
- Gap 5: Section design-(locked,-subject-to-step-0) | Concern: V-C4 — an existing test patches `visitors.check_identify_budget` | Severity: CONCERN | Suggested addition: keep the two `visitors.py` call sites on the `check_identify_budget` delegate, and add `tests/integration/test_ai_resolution_priority.py` to G3-3.
- Gap 6: Section implementation-checklist | Concern: V-C5 — S4's patching instruction names a mock convention five providers do not have, risking live billed calls or a vacuous test | Severity: CONCERN | Suggested addition: rewrite D2/S4 to name the exact patch seams, set sentinel keys inside the test, require a no-real-HTTP guard, and assert that no-match log rows were written.
- Gap 7: Section design-(locked,-subject-to-step-0) | Concern: V-C6 — sweeps swallow exceptions, so a raising flag-ON gate is a silent no-op | Severity: CONCERN | Suggested addition: add a scenario that runs `run_resolution_for_site` with the flag ON and asserts `resolved >= 1` and no error log.
- Gap 8: Section design-(locked,-subject-to-step-0) | Concern: V-C7 — `attempts=None` undefined; `blocked_by` log needs an edit outside `:156-167` | Severity: CONCERN | Suggested addition: define the assembler's result when attempts are not supplied, and either emit the log inside `check_daily_budget` or extend the owned region and the registry entry.
- Gap 9: Section test-gates | Concern: V-C8 and inexact gates — the disposable command is unproven for integration files; G3-3 and G3-7 are not exact commands | Severity: CONCERN | Suggested addition: add the G3-0 dry-run as the first checklist step and replace G3-3 and G3-7 with the exact commands in this contract.
- Gap 10: Section implementation-checklist | Concern: V-C9 — E4 has the executor commit | Severity: CONCERN | Suggested addition: split E4 into "executor stops and reports ready to commit" and a second pass that adds the changelog entry once the orchestrator supplies the hash.
- Gap 11: Section design-(locked,-subject-to-step-0) | Concern: V-C10 — ambient flag in flag-OFF tests, S21 session setup, day-boundary assumption | Severity: CONCERN | Suggested addition: pin the flag in every new test, state how S21 obtains two committed sessions, and record the UTC time-zone assumption as a named residual with a backlog stub.

### Gate Emit (V7)

```
Gate: BLOCKED
Plan path: process/general-plans/active/definitions-registry-metrics-layer_10-10-26/phase-3-daily-gate-successes_PLAN_12-10-26.md
Validate-contract written: yes
Next step: PVL supplement cycle (vc-plan-agent, PVL-supplement mode) → re-spawn vc-validate-agent from V1. Not EXECUTE.
```
