/**
 * Shared TypeScript types for the API client.
 *
 * Extracted verbatim from lib/api.ts (Phase 15 split). lib/api.ts re-exports
 * every name here, so `import { api, Visitor } from "@/lib/api"` keeps working
 * unchanged for all importers.
 */

export type ExclusionReason = "customer" | "competitor" | "other";

export interface SiteExclusion {
  id: string;
  domain: string;
  company_name: string | null;
  reason: ExclusionReason | string;
  note: string | null;
  created_at: string | null;
}

export interface ExclusionImportResult {
  upserted: number;
  errors: { row: number; error: string }[];
}

export interface KnownUploadResult {
  inserted: number;
  skipped: number;
  total: number;
  truncated: boolean;
}

// ── Strategy: site profile and go-to-market plan ────────
export interface SiteProfile {
  summary: string;
  sells: string[];
  category: string;
  sub_industry: string | null;
  icp: {
    personas: { role: string; pain: string }[];
    firmographics: {
      size_band: string | null;
      industries: string[];
      geography: string[];
    };
  };
  competitors: { name: string; domain: string | null; how: string }[];
}

export interface SiteAnalysis {
  site_id: string;
  status: "none" | "pending" | "ready" | "failed";
  /** Confirmed by the owner. */
  profile: SiteProfile | null;
  /** Latest reading of the site, waiting for review. */
  candidate: SiteProfile | null;
  analyzed_at: string | null;
  message: string | null;
  budget: { used: number; limit: number | null; allowed: boolean };
}

export interface GtmPlay {
  channel: "outbound" | "inbound" | "agents";
  title: string;
  why: string;
  message: string;
  steps: string[];
}

export interface GtmPlan {
  target_buyer: string;
  positioning: string;
  key_message: string;
  plays: GtmPlay[];
}

export interface GtmPlanResponse {
  site_id: string;
  plan: GtmPlan | null;
  generated_at: string | null;
  has_profile: boolean;
}

export interface OutboundStatus {
  eligible: number;
  gmail_connected: boolean;
  postal_address: string | null;
}

// ── Imported contacts (Phase 4) ─────────────────────────
// Distinct from KnownUploadResult above: known contacts are a hash-only
// exclusion list; imported contacts are real contactable leads.
export interface ImportContactsRejectedRow {
  line: number | null;
  reason: string;
}

export interface ImportContactsResult {
  imported: number;
  rejected: number;
  rejected_rows: ImportContactsRejectedRow[];
  total: number;
  limit: number;
}

export interface ImportedContact {
  visitor_id: string;
  email: string | null;
  full_name: string | null;
  identity_status: string;
  has_link: boolean;
}

export interface ImportedContactList {
  contacts: ImportedContact[];
  total: number;
  limit: number;
}

// Phase 6 — "N of your M imported contacts active this week". Activity is
// resolved through the merged-child pointer server-side; the phantom's own
// last_seen is meaningless here.
export interface RecentlyActiveContact {
  visitor_id: string;
  email: string | null;
  full_name: string | null;
  last_activity_at: string | null;
}

export interface RecentlyActiveContactsSummary {
  active_count: number;
  total_count: number;
  window_days: number;
  contacts: RecentlyActiveContact[];
}

// ── Blog CMS types ──────────────────────────────────────
export interface BlogPost {
  id: string;
  slug: string;
  title: string;
  excerpt: string | null;
  body_markdown: string;
  author_name: string;
  cover_image_url: string | null;
  tags: string[] | null;
  meta_title: string | null;
  meta_description: string | null;
  canonical_url: string | null;
  og_image_url: string | null;
  reading_time_minutes: number | null;
  published_at: string | null;
  updated_at?: string | null;
  created_at: string;
}

export interface BlogPostAdmin extends BlogPost {
  status: string;
  site_id: string | null;
  updated_at: string | null;
  scheduled_for: string | null;
  // Author-only SEO input (not exposed on public posts).
  focus_keyword: string | null;
}

export interface BlogPostListResponse {
  posts: BlogPost[];
  total: number;
}

export interface BlogPostAdminListResponse {
  posts: BlogPostAdmin[];
  total: number;
}

export interface BlogPostInput {
  title: string;
  body_markdown?: string;
  excerpt?: string | null;
  author_name?: string | null;
  cover_image_url?: string | null;
  tags?: string[] | null;
  slug?: string | null;
  focus_keyword?: string | null;
  meta_title?: string | null;
  meta_description?: string | null;
  canonical_url?: string | null;
  og_image_url?: string | null;
}

export type ChangelogCategory = "new" | "improved" | "fixed";

export interface ChangelogEntry {
  id: string;
  title: string;
  body: string;
  category: string;
  published_at: string | null;
  created_at: string;
}

export interface ChangelogEntryAdmin extends ChangelogEntry {
  status: string;
  updated_at: string | null;
}

export interface ChangelogAdminListResponse {
  entries: ChangelogEntryAdmin[];
  total: number;
}

export interface ChangelogEntryInput {
  title: string;
  body?: string;
  category?: ChangelogCategory;
}

export interface ChangelogSyncResponse {
  scanned: number;
  imported: number;
  skipped_internal: number;
  already_present: number;
}

// Types
export interface Site {
  id: string;
  site_id: string;
  name: string;
  url: string;
  description: string | null;
  category: string | null;
  pixel_verified: boolean;
  daily_resolution_budget: number;
  auto_identify_enabled: boolean;
  hot_alert_enabled: boolean;
  tracking_enabled: boolean;
  /** Outlier/internal-traffic damping opt-in for this site. Default false. */
  internal_damping_enabled?: boolean;
  /**
   * Demo/meeting booking link (Calendly, Cal.com, or a page on your own site),
   * rendered into campaign drafts via the {{booking_link}} token. null = not
   * configured, in which case the token resolves to an empty string.
   */
  booking_url?: string | null;
  /** Structured CTA set (book_demo reuses booking_url). null = not configured. */
  cta_config?: CtaConfig | null;
  /** Cookie-consent mode emitted into the pixel snippet: off | eu | all | cmp. */
  consent_mode: ConsentMode;
  /** Optional — backend SiteOut may not return it; callers fall back to "unknown". */
  detected_platform?: string | null;
  /**
   * Caller's access level on this site. Absent (older backend / constructions
   * that don't set it) means "owner". Advisory only for the UI — the backend is
   * the enforcement point; hiding a control here never grants access.
   */
  role?: TeamRole;
  created_at: string;
}

// ── Team seats (account-level sharing) ────────────────────

/** Owner is implicit (never a team_members row) — it only ever appears on Site.role. */
export type TeamRole = "owner" | "member" | "viewer";

/** One person the current user has invited to their own workspace. */
export interface TeamMemberEntry {
  id: string;
  email: string;
  role: Exclude<TeamRole, "owner">;
  status: "pending" | "active" | "revoked";
  invited_at: string;
  accepted_at: string | null;
  /** Populated only once the invite is accepted (member_user_id resolved). */
  member_name: string | null;
  member_avatar_url: string | null;
  /** Server-derived: pending invite past the 14-day TTL. Still occupies a seat. */
  expired: boolean;
  /** Copyable accept link; non-null only while the invite is pending and live. */
  accept_url: string | null;
}

/** Another owner's workspace that the current user has been given access to. */
export interface TeamMembership {
  id: string;
  owner_name: string;
  owner_email: string;
  role: Exclude<TeamRole, "owner">;
  accepted_at: string | null;
}

/** GET /team — both directions of sharing plus the seat meter. */
export interface TeamOverview {
  members: TeamMemberEntry[];
  memberships: TeamMembership[];
  seats_used: number;
  /** 0 on plans without team seats (free, pro) — render the upsell instead of the form. */
  seat_limit: number;
  plan: string;
}

/** Public pre-auth view of an invite token. Never returns the full email. */
export interface TeamInvitePreview {
  valid: boolean;
  expired: boolean;
  owner_name: string | null;
  role: Exclude<TeamRole, "owner"> | null;
  invited_email_masked: string | null;
}

export interface TeamAcceptResponse {
  status: string;
  role: Exclude<TeamRole, "owner">;
  owner_name: string;
}

export type ConsentMode = "off" | "eu" | "all" | "cmp";

// Partial site update payload — mirrors the backend SiteUpdate schema.
export interface SiteUpdate {
  description: string;
  category: string;
  auto_identify_enabled: boolean;
  hot_alert_enabled: boolean;
  tracking_enabled: boolean;
  internal_damping_enabled: boolean;
  consent_mode: ConsentMode;
  booking_url: string;
  cta_config: CtaConfig;
}

// ── Structured CTA types (signal-creative-cta) ────────────
export type CtaType = "book_demo" | "free_trial" | "pricing_page" | "resource" | "reply";
/** Types with their own stored URL (https, on the site's own host). */
export type CtaLinkedType = "free_trial" | "pricing_page" | "resource";

export interface CtaConfig {
  default?: CtaType | null;
  types?: Partial<Record<CtaLinkedType, { url: string; label?: string | null }>>;
}

export interface CtaClickCounts {
  counts: Partial<Record<CtaType, number>>;
}

// ── Account rollup (account-measurement) — counts only, no PII ──
export type AccountSort =
  | "last_seen"
  | "visitors"
  | "identified"
  | "sessions"
  | "pricing"
  | "touched"
  | "clicks"
  | "conversions";

export interface AccountRow {
  domain: string;
  company_name: string | null;
  industry: string | null;
  employee_count: string | null;
  visitors: number;
  identified_people: number;
  sessions: number;
  pageviews: number;
  pricing_visitors: number;
  touched: number;
  clicks: number;
  conversions: number;
  demo_bookings: number;
  /** Always null today — see known_gaps. */
  replies: number | null;
  /** Always null today — see known_gaps. */
  pipeline_value_cents: number | null;
  last_seen: string | null;
}

export interface AccountListResponse {
  accounts: AccountRow[];
  total: number;
  page: number;
  page_size: number;
  days: number;
  sort: AccountSort;
  definitions: Record<string, string>;
  known_gaps: string[];
}

export interface AccountCampaign {
  campaign_id: string;
  name: string;
  touched: number;
  clicks: number;
  conversions: number;
}

export interface AccountDetail extends AccountRow {
  days: number;
  campaigns: AccountCampaign[];
  definitions: Record<string, string>;
  known_gaps: string[];
}

// ── Agent gateway (agent-facing site content) ─────────────

/** One sellable thing, as authored by the customer in the dashboard. */
export interface AgentOffer {
  name: string;
  price?: string | null;
  currency?: string | null;
  billing_period?: string | null;
  availability?: string | null;
  url?: string | null;
}

/** Capabilities an agent may be told this site supports. Closed allowlist —
 *  mirrors AGENT_CAPABILITIES in apps/api/schemas/agent_profile.py. */
export type AgentCapability =
  | "request_demo"
  | "get_quote"
  | "join_waitlist"
  | "start_checkout";

export interface AgentProfile {
  site_id: string;
  /** Per-site publish switch. Off (default) => every public agent endpoint 404s,
   *  regardless of the global agent_gateway_enabled flag. */
  enabled: boolean;
  tagline: string | null;
  long_description: string | null;
  offers: AgentOffer[];
  capabilities: AgentCapability[];
  primary_cta: string | null;
  privacy_policy_url: string | null;
  tos_url: string | null;
  contact_email: string | null;
  created_at: string;
  updated_at: string;
}

/** Partial upsert payload — only set fields are applied. */
export type AgentProfileUpdate = Partial<
  Omit<AgentProfile, "site_id" | "created_at" | "updated_at">
>;

export interface FeatureRequest {
  id: string;
  title: string;
  detail: string | null;
  urgency: string | null;
  email: string | null;
  source: string | null;
  status: string;
  admin_note: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface FeatureBoardItem {
  id: string;
  title: string;
  detail: string | null;
  urgency: string | null;
  status: string;
  votes: number;
  my_vote: boolean;
  created_at: string;
}

export interface FeatureBoardResponse {
  items: FeatureBoardItem[];
  total: number;
}

export interface FeatureVoteResult {
  request_id: string;
  votes: number;
  my_vote: boolean;
}

export interface FeatureRequestListResponse {
  requests: FeatureRequest[];
  total: number;
}

export interface Visitor {
  id: string;
  site_id: string;
  visitor_id: string;
  first_seen: string;
  last_seen: string;
  total_pageviews: number;
  total_sessions: number;
  avg_time_on_page: number;
  max_scroll_depth: number;
  pages_visited: string[];
  top_referrer: string | null;
  utm_source: string | null;
  utm_medium: string | null;
  country_code: string | null;
  device_type: string | null;
  // AI answer-engine that referred this human click (chatgpt/perplexity/…).
  // Additive attribution only — never affects emailability.
  ai_source?: string | null;
  intent_score: number;
  identity_status: string;
  enrichment_status: string;
  email?: string | null;
  full_name?: string | null;
  // 'person' = the real visitor; 'company' = an arbitrary employee guessed
  // from the visitor's IP→company domain (Hunter/Apollo), NOT the real person.
  identity_level?: "person" | "company" | null;
  // 0-1 confidence of the identity match. Shown alongside the "Candidate" badge
  // when identity_status === "candidate" — an unconfirmed graph guess. Never
  // auto-promotes: only a human confirm (or a first-party capture) does that.
  confidence_score?: number | null;
  is_known?: boolean;
  known_source?: string | null;
  // Company exclusion list reason; null unless company_exclusion_enabled is ON.
  excluded_reason?: string | null;
  conviction?: string | null;
  // Handoff Detection H2: strongest fetch↔click handoff link confidence
  // ("high"/"medium"), or null/undefined when none. PROBABILISTIC list-row pill.
  handoff_confidence?: string | null;
  // Cadence bot flag: visit schedule looks cron-like AND sessions are
  // pageview-only. VISIBILITY-ONLY badge — never affects emailability,
  // aggregates, or resolution.
  is_bot_suspect?: boolean;
  // WS2 agent-operated session: the session BEHAVED like browser automation or
  // an AI agent (within-session behavior, unlike is_bot_suspect's cross-day
  // cadence). VISIBILITY-ONLY badge — never affects emailability, aggregates,
  // or resolution.
  is_agent_operated?: boolean;
  // Outlier / internal-traffic damping: this visitor's traffic volume is a
  // statistical outlier for THIS site. Inferred, never proven — copy must say
  // "unusually high activity" and must never assert who they are.
  is_internal_suspect?: boolean;
  // The human's manual call, which always wins over the automatic scorer.
  internal_override?: "internal" | "not_internal" | null;
  // Sticky privacy hold: the visitor sent a privacy signal (GPC/DNT) or was
  // cascaded from a suppression opt-out. When true, the row renders a "Privacy
  // hold" state + owner "Clear privacy hold" control instead of Identify.
  // Never auto-clears; a later opt-out event may legitimately re-set it.
  do_not_resolve?: boolean;
}

// POST /visitors/{site_id}/{visitor_id}/web-research (TinyFish).
export interface WebResearchResult {
  status: "updated" | "no_results";
  filled?: string[];
  web?: {
    summary?: string | null;
    sources?: string[];
    fetched_at?: string | null;
  } | null;
}

/** What one source said about one enriched field. Null = the source did not say. */
export interface EvidenceSource {
  value: unknown;
  source: string;
  fetched_at?: string | null;
  confidence?: number | null;
  confidence_basis?: string | null;
  source_url?: string | null;
  displayed: boolean;
}

export interface FieldEvidence {
  status: "recorded" | "not_recorded";
  conflict: boolean;
  sources: EvidenceSource[];
}

export interface CompanyFacts {
  headcount?: number | null;
  revenue_range?: string | null;
  funding_total_usd?: number | null;
  funding_stage?: string | null;
  last_funding_date?: string | null;
  technologies?: string[] | null;
}

export interface EmailVerification {
  status: "valid" | "invalid" | "catch_all" | "unknown" | "unchecked";
  reason?: string | null;
  provider?: string | null;
  checked_at?: string | null;
}

export interface ReachOutReason {
  code: string;
  label: string;
  evidence: { kind: string; value: unknown; source: string; observed_at?: string | null }[];
}

export interface VisitorDetail extends Visitor {
  // Deterministic 0-100 fit against the site's reviewed ICP profile. Detail-only
  // (absent from the list `Visitor` type by design). null/undefined = not
  // scored — never 0, which would mean "scored and a poor fit".
  icp_fit?: number | null;
  // True when TinyFish web research is enabled server-side (detail-only).
  web_research_enabled?: boolean;
  email?: string | null;
  full_name?: string | null;
  phone?: string | null;
  city?: string | null;
  region?: string | null;
  country?: string | null;
  coverage_note?: string | null;
  // Resolution observability — why is this visitor still unidentified?
  // `resolution_providers_tried` / `last_resolution_attempt` come from
  // resolution_logs (real attempts). `outage_providers` / `last_outage_at` come
  // from api_usage_logs and mean the opposite: the provider never answered, so
  // it was deliberately NOT recorded as an attempt and never armed the 30-day
  // retry lock. Keep the two lists visually distinct — conflating them is the
  // exact confusion this data exists to prevent.
  last_resolution_attempt?: string | null;
  resolution_providers_tried?: string[] | null;
  resolution_skip_reason?: string | null;
  outage_providers?: string[] | null;
  last_outage_at?: string | null;
  job_title?: string | null;
  company_name?: string | null;
  industry?: string | null;
  linkedin_url?: string | null;
  twitter_handle?: string | null;
  linkedin_headline?: string | null;
  twitter_bio?: string | null;
  avatar_url?: string | null;
  enrichment_completeness?: number | null;
  social_context?: {
    deep_research?: string;
    researched_at?: string;
    model?: string;
    osint_scan?: OsintScan;
    social_resolution?: SocialResolution;
    // TinyFish web research (enricher Step 4c). `sources` are the fetched page
    // URLs (plain strings). Web-derived — render as plain text only.
    web?: {
      summary?: string | null;
      sources?: string[];
      fetched_at?: string | null;
    };
  } | null;
  // Handoff Detection H2: latest fetch↔click handoff link for this visitor, if
  // any. PROBABILISTIC attribution only (an AI agent fetched this page shortly
  // before the visit) — never a certainty assertion, never affects emailability.
  handoff_vendor?: string | null;
  handoff_confidence?: string | null; // "high" | "medium"
  handoff_delta_seconds?: number | null;
  handoff_matched_page?: string | null;
  handoff_fetch_at?: string | null;
  // Enrichment with proof. Missing (older API) or null = the feature is off.
  enrichment_evidence?: Record<string, FieldEvidence> | null;
  company_facts?: CompanyFacts | null;
  email_verification?: EmailVerification | null;
  reach_out_reasons?: ReachOutReason[] | null;
  /** Missing (older API) or null for viewers. */
  earlier_details?: EarlierDetails[] | null;
}

/** Recorded for somebody this visitor is no longer taken for. Never current. */
export interface EarlierDetails {
  id: string;
  email: string | null;
  full_name: string | null;
  /** "job_change": the same person's figures about a former employer. */
  reason: "identity_change" | "job_change";
  recorded_until: string;
  kept_at: string | null;
  fields: {
    field: string;
    value: string | number | string[];
    source: string;
    fetched_at: string | null;
  }[];
}

// WS1 — one AI-agent fetch event in a visitor's evaluation timeline. Thin
// projection matching the backend AgentTimelineEntry. PROBABILISTIC attribution
// only — confidence is the handoff link tier ("high" | "medium").
export interface AgentTimelineEntry {
  page?: string | null;
  vendor: string;
  timestamp: string;
  confidence: string;
}

// WS1 — chronological (ASC) list of a visitor's AI-agent fetch events. Empty
// entries is a normal state (visitor with no handoff-linked fetches).
export interface AgentTimelineOut {
  entries: AgentTimelineEntry[];
}

export interface SocialResolution {
  status: "scanning" | "complete" | "error" | "not_identified";
  resolved_at?: string;
  stages_run?: string[];
  profiles?: OsintAccount[]; // verified = confirmed + likely
  guesses?: OsintAccount[]; // unverified guesses (collapsed in UI)
  paid?: {
    used: boolean;
    provider: string;
    found: number;
    cached?: boolean;
    error?: string | null;
  };
  summary?: {
    profile_count?: number;
    confirmed_count?: number;
    likely_count?: number;
    guess_count?: number;
    candidates_used?: string[];
  };
  message?: string;
}

export interface OsintAccount {
  site_name: string;
  category?: string | null;
  url?: string | null;
  kind: "profile" | "registered";
  confidence: "confirmed" | "likely" | "guess";
  source_engine: string;
  extra?: Record<string, unknown>;
}

export interface OsintScan {
  status:
    | "scanning"
    | "complete"
    | "cached"
    | "error"
    | "disabled"
    | "not_identified"
    | "skipped_no_email";
  scanned_at?: string;
  engines?: string[];
  accounts?: OsintAccount[];
  summary?: {
    registered_count?: number;
    profile_count?: number;
    checked?: number;
    total?: number;
    partial?: boolean;
    skipped_categories?: string[];
  };
  message?: string;
}

export interface VisitorListResponse {
  visitors: Visitor[];
  total: number;
  page: number;
  page_size: number;
}

export interface VisitorCountry {
  country_code: string;
  count: number;
}

export interface VisitorAiSource {
  ai_source: string;
  count: number;
}

// Agent traffic (SPEC D1 — AI-agent visits, structurally separate from human
// Visitor data). Field names are snake_case on the wire, matching AgentOut /
// AgentDetailOut in apps/api/schemas/agents.py exactly (no camelCase mapping).
export interface Agent {
  id: string;
  site_id: string;
  vendor: string;
  product_or_ua_token: string;
  // "ua-only" | "ip-verified" | "rdns-verified"
  verification_method: string;
  last_seen_at: string;
  visit_count: number;
}

export interface AgentDetail extends Agent {
  first_seen_at: string;
  ip_address: string | null;
  page_paths: string[];
  resolved_company_id: string | null;
}

export interface AgentListResponse {
  agents: Agent[];
  total: number;
  page: number;
  page_size: number;
}

export interface AgentStatsResponse {
  total_visits: number;
  distinct_vendors: number;
  by_vendor: Record<string, number>;
  detection_enabled?: boolean;
}

// Read-only GEO/AEO analytics snapshot — matches AgentAnalyticsResponse /
// TopPageEntry in apps/api/schemas/agents.py field-for-field (snake_case wire).
export interface TopPageEntry {
  path: string;
  count: number;
}

export interface RecentAiResearchEntry {
  company_name: string;
  domain: string | null;
  matched_page: string;
  researched_at: string;
}

export interface AgentAnalytics {
  by_vendor: Record<string, number>;
  top_pages: TopPageEntry[];
  by_verification: Record<string, number>;
  // Handoff Detection H2: agent fetches correlated to a human AI-referral click.
  handoff_links_count: number;
  /** Link count broken out by confidence tier ("high" / "medium"). */
  handoff_confidence: Record<string, number>;
  /** On-demand agent fetches the links were drawn from — the denominator that
   *  makes a handoff count of 0 readable. */
  on_demand_fetch_count: number;
  // Handoff Detection H3: companies that appeared shortly after an AI agent
  // fetched a commercial page. Read-only metadata, never an outreach feed.
  recent_ai_researched_companies: RecentAiResearchEntry[];
}

export interface Segment {
  id: string;
  site_id: string;
  name: string;
  description: string | null;
  characteristics: Record<string, unknown>;
  recommended_channels: string[];
  messaging_angle: string | null;
  priority: string;
  visitor_count: number;
  created_at: string;
}

export interface SegmentListResponse {
  segments: Segment[];
  total: number;
}

export interface Campaign {
  id: string;
  site_id: string;
  segment_id: string | null;
  name: string;
  campaign_type: string;
  platform: string | null;
  status: string;
  plan: Record<string, unknown>;
  created_at: string;
  approved_at: string | null;
  started_at: string | null;
}

export interface CampaignListResponse {
  campaigns: Campaign[];
  total: number;
}

export interface CampaignSendSummary {
  total_audience: number;
  sent: number;
  skipped_no_email: number;
  skipped_suppressed: number;
  skipped_already_sent: number;
  // Only sent while email verification is on.
  skipped_invalid_email?: number;
  throttled: number;
  failed: number;
  held_needs_gmail: number;
}

export interface CampaignSendResponse {
  campaign_id: string;
  status: string;
  summary: CampaignSendSummary;
}

export interface ReturnedVisitor {
  visitor_id: string;
  full_name: string | null;
  email_masked: string | null;
  opened_at: string | null;
  clicked_at: string | null;
  last_visit_at: string | null;
  pageviews_after: number;
}

export interface CampaignStats {
  sent: number;
  opened: number;
  clicked: number;
  open_rate: number;
  click_rate: number;
  converted: number;
  conversion_rate: number;
  revenue_cents: number;
  returned_visitors: ReturnedVisitor[];
}

// ── Conversion outcomes ──
export interface ConversionGoal {
  id: string;
  name: string;
  goal_type: string;
  match_type: "exact" | "prefix" | "contains";
  pattern: string;
  value_cents: number | null;
  repeatable: boolean;
  enabled: boolean;
  created_at: string;
}

export interface GoalListResponse {
  goals: ConversionGoal[];
  total: number;
}

export interface GoalCreatePayload {
  name: string;
  goal_type?: "url_match" | "js_event";
  match_type?: "exact" | "prefix" | "contains";
  pattern?: string;
  value_cents?: number | null;
  repeatable?: boolean;
}

export interface GoalUpdatePayload {
  name?: string;
  match_type?: "exact" | "prefix" | "contains";
  pattern?: string;
  value_cents?: number | null;
  repeatable?: boolean;
  enabled?: boolean;
}

export interface OutcomeTotals {
  conversions: number;
  attributed: number;
  organic: number;
  revenue_cents: number;
  attributed_revenue_cents: number;
}

export interface CampaignOutcomeRow {
  campaign_id: string;
  name: string;
  sent: number;
  opened: number;
  clicked: number;
  converted: number;
  conversion_rate: number;
  revenue_cents: number;
}

export interface GoalOutcomeRow {
  goal_id: string;
  name: string;
  goal_type: string;
  enabled: boolean;
  conversions: number;
  attributed: number;
  revenue_cents: number;
}

/** One ranked "what's working" entry. Campaign/segment only — never subject. */
export interface WhatsWorkingRow {
  kind: "campaign" | "segment";
  label: string;
  sent: number;
  clicked: number;
  converted: number;
  conversion_rate: number;
  /** null = the campaign sent nothing; render "no data", never 0%. */
  open_rate: number | null;
}

/** Pooled category AVERAGE (mean) over >=5 opted-in sites. Never a median,
 * never a period-over-period delta, and site_count is not exposed. */
export interface BenchmarkComparison {
  category: string;
  site_open_rate: number | null;
  category_open_rate: number;
  caveat: string;
}

export interface OutcomesReport {
  days: number;
  totals: OutcomeTotals;
  campaigns: CampaignOutcomeRow[];
  goals: GoalOutcomeRow[];
  // Additive (marketing-claims-gap Phase 3) — optional so older responses parse.
  whats_working?: WhatsWorkingRow[];
  open_rate_caveat?: string | null;
  benchmark?: BenchmarkComparison | null;
}

export interface OutcomesWebhookConfig {
  configured: boolean;
  hint: string | null;
  url: string;
}

export interface OutcomesWebhookSecret {
  secret: string;
  hint: string;
}

// ── LinkedIn outreach (via phantommm sidecar) ──
export interface LinkedInOutreachConnectResponse {
  connected: boolean;
  name: string | null;
  connection_id_present: boolean;
}

export interface LinkedInOutreachStatus {
  outreach_connected: boolean;
  configured: boolean;
}

export interface LinkedInOutreachResponse {
  job_id: string;
  dry_run: boolean;
  total_targets: number;
  audience_skipped_no_linkedin: number;
}

export interface LinkedInOutreachJob {
  status: string;
  done: number;
  total: number;
  sent: number;
  results: Record<string, unknown>[];
}

// ── LinkedIn scheduled drip campaign (via phantommm sidecar) ──
export interface LinkedInScheduleResponse {
  // Empty string in dry-run (phantommm may omit campaignId).
  campaign_id: string;
  scheduled_at: string | null;
  delay_hours: number;
  dry_run: boolean;
  total_targets: number;
  audience_skipped_no_linkedin: number;
}

export interface LinkedInCampaignDetail {
  status_counts: Record<string, number>;
  scheduled_at: string | null;
  days: Record<string, unknown>[];
}

export interface BrowserRow {
  browser: string;
  captured: number;
  identified: number;
  identification_rate: number;
  share: number;
  // Sticky privacy opt-out (GPC/DNT). Optional so the card degrades gracefully
  // against a backend not yet deployed.
  opted_out?: number;
  optout_rate?: number; // 0..1
}

export interface PrivacyOptout {
  visitors: number;
  opted_out: number;
  rate: number; // 0..1
}

export interface ProviderHealthRow {
  provider: string;
  attempts: number; // rows in resolution_logs (match + no_match)
  successes: number;
  unavailable: number; // auth/quota/outage — writes NO resolution_logs row
  calls: number; // attempts + unavailable — the true call count
  unavailable_rate: number; // 0..1
}

export interface ResolutionHealth {
  providers: ProviderHealthRow[];
  total_calls: number;
  total_successes: number;
  total_unavailable: number;
}

export interface IngestHealth {
  site_id: string;
  window_minutes: number;
  total_events: number;
  flagged_events: number;
  clean_events: number;
  distinct_visitors: number;
  flagged_ratio: number;
  flood_signal: "no_traffic" | "likely_flood" | "mixed" | "organic";
  privacy_optout?: PrivacyOptout;
  // Optional so the card degrades gracefully against a backend not yet deployed.
  resolution_health?: ResolutionHealth;
  flood_ratio_threshold: number;
  celery_worker_enabled: boolean;
}

export interface SafariCoverage {
  actual_share: number;
  expected_share: number;
  coverage_ratio: number | null;
  status: "ok" | "watch" | "likely_blocked" | "insufficient_data";
  message: string;
}

export interface BrowserMetrics {
  total_pageviews: number;
  avg_time_on_page: number; // seconds
  bounce_rate: number; // 0..1
  identified: number;
  enriched: number;
}

export interface BrowserBreakdown {
  site_id: string;
  window_days: number;
  total_visitors: number;
  browsers: BrowserRow[];
  // Optional so the card degrades gracefully against a backend not yet deployed.
  metrics?: BrowserMetrics;
  privacy_optout?: PrivacyOptout;
  safari_coverage: SafariCoverage;
}

export interface CountryShare {
  country: string;
  count: number;
  share: number; // 0..1
}

export interface TrafficFit {
  site_id: string;
  window_days: number;
  total_visitors: number;
  located_visitors: number; // visitors with a known country
  us_share: number; // 0..1, of located
  unknown_share: number; // 0..1, of total
  servable_count: number;
  identified_servable: number;
  us_match_rate: number | null; // measured, null until enough US visitors
  identifiable_estimate: number; // 0..1 — "~X% of visitors are identifiable"
  top_countries: CountryShare[];
  status: "good_fit" | "partial_fit" | "poor_fit" | "insufficient_data";
  message: string;
}

export interface SiteKpis {
  site_id: string;
  window_days: number;
  visitors: number;
  identified: number;
  enriched: number;
  high_intent: number;
  acted: number;
  acted_high_intent: number;
  sent: number;
  identify_rate: number; // 0..1
  action_rate: number; // 0..1
  reply_tracking_available: boolean;
}

export interface TimeseriesPoint {
  date: string; // YYYY-MM-DD
  visitors: number;
  identified: number;
  high_intent: number;
}

export interface SiteTimeseries {
  site_id: string;
  window_days: number;
  series: TimeseriesPoint[];
}

export interface SiteStats {
  total_visitors: number;
  identified: number;
  enriched: number;
  could_enrich_more: number;
  // Action-panel fields — backend /visitors/{id}/stats returns these; optional
  // here for back-compat with callers that only read the core counts.
  eligible_for_resolution?: number;
  enriched_unsegmented?: number;
  identify_used_today?: number;
  identify_daily_limit?: number | null;
}

export interface CostProviderRow {
  provider: string;
  calls: number;
  cost_usd: number;
  success_rate: number; // 0..1
}

export interface CostCategoryRow {
  category: string;
  calls: number;
  cost_usd: number;
}

export interface CostDayRow {
  date: string; // YYYY-MM-DD
  calls: number;
  cost_usd: number;
}

export interface IdentityCoverage {
  owned_calls: number; // free resolutions from Beam's own data
  paid_calls: number; // resolutions from paid providers
  coverage_rate: number; // owned / (owned + paid), 0..1
}

export interface CostSummary {
  site_id: string;
  days: number;
  total_usd: number;
  total_calls: number;
  success_calls: number;
  failed_calls: number;
  by_provider: CostProviderRow[];
  by_category: CostCategoryRow[];
  by_day: CostDayRow[];
  identity_coverage: IdentityCoverage;
}

export interface ApiKeyInfo {
  provider: string;
  key_hint: string;
  is_valid: boolean;
  created_at: string;
}

export type CrmProvider = "generic_webhook" | "hubspot" | "pipedrive" | "salesforce";

export interface CrmConnection {
  provider: CrmProvider;
  auth_type: "oauth" | "webhook";
  status: "pending" | "connected" | "error" | "disconnected";
  direction: string;
  external_account_label: string | null;
  webhook_url: string | null;
  secret_hint: string | null;
  field_mapping: Record<string, string>;
  is_valid: boolean;
  last_pushed_at: string | null;
  last_error: string | null;
  created_at: string;
}

// ── Slack approvals (one workspace + channel per site) ──
// Every /api/v1/slack route 404s while the backend flag is off.
export type SlackConnectionStatus = "not_connected" | "connected" | "error";

export interface SlackConnection {
  connected: boolean;
  status: SlackConnectionStatus;
  team_name: string | null;
  channel_name: string | null;
  owner_linked: boolean;
  connected_at: string | null;
}

// ── Ad Audiences (push a segment straight to an ad platform) ──
export type AdProvider = "meta" | "google" | "linkedin";

export interface AdConnection {
  provider: AdProvider;
  auth_type: string;
  status: "pending" | "connected" | "error" | "disconnected";
  external_account_label: string | null;
  ad_account_id: string | null;
  business_id: string | null;
  is_valid: boolean;
  last_pushed_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface AdPushResult {
  provider: string;
  segment_id: string;
  pushed: number;
  failed: number;
  skipped: number;
  platform_audience_id: string;
  warning: string;
  /** True when the matched audience is under `minimum_threshold` (AC7). */
  below_minimum?: boolean;
  /** Practical per-platform minimum the backend warned against (AC7). */
  minimum_threshold?: number;
  errors: string[];
  queued?: boolean;
}

// ── Closed-won lookalikes ──
export interface ClosedWonSeedSummary {
  total: number;
  matched: number;
  eligible: number;
  excluded: number;
  needs_reconnect: boolean;
}

export interface ClosedWonCsvResult {
  upserted: number;
  skipped_erased: number;
  skipped_invalid: number;
}

export interface ClosedWonLookalikeRequest {
  provider: "meta" | "google";
  country: string;
  ratio?: string;
  expansion?: "NARROW" | "BALANCED" | "BROAD";
  push_seed?: boolean;
}

export interface ClosedWonLookalikeResult {
  provider: string;
  seed_audience_id: string;
  seed_pushed: number | null;
  lookalike_audience_id: string;
  status: string;
  reused: boolean;
  previous_lookalike_id: string | null;
  warning: string;
  error: string;
}

export interface CrmPushResult {
  provider: string;
  segment_id: string;
  pushed: number;
  failed: number;
  skipped: number;
  errors: string[];
  queued?: boolean;
}

// ── EasyEngage types ──────────────────────────────────

export type Platform = "facebook" | "instagram" | "linkedin" | "twitter" | "tiktok";
export type DraftStatus = "pending" | "approved" | "rejected" | "sent" | "failed";

export interface SocialAccount {
  id: string;
  platform: Platform;
  username: string;
  platform_user_id: string;
  is_active: boolean;
  token_expires_at: string | null;
  created_at: string;
  /** LinkedIn cookie-registered outreach account: no OAuth token to expire/reconnect. */
  is_outreach: boolean;
  /** Backend holds a refresh token and renews access automatically at send
   * time, so a short access-token expiry (e.g. Twitter's 2h) is not a
   * user-facing problem. */
  has_refresh_token: boolean;
  /** Connect-time write-access probe: true = ready to post, false = needs
   * write access, null = unknown / not probed. */
  post_ready: boolean | null;
}

export interface SocialPost {
  id: string;
  platform: Platform;
  author_name: string;
  author_username: string;
  author_avatar_url: string | null;
  content: string | null;
  media_urls: string[] | null;
  post_url: string | null;
  commented: boolean;
  posted_at: string;
  created_at: string;
}

export interface FeedResponse {
  posts: SocialPost[];
  total: number;
  page: number;
  per_page: number;
}

export interface SocialDraft {
  id: string;
  type: "reply" | "comment";
  platform: Platform;
  ai_content: string;
  edited_content: string | null;
  status: DraftStatus;
  strategy: string | null;
  strategy_label: string | null;
  sent_at: string | null;
  created_at: string;
  /** Plain-language reason a send failed (set on failed drafts). */
  failure_reason: string | null;
  /** Why a rejected draft was rejected: "user_rejected" | "auto_rejected_sibling" |
   * "identity_changed" (written for somebody the visitor no longer is). */
  rejection_reason: string | null;
  original_content: string | null;
  original_author: string | null;
}

export interface DraftListResponse {
  drafts: SocialDraft[];
  total: number;
}

export interface GenerateMultiDraftResponse {
  mode: "learning" | "confident";
  drafts: SocialDraft[];
  voice_example_count: number;
}

// ── Billing types ─────────────────────────────────────────

// ── Engagement types ──────────────────────────────────────

export interface EngagementROI {
  total_engagements: number;
  new_visitors_attributed: number;
  identified_from_engagement: number;
  period_days: number;
}

export interface StrategyTrackRecord {
  strategy: string;
  sends: number;
  replies: number;
  positive_outcomes: number;
  /** Distinct people, not events. */
  sample_n: number;
  positive_contacts: number;
  /** null = too few people for a rate, which is not the same as 0. */
  positive_rate: number | null;
}

export interface EngageTrackRecord {
  site_id: string;
  strategies: StrategyTrackRecord[];
}

export type BillingPlan = "free" | "pro" | "max";
export type BillingInterval = "monthly" | "yearly";

// Classifies a usage-limit outcome from resolve/enrich. "monthly_plan" is the
// only upgrade moment (plan tiers differ only on the monthly cap); daily kinds
// are BYOK-only and must NOT open the upgrade modal.
export type LimitKind = "monthly_plan" | "daily_budget" | "daily_enrichment";

// ── Waitlist types ───────────────────────────────────────

export interface WaitlistSignup {
  id: string;
  email: string;
  site_url: string | null;
  x_handle: string | null;
  business_description: string | null;
  use_case: string | null;
  monthly_visitors: string | null;
  role: string | null;
  company_size: string | null;
  plan_interest: string | null;
  applied_at: string | null;
  status: string;
  created_at: string | null;
  approved_at: string | null;
}

export interface ApplicationRequest {
  email: string;
  site_url: string;
  business_description: string;
  use_case: string;
  monthly_visitors: string;
  role: string;
  company_size: string;
  x_handle?: string;
  plan_interest?: string;
}

export interface WaitlistListResponse {
  signups: WaitlistSignup[];
  counts: {
    pending: number;
    approved: number;
    granted: number;
    rejected: number;
  };
}

export interface BillingStatus {
  plan: BillingPlan;
  subscription_status: string | null;
  monthly_identified_count: number;
  monthly_limit: number | null;  // null = unlimited; includes referral bonus
  bonus_monthly_quota: number;   // earned referral bonus baked into monthly_limit
  trial_ends_at: string | null;
  current_period_end: string | null;
}

// ── Referral program ──────────────────────────────────────

export interface ReferralEntry {
  email_masked: string;
  status: "pending" | "activated";
  signed_up_at: string | null;
  activated_at: string | null;
}

export interface ReferralInfo {
  code: string;
  link: string;
  bonus_monthly_quota: number;
  bonus_cap: number;
  bonus_per_activation: number;
  referred_count: number;
  activated_count: number;
  referrals: ReferralEntry[];
}

export interface CancelSubscriptionResponse {
  subscription_status: string | null;
  current_period_end: string | null;
  portal_url: string | null;
  message: string | null;
}

// ─── Admin request/response log (debug capture) ───

/** One captured request. Bodies are present only on the detail fetch — the list
 *  endpoint omits them because they dominate the payload size. */
export interface RequestLogEntry {
  id: string;
  created_at: string | null;
  method: string;
  path: string;
  status_code: number;
  duration_ms: number;
  reason: string;
  reason_detail: string | null;
  site_id: string | null;
  client_ip: string | null;
  user_agent: string | null;
  truncated: boolean;
  // Detail-only fields.
  query_params?: Record<string, unknown> | null;
  request_headers?: Record<string, unknown> | null;
  request_body?: unknown;
  response_body?: unknown;
  user_id?: string | null;
}

export interface RequestLogListResponse {
  enabled: boolean;
  retention_days: number;
  total: number;
  limit: number;
  offset: number;
  logs: RequestLogEntry[];
}

export interface RequestLogStats {
  enabled: boolean;
  retention_days: number;
  sample_rate: number;
  window_hours: number;
  total: number;
  by_reason: { reason: string; count: number }[];
  by_status: { status_code: number; count: number }[];
  by_site: { site_id: string; count: number }[];
}

// ── Ad insights → SEO/AEO content opportunities (ad-insights-seo-aeo) ──
export interface TopAd {
  rank: number;
  platform_ad_id: string;
  provider: string;
  headline: string;
  landing_url: string;
  campaign_name: string;
  impressions: number;
  clicks: number;
  conversions: number;
  ctr: number;
  conv_rate: number;
  angles: string[];
}

export interface TopAdsResponse {
  min_impressions: number;
  min_qualifying_ads: number;
  enough_data: boolean;
  ads: TopAd[];
}

export type ContentOpportunityKind = "page_title" | "faq" | "llms_txt";
export type ContentOpportunityStatus = "new" | "dismissed" | "copied";

export interface ContentOpportunity {
  id: string;
  kind: ContentOpportunityKind;
  title: string;
  body: string;
  rationale: string | null;
  source_ad_ids: string[];
  signals: Record<string, unknown>;
  status: ContentOpportunityStatus;
  generated_on: string;
  created_at: string | null;
}
