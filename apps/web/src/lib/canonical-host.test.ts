import { describe, expect, it } from "vitest";
import { canonicalRedirectTarget, isAuthNoindexPath } from "./canonical-host";

describe("canonicalRedirectTarget", () => {
  it("308-equivalent target: http apex to https apex", () => {
    expect(canonicalRedirectTarget("getbeam.fyi", "http", "/", "")).toBe("https://getbeam.fyi/");
    expect(canonicalRedirectTarget("getbeam.fyi", "http", "/blog", "?x=1")).toBe(
      "https://getbeam.fyi/blog?x=1"
    );
  });

  it("sends www to the non-www https host in one hop", () => {
    expect(canonicalRedirectTarget("www.getbeam.fyi", "http", "/", "")).toBe("https://getbeam.fyi/");
    expect(canonicalRedirectTarget("www.getbeam.fyi", "https", "/pricing", "")).toBe(
      "https://getbeam.fyi/pricing"
    );
  });

  it("leaves the canonical origin and other hosts alone", () => {
    expect(canonicalRedirectTarget("getbeam.fyi", "https", "/blog", "")).toBeNull();
    expect(canonicalRedirectTarget("localhost:3000", "http", "/", "")).toBeNull();
    expect(canonicalRedirectTarget("retarget-agent.vercel.app", "https", "/", "")).toBeNull();
  });
});

describe("isAuthNoindexPath", () => {
  it("marks auth screens and not the public site", () => {
    expect(isAuthNoindexPath("/sign-in")).toBe(true);
    expect(isAuthNoindexPath("/sign-in/factor-one")).toBe(true);
    expect(isAuthNoindexPath("/sign-up")).toBe(true);
    expect(isAuthNoindexPath("/login")).toBe(true);
    expect(isAuthNoindexPath("/signup")).toBe(true);
    expect(isAuthNoindexPath("/blog")).toBe(false);
    expect(isAuthNoindexPath("/")).toBe(false);
  });
});
