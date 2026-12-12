---
name: report:pixel-e2e-sweep
description: "Pixel tracker e2e lane — 72/72 green across chromium/webkit/firefox; one confirmed consent-bypass defect found by probe"
date: 02-09-26
metadata:
  node_type: memory
  type: report
  feature: pixel
  phase: e2e-full-sweep
---

# Pixel tracker e2e lane — baseline sweep

**TL;DR** — All 24 specs pass on all 3 engines (72/72, zero failures, zero flakes). The suite is
healthy. But a probe confirmed a **real GDPR defect**: `?_bid=` re-identifies a visitor who has
already clicked Decline, and the event is transmitted on their next non-gated pageload. Also:
the gzip budget has **101 bytes of headroom (1.6%)** and the raw source budget has **200 bytes** —
both are one small feature away from red.

---

## 1. Build output

`npm run build` (esbuild 0.24.0, `--minify --target=es2017`) — rebuild was **byte-identical** to the
committed artifact (`git status` shows no change to `src/tracker.min.js`), so the checked-in minified
file was already fresh.

| Artifact | Size | Budget | Assertion | Headroom |
|---|---|---|---|---|
| `tracker.min.js` gzipped | **6043 B** | 6144 | `test_pixel_fingerprint.py::test_under_6kb_gzipped`, `test_pixel.py::test_minified_gzip_size_within_budget` | **101 B (1.6%)** |
| `tracker.min.js` raw | 14215 B | 16000 | `test_pixel_fingerprint.py::test_under_16kb_raw` | 1785 B (11.2%) |
| `tracker.js` source raw | 35800 B | 36000 | `test_pixel.py` source-size guard | **200 B (0.6%)** |

### Correction to the lane brief
The brief stated "gzipped budget 6000 bytes in `test_pixel_fingerprint.py`, raw < 6144 in
`test_pixel.py`". **Both numbers are stale.** The two budgets were reconciled to a single
**6144 gzipped** ceiling (see the comment at `tests/unit/test_pixel_fingerprint.py:354-359` — raised
5859 → 6144 when the WS2 farbled-browser probe landed). There is no 6000 budget and no 6144 raw
budget. Anyone sizing future pixel work off the brief's numbers would mis-plan.

**Risk flag:** the *source* budget (200 B headroom) is tighter in relative terms than the gzipped one.
A single added comment block can turn `test_pixel.py` red without changing the served artifact at all.

---

## 2. Results matrix

24 specs × 3 engines = **72 tests, 72 passed, 0 failed, 0 skipped, 0 retries.**
Durations: chromium 45.5s · webkit 1.4m · firefox 2.4m.

| Spec | chromium | webkit | firefox |
|---|---|---|---|
| agent-sig (4 tests) | ✓ 9.5s | ✓ 9.1s | ✓ 23.8s |
| autofill | ✓ | ✓ 3.2s | ✓ 6.5s |
| capture-baseline | ✓ | ✓ 3.5s | ✓ 3.1s |
| cross-origin-iframe | ✓ 1.5s | ✓ 2.2s | ✓ 2.2s |
| farbled-browser (6 tests) | ✓ 9.7s | ✓ 26.3s | ✓ 12.7s |
| fingerprint-v3 (3 tests) | ✓ 5.7s | ✓ 5.9s | ✓ 18.4s |
| mailto | ✓ 0.9s | ✓ 1.9s | ✓ 3.4s |
| no-scrape-guardrail | ✓ 1.3s | ✓ 2.9s | ✓ 12.8s |
| optout-guardrail | ✓ 1.4s | ✓ 2.6s | ✓ 4.2s |
| per-site-config | ✓ 2.1s | ✓ 2.4s | ✓ 9.6s |
| shadow-dom | ✓ 1.0s | ✓ 2.0s | ✓ 10.0s |
| url-param-consent-gated | ✓ 1.1s | ✓ 1.9s | ✓ 8.0s |
| url-param | ✓ 0.6s | ✓ 2.0s | ✓ 2.8s |
| value-match | ✓ 0.9s | ✓ 1.9s | ✓ 2.0s |

No browser install was needed — cached `webkit-2287` and `firefox-1522` both matched Playwright 1.60.0.
**All three engines were observed passing directly**; none are reported on inference.

### Failures
**None.** Nothing to triage.

---

## 3. Probe results against the source-level hunt findings

### 3.1 `?_bid=` bypasses a persisted consent Decline — **CONFIRMED, high severity**

This is the headline finding. Confirmed empirically in two stages.

**Mechanism** (`apps/pixel/src/tracker.js`):
- `:384-393` — the `_bid` IIFE reads `OPTOUT` and pushes a `utm_identify` event.
- `:526` — `OPTOUT` only picks up a *persisted* decline here, **139 lines later**:
  `if (GATED && consentDecision === "d") OPTOUT = true;`
- `:614` — `consentBlocked()` is `GATED && consentDecision == null`. A declined visitor has
  `consentDecision === "d"`, which is **not null**, so the flush hold does not catch it either.
- `:621` — `decideConsent("d")` clears the queue, but only for a **live** decline in the current
  pageload. A decline persisted from an earlier session never runs that clear.

Every gate misses. Three independent mechanisms that each look like they'd stop it, and none do.

**Literal observation, step 1** — declined visitor (`_rta_c=d` in both cookie and localStorage)
loads `consent-all.html?_bid=BEAM_BID&email=declined@probe.com`. Zero ingest calls, but
`localStorage._rta_q` contains:

```json
{"type":"utm_identify","bid":"BEAM_BID","url":"...?_bid=BEAM_BID&email=declined@probe.com",
 "optout":false,"event_id":"21edbd13-..."}
{"type":"pageview","url":"...","optout":true,"event_id":"a75c6bec-..."}
```

The `utm_identify` is stamped **`optout: false`** while the `pageview` queued microseconds later in
the same session is correctly **`optout: true`**. That divergence inside a single queue is the proof
the `_bid` event was constructed before the decline was applied. The backend will read it as a
consenting identify.

The url-param capture (`:585`, which sits *after* line 526) correctly emitted nothing — it is the
control that proves the probe is non-vacuous rather than just observing a dead page.

**Literal observation, step 2** — the same visitor then loads `base.html` (no `data-consent`
attribute → `CONSENT_MODE "off"` → `GATED` false → `consentBlocked()` false). `flush()` (`:322-325`)
guards only on `DEAD`, `consentBlocked()`, and empty queue — **there is no `OPTOUT` guard in flush**.
The stale queue drains:

```
STEP1 calls: 0
STEP2 calls: 1
STEP2 events: [{"t":"utm_identify","bid":"LEAKED_BID","optout":false},
               {"t":"pageview","optout":true},
               {"t":"time_on_page","optout":true},
               {"t":"scroll","optout":true}]
```

The declined visitor's encrypted bid **was transmitted to the ingest endpoint**, flagged as
consenting, alongside events correctly flagged `optout: true`. A single-page test would never see
this — it needs the two-pageload sequence.

**Coverage gap confirmed:** `grep -rn '_bid' apps/pixel/e2e/` returned nothing before this sweep.
The `_bid` identification path had **zero e2e coverage**.

**Probe kept:** `apps/pixel/e2e/bid-persisted-decline.spec.ts`. It asserts the *correct* behaviour
and is marked `test.fail()`, so the suite stays green today and will flag "unexpectedly passing" the
moment the defect is fixed — that is the signal to delete the marker. It does not touch `tracker.js`.

### 3.2 `_rta_vid` cookie survives a Decline — **CONFIRMED**
Observed directly in the step-1 diagnostic: `document.cookie` on the declined visitor was
`_rta_c=d; _rta_vid=0a198186-c818-49f4-94f7-e185e3926e11`. `decideConsent("d")` (`:621`) sets
`OPTOUT`, clears the queue, and drops `_rta_q` — but never calls `delCookie(COOKIE_NAME)`. The only
place that deletes the visitor cookie is `selfDestruct()` (`:314`), on a 403/410 site-deleted
response. A declined visitor keeps a stable visitor ID.

### 3.3 No-scrape guard never checks `isTrusted` — **CONFIRMED**
`grep -c 'isTrusted' src/tracker.js` → **0**. The guard relies entirely on an
interacted-fields set populated by `input`/`change`/`blur` listeners, which synthetic events
populate identically to real ones. The `no-scrape-guardrail` spec passes because it tests
*prefilled-untouched* and *hidden* fields — not synthetic interaction.

### 3.4 Harness fulfils 204 unconditionally — **CONFIRMED**
`e2e/harness.ts:66` — `await route.fulfill({ status: 204, body: "" })`, with no branch. No spec
exercises any non-2xx response, so `selfDestruct()` (the 403/410 path at `:360`), the non-2xx
retry-keeps-queue path, and `xhr.onerror` are **entirely uncovered by e2e**.

*(Brief said `harness.ts:709` — the file is 95 lines. The line number was wrong; the substance was right.)*

### 3.5 `firstFlush` cleared only in `onload` — **CONFIRMED, but low severity**
`firstFlush = false` appears once, at `:358` inside `xhr.onload`. `xhr.onerror = xhr.ontimeout`
(`:363`) resets `xhrInFlight` but not `firstFlush`. So a failed first flush pins `firstFlush = true`
for the session and every later non-unload flush keeps using the readable XHR path. **This is not a
data-loss bug** — the send condition at `:339` is `(onUnload || !firstFlush)`, so unload flushes
still use `sendBeacon`, and staying on XHR actually *preserves* 403/410 self-destruct detection.
Reporting it as observed-and-benign rather than as a defect.

### 3.6 `leavePage` fires up to 3× per navigation — **CONFIRMED structurally, not probed**
`:771-775` registers `leavePage` on `beforeunload`, `pagehide`, and `visibilitychange`→hidden, with
no dedupe flag in the function body (`:766-769`). A single tab-close can plausibly fire all three.
I did not build a counter probe for this — it needs an event-count fixture and the payoff is
duplicate `time_on_page`/`scroll` events rather than a privacy issue. Left unconfirmed deliberately.

---

## 4. Edge cases this suite does not cover
Ranked by risk. These are gaps I noticed *while running the harness*, distinct from the hunt list.

1. **Cross-pageload queue drainage is untested end to end.** Every spec is single-`goto`. The
   defect in §3.1 is only visible across two navigations. Any bug where a poisoned or stale
   `_rta_q` entry survives into a later pageload is structurally invisible to this suite — and that
   is exactly where the consent model is weakest, because `flush()` has no `OPTOUT` guard.
2. **`optout` field values are never asserted.** `harness.ts:22-26` (`emails()`) projects only
   `{email, source}` and specs assert on presence/absence of events. No spec asserts that a
   delivered event carries the *correct* `optout` flag. The `optout:false`-on-a-declined-visitor bug
   would have been caught years ago by one assertion on that field.
3. **`data-consent="eu"` and `"cmp"` modes are never exercised.** Only `"all"` (via
   `consent-all.html`) and the default `"off"`. The `isEU()` timezone heuristic (`:515-521`) — which
   decides whether the entire GDPR hold applies — has zero e2e coverage; a broken timezone
   regex silently disables consent gating for real EU visitors.
4. **`sendBeacon` is the untested production transport on 2 of 3 engines.** `harness.ts:52-56`
   deliberately stubs `sendBeacon` to `false` on webkit/firefox so `page.route` can see payloads.
   The harness comment is admirably honest that this leaves chromium as the only engine covering
   the real transport — but it means webkit/firefox "green" says nothing about beacon behaviour
   there, which is what production actually uses for every flush after the first.
5. **No non-2xx server-response coverage at all** (per §3.4): the 403/410 `selfDestruct()` path —
   the only code that ever deletes visitor cookies — is never executed by any test.
6. **`window.beamIdentify()` has no dedicated spec.** It is named in the source as a first-class
   capture entry point (`:396`) alongside form-submit and blur, but the 24 specs cover the other
   mechanisms only.
7. **`_sent` dedupe is never asserted.** `:398` (`var _sent = {}`) promises "same email sent at most
   once", and no test submits the same address twice to verify it.
8. **Firefox timing variance is wide.** `no-scrape-guardrail` took 12.8s on firefox vs 1.3s on
   chromium, and `fingerprint-v3` reload-stability took 11.1s. All passed, but the fixed 30s
   per-test timeout leaves less margin than the chromium numbers suggest — a slower CI box could
   start flaking firefox first.

---

## 5. Files created / modified

| File | Change |
|---|---|
| `apps/pixel/e2e/bid-persisted-decline.spec.ts` | **Created** — kept probe documenting the §3.1 defect (`test.fail()`, suite stays green) |
| `apps/pixel/src/tracker.min.js` | Rebuilt via `npm run build`; **byte-identical**, no git diff |

`apps/pixel/src/tracker.js` was **not modified**. Two temporary diagnostic specs
(`e2e/_diag.spec.ts`, `e2e/_diag2.spec.ts`) were created to capture the literal observations quoted
above and have been deleted. No git state was altered; port 8788 only (no orphan found at start;
Playwright's `webServer` managed it).

---

## Unresolved questions

1. **Is the §3.1 `_bid` leak reachable in production?** It requires a GATED site
   (`data-consent="eu"|"all"|"cmp"`) whose visitor declined, then arrived via a `?_bid=` link, then
   hit a page of the same origin without the `data-consent` attribute. Whether any live customer has
   that mixed-attribute deployment is a data question I cannot answer from this lane.
2. **Should the fix clear the queue or gate the capture?** Moving the `_bid` IIFE below line 526 fixes
   the capture; adding an `OPTOUT` guard to `flush()` fixes the whole class (and would also stop
   any *other* pre-consent event from draining later). The latter is broader and likely correct, but
   it is a design call for the owning program.
3. **Does `leavePage` actually fire 3×** (§3.6), or do browsers coalesce `beforeunload`/`pagehide`?
   Unprobed.
4. Should the `test.fail()` probe instead be a hard-red failing test to force the fix? I chose green
   to avoid breaking an otherwise-clean baseline, but that is a policy call.
