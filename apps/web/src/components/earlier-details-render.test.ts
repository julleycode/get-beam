import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EarlierDetails } from "./earlier-details";
import type { EarlierDetails as Earlier, VisitorDetail } from "@/lib/api-types";

const DAY = "2026-12-12T10:00:00+00:00";
const ENTRY: Earlier = {
  id: "e1",
  email: "jane@acme.example",
  full_name: "Jane Doe",
  reason: "identity_change",
  recorded_until: DAY,
  kept_at: null,
  fields: [
    { field: "job_title", value: "CEO", source: "pdl", fetched_at: DAY },
    { field: "location", value: "Hanoi, Vietnam", source: "unrecorded", fetched_at: null },
  ],
};
const html = (earlier_details?: Earlier[] | null) =>
  renderToStaticMarkup(
    createElement(EarlierDetails, {
      siteId: "s",
      visitor: { visitor_id: "v", earlier_details } as VisitorDetail,
      onChanged: () => {},
    }),
  );

describe("EarlierDetails", () => {
  it.each([undefined, null, []])("renders nothing for %s", (entries) => {
    expect(html(entries)).toBe("");
  });

  it("is closed and says whose details these are, from where and when", () => {
    const out = html([ENTRY]);
    expect(out).toContain("<details");
    expect(out).not.toMatch(/<details[^>]* open/);
    expect(out).toContain("Recorded for a previous identity");
    expect(out).toContain("Jane Doe · jane@acme.example");
    expect(out).toMatch(/People Data Labs · .*2026/);
    expect(out).toContain("Source not recorded");
    expect(out).toContain("Same person, keep these");
  });

  it("offers no button for kept details or a former employer", () => {
    expect(html([{ ...ENTRY, kept_at: DAY }])).not.toContain("<button");
    const former = html([{ ...ENTRY, reason: "job_change" }]);
    expect(former).not.toContain("<button");
    expect(former).toContain("former employer");
  });

  it("shows stored text as text", () => {
    const out = html([
      { ...ENTRY, fields: [{ ...ENTRY.fields[0], value: "<img src=x onerror=alert(1)>" }] },
    ]);
    expect(out).not.toContain("<img");
  });
});
