import { describe, expect, it } from "vitest";
import {
  emailStatusCopy,
  evidenceRows,
  formatDay,
  formatValue,
  reasonRows,
  safeLink,
  sourceLabel,
} from "./enrichment-evidence";
import type { EmailVerification, EvidenceSource, VisitorDetail } from "./api-types";

const DAY = "2026-12-12T10:00:00+00:00";

function source(value: unknown, over: Partial<EvidenceSource> = {}): EvidenceSource {
  return { value, source: "pdl", fetched_at: DAY, displayed: true, ...over };
}

function rows(over: Partial<VisitorDetail>) {
  const { person, company } = evidenceRows(over as VisitorDetail);
  return Object.fromEntries([...person, ...company].map((r) => [r.field, r]));
}

describe("evidenceRows", () => {
  it("gives the source and date of a value", () => {
    const { job_title } = rows({
      job_title: "CEO",
      enrichment_evidence: {
        job_title: { status: "recorded", conflict: false, sources: [source("CEO")] },
      },
    });
    expect(job_title.value).toBe("CEO");
    expect(job_title.sources).toEqual([
      {
        value: null,
        shown: false,
        origin: `People Data Labs · ${formatDay(DAY)}`,
        note: null,
        link: null,
      },
    ]);
  });

  it("gives both values when sources disagree, and says which is shown", () => {
    const { job_title } = rows({
      job_title: "CEO",
      enrichment_evidence: {
        job_title: {
          status: "recorded",
          conflict: true,
          sources: [
            source("CEO"),
            source("Advisor", { source: "apollo", fetched_at: null, displayed: false }),
          ],
        },
      },
    });
    expect(job_title.conflict).toBe(true);
    expect(job_title.sources?.map((s) => [s.value, s.shown])).toEqual([
      ["CEO", true],
      ["Advisor", false],
    ]);
    expect(job_title.sources?.[1].origin).toBe("Apollo · date not recorded");
  });

  it("says when the source was not recorded", () => {
    const { industry, company_name } = rows({
      industry: "Software",
      company_name: "Acme",
      enrichment_evidence: {
        industry: { status: "not_recorded", conflict: false, sources: [] },
        company_name: {
          status: "recorded",
          conflict: false,
          sources: [source("Acme", { source: "unrecorded", fetched_at: null })],
        },
      },
    });
    expect(industry.sources?.[0].origin).toBe("Source not recorded");
    expect(company_name.sources?.[0].origin).toBe("Source not recorded");
  });

  it.each([undefined, null])("claims nothing about sources when evidence is %s", (evidence) => {
    const shown = rows({
      job_title: "CEO",
      linkedin_url: "https://linkedin.com/in/x",
      enrichment_evidence: evidence,
    });
    expect(Object.keys(shown)).toEqual(["job_title"]);
    expect(shown.job_title.sources).toBeNull();
  });

  it("has no row for what nobody supplied", () => {
    expect(rows({ enrichment_evidence: {}, company_facts: null, job_title: null })).toEqual({});
    expect(
      rows({
        enrichment_evidence: {
          github_url: { status: "recorded", conflict: false, sources: [source("javascript:x")] },
        },
      }),
    ).toEqual({});
  });

  it("keeps a provider's phone apart from the one the person gave", () => {
    const { phone } = rows({
      phone: "+12025550100",
      enrichment_evidence: {
        phone: { status: "recorded", conflict: false, sources: [source("+12025550147")] },
      },
    });
    expect([phone.label, phone.value]).toEqual(["Phone (data provider)", "+12025550147"]);
  });

  it("formats company facts", () => {
    const { company_headcount, company_funding_total_usd } = rows({
      company_facts: { headcount: 1200, funding_total_usd: 5000000 },
      enrichment_evidence: {
        company_headcount: { status: "recorded", conflict: false, sources: [source(1200)] },
        company_funding_total_usd: {
          status: "recorded",
          conflict: false,
          sources: [source(5000000)],
        },
      },
    });
    expect(company_headcount.value).toBe("1,200");
    expect(company_funding_total_usd.value).toBe("$5,000,000");
  });

  it("explains a guess made while providers were down", () => {
    const { company_name } = rows({
      company_name: "Acme",
      enrichment_evidence: {
        company_name: {
          status: "recorded",
          conflict: false,
          sources: [
            source("Acme", {
              source: "email_domain",
              confidence: 0.4,
              confidence_basis: "people_providers_unavailable",
            }),
          ],
        },
      },
    });
    expect(company_name.sources?.[0].note).toContain("40% confidence");
    expect(company_name.sources?.[0].note).toContain("only a guess");
  });
});

describe("emailStatusCopy", () => {
  it("uses the word verified for valid only", () => {
    const all = ["valid", "invalid", "catch_all", "unknown", "unchecked", "something_new"];
    const verified = all.filter((status) =>
      JSON.stringify(emailStatusCopy({ status } as EmailVerification)).match(/verified/i),
    );
    expect(verified).toEqual(["valid"]);
  });

  it.each([
    ["invalid", "Invalid"],
    ["catch_all", "Domain accepts all addresses"],
    ["unknown", "Could not confirm"],
    ["unchecked", "Not checked"],
    ["something_new", "Could not confirm"],
  ])("%s reads as %s", (status, label) => {
    expect(emailStatusCopy({ status } as EmailVerification).label).toBe(label);
  });

  it("gives the reason and the date", () => {
    const copy = emailStatusCopy({
      status: "invalid",
      reason: "no_mx_record",
      provider: "basic",
      checked_at: DAY,
    });
    expect(copy.detail).toBe("Its domain does not accept email.");
    expect(copy.checked).toBe(`Checked ${formatDay(DAY)}`);
  });
});

describe("reasonRows", () => {
  it("copes with an older API and an empty list", () => {
    expect([undefined, null, []].map(reasonRows)).toEqual([[], [], []]);
  });

  it("puts evidence in plain words", () => {
    const [row] = reasonRows([
      {
        code: "commercial_pages",
        label: "Viewed pricing; last visit on 2026-12-12",
        evidence: [
          { kind: "sessions", value: 4, source: "site_visits", observed_at: null },
          { kind: "last_visit", value: "2026-12-12", source: "site_visits", observed_at: DAY },
        ],
      },
    ]);
    const day = formatDay("2026-12-12");
    expect(row.label).toBe(`Viewed pricing; last visit on ${day}`);
    expect(row.evidence).toEqual([
      { label: "Visits", value: "4", origin: "Visits to your site" },
      { label: "Last visit", value: day, origin: "Visits to your site" },
    ]);
  });
});

describe("small helpers", () => {
  it("joins two confirming sources and copes with an unknown one", () => {
    expect(sourceLabel("work_email_domain+company_graph_ip")).toBe(
      "Confirmed by their work email domain, Confirmed by the network they visit from",
    );
    expect(sourceLabel("new_vendor")).toBe("new vendor");
  });

  it("allows http and https links only", () => {
    expect(safeLink("linkedin.com/in/jane/")?.href).toBe("https://linkedin.com/in/jane/");
    expect(safeLink("https://www.acme.example/about/")?.text).toBe("acme.example/about");
    for (const bad of ["javascript:alert(1)", "data:text/html,x", "", null, "http://"]) {
      expect(safeLink(bad)).toBeNull();
    }
  });

  it("does not move a bare date by a time zone, and never invents one", () => {
    expect(formatValue("company_last_funding_date", "2024-05-01")).toMatch(/\b0?1\b/);
    expect(formatValue("company_last_funding_date", "spring")).toBe("spring");
    expect(formatDay(null)).toBeNull();
  });
});
