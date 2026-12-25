import { test, expect } from "@playwright/test";
import { interceptIngest, fixture, settle } from "./harness";

// PROBE (e2e full-sweep 02-09-26) — CONFIRMED DEFECT.
//
// `?_bid=` re-identifies a visitor who has already clicked Decline.
//
// Mechanism (src/tracker.js):
//   * line 384-393  the `_bid` IIFE reads OPTOUT and pushes a `utm_identify`
//                   event carrying the encrypted bid.
//   * line 526      OPTOUT only picks up a PERSISTED decline here — 139 lines
//                   later: `if (GATED && consentDecision === "d") OPTOUT = true;`
//   * line 614      consentBlocked() is `GATED && consentDecision == null`.
//                   A declined visitor has consentDecision === "d", which is
//                   NOT null, so the flush hold does not apply either.
//   * line 621      decideConsent("d") clears the queue — but only for a LIVE
//                   decline in this pageload. A decline persisted from an
//                   earlier session never runs that clear.
//
// Observed: the queued event is stamped `optout: false` (while the pageview
// queued microseconds later in the same session is correctly `optout: true`),
// persists in localStorage `_rta_q`, and is TRANSMITTED on the visitor's next
// load of any non-gated page on the same origin.
//
// This test asserts the CORRECT behaviour and is marked test.fail() so the
// suite stays honest: it will start failing (i.e. flag as unexpectedly passing)
// the moment the defect is fixed, which is the signal to remove the marker.

test.describe("PROBE: _bid vs persisted consent decline", () => {
  test.fail(
    true,
    "CONFIRMED DEFECT: ?_bid= is captured before the persisted decline is applied and leaks on the next non-gated pageload",
  );

  test("a declined visitor is never re-identified via ?_bid=", async ({ page }) => {
    const ingest = await interceptIngest(page);

    // Persist a prior Decline exactly as beamConsent(false) would have
    // (tracker.js:617-618 writes BOTH cookie and localStorage under _rta_c).
    await page.addInitScript(() => {
      try {
        localStorage.setItem("_rta_c", "d");
      } catch {
        /* ignore */
      }
      document.cookie = "_rta_c=d; path=/";
    });

    // Step 1 — the declined visitor arrives via a Beam-decorated link on the
    // GATED page. Nothing is sent yet, but the event is queued.
    await page.goto(fixture("consent-all.html", "?_bid=LEAKED_BID"));
    await settle(page);

    const queuedBid = await page.evaluate(() => {
      try {
        const q = JSON.parse(localStorage.getItem("_rta_q") || "[]");
        return q.find((e: any) => e.type === "utm_identify") || null;
      } catch {
        return null;
      }
    });

    expect(
      queuedBid,
      "a declined visitor's ?_bid= must not even be queued",
    ).toBeNull();

    // Step 2 — the same visitor later loads a page of the same site that is
    // NOT consent-gated. The stale queue drains; flush() has no OPTOUT guard.
    await page.goto(fixture("base.html"));
    await settle(page, 600);

    const leaked = ingest.events().find((e) => e.type === "utm_identify");
    expect(
      leaked,
      "a declined visitor's bid must never reach the ingest endpoint",
    ).toBeUndefined();
  });
});
