/**
 * Wording and rows for "where does this value come from" on the visitor page.
 *
 * Every new API field is optional: the web app can be deployed before the API, and
 * null means the feature is off. In both cases a value is shown as before, without
 * any claim about its source.
 */

import { aiSourceLabel } from "./ai-sources";
import type {
  EarlierDetails,
  EmailVerification,
  EvidenceSource,
  FieldEvidence,
  ReachOutReason,
  VisitorDetail,
} from "./api-types";

export const SOURCE_NOT_RECORDED = "Source not recorded";
export const SOURCES_DISAGREE = "Sources disagree";

const SOURCE_LABELS: Record<string, string> = {
  manual: "Entered by your team",
  pdl: "People Data Labs",
  apollo: "Apollo",
  tinyfish: "Public web page",
  email_domain: "Guessed from the email domain",
  unrecorded: SOURCE_NOT_RECORDED,
  // Reasons to reach out.
  site_visits: "Visits to your site",
  job_change_check: "Job change check",
  work_email_domain: "Confirmed by their work email domain",
  company_graph_ip: "Confirmed by the network they visit from",
};

export function sourceLabel(source: string): string {
  return source
    .split("+")
    .map((s) => SOURCE_LABELS[s] ?? s.replace(/_/g, " "))
    .join(", ");
}

/** "12 Dec 2026" in the reader's own format. Null for anything that is not a date. */
export function formatDay(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    // A bare date has no time zone; without this it can move back a day.
    ...(iso.includes("T") ? {} : { timeZone: "UTC" }),
  });
}

/** Provider and web links are untrusted: http(s) only, anything else is dropped. */
export function safeLink(url: unknown): { href: string; text: string } | null {
  if (typeof url !== "string" || !url.trim()) return null;
  const raw = url.trim();
  try {
    const u = new URL(/^[a-z][a-z0-9+.-]*:/i.test(raw) ? raw : `https://${raw}`);
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    const path = u.pathname.replace(/\/$/, "");
    return { href: u.href, text: u.hostname.replace(/^www\./, "") + path };
  } catch {
    return null;
  }
}

/* ------------------------------ values ------------------------------ */

const DOLLARS = new Set(["company_funding_total_usd"]);
const DAYS = new Set(["company_last_funding_date", "last_visit"]);

export function formatValue(field: string, value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (typeof value === "number") {
    const shown = value.toLocaleString("en-US");
    return DOLLARS.has(field) ? `$${shown}` : shown;
  }
  const text = String(value ?? "").trim();
  if (DAYS.has(field)) return formatDay(text) ?? text;
  if (field === "twitter_handle" && text) return `@${text.replace(/^@/, "")}`;
  if (field === "ai_source") return aiSourceLabel(text) ?? text;
  if (LINK_FIELDS.has(field)) return safeLink(text)?.text ?? "";
  return text;
}

/* ------------------------------- rows ------------------------------- */

const PROFILE_LABELS: [string, string][] = [
  ["job_title", "Job title"],
  ["seniority_level", "Seniority"],
  ["linkedin_headline", "LinkedIn headline"],
  ["phone", "Phone (data provider)"],
  ["linkedin_url", "LinkedIn"],
  ["twitter_handle", "X (Twitter)"],
  ["github_url", "GitHub"],
  ["facebook_url", "Facebook"],
  ["personal_website", "Website"],
];
const COMPANY_LABELS: [string, string][] = [
  ["company_name", "Company"],
  ["industry", "Industry"],
  ["company_size", "Company size"],
  ["company_headcount", "Employees"],
  ["company_revenue_range", "Revenue"],
  ["company_funding_total_usd", "Total funding"],
  ["company_funding_stage", "Funding stage"],
  ["company_last_funding_date", "Last funding"],
  ["company_technologies", "Technologies"],
];
const LINK_FIELDS = new Set(["linkedin_url", "github_url", "facebook_url", "personal_website"]);
// On the page before sources existed. An older API still sends only these.
const ALWAYS_SHOWN = new Set(["job_title", "company_name", "industry", "linkedin_headline"]);

export interface SourceLine {
  /** Set when the sources gave more than one spelling or value. */
  value: string | null;
  shown: boolean;
  /** "People Data Labs · 12 Dec 2026" */
  origin: string;
  note: string | null;
  link: { href: string; text: string } | null;
}

export interface EvidenceRow {
  field: string;
  label: string;
  value: string;
  link: { href: string; text: string } | null;
  conflict: boolean;
  /** Null: the API says nothing about sources, so neither do we. */
  sources: SourceLine[] | null;
}

function origin(s: EvidenceSource): string {
  if (s.source === "unrecorded") return SOURCE_NOT_RECORDED;
  return `${sourceLabel(s.source)} · ${formatDay(s.fetched_at) ?? "date not recorded"}`;
}

function note(s: EvidenceSource): string | null {
  const parts = [];
  if (typeof s.confidence === "number") {
    parts.push(`The source gives this ${Math.round(s.confidence * 100)}% confidence.`);
  }
  if (s.confidence_basis === "people_providers_unavailable") {
    parts.push("The people data providers did not answer, so this is only a guess.");
  }
  return parts.join(" ") || null;
}

function sourceLines(field: string, entry: FieldEvidence, shown: string): SourceLine[] {
  const sources = entry.sources ?? [];
  if (sources.length === 0) {
    return [
      { value: null, shown: true, origin: SOURCE_NOT_RECORDED, note: null, link: null },
    ];
  }
  const values = sources.map((s) => formatValue(field, s.value));
  const differ = values.some((v) => v !== shown);
  return sources.map((s, i) => ({
    value: differ ? values[i] : null,
    shown: differ && s.displayed,
    origin: origin(s),
    note: note(s),
    link: safeLink(s.source_url),
  }));
}

function toRow(visitor: VisitorDetail, field: string, label: string): EvidenceRow | null {
  const entry = visitor.enrichment_evidence?.[field];
  // The existing `phone` is a number the person gave, a different thing.
  const column =
    field === "phone" ? null : (visitor as unknown as Record<string, unknown>)[field];
  const fact = field.startsWith("company_")
    ? (visitor.company_facts as Record<string, unknown> | null | undefined)?.[
        field.slice("company_".length)
      ]
    : null;
  const raw = entry
    ? (column ?? fact ?? entry.sources?.find((s) => s.displayed)?.value)
    : ALWAYS_SHOWN.has(field)
      ? column
      : null;
  const value = formatValue(field, raw);
  if (!value) return null;
  return {
    field,
    label,
    value,
    link: LINK_FIELDS.has(field) ? safeLink(raw) : null,
    conflict: !!entry?.conflict,
    sources: entry ? sourceLines(field, entry, value) : null,
  };
}

/** What we know, in reading order. A field nobody supplied has no row. */
export function evidenceRows(visitor: VisitorDetail): {
  person: EvidenceRow[];
  company: EvidenceRow[];
} {
  const rows = (labels: [string, string][]) =>
    labels
      .map(([field, label]) => toRow(visitor, field, label))
      .filter((row): row is EvidenceRow => row !== null);
  return { person: rows(PROFILE_LABELS), company: rows(COMPANY_LABELS) };
}

const EARLIER_LABELS: Record<string, string> = {
  ...Object.fromEntries([...PROFILE_LABELS, ...COMPANY_LABELS]),
  identity_phone: "Phone",
  location: "Location",
  twitter_bio: "Twitter bio",
  linkedin_summary: "LinkedIn summary",
};

/** What was recorded for a previous identity, as plain text: these are not links. */
export function earlierRows(entry: EarlierDetails) {
  return entry.fields
    .map(({ field, value, source, fetched_at }) => ({
      field,
      label: EARLIER_LABELS[field] ?? field.replace(/_/g, " "),
      value: formatValue(field, value),
      origin:
        source === "unrecorded"
          ? SOURCE_NOT_RECORDED
          : `${sourceLabel(source)} · ${formatDay(fetched_at) ?? "date not recorded"}`,
    }))
    .filter((row) => row.value);
}

/* ------------------------------- email ------------------------------ */

export interface EmailStatusCopy {
  label: string;
  tone: "success" | "warning" | "neutral" | "destructive";
  detail: string;
  /** "Checked 12 Dec 2026 by Hunter" */
  checked: string | null;
}

// Only `valid` may use the word "verified".
const EMAIL_STATUS: Record<string, Omit<EmailStatusCopy, "checked">> = {
  valid: {
    label: "Verified",
    tone: "success",
    detail: "The mailbox exists and accepts email.",
  },
  invalid: { label: "Invalid", tone: "destructive", detail: "This address does not work." },
  catch_all: {
    label: "Domain accepts all addresses",
    tone: "warning",
    detail: "The domain takes mail for any name, so we cannot tell if this mailbox exists.",
  },
  unknown: {
    label: "Could not confirm",
    tone: "neutral",
    detail: "We could not find out whether this address works.",
  },
  unchecked: {
    label: "Not checked",
    tone: "neutral",
    detail: "Nobody has checked this address yet.",
  },
};

const EMAIL_REASONS: Record<string, string> = {
  invalid_format: "It is not written like an email address.",
  no_mx_record: "Its domain does not accept email.",
  provider_invalid: "The mail server says there is no such mailbox.",
  disposable_domain: "It belongs to a temporary mailbox service.",
  basic_checks_only: "Its domain accepts email, but the mailbox itself was not checked.",
  webmail_unconfirmed: "The mail service does not say which mailboxes exist.",
  provider_pending: "The check has not finished yet.",
  provider_unavailable: "The checking service did not answer.",
};

export function emailStatusCopy(check: EmailVerification): EmailStatusCopy {
  const known = EMAIL_STATUS[check.status] ?? EMAIL_STATUS.unknown;
  const day = formatDay(check.checked_at);
  return {
    ...known,
    detail: (check.reason && EMAIL_REASONS[check.reason]) || known.detail,
    checked: day
      ? `Checked ${day}${check.provider === "hunter" ? " by Hunter" : ""}`
      : null,
  };
}

/* ------------------------------ reasons ----------------------------- */

const KIND_LABELS: Record<string, string> = {
  previous_company: "Previous employer",
  new_company: "New employer",
  page: "Page",
  last_visit: "Last visit",
  ai_source: "Arrived from",
  sessions: "Visits",
  ...Object.fromEntries(COMPANY_LABELS),
};

export interface ReasonRow {
  code: string;
  label: string;
  evidence: { label: string; value: string; origin: string }[];
}

export function reasonRows(reasons: ReachOutReason[] | null | undefined): ReasonRow[] {
  return (reasons ?? []).map((reason) => ({
    code: reason.code,
    label: reason.label.replace(/\d{4}-\d{2}-\d{2}/g, (day) => formatDay(day) ?? day),
    evidence: reason.evidence.map((e) => {
      const day = e.kind === "last_visit" ? null : formatDay(e.observed_at);
      return {
        label: KIND_LABELS[e.kind] ?? e.kind.replace(/_/g, " "),
        value: formatValue(e.kind, e.value),
        origin: day ? `${sourceLabel(e.source)} · ${day}` : sourceLabel(e.source),
      };
    }),
  }));
}
