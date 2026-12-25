import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  COMPANY_SIZE_OPTIONS,
  INVITE_ONLY_DETAIL,
  ROLE_OPTIONS,
  VISITOR_OPTIONS,
  maskEmail,
  planFromSearch,
  safeHref,
} from "./apply-options";
import { PLANS } from "./plans";

const api = (file: string) =>
  fs.readFileSync(path.resolve(__dirname, "../../../api", file), "utf8");

function allowList(name: string): string[] {
  const match = api("routers/demo.py").match(new RegExp(`^${name} = \\(([^)]*)\\)`, "m"));
  return Array.from((match?.[1] ?? "").matchAll(/"([^"]+)"/g), (m) => m[1]);
}

describe("apply form", () => {
  it("offers exactly the values the API accepts", () => {
    expect(ROLE_OPTIONS.map((o) => o.value)).toEqual(allowList("_ROLE_VALUES"));
    expect(VISITOR_OPTIONS.map((o) => o.value)).toEqual(allowList("_VISITOR_BUCKETS"));
    expect(COMPANY_SIZE_OPTIONS.map((o) => o.value)).toEqual(
      allowList("_COMPANY_SIZE_BUCKETS")
    );
    expect(PLANS.map((p) => p.id)).toEqual(allowList("_PLAN_VALUES"));
  });

  it("matches the API's invite-only message word for word", () => {
    expect(api("dependencies.py")).toContain(INVITE_ONLY_DETAIL);
  });

  it("reads only plans we sell", () => {
    expect(planFromSearch("?plan=pro")?.id).toBe("pro");
    expect(planFromSearch("?plan=<script>")).toBeNull();
    expect(planFromSearch("")).toBeNull();
  });

  it("links only http(s) and masks invite emails", () => {
    expect(safeHref("https://a.com")).toBe("https://a.com");
    expect(safeHref("javascript:alert(1)")).toBeNull();
    expect(safeHref(null)).toBeNull();
    expect(maskEmail("julie@example.com")).toBe("j***@example.com");
  });
});
