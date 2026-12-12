# Untested edge cases — tracking pixel + event ingest

Date: 02-09-26
Mode: RESEARCH (read-only adversarial hunt)
Surface: `apps/pixel/src/tracker.js`, `apps/api/routers/events.py`, `apps/api/main.py`
(`IngestBodySizeLimitMiddleware`, `PixelCORSMiddleware`), `apps/api/services/{ip_resolution,
ingest_velocity,bot_filter,agent_classifier,ai_referral,visitor_aggregator}.py`,
`apps/api/schemas/events.py`
Tests read: all 14 specs in `apps/pixel/e2e/` + `harness.ts`; `tests/unit/{test_pixel.py,
test_pixel_capture.py,test_ingest_velocity.py,test_ip_resolution.py}`;
`tests/integration/{test_events_ingest.py,test_ingest_abuse_hardening.py,test_consent_mode.py}`
(full inventory of the latter two by test name).

12 findings, most severe first. Nothing was executed; every claim below is derived from
reading source and tests. Items I could not fully confirm are marked **UNVERIFIED**.

---

## 1. `?_bid=` identification bypasses a persisted consent Decline (HIGH)

**Location:** `apps/pixel/src/tracker.js:385-393` (the `_bid` IIFE) vs `tracker.js:526`
(`if (GATED && consentDecision === "d") OPTOUT = true;`).

**What's wrong:** `OPTOUT` is initialised at `tracker.js:271` from GPC/DNT only. The `_bid`
block runs at line 385-393 and gates on `if (OPTOUT) return;` — 139 lines *before* line 526,
where a persisted `_rta_c="d"` decline is folded into `OPTOUT`. So on a consent-gated site,
a returning visitor who previously clicked **Decline** still gets a `utm_identify` event
queued with the encrypted email from the link.

This is the exact hazard the repo already identified and fixed for the URL-param capture:
`tracker.js:576-589` carries a long comment ("Placed AFTER GATED/consentDecision are assigned
(Hard Guardrail G7)"). The `_bid` block was never moved. Every other capture path is safe
because its handler reads `OPTOUT` at *call* time (`captureEmail` line 406); the `_bid` block
is the only one that reads it at *load* time, synchronously, before the gate.

**Why it is currently untested:** `apps/pixel/e2e/url-param-consent-gated.spec.ts` is the only
consent-ordering spec and it exercises `?email=` exclusively. `grep -rln '_bid'
apps/pixel/e2e` returns **zero files** — no pixel test of any kind covers `_bid`. The Python
positional test `tests/unit/test_pixel.py::test_agent_sig_collection_is_after_consent_gate`
enforces "after the gate" for exactly four markers (`navigator.webdriver`,
`navigator.userAgentData`, `"pointermove"`, `var AS = function()`) and no others — `_bid` is
not in that list, so the one mechanism that could have caught this was scoped to WS2 signals.

**Concrete failing scenario:**
1. Site installs `data-consent="all"`. Visitor loads a page, clicks **Decline**.
   `decideConsent("d")` writes `_rta_c=d` and clears the queue (`tracker.js:621`).
2. Days later Beam sends that person an email; they click a decorated link
   `https://site.com/?_bid=<token>`.
3. Line 388 reads `_bid`; line 387's `OPTOUT` is still `false` (only GPC/DNT applied) →
   line 390 queues `{type:"utm_identify", bid}`.
4. Line 526 then sets `OPTOUT = true` — too late, the event is already in `queue`.
5. `consentBlocked()` is `false` (`consentDecision === "d"`, not `null`), so the 5s interval
   flushes it.
6. Server `_process_signal_events` (`apps/api/routers/events.py:839-859`) calls
   `decode_bid`, validates, and inserts a `visitor_emails` row with `source="utm"` — a
   deterministic identification of a visitor who declined consent.

**Severity:** HIGH. Blast radius = every consent-gated (EU) site running a Beam campaign;
produces an identified, emailable record from a declined visitor. Consent/GDPR surface.

**Exact test that would catch it:** `apps/pixel/e2e/bid-consent-gated.spec.ts` (new).
Load `consent-all.html?_bid=tok`, `page.evaluate(() => window.beamConsent(false))`, reload the
same URL, `settle`, then assert
`ingest.events().filter(e => e.type === "utm_identify")` is `[]` **and** that `_rta_q` in
localStorage contains no `utm_identify` entry. A source-position guard belongs in
`tests/unit/test_pixel.py`: assert `pixel_code.index('"utm_identify"') >
pixel_code.index("var consentDecision = GATED")`.

---

## 2. A non-2xx ingest response permanently bricks or silently drops the pixel queue (HIGH)

**Location:** `apps/pixel/src/tracker.js:322-366` (`flush`) + `tracker.js:278-293`
(`pushEvent`, no queue cap) + `apps/api/schemas/events.py:129`
(`events: list[Event] = Field(..., min_length=1, max_length=100)`) +
`apps/api/main.py:293-303` (`IngestBodySizeLimitMiddleware._reject`) +
`apps/api/main.py:264` vs `:348` (middleware registration order).

**What's wrong — three defects that compound:**

**(a) The client has no queue cap; the server caps at 100 events.** `pushEvent` appends
unconditionally and `flush` sends `queue.slice(0)` — the whole queue (`tracker.js:327`). A
batch of 101 events fails Pydantic validation, `_parse_event_batch` raises, and
`routers/events.py:198-201` returns **400**. The queue is never chunked, so the same
over-cap batch is retried forever. The queue is also restored from localStorage at
`tracker.js:273-276` with no `Array.isArray` check and no length trim, so the condition
survives browser restarts.

**(b) The 413 loses its CORS credentials headers.** Starlette's `add_middleware` prepends, so
`IngestBodySizeLimitMiddleware` (registered at `main.py:348`, after `PixelCORSMiddleware` at
`main.py:264`) is the **outer** of the two. `_reject` calls the raw `send` and hardcodes
`access-control-allow-origin: *` with **no** `access-control-allow-credentials`. The pixel's
XHR sets `xhr.withCredentials = true` (`tracker.js:352`). A credentialed CORS response with
`ACAO: *` and no `ACAC: true` is a hard browser-level failure: the response is discarded and
`xhr.onerror` fires instead of `xhr.onload`.

**(c) `firstFlush` is only cleared inside `xhr.onload` (`tracker.js:358`), never in
`onerror` (`tracker.js:364`).** So a CORS-failed 413 leaves `firstFlush === true` forever,
and `tracker.js:339`'s `(onUnload || !firstFlush)` keeps routing every subsequent flush back
through the same XHR.

**Concrete failing traces:**

*Trace A — permanent retry storm.* Cross-origin install (pixel on `site.com`, API on
`api.getbeam.fyi`). Visitor on a gated site ignores the banner and browses 30 pages;
`consentBlocked()` holds every event, `_rta_q` grows past 100 events / past 256 KB. They click
Accept → `flush()` → `sendBeacon` is skipped (first flush) → XHR → middleware 413 →
`ACAO:*` without `ACAC` → browser discards → `onerror` → `xhrInFlight=false`,
`firstFlush` still `true`, `confirmSent` never called. Next 5 s interval: identical XHR,
identical 413. **Forever, and across page loads**, because `_rta_q` is persisted. The site now
emits an ingest request every 5 seconds from that browser that can never succeed.

*Trace B — same-origin / sub-quota, silent total data loss.* First XHR returns 400
(>100 events). `xhr.onload` fires and sets `firstFlush = false` at line 358 **before** the
status branches, but `confirmSent` is not called, so the queue is kept. On the next interval
`(onUnload || !firstFlush)` is now true → `navigator.sendBeacon(...)` returns `true` (the UA
accepted the payload; the 400 response is unobservable) → `confirmSent(batch.length)` drops
the entire queue. Every event in it is lost with no error anywhere — client or server.

*Trace C — Trace B degrades back into Trace A once the queue exceeds the ~64 KB sendBeacon
quota*, because `sendBeacon` then returns `false` and `flush` falls through to XHR again.

**Why it is currently untested:** `apps/pixel/e2e/harness.ts:709` fulfils **every** intercepted
ingest call with `status: 204` — no spec anywhere exercises a non-2xx response, so the pixel's
403/410/4xx/5xx branches have zero browser coverage. On the server side,
`tests/integration/test_ingest_abuse_hardening.py:79` and `:107` assert
`resp.status_code == 413` and that no rows were written, but send **no `Origin` header** and
assert **no response headers** — so the missing `ACAC` is invisible. The one CORS test,
`tests/integration/test_events_ingest.py:440
::test_ingest_cors_echoes_origin_with_credentials`, covers only the 204 path. Nothing anywhere
asserts a >100-event batch's behaviour on either side.

**Severity:** HIGH. Blast radius: any visitor whose queue crosses 100 events or 64 KB — routine
on gated sites, SPA-heavy sites, and after any ingest outage. Outcome is either permanent
silent data loss or a permanent per-browser 5 s request loop.

**Exact tests that would catch it:**
- `apps/pixel/e2e/ingest-rejection.spec.ts` (new): extend `interceptIngest` to accept a status,
  fulfil `413`, and assert the pixel makes at most N retries and that `_rta_q` does not grow
  monotonically; a second case fulfilling `400` asserting the queue is not silently dropped.
- `tests/unit/test_pixel.py`: assert the source contains a queue cap
  (e.g. `queue.length > ` guard) and that `flush` slices at most 100 events —
  `assert "slice(0)" not in flush_body` is the anchor for the current mismatch.
- `tests/integration/test_ingest_abuse_hardening.py::TestOversizedBodyRejection`: add
  `headers={"Origin": "https://lab.example.com"}` and assert
  `resp.headers["access-control-allow-origin"] == origin` and
  `resp.headers["access-control-allow-credentials"] == "true"` on the **413**.
- `tests/integration/test_events_ingest.py`: post 101 events, assert 400 (pins the contract so
  the client-side cap has something to match).

---

## 3. `ingest_velocity`'s "60-second window" never expires on a busy site (HIGH, flag-gated)

**Location:** `apps/api/services/ingest_velocity.py:79-83`.

```python
await redis.sadd(visitor_key, visitor_id)
await redis.expire(visitor_key, window)      # TTL reset to 60s on EVERY write
```

**What's wrong:** `EXPIRE` is re-issued on every arrival, so the key's TTL is pushed 60 s into
the future by each request. On any site receiving at least one ingest per 60 s the key
**never expires**, and `ingest_velocity:visitors:{site}` accumulates every distinct
`visitor_id` ever seen. The "window" in the docstring and in
`ingest_velocity_window_seconds` (`config.py:311`) is not a window — it is a monotonically
growing set. The correct shapes are a rotating bucket key (`…:{floor(now/window)}`) or
`SET … NX EX` so the TTL is set once per window.

**Why it is currently untested:** the unit suite's fake Redis
(`tests/unit/test_ingest_velocity.py::_FakeRedis.expire`) just records
`self.expires[key] = seconds` — it has **no TTL semantics at all**, so no test in that file
can observe expiry. Worse,
`test_ingest_velocity.py::test_ttl_refreshed_on_every_write` **asserts the buggy behaviour as
the contract** ("Non-negotiable" is asserted about presence, and the sibling test explicitly
verifies the TTL is re-written on the second call). The integration shapes
(`test_ingest_abuse_hardening.py:613 TestVelocityShapes`) reuse a similarly TTL-free
`_FakeRedis` at line 568 and all run inside a single synthetic burst, so none of them spans a
window boundary.

**Concrete failing scenario:** flag flipped on for a site doing 5 req/s.
- Hour 1: `distinct_visitors` ≈ 8 000, `distinct_fingerprints` ≈ 6 000 → ratio 0.75 → clean.
- Day 3: the visitor set has ~300 000 members and never expired. The fingerprint set saturates
  far earlier, because `fp2_` is deterministic over screen/GPU/platform/fonts and collides
  across identical machines (corporate fleets, iPhone 15 + iOS 18 + Safari, etc.).
  Fingerprint count plateaus around, say, 60 000 while visitors keep climbing.
- Ratio crosses `ingest_velocity_min_fingerprint_diversity = 0.3` → `evaluate_velocity`
  returns `True` → **every subsequent event for that site is written with
  `is_flagged_abuse=True`.**
- `visitor_aggregator.py:311-324` excludes flagged rows from every metric via
  `FILTER (WHERE NOT is_flagged_abuse)`, and `BOOL_OR(is_flagged_abuse)` at line 326 makes the
  visitor row sticky-flagged, which `is_emailable_identity` then uses to bar outreach.
  Result: the customer's dashboard goes to zero pageviews and no contact is ever emailable
  again, with a single `ingest_velocity_flagged` warning line as the only evidence.
- The state is unrecoverable without manually deleting the Redis keys, because the sticky OR
  never clears.

**Severity:** HIGH on enable (currently `ingest_velocity_enabled = False`,
`config.py:310`). Blast radius: whole-site, silent, sticky, and self-reinforcing. This is the
same "flag-OFF-only evidence is vacuous" class recorded for `icp_fit` and ip-org G8/G10.

**Exact test that would catch it:** `tests/unit/test_ingest_velocity.py` — give `_FakeRedis` a
monotonic clock and real TTL semantics (`expire` stores `now + seconds`; `sadd`/`scard` clear
the set when expired), then assert:
`await check_velocity(...)` at t=0 and at t=61 sees `scard == 1`, not `2`. A second test
should assert the key name or the write mode changes per window
(`assert redis.expires_set_once` / bucket key contains `floor(t/window)`).

---

## 4. `CF-Connecting-IP` is trusted from any peer, re-opening the forgery `trusted_proxy_hops=0` closed (HIGH)

**Location:** `apps/api/services/ip_resolution.py:52-65`;
`apps/api/config.py:274` (`ingest_trust_cf_connecting_ip: bool = True`).

**What's wrong:** the CF header is read **before** any hop-count logic and returned verbatim
if it parses as an IP address — with no check that the direct peer
(`request.client.host`) is inside a Cloudflare published range, and regardless of
`trusted_proxy_hops`. The entire P2 hardening (`ip_resolution.py:1-29`, "a value any caller
can set, letting an attacker mint a fresh rate-limit / abuse-detection bucket per request")
is void for anyone who can reach the Railway origin directly. `config.py:270-272`
acknowledges this ("a caller that reaches the Railway origin DIRECTLY … can forge this header
— acceptable until the origin is locked to CF IP ranges (backlogged)"), but there is no test
pinning either the exposure or the eventual fix.

**Why it is currently untested:** `tests/unit/test_ip_resolution.py` has three CF tests
(`test_cf_connecting_ip_used_when_flag_on/_ignored_when_flag_off/_falls_back_on_malformed_value`)
— all three prove the header **is** honoured, none constrains *from whom*. The single
integration guard,
`test_ingest_abuse_hardening.py:170::test_spoofed_xff_does_not_reset_rate_limit_bucket`, sends
a fresh forged `X-Forwarded-For` on each of 105 requests and asserts a 429 appears — the same
test with `cf-connecting-ip` instead of `x-forwarded-for` would **not** produce a 429, and
that variant does not exist. Stated bluntly: the suite proves AC-3 for the header an attacker
would no longer bother using, and never tests the one that works.

**Concrete failing scenario:** attacker resolves the Railway origin hostname (or any
non-CF-proxied path to it) and posts to `/api/v1/events/ingest` with
`CF-Connecting-IP: 203.0.113.<i>` incrementing per request.
- `client_ip_key_func` (`ip_resolution.py:131-139`) returns a new value each time →
  `@limiter.limit("100/minute")` at `routers/events.py:167` never trips → unlimited ingest.
- `events.py:335-349`'s datacenter and proxy/VPN drops are evaluated against the forged IP →
  trivially evaded by naming a residential IP.
- `check_velocity` is keyed on `site_id`, so it still sees the flood — but the forged IP is
  what lands in `events.ip_address` (`events.py:433`), so the P5 health endpoint and every
  downstream company/IP-org resolution is poisoned with attacker-chosen addresses.

**Severity:** HIGH (with the caveat that exploitation requires reaching the origin off-CF —
the gating fact, and one this repo cannot verify from source). Blast radius: rate-limit
bypass, drop-filter bypass, and attacker-controlled `events.ip_address` on the only public
unauthenticated write endpoint.

**Exact test that would catch it:** `tests/unit/test_ip_resolution.py::
test_cf_connecting_ip_ignored_from_untrusted_peer` — `_FakeRequest({"cf-connecting-ip":
"203.0.113.77"}, peer="198.51.100.10")` must return `_REAL_PEER`, and only a peer inside a CF
range may return the header value. Plus an integration mirror of
`test_spoofed_xff_does_not_reset_rate_limit_bucket` sending a rotating
`cf-connecting-ip` and asserting `429 in statuses`. Both fail today; the second is the one
that makes the exposure undeniable.

---

## 5. Synthetic (untrusted) input events defeat the G6/AC8 no-scrape guarantee (MEDIUM-HIGH)

**Location:** `apps/pixel/src/tracker.js:465-478` (`onFieldDone`, `onInputMaybe`) and
`tracker.js:398-402` (`_touched`).

**What's wrong:** `_touched.add(el)` is executed from *any* `input`/`change`/`blur` event that
reaches the capture-phase listener. `e.isTrusted` is never read anywhere in the file
(`grep -rn "isTrusted" apps/pixel/src apps/pixel/e2e tests/` → **0 hits**). The stated
guarantee — "a prefilled/hydrated field the visitor never touched is never scraped
(G6/AC8)", `tracker.js:399-401` — therefore holds only against value assignment with *no*
event, which is precisely and exclusively what the fixture tests.

**Why it is currently untested:** `apps/pixel/e2e/fixtures/no-scrape.html` does
`document.getElementById("prefilled").value = "prefilled@leak.com";` and dispatches nothing.
`no-scrape-guardrail.spec.ts` then asserts that value is never captured. Add one line
(`el.dispatchEvent(new Event("input", {bubbles: true}))`) and the same spec would fail — that
variant does not exist. `test_pixel_capture.py` is string-grep only and cannot see this.

**Concrete failing scenario:** a customer site restores a saved email into a `name="username"`
login field on page load and, as most hydration/form-library code does, dispatches
`new Event("input", {bubbles:true})` so its own validation runs.
- `onInputMaybe` (`tracker.js:478`) → `realTarget(e)` → `_touched.add(el)` →
  `isTextShapedField(el)` true, `looksEmail(el.value)` true → `captureEmail(value, "login")`.
- `captureEmail` calls `flush()` synchronously → the address is transmitted and stored in
  `visitor_emails` **before the visitor has interacted with the page at all**, and appears to
  the resolver as a first-party, visitor-provided email.
- On a gated site the event is queued rather than sent, but it is still captured; on Decline
  it is discarded only because line 621 clears the whole queue.

**Severity:** MEDIUM-HIGH. Not remotely exploitable (it needs the site's own code), but it
silently converts an unconsented, page-restored value into a first-party identity across every
install that hydrates form state — and it contradicts a guarantee the repo states explicitly.

**Exact test that would catch it:** `apps/pixel/e2e/fixtures/no-scrape-synthetic.html` (new) —
same as `no-scrape.html` but dispatching a synthetic `input` *and* a synthetic `change` after
setting `.value`; assert in `no-scrape-guardrail.spec.ts` that
`ingest.emails()` contains neither address. The fix is one predicate
(`if (e.isTrusted === false) return;` at the head of `onInputMaybe`/`onFieldDone`), so the
test is also the spec.

---

## 6. The tracking cookie is written before the consent gate and survives Decline (MEDIUM-HIGH)

**Location:** `apps/pixel/src/tracker.js:240` (`var visitorId = getVisitorId();` →
`setCookie` + `lsSet`, lines 48-56) vs `tracker.js:512-526` (consent mode resolved);
`tracker.js:616-622` (`decideConsent`).

**What's wrong:** `getVisitorId()` writes a **365-day `_rta_vid` cookie and a localStorage
entry 272 lines before `CONSENT_MODE` is even read**. Additionally, `fpParts()` at
`tracker.js:234` runs canvas + WebGL fingerprinting at line 234, also pre-gate. And on
Decline, `decideConsent("d")` (`tracker.js:621`) sets `OPTOUT`, clears `_rta_q` and empties
the in-memory queue — it does **not** delete `_rta_vid` or its localStorage twin. The pixel
has a working cookie-wipe routine (`selfDestruct`, `tracker.js:312-320`) reached only when the
site is deleted; Decline never calls it.

This is the same class as Hard Guardrail G7 (`tracker.js:528-531, 546-550, 576-582`), which
was applied to the WS2 signals, the Brave probe, and the URL-param capture — but not to the
identifier write or the fingerprint computation, which are the two most invasive operations in
the file.

**Why it is currently untested:** `tests/unit/test_pixel.py::TestPixelConsent` is six string
greps (`getAttribute("data-consent")`, `isEU`, `window.beamConsent`, `OPTOUT = true`,
`consentBlocked()`, `_rta_c`) — none is positional and none concerns storage.
`test_agent_sig_collection_is_after_consent_gate` enforces positional ordering for exactly
four WS2 markers. No e2e spec reads `document.cookie` at all;
`url-param-consent-gated.spec.ts` inspects only `localStorage._rta_q`.

**Concrete failing scenario:** EU visitor, `data-consent="eu"`, first visit.
1. Line 240 sets `_rta_vid=<uuid>; expires=+365d` and `localStorage._rta_vid`.
2. Line 234 has already run `canvasFp()` + `webglFp()`.
3. Line 660 shows the banner; visitor clicks **Decline**.
4. Line 621 runs; `_rta_vid` is still present with a one-year expiry.
5. Subsequent page views: `consentDecision === "d"` → `consentBlocked()` false → `flush()`
   proceeds → pageview/click/scroll/time events are transmitted (carrying `optout: true`) and
   stored server-side against the pre-consent identifier, and a `visitors` row is created.

Step 5 may be intentional — `optout-guardrail.spec.ts:494-500` documents "OPTOUT does not
silence telemetry, only email capture + resolution". Steps 1-4 are not defensible under that
reading: a non-essential first-party identifier was written before the choice was offered and
was not withdrawn when the choice was "no".

**Severity:** MEDIUM-HIGH (compliance, not correctness). Blast radius: every gated install.
Flag the "should Decline stop telemetry entirely?" half as a **product decision**, not a bug.

**Exact test that would catch it:** `apps/pixel/e2e/consent-storage.spec.ts` (new) — on
`consent-all.html`, before any decision assert
`(await page.context().cookies()).find(c => c.name === "_rta_vid")` is `undefined`; then
`beamConsent(false)` and assert the same, plus `localStorage.getItem("_rta_vid") === null`.
Positional companion in `tests/unit/test_pixel.py`:
`assert pixel_code.index("var visitorId = getVisitorId()") >
pixel_code.index("var consentDecision = GATED")`.

---

## 7. Slow-trickle chunked body: unbounded await upstream of the rate limiter (MEDIUM-HIGH)

**Location:** `apps/api/main.py:305-345` (`IngestBodySizeLimitMiddleware.__call__`);
`apps/api/routers/events.py:128-163` (`stash_site_id`) and `:166-172` (endpoint decl).

**What's wrong:** the P1 guard is purely a **size** guard. `counting_receive` only reacts once
`state["seen"] > max_bytes`; a client that sends 1 byte every 30 s never trips it and holds
the request open indefinitely. Nothing in the stack imposes a body-read deadline (uvicorn has
no request-body timeout by default). Two aggravating orderings:

- `stash_site_id` is a `Depends`, so when `site_ingest_limit_enabled` is `True` its
  `await request.body()` (`events.py:154`) runs **before** slowapi's decorator check —
  the connection is held before it can be rate-limited at all.
- With the flag off (the default) the limiter runs first and counts the request, but the
  endpoint's own `await request.body()` inside `_parse_event_batch` (`events.py:120`) is still
  unbounded — the limiter caps *requests started*, not *connections held*.

**Concrete failing scenario:** 500 concurrent connections to `/api/v1/events/ingest` with
`Transfer-Encoding: chunked`, `user-agent: Mozilla/5.0 …` (must pass `is_bot`), each writing
one byte per 30 s. Each holds a live ASGI task and its accumulated buffer for hours. The 413
never fires (nothing exceeds 256 KB) and the 429 never fires (the limiter's window drains
while the connections persist). The two hardening layers that exist are both structurally
blind to it.

**UNVERIFIED:** whether an asyncpg pool slot is also held. `get_db`
(`apps/api/models/database.py:91-93`) yields an `AsyncSession` before `stash_site_id` runs, but
SQLAlchemy checks a connection out lazily on first `execute`, so the pool is probably *not*
consumed while blocked on the body — a real mitigation given `pool_size` is deliberately tiny
(`database.py:62-71`, capped for Supabase session-mode). It should be measured, not assumed.
Also unverified whether Railway's or Cloudflare's edge imposes its own body timeout, which
would blunt this in production.

**Severity:** MEDIUM-HIGH. Blast radius: API-wide availability. Cheaper for an attacker than
the flood the P3/P4 layers were built for.

**Exact test that would catch it:** `tests/integration/test_ingest_abuse_hardening.py::
TestOversizedBodyRejection::test_slow_trickle_body_is_bounded` — post an async generator that
yields 1 byte then `await asyncio.sleep(2)`, wrapped in `asyncio.wait_for(..., timeout=5)`;
assert the server closes/rejects rather than the client timing out. It fails today (there is
nothing to close it), which is the point.

---

## 8. `document.cookie` has no try/catch while localStorage does — sandboxed iframe throws out of bootstrap (MEDIUM)

**Location:** `apps/pixel/src/tracker.js:29-42` (`getCookie`/`setCookie`/`delCookie`, bare) vs
`tracker.js:44-46` (`lsGet`/`lsSet`/`lsDel`, each wrapped); first unguarded call at
`tracker.js:240` via `getVisitorId()` (`tracker.js:48-56`).

**What's wrong:** in an iframe with `sandbox` but without `allow-same-origin`, the document has
an opaque origin and **`document.cookie` throws a `SecurityError`** — while
`localStorage` access throws too but is caught. `getVisitorId()` calls `getCookie` first, so
the exception escapes the IIFE before the subframe guard at `tracker.js:247-249` (which exists
for exactly this family of environments) is ever reached. The author knew cookies can throw —
`selfDestruct` wraps `delCookie` in `try { … } catch (e) {}` at `tracker.js:314` — the
bootstrap path just never got the same treatment.

**Concrete failing scenario:** a customer's page is embedded (CMS preview pane, an email
rendering tool, an ad slot) inside `<iframe sandbox="allow-scripts">`. The tracker loads,
line 240 → line 49 → `document.cookie` → `SecurityError: Failed to read the 'cookie' property
from 'Document': The document is sandboxed and lacks the 'allow-same-origin' flag.` The whole
IIFE aborts. Nothing is tracked (correct outcome), but an uncaught exception is thrown into
the customer's page — surfacing in their console and in any Sentry/Bugsnag/Rollbar
integration as "Beam pixel throws on our site".

**Why it is currently untested:** `apps/pixel/e2e/fixtures/` contains
`cross-origin-iframe.html` and `iframe-child.html` but no `sandbox` attribute anywhere; the
only hostile-environment spec is `farbled-browser.spec.ts::"a throwing navigator.brave never
breaks the pixel"`, which covers exactly one property.

**Severity:** MEDIUM. Blast radius: reputational/support, not data. But it is a one-line fix
that the file's own `lsGet` pattern already prescribes.

**Exact test that would catch it:** `apps/pixel/e2e/fixtures/sandboxed-iframe.html` (new) —
parent embeds `<iframe sandbox="allow-scripts" src="base.html">`; spec asserts
`page.on("pageerror")` collected **zero** errors and that `ingest.callCount() === 0`. A
cheaper proxy in `tests/unit/test_pixel.py`: assert `getCookie`'s body contains `try` (the
same shape already asserted for the ls helpers would be a natural companion).

---

## 9. HTTP 204 means seven different things, and the happy-path test is vacuous (MEDIUM)

**Location:** `apps/api/routers/events.py` — 204 is returned at `:196` (bot drop), `:246`
(tracking paused), `:256` (all-local-URL drop), `:329` (agent visit persisted), `:338`
(datacenter IP), `:349` (proxy/VPN), and `:638` (success).
`apps/api/services/bot_filter.py:71-75` (`is_bot("")` → `True`; `len(ua) < 20` → `True`).

**What's wrong:** every drop is indistinguishable from success by status code, by design
("silently discard"). Only two of the seven get a `request.state.log_reason` marker
(`events.py:194` bot drop, `:397` abuse flag) — the tracking-paused, local-URL, datacenter and
proxy/VPN drops set nothing at all, so even the admin request log cannot explain them. And the
test that is supposed to anchor the success path does not distinguish it from a drop:

`tests/integration/test_events_ingest.py:47::test_valid_batch_returns_204` sends **no
`User-Agent` header**. `tests/conftest.py:214-215` builds a plain
`AsyncClient(transport=ASGITransport(app=app))`, so httpx supplies its own default
`user-agent: python-httpx/x.y.z` — which matches `httpx` in `_BOT_PATTERN`
(`bot_filter.py:22`). The request is dropped as a bot at `events.py:189` and returns 204. The
test asserts `resp.status_code == 204` and nothing else, so **it passes for exactly the wrong
reason and would keep passing if the entire ingest write path were deleted.**

**Concrete failing scenario (production):** a customer reports "the pixel installed fine but no
visitors appear". Their CDN or WAF strips the `User-Agent` on the ingest POST →
`is_bot("")` returns `True` at `bot_filter.py:71` → 204 → the pixel's
`xhr.onload` sees a 2xx → `confirmSent` drops the queue. Client and server both report
success; every event is destroyed; the only trace is a `log_reason="bot_drop"` row *if*
`request_log_enabled` happens to be on.

**Severity:** MEDIUM. Blast radius: diagnosability of the most-reported class of customer
issue, plus one vacuous anchor test in the ingest suite.

**Exact tests that would catch it:**
- Repair `test_valid_batch_returns_204`: send `_BROWSER_UA` and assert an `Event` row exists
  for `test-visitor-001` — not just the status.
- `tests/integration/test_events_ingest.py::test_empty_user_agent_is_dropped_and_marked` —
  post with `User-Agent: ""`, assert 204, assert **zero** `Event` rows, and assert
  `request.state.log_reason == "bot_drop"` was recorded.
- One assertion per silent-drop branch that no rows were written, so "silence" becomes a
  tested contract rather than a side effect.

---

## 10. Abuse-flagged batches still write `visitor_emails` and the visitor stub (MEDIUM)

**Location:** `apps/api/routers/events.py:356-398` (flag computed) vs `:521`
(`await _process_signal_events(db, batch, svid)`) and `:652-964` (the function body).

**What's wrong:** `abuse_flagged` is threaded into the `Event` rows
(`events.py:452, is_flagged_abuse=abuse_flagged`) and nowhere else on the write path.
`_process_signal_events` receives `db`, `batch`, `svid` — **not** `abuse_flagged` — and
unconditionally (a) upserts the `visitors` stub with the fingerprint/`fp3`/`svid` stamps
(`:728-797`) and (b) inserts every validated `form_email_capture` / `utm_identify` address into
`visitor_emails` (`:941-958`). The documented posture is "flag-but-store … so the visitor
rollup and outreach-eligibility gate exclude them" (`events.py:352-355`), and the rollup +
`is_emailable_identity` do hold up — but `visitor_emails` is a *pre-waterfall identity source*,
not a rollup metric, and it is written with no marker at all.

**Why it is currently untested:** `grep -n "visitor_email\|VisitorEmail"
tests/integration/test_ingest_abuse_hardening.py` returns **nothing**. That file's
`TestAggregatorExclusionAndOutreachGate` covers exactly three things — rollup exclusion
(`:410`), `Event → Visitor → IdentifiedVisitor` flag propagation (`:461`), and
`is_emailable_identity` (`:543`). The identity-seed table is outside every one of them.

**Concrete failing scenario:** with `ingest_velocity_enabled` on (or the site ceiling tripped),
an attacker floods `site_id` (public — it is in the pixel snippet) with
`form_email_capture` events for addresses they choose. Every batch is correctly flagged;
every event row carries `is_flagged_abuse=True`; the visitor rows are correctly barred from
outreach. But `visitor_emails` now holds N attacker-chosen `(site_id, visitor_id, email)`
rows with `source="form"`, which is the table the resolver consults *before* spending
provider credits.

**UNVERIFIED:** whether those rows can propagate into the cross-tenant
`beam_identity_graph` / co-op contribution path. That is outside the surface I was asked to
read, and the answer determines whether this is MEDIUM or HIGH. It should be traced before
`ingest_velocity_enabled` or `site_ingest_limit_enabled` is flipped.

**Severity:** MEDIUM (HIGH if cross-tenant propagation is confirmed).

**Exact test that would catch it:**
`tests/integration/test_ingest_abuse_hardening.py::
test_flagged_batch_does_not_seed_visitor_emails` — with the velocity fake forced to flag,
post a batch containing a `form_email_capture`, then assert
`select(VisitorEmail).where(VisitorEmail.visitor_id == …)` is empty (or, if the product
decision is to keep storing them, that the row carries an abuse marker). Either way the
current behaviour is unasserted in both directions.

---

## 11. `first_touch_referrer` / `ai_source` back-filled from a later visit for direct-entry visitors (MEDIUM)

**Location:** `apps/api/services/visitor_aggregator.py:319` (the aggregate) and `:740-750`
(the incremental merge).

**What's wrong:** line 319 computes
`(ARRAY_AGG(referrer ORDER BY created_at ASC) FILTER (WHERE event_type='pageview' AND NOT
is_flagged_abuse))[1]` — the first pageview's referrer *in this window*, which for a
direct-entry visitor is `''`. Line 208/235 then store `first_touch_referrer or None` → **NULL**.
The incremental merge at line 740 is
`COALESCE(NULLIF(visitors.first_touch_referrer, ''), EXCLUDED.first_touch_referrer)`, so a
stored NULL is not sticky: the *next* window's first-pageview referrer overwrites it. Line 748's
`ai_source` CASE is conditioned on the stored referrer being non-empty, so it follows the same
value.

**Concrete failing scenario:** visitor arrives by typing the URL (referrer `''`) on Monday →
`first_touch_referrer = NULL`, `ai_source = NULL`. On Thursday the same visitor (same cookie)
clicks a Perplexity citation to the same site. The incremental window's first pageview carries
`referrer = https://www.perplexity.ai/…`; the COALESCE sees NULL on the left and takes it;
`classify_ai_source` (`visitor_aggregator.py:812`) returns `"perplexity"`. The visitor is now
attributed to Perplexity as **first touch** despite the first touch being direct — inverting
the one thing the column name promises. The same mechanism makes most direct visitors' stored
`first_touch_referrer` become an internal page of the customer's own site (SPA/multi-page
navigation sets `document.referrer` to the previous same-site page), which
`classify_ai_source` correctly maps to `None` but which is still a wrong displayed value.

**Why it is currently untested:** the `ai_source` unit suite
(`tests/unit/test_ai_referral.py`, 95 lines) tests `classify_ai_source` as a pure function
only. `tests/integration/test_visitor_aggregation_incremental.py` exists, but nothing in the
grep of `visitor_aggregator.py` shows a first-touch-across-windows fixture, and the
"never overwrite `first_touch_referrer` / `ai_source`" contract asserted in the comment at
line 464 is contradicted by the COALESCE at line 740 for the NULL case specifically.

**Severity:** MEDIUM. Attribution correctness on a customer-visible column and a facet; not a
safety or privacy issue (`ai_source` is structurally barred from gating emailability —
`ai_referral.py:9-13`).

**Exact test that would catch it:**
`tests/integration/test_visitor_aggregation_incremental.py::
test_direct_first_touch_is_not_overwritten_by_a_later_ai_referral` — insert window 1
(pageview, `referrer=''`), aggregate; insert window 2 (pageview,
`referrer='https://www.perplexity.ai/x'`), aggregate incrementally; assert
`visitor.ai_source is None` and `visitor.first_touch_referrer` is not the Perplexity URL.

---

## 12. `leavePage()` fires up to 3× per navigation and re-emits a full-depth `scroll` each time (LOW-MEDIUM)

**Location:** `apps/pixel/src/tracker.js:766-777` (`leavePage` + the three listeners) and
`:720-733` (`emitPageSignals`).

**What's wrong:** `leavePage` is registered on `beforeunload`, `pagehide`, **and**
`visibilitychange → hidden`. On a real navigation all three fire (`beforeunload`, then
`visibilitychange`, then `pagehide`). `emitPageSignals` resets `maxDepth = 0` at line 732, but
line 725-726 immediately recomputes `d = scrollDepth()` and re-adopts it on the next call.
`scrollDepth` (`:674-683`) counts the viewport as seen (`pageYOffset + innerHeight`), so on a
short page it returns 100 without any scrolling. Each call therefore emits **another**
`scroll` event at full depth, with a fresh `event_id` (so idempotency does not dedupe it), and
calls `flush(true)` → another beacon.

The time counter is self-limiting (the second call's `secs` rounds to 0), so only `scroll`
multiplies. `max_scroll_depth` in the rollup uses `MAX(...)`
(`visitor_aggregator.py:315`), so the *metric* stays correct — the cost is 2-3× `events` rows
per navigation plus 2-3× beacons, on the hottest table in the schema. `visibilitychange` also
fires on every tab switch, so a visitor alt-tabbing ten times emits ten extra `scroll` rows.

**Also in scope here:** there is no top-level `try/catch` around the bootstrap tail. A throw
anywhere between `trackPageview()` (`:662`) and the unload registrations (`:771-777`) leaves
the tracker in a half-initialised state — capture listeners attached (`:490`), but **no flush
timer, no history patching, and no unload handler**. `pushEvent` is a plausible thrower: it
evaluates `JSON.stringify(queue)` as an *argument* to `lsSet` (`:292`), outside `lsSet`'s own
try/catch, so `Object.prototype` pollution or a hostile `JSON.stringify` kills it. The queue
*restore* path at `:273-276` is wrapped; the write path is not, and the restored value is never
`Array.isArray`-checked (a stored `"null"` makes `queue.push` throw at `:291`).

**Why it is currently untested:** no e2e spec navigates away, hides the page, or asserts event
counts at unload — every spec drives flushes through `beamIdentify`. The only hostile-page
coverage in the suite is `farbled-browser.spec.ts::"a throwing navigator.brave never breaks
the pixel"`.

**Severity:** LOW-MEDIUM. Row-volume and cost, not correctness, for the duplicate-scroll half;
MEDIUM for the half-initialisation half, which is silent and total.

**Exact tests that would catch it:**
- `apps/pixel/e2e/unload.spec.ts` (new): load `base.html`, `page.goto(fixture("base.html"))`
  again, then assert `ingest.events().filter(e => e.type === "scroll").length === 1` per page.
- `apps/pixel/e2e/hostile-page.spec.ts` (new): `addInitScript` setting
  `Object.prototype.toJSON = () => { throw new Error("x"); }` (and a second case pre-seeding
  `localStorage._rta_q = "null"`); assert `ingest.callCount() > 0` after 6 s — i.e. the 5 s
  flush timer was reached, proving the bootstrap tail survived.

---

## Summary (10 lines)

1. `?_bid=` identification bypasses a persisted consent Decline — the one capture path never
   moved behind the G7 gate; zero pixel tests mention `_bid` at all.
2. Any non-2xx ingest response either bricks the pixel into a permanent 5 s retry loop or
   silently discards the queue; the e2e harness fulfils 204 unconditionally, so no branch is
   covered. Client has no queue cap, server caps at 100.
3. `ingest_velocity`'s TTL is refreshed per write, so the "window" never expires and a busy
   site eventually self-flags into zeroed metrics — and the unit test asserts the bug as the
   contract while the fake Redis has no TTL semantics at all.
4. `CF-Connecting-IP` is trusted from any peer with no CF-range check, voiding the P2
   `trusted_proxy_hops=0` hardening; the suite tests only the header attackers would no longer
   use.
5. Synthetic `input`/`change` events defeat the G6/AC8 no-scrape guarantee — `isTrusted` is
   never read and the fixture dispatches no event.
6. `_rta_vid` and the canvas/WebGL fingerprint are produced before the consent gate, and
   Decline never removes the cookie.
7. A slow-trickle chunked body is bounded by neither the size guard nor the rate limiter.
8. `document.cookie` is unguarded while `localStorage` is — a sandboxed iframe throws out of
   the pixel bootstrap into the customer's page.
9. 204 covers seven outcomes; `test_valid_batch_returns_204` is vacuous because httpx's own UA
   matches `_BOT_PATTERN`, so it exercises the bot-drop path.
10. Abuse-flagged batches still seed `visitor_emails` (untested); `first_touch_referrer` can be
    back-filled from a later visit; `leavePage` triples the `scroll` rows per navigation.

**Status:** DONE_WITH_CONCERNS
**Summary:** 12 findings against the pixel + ingest surface, ranked. Four HIGH (#1 consent
bypass via `_bid`, #2 unrecoverable client queue on any non-2xx, #3 velocity TTL never expires,
#4 forgeable `CF-Connecting-IP`), three MEDIUM-HIGH, five MEDIUM/LOW. Every finding cites the
specific test that exists and what it actually asserts, plus the exact test that would catch
the gap. Two findings identify tests that are actively misleading:
`test_ingest_velocity.py::test_ttl_refreshed_on_every_write` enshrines #3 as correct, and
`test_events_ingest.py::test_valid_batch_returns_204` passes via the bot-drop path.
**Concerns/Blockers:** Three items carry UNVERIFIED components, flagged inline — (a) whether
`visitor_emails` rows from a flagged batch reach the cross-tenant identity graph (decides
whether #10 is MEDIUM or HIGH); (b) whether a slow-loris also consumes an asyncpg pool slot
(SQLAlchemy's lazy checkout suggests not) and whether Railway/Cloudflare imposes its own body
timeout (#7); (c) #4's exploitability depends on whether the Railway origin is reachable
off-Cloudflare, which cannot be determined from this repo. Nothing was executed and no file
other than this report was created or modified; `apps/pixel` and port 8788 were untouched.
