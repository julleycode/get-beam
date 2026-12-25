import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EnrichmentEvidence, ReachOutReasons } from "./enrichment-evidence";
import type { VisitorDetail } from "@/lib/api-types";

const html = (visitor: Partial<VisitorDetail>) =>
  renderToStaticMarkup(createElement(EnrichmentEvidence, { visitor: visitor as VisitorDetail }));
const count = (markup: string, text: string) => markup.split(text).length - 1;

const DAY = "2026-12-12T10:00:00+00:00";
const one = (value: unknown, source = "pdl", displayed = true) => ({
  value,
  source,
  fetched_at: DAY,
  displayed,
});

describe("EnrichmentEvidence", () => {
  it("renders a payload from an older API as before, with nothing to open", () => {
    const out = html({ job_title: "CEO", company_name: "Acme", email: "a@acme.example" });
    expect(out).toContain("CEO");
    expect(out).toContain("Acme");
    expect(out).not.toContain("<details");
    expect(out).not.toMatch(/not recorded|not checked|where it came from/i);
  });

  it("opens a conflict and closes the rest", () => {
    const out = html({
      job_title: "CEO",
      industry: "Software",
      enrichment_evidence: {
        job_title: {
          status: "recorded",
          conflict: true,
          sources: [one("CEO"), one("Advisor", "apollo", false)],
        },
        industry: { status: "not_recorded", conflict: false, sources: [] },
      },
    });
    expect(count(out, "<details")).toBe(2);
    expect(count(out, "<details open")).toBe(1);
    expect(count(out, "Sources disagree")).toBe(1);
    expect(out).toContain("Advisor");
    expect(out).toContain("Source not recorded");
  });

  it.each([
    ["valid", true],
    ["invalid", false],
    ["catch_all", false],
    ["unknown", false],
    ["unchecked", false],
  ] as const)("%s email: says verified = %s", (status, verified) => {
    const out = html({ email: "a@acme.example", email_verification: { status } });
    expect(/verified/i.test(out)).toBe(verified);
  });

  it("shows provider text as text, and adds no phone or unsafe link", () => {
    const out = html({
      company_name: "<img src=x onerror=alert(1)>",
      enrichment_evidence: {
        company_name: {
          status: "recorded",
          conflict: false,
          sources: [
            { ...one("<img src=x onerror=alert(1)>", "tinyfish"), source_url: "javascript:x" },
          ],
        },
        phone: { status: "recorded", conflict: false, sources: [one("+12025550147")] },
      },
    });
    expect(out).toContain("+12025550147");
    expect(out).not.toMatch(/<img|href=|tel:|javascript:/);
  });

  it("renders nothing for fields nobody supplied", () => {
    const out = html({ enrichment_evidence: {}, company_facts: null });
    expect(out).toBe('<div class="divide-y divide-border/40"></div>');
  });
});

describe("ReachOutReasons", () => {
  it("shows each reason with what it rests on", () => {
    const out = renderToStaticMarkup(
      createElement(ReachOutReasons, {
        reasons: [
          {
            code: "job_change",
            label: "Changed employer recently",
            evidence: [
              { kind: "new_company", value: "Globex", source: "work_email_domain", observed_at: DAY },
            ],
          },
        ],
      }),
    );
    expect(out).toContain("Changed employer recently");
    expect(out).toContain("New employer");
    expect(out).toContain("Globex");
  });

  it.each([undefined, null, []])("renders nothing for %s", (reasons) => {
    expect(renderToStaticMarkup(createElement(ReachOutReasons, { reasons }))).toBe("");
  });
});
