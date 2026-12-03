/**
 * Decision for the public /pricing plan buttons.
 *
 * The page used to read `api.getToken()` synchronously. That value is only
 * filled after ClerkTokenSync's effect calls `api.setClerkToken()`. On a cold
 * load of /pricing the click happens before that effect (and, after the SEO
 * change, the effect was not mounted on this route at all), so a signed-in
 * Clerk session looked logged-out and was sent to /signup.
 *
 * This module waits until Clerk has loaded, then asks for a fresh session
 * token. A legacy (no-Clerk) build reports loaded + signed-in with a null
 * getToken, and falls through to the cached local JWT.
 */

export type PricingInterval = "monthly" | "yearly";
export type PaidPlanId = "pro" | "max";

export type PricingAuthSnapshot = {
  /** False while Clerk is still hydrating. Legacy auth is always loaded. */
  isLoaded: boolean;
  /** Meaningful only once `isLoaded` is true. */
  isSignedIn: boolean;
};

export type ResolvedPricingToken = {
  token: string;
  /** "clerk" was just fetched; "cache" is the API client's existing token. */
  source: "clerk" | "cache";
};

export type PricingPlanAction =
  | { type: "signup"; href: string }
  | {
      type: "checkout";
      plan: PaidPlanId;
      interval: PricingInterval;
      token: string;
      source: "clerk" | "cache";
    };

const DEFAULT_TIMEOUT_MS = 8_000;
const DEFAULT_POLL_MS = 50;

function sleepMs(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function pricingSignupHref(planId: string, interval: PricingInterval): string {
  return `/signup?plan=${planId}&interval=${interval}`;
}

function isPaidPlan(planId: string): planId is PaidPlanId {
  return planId === "pro" || planId === "max";
}

/**
 * Wait until Clerk has finished loading, then return a token that
 * `api.createCheckout` can send. Returns null when the visitor is signed out
 * or Clerk never loads — callers then send them to signup. A signed-out Clerk
 * session does not fall back to a cached legacy JWT.
 */
export async function resolvePricingSessionToken(input: {
  readAuth: () => PricingAuthSnapshot;
  getToken: () => Promise<string | null>;
  getCachedToken: () => string | null;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  timeoutMs?: number;
  pollMs?: number;
}): Promise<ResolvedPricingToken | null> {
  const sleep = input.sleep ?? sleepMs;
  const now = input.now ?? Date.now;
  const timeoutMs = input.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const pollMs = input.pollMs ?? DEFAULT_POLL_MS;
  const deadline = now() + timeoutMs;

  for (;;) {
    const auth = input.readAuth();
    if (auth.isLoaded) {
      if (!auth.isSignedIn) return null;
      try {
        const fresh = await input.getToken();
        if (fresh) return { token: fresh, source: "clerk" };
      } catch {
        // Token endpoint failed; the cached token below is the only fallback.
      }
      const cached = input.getCachedToken();
      return cached ? { token: cached, source: "cache" } : null;
    }
    if (now() >= deadline) return null;
    await sleep(pollMs);
  }
}

/** Free always goes to /signup. Paid plans check out only with a session token. */
export async function decidePricingPlanClick(input: {
  planId: string;
  interval: PricingInterval;
  readAuth: () => PricingAuthSnapshot;
  getToken: () => Promise<string | null>;
  getCachedToken: () => string | null;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  timeoutMs?: number;
  pollMs?: number;
}): Promise<PricingPlanAction> {
  if (input.planId === "free") {
    return { type: "signup", href: "/signup" };
  }

  const resolved = await resolvePricingSessionToken(input);
  if (!resolved || !isPaidPlan(input.planId)) {
    return { type: "signup", href: pricingSignupHref(input.planId, input.interval) };
  }

  return {
    type: "checkout",
    plan: input.planId,
    interval: input.interval,
    token: resolved.token,
    source: resolved.source,
  };
}
