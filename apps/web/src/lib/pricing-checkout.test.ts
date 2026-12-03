import { describe, expect, it } from "vitest";
import { decidePricingPlanClick, type PricingAuthSnapshot } from "./pricing-checkout";

/** Clock the resolver can step without real timers. */
function manualClock() {
  let t = 0;
  return {
    now: () => t,
    sleep: async (ms: number) => {
      t += ms;
    },
    at: () => t,
  };
}

describe("decidePricingPlanClick", () => {
  it("sends a signed-in Clerk session to checkout when the cached token is still empty", async () => {
    // Cold /pricing load: ClerkTokenSync has not called api.setClerkToken yet,
    // so api.getToken() is null. Clerk itself already has a session. The old
    // click handler treated that as logged-out and pushed /signup?plan=...
    let loaded = false;
    const clock = manualClock();
    const action = await decidePricingPlanClick({
      planId: "pro",
      interval: "monthly",
      readAuth: () => ({ isLoaded: loaded, isSignedIn: true }),
      getToken: async () => (loaded ? "clerk-session-jwt" : null),
      getCachedToken: () => null,
      now: clock.now,
      sleep: async (ms) => {
        await clock.sleep(ms);
        loaded = true;
      },
    });

    expect(action).toEqual({
      type: "checkout",
      plan: "pro",
      interval: "monthly",
      token: "clerk-session-jwt",
      source: "clerk",
    });
    expect(clock.at()).toBeGreaterThan(0);
  });

  it("checks out Max yearly from a session that is already loaded", async () => {
    const action = await decidePricingPlanClick({
      planId: "max",
      interval: "yearly",
      readAuth: () => ({ isLoaded: true, isSignedIn: true }),
      getToken: async () => "clerk-session-jwt",
      getCachedToken: () => null,
    });

    expect(action).toEqual({
      type: "checkout",
      plan: "max",
      interval: "yearly",
      token: "clerk-session-jwt",
      source: "clerk",
    });
  });

  it("sends a signed-out visitor to signup with the plan, ignoring a stale cached token", async () => {
    let fetched = false;
    const action = await decidePricingPlanClick({
      planId: "pro",
      interval: "monthly",
      readAuth: () => ({ isLoaded: true, isSignedIn: false }),
      getToken: async () => {
        fetched = true;
        return "should-not-be-used";
      },
      getCachedToken: () => "stale-legacy-jwt",
    });

    expect(fetched).toBe(false);
    expect(action).toEqual({
      type: "signup",
      href: "/signup?plan=pro&interval=monthly",
    });
  });

  it("keeps the legacy local JWT path when Clerk getToken is empty", async () => {
    // No-Clerk builds: useAuthSafe is loaded + signed-in and getToken() is null.
    // The API client still holds the localStorage JWT.
    const action = await decidePricingPlanClick({
      planId: "pro",
      interval: "yearly",
      readAuth: () => ({ isLoaded: true, isSignedIn: true }),
      getToken: async () => null,
      getCachedToken: () => "legacy-jwt",
    });

    expect(action).toEqual({
      type: "checkout",
      plan: "pro",
      interval: "yearly",
      token: "legacy-jwt",
      source: "cache",
    });
  });

  it("sends Free to /signup without reading auth", async () => {
    const action = await decidePricingPlanClick({
      planId: "free",
      interval: "monthly",
      readAuth: (): PricingAuthSnapshot => {
        throw new Error("free plan must not read auth");
      },
      getToken: async () => {
        throw new Error("free plan must not fetch a token");
      },
      getCachedToken: () => {
        throw new Error("free plan must not read the cache");
      },
    });

    expect(action).toEqual({ type: "signup", href: "/signup" });
  });

  it("falls back to the cached token when Clerk getToken throws", async () => {
    const action = await decidePricingPlanClick({
      planId: "max",
      interval: "monthly",
      readAuth: () => ({ isLoaded: true, isSignedIn: true }),
      getToken: async () => {
        throw new Error("clerk token endpoint down");
      },
      getCachedToken: () => "cached-jwt",
    });

    expect(action).toEqual({
      type: "checkout",
      plan: "max",
      interval: "monthly",
      token: "cached-jwt",
      source: "cache",
    });
  });

  it("sends the visitor to signup if Clerk never finishes loading", async () => {
    const clock = manualClock();
    const action = await decidePricingPlanClick({
      planId: "max",
      interval: "monthly",
      readAuth: () => ({ isLoaded: false, isSignedIn: false }),
      getToken: async () => "clerk-session-jwt",
      getCachedToken: () => "stale-legacy-jwt",
      now: clock.now,
      sleep: clock.sleep,
      timeoutMs: 100,
      pollMs: 50,
    });

    expect(action).toEqual({
      type: "signup",
      href: "/signup?plan=max&interval=monthly",
    });
    expect(clock.at()).toBeGreaterThanOrEqual(100);
  });
});
