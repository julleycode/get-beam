---
name: spec:cloudflare-migration
description: "Requirements for moving Beam's production hosting (web + API + background work) from Vercel and Railway to Cloudflare in one cutover, after a new Cloudflare-hosted UAT environment proves the public-address path"
date: 25-11-26
feature: cloudflare-migration
metadata:
  node_type: memory
  type: spec
  status: locked-pending-user-review
  risk_class: "HIGH — deploy/runtime/proxy + schema-migration; vc-risk-evidence-pack required before EXECUTE"
  recommended_shape: phase-program
---

# Cloudflare Migration — SPEC

> **Revision 25-11-26 (OQ-E resolved):** the user answered OQ-E — UAT gets its **own, separate Supabase project** ("Supabase project riêng"). It is not a branch of production and has no access to the production project. Its schema is built by the same migration chain, and its data is synthetic test data only. Creating that project is an operator step before the UAT build.

> **Revision 25-11-26 (UAT canary):** UAT never existed as a live environment — the three UAT hostnames named in the repository have no DNS records (verified). Locked decision 4 is **replaced**: instead of "UAT and production move in the same switch", a **new** UAT environment is built on Cloudflare first and used as the public-address canary. The production cutover is still one switch (locked decision 3 unchanged). Also verified: the API address is proxied by Cloudflare in front of Railway. One new open question (OQ-E: which database UAT uses).

> **Revision 25-11-26 (post FP-0):** four corrections after the first live check. (1) The tracking pixel is **not** on Cloudflare — the API serves it, so it runs on Railway today and moves with the API. (2) DNS changes cannot be made with the current Cloudflare tooling login — they need the dashboard or a separate DNS token you create. (3) The Cloudflare account is shared with an unrelated live project — Beam gets its own named resources, and container capacity headroom is a known unknown. (4) FP-0 returned **VIABLE**. No locked decision changed.

**TL;DR:** Move everything Beam runs on Vercel (website + dashboard) and Railway (API + scheduled work) onto Cloudflare. A brand-new UAT environment goes up on Cloudflare first, on its own real public addresses, as the canary; production then moves in one switch-over. Nothing a customer or visitor can see should change. The database stays on Supabase. Five technical choices are deliberately left open for the next phase (INNOVATE), and seven live checks must pass before any design is locked. No deploy or DNS change happens without your explicit approval.

---

## Summary

Beam today runs in two places: the website and dashboard on Vercel, and the API with its scheduled jobs on Railway. The tracking pixel is part of the API — the same Railway service hands out the tracker script and receives its events. Cloudflare already handles the domain's DNS and sits in front of the main site as a proxy, but nothing of Beam's is hosted there yet. This work puts all of it on Cloudflare and switches off Vercel and Railway. It also retires the half-built background-job system (Celery, which has never had a worker running) in favour of Cloudflare's own scheduling and queueing, and upgrades the website framework from Next.js 14 to 15 on the way.

There is no UAT environment today — the UAT addresses in the repository were never set up. So UAT is new work, not a migration: it is built on Cloudflare first, at `uat.getbeam.fyi` (website and dashboard) and `api.uat.getbeam.fyi` (API, including serving the tracker script and receiving pixel events). It proves the whole Cloudflare stack on real public addresses before production moves.

The goal for customers is **no visible change**: the same addresses, the same sign-in, the same dashboard, the same pixel behaviour, the same emails and safety limits. The goal for you as the operator is one hosting provider, no "keep the server awake" workaround, and scheduled work that runs exactly once even when more than one copy of the API is running.

This is a high-risk change: it touches how the product is deployed and reached, and it changes when database migrations run. It should be run as a **multi-phase program**, not a single plan.

---

## User Stories / Jobs To Be Done

### Customers and visitors

- **US-1 (site owner).** As a Beam customer, I want the dashboard, sign-in and all my data to work exactly as before after the move, so that I never notice it happened.
- **US-2 (website visitor / reader).** As someone reading the Beam landing page, onboarding page or blog, I want pages to load at least as fast as today, so that the move is not a step backwards.
- **US-3 (customer's own site visitors).** As a site whose pages carry the Beam pixel, I want every visit still recorded with the correct visitor location and network, and I want the tracker snippet I already pasted into my site to keep working untouched, so that my visitor list and identification results stay accurate.
- **US-4 (outside systems).** As SendGrid, Gumroad, Leadpipe, or a social/ads/CRM sign-in provider calling Beam, I want the same addresses to keep answering, so that payments, bounces, unsubscribes and account connections do not silently break.

### Operator (solo founder)

- **US-5 (one home).** As the operator, I want web, API and background work all hosted on Cloudflare with Vercel and Railway switched off, so that I manage and pay for one platform.
- **US-6 (scheduled work runs exactly once).** As the operator, I want every scheduled job to run on time, once, with a visible record, so that nothing is skipped or doubled when the API has more than one copy running or has just woken up.
- **US-7 (limits stay exact).** As the operator, I want every safety limit — especially "no more than 50 emails per hour per site" — to stay exact after the shared-memory store changes, so that the move cannot cause over-sending or over-spending.
- **US-8 (safe database changes).** As the operator, I want database changes applied once, deliberately, and never by accident against production, so that a restart or a second copy of the API cannot corrupt or race the schema.
- **US-9 (safe switch-over).** As the operator, I want the switch-over rehearsed first on a real public UAT environment, with a written way back that I approve at each step, so that a bad cutover costs minutes, not days.
- **US-10 (see what is happening).** As the operator, I want logs, errors, job history and website traffic numbers on the new platform, so that I am not blind on day one.
- **US-11 (X features keep working, or fail honestly).** As the operator, I want the X/Twitter browser features to keep working on Cloudflare's hosted browser if that proves possible — and if it does not, I want a clearly chosen fallback rather than a silent loss.
- **US-12 (clean exit).** As the operator, I want Vercel and Railway fully retired only after the new setup has proven itself, so that I am not paying for or exposed by leftovers, and not stranded if something surfaces late.

---

## What The User Wants (Behavioral Outcomes)

### 1. Website and dashboard
- Every public and signed-in page that works today works after the move. Production addresses do not change. UAT is new and lives on its own addresses.
- The root address still shows the marketing landing page; the onboarding address still shows the onboarding page.
- Sign-in, sign-up and signed-in sessions behave the same.
- Blog pages still refresh their content on roughly a five-minute cycle.
- A signed-in person's page is **never** served to anyone else from a cache.
- The "an AI agent fetched this page" signal that the website sends today keeps being sent.
- The website runs on Next.js 15.

### 2. API
- Every API address answers as before, including the public pay-per-call routes, webhooks and sign-in callbacks.
- Long AI requests (which can run up to about two minutes) finish instead of being cut off.
- The API sees each caller's real internet address, not Cloudflare's own, so location, rate limits and abuse detection stay correct.
- No "keep it awake" pinger is needed. The first request after a quiet period is answered within the agreed budget.
- The tracking pixel moves with the API, because the API is what serves it today. The tracker script address customers have already embedded (the API address followed by `/pixel/tracker.js`) keeps answering with the same script, and the event-receiving address keeps accepting events. No customer has to change their snippet.

### 3. Scheduled and background work
- All 27 scheduled jobs run on their current timetables (from every minute to weekly), each run happening exactly once.
- The long data refreshes (about one million rows, three to six minutes) complete fully.
- Work that is "sent to the background" today is neither lost nor done twice.
- The old Celery system is gone; there is no dormant, half-wired second scheduler left behind.
- The operator can see, per job, when it last ran and whether it succeeded.

### 4. Shared short-term memory (today: Redis)
- Counters, locks, sign-in handshakes and caches behave the same from the outside, whatever replaces Redis.
- The email limit stays exact under simultaneous sends.
- "Only one of these at a time" guards still allow exactly one.
- Things that are meant to expire still expire on time.

### 5. X/Twitter browser features
- A live check tells us whether Cloudflare's hosted browser can hold a signed-in X session and do what the features need.
- If yes: the features work as today, with no browser bundled inside the API.
- If no: the user chooses the fallback (see Decision Point DP-2) before design is locked.

### 6. Database changes
- Schema changes are applied once per release, as a deliberate step — not as a side effect of the API starting.
- A failed schema change stops the release and leaves the previous version serving.
- Migration tooling refuses to touch the production database unless explicitly told to.

### 7. Secrets and settings
- Every setting the API and website need exists on Cloudflare for production and for UAT, kept separate.
- No secret appears in the repository, in logs, or in build output.
- The app still refuses to start in production if required encryption keys are missing.

### 8. Switch-over and way back
- One switch moves production. UAT is not part of that switch — it is already live on Cloudflare by then.
- Before it, the whole stack has been rehearsed on the public UAT environment.
- A written way back exists, has been rehearsed, and can be completed within the agreed time.
- Every deploy and every DNS change waits for the operator's explicit "go". This includes creating the UAT DNS records.
- DNS changes — for UAT, for the switch and for the way back — are made in the Cloudflare dashboard, or with a separate DNS-only access token the operator creates for this purpose. The Cloudflare tooling login used for deploys can read the domain's settings but cannot change DNS records.
- The domain is already managed by Cloudflare and the main address already passes through Cloudflare on its way to Vercel, so the switch changes where existing records point; it is not a move of the domain itself.

### 9. Build and release pipeline
- A release to Cloudflare is a repeatable, scripted action, not a manual sequence.
- The existing automated test run still gates changes.
- The Railway "keep-warm" job is removed.

### 10. Visibility
- Website traffic numbers are still collected by a replacement for Vercel's analytics.
- API logs and errors are reachable, searchable, and free of personal data.

### 11. Retirement of Vercel and Railway
- After a quiet period on the new platform, both are switched off, their secrets rotated or removed, and every reference to their addresses is gone.

### 12. UAT environment (new)
- UAT is reachable on two public addresses — `uat.getbeam.fyi` for the website and dashboard, `api.uat.getbeam.fyi` for the API — each with a valid certificate.
- Sign-in works on UAT.
- The tracker script is served from the UAT API address, and events sent by it are accepted there. No separate pixel address is needed.
- UAT is fully isolated from production: it cannot change production data, send real email or outreach, charge anyone, or spend production provider budgets (see Constraints, "UAT isolation").

---

## Flow / State Diagram

### Program flow (what happens, in order, and where you approve)

```
 [SPEC approved by user]
        |
        v
 [Live checks FP-1..FP-7]  --(any NOT-VIABLE)-->  [Affected decision re-opened with user]
        |                                                    |
        v                                                    |
 [INNOVATE: choose DP-1..DP-5]  <-----------------------------+
        |
        v
 [PLAN + VALIDATE per phase]  --> [High-risk evidence pack]
        |
        v
 +------------- BUILD ON CLOUDFLARE, PRODUCTION UNTOUCHED -------------------+
 |  web on Next 15   API runtime   scheduled jobs   shared memory   X browser |
 |  (old Vercel + Railway keep serving real production traffic throughout)    |
 +----------------------------------------------------------------------------+
        |
        v
 == USER APPROVAL GATE: "create the UAT addresses" ==
        |
        v
 [NEW UAT live on real public addresses: uat + api.uat (isolated from production)]
        |
        v
 [UAT soak + rehearsal: acceptance criteria, cutover steps, way back]
        |  all acceptance criteria green?
        |--- no --> fix, rehearse again (production untouched)
        v yes
 == USER APPROVAL GATE: "go for production cutover" ==
        |
        v
 [Old scheduler OFF] -> [Schema step, once] -> [DNS switch: production, one switch]
        |
        v
 [Smoke checks on real addresses]
        |--- any fail, within rollback window --> [WAY BACK: DNS to old hosting,
        |                                          old scheduler ON, new scheduler OFF]
        v pass
 [Soak period: old hosting idle but intact]
        |
        v
 == USER APPROVAL GATE: "retire old hosting" ==
        |
        v
 [Vercel + Railway switched off, secrets rotated, references removed]
```

Notes on the diagram:
- "API runtime" includes serving the tracker script and receiving pixel events.
- All DNS steps (creating the UAT addresses, the switch, and the way back) are done in the Cloudflare dashboard or with a separate DNS-only token — not with the deploy tooling login.
- UAT stays up after the production cutover as the standing pre-production environment.

### The one rule that must hold at every moment: exactly one scheduler is live

```
  Before cutover      During switch            After cutover        After rollback
  --------------      -------------            -------------        --------------
  OLD: running        OLD: stopped             OLD: stopped         OLD: running
  NEW: stopped        NEW: stopped (brief gap) NEW: running         NEW: stopped

  NEVER: OLD running AND NEW running   -> doubled emails, doubled paid lookups
  A short gap with NEITHER is acceptable; an overlap is not.
```

This rule is about **production**. UAT has its own scheduler, which is separate: it never acts on production data and never runs production jobs, so it does not count as a second production scheduler.

### X/Twitter browser decision

```
 [FP-5: hosted browser holds a signed-in X session?]
     |-- VIABLE --------> features run on Cloudflare's hosted browser
     |-- NOT-VIABLE ----> user picks DP-2 fallback (a / b / c) before PLAN
     |-- INCONCLUSIVE --> treated as NOT-VIABLE for planning; recorded as known-gap
```

---

## Acceptance Criteria (Testable Outcomes)

Test lanes named below are the ones that exist in this repository today: the **unit lane**, the **integration lane** (real Postgres + Redis), the **web end-to-end lane** (13 browser specs), the **pixel end-to-end lane** (15 browser specs), the **disposable-container lane** (the only lane that really starts the app's scheduler and really runs migrations), and the **migration round-trip** on a throwaway database. Where a criterion needs a check that does not exist yet, it is marked **NEW GATE** — building it is part of this program, and it must be automated wherever the behaviour is automatable. Wherever a criterion says "rehearsal address" or "rehearsal environment", it now means the public UAT environment (`uat.getbeam.fyi` and `api.uat.getbeam.fyi`).

### Website and dashboard

**AC-1. Nothing on the website regresses on the new host.** Every page and flow covered by today's browser tests passes when pointed at the Cloudflare-hosted site.
- proven by: web end-to-end lane (all 13 specs) run against the Cloudflare rehearsal address; `next lint` and production build clean on Next 15
- strategy: Fully-Automated

**AC-2. The landing page, onboarding page and blog behave as today.** Root shows the marketing page; the onboarding address shows the onboarding page; a blog edit becomes visible within about five minutes without a redeploy.
- proven by: `blog.spec` + `onboarding.spec` against the rehearsal address; NEW GATE — scripted "publish, wait, re-fetch" freshness check
- strategy: Fully-Automated

**AC-3. A signed-in page is never served from a shared cache.** A request carrying a session and a request without one never receive each other's page.
- proven by: NEW GATE — scripted two-client check (signed-in then anonymous, same address, compare response and cache headers) against the rehearsal address
- strategy: Fully-Automated

**AC-4. The AI-agent fetch signal still fires.** A page request with a known AI-agent signature produces the same recorded signal as today; an ordinary browser request does not.
- proven by: existing fetch-beacon unit tests; NEW GATE — scripted request against the rehearsal address asserting the signal is recorded
- strategy: Fully-Automated

### API

**AC-5. The API behaves identically on the new runtime — including the pixel it serves.** The full existing automated suite passes against the API as packaged for Cloudflare, with no test removed or weakened. The tracker script address customers have embedded today still returns the same script after cutover, loadable from any customer site, and events sent by that script are still accepted — with no change to any customer's snippet.
- proven by: unit lane + integration lane at their current baselines (zero failures); pixel end-to-end lane (all 15 specs) with the tracker loaded from the Cloudflare rehearsal address; NEW GATE — post-deploy smoke script covering health, an authenticated read, a fetch of the tracker script at the exact embedded address (same content as before, loadable cross-site), pixel ingest, and one public pay-per-call route
- strategy: Fully-Automated

**AC-6. The real caller address reaches the API.** A pixel event sent through the full Cloudflare path is recorded with the sender's true address, and a forged address header from the caller is ignored.
- proven by: existing ip-resolution unit tests; NEW GATE — scripted ingest through the rehearsal address with a forged header, asserting the stored address
- strategy: Fully-Automated

**AC-7. Long requests finish and cold starts stay in budget.** A request that takes 120 seconds completes. The first request after an idle period is answered within the cold-start budget (target set after live check FP-2; see Constraints).
- proven by: NEW GATE — scripted slow-endpoint and idle-then-request timing checks against the rehearsal address; depends on FP-1 and FP-2
- strategy: Hybrid (automated script, needs a live Cloudflare environment)

### Scheduled and background work

**AC-8. Every scheduled job runs once, on time.** All 27 jobs appear in the new schedule with their current timetables. With two copies of the API running, each scheduled tick causes exactly one run.
- proven by: schedule-inventory unit test (extends the existing scheduler job-count regression test); disposable-container lane with two app copies (extends `test_lifespan_scheduler`), asserting one run per tick
- strategy: Fully-Automated

**AC-9. The long data refreshes complete.** A refresh that takes six minutes finishes and leaves complete data, and an interrupted one leaves no partial data behind.
- proven by: integration lane ip-org ingest tests (existing, incl. the interrupted-load case); NEW GATE — one full-size refresh run on the Cloudflare rehearsal environment against a non-production database
- strategy: Hybrid

**AC-10. Background work is never lost or doubled, and Celery is gone.** Each of the three places that hand work to the background either completes it or records a visible failure; replaying the same hand-off does not do the work twice. No Celery code, setting or dependency remains.
- proven by: integration tests for the three hand-off points (events, CRM push, ads push) incl. a duplicate-delivery case; static check that no Celery import or setting remains
- strategy: Fully-Automated

### Shared short-term memory

**AC-11. The email limit is exact under pressure.** When 200 sends for one site are attempted at the same moment, exactly 50 are allowed in the hour and 150 are refused — never 51.
- proven by: NEW GATE — concurrency test against the chosen replacement store, in the integration lane and repeated on the rehearsal environment
- strategy: Fully-Automated

**AC-12. Locks, expiry and sign-in handshakes behave the same.** Of many simultaneous attempts to take the same lock, exactly one wins; an expired entry is gone when its time is up; a sign-in handshake token works once and only once, and only within its time limit.
- proven by: existing limiter, debounce and OAuth-state tests in the unit and integration lanes, re-run against the replacement store; NEW GATE — simultaneous-claim test
- strategy: Fully-Automated

### X/Twitter browser features

**AC-13. The X features have a proven, chosen outcome.** Either the X features pass their checks on Cloudflare's hosted browser, or the fallback the user chose under DP-2 is in place and the product states the feature's status honestly. A silent loss fails this criterion.
- proven by: FP-5 verdict file; existing twitter-browser unit tests; `social.spec` in the web end-to-end lane. A real signed-in X session cannot be automated in CI, so the live leg is an agent-run probe.
- strategy: Agent-Probe (justified residual: needs a real logged-in third-party account)

### Database changes

**AC-14. Schema changes run once and cannot hit production by accident.** Starting two copies of the API at the same time does not run the schema step twice. Running migration tooling with the default local settings is refused when the target is not a local database.
- proven by: migration round-trip on a throwaway database; disposable-container lane with two simultaneous starts; NEW GATE — unit test for the non-local refusal (same pattern as the existing ip-org refresh guard)
- strategy: Fully-Automated

### Secrets and settings

**AC-15. Every required setting exists for both environments, none leaks, and UAT is isolated from production.** A scripted comparison shows no setting the app reads is missing on Cloudflare for production or UAT; a repository and build-output scan finds no secret values; production start-up still fails fast without the encryption keys. The same comparison shows UAT's settings point at no production database, and that every outside provider on UAT is either in mock mode or on test keys.
- proven by: NEW GATE — settings-parity script (names and targets only, never values), which also asserts UAT isolation (no production database target; providers in mock mode or on test keys); secret scan in CI; existing production-validation unit tests
- strategy: Fully-Automated

### Switch-over, outside systems, and the way back

**AC-16. Outside systems still reach Beam.** Each webhook address (email events, Leadpipe, Gumroad, legacy billing) accepts a correctly signed test delivery and rejects a badly signed one; each sign-in provider returns to the correct Beam address. Both are exercised first on the public UAT addresses, then repeated on the production addresses straight after cutover.
- proven by: existing webhook integration tests; NEW GATE — smoke script posting signed test deliveries, run against UAT before cutover and against production after it; operator click-through of one sign-in per provider family, on UAT first and again on production after cutover
- strategy: Hybrid

**AC-17. The way back works and was rehearsed.** A written rollback exists, was executed once in rehearsal on UAT's real public DNS records, and returns traffic to the old hosting within the agreed window with exactly one scheduler live afterwards. The written steps name how each DNS change is made (dashboard, or the separate DNS-only token) and the rehearsal uses that same method, so the timing is honest. The record states plainly what UAT cannot rehearse: UAT has no old hosting behind it, so the rehearsal proves the DNS method, the timings and the scheduler off/on order — not the literal return to Vercel and Railway.
- proven by: NEW GATE — rehearsal run on the public UAT addresses, recorded in the high-risk evidence pack, with timings that include the manual DNS steps and a written note of the un-rehearsed part
- strategy: Hybrid (justified residual: real DNS cannot be flipped inside an automated test, and the return to old hosting can only be fully exercised in production)

**AC-18. No deploy or DNS change happened without approval.** Each such action in the program record has a matching explicit user approval before it.
- proven by: approval log in the phase reports and evidence pack, checked at each phase close
- strategy: Agent-Probe (justified residual: a process rule, not product behaviour)

### Visibility and retirement

**AC-19. The operator can see what is happening, without personal data.** Website traffic numbers are being collected by the replacement analytics; API logs and errors are searchable; each scheduled job shows its last run and result; no log line contains an email address or prompt text.
- proven by: existing "no personal data in logs" tests; NEW GATE — log-sample scan on the rehearsal environment; `dashboard.spec` unaffected by the analytics swap
- strategy: Hybrid

**AC-20. Vercel and Railway are fully retired.** After the soak period and user approval: both are off, the keep-warm job is deleted, no code or setting refers to their addresses, and their credentials are rotated or removed.
- proven by: NEW GATE — repository search for old addresses returns nothing; CI no longer contains the keep-warm job; operator confirmation of account shutdown
- strategy: Hybrid

---

## Out Of Scope

- **Moving the database.** Postgres stays on Supabase. No data migration.
- **A long parallel run or gradual traffic shift.** Locked decision: one switch. The UAT canary is not a gradual shift — no production traffic goes to Cloudflare until the switch.
- **Decommissioning or migrating a UAT on Vercel or Railway.** None exists. UAT is built new on Cloudflare; there is nothing old to move or switch off.
- **Rewriting the API** in another language or as Cloudflare-native functions. The API moves as it is.
- **New product features**, new pages, redesigns, or new background jobs.
- **Turning on any feature that is currently switched off.** Every feature flag keeps its current value through the move.
- **Fixing the "blog pages are never cached" problem** (the sign-in wrapper sitting in the root layout). Behaviour must not get worse; fixing it is separate work unless Next 15 forces the issue.
- **Changing the pixel's behaviour or its address.** Serving the tracker script and receiving its events *are* in scope — they move with the API, unchanged (see AC-5). What is out of scope is any change to what the pixel does or to the snippet customers embed. The repository also holds a Cloudflare config for a separate pixel worker (`apps/pixel/wrangler.toml`) that was never deployed; it is stale, and whether to keep or delete it is a small clean-up choice, not a requirement.
- **Changing email, billing or identity providers.**
- **Removing the unused ClickHouse code**, the legacy Stripe/Lemon Squeezy paths, or other unrelated clean-up.
- **LinkedIn and TikTok browser automation.** Settings for these exist, but only X/Twitter drives a real browser today. If INNOVATE research finds otherwise, that is a scope gap to raise, not to absorb silently.

---

## Constraints

### Locked by the user (do not reopen)
1. Web and API both leave Vercel and Railway; both are retired after cutover.
2. Background work becomes Cloudflare-native. Celery and Redis-as-job-broker are removed.
3. Cutover is one switch, with no long parallel run.
4. A new UAT environment is built on Cloudflare first and used as the public-address canary. Production then moves in one switch (decision 3 unchanged). *Replaced 25-11-26 — the earlier wording was "UAT and production move in the same switch", which assumed a live UAT that does not exist.*
5. X/Twitter browser features are attempted on Cloudflare's hosted browser, subject to a live check.
6. The Redis replacement is chosen in INNOVATE, not here.
7. Next.js goes from 14.2.35 to 15 as part of this work.
8. Full RIPER-5 with pauses. **No deploy or DNS action without explicit user approval.**

### Fixed facts
- Postgres stays on Supabase project `retarget-agent` (`hylcleqxlkdblibpdhhm`).
- The pixel is **not** on Cloudflare (corrected post FP-0). The API serves the tracker script and receives its events, so the pixel runs on Railway today. The separate pixel worker described in the repository was never deployed, and the `pixel.getbeam.fyi` address has no DNS record.
- Customer snippets point at the API address followed by `/pixel/tracker.js`. That address must keep working.
- Production public addresses do not change: the main site, `www`, and the API address.
- UAT addresses are new: `uat.getbeam.fyi` (website and dashboard) and `api.uat.getbeam.fyi` (API, tracker script and pixel events). No separate pixel address is needed for UAT. The three UAT hostnames named in the repository are stale — none has a DNS record (verified 25-11-26).
- The `getbeam.fyi` domain is already on Cloudflare's nameservers, and the main address is already proxied by Cloudflare in front of Vercel.
- The API address is already proxied by Cloudflare in front of Railway (verified 25-11-26: responses carry Cloudflare's server header together with Railway's request id).
- FP-0 confirmed the Cloudflare account can run Workers and Containers. The paid Workers plan is inferred from that, not read from billing — the user confirms it in the Billing page (OQ-D).

### Shared Cloudflare account (added post FP-0)
- The Cloudflare account is shared with an unrelated project: a live container app running 5 instances, plus that project's key-value stores, storage buckets and Pages sites. None of it is Beam's.
- Every Beam resource gets its own clearly Beam-named identity. Nothing belonging to the other project is reused, renamed, reconfigured, redeployed or deleted — in probes, in rehearsal, at cutover, or during retirement.
- **Known unknown — capacity headroom.** The account's container limits (how many instances, how much memory and CPU in total) could not be read, and the other project already uses part of them. Whether Beam's API copies and job runners fit alongside it is not yet known (OQ-C). No design may assume the whole account's allowance is Beam's.

### UAT isolation (requirements, not designs)
- UAT must never write to the production Supabase database.
- UAT uses its own, separate Supabase project (OQ-E, resolved 25-11-26). It is not a branch of the production project, and it has no access — read or write — to the production project (`hylcleqxlkdblibpdhhm`).
- The UAT database's schema is built by the same migration chain as production, so UAT also proves the schema step.
- UAT data is synthetic or test data only. No copy of production data, and no real people's personal data, is ever loaded into UAT.
- UAT must never send real email or outreach to real people.
- UAT must never charge a customer.
- Every outside provider on UAT runs in mock mode or on test keys.
- UAT's schedulers never run production jobs and never act on production data.
- UAT never spends production provider budgets (identity lookups, enrichment, AI calls).
- UAT's Cloudflare resources are Beam-named and separate from production's on the shared account, and they count toward the capacity question (OQ-C).

### Business guardrails that must hold throughout (from project rules)
- Never auto-send. Human approval before any campaign goes out.
- Maximum 50 emails per hour per site — exact, not approximate.
- Identity-lookup budgets, the 30-day no-retry rule, and cache lifetimes (identity 30 days, enrichment 7 days) keep their meaning.
- Never log personal data or prompt text.
- Privacy holds, the suppression list, and "do not email" stay enforced.
- Mock mode keeps working: development and tests run with no real keys.
- Other tenants' data stays invisible; unknown ids keep returning "not found".

### Semantic requirements for the Redis replacement (DP-1 must satisfy all)
| Need | What must be true |
|---|---|
| Counting | Add-one-and-read is a single indivisible step across every copy of the API |
| Claiming | "Set only if absent, with an expiry" lets exactly one caller win |
| Expiry | Entries disappear on schedule; a counter's window does not drift |
| Exact limits | 50 emails/hour/site, plus CRM, ads, usage and per-address request limits, stay exact |
| One-time tokens | Sign-in handshake values are readable once, then gone |
| Caches | May be briefly stale or lost without harm; must never return another tenant's entry |
| Windowed metrics | Ingest health counts keep their time windows |
| Reach | Usable from both the API and from whatever runs scheduled work |
| Failure | When the store is unreachable, limits fail **closed** for sending and spending |

### Non-functional requirements
| Area | Requirement |
|---|---|
| Page and API speed | No worse than today's measured baseline (baseline captured before cutover; "no worse" = within 10% at the median and the slow tail) |
| Pixel ingest | No increase in rejected or dropped events versus baseline |
| Cold start | Budget set from FP-2. Working target: first response within 5 seconds with no keep-warm pinger. If FP-2 shows this is unreachable, the user decides (OQ-B) |
| Long requests | 120-second requests complete (FP-1) |
| Database connections | Total connections across all API copies and job runners stay inside the Supabase pooler's limit, with headroom |
| Planned interruption | Cutover interruption target: under 5 minutes of degraded service; scheduled jobs may pause, never double |
| Rollback | Way back completes within 30 minutes of the decision (working target; confirm at the cutover gate) |
| Cost | Monthly ceiling not yet set — see OQ-A |

### Process and safety constraints
- **High-risk class:** deploy/runtime/proxy change **and** schema-migration behaviour change. A high-risk evidence pack (`vc-risk-evidence-pack`) is required before EXECUTE and is manual-first.
- The repository's default database setting points at **production**. Every migration or database command in this program must pin a local or throwaway database explicitly. The migration tool itself has no guard today.
- Live checks that hold a signed-in X session or call a paid service need the user's explicit double opt-in.
- Probes must use throwaway Cloudflare resources — never the production zone's live routes, the live pixel, the production database, or anything belonging to the unrelated project on the same account.
- **Operator step before the UAT build:** the user creates the separate Supabase project for UAT. It is an account and billing action, so it is the user's, not an agent's. The UAT build does not start until it exists.
- The UAT hostnames are different from probes: they are new, lasting records in the live `getbeam.fyi` zone. They are created only with the user's explicit approval, in the dashboard or with the DNS-only token. Probes stay throwaway.
- DNS record changes cannot be made with the current Cloudflare tooling login (it can read the domain, not edit it). UAT set-up, cutover and rollback steps must be written for the Cloudflare dashboard or for a separate DNS-only token that the user creates and can revoke. Creating that token is the user's action, not an agent's.
- "Tested with the feature switched off" is not proof. Each new path must be exercised switched on, against real infrastructure, before cutover.
- Two findings from the still-active capacity-hardening work bind this program: (a) the Supabase transaction-mode port cannot be used until the advisory-lock audit is closed; (b) the aggregation debounce has only ever been proven with one copy of the API running.

---

## Decision Points for INNOVATE

These are the "how" questions the user deferred. SPEC does not choose.

| ID | Decision | Options named so far | Must satisfy |
|---|---|---|---|
| DP-1 | What replaces Redis | Durable Objects; external Redis (Upstash); a mix (Durable Objects for counters/locks/handshakes, KV for caches) | Semantic table above; AC-11, AC-12; cost ceiling |
| DP-2 | X/Twitter fallback if FP-5 is NOT-VIABLE | (a) keep a browser inside the API container for X only; (b) run X features on a small separate host; (c) pause X browser features with honest in-product status | AC-13; **user picks**, INNOVATE only prepares the comparison |
| DP-3 | How scheduled and long-running work is triggered and where it runs | Cloudflare schedules calling the API; queues; long jobs inside the API container; a dedicated job container | AC-8, AC-9, AC-10; exactly-one-scheduler rule; FP-1 |
| DP-4 | When and where the schema step runs | A release step before deploy; a guarded one-shot job; a locked start-up step | AC-14; failed step must leave the previous version serving |
| DP-5 | How the website is packaged for Cloudflare and what replaces the Vercel-only pieces | Adapter choice; analytics replacement; how five-minute blog refresh is kept | AC-1 to AC-4, AC-19 |

Smaller items INNOVATE should also settle: rollback mechanics inside a one-switch cutover (in particular, what happens to schema changes made after the switch), how many API copies run and their database-connection budget, and whether the stale, never-deployed pixel worker config (`apps/pixel/wrangler.toml`) is kept or deleted.

Two more, added with the UAT canary:
- **How the way back is rehearsed when UAT has no old hosting behind it.** The rehearsal can prove the DNS method, timing and scheduler order; INNOVATE settles how close it can get to the real return to Vercel and Railway (see AC-17).
- **Certificate coverage for `api.uat.getbeam.fyi`.** This name sits two levels below the domain, and Cloudflare's default certificate covers only one level. Whether the account issues a certificate for it automatically has **not** been checked. INNOVATE settles how the certificate is obtained, or proposes a different UAT API name if that is simpler. A cheap live check may be worth running first.

---

## Feasibility Probes (live checks needed before design is locked)

None of these can be answered from the source code. No acceptance criterion above assumes their answer; where a criterion depends on one, it says so. The orchestrator should dispatch them before INNOVATE locks DP-1 to DP-5.

| ID | Question | Cost class | Blocks | Result |
|---|---|---|---|---|
| FP-0 | Does the Cloudflare account have the paid Workers plan and Containers enabled? | needs-cf | everything | **VIABLE (25-11-26).** Workers and Containers are available — the account already runs a live container app. The paid Workers plan is inferred from that, not read from billing; user to confirm in Billing (OQ-D). |
| FP-1 | How long can a single request to a Cloudflare-hosted container run? Does 120 seconds survive? Does a 6-minute job? | needs-cf | AC-7, AC-9, DP-3 | Not run yet |
| FP-2 | How long does the API container take to answer from cold, with and without the bundled browser? Does the API image fit an available container size? | needs-cf | AC-7, cold-start budget, OQ-C | Not run yet |
| FP-3 | Can the container open a database connection to the Supabase pooler (ports 5432 and 6543)? | needs-cf | AC-5, DP-3, DP-4 | Not run yet |
| FP-4 | Does the caller's real address survive the hop into the container, and can a caller forge it? | needs-cf | AC-6 | Not run yet |
| FP-5 | Can Cloudflare's hosted browser hold a signed-in X session and perform the read and post actions the features need, without the session being challenged or dropped? | needs-live-provider (+ needs-cf) — **double opt-in required** | AC-13, DP-2 | Not run yet |
| FP-6 | Does the website on Next 15 with the current sign-in library build and run on Cloudflare, including the request-interception layer and five-minute refresh? | needs-cf | AC-1 to AC-4, DP-5 | Not run yet |
| FP-7 | Does the leading DP-1 candidate give exact counts under simultaneous load, at acceptable latency from inside the container? | needs-cf | AC-11, AC-12, DP-1 | Not run yet |

What FP-0 also established (verdict file: `cloudflare-migration-fp0_FEASIBILITY_25-11-26.md`, same folder): the pixel worker was never deployed; DNS cannot be changed with the tooling login; the account is shared with an unrelated project; container capacity headroom is unknown. Queues, the hosted browser and scheduled triggers were listed or assumed available but not exercised — the later probes still have to prove them.

---

## Open Questions

**None that block INNOVATE.** Two user decisions (OQ-A, OQ-B) are deliberately deferred because they cannot be answered sensibly until the live checks return numbers. Two more items (OQ-C, OQ-D) were added after FP-0. OQ-E, added with the UAT canary, is **resolved**. Each open item has an owner and a deadline; none may still be open when PLAN begins.

| ID | Question | Owner | Due | If unanswered |
|---|---|---|---|---|
| OQ-A | What is the monthly cost ceiling for the Cloudflare setup? | User | INNOVATE exit gate, once FP-1/FP-2/FP-7 give sizing | INNOVATE presents options with cost; PLAN does not start |
| OQ-B | If the cold-start target cannot be met without an always-on copy, is paying for always-on acceptable, or is a slower first response acceptable? | User | INNOVATE exit gate, after FP-2 | Same as above |
| OQ-C | Is there enough container capacity on the shared Cloudflare account for Beam — production and UAT — alongside the other project's 5 live instances? | Live checks (FP-1/FP-2 sizing) for what Beam needs; User for the account's limits as shown in the dashboard | INNOVATE exit gate | Treated as a known unknown; PLAN does not start until sizing and limits are compared |
| OQ-D | Does the Billing page confirm the paid Workers plan is active? (Inferred by FP-0, not read directly.) | User | Before any cost figure is relied on (INNOVATE exit gate at the latest) | Cost options in INNOVATE are marked "plan unconfirmed" |
| OQ-E | Which database does UAT use, and may UAT read production data at all? | User | **RESOLVED 25-11-26** | Answer: "Supabase project riêng" — a separate Supabase project for UAT. Not a branch of production; no read or write access to the production project. See Constraints, "UAT isolation". |

DP-2 (the X fallback) is also a user decision, but it only becomes live if FP-5 returns NOT-VIABLE.

### Residual risk after the UAT canary

The earlier version of this spec had no real environment proving the Cloudflare stack on public addresses before production switched. The UAT canary largely closes that: DNS, certificates, sign-in callbacks and the whole Cloudflare stack now run on real public UAT addresses first.

What is still exercised for the first time at the production cutover:

1. The production webhook registrations at Gumroad, SendGrid and Leadpipe, which point at `api.getbeam.fyi`.
2. The production sign-in (OAuth) redirect addresses.
3. Production data volume and database connection load.
4. The production Clerk sign-in instance.
5. Live provider paths, wherever UAT runs that provider in mock mode.
6. Real customer pixel snippets on real customer sites.
7. The literal return to Vercel and Railway, if the way back is needed.

These are covered by the post-cutover smoke checks (AC-5, AC-16) and the timed way back (AC-17). The risk is reduced, not removed. This is recorded, not reopened.

---

## Recommended Program Shape

Run this as a **phase program** (one umbrella plan, one plan per phase). It has well over three dependent phases, repeated validation gates, and spans web, API, jobs, state and infrastructure. A suggested ordering for PLAN to refine — not a design:

1. Live checks and baselines (FP-0 to FP-7, speed baseline)
2. Next 15 upgrade on the current host (separates framework risk from hosting risk)
3. API on Cloudflare, ahead of cutover — including tracker-script serving and pixel event ingest (PLAN decides when the UAT addresses come up)
4. Shared-memory replacement
5. Scheduled and background work; Celery removal
6. Schema-step change and migration guard
7. X/Twitter browser outcome
8. Website on Cloudflare, ahead of cutover (PLAN decides when the UAT addresses come up)
9. Secrets, pipeline, visibility
10. UAT live on public addresses, soak, rehearsal
11. Production cutover, soak
12. Retirement of Vercel and Railway

---

## Background / Research Findings

Supporting facts from RESEARCH that shaped the requirements. Technical detail lives here on purpose.

**API today**
- One container image (Python 3.11 on Debian Bookworm) that also installs a Chromium browser. On start it runs the schema upgrade, then the web server. One Railway service, health check on `/health`.
- It cannot run as Cloudflare Python Workers (no threads, no browser, no standard web server), so a Cloudflare-hosted container is the only fit for moving it unchanged.
- AI calls can take up to 120 seconds. The API is already behind Cloudflare's proxy (verified 25-11-26: responses show `server: cloudflare` together with an `x-railway-request-id` header) and already trusts Cloudflare's caller-address header for ingest.
- Verified during SPEC: the only code that drives a browser is the X/Twitter module (session, posting, scraping) plus a login helper script. LinkedIn and TikTok have browser settings but no browser-driving code was found.

**Pixel today (corrected post FP-0)**
- The API serves the tracker script at `/pixel/tracker.js` (route in `apps/api/main.py`; the API image copies `apps/pixel/` in) and receives events at `/api/v1/events/ingest`. Both therefore run on Railway today. The snippet shown to customers is built from the API address setting.
- `apps/pixel/wrangler.toml` describes a `beam-pixel` worker routed at `pixel.getbeam.fyi`. FP-0 found that worker does not exist on the account ("This Worker does not exist on your account [code: 10007]") and the hostname has no DNS record. The config is stale and was never deployed.

**Cloudflare account today (FP-0, 25-11-26)**
- One account behind the tooling login. It can see the `getbeam.fyi` zone; nameservers are Cloudflare's; the apex answers through Cloudflare with Vercel behind it.
- Containers are live on the account (an unrelated app, 5 instances). Also present and unrelated: two key-value stores, two storage buckets, two Pages projects. No queues, databases or workflows exist yet.
- The tooling login can deploy Workers, Containers, routes, key-value stores and queues, but has read-only access to the zone — it cannot edit DNS records.
- Not read directly: the plan tier, and the account's container limits.

**Background work today**
- Celery is configured but has never had a worker: the "worker enabled" switch is off, and every hand-off point checks it, so that work currently runs inline in the request. Three hand-off points exist (event ingest, CRM push, ads push), plus four dormant Celery timetable entries.
- The real scheduler is 27 in-process jobs started with the API, from every minute to weekly. Because they live inside the API process, two copies of the API means two schedulers.
- The ip-org refresh jobs load about one million rows and take 158–341 seconds.
- The existing disposable-container test lane was built precisely because no other test starts the scheduler or runs real migrations — it is the natural home for AC-8 and AC-14.

**Redis today**
- Used in about 33 files: rate limiters (email 50/hour/site, CRM, ads, usage, per-address), locks and debounce, sign-in handshake state, many caches (identity 30 days, enrichment 7 days, location lookups), and windowed ingest metrics.

**Website today**
- Next.js 14.2.35 with Clerk 5. No Vercel config file. Vercel-specific pieces: Vercel analytics in the root layout, five-minute refresh on blog pages, shared-cache headers, and two rewrites (root and onboarding to static pages).
- The blog shared-cache rule is recorded in the code as proven ineffective (measured August 2026) because the sign-in wrapper makes every page dynamic. So "blog caching" today is weaker than it looks; the requirement is "do not regress", not "match an ideal".
- The request-interception layer carries the production AI-agent fetch signal and must keep working.

**Addresses and outside callers**
- Production: main site, `www`, API. Railway and Vercel default addresses are each referenced once.
- UAT: the repository names three UAT addresses (site, API, pixel), but none has a DNS record (verified 25-11-26). No UAT environment has ever been live. The new UAT uses two addresses, `uat.getbeam.fyi` and `api.uat.getbeam.fyi`.
- Webhooks: SendGrid, Leadpipe, Gumroad, legacy billing. Sign-in callbacks are built from the API-address and site-address settings.

**Pipeline**
- Deploys happen through Vercel's and Railway's git integrations; the repository has no deploy workflow. One workflow pings the Railway address every 30 minutes to keep it awake; one runs tests.

**Risks carried into requirements**
- Schema step on start with several or cold-starting copies → AC-14, DP-4.
- Doubled or missing scheduled runs → AC-8, the one-scheduler rule.
- Caller address through the extra hop → AC-6, FP-4.
- Long AI calls versus request limits → AC-7, FP-1.
- Connection multiplication on the Supabase pooler → non-functional table.
- Cold starts → AC-7, FP-2, OQ-B.
- Default database setting points at production → AC-14, process constraints.
- UAT touching production data, real recipients or real budgets → UAT isolation constraints, AC-15, OQ-E (resolved).

**User input captured this session**
- "Try Cloudflare Browser Rendering instead of Chromium in the container" — with a probe, and a fallback to be decided only if the probe fails.
- "Compare Durable Objects vs external Redis (Upstash) vs mix" — deferred to INNOVATE; the 50 emails/hour/site limit "must remain exact".
- "Full RIPER-5 with pauses; no deploy/DNS action without explicit user approval."
- UAT decision (25-11-26, option a): since no UAT exists today, build a new UAT on Cloudflare first and use it as the public canary; production still moves in one switch. This replaced locked decision 4.
- OQ-E answer (25-11-26): "Supabase project riêng" — UAT gets its own separate Supabase project.
