import { PLANS } from "./plans";

// Values mirror the allow-lists above WaitlistRequest in apps/api/routers/demo.py;
// an unknown value is dropped there.
export const ROLE_OPTIONS = [
  { value: "founder", label: "Founder" },
  { value: "marketer", label: "Marketer" },
  { value: "agency", label: "Agency" },
  { value: "other", label: "Other" },
] as const;

export const VISITOR_OPTIONS = [
  { value: "under_1k", label: "Under 1,000" },
  { value: "1k_10k", label: "1,000 to 10,000" },
  { value: "10k_100k", label: "10,000 to 100,000" },
  { value: "over_100k", label: "Over 100,000" },
] as const;

export const COMPANY_SIZE_OPTIONS = [
  { value: "1", label: "Just me" },
  { value: "2_10", label: "2 to 10" },
  { value: "11_50", label: "11 to 50" },
  { value: "51_plus", label: "51 or more" },
] as const;

export function optionLabel(
  options: readonly { value: string; label: string }[],
  value: string | null
): string | null {
  return options.find((o) => o.value === value)?.label ?? value;
}

/** The plan named by /apply?plan=, or null when it is not one we sell. */
export function planFromSearch(search: string): { id: string; name: string } | null {
  const id = new URLSearchParams(search).get("plan");
  const plan = PLANS.find((p) => p.id === id);
  return plan ? { id: plan.id, name: plan.name } : null;
}

/** Only http(s) links are safe to render: React does not sanitize href. */
export function safeHref(url: string | null): string | null {
  return url && /^https?:\/\//i.test(url) ? url : null;
}

/** a***@example.com. An invite link can be forwarded, so never show it whole. */
export function maskEmail(email: string): string {
  const [local, domain] = email.split("@");
  return domain ? `${local.slice(0, 1)}***@${domain}` : "***";
}

// Verbatim from the invite-only 403 in apps/api/dependencies.py. The API client
// throws the detail text without the status, so the text is what we can match on.
export const INVITE_ONLY_DETAIL =
  "Access is invite-only. Join the waitlist to request access.";
